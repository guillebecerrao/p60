#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Creative Board: hogar del tablero, orígenes e identificadores.

Solo biblioteca estándar, Python 3.9 o superior, sin dependencias de los otros scripts: `cb.py`, `cb_canal.py`,
`cb_comentarios.py` y `cb_carriles.py` lo importan, y ninguno resuelve el hogar por su cuenta
(`references/interfaz.md` §5). La regla está en `references/contrato.md` §2.1; los orígenes, en §11; el perfil, en §9.

Un hogar sin `origenes.json` (modo de respaldo) se trata como «un hogar con un solo origen, `app`, cuyo repo es el
del perfil»: no hay dos caminos de código, solo los cuatro puntos que el contrato distingue.
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import secrets
import subprocess
from pathlib import Path

ALFABETO = "0123456789abcdefghjkmnpqrstvwxyz"          # base 32 de Crockford en minúsculas (contrato.md §1)
_G = "[0-9a-hjkmnp-tv-z]{4}"
ID_CB = re.compile(r"^CB-(?:\d{4,}|%s-%s)$" % (_G, _G))
ID_R = re.compile(r"^R-(?:\d{3,}|%s-%s)$" % (_G, _G))
ARCHIVO_CB = re.compile(r"^(CB-(?:\d{4,}|%s-%s))\.json$" % (_G, _G))
ARCHIVO_R = re.compile(r"^(R-(?:\d{3,}|%s-%s))\.json$" % (_G, _G))
ID_ORIGEN = re.compile(r"^[a-z0-9-]{1,60}$")


class ErrorHogar(Exception):
    """Error con el código de salida que le corresponde; cada script lo convierte al suyo."""

    def __init__(self, codigo, mensaje):
        super().__init__(mensaje)
        self.codigo = codigo
        self.mensaje = mensaje


# ============================================================================================================
# Identificadores
# ============================================================================================================

def nuevo_id(prefijo):
    """`CB-xxxx-xxxx` o `R-xxxx-xxxx` con una fuente de azar del sistema (contrato.md §1)."""
    return "%s-%s-%s" % (prefijo, "".join(secrets.choice(ALFABETO) for _ in range(4)),
                         "".join(secrets.choice(ALFABETO) for _ in range(4)))


# ============================================================================================================
# git (solo lectura)
# ============================================================================================================

