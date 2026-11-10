#!/usr/bin/env python3
"""Creative Board · aprobación de un carril (contrato.md §8.1; interfaz.md §2 y §3).

La persona builder aprueba un carril desde el tablero. **El tablero no ejecuta git**: la aprobación es una solicitud
que viaja por el canal, igual que un comentario, y la recibe el orquestador del origen de ese carril. Quien integra
la rama es él, según el modo de entrega del perfil, y responde por el mismo canal.

Un archivo por solicitud en `<hogar>/.local/aprobaciones/AP-xxxx-xxxx.json` (no se versiona: habla de una rama de
esta máquina). Estados: `pedida` → `tomada` → `hecha` o `rechazada` (con motivo); `pedida` → `retirada` (la persona
se arrepiente mientras nadie la ha tomado). Un estado terminal no cambia.

Tres partes, sin dependencias fuera de la biblioteca estándar:
  1. Los archivos: leer, crear, tomar, resolver y retirar, siempre con el candado de `cb_canal`.
  2. Los comandos del orquestador: `aprobaciones`, `tomar-aprobacion`, `resolver-aprobacion`.
  3. Las rutas del visor: `POST /api/aprobaciones` y `POST /api/aprobaciones/<id>/retirar`.

`cb_canal` carga este módulo bajo demanda; este módulo importa a `cb_canal` (candado, escritura atómica, errores).
"""
from __future__ import annotations

import contextlib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cb_canal as K  # noqa: E402
import cb_hogar as H  # noqa: E402

_G = "[0-9a-hjkmnp-tv-z]{4}"
ID_AP = re.compile(r"^AP-%s-%s$" % (_G, _G))
ARCHIVO_AP = re.compile(r"^(AP-%s-%s)\.json$" % (_G, _G))
ESTADOS = ("pedida", "tomada", "hecha", "rechazada", "retirada")
ACTIVAS = ("pedida", "tomada")
CARRIL_RE = re.compile(r"^[A-Za-z0-9._/-]{1,80}$")
LIMITE_NOTA = 2000


def carpeta(cb: Path) -> Path:
    return Path(cb) / ".local" / "aprobaciones"


def validar_id(ident) -> str:
    if not isinstance(ident, str) or not ID_AP.match(ident):
        raise K.Fallo(2, f"identificador de aprobación inválido: {ident!r}")
    return ident


def listar(cb: Path, cache=None) -> list:
    """Todas las solicitudes legibles, de la más antigua a la más nueva. Una ilegible se salta y se avisa."""
    return sorted(K._listar(carpeta(cb), ARCHIVO_AP, cache), key=lambda a: (a.get("pedida") or "", a.get("id") or ""))


def leer(cb: Path, ident: str) -> dict:
    try:
        return K.leer_json(carpeta(cb) / f"{validar_id(ident)}.json")
    except FileNotFoundError:
        raise K.Fallo(4, f"{ident} no existe")


def activa(a: dict) -> bool:
    return a.get("estado") in ACTIVAS


def le_toca(ctx: "K.Ctx", a: dict) -> bool:
    """Una sesión recibe las solicitudes de los orígenes que atiende (contrato §5.8, la misma regla de los comentarios)."""
    return ctx.atiende is None or (a.get("origen") or "app") in ctx.atiende


def pendientes_de(ctx: "K.Ctx") -> list:
    """Solicitudes `pedida` de lo que esta sesión atiende: lo que `esperar` y `pendientes` entregan."""
    return [a for a in listar(ctx.cb) if a.get("estado") == "pedida" and le_toca(ctx, a)]


# ───────────────────────── escritura ─────────────────────────

def _registro(a: dict, estado: str, por: str, nota=None) -> None:
    reg = {"estado": estado, "fecha": K.iso(), "por": por}
    if nota:
        reg["nota"] = nota
    a.setdefault("historial", []).append(reg)
    a["estado"] = estado
    a["actualizado"] = reg["fecha"]


def _mutar(cb: Path, ident: str, fn) -> dict:
    """Con el candado: lee la solicitud, aplica `fn(a)` (que la cambia o lanza `Fallo`) y la escribe."""
    ruta = carpeta(cb) / f"{validar_id(ident)}.json"
    with K.candado(cb):
        try:
            a = K.leer_json(ruta)
        except FileNotFoundError:
            raise K.Fallo(4, f"{ident} no existe")
        if fn(a) is False:
            return a
        K.escribir_json(ruta, a)
    return a


