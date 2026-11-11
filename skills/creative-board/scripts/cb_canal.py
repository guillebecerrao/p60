#!/usr/bin/env python3
"""Canal del orquestador de Creative Board.

Comandos: esperar, pendientes, ver, tomar, responder, mover, puesta-al-dia y, para la aprobación de un carril
(cb_aprobaciones.py), aprobaciones, tomar-aprobacion y resolver-aprobacion.
Formatos y reglas: references/contrato.md. Comandos y códigos: references/interfaz.md.

Es autosuficiente (solo biblioteca estándar, Python 3.9+) y de dos usos:
  - solo:      python3 cb_canal.py [--dir RUTA] [--perfil RUTA] [--json] esperar --por orq-...
  - integrado: cb.py llama registrar(subcomandos) con el resultado de ArgumentParser.add_subparsers().
               Cada subcomando queda con set_defaults(func=...); func(args) devuelve el código de salida.

No necesita el visor. Nunca mueve un comentario a enviado, reabierto ni verificado (son del builder) y
nunca borra archivos de comentarios, rondas ni pantallas.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cb_hogar as H  # noqa: E402

VERSION_CONOCIDA = 1
CANDADO_VENCE_S = 10
LATIDO_CADA_S = 60
PING_ESPERA_S = 10.0      # cuánto espera `puesta-al-dia` la respuesta a un ping (--ping-espera)
PING_VENCE_S = 600        # un ping más viejo que esto es basura y se limpia
NOMBRE_PING = re.compile(r"^ping-(.+)--(.+)\.json$")
ID_CB = H.ID_CB
ID_ITEM = re.compile(r"^BL-\d{3,}$")
ID_PANTALLA = re.compile(r"^[a-z0-9-]{1,60}$")
COPIA_RE = re.compile(r"^copias/CB-(?:\d{4,}|[0-9a-hjkmnp-tv-z]{4}-[0-9a-hjkmnp-tv-z]{4})\.html$")
ID_ORQ = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
NOMBRE_CB = H.ARCHIVO_CB
NOMBRE_R = H.ARCHIVO_R
ABIERTOS = ("borrador", "enviado", "en-trabajo", "reabierto")
PROHIBIDOS = ("enviado", "reabierto", "verificado", "en-trabajo")


class Fallo(Exception):
    """Error con código de salida (references/interfaz.md §1)."""

    def __init__(self, codigo: int, mensaje: str):
        super().__init__(mensaje)
        self.codigo = codigo
        self.mensaje = mensaje


# ───────────────────────── utilidades básicas ─────────────────────────

def iso(t: datetime | None = None) -> str:
    return (t or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s):
    try:
        return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def hace(s) -> str:
    t = parse_iso(s)
    if not t:
        return "hace un tiempo"
    seg = max(0, int((datetime.now(timezone.utc) - t).total_seconds()))
    if seg < 90:
        return f"hace {seg} s"
    if seg < 5400:
        return f"hace {round(seg / 60)} min"
    if seg < 172800:
        return f"hace {round(seg / 3600)} h"
    return f"hace {round(seg / 86400)} d"


def volcar(datos) -> str:
    return json.dumps(datos, ensure_ascii=False, indent=2) + "\n"


def escribir_json(ruta: Path, datos) -> None:
    """Escritura atómica: temporal en la misma carpeta y renombrado (contrato §1)."""
    tmp = ruta.parent / f".{ruta.name}.tmp-{os.getpid()}-{threading.get_ident()}"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(volcar(datos))
        os.replace(tmp, ruta)
    finally:
        with contextlib.suppress(OSError):
            tmp.unlink()


def leer_json(ruta: Path):
    """Lee JSON; si es inválido reintenta una vez. FileNotFoundError sube tal cual."""
    for intento in (0, 1):
        try:
            datos = json.loads(ruta.read_text(encoding="utf-8"))
            break
        except FileNotFoundError:
            raise
        except (ValueError, OSError) as e:
            if intento == 0:
                time.sleep(0.15)
                continue
            raise Fallo(70, f"{ruta.name} ilegible: {e}")
    if not isinstance(datos, dict):
        raise Fallo(70, f"{ruta.name}: se esperaba un objeto JSON")
    v = datos.get("version", VERSION_CONOCIDA)
    if not isinstance(v, int) or v > VERSION_CONOCIDA:
        raise Fallo(70, f"{ruta.name}: versión {v!r} mayor que la conocida ({VERSION_CONOCIDA}); no se toca")
    return datos


def _romper_si_vencido(ruta: Path) -> None:
    try:
        if time.time() - ruta.stat().st_mtime <= CANDADO_VENCE_S:
            return
    except FileNotFoundError:
        return
    # Renombrado atómico: solo uno de los que lo rompen se lo queda.
    roto = ruta.with_name(f"candado.roto-{os.getpid()}-{threading.get_ident()}")
    try:
        os.rename(ruta, roto)
    except OSError:
        return
    try:
        if time.time() - roto.stat().st_mtime <= CANDADO_VENCE_S:  # era uno fresco ajeno: devolverlo
            with contextlib.suppress(OSError):
                os.link(roto, ruta)
    except OSError:
        pass
    finally:
        with contextlib.suppress(OSError):
            roto.unlink()


@contextlib.contextmanager
def candado(cb: Path, espera: float = 15.0):
    """Candado de escritura `.local/candado`: apertura exclusiva; vence a los 10 s (contrato §1)."""
    local = cb / ".local"
    local.mkdir(parents=True, exist_ok=True)
    ruta = local / "candado"
    limite = time.monotonic() + espera
    while True:
        try:
            fd = os.open(ruta, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, f"{os.getpid()} {iso()}\n".encode())
            os.close(fd)
            break
        except FileExistsError:
            _romper_si_vencido(ruta)
            if time.monotonic() > limite:
                raise Fallo(3, "el candado de escritura sigue ocupado; reintenta")
            time.sleep(0.02)
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            ruta.unlink()


def validar_orq(por: str) -> str:
    if not por or not ID_ORQ.match(por):
        raise Fallo(2, f"--por inválido: {por!r} (usa letras, números, punto, guion)")
    return por


def latido(cb: Path, por: str, atiende=...) -> None:
    """Señal de vida (contrato §10). `atiende`: lista de orígenes (None dentro nombra «sin origen»); None = todos y no
    se escribe; sin pasarlo, conserva lo que la sesión ya tenía anotado (así lo responde un ping sin perderlo)."""
    validar_orq(por)
    d = cb / ".local" / "orquestadores"
    d.mkdir(parents=True, exist_ok=True)
    if atiende is ...:
        atiende = None
        with contextlib.suppress(FileNotFoundError, Fallo):
            atiende = leer_json(d / f"{por}.json").get("atiende")
    datos = {"version": 1, "id": por, "latido": iso()}
    if atiende is not None:
        datos["atiende"] = list(atiende)
    escribir_json(d / f"{por}.json", datos)


def sesiones_vivas(cb: Path, vida_min: float = 30) -> list:
    """[(id, atiende)] de las sesiones con señal de vida reciente. `atiende` None = todo."""
    d = cb / ".local" / "orquestadores"
    salida = []
    if d.is_dir():
        for f in sorted(d.glob("*.json")):
            with contextlib.suppress(FileNotFoundError, Fallo, ValueError):
                dato = leer_json(f)
                vida = parse_iso(dato.get("latido"))
                if vida and datetime.now(timezone.utc) - vida < timedelta(minutes=vida_min):
                    salida.append((dato.get("id") or f.stem, dato.get("atiende")))
    return salida


# ───────────────────────── ping de vida ─────────────────────────
# Archivos `.local/pings/ping-<destino>--<emisor>.json` (no se versionan). Quien quiere saber si otro orquestador
# sigue vivo deja uno; el `esperar` en curso del destino lo responde renovando su latido y borrándolo.

def _dir_pings(cb: Path) -> Path:
    return cb / ".local" / "pings"


def dejar_ping(cb: Path, destino: str, emisor: str) -> Path:
    d = _dir_pings(cb)
    d.mkdir(parents=True, exist_ok=True)
    ruta = d / f"ping-{destino}--{emisor}.json"
    escribir_json(ruta, {"version": 1, "para": destino, "de": emisor, "enviado": iso()})
    return ruta


def limpiar_pings_viejos(cb: Path) -> None:
    d = _dir_pings(cb)
    if not d.is_dir():
        return
    for f in d.iterdir():
        with contextlib.suppress(OSError):
            if f.name.startswith("ping-") and time.time() - f.stat().st_mtime > PING_VENCE_S:
                f.unlink()


def atender_pings(cb: Path, por: str) -> bool:
    """Responde los pings dirigidos a `por`: renueva el latido y borra el ping. True si atendió alguno."""
    d = _dir_pings(cb)
    if not d.is_dir():
        return False
    mios = []
    for f in d.iterdir():
        m = NOMBRE_PING.match(f.name)
        if m and m.group(1) == por:
            mios.append(f)
    if not mios:
        return False
    latido(cb, por)
    for f in mios:
        with contextlib.suppress(OSError):
            f.unlink()
    limpiar_pings_viejos(cb)
    return True


def _latido_fresco(cb: Path, por: str, vida_min: float) -> bool:
    vida = None
    with contextlib.suppress(FileNotFoundError, Fallo, ValueError):
        vida = parse_iso(leer_json(cb / ".local" / "orquestadores" / f"{por}.json").get("latido"))
    return bool(vida and datetime.now(timezone.utc) - vida < timedelta(minutes=vida_min))


def pinguear(cb: Path, emisor: str, destinos, vida_min: float, espera: float) -> set:
    """Deja un ping a cada destino y espera hasta `espera` s a que su latido se renueve. Devuelve los que respondieron."""
    destinos = sorted(set(destinos))
    if not destinos or espera <= 0:
        return set()
    limpiar_pings_viejos(cb)
    rutas = {}
    for dest in destinos:
        try:
            rutas[dest] = dejar_ping(cb, dest, emisor)
        except (OSError, Fallo):
            pass
    vivos: set = set()
    limite = time.monotonic() + espera
    try:
        while True:
            for dest in rutas:
                if dest not in vivos and _latido_fresco(cb, dest, vida_min):
                    vivos.add(dest)
            if len(vivos) == len(rutas) or time.monotonic() >= limite:
                return vivos
            time.sleep(min(0.2, max(0.0, limite - time.monotonic())))
    finally:
        for r in rutas.values():
            with contextlib.suppress(OSError):
                r.unlink()


# ───────────────────────── git (solo lectura) ─────────────────────────

def git(repo: Path, *a: str, check: bool = True) -> str:
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
    try:
        r = subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True, env=env)
    except OSError as e:
        raise Fallo(70, f"no se pudo ejecutar git: {e}")
    if r.returncode != 0:
        if check:
            raise Fallo(70, f"git {' '.join(a)}: {r.stderr.strip()}")
        return ""
    return r.stdout


def leer_perfil(ruta: Path):
    """Devuelve (datos de la sección principal, rama principal). Código 4 si Creative Board no está activado."""
    if not ruta.is_file():
        raise Fallo(4, f"no hay perfil en {ruta}: Creative Board no está activado")
    d = H.seccion_principal(ruta)
    if not d["seccion"]:
        raise Fallo(4, "Creative Board no está activado: el perfil no tiene la sección «Creative Board»")
    if d["activado"] is False:
        raise Fallo(4, "Creative Board no está activado (Activado: no)")
    if d["activado"] is None:
        raise Fallo(4, "el perfil no dice «Activado: sí» en la sección «Creative Board»")
    for clave, nombre in (("levantar", "Levantar la app"), ("listar_rutas", "Listar rutas")):
        if not d.get(clave):
            raise Fallo(4, f"falta en el perfil, sección «Creative Board»: {nombre}")
    return d, d.get("rama") or "main"


class Ctx:
    """Lo que un comando del canal necesita: el hogar, lo que esta sesión atiende y su perfil."""

    def __init__(self, args):
        try:
            self.hogar = H.resolver_hogar(Path.cwd(), getattr(args, "dir", None), getattr(args, "perfil", None),
                                          getattr(args, "repo", None))
            self.contexto = self.hogar.modo == "contexto"
            if self.contexto and self.hogar.perfil_invocante is not None and self.hogar.perfil_invocante.is_file():
                self.perfil, self.principal = leer_perfil(self.hogar.perfil_invocante)
            elif self.contexto:
                self.perfil, self.principal = {}, "main"          # sesión de contexto: sin perfil
            else:
                self.perfil, self.principal = leer_perfil(self.hogar.perfil_invocante or Path("sin-perfil"))
            self.cb = self.hogar.dir
            if not self.cb.is_dir():
                raise Fallo(4, f"no existe la carpeta {self.cb}")
            if self.contexto:
                with contextlib.suppress(OSError):
                    H.registrar_repo_local(self.hogar)
            self.atiende = H.que_atiende(self.hogar, getattr(args, "origen", None))
        except H.ErrorHogar as e:
            raise Fallo(e.codigo, e.mensaje)
        self.repo = self.hogar.repo_invocante or self.cb.parent
        self.json = bool(getattr(args, "json", False))

    def latido(self, por: str) -> None:
        latido(self.cb, por, self.atiende)

    def origen(self, c: dict, pants: dict):
        return H.origen_de_comentario(c, pants, self.hogar)

    def le_toca(self, c: dict, pants: dict) -> bool:
        """True si el comentario es de un destino que esta sesión atiende (contrato §5.8)."""
        return self.atiende is None or self.origen(c, pants) in self.atiende

    def repo_de(self, origen_id):
        """Checkout principal del repo de un origen, o None. En respaldo, el repo del perfil."""
        if not self.contexto:
            return self.repo
        o = H.cargar_origenes(self.hogar).get(origen_id)
        return o.repo if o is not None and o.estado == "listo" else None


def nombre_destino(origen_id) -> str:
    return origen_id if origen_id else "producto"


def emitir(ctx: Ctx, texto: str, datos) -> None:
    sys.stdout.write(volcar(datos) if ctx.json else texto.rstrip("\n") + "\n")
    sys.stdout.flush()


# ───────────────────────── lectura de comentarios y rondas ─────────────────────────

_AVISADOS: set = set()


def _avisar_ilegible(p: Path, e) -> None:
    """Un archivo ilegible se avisa una vez por la salida de errores (no en cada vuelta de `esperar`)."""
    try:
        clave = (str(p), p.stat().st_mtime_ns)
    except OSError:
        clave = (str(p), None)
    if clave in _AVISADOS:
        return
    _AVISADOS.add(clave)
    sys.stderr.write(f"cb: aviso: se salta {p.parent.name}/{p.name}: {e.mensaje}\n")
    sys.stderr.flush()


def _listar(carpeta: Path, patron, cache):
    if not carpeta.is_dir():
        return []
    out = []
    for p in sorted(carpeta.iterdir()):
        if not patron.match(p.name):
            continue
        try:
            st = p.stat()
            clave = (st.st_mtime_ns, st.st_size, st.st_ino)
            if cache is not None and cache.get(p, (None,))[0] == clave:
                out.append(cache[p][1])
                continue
            datos = leer_json(p)
        except FileNotFoundError:
            continue
        except Fallo as e:       # ilegible (conflicto de merge, versión mayor): se salta y se avisa, no detiene el resto
            _avisar_ilegible(p, e)
            continue
        if cache is not None:
            cache[p] = (clave, datos)
        out.append(datos)
    return out


def comentarios(cb: Path, cache=None):
    return _listar(cb / "comentarios", NOMBRE_CB, cache)


def rondas(cb: Path, cache=None):
    return {r.get("id"): r for r in _listar(cb / "rondas", NOMBRE_R, cache)}


def pantallas(cb: Path):
    return {p.get("id"): p for p in _listar(cb / "pantallas", re.compile(r"^[a-z0-9-]+\.json$"), None)}


def es_pendiente(c: dict, rs: dict) -> bool:
    """Pendiente de entrega (contrato §5.4)."""
    if c.get("tomado"):
        return False
    e = c.get("estado")
    if e == "reabierto":
        return True
    if e == "enviado":
        if c.get("camino") == "ronda":
            return bool(c.get("ronda")) and c["ronda"] in rs
        return True
    return False


def espera_al_builder(c: dict) -> bool:
    e = c.get("estado")
    if e == "resuelto":
        return True
    if e == "ya-no-aplica":
        h = c.get("historial") or []
        return not h or h[-1].get("rol") != "builder"
    return False


def resumen(c: dict, ctx: "Ctx | None" = None, pants: dict | None = None) -> dict:
    a = c.get("ancla") or {}
    r = {
        "id": c.get("id"), "camino": c.get("camino"), "estado": c.get("estado"),
        "ancla_tipo": a.get("tipo"), "pantalla": a.get("pantalla"), "tamano": a.get("tamano"),
        "carril": (c.get("contexto") or {}).get("carril"), "item": c.get("item"), "texto": c.get("texto"),
    }
    if ctx is not None:
        r["origen"] = ctx.origen(c, pants or {})
        r["trabajo"] = c.get("trabajo")
    return r


def donde(r: dict) -> str:
    if r["ancla_tipo"] == "lienzo" or not r["pantalla"]:
        return "—"
    if r["ancla_tipo"] == "conexion":
        return f"{r['pantalla']}#{(r.get('_conexion') or '')}".rstrip("#")
    return f"{r['pantalla']}@{r['tamano']}" if r["tamano"] else r["pantalla"]


def linea(c: dict, ctx: "Ctx | None" = None, pants: dict | None = None) -> str:
    """Una línea por comentario. El origen se agrega solo con el hogar en contexto: en respaldo la salida no cambia."""
    r = resumen(c, ctx, pants)
    r["_conexion"] = (c.get("ancla") or {}).get("conexion")
    t = " ".join((r["texto"] or "").split())
    t = t if len(t) <= 60 else t[:60].rstrip() + "…"
    carril = f"carril {r['carril']}" if r["carril"] else "base"
    medio = f" · {nombre_destino(r['origen'])}" if ctx is not None and ctx.contexto else ""
    return f"{r['id']} · {r['camino']} · {r['ancla_tipo']} · {donde(r)}{medio} · {carril} · «{t}»"


def envios(cb: Path, cache=None, filtro=None):
    """(primer grupo: ahora y reabiertos, lista de rondas con sus comentarios pendientes).
    `filtro(c)`: solo los comentarios que le tocan a la sesión; una ronda sin ninguno no aparece."""
    cs, rs = comentarios(cb, cache), rondas(cb, cache)
    pend = [c for c in cs if es_pendiente(c, rs) and (filtro is None or filtro(c))]
    ahora = [c for c in pend if c.get("estado") == "reabierto" or c.get("camino") != "ronda"]
    por_ronda = {}
    for c in pend:
        if c not in ahora:
            por_ronda.setdefault(c["ronda"], []).append(c)
    salida = []
    for rid in sorted(por_ronda, key=lambda r: (rs[r].get("enviada") or "", r)):
        orden = (rs[rid].get("comentarios") or [])
        lista = sorted(por_ronda[rid], key=lambda c: orden.index(c["id"]) if c["id"] in orden else 10**6)
        salida.append({"id": rid, "enviada": rs[rid].get("enviada"), "comentarios": lista})
    return ahora, salida


def envios_de(ctx: "Ctx", cache=None):
    """`envios` filtrado por lo que atiende esta sesión."""
    if ctx.atiende is None:
        return envios(ctx.cb, cache)
    pants = pantallas(ctx.cb)
    return envios(ctx.cb, cache, lambda c: ctx.le_toca(c, pants))


def texto_envios(ahora, rondas_, lin=linea, respuestas=(), aprobaciones=(), lin_apr=None) -> str:
    n_ah = sum(1 for c in ahora if c.get("estado") != "reabierto")
    n_re = len(ahora) - n_ah
    partes = []
    if n_ah:
        partes.append(f"{n_ah} ahora")
    if n_re:
        partes.append(f"{n_re} reabierto" + ("s" if n_re > 1 else ""))
    if rondas_:
        det = "; ".join(f"{r['id']}, {len(r['comentarios'])} comentario" + ("s" if len(r["comentarios"]) != 1 else "")
                        for r in rondas_)
        partes.append(f"{len(rondas_)} ronda" + ("s" if len(rondas_) > 1 else "") + f" ({det})")
    if respuestas:
        partes.append(f"{len(respuestas)} respuesta" + ("s" if len(respuestas) > 1 else "") + " de la persona")
    if aprobaciones:
        partes.append(f"{len(aprobaciones)} aprobación" + ("es" if len(aprobaciones) > 1 else "") + " de carril")
    total = len(ahora) + len(rondas_) + len(respuestas) + len(aprobaciones)
    out = [f"{total} envío" + ("s" if total != 1 else "") + ": " + ", ".join(partes)]
    out += [lin(c) for c in ahora]
    for r in rondas_:
        out.append(r["id"])
        out += [lin(c) for c in r["comentarios"]]
    for c in respuestas:
        out += lineas_respuesta(c)
    if aprobaciones:
        lin_apr = lin_apr or _apr().linea
        out += [lin_apr(a) for a in aprobaciones]
    return "\n".join(out)


def json_envios(ahora, rondas_, res=resumen, respuestas=(), aprobaciones=()):
    return {"ahora": [res(c) for c in ahora],
            "rondas": [{"id": r["id"], "enviada": r["enviada"], "comentarios": [res(c) for c in r["comentarios"]]}
                       for r in rondas_],
            "respuestas": [json_respuesta(c, res) for c in respuestas],
            "aprobaciones": list(aprobaciones)}


def formatos(ctx: "Ctx"):
    """(función de línea, función de resumen) con el origen resuelto contra las pantallas del hogar."""
    pants = pantallas(ctx.cb)
    return (lambda c: linea(c, ctx, pants)), (lambda c: resumen(c, ctx, pants))


# ───────────────────────── respuestas de la persona (contrato §5.6) ─────────────────────────

def _apr():
    """El módulo de aprobaciones, que importa a este: se carga bajo demanda y, si este archivo corre como script,
    se le entrega este mismo módulo para que no haya dos copias de `Fallo`."""
    sys.modules.setdefault("cb_canal", sys.modules[__name__])
    import cb_aprobaciones
    return cb_aprobaciones


def respuestas_nuevas(c: dict) -> list:
    """Respuestas de la persona en un comentario `en-trabajo` que su orquestador aún no recibió: las entradas del
    hilo con rol `builder` desde `tomado.hilo_visto`. Un comentario sin ese campo (tomado antes de que existiera)
    no tiene respuestas por entregar."""
    t = c.get("tomado")
    if c.get("estado") != "en-trabajo" or not isinstance(t, dict):
        return []
    visto = t.get("hilo_visto")
    if not isinstance(visto, int) or isinstance(visto, bool):
        return []
    return [h for h in (c.get("hilo") or [])[max(visto, 0):] if h.get("rol") == "builder"]


def respuestas_de(ctx: "Ctx", por: str | None = None, cache=None) -> list:
    """Comentarios con respuestas de la persona sin entregar que le tocan a esta sesión. Con `por`, solo los que
    esa sesión tiene tomados: la respuesta va a quien lo tiene, no a otro orquestador del mismo origen."""
    pants = pantallas(ctx.cb) if ctx.atiende is not None else {}
    salida = []
    for c in comentarios(ctx.cb, cache):
        if not respuestas_nuevas(c):
            continue
        if por is not None and (c.get("tomado") or {}).get("por") != por:
            continue
        if ctx.le_toca(c, pants):
            salida.append(c)
    return salida


def _recorta(t, n=60) -> str:
    t = " ".join((t or "").split())
    return t if len(t) <= n else t[:n].rstrip() + "…"


def lineas_respuesta(c: dict, completo: bool = True) -> list:
    """Una línea por respuesta nueva y, con `completo`, el hilo entero debajo (el orquestador se la pasa al agente)."""
    t = c.get("tomado") or {}
    nuevas = respuestas_nuevas(c)
    out = [f"{c['id']} · respuesta de la persona · agente {t.get('agente') or '—'} · tomado por {t.get('por')} · "
           f"«{_recorta(nuevas[-1].get('texto'), 80)}»"]
    if completo:
        out.append(f"  comentario: «{_recorta(c.get('texto'), 200)}»")
        for h in c.get("hilo") or []:
            out.append(f"  [{h.get('fecha')}] {h.get('rol')} {h.get('por')}: {h.get('texto')}")
    return out


def json_respuesta(c: dict, res=resumen) -> dict:
    return dict(res(c), tomado=c.get("tomado"), respuestas=respuestas_nuevas(c), hilo=c.get("hilo") or [])


def marcar_entregadas(ctx: "Ctx", entregadas: list, por: str) -> None:
    """Después de imprimir: anota que esta sesión ya vio el hilo hasta lo que se le entregó (`tomado.hilo_visto`).
    Se marca hasta el largo que tenía el hilo al leerlo, no hasta el de ahora: una respuesta que llegó entre la
    lectura y la marca se entrega en el próximo `esperar`. Si algo falla, se entrega de nuevo (más vale repetir)."""
    for c in entregadas:
        n = len(c.get("hilo") or [])

        def aplicar(f, n=n):
            t = f.get("tomado")
            if f.get("estado") != "en-trabajo" or not isinstance(t, dict) or t.get("por") != por:
                return "ok", False
            if isinstance(t.get("hilo_visto"), int) and t["hilo_visto"] >= n:
                return "ok", False
            t["hilo_visto"] = n
            return "ok", True
        with contextlib.suppress(Fallo):
            mutar(ctx, c["id"], aplicar, tocar_actualizado=False)


# ───────────────────────── mutación con candado ─────────────────────────

def validar_cb(cid: str) -> str:
    if not ID_CB.match(cid or ""):
        raise Fallo(2, f"identificador de comentario inválido: {cid!r}")
    return cid


def mutar(ctx: Ctx, cid: str, fn, tocar_actualizado: bool = True):
    """Con el candado: lee el comentario, aplica fn(c) -> (mensaje, escribir) y lo escribe."""
    ruta = ctx.cb / "comentarios" / f"{cid}.json"
    if not ruta.exists():
        raise Fallo(4, f"{cid} no existe")
    with candado(ctx.cb):
        try:
            c = leer_json(ruta)
        except FileNotFoundError:
            raise Fallo(4, f"{cid} no existe")
        msg, escribir = fn(c)
        if escribir:
            if tocar_actualizado:
                c["actualizado"] = iso()
            escribir_json(ruta, c)
    return msg, c


def registrar_estado(c: dict, estado: str, rol: str, por: str, nota: str | None = None) -> None:
    reg = {"estado": estado, "fecha": iso(), "rol": rol, "por": por}
    if nota:
        reg["nota"] = nota
    c.setdefault("historial", []).append(reg)
    c["estado"] = estado


def validar_item(item):
    if item is not None and not ID_ITEM.match(item):
        raise Fallo(2, f"--item inválido: {item!r} (forma BL-NNN)")


def expandir_commit(ctx: Ctx, h, repo=None):
    if h is None:
        return None
    if re.fullmatch(r"[0-9a-f]{40}", h):
        return h
    r = subprocess.run(["git", "-C", str(repo or ctx.repo), "rev-parse", "--verify", "--quiet", f"{h}^{{commit}}"],
                       capture_output=True, text=True)
    if r.returncode != 0 or not re.fullmatch(r"[0-9a-f]{40}", r.stdout.strip()):
        raise Fallo(2, f"--commit no es un commit conocido: {h!r}")
    return r.stdout.strip()


# ───────────────────────── comandos ─────────────────────────

def cmd_esperar(args) -> int:
    ctx = Ctx(args)
    por = validar_orq(args.por)
    ctx.latido(por)
    t0 = ultimo = time.monotonic()
    cache = {}
    while True:
        atender_pings(ctx.cb, por)
        ahora, rs = envios_de(ctx, cache)
        resp = respuestas_de(ctx, por, cache)
        apr = _apr().pendientes_de(ctx)
        if ahora or rs or resp or apr:
            lin, res = formatos(ctx)
            emitir(ctx, texto_envios(ahora, rs, lin, resp, apr), json_envios(ahora, rs, res, resp, apr))
            marcar_entregadas(ctx, resp, por)          # después de imprimir: si algo falla, se repite, no se pierde
            return 0
        trans = time.monotonic() - t0
        if args.tiempo is not None and trans >= args.tiempo:
            raise Fallo(5, f"sin envíos tras {args.tiempo:g} s")
        pausa = args.intervalo if args.tiempo is None else min(args.intervalo, max(0.0, args.tiempo - trans))
        time.sleep(pausa)
        if time.monotonic() - ultimo >= LATIDO_CADA_S:
            ctx.latido(por)
            ultimo = time.monotonic()


def _grupos_extra(cb: Path, filtro=None):
    cs = [c for c in comentarios(cb) if filtro is None or filtro(c)]
    trab = [c for c in cs if c.get("estado") == "en-trabajo"]
    esp = [c for c in cs if espera_al_builder(c)]
    return trab, esp


def otros_destinos(ctx: Ctx, vida_min: float = 30) -> list:
    """Pendientes de entrega que esta sesión no atiende, por destino, y qué sesiones vivas los atienden."""
    cs, rs, pants = comentarios(ctx.cb), rondas(ctx.cb), pantallas(ctx.cb)
    cuenta = {}
    for c in cs:
        if es_pendiente(c, rs) and not ctx.le_toca(c, pants):
            o = ctx.origen(c, pants)
            cuenta[o] = cuenta.get(o, 0) + 1
    vivas = sesiones_vivas(ctx.cb, vida_min)
    salida = []
    for o in sorted(cuenta, key=lambda x: (x is None, x or "")):
        por_destino = sorted(i for i, at in vivas if at is None or o in at or (o == "contexto" and None in at))
        salida.append({"origen": o, "pendientes": cuenta[o], "atendido_por": por_destino})
    return salida


def cmd_pendientes(args) -> int:
    ctx = Ctx(args)
    if args.por:
        ctx.latido(validar_orq(args.por))
    ahora, rs = envios_de(ctx)
    lin, res = formatos(ctx)
    resp = respuestas_de(ctx, args.por or None)
    apr = _apr().pendientes_de(ctx)
    if args.camino == "ahora":
        rs = []
    elif args.camino == "ronda":
        ahora = []
    if args.camino:                      # las respuestas y las aprobaciones no son ni «ahora» ni «ronda»
        resp, apr = [], []
    hay = bool(ahora or rs or resp or apr)
    texto = texto_envios(ahora, rs, lin, resp, apr) if hay else "sin pendientes"
    datos = json_envios(ahora, rs, res, resp, apr)
    if args.todos:
        pants = pantallas(ctx.cb)
        trab, esp = _grupos_extra(ctx.cb, None if ctx.atiende is None else (lambda c: ctx.le_toca(c, pants)))
        texto += "\n\nen trabajo:" if trab else "\n\nen trabajo: ninguno"
        for c in trab:
            t = c.get("tomado") or {}
            texto += (f"\n{c['id']} · tomado por {t.get('por')} ({hace(t.get('fecha'))}) · "
                      f"agente {t.get('agente') or '—'} · ítem {c.get('item') or '—'}")
        texto += "\n\nesperan al builder:" if esp else "\n\nesperan al builder: ninguno"
        for c in esp:
            texto += f"\n{c['id']} · {c['estado']} · «{' '.join((c.get('texto') or '').split())[:60]}»"
        datos["en_trabajo"] = [dict(res(c), tomado=c.get("tomado")) for c in trab]
        datos["esperan_al_builder"] = [res(c) for c in esp]
    if ctx.contexto and ctx.atiende is not None:
        otros = otros_destinos(ctx)
        datos["otros_destinos"] = otros
        if otros:
            texto += "\n\notros destinos: " + " · ".join(f"{o['origen'] or 'producto'} {o['pendientes']}" for o in otros)
    emitir(ctx, texto, datos)
    return 0


def cmd_ver(args) -> int:
    ctx = Ctx(args)
    cid = validar_cb(args.id)
    if args.por:
        ctx.latido(validar_orq(args.por))
    try:
        c = leer_json(ctx.cb / "comentarios" / f"{cid}.json")
    except FileNotFoundError:
        rama = (H.estado_tablero(ctx.hogar) or {}).get("rama") if ctx.contexto else None
        raise Fallo(4, f"{cid} no existe" + (f" en la rama {rama} del tablero" if rama else ""))
    a, cx = c.get("ancla") or {}, c.get("contexto") or {}
    pant = None
    if a.get("pantalla") and isinstance(a["pantalla"], str) and ID_PANTALLA.match(a["pantalla"]):
        with contextlib.suppress(FileNotFoundError):
            pant = leer_json(ctx.cb / "pantallas" / f"{a['pantalla']}.json")
    copia = cx.get("copia")
    if not (isinstance(copia, str) and COPIA_RE.match(copia)):
        copia = None      # solo la forma `copias/CB-….html`: nada fuera del tablero
    copia_abs = str((ctx.cb / copia).resolve()) if copia else None
    copia_falta = ctx.contexto and bool(copia_abs) and not Path(copia_abs).exists()   # en respaldo, como siempre
    origen = ctx.origen(c, {a["pantalla"]: pant} if pant else {})
    repo_origen = ctx.repo_de(origen) if ctx.contexto else ctx.repo
    if ctx.json:
        d = dict(c)
        d["copia_absoluta"] = None if copia_falta else copia_abs
        d["pantalla"] = pant
        d["origen"] = origen
        d["repo_origen"] = str(repo_origen) if repo_origen else None
        emitir(ctx, "", d)
        return 0
    L = [f"{cid} · {c.get('camino')} · {c.get('estado')} · autor {c.get('autor')} · {c.get('creado')}",
         f"«{c.get('texto')}»", ""]
    L.append(f"Ancla: {a.get('tipo')}" + (f" · {a['pantalla']}" + (f"@{a['tamano']}" if a.get("tamano") else "")
                                         if a.get("pantalla") else ""))
    for k in ("conexion", "flujo", "selector", "etiqueta", "texto", "html", "caja"):
        if a.get(k) not in (None, ""):
            L.append(f"  {k}: {a[k]}")
    if a.get("cerca"):
        L.append(f"  cerca: {json.dumps(a['cerca'], ensure_ascii=False)}")
    f = a.get("fuente")
    if f:
        L.append(f"  código: {f.get('archivo')}:{f.get('linea')}:{f.get('columna')}")
    if pant:
        est = pant.get("estado") or {}
        o = pant.get("origen") or {}
        L.append(f"Pantalla: {pant.get('nombre')} · origen {o.get('tipo')} {o.get('valor')} · estado {est.get('nombre')}")
        if est.get("pasos"):
            L.append(f"  pasos para llegar: {json.dumps(est['pasos'], ensure_ascii=False)}")
        if est.get("reproducible") is False:
            L.append(f"  no reproducible: {est.get('nota')}")
        if pant.get("archivos"):
            L.append(f"  archivos: {', '.join(pant['archivos'])}")
        if a.get("tipo") == "conexion":
            for cn in pant.get("conexiones") or []:
                if cn.get("id") == a.get("conexion"):
                    L.append(f"  conexión: {json.dumps(cn, ensure_ascii=False)}")
    elif a.get("pantalla"):
        L.append(f"Pantalla {a['pantalla']}: no hay archivo en pantallas/")
    if ctx.contexto:
        L.append(f"Origen: {nombre_destino(origen)}" + (f" · repo {repo_origen}" if repo_origen else " · repo no resuelto en esta máquina")
                 + (f" · trabajo {c.get('trabajo') or '—'}" if origen in ("contexto", None) else ""))
    L.append(f"Contexto: rama {cx.get('rama')} · commit {cx.get('commit')} · "
             + ("CON CAMBIOS SIN COMMITEAR (manda la copia)" if cx.get("sucio") else "sin cambios sin commitear")
             + f" · carril {cx.get('carril') or 'base'} · url {cx.get('url')}")
    if cx.get("vista"):
        L.append(f"  vista: {json.dumps(cx['vista'])}")
    if copia_falta:
        L.append("Copia: la copia se hizo en otra máquina")
    elif copia_abs:
        L.append(f"Copia: {copia_abs}" + ("" if Path(copia_abs).exists() else " (el archivo no está)"))
    else:
        L.append("Copia: no hay" + (f" ({cx['copia_error']})" if cx.get("copia_error") else ""))
    v = c.get("vigencia") or {}
    L.append(f"Vigencia: {v.get('marca')} (revisada {v.get('revisado')} contra {v.get('commit')})"
             + (f" {json.dumps(v['detalle'])}" if v.get("detalle") else ""))
    t = c.get("tomado")
    L.append("Tomado: " + (f"{t.get('por')} {hace(t.get('fecha'))} · agente {t.get('agente') or '—'}" if t else "nadie"))
    L.append(f"Ítem: {c.get('item') or '—'} · ronda: {c.get('ronda') or '—'}")
    L.append("Hilo:" + ("" if c.get("hilo") else " (vacío)"))
    for h in c.get("hilo") or []:
        L.append(f"  [{h.get('fecha')}] {h.get('rol')} {h.get('por')}: {h.get('texto')}"
                 + (f" (commit {h['commit']})" if h.get("commit") else ""))
    emitir(ctx, "\n".join(L), None)
    return 0


def cmd_tomar(args) -> int:
    ctx = Ctx(args)
    por = validar_orq(args.por)
    validar_item(args.item)
    ctx.latido(por)
    rs = rondas(ctx.cb)
    pants = pantallas(ctx.cb)
    resultados, codigo = [], 0
    for cid in args.ids:
        validar_cb(cid)

    def aplicar_para(cid):
        def aplicar(c):
            t, e = c.get("tomado"), c.get("estado")
            destino = ctx.origen(c, pants)
            if not ctx.le_toca(c, pants):
                quien = ("una sesión de contexto" if destino in ("contexto", None)
                         else f"el orquestador del repo de {destino}")
                raise Fallo(3, f"{cid} es de {nombre_destino(destino) if destino else 'contexto'}: lo toma {quien}")
            if args.item and destino in ("contexto", None) and ctx.contexto:
                raise Fallo(2, f"{cid} va a contexto: no tiene ítem de backlog; usa --trabajo")
            if args.trabajo and not (ctx.contexto and destino in ("contexto", None)):
                raise Fallo(2, f"{cid} va a una app: usa --item, no --trabajo")
            if t:
                if e == "en-trabajo" and t.get("por") == por:
                    cambio = False
                    if args.agente and t.get("agente") != args.agente:
                        t["agente"], cambio = args.agente, True
                    if args.item and c.get("item") != args.item:
                        c["item"], cambio = args.item, True
                    if args.trabajo and c.get("trabajo") != args.trabajo:
                        c["trabajo"], cambio = args.trabajo, True
                    return "tomado" + ("" if cambio else " (sin cambios)"), cambio
                if e == "en-trabajo" and args.retomar:
                    previo = t.get("por")
                    c["tomado"] = {"por": por, "fecha": iso(), "agente": args.agente, "hilo_visto": len(c.get("hilo") or [])}
                    registrar_estado(c, "en-trabajo", "orquestador", por, f"retomado de {previo}")
                    if args.item:
                        c["item"] = args.item
                    if args.trabajo:
                        c["trabajo"] = args.trabajo
                    return f"tomado (retomado de {previo})", True
                raise Fallo(3, f"{cid} ya lo tomó {t.get('por')} ({hace(t.get('fecha'))})")
            if e not in ("enviado", "reabierto"):
                raise Fallo(3, f"{cid} no se puede tomar: está {e}")
            if e == "enviado" and c.get("camino") == "ronda" and not (c.get("ronda") and c["ronda"] in rs):
                raise Fallo(3, f"{cid} es de una ronda que aún no está completa")
            c["tomado"] = {"por": por, "fecha": iso(), "agente": args.agente, "hilo_visto": len(c.get("hilo") or [])}
            if args.item:
                c["item"] = args.item
            if args.trabajo:
                c["trabajo"] = args.trabajo
            registrar_estado(c, "en-trabajo", "orquestador", por)
            return "tomado", True
        return aplicar

    for cid in args.ids:
        try:
            msg, _ = mutar(ctx, cid, aplicar_para(cid))
            resultados.append({"id": cid, "resultado": "tomado", "detalle": msg})
            lin = f"{cid} {msg}"
        except Fallo as e:
            if e.codigo == 4:
                codigo = 4
            elif e.codigo == 3 and codigo != 4:
                codigo = 3
            elif e.codigo not in (3, 4):
                raise
            resultados.append({"id": cid, "resultado": "no-existe" if e.codigo == 4 else "conflicto",
                               "detalle": e.mensaje})
            lin = e.mensaje if e.mensaje.startswith(cid) else f"{cid} {e.mensaje}"
        resultados[-1]["linea"] = lin
    emitir(ctx, "\n".join(r["linea"] for r in resultados), {"resultados": [
        {k: v for k, v in r.items() if k != "linea"} for r in resultados]})
    return codigo


def _estado_dict(c):
    return {"id": c["id"], "estado": c.get("estado"), "camino": c.get("camino"), "item": c.get("item"),
            "tomado": c.get("tomado")}


def cmd_responder(args) -> int:
    ctx = Ctx(args)
    cid = validar_cb(args.id)
    texto = (args.texto or "").strip()
    if not texto:
        raise Fallo(2, "el texto de la respuesta no puede estar vacío")
    por = args.por.strip() if args.por else ""
    if not por:
        raise Fallo(2, "falta --por")
    if args.rol == "orquestador":
        ctx.latido(validar_orq(por))
    repo = None
    if ctx.contexto and args.commit:
        with contextlib.suppress(FileNotFoundError, Fallo):
            c0 = leer_json(ctx.cb / "comentarios" / f"{cid}.json")
            repo = ctx.repo_de(ctx.origen(c0, pantallas(ctx.cb)))
    commit = expandir_commit(ctx, args.commit, repo)

    def aplicar(c):
        if args.estado and c.get("estado") != "en-trabajo":
            raise Fallo(3, f"{cid} está {c.get('estado')}: solo se pasa a {args.estado} desde en-trabajo")
        h = {"fecha": iso(), "rol": args.rol, "por": por, "texto": texto}
        if commit:
            h["commit"] = commit
        c.setdefault("hilo", []).append(h)
        if args.estado:
            registrar_estado(c, args.estado, args.rol, por)
        return "ok", True

    _, c = mutar(ctx, cid, aplicar)
    emitir(ctx, f"{cid} {c['estado']}" + (" · respuesta anotada" if not args.estado else ""), _estado_dict(c))
    return 0


def cmd_mover(args) -> int:
    ctx = Ctx(args)
    cid = validar_cb(args.id)
    est = args.estado
    por = (args.por or "").strip()
    if not por:
        raise Fallo(2, "falta --por")
    validar_item(args.item)
    if args.rol == "orquestador":
        ctx.latido(validar_orq(por))
    nota = (args.nota or "").strip()
    if est not in ("resuelto", "ya-no-aplica", "borrador", "en-trabajo", "enviado", "reabierto", "verificado"):
        raise Fallo(2, f"estado desconocido: {est!r}")
    if est == "borrador" and args.camino != "ronda":
        raise Fallo(2, "devolver a borrador exige --camino ronda")
    if args.camino and est != "borrador":
        raise Fallo(2, "--camino solo se usa al devolver a la ronda (estado borrador)")

    def aplicar(c):
        actual = c.get("estado")
        if est == actual and args.item and est not in ("enviado", "reabierto", "verificado"):
            c["item"] = args.item          # solo ítem, sin cambio de estado
            return "ok", True
        if est in PROHIBIDOS:
            raise Fallo(2, f"{est} no se puede dejar con este comando"
                        + (" (usa tomar)" if est == "en-trabajo" else " (lo marca solo el builder en el visor)"))
        if not nota:
            raise Fallo(2, "--nota es obligatoria para este cambio de estado")
        if est == "borrador":
            if args.rol != "orquestador":
                raise Fallo(3, "solo el orquestador devuelve un comentario a la ronda")
            if actual not in ("enviado", "en-trabajo"):
                raise Fallo(3, f"{cid} está {actual}: solo se devuelve desde enviado o en-trabajo")
            c["camino"], c["ronda"], c["tomado"] = "ronda", None, None
            c.setdefault("hilo", []).append({"fecha": iso(), "rol": "orquestador", "por": por, "texto": nota})
            registrar_estado(c, "borrador", "orquestador", por, nota)
        else:
            if actual != "en-trabajo":
                raise Fallo(3, f"{cid} está {actual}: solo se pasa a {est} desde en-trabajo")
            c.setdefault("hilo", []).append({"fecha": iso(), "rol": args.rol, "por": por, "texto": nota})
            registrar_estado(c, est, args.rol, por)
        if args.item:
            c["item"] = args.item
        return "ok", True

    _, c = mutar(ctx, cid, aplicar)
    emitir(ctx, f"{cid} {c['estado']}", _estado_dict(c))
    return 0


# ───────────────────────── puesta al día ─────────────────────────

def glob_re(patron: str):
    p, i, out = patron.lstrip("./"), 0, ""
    if p.endswith("/"):
        p += "**"
    while i < len(p):
        if p.startswith("**/", i):
            out += "(?:.*/)?"
            i += 3
        elif p.startswith("**", i):
            out += ".*"
            i += 2
        elif p[i] == "*":
            out += "[^/]*"
            i += 1
        elif p[i] == "?":
            out += "[^/]"
            i += 1
        else:
            out += re.escape(p[i])
            i += 1
    return re.compile("^" + out + "$")


def cruza(archivos, cambiados) -> bool:
    res = [glob_re(a) for a in archivos]
    return any(r.match(f) for r in res for f in cambiados)


EXT_UI = {".astro", ".tsx", ".jsx", ".vue", ".svelte", ".html", ".css", ".scss", ".sass", ".less", ".hbs", ".ejs"}
DIR_UI = {"pages", "components", "layouts", "views", "templates", "styles"}


def parece_interfaz(f: str) -> bool:
    if f.startswith(("creative-board/", "backlog/", ".git/")) or "node_modules/" in f:
        return False
    p = Path(f)
    return p.suffix in EXT_UI or bool(DIR_UI & set(p.parts[:-1]))


def estado_mapa(ctx: Ctx, pants: dict, hasta: str | None, origen_id: str | None = None):
    """Bloque 2: commits desde la última sincronización y pantallas afectadas. Con el hogar en contexto, por origen:
    sus pantallas, su repo y `sincronizado_origenes[origen]`."""
    ruta = ctx.cb / "mapa.json"
    if not ruta.exists():
        return {"desde": None, "hasta": hasta, "commits": 0, "pantallas_afectadas": [], "archivos_sin_pantalla": [],
                "pantallas_sin_archivos": [], "nota": "no hay mapa.json"}
    mapa = leer_json(ruta)
    repo = ctx.repo_de(origen_id) if ctx.contexto else ctx.repo
    if ctx.contexto:
        propias = {i: p for i, p in pants.items() if H.origen_de_pantalla(p, ctx.hogar) == origen_id}
        sinc = (mapa.get("sincronizado_origenes") or {}).get(origen_id)
    else:
        propias, sinc = pants, mapa.get("sincronizado")
    vivas = {i: p for i, p in propias.items() if not p.get("retirada")}
    sin_arch = sorted(i for i, p in vivas.items() if not p.get("archivos"))
    r = {"desde": None, "hasta": hasta, "commits": 0, "pantallas_afectadas": [], "archivos_sin_pantalla": [],
         "pantallas_sin_archivos": sin_arch}
    if repo is None:
        r["nota"] = f"el repo del origen «{origen_id}» no está en esta máquina: no se compara"
        return r
    if not sinc or not sinc.get("commit"):
        r["nota"] = "el mapa aún no se sincronizó: no se compara" if not ctx.contexto else \
            f"el origen «{origen_id}» aún no se sincronizó: no se compara"
        return r
    r["desde"] = sinc["commit"]
    if not hasta:
        r["nota"] = "no se encontró la rama principal: no se compara"
        return r
    salida = git(repo, "log", "--no-merges", "--format=%H%x1f%s", f"{sinc['commit']}..{hasta}", check=False)
    if not salida and git(repo, "rev-parse", "--verify", "--quiet", f"{sinc['commit']}^{{commit}}", check=False) == "":
        r["nota"] = "el commit sincronizado no existe en el repo: no se compara"
        return r
    commits = [l.split("\x1f", 1) for l in salida.splitlines() if l]
    r["commits"] = len(commits)
    todos, afect = set(), {}
    for h, asunto in commits:
        fs = [f for f in git(repo, "diff-tree", "--no-commit-id", "--name-only", "-r", "--root", h,
                             check=False).splitlines() if f]
        todos.update(fs)
        for i, p in vivas.items():
            if p.get("archivos") and cruza(p["archivos"], fs):
                afect.setdefault(i, []).append({"commit": h, "asunto": asunto})
    r["pantallas_afectadas"] = [{"id": i, "commits": afect[i]} for i in sorted(afect)]
    cubiertos = [a for p in vivas.values() for a in (p.get("archivos") or [])]
    r["archivos_sin_pantalla"] = sorted(f for f in todos if parece_interfaz(f) and not cruza(cubiertos, [f]))
    return r


def vigencia_nueva(c: dict, pants: dict, cambiados_desde, hasta):
    """Marca sin navegador (contrato §5.5) o None si debe quedar como está."""
    a = c.get("ancla") or {}
    marca = (c.get("vigencia") or {}).get("marca")
    if a.get("tipo") == "lienzo":
        return "vigente"
    p = pants.get(a.get("pantalla"))
    if p is None or p.get("retirada"):
        return "ancla-perdida"
    if a.get("tipo") == "conexion" and not any(x.get("id") == a.get("conexion") for x in p.get("conexiones") or []):
        return "ancla-perdida"
    if marca in ("cambio", "ancla-perdida"):
        return None                       # lo fijó el visor con un navegador: no se degrada
    if not p.get("archivos"):
        return "por-revisar"
    ref = (c.get("vigencia") or {}).get("commit")
    cambiados = cambiados_desde(ref)
    if cambiados is None:
        return "por-revisar"
    archivos = list(p["archivos"])
    f = a.get("fuente") or {}
    if f.get("archivo"):
        archivos.append(f["archivo"])
    if cruza(archivos, cambiados):
        return "por-revisar"
    return "vigente" if marca != "por-revisar" else None


def _commit_principal(repo: Path | None, rama: str | None) -> str | None:
    if repo is None:
        return None
    for ref in ([rama] if rama else []) + ["HEAD"]:
        h = git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", check=False).strip()
        if h:
            return h
    return None


def cmd_puesta_al_dia(args) -> int:
    ctx = Ctx(args)
    por = validar_orq(args.por)
    ctx.latido(por)
    cs, rs, pants = comentarios(ctx.cb), rondas(ctx.cb), pantallas(ctx.cb)
    lin, res = formatos(ctx)
    suyos = [c for c in cs if ctx.le_toca(c, pants)]

    # 1. Sin atender (de lo que esta sesión atiende)
    pend = [c for c in suyos if es_pendiente(c, rs)]
    propios, vivos, huerf = [], [], []
    ajenos = []   # (comentario, orquestador, tiene señal reciente)
    for c in suyos:
        t = c.get("tomado")
        if c.get("estado") != "en-trabajo" or not t:
            continue
        if t.get("por") == por:
            propios.append(c)
            continue
        ajenos.append((c, t.get("por"), _latido_fresco(ctx.cb, t.get("por"), args.vida_min)))
    # Sin señal reciente: ping antes de dar por muerta a la otra sesión. Nunca se retoma solo.
    sin_senal = {o for _, o, ok in ajenos if not ok and o and ID_ORQ.match(str(o))}
    respondieron = pinguear(ctx.cb, por, sin_senal, args.vida_min, args.ping_espera)
    for c, o, ok in ajenos:
        (vivos if ok or o in respondieron else huerf).append(c)
    resp = respuestas_de(ctx, por)                    # respuestas de la persona a comentarios que esta sesión tiene tomados
    apr_pend = _apr().pendientes_de(ctx)
    apr_prop = [a for a in _apr().listar(ctx.cb) if a.get("estado") == "tomada"
                and (a.get("tomada") or {}).get("por") == por and _apr().le_toca(ctx, a)]
    tablero = H.estado_tablero(ctx.hogar) if ctx.contexto else None
    otros = otros_destinos(ctx, args.vida_min) if ctx.contexto and ctx.atiende is not None else []

    # 2. Mapa contra código: uno por origen que la sesión atiende
    if ctx.contexto:
        todos = H.cargar_origenes(ctx.hogar)
        ids = [i for i in (ctx.atiende if ctx.atiende is not None else list(todos)) if i is not None]
    else:
        ids = [None]
    mapas, hasta_de, ref = {}, {}, ctx.principal
    for oid in ids:
        if ctx.contexto:
            o = H.cargar_origenes(ctx.hogar)[oid]
            hasta_de[oid] = _commit_principal(o.repo, None if oid == "contexto" else o.rama)
            ref = o.rama or "main"
        else:
            hasta_de[oid] = _commit_principal(ctx.repo, ctx.principal)
        mapas[oid] = estado_mapa(ctx, pants, hasta_de[oid], oid)

    # 3. Vigencia
    memo = {}

    def cambiados_para(oid):
        hasta, repo = hasta_de.get(oid), (ctx.repo_de(oid) if ctx.contexto else ctx.repo)
        if oid not in hasta_de and ctx.contexto:
            o = H.cargar_origenes(ctx.hogar).get(oid)
            hasta = _commit_principal(repo, None if oid == "contexto" else (o.rama if o else None))
            hasta_de[oid] = hasta

        def cambiados_desde(commit):
            if not commit or not hasta or repo is None:
                return None
            if (oid, commit) not in memo:
                ok = git(repo, "rev-parse", "--verify", "--quiet", f"{commit}^{{commit}}", check=False)
                memo[(oid, commit)] = ([f for f in git(repo, "diff", "--name-only", commit, hasta, check=False).splitlines() if f]
                                       if ok else None)
            return memo[(oid, commit)]
        return cambiados_desde, hasta

    cambios = []
    for c in cs:
        if c.get("estado") not in ABIERTOS and not espera_al_builder(c):
            continue
        oid = ctx.origen(c, pants) if ctx.contexto else None
        cambiados_desde, hasta = cambiados_para(oid)
        nueva = vigencia_nueva(c, pants, cambiados_desde, hasta)
        antes = (c.get("vigencia") or {}).get("marca")
        if nueva is None or nueva == antes:
            continue

        def aplicar(fresco, nueva=nueva, hasta=hasta):
            fresco["vigencia"] = {"marca": nueva, "revisado": iso(), "commit": hasta or (fresco.get("vigencia") or {}).get("commit")}
            return "ok", True
        mutar(ctx, c["id"], aplicar, tocar_actualizado=False)
        cambios.append({"id": c["id"], "antes": antes, "ahora": nueva})

    mapa = mapas[ids[0]] if ids else {"desde": None, "hasta": None, "commits": 0, "pantallas_afectadas": [],
                                      "archivos_sin_pantalla": [], "pantallas_sin_archivos": []}
    n_commits = sum(m["commits"] for m in mapas.values())
    n_afect = sum(len(m["pantallas_afectadas"]) for m in mapas.values())
    datos = {"sin_atender": {"pendientes": [res(c) for c in pend], "propios": [res(c) for c in propios],
                             "ajenos_vivos": [res(c) for c in vivos], "huerfanos": [res(c) for c in huerf],
                             "respuestas": [json_respuesta(c, res) for c in resp],
                             "aprobaciones_pendientes": apr_pend, "aprobaciones_propias": apr_prop},
             "mapa": mapa, "vigencia": cambios}
    if ctx.contexto:
        datos["tablero"] = tablero
        datos["mapas"] = {oid: m for oid, m in mapas.items()}
        datos["otros_destinos"] = otros
        if len(ids) != 1:
            del datos["mapa"]
    L = [f"puesta al día · sin atender: {len(pend)} pendientes, {len(propios)} propios, {len(vivos)} ajenos vivos, "
         f"{len(huerf)} huérfanos, {len(resp)} respuestas sin entregar, {len(apr_pend) + len(apr_prop)} aprobaciones · "
         f"mapa: {n_commits} commits, {n_afect} pantallas afectadas"
         f" · vigencia: {len(cambios)} cambiaron de marca",
         "", "1. Sin atender"]
    if tablero:
        L.append(f"  tablero: rama {tablero['rama']} · {tablero['sucio']} archivos sin commitear")
    for titulo, lista in (("pendientes de entrega (entrégalos)", pend), ("propios en trabajo (vuelve a entregarlos)", propios),
                          ("ajenos vivos (no los toques)", vivos), ("huérfanos (retómalos con tomar --retomar)", huerf)):
        L.append(f"  {titulo}:" + ("" if lista else " ninguno"))
        L += [f"    {lin(c)}" for c in lista]
    L.append("  respuestas de la persona sin entregar (pásalas al agente):" + ("" if resp else " ninguna"))
    for c in resp:
        L += [f"    {x}" for x in lineas_respuesta(c, completo=False)]
    L.append("  aprobaciones de carril:" + ("" if apr_pend or apr_prop else " ninguna"))
    L += [f"    {_apr().linea(a)} · pedida (tómala)" for a in apr_pend]
    L += [f"    {_apr().linea(a)} · tomada por ti (intégrala y resuélvela)" for a in apr_prop]
    for o in otros:
        quien = ", ".join(o["atendido_por"]) if o["atendido_por"] else "nadie lo atiende"
        L.append(f"  otros destinos: {nombre_destino(o['origen'])} {o['pendientes']} pendientes ({quien})")
    L += ["", "2. Mapa contra código"]
    for oid, m in mapas.items():
        pre = f"[{oid}] " if ctx.contexto else ""
        if m.get("nota"):
            L.append(f"  {pre}{m['nota']}")
        else:
            rama = (H.cargar_origenes(ctx.hogar)[oid].rama or "main") if ctx.contexto else ref
            L.append(f"  {pre}{m['commits']} commits en {rama} desde {m['desde'][:7]}")
        for pa in m["pantallas_afectadas"]:
            L.append(f"  {pre}{pa['id']}: " + "; ".join(f"{x['commit'][:7]} {x['asunto']}" for x in pa["commits"]))
        if m["archivos_sin_pantalla"]:
            L.append(f"  {pre}archivos de interfaz sin pantalla: " + ", ".join(m["archivos_sin_pantalla"]))
        if m["pantallas_sin_archivos"]:
            L.append(f"  {pre}pantallas sin `archivos` (no se pueden evaluar): " + ", ".join(m["pantallas_sin_archivos"]))
    L += ["", "3. Vigencia"]
    L += [f"  {x['id']}: {x['antes']} → {x['ahora']}" for x in cambios] or ["  sin cambios de marca"]
    emitir(ctx, "\n".join(L), datos)
    return 0


# ───────────────────────── argumentos ─────────────────────────

def _envolver(fn):
    def run(args) -> int:
        try:
            return fn(args)
        except Fallo as e:
            sys.stderr.write(f"cb: {e.mensaje}\n")
            return e.codigo
        except KeyboardInterrupt:
            return 130
    return run


def _globales(p, sub: bool) -> None:
    """Opciones globales. En un subcomando valen en cualquier posición sin pisar las del analizador padre."""
    d = argparse.SUPPRESS if sub else None
    p.add_argument("--dir", default=d, help="carpeta creative-board/ (por defecto, la del checkout principal)")
    p.add_argument("--perfil", default=d, help="perfil (por defecto, backlog/PERFIL.md del checkout principal)")
    p.add_argument("--repo", default=d, help="repo de código desde el que se invoca (por defecto, el de la carpeta actual)")
    p.add_argument("--origen", action="append", default=d, help="orígenes que atiende esta sesión (repetible)")
    p.add_argument("--json", action="store_true", default=argparse.SUPPRESS if sub else False,
                   help="salida como un objeto JSON")


def registrar(subcomandos) -> list:
    """Agrega los comandos del canal a `subcomandos` (resultado de add_subparsers()). Devuelve sus nombres."""
    def nuevo(nombre, ayuda, fn):
        p = subcomandos.add_parser(nombre, help=ayuda, description=ayuda)
        _globales(p, True)
        p.set_defaults(func=_envolver(fn))
        return p

    p = nuevo("esperar", "Bloquea hasta el próximo envío pendiente de entrega", cmd_esperar)
    p.add_argument("--por", required=True)
    p.add_argument("--tiempo", type=float, help="segundos máximos; sin él, espera sin límite")
    p.add_argument("--intervalo", type=float, default=0.5, help=argparse.SUPPRESS)

    p = nuevo("pendientes", "Lista lo que espera entrega", cmd_pendientes)
    p.add_argument("--camino", choices=["ahora", "ronda"])
    p.add_argument("--todos", action="store_true")
    p.add_argument("--por")

    p = nuevo("ver", "Muestra un comentario completo, listo para un encargo", cmd_ver)
    p.add_argument("id")
    p.add_argument("--por")

    p = nuevo("tomar", "Toma uno o más comentarios", cmd_tomar)
    p.add_argument("ids", nargs="+", metavar="CB-NNNN")
    p.add_argument("--por", required=True)
    p.add_argument("--agente")
    p.add_argument("--item")
    p.add_argument("--trabajo")
    p.add_argument("--retomar", action="store_true")

    p = nuevo("responder", "Deja una respuesta y, si corresponde, mueve el estado", cmd_responder)
    p.add_argument("id")
    p.add_argument("texto")
    p.add_argument("--rol", required=True, choices=["agente", "orquestador"])
    p.add_argument("--por", required=True)
    p.add_argument("--estado", choices=["resuelto", "ya-no-aplica"])
    p.add_argument("--commit")

    p = nuevo("mover", "Mueve el estado sin responder, o devuelve a la ronda", cmd_mover)
    p.add_argument("id")
    p.add_argument("estado")
    p.add_argument("--rol", required=True, choices=["agente", "orquestador"])
    p.add_argument("--por", required=True)
    p.add_argument("--nota")
    p.add_argument("--camino", choices=["ronda"])
    p.add_argument("--item")

    p = nuevo("puesta-al-dia", "Los tres pasos de inicio de sesión", cmd_puesta_al_dia)
    p.add_argument("--por", required=True)
    p.add_argument("--vida-min", type=float, default=30)
    p.add_argument("--ping-espera", type=float, default=PING_ESPERA_S,
                   help="segundos que espera la respuesta al ping de vida antes de dar por huérfano (0 = sin ping)")
    return ["esperar", "pendientes", "ver", "tomar", "responder", "mover", "puesta-al-dia"] + _apr().registrar(nuevo)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="cb_canal.py", description="Canal del orquestador de Creative Board.")
    _globales(ap, False)
    sub = ap.add_subparsers(dest="cmd", required=True)
    registrar(sub)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