def _git(*args, cwd):
    try:
        r = subprocess.run(["git"] + list(args), cwd=str(cwd), capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def checkout_principal(base):
    """El primero de `git worktree list --porcelain`, visto desde `base`. None si no es un repo."""
    salida = _git("worktree", "list", "--porcelain", cwd=base)
    if salida:
        for linea in salida.splitlines():
            if linea.startswith("worktree "):
                return Path(linea[len("worktree "):])
    return None


def raiz_checkout(base):
    """Raíz del checkout (worktree) donde está `base`. None si no es un repo."""
    salida = _git("rev-parse", "--show-toplevel", cwd=base)
    return Path(salida) if salida else None


def _real(p):
    try:
        return Path(p).resolve()
    except OSError:
        return Path(p)


# ============================================================================================================
# Perfil (contrato.md §9)
# ============================================================================================================

def contexto_del_perfil(ruta):
    """Valor de `contexto:` en el frontmatter: hasta un `#`, sin comillas ni espacios en los bordes. None si vacío
    o ausente."""
    try:
        lineas = Path(ruta).read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    if not lineas or lineas[0].strip() != "---":
        return None
    for linea in lineas[1:]:
        if linea.strip() == "---":
            break
        m = re.match(r"^contexto\s*:(.*)$", linea)
        if m:
            valor = m.group(1).split("#")[0].strip().strip("'\"").strip()
            return valor or None
    return None


def _valor_linea(valor):
    """Valor de una línea `- **Clave:** valor`: el texto entre comillas invertidas, o el texto hasta un paréntesis."""
    tramos = re.findall(r"`([^`]*)`", valor)
    return tramos, valor.split("(")[0].strip()


def _datos_vacios():
    return {"seccion": False, "activado": None, "motivo": None, "levantar": None, "carpeta": ".",
            "listar_rutas": None, "espera": 60, "tope": 3, "rama": None, "origen": "app", "puerto": None,
            "analitica": {"por_defecto": True, "extra": []}}


def _entero(texto):
    m = re.search(r"\d+", texto or "")
    return int(m.group(0)) if m else None


def secciones_perfil(ruta):
    """Todas las secciones «Creative Board» de un perfil: `{id_origen: datos}`.

    La principal (`## Creative Board`, id = clave `Origen`, por defecto `app`) va siempre, aunque el perfil no
    exista o no la tenga (`datos["seccion"]` False). Cada `## Creative Board: <id>` agrega una; hereda `activado`
    de la principal. `datos` tiene la forma de siempre más `origen`, `puerto` y `rama` («Repo y verificación»)."""
    principal = _datos_vacios()
    extras = {}                                   # id → datos
    rama = None
    try:
        lineas = Path(ruta).read_text(encoding="utf-8").splitlines()
    except OSError:
        return {"app": principal}
    clave_re = re.compile(r"^\s*[-*]\s+\*\*([^*]+?):\*\*\s*(.*)$")
    actual = None
    for linea in lineas:
        if re.match(r"^##\s+Creative Board\s*$", linea):
            actual, principal["seccion"] = principal, True
            continue
        m = re.match(r"^##\s+Creative Board:\s*([a-z0-9-]+)\s*$", linea)
        if m:
            actual = extras.setdefault(m.group(1), _datos_vacios())
            actual["seccion"], actual["origen"] = True, m.group(1)
            continue
        if linea.startswith("## "):
            actual = None
        m = clave_re.match(linea)
        if not m:
            continue
        clave, valor = m.group(1).strip().lower(), m.group(2)
        tramos, texto = _valor_linea(valor)
        if clave == "rama principal" and rama is None:        # está en otra sección del perfil
            rama = (tramos[0] if tramos else texto) or None
            continue
        if actual is None:
            continue
        dato = tramos[0] if tramos else texto
        if clave == "activado":
            bajo = texto.lower()
            actual["activado"] = True if bajo in ("sí", "si", "yes", "true") else (False if bajo in ("no", "false") else None)
            mm = re.search(r"\(([^)]*)\)", valor)
            actual["motivo"] = mm.group(1) if mm else None
        elif clave == "origen":
            if actual is principal and dato:
                principal["origen"] = dato
        elif clave == "levantar la app":
            actual["levantar"] = dato or None
        elif clave == "carpeta de la app":
            actual["carpeta"] = dato or "."
        elif clave == "listar rutas":
            actual["listar_rutas"] = dato or None
        elif clave == "espera de arranque":
            n = _entero(dato)
            if n is not None:
                actual["espera"] = max(1, n)
        elif clave == "tope de servidores":
            n = _entero(dato)
            if n is not None:
                actual["tope"] = max(1, n)
        elif clave == "puerto":
            n = _entero(dato)
            if n is not None and 0 < n < 65536:
                actual["puerto"] = n
        elif clave in ("analítica a bloquear", "analitica a bloquear"):
            bajo = valor.lower()
            ninguna = "ninguna" in bajo and not tramos
            actual["analitica"] = {"por_defecto": ("por defecto" in bajo) or (not tramos and not ninguna),
                                   "extra": tramos, "ninguna": ninguna}
    salida = {principal["origen"]: principal}
    for ident, datos in extras.items():
        datos["activado"], datos["motivo"] = principal["activado"], principal["motivo"]
        salida[ident] = datos
    for datos in salida.values():
        datos["rama"] = rama
    return salida


def seccion_principal(ruta):
    """La sección principal, con la forma que devolvía `leer_perfil` (la principal es la primera)."""
    return next(iter(secciones_perfil(ruta).values()))


# ============================================================================================================
# Hogar y orígenes
# ============================================================================================================

class Origen:
    def __init__(self, id, nombre, tipo, repo=None, perfil_ruta=None, datos=None, rama=None, estado="listo",
                 motivo=None):
        self.id, self.nombre, self.tipo = id, nombre, tipo          # tipo: app | prototipos
        self.repo = Path(repo) if repo else None
        self.perfil_ruta = Path(perfil_ruta) if perfil_ruta else None
        self.datos = datos
        self.rama = rama
        self.estado = estado                                         # listo | sin-repo
        self.motivo = motivo

    @property
    def backlog(self):
        return self.perfil_ruta.parent if self.perfil_ruta else None

    def como_dict(self):
        return {"id": self.id, "nombre": self.nombre, "tipo": self.tipo, "repo": str(self.repo) if self.repo else None,
                "perfil": str(self.perfil_ruta) if self.perfil_ruta else None, "rama": self.rama,
                "estado": self.estado, "motivo": self.motivo}


class Hogar:
    """Dónde vive el tablero y quién lo invoca. Los orígenes se cargan con `cargar_origenes`."""

    def __init__(self, dir, repo_invocante=None, perfil_invocante=None, cwd=None):
        self.dir = Path(dir)
        self.repo_invocante = Path(repo_invocante) if repo_invocante else None
        self.perfil_invocante = Path(perfil_invocante) if perfil_invocante else None
        self.cwd = Path(cwd) if cwd else Path.cwd()
        self.origenes = {}
        self.atiende = None                                          # lista de ids (None dentro nombra «sin origen»)
        self._cargado = False

    @property
    def local(self):
        return self.dir / ".local"

    @property
    def modo(self):
        return "contexto" if (self.dir / "origenes.json").is_file() else "respaldo"

    @property
    def bajo_p60(self):
        return self.dir.name == "creative-board" and self.dir.parent.name == "p60"

    @property
    def repo_contexto(self):
        """Raíz del repo de contexto si el hogar vive en `p60/creative-board/`; None en un hogar de respaldo."""
        return self.dir.parent.parent if self.bajo_p60 else None

    def pantallas_carpeta(self, worktree=None):
        """Dónde escribe quien construye una pantalla (contrato.md §2.4)."""
        if self.bajo_p60 or worktree is None:
            return self.dir / "pantallas"
        return Path(worktree) / "creative-board" / "pantallas"


def resolver_hogar(cwd=None, dir=None, perfil=None, repo=None):
    """Regla de hogar de contrato.md §2.1, en su orden. Lanza ErrorHogar(4) si no se puede resolver."""
    cwd = Path(cwd) if cwd else Path.cwd()
    dir_pedido = Path(dir).expanduser().resolve() if dir else None
    if repo:
        repo_inv = Path(repo).expanduser().resolve()
    else:
        candidatos = []
        bajo_p60 = dir_pedido is not None and dir_pedido.name == "creative-board" and dir_pedido.parent.name == "p60"
        if dir_pedido is not None and dir_pedido.parent.is_dir() and not bajo_p60:   # en contexto, invoca quien corre el comando
            candidatos.append(dir_pedido.parent)
        candidatos.append(cwd)
        repo_inv = None
        for c in candidatos:
            repo_inv = checkout_principal(c)
            if repo_inv:
                break
        if repo_inv is None and dir_pedido is not None and not bajo_p60:
            repo_inv = dir_pedido.parent
    ruta_perfil = Path(perfil).expanduser().resolve() if perfil else (repo_inv / "backlog" / "PERFIL.md" if repo_inv else None)
    if dir_pedido is not None:                                                  # 1. --dir manda
        return Hogar(dir_pedido, repo_inv, ruta_perfil, cwd)
    if ruta_perfil is not None and ruta_perfil.is_file():                       # 2. el perfil
        ctx = contexto_del_perfil(ruta_perfil)
        if ctx:
            base = ruta_perfil.parent.parent
            repo_ctx = (base / ctx).resolve()
            if not (repo_ctx / "p60").is_dir():
                raise ErrorHogar(4, "el perfil %s dice «contexto: %s», pero %s no existe en esta máquina; no se usa "
                                    "el repo de código para no abrir un segundo tablero"
                                 % (ruta_perfil.name, ctx, repo_ctx / "p60"))
            hogar = repo_ctx / "p60" / "creative-board"
            viejo = (repo_inv / "creative-board") if repo_inv else None
            if not hogar.is_dir() and viejo is not None and viejo.is_dir():
                raise ErrorHogar(4, "el perfil dice «contexto: %s»: el tablero vive en %s, y el de %s es el anterior; "
                                    "hay que mudarlo (references/primer-uso.md, «Mudar el tablero al repo de contexto»)"
                                 % (ctx, hogar, viejo))
            return Hogar(hogar, repo_inv, ruta_perfil, cwd)
        return Hogar(repo_inv / "creative-board", repo_inv, ruta_perfil, cwd)
    raiz = raiz_checkout(cwd)                                                   # 3. sin perfil
    if raiz is not None and (raiz / "p60" / "creative-board").is_dir():
        return Hogar(raiz / "p60" / "creative-board", raiz, ruta_perfil if ruta_perfil and ruta_perfil.is_file() else None, cwd)
    if repo_inv is not None and (repo_inv / "creative-board").is_dir():         # respaldo sin perfil (p. ej. `cerrar`)
        return Hogar(repo_inv / "creative-board", repo_inv, ruta_perfil, cwd)
    raise ErrorHogar(4, "no se pudo resolver el hogar del tablero: no hay perfil en %s ni p60/creative-board/ en %s"
                     % (ruta_perfil if ruta_perfil else "backlog/PERFIL.md", raiz or cwd))


def _leer_json_suave(ruta):
    try:
        with open(ruta, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def rama_actual(repo):
    return _git("branch", "--show-current", cwd=repo) or None


def cargar_origenes(hogar):
    """Llena `hogar.origenes` (dict ordenado id → Origen). Un origen que no se resuelve queda `sin-repo` con su
    motivo; no lanza. Lee `origenes.json` solo en un hogar en contexto (la validación es de `cb.py`)."""
    if hogar._cargado:
        return hogar.origenes
    hogar._cargado = True
    origenes = {}
    if hogar.modo == "respaldo":
        datos = seccion_principal(hogar.perfil_invocante) if hogar.perfil_invocante else _datos_vacios()
        origenes["app"] = Origen("app", "app", "app", hogar.repo_invocante, hogar.perfil_invocante, datos,
                                 datos.get("rama") or "main")
        hogar.origenes = origenes
        return origenes
    declarados = _leer_json_suave(hogar.dir / "origenes.json") or {}
    locales = (_leer_json_suave(hogar.local / "origenes.json") or {}).get("repos") or {}
    repo_ctx = hogar.repo_contexto
    for d in declarados.get("origenes") or []:
        if not isinstance(d, dict) or not isinstance(d.get("id"), str) or d["id"] in origenes or d["id"] == "contexto":
            continue                                           # el chequeo lo informa como `formato`
        ident = d["id"]
        bruta = locales.get(ident)
        if not bruta and isinstance(d.get("repo"), str) and repo_ctx is not None:
            bruta = str(repo_ctx / d["repo"])
        o = Origen(ident, d.get("nombre") or ident, "app")
        if not bruta or not Path(bruta).is_dir():
            o.estado, o.motivo = "sin-repo", "el repo de «%s» no está en esta máquina (%s)" % (ident, bruta or "sin ruta")
        else:
            o.repo = checkout_principal(bruta) or _real(bruta)
            o.perfil_ruta = o.repo / (d.get("perfil") or "backlog/PERFIL.md")
            if not o.perfil_ruta.is_file():
                o.estado, o.motivo = "sin-repo", "no existe el perfil %s" % o.perfil_ruta
            else:
                dato = secciones_perfil(o.perfil_ruta).get(ident)
                if dato is None or not dato["seccion"]:
                    o.estado, o.motivo = "sin-repo", "el perfil no tiene una sección «Creative Board» para «%s»" % ident
                elif dato["activado"] is not True:
                    o.estado, o.motivo = "sin-repo", "el perfil no activa Creative Board (Activado: no)"
                else:
                    o.datos, o.rama = dato, dato.get("rama") or "main"
        origenes[ident] = o
    origenes["contexto"] = Origen("contexto", "Prototipos", "prototipos", repo_ctx, None, None,
                                  rama_actual(repo_ctx) if repo_ctx else None,
                                  "listo" if repo_ctx else "sin-repo", None if repo_ctx else "el hogar no está en un repo de contexto")
    hogar.origenes = origenes
    return origenes


def registrar_repo_local(hogar):
    """Si el comando corre desde un repo cuyo perfil declara un origen y ese repo no es el que resuelve
    `origenes.json`, anota la ruta real en `.local/origenes.json` (contrato.md §10). Devuelve los ids registrados."""
    if hogar.modo != "contexto" or not hogar.perfil_invocante or not hogar.perfil_invocante.is_file() \
            or hogar.repo_invocante is None or not hogar.dir.is_dir():
        return []
    cargar_origenes(hogar)
    propio = _real(hogar.repo_invocante)
    if hogar.repo_contexto is not None and _real(hogar.repo_contexto) == propio and not hogar.bajo_p60:
        return []
    nuevos = []
    for ident, datos in secciones_perfil(hogar.perfil_invocante).items():
        o = hogar.origenes.get(ident)
        if not datos["seccion"] or datos["activado"] is not True or o is None or o.tipo != "app":
            continue
        if o.repo is None or _real(o.repo) != propio:
            nuevos.append(ident)
    if not nuevos:
        return []
    ruta = hogar.local / "origenes.json"
    actual = _leer_json_suave(ruta) or {"version": 1, "repos": {}}
    actual.setdefault("repos", {})
    for ident in nuevos:
        actual["repos"][ident] = str(propio)
    hogar.local.mkdir(parents=True, exist_ok=True)
    tmp = ruta.parent / (".%s.tmp-%d" % (ruta.name, os.getpid()))
    tmp.write_text(json.dumps(actual, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, ruta)
    hogar._cargado = False
    cargar_origenes(hogar)
    return nuevos


def que_atiende(hogar, opcion_origen=None):
    """Qué atiende esta sesión (interfaz.md §1). Lista de ids; `None` dentro de la lista nombra los comentarios sin
    origen. Devuelve `None` (todo) en modo de respaldo y con `--origen todos`. ErrorHogar(4) si el perfil declara un
    origen que `origenes.json` no tiene."""
    if hogar.modo == "respaldo":
        return None
    cargar_origenes(hogar)
    if opcion_origen:
        if "todos" in opcion_origen:
            return None
        lista = []
        for ident in opcion_origen:
            if ident == "contexto":
                lista += ["contexto", None]
            elif ident not in hogar.origenes:
                raise ErrorHogar(4, "el origen «%s» no está en origenes.json (%s)" % (ident, hogar.dir / "origenes.json"))
            else:
                lista.append(ident)
        return lista
    perfil = hogar.perfil_invocante
    if perfil is not None and perfil.is_file() and hogar.repo_invocante is not None:
        lista = []
        for ident, datos in secciones_perfil(perfil).items():
            if not datos["seccion"]:
                continue
            if ident not in hogar.origenes:
                raise ErrorHogar(4, "el perfil %s declara el origen «%s», que no está en %s: agrégalo ahí"
                                 % (perfil, ident, hogar.dir / "origenes.json"))
            lista.append(ident)
        junto = hogar.repo_contexto is not None and _real(hogar.repo_contexto) == _real(hogar.repo_invocante)
        if junto:
            lista += ["contexto", None]
        return lista
    return ["contexto", None]


# ============================================================================================================
# Origen de pantallas y comentarios, trabajo, estado del tablero
# ============================================================================================================

def origen_de_pantalla(p, hogar):
    """`origen.de` con los valores por defecto de contrato.md §4. None si no se puede deducir."""
    o = p.get("origen") or {}
    if o.get("de"):
        return o["de"]
    if hogar.modo == "respaldo":
        return "app"
    if o.get("tipo") == "prototipo":
        return "contexto"
    apps = [i for i, x in cargar_origenes(hogar).items() if x.tipo == "app"]
    return apps[0] if len(apps) == 1 else None


def origen_de_comentario(c, pantallas, hogar):
    """`c["origen"]` si está; si no, el de la pantalla del ancla; `None` para `lienzo` (contrato.md §5.1).
    `pantallas`: dict id → pantalla, o lista de pantallas."""
    if hogar.modo == "respaldo":
        return "app"
    if "origen" in c:
        return c["origen"]
    ancla = c.get("ancla") or {}
    if ancla.get("tipo") == "lienzo":
        return None
    if isinstance(pantallas, dict):
        p = pantallas.get(ancla.get("pantalla"))
    else:
        p = next((x for x in pantallas if x.get("id") == ancla.get("pantalla")), None)
    return origen_de_pantalla(p, hogar) if p else None


_TRABAJO_RE = (
    (re.compile(r"^p60/handoff-delivery/epicas/([^/]+)/features/([^/]+)/"), "%s/%s"),
    (re.compile(r"^p60/validate/(?:activas/|cerradas/)?oportunidades/([^/]+)/([^/]+)/"), "validate:%s/%s"),
)


def trabajo_de(valor):
    """Deduce `<épica>/<feature>` o `validate:<oportunidad>/<idea>` de la ruta de un prototipo; None si no calza."""
    for patron, formato in _TRABAJO_RE:
        m = patron.match(valor or "")
        if m:
            return formato % m.groups()
    return None


def estado_tablero(hogar):
    """`{rama, commit, sucio}` del checkout del hogar; `sucio` cuenta archivos sin commitear de la carpeta del hogar.
    None en modo de respaldo."""
    if hogar.modo == "respaldo" or not hogar.dir.is_dir():
        return None
    sucio = _git("status", "--porcelain", "--", ".", cwd=hogar.dir)
    return {"rama": rama_actual(hogar.dir), "commit": _git("rev-parse", "HEAD", cwd=hogar.dir),
            "sucio": len(sucio.splitlines()) if sucio else 0}