def crear(cb: Path, datos: dict) -> dict:
    """Crea una solicitud `pedida`. Rechaza (3) si ese carril ya tiene una `pedida` o `tomada`: una a la vez."""
    d = carpeta(cb)
    ahora = K.iso()
    with K.candado(cb):
        d.mkdir(parents=True, exist_ok=True)
        for otra in listar(cb):
            if activa(otra) and otra.get("origen") == datos["origen"] and otra.get("carril") == datos["carril"]:
                raise K.Fallo(3, f"el carril «{datos['carril']}» ya tiene la aprobación {otra['id']} {otra['estado']}")
        a = {"version": 1, "id": None, "estado": "pedida", **datos, "pedida": ahora, "actualizado": ahora,
             "tomada": None, "cierre": None, "historial": [{"estado": "pedida", "fecha": ahora, "por": datos["autor"]}]}
        for _ in range(50):                              # al azar; si el nombre existe, otro
            a["id"] = H.nuevo_id("AP")
            if not (d / f"{a['id']}.json").exists():
                break
        else:
            raise K.Fallo(3, "no se pudo crear un identificador libre")
        K.escribir_json(d / f"{a['id']}.json", a)
    return a


def tomar(cb: Path, ident: str, por: str, permitido=None) -> tuple:
    """`pedida` → `tomada`, una sola vez. Devuelve (mensaje, solicitud). Quien la toma de nuevo y es la misma sesión
    recibe «sin cambios»; otra sesión, código 3."""
    def f(a):
        if permitido is not None and not permitido(a):
            raise K.Fallo(3, f"{ident} es de {a.get('origen')}: lo recibe el orquestador de ese repo")
        if a.get("estado") == "tomada" and (a.get("tomada") or {}).get("por") == por:
            return False
        if a.get("estado") != "pedida":
            t = a.get("tomada") or {}
            raise K.Fallo(3, f"{ident} no se puede tomar: está {a.get('estado')}"
                          + (f" (la tomó {t.get('por')} {K.hace(t.get('fecha'))})" if t.get("por") else ""))
        a["tomada"] = {"por": por, "fecha": K.iso()}
        _registro(a, "tomada", por)
    antes = leer(cb, ident)
    a = _mutar(cb, ident, f)
    return ("tomada (sin cambios)" if antes.get("estado") == "tomada" else "tomada"), a


def resolver(cb: Path, ident: str, por: str, estado: str, nota=None, commit=None, permitido=None) -> dict:
    """`tomada` → `hecha` o `rechazada`. Solo la sesión que la tomó. `rechazada` exige el motivo."""
    if estado not in ("hecha", "rechazada"):
        raise K.Fallo(2, f"estado desconocido: {estado!r} (hecha o rechazada)")
    nota = (nota or "").strip()[:LIMITE_NOTA]
    if estado == "rechazada" and not nota:
        raise K.Fallo(2, "rechazar una aprobación exige --nota con el motivo")

    def f(a):
        if permitido is not None and not permitido(a):
            raise K.Fallo(3, f"{ident} es de {a.get('origen')}: lo resuelve el orquestador de ese repo")
        if a.get("estado") != "tomada":
            raise K.Fallo(3, f"{ident} está {a.get('estado')}: solo se resuelve una aprobación tomada")
        if (a.get("tomada") or {}).get("por") != por:
            raise K.Fallo(3, f"{ident} la tomó {(a.get('tomada') or {}).get('por')}, no {por}")
        a["cierre"] = {"fecha": K.iso(), "por": por, "nota": nota or None, "commit": commit}
        _registro(a, estado, por, nota or None)
    return _mutar(cb, ident, f)


def retirar(cb: Path, ident: str, por: str) -> dict:
    """La persona retira su solicitud mientras nadie la ha tomado."""
    def f(a):
        if a.get("estado") != "pedida":
            raise K.Fallo(3, f"{ident} está {a.get('estado')}: solo se retira una aprobación que nadie ha tomado")
        a["cierre"] = {"fecha": K.iso(), "por": por, "nota": None, "commit": None}
        _registro(a, "retirada", por)
    return _mutar(cb, ident, f)


# ───────────────────────── presentación ─────────────────────────

def _resumen_txt(a: dict) -> str:
    r = a.get("resumen") or {}
    n = r.get("comentarios_abiertos", 0)
    return (f"agrega {len(r.get('agrega') or [])}, cambia {len(r.get('cambia') or [])} pantallas · "
            f"{n} comentario{'s' if n != 1 else ''} abierto{'s' if n != 1 else ''}")


