#!/usr/bin/env python3
"""Canal del orquestador de Creative Board.

Comandos: esperar, pendientes, ver, tomar, responder, mover, puesta-al-dia.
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

VERSION_CONOCIDA = 1
CANDADO_VENCE_S = 10
LATIDO_CADA_S = 60
PING_ESPERA_S = 10.0      # cuánto espera `puesta-al-dia` la respuesta a un ping (--ping-espera)
PING_VENCE_S = 600        # un ping más viejo que esto es basura y se limpia
NOMBRE_PING = re.compile(r"^ping-(.+)--(.+)\.json$")
ID_CB = re.compile(r"^CB-\d{4,}$")
ID_ITEM = re.compile(r"^BL-\d{3,}$")
ID_ORQ = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
NOMBRE_CB = re.compile(r"^CB-\d{4,}\.json$")
NOMBRE_R = re.compile(r"^R-\d{3,}\.json$")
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


def latido(cb: Path, por: str) -> None:
    validar_orq(por)
    d = cb / ".local" / "orquestadores"
    d.mkdir(parents=True, exist_ok=True)
    escribir_json(d / f"{por}.json", {"version": 1, "id": por, "latido": iso()})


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


def checkout_principal() -> Path:
    r = subprocess.run(["git", "worktree", "list", "--porcelain"], capture_output=True, text=True)
    if r.returncode != 0:
        raise Fallo(4, "no estás en un repo git; usa --dir")
    for linea in r.stdout.splitlines():
        if linea.startswith("worktree "):
            return Path(linea[len("worktree "):])
    raise Fallo(4, "git worktree list no devolvió el checkout principal")


# ───────────────────────── perfil (contrato §9) ─────────────────────────

def seccion(texto: str, titulo: str):
    """Líneas de la sección `## titulo` hasta el siguiente `## `; None si no existe."""
    dentro, out, hallada = False, [], False
    for l in texto.splitlines():
        if l.startswith("## "):
            if dentro:
                break
            dentro = l[3:].strip() == titulo
            hallada = hallada or dentro
            continue
        if dentro:
            out.append(l)
    return out if hallada else None


def datos_seccion(lineas) -> dict:
    d = {}
    for l in lineas:
        m = re.match(r"^\s*[-*]\s+\*\*(.+?):\*\*\s*(.*)$", l)
        if not m:
            continue
        clave, valor = m.group(1).strip(), m.group(2).strip()
        tramos = re.findall(r"`([^`]*)`", valor)
        d[clave] = tramos[0].strip() if tramos else valor.split("(")[0].strip()
    return d


def leer_perfil(ruta: Path):
    """Devuelve (cb_datos, principal). Código 4 si Creative Board no está activado."""
    try:
        texto = ruta.read_text(encoding="utf-8")
    except OSError:
        raise Fallo(4, f"no hay perfil en {ruta}: Creative Board no está activado")
    sec = seccion(texto, "Creative Board")
    if sec is None:
        raise Fallo(4, "Creative Board no está activado: el perfil no tiene la sección «Creative Board»")
    d = datos_seccion(sec)
    act = d.get("Activado", "").lower()
    if act in ("no",):
        raise Fallo(4, "Creative Board no está activado (Activado: no)")
    if act not in ("sí", "si"):
        raise Fallo(4, "el perfil no dice «Activado: sí» en la sección «Creative Board»")
    for k in ("Levantar la app", "Listar rutas"):
        if not d.get(k):
            raise Fallo(4, f"falta en el perfil, sección «Creative Board»: {k}")
    rv = seccion(texto, "Repo y verificación") or []
    principal = datos_seccion(rv).get("Rama principal") or "main"
    return d, principal


class Ctx:
    def __init__(self, args):
        dir_ = getattr(args, "dir", None)
        if dir_:
            self.cb = Path(dir_).resolve()
            self.repo = self.cb.parent
        else:
            self.repo = checkout_principal()
            self.cb = self.repo / "creative-board"
        perfil = getattr(args, "perfil", None)
        ruta = Path(perfil) if perfil else self.repo / "backlog" / "PERFIL.md"
        self.perfil, self.principal = leer_perfil(ruta)
        if not self.cb.is_dir():
            raise Fallo(4, f"no existe la carpeta {self.cb}")
        self.json = bool(getattr(args, "json", False))


def emitir(ctx: Ctx, texto: str, datos) -> None:
    sys.stdout.write(volcar(datos) if ctx.json else texto.rstrip("\n") + "\n")
    sys.stdout.flush()


# ───────────────────────── lectura de comentarios y rondas ─────────────────────────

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


def resumen(c: dict) -> dict:
    a = c.get("ancla") or {}
    return {
        "id": c.get("id"), "camino": c.get("camino"), "estado": c.get("estado"),
        "ancla_tipo": a.get("tipo"), "pantalla": a.get("pantalla"), "tamano": a.get("tamano"),
        "carril": (c.get("contexto") or {}).get("carril"), "item": c.get("item"), "texto": c.get("texto"),
    }


def donde(r: dict) -> str:
    if r["ancla_tipo"] == "lienzo" or not r["pantalla"]:
        return "—"
    if r["ancla_tipo"] == "conexion":
        return f"{r['pantalla']}#{(r.get('_conexion') or '')}".rstrip("#")
    return f"{r['pantalla']}@{r['tamano']}" if r["tamano"] else r["pantalla"]


def linea(c: dict) -> str:
    r = resumen(c)
    r["_conexion"] = (c.get("ancla") or {}).get("conexion")
    t = " ".join((r["texto"] or "").split())
    t = t if len(t) <= 60 else t[:60].rstrip() + "…"
    carril = f"carril {r['carril']}" if r["carril"] else "base"
    return f"{r['id']} · {r['camino']} · {r['ancla_tipo']} · {donde(r)} · {carril} · «{t}»"


def envios(cb: Path, cache=None):
    """(primer grupo: ahora y reabiertos, lista de rondas con sus comentarios pendientes)."""
    cs, rs = comentarios(cb, cache), rondas(cb, cache)
    pend = [c for c in cs if es_pendiente(c, rs)]
    ahora = [c for c in pend if c.get("estado") == "reabierto" or c.get("camino") != "ronda"]
    por_ronda = {}
    for c in pend:
        if c not in ahora:
            por_ronda.setdefault(c["ronda"], []).append(c)
    salida = []
    for rid in sorted(por_ronda):
        orden = (rs[rid].get("comentarios") or [])
        lista = sorted(por_ronda[rid], key=lambda c: orden.index(c["id"]) if c["id"] in orden else 10**6)
        salida.append({"id": rid, "enviada": rs[rid].get("enviada"), "comentarios": lista})
    return ahora, salida


def texto_envios(ahora, rondas_) -> str:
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
    total = len(ahora) + len(rondas_)
    out = [f"{total} envío" + ("s" if total != 1 else "") + ": " + ", ".join(partes)]
    out += [linea(c) for c in ahora]
    for r in rondas_:
        out.append(r["id"])
        out += [linea(c) for c in r["comentarios"]]
    return "\n".join(out)


def json_envios(ahora, rondas_):
    return {"ahora": [resumen(c) for c in ahora],
            "rondas": [{"id": r["id"], "enviada": r["enviada"], "comentarios": [resumen(c) for c in r["comentarios"]]}
                       for r in rondas_]}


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


def expandir_commit(ctx: Ctx, h):
    if h is None:
        return None
    if re.fullmatch(r"[0-9a-f]{40}", h):
        return h
    r = subprocess.run(["git", "-C", str(ctx.repo), "rev-parse", "--verify", "--quiet", f"{h}^{{commit}}"],
                       capture_output=True, text=True)
    if r.returncode != 0 or not re.fullmatch(r"[0-9a-f]{40}", r.stdout.strip()):
        raise Fallo(2, f"--commit no es un commit conocido: {h!r}")
    return r.stdout.strip()


# ───────────────────────── comandos ─────────────────────────

def cmd_esperar(args) -> int:
    ctx = Ctx(args)
    por = validar_orq(args.por)
    latido(ctx.cb, por)
    t0 = ultimo = time.monotonic()
    cache = {}
    while True:
        atender_pings(ctx.cb, por)
        ahora, rs = envios(ctx.cb, cache)
        if ahora or rs:
            emitir(ctx, texto_envios(ahora, rs), json_envios(ahora, rs))
            return 0
        trans = time.monotonic() - t0
        if args.tiempo is not None and trans >= args.tiempo:
            raise Fallo(5, f"sin envíos tras {args.tiempo:g} s")
        pausa = args.intervalo if args.tiempo is None else min(args.intervalo, max(0.0, args.tiempo - trans))
        time.sleep(pausa)
        if time.monotonic() - ultimo >= LATIDO_CADA_S:
            latido(ctx.cb, por)
            ultimo = time.monotonic()


def _grupos_extra(cb: Path):
    cs = comentarios(cb)
    trab = [c for c in cs if c.get("estado") == "en-trabajo"]
    esp = [c for c in cs if espera_al_builder(c)]
    return trab, esp


def cmd_pendientes(args) -> int:
    ctx = Ctx(args)
    if args.por:
        latido(ctx.cb, validar_orq(args.por))
    ahora, rs = envios(ctx.cb)
    if args.camino == "ahora":
        rs = []
    elif args.camino == "ronda":
        ahora = []
    hay = bool(ahora or rs)
    texto = texto_envios(ahora, rs) if hay else "sin pendientes"
    datos = json_envios(ahora, rs)
    if args.todos:
        trab, esp = _grupos_extra(ctx.cb)
        texto += "\n\nen trabajo:" if trab else "\n\nen trabajo: ninguno"
        for c in trab:
            t = c.get("tomado") or {}
            texto += (f"\n{c['id']} · tomado por {t.get('por')} ({hace(t.get('fecha'))}) · "
                      f"agente {t.get('agente') or '—'} · ítem {c.get('item') or '—'}")
        texto += "\n\nesperan al builder:" if esp else "\n\nesperan al builder: ninguno"
        for c in esp:
            texto += f"\n{c['id']} · {c['estado']} · «{' '.join((c.get('texto') or '').split())[:60]}»"
        datos["en_trabajo"] = [dict(resumen(c), tomado=c.get("tomado")) for c in trab]
        datos["esperan_al_builder"] = [resumen(c) for c in esp]
    emitir(ctx, texto, datos)
    return 0


def cmd_ver(args) -> int:
    ctx = Ctx(args)
    cid = validar_cb(args.id)
    if args.por:
        latido(ctx.cb, validar_orq(args.por))
    try:
        c = leer_json(ctx.cb / "comentarios" / f"{cid}.json")
    except FileNotFoundError:
        raise Fallo(4, f"{cid} no existe")
    a, cx = c.get("ancla") or {}, c.get("contexto") or {}
    pant = None
    if a.get("pantalla"):
        with contextlib.suppress(FileNotFoundError):
            pant = leer_json(ctx.cb / "pantallas" / f"{a['pantalla']}.json")
    copia = cx.get("copia")
    copia_abs = str((ctx.cb / copia).resolve()) if copia else None
    if ctx.json:
        d = dict(c)
        d["copia_absoluta"] = copia_abs
        d["pantalla"] = pant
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
    L.append(f"Contexto: rama {cx.get('rama')} · commit {cx.get('commit')} · "
             + ("CON CAMBIOS SIN COMMITEAR (manda la copia)" if cx.get("sucio") else "sin cambios sin commitear")
             + f" · carril {cx.get('carril') or 'base'} · url {cx.get('url')}")
    if cx.get("vista"):
        L.append(f"  vista: {json.dumps(cx['vista'])}")
    if copia_abs:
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
    latido(ctx.cb, por)
    rs = rondas(ctx.cb)
    resultados, codigo = [], 0
    for cid in args.ids:
        validar_cb(cid)

    def aplicar_para(cid):
        def aplicar(c):
            t, e = c.get("tomado"), c.get("estado")
            if t:
                if e == "en-trabajo" and t.get("por") == por:
                    cambio = False
                    if args.agente and t.get("agente") != args.agente:
                        t["agente"], cambio = args.agente, True
                    if args.item and c.get("item") != args.item:
                        c["item"], cambio = args.item, True
                    return "tomado" + ("" if cambio else " (sin cambios)"), cambio
                if e == "en-trabajo" and args.retomar:
                    previo = t.get("por")
                    c["tomado"] = {"por": por, "fecha": iso(), "agente": args.agente}
                    registrar_estado(c, "en-trabajo", "orquestador", por, f"retomado de {previo}")
                    if args.item:
                        c["item"] = args.item
                    return f"tomado (retomado de {previo})", True
                raise Fallo(3, f"{cid} ya lo tomó {t.get('por')} ({hace(t.get('fecha'))})")
            if e not in ("enviado", "reabierto"):
                raise Fallo(3, f"{cid} no se puede tomar: está {e}")
            if e == "enviado" and c.get("camino") == "ronda" and not (c.get("ronda") and c["ronda"] in rs):
                raise Fallo(3, f"{cid} es de una ronda que aún no está completa")
            c["tomado"] = {"por": por, "fecha": iso(), "agente": args.agente}
            if args.item:
                c["item"] = args.item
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
        latido(ctx.cb, validar_orq(por))
    commit = expandir_commit(ctx, args.commit)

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
        latido(ctx.cb, validar_orq(por))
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


def estado_mapa(ctx: Ctx, pants: dict, hasta: str | None):
    """Bloque 2: commits desde la última sincronización y pantallas afectadas."""
    ruta = ctx.cb / "mapa.json"
    if not ruta.exists():
        return {"desde": None, "hasta": hasta, "commits": 0, "pantallas_afectadas": [], "archivos_sin_pantalla": [],
                "pantallas_sin_archivos": [], "nota": "no hay mapa.json"}
    mapa = leer_json(ruta)
    vivas = {i: p for i, p in pants.items() if not p.get("retirada")}
    sin_arch = sorted(i for i, p in vivas.items() if not p.get("archivos"))
    r = {"desde": None, "hasta": hasta, "commits": 0, "pantallas_afectadas": [], "archivos_sin_pantalla": [],
         "pantallas_sin_archivos": sin_arch}
    sinc = mapa.get("sincronizado")
    if not sinc or not sinc.get("commit"):
        r["nota"] = "el mapa aún no se sincronizó: no se compara"
        return r
    r["desde"] = sinc["commit"]
    if not hasta:
        r["nota"] = "no se encontró la rama principal: no se compara"
        return r
    salida = git(ctx.repo, "log", "--no-merges", "--format=%H%x1f%s", f"{sinc['commit']}..{hasta}", check=False)
    if not salida and git(ctx.repo, "rev-parse", "--verify", "--quiet", f"{sinc['commit']}^{{commit}}", check=False) == "":
        r["nota"] = "el commit sincronizado no existe en el repo: no se compara"
        return r
    commits = [l.split("\x1f", 1) for l in salida.splitlines() if l]
    r["commits"] = len(commits)
    todos, afect = set(), {}
    for h, asunto in commits:
        fs = [f for f in git(ctx.repo, "diff-tree", "--no-commit-id", "--name-only", "-r", "--root", h,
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


def cmd_puesta_al_dia(args) -> int:
    ctx = Ctx(args)
    por = validar_orq(args.por)
    latido(ctx.cb, por)
    cs, rs, pants = comentarios(ctx.cb), rondas(ctx.cb), pantallas(ctx.cb)

    # 1. Sin atender
    pend = [c for c in cs if es_pendiente(c, rs)]
    propios, vivos, huerf = [], [], []
    ajenos = []   # (comentario, orquestador, tiene señal reciente)
    for c in cs:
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

    # 2. Mapa contra código
    ref = ctx.principal
    hasta = git(ctx.repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", check=False).strip() or \
        git(ctx.repo, "rev-parse", "--verify", "--quiet", "HEAD", check=False).strip() or None
    mapa = estado_mapa(ctx, pants, hasta)

    # 3. Vigencia
    memo = {}

    def cambiados_desde(commit):
        if not commit or not hasta:
            return None
        if commit not in memo:
            ok = git(ctx.repo, "rev-parse", "--verify", "--quiet", f"{commit}^{{commit}}", check=False)
            memo[commit] = ([f for f in git(ctx.repo, "diff", "--name-only", commit, hasta, check=False).splitlines() if f]
                            if ok else None)
        return memo[commit]

    cambios = []
    for c in cs:
        if c.get("estado") not in ABIERTOS and not espera_al_builder(c):
            continue
        nueva = vigencia_nueva(c, pants, cambiados_desde, hasta)
        antes = (c.get("vigencia") or {}).get("marca")
        if nueva is None or nueva == antes:
            continue

        def aplicar(fresco, nueva=nueva):
            fresco["vigencia"] = {"marca": nueva, "revisado": iso(), "commit": hasta or (fresco.get("vigencia") or {}).get("commit")}
            return "ok", True
        mutar(ctx, c["id"], aplicar, tocar_actualizado=False)
        cambios.append({"id": c["id"], "antes": antes, "ahora": nueva})

    datos = {"sin_atender": {"pendientes": [resumen(c) for c in pend], "propios": [resumen(c) for c in propios],
                             "ajenos_vivos": [resumen(c) for c in vivos], "huerfanos": [resumen(c) for c in huerf]},
             "mapa": mapa, "vigencia": cambios}
    L = [f"puesta al día · sin atender: {len(pend)} pendientes, {len(propios)} propios, {len(vivos)} ajenos vivos, "
         f"{len(huerf)} huérfanos · mapa: {mapa['commits']} commits, {len(mapa['pantallas_afectadas'])} pantallas afectadas"
         f" · vigencia: {len(cambios)} cambiaron de marca",
         "", "1. Sin atender"]
    for titulo, lista in (("pendientes de entrega (entrégalos)", pend), ("propios en trabajo (vuelve a entregarlos)", propios),
                          ("ajenos vivos (no los toques)", vivos), ("huérfanos (retómalos con tomar --retomar)", huerf)):
        L.append(f"  {titulo}:" + ("" if lista else " ninguno"))
        L += [f"    {linea(c)}" for c in lista]
    L += ["", "2. Mapa contra código"]
    if mapa.get("nota"):
        L.append(f"  {mapa['nota']}")
    else:
        L.append(f"  {mapa['commits']} commits en {ref} desde {mapa['desde'][:7]}")
    for pa in mapa["pantallas_afectadas"]:
        L.append(f"  {pa['id']}: " + "; ".join(f"{x['commit'][:7]} {x['asunto']}" for x in pa["commits"]))
    if mapa["archivos_sin_pantalla"]:
        L.append("  archivos de interfaz sin pantalla: " + ", ".join(mapa["archivos_sin_pantalla"]))
    if mapa["pantallas_sin_archivos"]:
        L.append("  pantallas sin `archivos` (no se pueden evaluar): " + ", ".join(mapa["pantallas_sin_archivos"]))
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
    return ["esperar", "pendientes", "ver", "tomar", "responder", "mover", "puesta-al-dia"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="cb_canal.py", description="Canal del orquestador de Creative Board.")
    _globales(ap, False)
    sub = ap.add_subparsers(dest="cmd", required=True)
    registrar(sub)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