def linea(a: dict) -> str:
    return (f"{a['id']} · aprobación · carril {a.get('carril')} · {a.get('origen') or 'app'} · rama {a.get('rama')} · "
            f"{_resumen_txt(a)}" + (" · CON CAMBIOS SIN COMMITEAR en el worktree" if a.get("sucio") else ""))


def linea_estado(a: dict) -> str:
    cuando = a.get("pedida")
    return f"{linea(a)} · {a.get('estado')} {K.hace(a.get('actualizado') or cuando)}"


def detalle(a: dict) -> str:
    r = a.get("resumen") or {}
    t, c = a.get("tomada"), a.get("cierre")
    L = [f"{a['id']} · {a.get('estado')} · pedida por {a.get('autor')} {K.hace(a.get('pedida'))}",
         f"Carril: {a.get('carril')} · ítem {a.get('item') or '—'} · origen {a.get('origen') or 'app'}",
         f"Rama: {a.get('rama')} (hacia {a.get('base')}) · commit {a.get('commit')}"
         + (" · el worktree tenía cambios sin commitear al pedirla" if a.get("sucio") else ""),
         f"Worktree: {a.get('worktree')}",
         f"Pantallas que agrega: {', '.join(r.get('agrega') or []) or '—'}",
         f"Pantallas que cambia: {', '.join(r.get('cambia') or []) or '—'}",
         f"Comentarios abiertos: {r.get('comentarios_abiertos', 0)}"
         + (f" ({', '.join(r.get('comentarios') or [])})" if r.get("comentarios") else ""),
         "Tomada: " + (f"{t.get('por')} {K.hace(t.get('fecha'))}" if t else "nadie")]
    if c:
        L.append(f"Cierre: {a.get('estado')} por {c.get('por')} {K.hace(c.get('fecha'))}"
                 + (f" · «{c['nota']}»" if c.get("nota") else "") + (f" · commit {c['commit']}" if c.get("commit") else ""))
    return "\n".join(L)


# ───────────────────────── comandos del orquestador ─────────────────────────

def cmd_aprobaciones(args) -> int:
    ctx = K.Ctx(args)
    if args.por:
        ctx.latido(K.validar_orq(args.por))
    if args.id:
        a = leer(ctx.cb, args.id)
        K.emitir(ctx, detalle(a), a)
        return 0
    lista = [a for a in listar(ctx.cb) if le_toca(ctx, a) and (args.todas or activa(a))]
    texto = "\n".join(linea_estado(a) for a in lista) if lista else "sin aprobaciones" + ("" if args.todas else " por atender")
    K.emitir(ctx, texto, {"aprobaciones": lista})
    return 0


def cmd_tomar(args) -> int:
    ctx = K.Ctx(args)
    por = K.validar_orq(args.por)
    ctx.latido(por)
    msg, a = tomar(ctx.cb, args.id, por, lambda x: le_toca(ctx, x))
    K.emitir(ctx, f"{a['id']} {msg}", a)
    return 0


def cmd_resolver(args) -> int:
    ctx = K.Ctx(args)
    por = K.validar_orq(args.por)
    ctx.latido(por)
    commit = K.expandir_commit(ctx, args.commit) if args.commit else None
    a = resolver(ctx.cb, args.id, por, args.estado, args.nota, commit, lambda x: le_toca(ctx, x))
    K.emitir(ctx, f"{a['id']} {a['estado']}", a)
    return 0


def registrar(nuevo) -> list:
    """Agrega los comandos al canal. `nuevo(nombre, ayuda, funcion)` es el de `cb_canal.registrar`."""
    p = nuevo("aprobaciones", "Lista las solicitudes de aprobación de carril, o muestra una completa", cmd_aprobaciones)
    p.add_argument("id", nargs="?", metavar="AP-ID")
    p.add_argument("--todas", action="store_true", help="incluye las ya resueltas o retiradas")
    p.add_argument("--por")

    p = nuevo("tomar-aprobacion", "Toma una solicitud de aprobación (una sola sesión puede hacerlo)", cmd_tomar)
    p.add_argument("id", metavar="AP-ID")
    p.add_argument("--por", required=True)

    p = nuevo("resolver-aprobacion", "Cierra una solicitud tomada: la rama quedó integrada, o no se pudo", cmd_resolver)
    p.add_argument("id", metavar="AP-ID")
    p.add_argument("--por", required=True)
    p.add_argument("--estado", required=True, choices=["hecha", "rechazada"])
    p.add_argument("--nota", help="obligatoria al rechazar: la persona la lee en el tablero")
    p.add_argument("--commit", help="commit de la base donde quedó integrada la rama")
    return ["aprobaciones", "tomar-aprobacion", "resolver-aprobacion"]


# ───────────────────────── visor: estado y rutas ─────────────────────────

CODIGOS = {2: 400, 3: 409, 4: 404}


def para_estado(cb: Path) -> list:
    """Lo que el lienzo necesita: la última solicitud de cada carril (si es una retirada, ninguna), sin rutas del disco."""
    ultima = {}
    for a in listar(cb):
        ultima[(a.get("origen"), a.get("carril"))] = a
    claves = ("id", "origen", "carril", "item", "rama", "commit", "estado", "autor", "pedida", "actualizado", "tomada",
              "cierre", "resumen")
    return [{k: a.get(k) for k in claves} for a in ultima.values() if a.get("estado") != "retirada"]


def resumen_carril(visor, k: dict) -> dict:
    """Qué cambia el carril y cuántos comentarios abiertos tiene: lo calcula el servidor, no lo que diga el navegador."""
    abiertos = []
    for c in K.comentarios(visor.ctx.dir):
        if (c.get("contexto") or {}).get("carril") != k["id"]:
            continue
        if c.get("origen") not in (None, k["origen"]):
            continue
        ult = (c.get("historial") or [{}])[-1]
        cerrado = c.get("estado") == "verificado" or (c.get("estado") == "ya-no-aplica" and ult.get("rol") == "builder")
        if not cerrado:
            abiertos.append(c["id"])
    p = k.get("pantallas") or {}
    return {"agrega": list(p.get("agrega") or []), "cambia": list(p.get("cambia") or []),
            "comentarios_abiertos": len(abiertos), "comentarios": abiertos}


def _ejecutar(h, fn) -> None:
    try:
        h.json(200, fn())
    except ValueError as e:
        h.json(400, {"error": str(e)})
    except K.Fallo as e:
        h.json(CODIGOS.get(e.codigo, 500), {"error": e.mensaje})


def _autor(h) -> str:
    import cb_comentarios
    return cb_comentarios._servicio(h).autor()


def _post_pedir(h, m):
    def hacer():
        cuerpo = h.cuerpo_json()
        if not isinstance(cuerpo, dict) or not isinstance(cuerpo.get("carril"), str) or not CARRIL_RE.match(cuerpo["carril"]):
            raise ValueError("falta «carril»")
        origen = cuerpo.get("origen") if isinstance(cuerpo.get("origen"), str) else None
        car = h.visor.carriles
        k = None
        if car is not None:
            with car.lock:
                d = car._buscar(cuerpo["carril"], origen)
                k = dict(d) if d else None
        if k is None:
            raise K.Fallo(4, "no existe ese carril")
        o = (getattr(h.visor, "origenes", None) or {}).get(k["origen"])
        base = ((o.datos or {}).get("rama") if o is not None else None) or (h.visor.perfil or {}).get("rama") or "main"
        sucio = bool(K.git(Path(k["worktree"]), "status", "--porcelain", check=False).strip())
        datos = {"origen": k["origen"], "carril": k["id"], "item": k.get("item"), "titulo": k.get("titulo"),
                 "rama": k["rama"], "base": base, "commit": k.get("commit"), "worktree": k["worktree"], "sucio": sucio,
                 "resumen": resumen_carril(h.visor, k), "autor": _autor(h)}
        a = crear(h.visor.ctx.dir, datos)
        h.visor.emitir("cambio", {"tipo": "aprobacion", "id": a["id"]})
        return a
    _ejecutar(h, hacer)


def _post_retirar(h, m):
    def hacer():
        a = retirar(h.visor.ctx.dir, m.group(1), _autor(h))
        h.visor.emitir("cambio", {"tipo": "aprobacion", "id": a["id"]})
        return a
    _ejecutar(h, hacer)


def registrar_rutas(rutas_get: list, rutas_post: list) -> None:
    rutas_post.extend([
        (re.compile(r"^/api/aprobaciones$"), _post_pedir),
        (re.compile(r"^/api/aprobaciones/(AP-%s-%s)/retirar$" % (_G, _G)), _post_retirar),
    ])
