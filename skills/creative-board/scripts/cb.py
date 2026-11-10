#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Creative Board: comando único `cb.py`.

Solo biblioteca estándar, Python 3.9 o superior. Los formatos de los archivos están en
`references/contrato.md` y los comandos, direcciones y mensajes en `references/interfaz.md`.

Este archivo es la pieza «Visor y mapa» (interfaz.md §5): lectura y validación de los archivos del tablero,
los comandos `abrir`, `cerrar`, `chequeo` y `sincronizar`, el servidor del visor, el intermediario hacia la
app y las rutas `GET /api/estado`, `GET /api/eventos` y `POST /api/visita`.

Cómo está ordenado, para que las otras piezas lo extiendan sin reescribirlo:

  1. Utilidades          errores con código de salida, JSON atómico, git, procesos y puertos
  2. Contexto y perfil   dónde está el tablero y qué dice la sección «Creative Board» del perfil
  3. Lectura y validación  `validar_*`: un hallazgo por problema, usado por `chequeo` y por el visor
  4. Chequeo             contraste del mapa con el código
  5. Servidor            `Visor` (estado, eventos, servidor de la app), `Intermediario`, rutas HTTP
  6. Comandos            `abrir`, `cerrar`, `chequeo`, `sincronizar` y el punto de entrada

Los comandos del canal del orquestador viven en `cb_canal.py` y se montan al final (ver `montar_canal`).
Las rutas HTTP de comentarios, rondas y carriles se agregan en las tablas `RUTAS_GET` y `RUTAS_POST`.
"""
from __future__ import annotations

import argparse
import collections
import contextlib
import http.client
import http.server
import json
import mimetypes
import os
import queue
import re
import select
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import webbrowser
from datetime import datetime, timezone
from pathlib import Path

VERSION_FORMATO = 1
AQUI = Path(__file__).resolve().parent
DIR_VISOR = AQUI / "visor"

PUERTO_LIENZO = 4500          # interfaz.md §3: lienzo desde 4500, intermediarios desde 4510, apps desde 4530
PUERTO_INTERMEDIARIO = 4510
PUERTO_APP = 4530

# Servicios de analítica conocidos que se bloquean por defecto (contrato.md §9, «Analítica a bloquear»).
# Un nombre sin «/» vale para ese dominio y todos sus subdominios; con «/» también exige el prefijo de ruta.
ANALITICA_POR_DEFECTO = [
    "posthog.com", "google-analytics.com", "analytics.google.com", "googletagmanager.com",
    "googleadservices.com", "doubleclick.net", "segment.com", "segment.io", "mixpanel.com",
    "amplitude.com", "plausible.io", "hotjar.com", "hotjar.io", "clarity.ms", "fullstory.com",
    "heapanalytics.com", "connect.facebook.net", "facebook.com/tr", "px.ads.linkedin.com",
    "snap.licdn.com", "analytics.tiktok.com", "static.ads-twitter.com", "va.vercel-scripts.com",
    "vitals.vercel-insights.com", "cloudflareinsights.com", "matomo.cloud", "umami.is",
]

ID_RE = re.compile(r"^[a-z0-9-]{1,60}$")
CB_RE = re.compile(r"^CB-\d{4,}$")
RONDA_RE = re.compile(r"^R-\d{3,}$")
BL_RE = re.compile(r"^BL-\d{3,}$")
COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
FECHA_RE = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
CLAVE_PANTALLA_RE = re.compile(r"^[a-z0-9-]{1,60}@[a-z0-9-]{1,60}$")


# ============================================================================================================
# 1. Utilidades
# ============================================================================================================

class CbError(Exception):
    """Error con el código de salida que le corresponde (interfaz.md §1)."""

    def __init__(self, codigo, mensaje):
        super().__init__(mensaje)
        self.codigo = codigo
        self.mensaje = mensaje


def ahora():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def leer_json(ruta):
    """Lee un archivo del tablero. Reintenta una vez si el JSON es inválido (puede estar escribiéndose).

    Lanza FileNotFoundError si no existe y CbError(70) si es ilegible o de una versión mayor que la conocida.
    """
    ultimo = None
    for intento in range(2):
        try:
            with open(ruta, encoding="utf-8") as f:
                datos = json.load(f)
            break
        except FileNotFoundError:
            raise
        except (ValueError, OSError) as e:          # JSONDecodeError y UnicodeDecodeError son ValueError
            ultimo = e
            if intento == 0:
                time.sleep(0.05)
    else:
        raise CbError(70, "JSON inválido en %s: %s" % (ruta, ultimo))
    if isinstance(datos, dict) and isinstance(datos.get("version"), int) and datos["version"] > VERSION_FORMATO:
        raise CbError(70, "%s trae la versión %d y esta herramienta conoce hasta la %d; no se escribe nada" %
                      (ruta, datos["version"], VERSION_FORMATO))
    return datos


_lock_escritura = threading.Lock()


def escribir_json(ruta, datos):
    """Escritura atómica (contrato.md §1): archivo temporal en la misma carpeta y renombrado."""
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    texto = json.dumps(datos, indent=2, ensure_ascii=False) + "\n"
    with _lock_escritura:
        tmp = ruta.parent / (".%s.tmp-%d" % (ruta.name, os.getpid()))
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(texto)
        os.replace(tmp, ruta)


def git(*args, cwd):
    """Ejecuta un comando de git de solo lectura. Devuelve la salida o None si falla."""
    try:
        r = subprocess.run(["git"] + list(args), cwd=str(cwd), capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def pid_vivo(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def proceso_coincide(pid, texto):
    """True si la línea de comando del proceso contiene `texto`. Evita matar un pid reutilizado por otro."""
    try:
        r = subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0 and texto in r.stdout


def matar_grupo(pid, espera=4.0):
    """TERM al grupo de procesos y, si no cae, KILL. Los servidores de desarrollo corren en su propia sesión."""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(pid, sig)
        except (ProcessLookupError, PermissionError):
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.kill(pid, sig)
        limite = time.time() + (espera if sig == signal.SIGTERM else 1.0)
        while time.time() < limite:
            if not pid_vivo(pid):
                return
            time.sleep(0.1)


def detener_proceso(proc, espera=4.0):
    """Detiene a un hijo que corre en su propia sesión, junto con todo su grupo (el servidor de desarrollo y lo que
    lance). TERM primero; KILL si no cae."""
    for sig, t in ((signal.SIGTERM, espera), (signal.SIGKILL, 2.0)):
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, sig)
        try:
            proc.wait(timeout=t)
            break
        except subprocess.TimeoutExpired:
            continue
    time.sleep(0.3)
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(proc.pid, signal.SIGKILL)         # lo que haya quedado en el grupo


def puerto_libre(desde, excluir=(), tope=200):
    """Primer puerto libre de 127.0.0.1 a partir de `desde`."""
    for p in range(desde, desde + tope):
        if p in excluir:
            continue
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.bind(("127.0.0.1", p))
            return p
        except OSError:
            continue
        finally:
            s.close()
    raise CbError(70, "no hay puertos libres desde %d" % desde)


def http_json(puerto, ruta, timeout=2.0):
    """GET directo a 127.0.0.1 (sin pasar por proxies del sistema). Devuelve el JSON o None."""
    try:
        c = http.client.HTTPConnection("127.0.0.1", puerto, timeout=timeout)
        c.request("GET", ruta)
        r = c.getresponse()
        cuerpo = r.read()
        c.close()
        return json.loads(cuerpo) if r.status == 200 else None
    except (OSError, ValueError, http.client.HTTPException):
        return None


def responde_http(puerto, timeout=2.0):
    """True si algo responde HTTP en el puerto (cualquier estado cuenta: el servidor está vivo)."""
    try:
        c = http.client.HTTPConnection("127.0.0.1", puerto, timeout=timeout)
        c.request("GET", "/")
        c.getresponse().read(1)
        c.close()
        return True
    except (OSError, http.client.HTTPException):
        return False


def glob_a_regex(patron):
    """Glob de `archivos` (contrato.md §4) a expresión regular: `**` cruza carpetas, `*` no."""
    salida, i = "", 0
    while i < len(patron):
        c = patron[i]
        if patron.startswith("**/", i):
            salida += "(?:.*/)?"
            i += 3
            continue
        if patron.startswith("**", i):
            salida += ".*"
            i += 2
            continue
        salida += "[^/]*" if c == "*" else ("[^/]" if c == "?" else re.escape(c))
        i += 1
    return re.compile("^" + salida + "$")


# ============================================================================================================
# 2. Contexto y perfil
# ============================================================================================================

class Contexto:
    """Dónde está el tablero: checkout principal del repo, carpeta `creative-board/` y perfil (interfaz.md §1)."""

    def __init__(self, repo, dir_cb, perfil):
        self.repo = Path(repo)
        self.dir = Path(dir_cb)
        self.perfil = Path(perfil)

    @property
    def local(self):
        return self.dir / ".local"


def checkout_principal(base):
    """El primero de `git worktree list --porcelain`, visto desde `base`. None si no es un repo."""
    salida = git("worktree", "list", "--porcelain", cwd=base)
    if salida:
        for linea in salida.splitlines():
            if linea.startswith("worktree "):
                return Path(linea[len("worktree "):])
    return None


def resolver_contexto(args):
    cwd = Path.cwd()
    dir_pedido = Path(args.dir).expanduser().resolve() if args.dir else None
    if args.repo:
        repo = Path(args.repo).expanduser().resolve()
    else:
        candidatos = []
        if dir_pedido is not None and dir_pedido.parent.is_dir():
            candidatos.append(dir_pedido.parent)
        candidatos.append(cwd)
        repo = None
        for c in candidatos:
            repo = checkout_principal(c)
            if repo:
                break
        if repo is None:
            repo = dir_pedido.parent if dir_pedido is not None else cwd
    dir_cb = dir_pedido or (repo / "creative-board")
    perfil = Path(args.perfil).expanduser().resolve() if args.perfil else repo / "backlog" / "PERFIL.md"
    return Contexto(repo, dir_cb, perfil)


def _valor_linea(valor):
    """Valor de una línea `- **Clave:** valor` (contrato.md §9): el texto entre comillas invertidas, o el texto
    hasta un paréntesis de apertura."""
    tramos = re.findall(r"`([^`]*)`", valor)
    return tramos, valor.split("(")[0].strip()


def leer_perfil(ruta):
    """Lee la sección «Creative Board» de PERFIL.md y la «Rama principal» del mismo perfil."""
    p = {"seccion": False, "activado": None, "motivo": None, "levantar": None, "carpeta": ".",
         "listar_rutas": None, "espera": 60, "tope": 3, "rama": None,
         "analitica": {"por_defecto": True, "extra": []}}
    try:
        lineas = Path(ruta).read_text(encoding="utf-8").splitlines()
    except OSError:
        return p
    clave_re = re.compile(r"^\s*[-*]\s+\*\*([^*]+?):\*\*\s*(.*)$")
    dentro = False
    for linea in lineas:
        if re.match(r"^##\s+Creative Board\s*$", linea):
            dentro, p["seccion"] = True, True
            continue
        if dentro and linea.startswith("## "):
            dentro = False
        m = clave_re.match(linea)
        if not m:
            continue
        clave, valor = m.group(1).strip().lower(), m.group(2)
        tramos, texto = _valor_linea(valor)
        if clave == "rama principal" and p["rama"] is None:       # está en otra sección del perfil
            p["rama"] = (tramos[0] if tramos else texto) or None
            continue
        if not dentro:
            continue
        dato = tramos[0] if tramos else texto
        if clave == "activado":
            bajo = texto.lower()
            p["activado"] = True if bajo in ("sí", "si", "yes", "true") else (False if bajo in ("no", "false") else None)
            mm = re.search(r"\(([^)]*)\)", valor)
            p["motivo"] = mm.group(1) if mm else None
        elif clave == "levantar la app":
            p["levantar"] = dato or None
        elif clave == "carpeta de la app":
            p["carpeta"] = dato or "."
        elif clave == "listar rutas":
            p["listar_rutas"] = dato or None
        elif clave == "espera de arranque":
            with contextlib.suppress(ValueError):
                p["espera"] = max(1, int(re.search(r"\d+", dato).group(0)))
        elif clave == "tope de servidores":
            with contextlib.suppress(ValueError, AttributeError):
                p["tope"] = max(1, int(re.search(r"\d+", dato).group(0)))
        elif clave == "analítica a bloquear" or clave == "analitica a bloquear":
            bajo = valor.lower()
            ninguna = "ninguna" in bajo and not tramos
            p["analitica"] = {"por_defecto": ("por defecto" in bajo) or (not tramos and not ninguna),
                              "extra": tramos, "ninguna": ninguna}
    return p


def patrones_analitica(perfil):
    a = perfil["analitica"]
    if a.get("ninguna"):
        return []
    return (ANALITICA_POR_DEFECTO if a["por_defecto"] else []) + list(a["extra"])


def requerir_activado(perfil, ctx):
    """Código 4 si Creative Board no está activado o falta un dato obligatorio del perfil (contrato.md §9)."""
    if not perfil["seccion"]:
        raise CbError(4, "Creative Board no está activado: %s no tiene la sección «Creative Board»" % ctx.perfil.name)
    if perfil["activado"] is False:
        raise CbError(4, "Creative Board está desactivado en el perfil (Activado: no%s)" %
                      ((", " + perfil["motivo"]) if perfil["motivo"] else ""))
    if perfil["activado"] is None:
        raise CbError(4, "el perfil no dice si Creative Board está activado (falta el dato «Activado»)")
    for clave, nombre in (("levantar", "Levantar la app"), ("listar_rutas", "Listar rutas")):
        if not perfil[clave]:
            raise CbError(4, "falta en el perfil el dato obligatorio «%s»" % nombre)


def requerir_carpeta(ctx):
    if not ctx.dir.is_dir():
        raise CbError(4, "no existe la carpeta %s" % ctx.dir)
    if not (ctx.dir / "mapa.json").is_file():
        raise CbError(4, "falta mapa.json en %s (el primer uso lo crea la skill)" % ctx.dir)


def commit_principal(ctx, perfil):
    """Hash completo del commit de la rama principal (o de HEAD si la rama no existe)."""
    refs = ([perfil["rama"]] if perfil.get("rama") else []) + ["HEAD"]
    for ref in refs:
        h = git("rev-parse", "--verify", "--quiet", ref + "^{commit}", cwd=ctx.repo)
        if h and COMMIT_RE.match(h):
            return h
    return None


# ============================================================================================================
# 3. Lectura y validación
# ============================================================================================================

def leer_carpeta(carpeta):
    """Lee todos los `*.json` de una carpeta. Devuelve (objetos por id, hallazgos de lectura)."""
    objetos, errores = {}, []
    try:
        nombres = sorted(n for n in os.listdir(carpeta) if n.endswith(".json") and not n.startswith("."))
    except OSError:
        return objetos, errores
    for nombre in nombres:
        try:
            objetos[nombre[:-5]] = leer_json(Path(carpeta) / nombre)
        except CbError as e:
            errores.append({"donde": "%s/%s" % (Path(carpeta).name, nombre), "detalle": e.mensaje})
        except FileNotFoundError:
            continue                  # desapareció entre el listado y la lectura
    return objetos, errores


def _es_texto(v, vacio=False):
    return isinstance(v, str) and (vacio or v != "")


def _es_entero(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _faltan(obj, campos, prefijo=""):
    return ["%s%s: falta el campo obligatorio" % (prefijo, c) for c in campos if c not in obj]


def validar_mapa(m):
    if not isinstance(m, dict):
        return ["no es un objeto"]
    h = _faltan(m, ["version", "producto", "sincronizado", "tamanos", "flujos"])
    if h:
        return h
    if m["version"] != VERSION_FORMATO:
        h.append("version: debe ser %d" % VERSION_FORMATO)
    if not _es_texto(m["producto"]):
        h.append("producto: texto no vacío")
    s = m["sincronizado"]
    if s is not None:
        if not isinstance(s, dict) or not COMMIT_RE.match(str(s.get("commit", ""))) or not FECHA_RE.match(str(s.get("fecha", ""))):
            h.append("sincronizado: debe ser null o {commit de 40 caracteres, fecha ISO 8601 UTC}")
    t = m["tamanos"]
    if not isinstance(t, dict):
        h.append("tamanos: debe ser un objeto")
    else:
        for req in ("movil", "escritorio"):
            if req not in t:
                h.append("tamanos: debe existir «%s»" % req)
        for nombre, d in t.items():
            if not ID_RE.match(nombre) or not isinstance(d, dict) or not _es_entero(d.get("ancho")) \
                    or not _es_entero(d.get("alto")) or d["ancho"] <= 0 or d["alto"] <= 0:
                h.append("tamanos.%s: debe ser {ancho, alto} en píxeles enteros positivos" % nombre)
    if not isinstance(m["flujos"], list):
        h.append("flujos: debe ser una lista")
    else:
        for i, f in enumerate(m["flujos"]):
            if not isinstance(f, dict) or not ID_RE.match(str(f.get("id", ""))) or not _es_texto(f.get("nombre")):
                h.append("flujos[%d]: necesita id (kebab-case) y nombre" % i)
            elif f.get("orden") is not None and not (isinstance(f["orden"], list) and all(isinstance(x, str) for x in f["orden"])):
                h.append("flujos[%d].orden: debe ser una lista de ids" % i)
    return h


def _validar_paso(i, p):
    donde = "estado.pasos[%d]" % i
    if not isinstance(p, dict):
        return ["%s: debe ser un objeto" % donde]
    a = p.get("accion")
    if a == "url":
        return [] if _es_texto(p.get("consulta")) and p["consulta"].startswith("?") else ["%s: «consulta» debe empezar con «?»" % donde]
    if a == "almacenamiento":
        ok = p.get("donde") in ("local", "sesion") and _es_texto(p.get("clave")) and isinstance(p.get("valor"), str)
        return [] if ok else ["%s: almacenamiento necesita donde (local|sesion), clave y valor de texto" % donde]
    if a == "clic":
        return [] if _es_texto(p.get("selector")) else ["%s: clic necesita «selector»" % donde]
    if a == "esperar":
        sel, ms = p.get("selector"), p.get("ms")
        if (sel is None) == (ms is None):
            return ["%s: esperar necesita «selector» o «ms», uno solo" % donde]
        if ms is not None and not (_es_entero(ms) and 0 <= ms <= 5000):
            return ["%s: «ms» debe ser un entero entre 0 y 5000" % donde]
        if sel is not None and not _es_texto(sel):
            return ["%s: «selector» debe ser texto" % donde]
        return []
    return ["%s: «accion» desconocida (url, almacenamiento, clic, esperar)" % donde]


def validar_pantalla(p, stem, tamanos_mapa=None):
    """Hallazgos de formato de `pantallas/<id>.json` (contrato.md §4)."""
    if not isinstance(p, dict):
        return ["no es un objeto"]
    h = _faltan(p, ["version", "id", "nombre", "origen", "estado", "tamanos", "item", "conexiones", "retirada"])
    if h:
        return h
    if p["version"] != VERSION_FORMATO:
        h.append("version: debe ser %d" % VERSION_FORMATO)
    if p["id"] != stem:
        h.append("id: «%s» no coincide con el nombre del archivo «%s»" % (p["id"], stem))
    if not ID_RE.match(stem):
        h.append("nombre del archivo: el id debe ser kebab-case ASCII de hasta 60 caracteres")
    if not _es_texto(p["nombre"]):
        h.append("nombre: texto no vacío")
    if p.get("flujo") is not None and not ID_RE.match(str(p["flujo"])):
        h.append("flujo: debe ser un id")
    o = p["origen"]
    if not isinstance(o, dict) or o.get("tipo") not in ("ruta", "prototipo") or not _es_texto(o.get("valor")):
        h.append("origen: necesita tipo (ruta|prototipo) y valor")
    elif o["tipo"] == "ruta" and (not o["valor"].startswith("/") or re.search(r"[?#]|://", o["valor"])):
        h.append("origen.valor: una ruta empieza con «/», sin dominio ni parámetros")
    e = p["estado"]
    if not isinstance(e, dict):
        h.append("estado: debe ser un objeto")
    else:
        h += _faltan(e, ["nombre", "reproducible", "pasos"], "estado.")
        if "nombre" in e and not ID_RE.match(str(e["nombre"])):
            h.append("estado.nombre: debe ser un id")
        if "reproducible" in e and not isinstance(e["reproducible"], bool):
            h.append("estado.reproducible: debe ser verdadero o falso")
        if "pasos" in e:
            if not isinstance(e["pasos"], list):
                h.append("estado.pasos: debe ser una lista")
            else:
                for i, paso in enumerate(e["pasos"]):
                    h += _validar_paso(i, paso)
                if sum(1 for x in e["pasos"] if isinstance(x, dict) and x.get("accion") == "url") > 1:
                    h.append("estado.pasos: a lo más un paso «url» por pantalla")
                if e.get("nombre") == "normal" and e["pasos"]:
                    h.append("estado.pasos: el estado «normal» no lleva pasos")
                if e.get("reproducible") is False and e["pasos"]:
                    h.append("estado.pasos: vacía cuando reproducible es false")
        if e.get("reproducible") is False and not _es_texto(e.get("nota")):
            h.append("estado.nota: obligatoria cuando reproducible es false")
    t = p["tamanos"]
    if not isinstance(t, list) or not t or not all(isinstance(x, str) for x in t):
        h.append("tamanos: lista de uno o más nombres")
    elif tamanos_mapa is not None:
        for x in t:
            if x not in tamanos_mapa:
                h.append("tamanos: «%s» no existe en mapa.json" % x)
    if p["item"] is not None and not BL_RE.match(str(p["item"])):
        h.append("item: debe ser null o BL-NNN")
    if p.get("archivos") is not None and not (isinstance(p["archivos"], list) and all(isinstance(x, str) for x in p["archivos"])):
        h.append("archivos: debe ser una lista de rutas")
    if not isinstance(p["conexiones"], list):
        h.append("conexiones: debe ser una lista")
    else:
        vistos = set()
        for i, c in enumerate(p["conexiones"]):
            if not isinstance(c, dict):
                h.append("conexiones[%d]: debe ser un objeto" % i)
                continue
            if not ID_RE.match(str(c.get("id", ""))):
                h.append("conexiones[%d].id: debe ser un id" % i)
            elif c["id"] in vistos:
                h.append("conexiones[%d].id: «%s» está repetido" % (i, c["id"]))
            vistos.add(c.get("id"))
            if "desde" not in c or not (c["desde"] is None or (isinstance(c["desde"], dict) and isinstance(c["desde"].get("selector"), str))):
                h.append("conexiones[%d].desde: debe ser null o {selector, texto}" % i)
            if not ID_RE.match(str(c.get("hacia", ""))):
                h.append("conexiones[%d].hacia: debe ser el id de una pantalla" % i)
            if c.get("tipo") not in ("navegacion", "cambio-estado", "error"):
                h.append("conexiones[%d].tipo: navegacion, cambio-estado o error" % i)
    r = p["retirada"]
    if r is not None:
        if not isinstance(r, dict) or not FECHA_RE.match(str(r.get("fecha", ""))) \
                or not COMMIT_RE.match(str(r.get("commit", ""))) or not _es_texto(r.get("motivo")):
            h.append("retirada: debe ser null o {fecha, commit, motivo}")
    return h


ESTADOS = ("borrador", "enviado", "en-trabajo", "resuelto", "ya-no-aplica", "reabierto", "verificado")
SOLO_BUILDER = ("enviado", "reabierto", "verificado")
# Transiciones de contrato.md §5.4 (incluye la devolución a la ronda y la confirmación del builder).
TRANSICIONES = {
    ("borrador", "enviado"), ("borrador", "ya-no-aplica"), ("enviado", "en-trabajo"), ("enviado", "borrador"),
    ("en-trabajo", "resuelto"), ("en-trabajo", "ya-no-aplica"), ("en-trabajo", "borrador"),
    ("en-trabajo", "en-trabajo"), ("resuelto", "verificado"), ("resuelto", "reabierto"),
    ("ya-no-aplica", "reabierto"), ("ya-no-aplica", "ya-no-aplica"), ("reabierto", "en-trabajo"),
}


def validar_comentario(c, stem):
    """Hallazgos de formato de `comentarios/CB-NNNN.json` (contrato.md §5), sin la legitimidad del historial."""
    if not isinstance(c, dict):
        return ["no es un objeto"]
    h = _faltan(c, ["version", "id", "texto", "autor", "creado", "actualizado", "camino", "estado", "ancla",
                    "contexto", "vigencia", "tomado", "ronda", "item", "hilo", "historial"])
    if h:
        return h
    if c["id"] != stem or not CB_RE.match(stem):
        h.append("id: «%s» no coincide con el nombre del archivo «%s» (CB-NNNN)" % (c["id"], stem))
    if not _es_texto(c["texto"]):
        h.append("texto: no puede estar vacío")
    for campo in ("creado", "actualizado"):
        if not FECHA_RE.match(str(c[campo])):
            h.append("%s: fecha ISO 8601 UTC con segundos y Z" % campo)
    if c["camino"] not in ("ahora", "ronda"):
        h.append("camino: ahora o ronda")
    if c["estado"] not in ESTADOS:
        h.append("estado: «%s» no es un estado conocido" % c["estado"])
    a = c["ancla"]
    if not isinstance(a, dict) or a.get("tipo") not in ("elemento", "region", "pantalla", "conexion", "lienzo"):
        h.append("ancla.tipo: elemento, region, pantalla, conexion o lienzo")
    else:
        req = {"elemento": ["pantalla", "tamano", "selector", "etiqueta", "texto", "huella_texto", "huella_html", "html", "caja", "fuente"],
               "region": ["pantalla", "tamano", "caja"], "pantalla": ["pantalla", "tamano"],
               "conexion": ["pantalla", "conexion"], "lienzo": []}[a["tipo"]]
        h += _faltan(a, req, "ancla.")
    x = c["contexto"]
    if not isinstance(x, dict):
        h.append("contexto: debe ser un objeto")
    else:
        h += _faltan(x, ["url", "rama", "commit", "sucio", "carril", "vista", "copia"], "contexto.")
        if "commit" in x and not COMMIT_RE.match(str(x["commit"])):
            h.append("contexto.commit: hash completo de 40 caracteres")
    v = c["vigencia"]
    if not isinstance(v, dict) or v.get("marca") not in ("vigente", "cambio", "ancla-perdida", "por-revisar"):
        h.append("vigencia.marca: vigente, cambio, ancla-perdida o por-revisar")
    if c["tomado"] is not None and not (isinstance(c["tomado"], dict) and "por" in c["tomado"] and "fecha" in c["tomado"]):
        h.append("tomado: debe ser null o {por, fecha, agente}")
    if c["ronda"] is not None and not RONDA_RE.match(str(c["ronda"])):
        h.append("ronda: debe ser null o R-NNN")
    if c["item"] is not None and not BL_RE.match(str(c["item"])):
        h.append("item: debe ser null o BL-NNN")
    for campo, req in (("hilo", ["fecha", "rol", "por", "texto"]), ("historial", ["estado", "fecha", "rol", "por"])):
        if not isinstance(c[campo], list):
            h.append("%s: debe ser una lista" % campo)
            continue
        for i, r in enumerate(c[campo]):
            if not isinstance(r, dict) or any(k not in r for k in req):
                h.append("%s[%d]: necesita %s" % (campo, i, ", ".join(req)))
            elif r["rol"] not in ("builder", "orquestador", "agente"):
                h.append("%s[%d].rol: builder, orquestador o agente" % (campo, i))
    return h


def estado_ilegitimo(c):
    """Hallazgos de legitimidad del historial (contrato.md §5.4): quién movió qué, y transiciones fuera de tabla."""
    h = []
    historial = c.get("historial")
    if not isinstance(historial, list):
        return h
    previo = None
    for i, r in enumerate(historial):
        if not isinstance(r, dict):
            continue
        est, rol = r.get("estado"), r.get("rol")
        if est in SOLO_BUILDER and rol != "builder":
            h.append("historial[%d]: «%s» atribuido al rol «%s»; solo lo mueve el builder" % (i, est, rol))
        if previo is None:
            if est not in ("borrador", "enviado"):
                h.append("historial[0]: un comentario nace en borrador o enviado, no en «%s»" % est)
        elif (previo, est) not in TRANSICIONES:
            h.append("historial[%d]: la transición «%s» → «%s» no está en la tabla" % (i, previo, est))
        previo = est
    if previo is not None and c.get("estado") != previo:
        h.append("estado «%s» distinto del último registro del historial «%s»" % (c.get("estado"), previo))
    return h


def validar_ronda(r, stem):
    if not isinstance(r, dict):
        return ["no es un objeto"]
    h = _faltan(r, ["version", "id", "enviada", "comentarios"])
    if h:
        return h
    if r["id"] != stem or not RONDA_RE.match(stem):
        h.append("id: «%s» no coincide con el nombre del archivo «%s» (R-NNN)" % (r["id"], stem))
    if not FECHA_RE.match(str(r["enviada"])):
        h.append("enviada: fecha ISO 8601 UTC con segundos y Z")
    if not isinstance(r["comentarios"], list) or not r["comentarios"] or not all(CB_RE.match(str(x)) for x in r["comentarios"]):
        h.append("comentarios: lista de uno o más CB-NNNN")
    return h


# ============================================================================================================
# 4. Chequeo
# ============================================================================================================

def listar_rutas(perfil, carpeta_app):
    """Ejecuta «Listar rutas» y devuelve las rutas (líneas que empiezan con «/»). CbError(70) si falla."""
    try:
        r = subprocess.run(perfil["listar_rutas"], shell=True, cwd=str(carpeta_app), capture_output=True,
                           text=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as e:
        raise CbError(70, "no se pudo ejecutar «Listar rutas»: %s" % e)
    if r.returncode != 0:
        raise CbError(70, "«Listar rutas» terminó con código %d: %s" % (r.returncode, (r.stderr or r.stdout).strip()[-300:]))
    return [l.strip() for l in r.stdout.splitlines() if l.strip().startswith("/")]


def _norm_ruta(r):
    return r.rstrip("/") or "/"


def ruta_coincide(patron, valor):
    """Una ruta con corchetes (`/salas/[id]/`) calza con cualquier valor en ese segmento (contrato.md §9)."""
    a, b = _norm_ruta(patron).split("/"), _norm_ruta(valor).split("/")
    for i, seg in enumerate(a):
        if seg.startswith("[...") and seg.endswith("]"):          # [...resto]: cualquier cola
            return len(b) > i
        if i >= len(b):
            return False
        if seg.startswith("[") and seg.endswith("]"):
            if not b[i]:
                return False
        elif seg != b[i]:
            return False
    return len(a) == len(b)


def hacer_chequeo(ctx, perfil, worktree=None, sin_rutas=False):
    """Valida los archivos y los contrasta con las rutas reales. Devuelve (hallazgos, rutas, pantallas, error_rutas)."""
    hallazgos = []

    def anotar(clase, donde, detalle):
        hallazgos.append({"clase": clase, "donde": donde, "detalle": detalle})

    raiz_pant = Path(worktree).resolve() if worktree else ctx.repo
    carpeta_pant = (raiz_pant / "creative-board" / "pantallas") if worktree else (ctx.dir / "pantallas")

    mapa = None
    try:
        mapa = leer_json(ctx.dir / "mapa.json")
        for d in validar_mapa(mapa):
            anotar("formato", "mapa.json", d)
    except FileNotFoundError:
        anotar("formato", "mapa.json", "no existe")
    except CbError as e:
        anotar("formato", "mapa.json", e.mensaje)
    tamanos = mapa["tamanos"] if isinstance(mapa, dict) and isinstance(mapa.get("tamanos"), dict) else None

    pantallas, errores = leer_carpeta(carpeta_pant)
    for e in errores:
        anotar("formato", e["donde"], e["detalle"])
    validas = {}
    for pid, p in pantallas.items():
        det = validar_pantalla(p, pid, tamanos)
        for d in det:
            anotar("formato", "pantallas/%s.json" % pid, d)
        if not det:
            validas[pid] = p
    vigentes = {pid: p for pid, p in validas.items() if p["retirada"] is None}

    for pid, p in validas.items():
        if p["retirada"] is not None:
            continue
        for c in p["conexiones"]:
            destino = validas.get(c["hacia"])
            if destino is None:
                anotar("conexion-rota", "%s#%s" % (pid, c["id"]), "apunta a «%s», que no existe en pantallas/" % c["hacia"])
            elif destino["retirada"] is not None:
                anotar("conexion-rota", "%s#%s" % (pid, c["id"]), "apunta a «%s», que está retirada" % c["hacia"])
        o = p["origen"]
        if o["tipo"] == "prototipo" and not (raiz_pant / o["valor"]).is_file():
            anotar("prototipo-sin-archivo", pid, "no existe el archivo %s" % o["valor"])

    # Comentarios y rondas: viven en la carpeta viva (checkout principal), no en el worktree.
    comentarios, errores = leer_carpeta(ctx.dir / "comentarios")
    for e in errores:
        anotar("formato", e["donde"], e["detalle"])
    rondas, errores = leer_carpeta(ctx.dir / "rondas")
    for e in errores:
        anotar("formato", e["donde"], e["detalle"])
    for cid, c in comentarios.items():
        det = validar_comentario(c, cid)
        for d in det:
            anotar("formato", "comentarios/%s.json" % cid, d)
        if det:
            continue
        for d in estado_ilegitimo(c):
            anotar("estado-ilegitimo", cid, d)
        if c["ronda"] is not None and c["ronda"] not in rondas:
            anotar("ronda-incompleta", cid, "dice estar en la ronda %s, que no tiene archivo" % c["ronda"])
        copia = c["contexto"].get("copia")
        if copia and c["estado"] in ("borrador", "enviado", "en-trabajo", "reabierto") and not (ctx.dir / copia).is_file():
            anotar("copia-ausente", cid, "la copia %s no está" % copia)
    for rid, r in rondas.items():
        det = validar_ronda(r, rid)
        for d in det:
            anotar("formato", "rondas/%s.json" % rid, d)
        if not det:
            for cid in r["comentarios"]:
                if cid not in comentarios:
                    anotar("ronda-incompleta", rid, "nombra a %s, que no existe" % cid)

    rutas, error_rutas = [], None
    if not sin_rutas:
        carpeta_app = raiz_pant / perfil["carpeta"]
        try:
            rutas = listar_rutas(perfil, carpeta_app)
        except CbError as e:
            error_rutas = e
        if error_rutas is None:
            for ruta in rutas:
                if not any(p["origen"]["tipo"] == "ruta" and ruta_coincide(ruta, p["origen"]["valor"]) for p in vigentes.values()):
                    anotar("ruta-sin-pantalla", ruta, "ninguna pantalla vigente la tiene como origen")
            for pid, p in vigentes.items():
                if p["origen"]["tipo"] == "ruta" and not any(ruta_coincide(r, p["origen"]["valor"]) for r in rutas):
                    anotar("pantalla-sin-ruta", pid, "la ruta %s ya no existe; candidata a retirarse" % p["origen"]["valor"])
    return hallazgos, len(rutas), len(vigentes), error_rutas


# ============================================================================================================
# 5. Servidor
# ============================================================================================================

class Bloqueador:
    """Decide qué destinos son analítica. Las reglas viajan al script de la pantalla como expresiones regulares
    para que el intermediario y el navegador apliquen exactamente lo mismo."""

    def __init__(self, patrones):
        self.reglas = []          # [(regex de host o None, regex de ruta o None)]
        for p in patrones:
            p = p.strip().lower()
            if not p:
                continue
            if p.startswith("/"):
                self.reglas.append((None, re.compile("^" + self._glob(p))))
            elif "/" in p:
                host, _, ruta = p.partition("/")
                self.reglas.append((re.compile(r"^(?:.*\.)?" + self._glob(host) + "$"), re.compile("^/" + self._glob(ruta))))
            else:
                self.reglas.append((re.compile(r"^(?:.*\.)?" + self._glob(p) + "$"), None))

    @staticmethod
    def _glob(texto):
        return ".*".join(re.escape(t) for t in texto.split("*"))

    def coincide(self, host, ruta="/"):
        host = (host or "").lower()
        if ":" in host and not host.startswith("["):
            host = host.split(":")[0]
        for h, r in self.reglas:
            if h is not None and not h.match(host):
                continue
            if r is not None and not r.match(ruta):
                continue
            return True
        return False

    def para_script(self):
        return [[h.pattern if h else None, r.pattern if r else None] for h, r in self.reglas]


class Servidor(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 128

    def handle_error(self, request, client_address):
        # Un cliente que cierra la conexión (la pantalla salió de la vista, se recargó) no es un error.
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError, BrokenPipeError)):
            super().handle_error(request, client_address)


def abrir_servidor(desde, manejador, excluir=()):
    """Servidor HTTP en el primer puerto libre desde `desde`, solo en 127.0.0.1."""
    for p in range(desde, desde + 200):
        if p in excluir:
            continue
        try:
            return Servidor(("127.0.0.1", p), manejador)
        except OSError:
            continue
    raise CbError(70, "no hay puertos libres desde %d" % desde)


# Cabeceras que no se reenvían tal cual (hop-by-hop) o que se recalculan.
HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers",
       "transfer-encoding", "upgrade", "content-length", "content-encoding"}
# Cabeceras que impedirían mostrar la página dentro del lienzo (interfaz.md §3).
BLOQUEAN_MARCO = {"x-frame-options", "content-security-policy", "content-security-policy-report-only",
                  "cross-origin-opener-policy", "cross-origin-embedder-policy", "cross-origin-resource-policy"}
ETIQUETA_SCRIPT = b'<script src="/__cb/pantalla.js" data-cb-injected></script>'
RUTA_BLOQUEADO = "/__cb/bloqueado"


def inyectar_script(cuerpo, bloqueador):
    """Agrega el script del visor al HTML.

    Va al INICIO del <head>, no antes de </head> (desviación de interfaz.md §3): así el script corre antes que
    cualquier otro y puede impedir que la analítica de la página salga. Si no hay <head>, va tras <html> o tras
    el doctype, nunca antes de él (el doctype debe ser lo primero).
    """
    for patron in (rb"<head(?:\s[^>]*)?>", rb"<html(?:\s[^>]*)?>", rb"\s*<!doctype[^>]*>"):
        m = re.search(patron, cuerpo, re.I)
        if m and (patron != rb"\s*<!doctype[^>]*>" or m.start() == 0):
            cuerpo = cuerpo[:m.end()] + ETIQUETA_SCRIPT + cuerpo[m.end():]
            break
    else:
        cuerpo = ETIQUETA_SCRIPT + cuerpo

    # Etiquetas estáticas que ya apuntan a analítica: se redirigen antes de que el navegador las pida.
    def sustituir(m):
        url = m.group(3).decode("utf-8", "replace")
        u = urllib.parse.urlsplit(url if not url.startswith("//") else "http:" + url)
        if u.hostname and bloqueador.coincide(u.hostname, u.path or "/"):
            return m.group(1) + m.group(2) + RUTA_BLOQUEADO.encode() + m.group(2)
        return m.group(0)
    return re.sub(rb"(\ssrc=)([\"'])((?:https?:)?//[^\"']+)\2", sustituir, cuerpo, flags=re.I)


PAGINA_502 = """<!doctype html><meta charset="utf-8"><title>Sin respuesta</title>
<body style="font:14px system-ui,sans-serif;margin:0;display:grid;place-items:center;height:100vh;color:#666;background:#f2f2f2">
<div style="text-align:center;padding:16px"><b>El servidor de desarrollo no responde</b><br>%s<br><small>Se reintenta solo.</small></div>
<script>setTimeout(function(){location.reload()},2000)</script>"""


class ManejadorIntermediario(http.server.BaseHTTPRequestHandler):
    """Un puerto del intermediario: reenvía a un servidor de desarrollo o sirve prototipos (archivos)."""
    protocol_version = "HTTP/1.0"      # una conexión por petición: simple, y permite cuerpos sin longitud

    def log_message(self, *a):
        pass

    @property
    def inter(self):
        return self.server.inter

    # ---- entrada -----------------------------------------------------------------------------------
    def _despachar(self):
        if not self.inter.host_valido(self.headers.get("Host")):
            return self._texto(403, "host no permitido")
        if self.path.startswith("/__cb/"):
            return self._propio()
        if self.inter.modo == "estatico":
            return self._estatico()
        if self.headers.get("Upgrade", "").lower() == "websocket":
            return self._tunel()
        return self._reenviar()

    do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = do_HEAD = do_OPTIONS = _despachar

    def _enviar(self, codigo, cuerpo, tipo, extra=None):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(cuerpo)

    def _texto(self, codigo, texto):
        self._enviar(codigo, texto.encode("utf-8"), "text/plain; charset=utf-8")

    # ---- rutas propias (prefijo reservado /__cb/) ----------------------------------------------------
    def _propio(self):
        ruta = urllib.parse.urlsplit(self.path).path
        if ruta == "/__cb/pantalla.js":
            config = {"lienzo_origen": self.inter.visor.origen_lienzo(),
                      "bloquear": self.inter.visor.bloqueador.para_script()}
            fuente = (DIR_VISOR / "pantalla.js").read_bytes()
            extra = DIR_VISOR / "pantalla_comentarios.js"          # pieza «Comentarios»: señalar, ubicar y copiar
            if extra.is_file():
                fuente += b"\n;\n" + extra.read_bytes()
            cuerpo = b"window.__CB_CONFIG=" + json.dumps(config).encode() + b";\n" + fuente
            return self._enviar(200, cuerpo, "text/javascript; charset=utf-8")
        if ruta == RUTA_BLOQUEADO:
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            self.inter.registrar_bloqueo((q.get("u") or [""])[0])
            return self._enviar(200, b"/* bloqueado por Creative Board */", "text/javascript; charset=utf-8")
        if ruta == "/__cb/estado":
            return self._enviar(200, json.dumps({"bloqueadas": self.inter.bloqueadas,
                                                  "destinos": sorted(self.inter.destinos_bloqueados)}).encode(),
                                "application/json")
        return self._texto(404, "no existe")

    # ---- prototipos ----------------------------------------------------------------------------------
    def _estatico(self):
        raiz = self.inter.destino.resolve()
        rel = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path).lstrip("/")
        partes = [p for p in rel.split("/") if p]
        if any(p.startswith(".") or p == ".." for p in partes):       # .git, .env, .local, escapes
            return self._texto(403, "no permitido")
        archivo = (raiz.joinpath(*partes)).resolve()
        if archivo.is_dir():
            archivo = archivo / "index.html"
        if raiz not in archivo.parents or not archivo.is_file():
            return self._texto(404, "no existe: /%s" % rel)
        tipo = mimetypes.guess_type(str(archivo))[0] or "application/octet-stream"
        cuerpo = archivo.read_bytes()
        if tipo == "text/html":
            cuerpo = inyectar_script(cuerpo, self.inter.visor.bloqueador)
        self._enviar(200, cuerpo, tipo + ("; charset=utf-8" if tipo.startswith("text/") else ""))

    # ---- reenvío a la app ----------------------------------------------------------------------------
    def _cabeceras_hacia_app(self):
        puerto = self.inter.destino
        mio = ("http://127.0.0.1:%d" % self.inter.puerto, "http://localhost:%d" % self.inter.puerto)
        propio = "http://localhost:%d" % puerto
        salida = {}
        for k, v in self.headers.items():
            if k.lower() in HOP or k.lower() == "host":
                continue
            if k.lower() in ("origin", "referer"):         # la app ve su propio origen
                for m in mio:
                    v = v.replace(m, propio)
            salida[k] = v
        salida["Host"] = "localhost:%d" % puerto           # los servidores de desarrollo rechazan hosts ajenos
        salida["Accept-Encoding"] = "identity"             # necesitamos leer el HTML sin descomprimir
        return salida

    def _reenviar(self):
        self.inter.visor.marcar_uso()
        puerto = self.inter.destino
        cuerpo = None
        if "Content-Length" in self.headers:
            cuerpo = self.rfile.read(int(self.headers["Content-Length"]))
        try:
            con = http.client.HTTPConnection("127.0.0.1", puerto, timeout=30)
            con.request(self.command, self.path, body=cuerpo, headers=self._cabeceras_hacia_app())
            resp = con.getresponse()
        except (OSError, http.client.HTTPException) as e:
            return self._sin_respuesta(e)
        try:
            tipo = resp.getheader("Content-Type", "")
            es_html = "text/html" in tipo.lower()
            if es_html:
                datos = resp.read()
                datos = inyectar_script(datos, self.inter.visor.bloqueador)
            self.send_response(resp.status, resp.reason)
            for k, v in resp.getheaders():
                lk = k.lower()
                if lk in HOP or lk in BLOQUEAN_MARCO or lk in ("date", "server"):
                    continue
                if lk == "location":                        # las redirecciones absolutas vuelven al intermediario
                    v = v.replace("http://localhost:%d" % puerto, "").replace("http://127.0.0.1:%d" % puerto, "")
                if es_html and lk in ("etag", "last-modified"):
                    continue                                # el HTML cambia con el script agregado
                self.send_header(k, v)
            if es_html:
                self.send_header("Content-Length", str(len(datos)))
                self.send_header("Cache-Control", "no-cache")
            elif resp.getheader("Content-Length") and self.command != "HEAD":
                self.send_header("Content-Length", resp.getheader("Content-Length"))
            self.end_headers()
            if self.command == "HEAD":
                return
            if es_html:
                self.wfile.write(datos)
            else:                                           # el resto pasa en trozos: sirve también para flujos
                while True:
                    trozo = resp.read1(65536)
                    if not trozo:
                        break
                    self.wfile.write(trozo)
                    self.wfile.flush()
        finally:
            con.close()

    def _sin_respuesta(self, error):
        if "text/html" in self.headers.get("Accept", ""):
            cuerpo = (PAGINA_502 % ("intermediario: sin respuesta del servidor de desarrollo (%s)" % error)).encode("utf-8")
            return self._enviar(502, cuerpo, "text/html; charset=utf-8")
        self._texto(502, "intermediario: sin respuesta del servidor de desarrollo (%s)" % error)

    # ---- recarga en caliente: túnel de WebSocket -------------------------------------------------------
    def _tunel(self):
        """Reenvía la petición de upgrade presentando el Host y el Origin que espera el servidor de desarrollo,
        y luego copia bytes en ambos sentidos. No se interpreta ni se bloquea nada (interfaz.md §3)."""
        puerto = self.inter.destino
        try:
            arriba = socket.create_connection(("127.0.0.1", puerto), timeout=5)
        except OSError as e:
            return self._sin_respuesta(e)
        cab = self._cabeceras_hacia_app()
        cab["Connection"] = "Upgrade"
        cab["Upgrade"] = "websocket"
        cab.pop("Accept-Encoding", None)
        peticion = "%s %s HTTP/1.1\r\n%s\r\n\r\n" % (self.command, self.path, "\r\n".join("%s: %s" % kv for kv in cab.items()))
        try:
            arriba.sendall(peticion.encode("latin-1"))
            arriba.settimeout(None)
            cliente = self.connection
            while True:
                listos, _, _ = select.select([cliente, arriba], [], [], 60)
                for s in listos:
                    datos = s.recv(65536)
                    if not datos:
                        return
                    (arriba if s is cliente else cliente).sendall(datos)
        except OSError:
            pass
        finally:
            arriba.close()
            self.close_connection = True


class Intermediario:
    """Un servidor HTTP con puerto propio: la app reenviada desde su servidor de desarrollo (`modo="app"`, destino =
    puerto) o los prototipos como archivos (`modo="estatico"`, destino = carpeta). Necesita puerto propio porque la
    app usa rutas absolutas (interfaz.md §3)."""

    def __init__(self, visor, modo, destino, puerto_desde, excluir=()):
        self.visor, self.modo, self.destino = visor, modo, destino
        self.srv = abrir_servidor(puerto_desde, ManejadorIntermediario, excluir)
        self.srv.inter = self
        self.puerto = self.srv.server_address[1]
        self.bloqueadas = 0
        self.destinos_bloqueados = set()
        threading.Thread(target=self.srv.serve_forever, daemon=True, name="intermediario-%d" % self.puerto).start()

    def host_valido(self, host):
        # Defensa contra «DNS rebinding»: solo se atiende a quien dice llamarse como esta dirección local.
        return host in ("127.0.0.1:%d" % self.puerto, "localhost:%d" % self.puerto)

    def registrar_bloqueo(self, destino):
        self.bloqueadas += 1
        if destino:
            self.destinos_bloqueados.add(destino[:100])

    def cerrar(self):
        threading.Thread(target=self.srv.shutdown, daemon=True).start()
        self.srv.server_close()


class Visor:
    """Estado del visor en ejecución: lectura de archivos, eventos hacia el lienzo y servidor de la app."""

    def __init__(self, ctx, perfil):
        self.ctx, self.perfil = ctx, perfil
        self.bloqueador = Bloqueador(patrones_analitica(perfil))
        self.puerto = None
        self.srv = None
        self.parar_ev = threading.Event()
        self.suscriptores = []
        self.lock_sub = threading.Lock()
        self.lock_visita = threading.Lock()
        self.lock_carriles = threading.Lock()
        self.base = {"estado": "apagado", "puerto": None, "intermediario": None, "pid": None, "ultimo_uso": None}
        self.salida_base = collections.deque(maxlen=40)
        self.proc_base = None
        self.inter_base = None
        self.inter_proto = None
        self._commit_cache = (0.0, None)
        self._novedades_cache = {}
        self.carriles = _CARRILES.Carriles(self) if _CARRILES else None      # pieza «Carriles» (cb_carriles.py)

    # ---- direcciones ---------------------------------------------------------------------------------
    def origen_lienzo(self):
        return "http://127.0.0.1:%d" % self.puerto

    # ---- arranque y cierre -----------------------------------------------------------------------------
    def arrancar(self, puerto_pedido):
        self.ctx.local.mkdir(parents=True, exist_ok=True)
        self.srv = abrir_servidor(puerto_pedido, ManejadorLienzo)
        self.srv.visor = self
        self.puerto = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True, name="lienzo").start()
        threading.Thread(target=self._vigilar, daemon=True, name="vigilante").start()
        self._escribir_visor_json()
        if self.carriles:
            self.carriles.iniciar()
        self._guardar_carriles()
        threading.Thread(target=self._levantar_base, daemon=True, name="app-base").start()

    def _escribir_visor_json(self):
        escribir_json(self.ctx.local / "visor.json", {
            "version": 1, "pid": os.getpid(), "puerto": self.puerto,
            "url": "http://127.0.0.1:%d/" % self.puerto, "iniciado": ahora()})

    def parar(self):
        self.parar_ev.set()
        if self.carriles:
            self.carriles.parar()                      # los servidores de los carriles no quedan huérfanos
        if self.proc_base is not None:
            detener_proceso(self.proc_base)
        for i in (self.inter_base, self.inter_proto):
            if i is not None:
                i.cerrar()
        self.base.update({"estado": "apagado", "puerto": None, "intermediario": None, "pid": None})
        with contextlib.suppress(OSError, CbError):
            self._guardar_carriles()
        with contextlib.suppress(OSError, ValueError, CbError):
            info = leer_json(self.ctx.local / "visor.json")
            if info.get("pid") == os.getpid():
                os.remove(self.ctx.local / "visor.json")
        if self.srv is not None:
            threading.Thread(target=self.srv.shutdown, daemon=True).start()

    # ---- servidor de desarrollo de la base --------------------------------------------------------------
    def _cambiar_base(self, **campos):
        self.base.update(campos)
        with contextlib.suppress(OSError, CbError):
            self._guardar_carriles()
        self.emitir("cambio", {"tipo": "carril", "id": "base"})

    def _levantar_base(self):
        """Levanta la app de la rama principal con el comando del perfil y espera a que responda."""
        perfil = self.perfil
        try:
            if "{puerto}" not in perfil["levantar"]:
                raise CbError(4, "«Levantar la app» debe contener {puerto}")
            self.inter_base = Intermediario(self, "app", None, PUERTO_INTERMEDIARIO)
            puerto_app = puerto_libre(PUERTO_APP, excluir=(self.puerto, self.inter_base.puerto))
            self.inter_base.destino = puerto_app
            self._cambiar_base(estado="levantando", puerto=puerto_app, intermediario=self.inter_base.puerto)
            comando = perfil["levantar"].replace("{puerto}", str(puerto_app))
            carpeta = self.ctx.repo / perfil["carpeta"]
            self.proc_base = subprocess.Popen(comando, shell=True, cwd=str(carpeta), stdin=subprocess.DEVNULL,
                                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                              errors="replace", start_new_session=True)
            self._cambiar_base(pid=self.proc_base.pid)
            threading.Thread(target=self._leer_salida, daemon=True).start()
            limite = time.time() + perfil["espera"]
            while time.time() < limite and not self.parar_ev.is_set():
                if self.proc_base.poll() is not None:
                    return self._cambiar_base(estado="error", error=self._ultimas_lineas())
                if responde_http(puerto_app):
                    self._cambiar_base(estado="vivo", error=None)
                    return self._vigilar_base()
                time.sleep(0.5)
            if not self.parar_ev.is_set():
                self._cambiar_base(estado="error", error="no respondió en %d s\n%s" % (perfil["espera"], self._ultimas_lineas()))
        except (CbError, OSError) as e:
            self._cambiar_base(estado="error", error=getattr(e, "mensaje", str(e)))

    def _leer_salida(self):
        for linea in self.proc_base.stdout:
            self.salida_base.append(linea.rstrip())

    def _ultimas_lineas(self):
        return "\n".join(list(self.salida_base)[-15:])

    def _vigilar_base(self):
        """Mientras el visor vive, el estado de la app sigue a lo que responde el puerto: si cae pasa a `error`, y si
        alguien la vuelve a levantar en ese puerto, vuelve a `vivo`."""
        while not self.parar_ev.wait(2.0):
            vivo = responde_http(self.base["puerto"], 1.5)
            if vivo and self.base["estado"] == "error":
                self._cambiar_base(estado="vivo", error=None)
            elif not vivo and self.base["estado"] == "vivo":
                self._cambiar_base(estado="error", error="el servidor de desarrollo dejó de responder\n" + self._ultimas_lineas())

    def marcar_uso(self):
        self.base["ultimo_uso"] = ahora()

    def intermediario_prototipos(self):
        if self.inter_proto is None:
            excluir = tuple(i.puerto for i in (self.inter_base,) if i) + (self.puerto,)
            self.inter_proto = Intermediario(self, "estatico", self.ctx.repo, PUERTO_INTERMEDIARIO, excluir)
        return self.inter_proto

    def _guardar_carriles(self):
        """`.local/carriles.json` (contrato.md §8). Esta pieza solo escribe la base; los carriles los deriva la
        pieza de carriles, que reemplaza la lista vacía."""
        with self.lock_carriles:
            ruta = self.ctx.local / "carriles.json"
            previo = {}
            with contextlib.suppress(FileNotFoundError, CbError):
                previo = leer_json(ruta)
            servidor = {k: self.base.get(k) for k in ("estado", "puerto", "intermediario", "pid", "ultimo_uso")}
            if self.base.get("error"):
                servidor["error"] = self.base["error"]
            escribir_json(ruta, {
                "version": 1, "actualizado": ahora(),
                "base": {"rama": self.perfil.get("rama") or "main", "commit": self.commit_actual(), "servidor": servidor},
                "carriles": self.carriles.lista() if self.carriles else (previo.get("carriles", []) if isinstance(previo, dict) else [])})

    # ---- eventos hacia el lienzo --------------------------------------------------------------------------
    def suscribir(self):
        q = queue.Queue()
        with self.lock_sub:
            self.suscriptores.append(q)
        return q

    def desuscribir(self, q):
        with self.lock_sub:
            if q in self.suscriptores:
                self.suscriptores.remove(q)

    def emitir(self, evento, datos):
        mensaje = ("event: %s\ndata: %s\n\n" % (evento, json.dumps(datos, ensure_ascii=False))).encode("utf-8")
        with self.lock_sub:
            for q in self.suscriptores:
                q.put(mensaje)

    def _instantanea(self):
        """Estado en disco de los archivos que el lienzo dibuja: (tipo, id) → (mtime, tamaño)."""
        resultado = {}
        d = self.ctx.dir
        with contextlib.suppress(OSError):
            st = os.stat(d / "mapa.json")
            resultado[("mapa", "mapa")] = (st.st_mtime_ns, st.st_size)
        for tipo, carpeta in (("pantalla", "pantallas"), ("comentario", "comentarios"), ("ronda", "rondas")):
            with contextlib.suppress(OSError):
                with os.scandir(d / carpeta) as it:
                    for e in it:
                        if e.name.endswith(".json") and not e.name.startswith("."):
                            with contextlib.suppress(OSError):
                                st = e.stat()
                                resultado[(tipo, e.name[:-5])] = (st.st_mtime_ns, st.st_size)
        return resultado

    def _vigilar(self):
        """Avisa cuando un archivo cambia en disco, lo haya escrito quien lo haya escrito (interfaz.md §3)."""
        previo = self._instantanea()
        while not self.parar_ev.wait(0.5):
            actual = self._instantanea()
            for clave in sorted(set(previo) | set(actual)):
                if previo.get(clave) != actual.get(clave):
                    self.emitir("cambio", {"tipo": clave[0], "id": clave[1]})
            previo = actual

    # ---- lectura de estado --------------------------------------------------------------------------------
    def commit_actual(self):
        t, valor = self._commit_cache
        if time.time() - t > 2:
            valor = commit_principal(self.ctx, self.perfil)
            self._commit_cache = (time.time(), valor)
        return valor

    def leer_visita(self):
        try:
            v = leer_json(self.ctx.local / "visita.json")
            if isinstance(v, dict):
                v.setdefault("ultima_visita", None)
                v.setdefault("vistas", {})
                return v
        except (FileNotFoundError, CbError):
            pass
        return {"version": 1, "ultima_visita": None, "vistas": {}}

    def estado(self):
        """Todo lo que el lienzo necesita para dibujar (`GET /api/estado`)."""
        d = self.ctx.dir
        errores = []
        try:
            mapa = leer_json(d / "mapa.json")
            for det in validar_mapa(mapa):
                errores.append({"donde": "mapa.json", "detalle": det})
            if errores:
                mapa = None
        except FileNotFoundError:
            mapa = None
            errores.append({"donde": "mapa.json", "detalle": "no existe"})
        except CbError as e:
            mapa = None
            errores.append({"donde": "mapa.json", "detalle": e.mensaje})
        crudas, e1 = leer_carpeta(d / "pantallas")
        errores += e1
        pantallas = []
        for pid, p in crudas.items():
            det = validar_pantalla(p, pid, mapa["tamanos"] if mapa else None)
            if det:
                errores += [{"donde": "pantallas/%s.json" % pid, "detalle": x} for x in det]
            else:
                pantallas.append(p)
        comentarios, e2 = leer_carpeta(d / "comentarios")
        rondas, e3 = leer_carpeta(d / "rondas")
        errores += e2 + e3
        visita = self.leer_visita()
        commit = self.commit_actual()
        with self.lock_carriles:
            carriles = {"version": 1, "actualizado": ahora(),
                        "base": {"rama": self.perfil.get("rama") or "main", "commit": commit,
                                 "servidor": {k: self.base.get(k) for k in ("estado", "puerto", "intermediario", "pid", "ultimo_uso", "error") if k in self.base}},
                        "carriles": self.carriles.lista(detalle=True) if self.carriles else []}
        prototipos = None
        if any(p["origen"]["tipo"] == "prototipo" and p["retirada"] is None for p in pantallas):
            prototipos = {"intermediario": self.intermediario_prototipos().puerto}
        pf = self.perfil
        return {
            "mapa": mapa, "pantallas": pantallas, "comentarios": list(comentarios.values()),
            "rondas": list(rondas.values()), "carriles": carriles, "visita": visita, "commit": commit,
            "perfil": {"activado": pf["activado"], "levantar": pf["levantar"], "carpeta": pf["carpeta"],
                       "listar_rutas": pf["listar_rutas"], "espera": pf["espera"], "tope": pf["tope"],
                       "analitica": pf["analitica"]},
            # Añadidos de esta pieza (los campos desconocidos se ignoran, contrato.md §1):
            "prototipos": prototipos, "errores": errores,
            "novedades": {"cambiadas": self._pantallas_cambiadas(pantallas, visita, commit)},
        }

    def _pantallas_cambiadas(self, pantallas, visita, commit):
        """Pantallas cuyos `archivos` cambiaron entre la última visita y hoy (contrato.md §10)."""
        previo = (visita.get("ultima_visita") or {}).get("commit")
        if not previo or not commit or previo == commit:
            return []
        if self._novedades_cache.get("clave") != (previo, commit):
            salida = git("diff", "--name-only", previo, commit, cwd=self.ctx.repo)
            self._novedades_cache = {"clave": (previo, commit), "archivos": (salida or "").splitlines()}
        archivos = self._novedades_cache["archivos"]
        cambiadas = []
        for p in pantallas:
            regs = [glob_a_regex(g) for g in (p.get("archivos") or [])]
            if any(r.match(a) for r in regs for a in archivos):
                cambiadas.append(p["id"])
        return cambiadas

    def actualizar_visita(self, cuerpo):
        """`POST /api/visita`: pantallas vistas, posición del lienzo y cierre de la visita."""
        if not isinstance(cuerpo, dict):
            raise ValueError("el cuerpo debe ser un objeto")
        vistas, lienzo = cuerpo.get("vistas"), cuerpo.get("lienzo")
        if vistas is not None and not (isinstance(vistas, list) and all(isinstance(k, str) and CLAVE_PANTALLA_RE.match(k) for k in vistas)):
            raise ValueError("«vistas» debe ser una lista de <pantalla>@<tamano>")
        if lienzo is not None:
            ok = isinstance(lienzo, dict) and all(isinstance(lienzo.get(k), (int, float)) and not isinstance(lienzo.get(k), bool)
                                                  and abs(lienzo[k]) < 1e9 for k in ("x", "y", "zoom")) and lienzo["zoom"] > 0
            if not ok:
                raise ValueError("«lienzo» debe ser {x, y, zoom} con números")
        with self.lock_visita:
            v = self.leer_visita()
            v["version"] = 1
            for k in vistas or []:
                v["vistas"][k] = ahora()
            if lienzo is not None:
                v["lienzo"] = {"x": lienzo["x"], "y": lienzo["y"], "zoom": lienzo["zoom"]}
            if cuerpo.get("cierre") is True:
                v["ultima_visita"] = {"fecha": ahora(), "commit": self.commit_actual()}
            escribir_json(self.ctx.local / "visita.json", v)
        return v


def cargar_carriles():
    """La pieza «Carriles» (interfaz.md §5), si existe `cb_carriles.py`. Se le entrega este mismo módulo para que
    no se cargue dos veces cuando `cb.py` corre como script."""
    if not (AQUI / "cb_carriles.py").is_file():
        return None
    try:
        import cb_carriles
        cb_carriles.CB = sys.modules[__name__]
        return cb_carriles
    except Exception as e:      # unos carriles rotos no deben impedir abrir el visor
        print("cb: no se pudo cargar la pieza de carriles (%s)" % e, file=sys.stderr)
        return None


_CARRILES = cargar_carriles()


# ---- rutas HTTP del lienzo -----------------------------------------------------------------------------------
# Cada pieza agrega las suyas a estas tablas: (método, expresión de la ruta, función). La función recibe el
# manejador y el resultado de `re.match`, y responde con `h.json(codigo, objeto)`.

def _ruta_ping(h, m):
    h.json(200, {"visor": "creative-board", "pid": os.getpid(), "dir": str(h.visor.ctx.dir)})


def _ruta_estado(h, m):
    h.json(200, h.visor.estado())


def _ruta_eventos(h, m):
    h.flujo_eventos()


def _ruta_visita(h, m):
    try:
        h.json(200, h.visor.actualizar_visita(h.cuerpo_json()))
    except ValueError as e:
        h.json(400, {"error": str(e)})


RUTAS_GET = [(re.compile(r"^/api/ping$"), _ruta_ping),
             (re.compile(r"^/api/estado$"), _ruta_estado),
             (re.compile(r"^/api/eventos$"), _ruta_eventos)]
RUTAS_POST = [(re.compile(r"^/api/visita$"), _ruta_visita)]
try:                                    # pieza «Comentarios» (interfaz.md §5): agrega sus rutas a estas tablas
    import cb_comentarios
    cb_comentarios.registrar(RUTAS_GET, RUTAS_POST)
except ImportError:
    pass
if _CARRILES:
    _CARRILES.registrar_rutas(RUTAS_GET, RUTAS_POST)
ESTATICOS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
             ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon", ".woff2": "font/woff2"}
# `pantalla.js` es del intermediario (lleva su configuración delante): no se sirve como archivo estático.
NO_ESTATICOS = {"pantalla.js"}


class ManejadorLienzo(http.server.BaseHTTPRequestHandler):
    """Puerto del lienzo: la página del tablero y la interfaz de datos `/api/` (interfaz.md §3)."""
    protocol_version = "HTTP/1.0"

    def log_message(self, *a):
        pass

    @property
    def visor(self):
        return self.server.visor

    def json(self, codigo, objeto):
        cuerpo = json.dumps(objeto, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(cuerpo)

    def cuerpo_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 1_000_000:
            raise ValueError("cuerpo demasiado grande")
        try:
            return json.loads(self.rfile.read(n) or b"null")
        except ValueError:
            raise ValueError("el cuerpo no es JSON válido")

    def _origenes_propios(self):
        p = self.visor.puerto
        return ("http://127.0.0.1:%d" % p, "http://localhost:%d" % p)

    def _despachar(self):
        # Solo se atiende a quien dice llamarse como esta dirección local (protege del «DNS rebinding»)...
        if self.headers.get("Host") not in tuple(o[len("http://"):] for o in self._origenes_propios()):
            return self.json(403, {"error": "host no permitido"})
        ruta = urllib.parse.urlsplit(self.path).path
        if self.command == "POST":
            # ...y toda escritura exige que el origen sea el del propio lienzo (spec: «solo local»).
            if self.headers.get("Origin") not in self._origenes_propios():
                return self.json(403, {"error": "origen no permitido"})
            for patron, fn in RUTAS_POST:
                m = patron.match(ruta)
                if m:
                    return fn(self, m)
            return self.json(404, {"error": "no existe"})
        if self.command in ("GET", "HEAD"):
            for patron, fn in RUTAS_GET:
                m = patron.match(ruta)
                if m:
                    return fn(self, m)
            return self._estatico(ruta)
        return self.json(404, {"error": "no existe"})

    do_GET = do_HEAD = do_POST = _despachar

    def _estatico(self, ruta):
        if ruta == "/":
            nombre = "lienzo.html"
        elif ruta.startswith("/visor/"):
            nombre = ruta[len("/visor/"):]
        else:
            return self.json(404, {"error": "no existe"})
        archivo = DIR_VISOR / nombre
        if "/" in nombre or nombre in NO_ESTATICOS or archivo.suffix not in ESTATICOS or not archivo.is_file():
            return self.json(404, {"error": "no existe"})
        cuerpo = archivo.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ESTATICOS[archivo.suffix])
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(cuerpo)

    def flujo_eventos(self):
        """`GET /api/eventos`: flujo `text/event-stream` con un `cambio` por archivo que cambia en disco."""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        q = self.visor.suscribir()
        try:
            self.wfile.write(b"retry: 2000\nevent: hola\ndata: {}\n\n")
            self.wfile.flush()
            while not self.visor.parar_ev.is_set():
                try:
                    mensaje = q.get(timeout=15)
                except queue.Empty:
                    mensaje = b": latido\n\n"
                self.wfile.write(mensaje)
                self.wfile.flush()
        except OSError:
            pass
        finally:
            self.visor.desuscribir(q)


# ============================================================================================================
# 6. Comandos
# ============================================================================================================

def salida(args, resumen, objeto, lineas=()):
    """Con --json, un solo objeto; en texto, un resumen en la primera línea y el detalle debajo."""
    if args.json:
        print(json.dumps(objeto, ensure_ascii=False))
    else:
        print(resumen)
        for l in lineas:
            print(l)


def visor_vivo(ctx):
    """El visor registrado en `.local/visor.json` si su proceso vive y su dirección responde; si no, None."""
    ruta = ctx.local / "visor.json"
    try:
        info = leer_json(ruta)
    except (FileNotFoundError, CbError):
        return None
    if not isinstance(info, dict) or not pid_vivo(info.get("pid")):
        return None
    ping = http_json(info.get("puerto", 0), "/api/ping")
    if ping and ping.get("visor") == "creative-board" and ping.get("dir") == str(ctx.dir):
        return info
    return None


@contextlib.contextmanager
def candado_abrir(ctx):
    """Serializa dos `abrir` simultáneos para que no levanten dos visores. Un candado de más de 30 s se rompe."""
    ctx.local.mkdir(parents=True, exist_ok=True)
    ruta = ctx.local / "abrir.lock"
    limite = time.time() + 30
    while True:
        try:
            fd = os.open(str(ruta), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(fd)
            break
        except FileExistsError:
            with contextlib.suppress(OSError):
                if time.time() - os.stat(ruta).st_mtime > 30:
                    os.remove(ruta)
                    continue
            if time.time() > limite:
                raise CbError(5, "otro `abrir` está en curso y no termina")
            time.sleep(0.2)
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            os.remove(ruta)


def cmd_abrir(args, ctx, perfil):
    requerir_activado(perfil, ctx)
    requerir_carpeta(ctx)
    with candado_abrir(ctx):
        info = visor_vivo(ctx)
        reutilizado = info is not None
        if not reutilizado:
            with contextlib.suppress(OSError):
                os.remove(ctx.local / "visor.json")           # un registro viejo no vale
            cmd = [sys.executable, str(Path(__file__).resolve()), "--dir", str(ctx.dir), "--perfil", str(ctx.perfil),
                   "--repo", str(ctx.repo), "_servir", "--puerto", str(args.puerto or PUERTO_LIENZO)]
            log = open(ctx.local / "visor.log", "ab")
            proc = subprocess.Popen(cmd, cwd=str(ctx.repo), stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                    start_new_session=True)        # sigue vivo cuando este comando termina
            log.close()
            limite = time.time() + 15
            while time.time() < limite:
                if proc.poll() is not None:
                    raise CbError(70, "el visor se detuvo al arrancar; ver %s" % (ctx.local / "visor.log"))
                try:
                    info = leer_json(ctx.local / "visor.json")
                except (FileNotFoundError, CbError):
                    info = None
                if info and info.get("pid") == proc.pid and http_json(info["puerto"], "/api/ping"):
                    break
                time.sleep(0.1)
            else:
                matar_grupo(proc.pid)
                raise CbError(5, "el visor no respondió en 15 segundos")
    if not args.sin_navegador:
        with contextlib.suppress(Exception):
            webbrowser.open(info["url"])
    salida(args, "visor %s · %s · pid %d" % (info["url"], "reutilizado" if reutilizado else "nuevo", info["pid"]),
           {"url": info["url"], "puerto": info["puerto"], "pid": info["pid"], "reutilizado": reutilizado})
    return 0


def cmd_servir(args, ctx, perfil):
    """Proceso del visor (lo lanza `abrir`; no es un comando para personas)."""
    visor = Visor(ctx, perfil)
    detener = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: detener.set())
    visor.arrancar(args.puerto)
    print("visor http://127.0.0.1:%d/ · pid %d" % (visor.puerto, os.getpid()), flush=True)
    while not detener.wait(0.5):
        pass
    visor.parar()
    time.sleep(0.3)
    return 0


def cmd_cerrar(args, ctx, perfil):
    info, apagados = None, 0
    with contextlib.suppress(FileNotFoundError, CbError):
        info = leer_json(ctx.local / "visor.json")
    if info and pid_vivo(info.get("pid")) and proceso_coincide(info["pid"], "cb.py"):
        os.kill(info["pid"], signal.SIGTERM)                  # el visor apaga sus servidores al recibirla
        limite = time.time() + 10
        while time.time() < limite and pid_vivo(info["pid"]):
            time.sleep(0.1)
        if pid_vivo(info["pid"]):
            matar_grupo(info["pid"], espera=1.0)
        apagados = 1
    # Servidores de desarrollo que pudieron quedar si el visor cayó sin limpiar.
    with contextlib.suppress(FileNotFoundError, CbError):
        c = leer_json(ctx.local / "carriles.json")
        servidores = [c.get("base", {}).get("servidor", {})] + [x.get("servidor", {}) for x in c.get("carriles", [])]
        for s in servidores:
            if pid_vivo(s.get("pid")) and s.get("puerto") and proceso_coincide(s["pid"], str(s["puerto"])):
                matar_grupo(s["pid"])
    with contextlib.suppress(OSError):
        os.remove(ctx.local / "visor.json")
    if not apagados:
        salida(args, "sin visor corriendo", {"cerrado": False, "pid": None})
    else:
        salida(args, "visor cerrado · pid %d" % info["pid"], {"cerrado": True, "pid": info["pid"]})
    return 0


def cmd_chequeo(args, ctx, perfil):
    requerir_activado(perfil, ctx)
    requerir_carpeta(ctx)
    if args.worktree and not Path(args.worktree).is_dir():
        raise CbError(4, "no existe el worktree %s" % args.worktree)
    hallazgos, n_rutas, n_pantallas, error_rutas = hacer_chequeo(ctx, perfil, args.worktree, args.sin_rutas)
    graves = [h for h in hallazgos if h["clase"] != "copia-ausente"]      # los avisos no cambian el código
    lineas = ["%s · %s · %s" % (h["clase"], h["donde"], h["detalle"]) for h in hallazgos]
    resumen = "chequeo · %d hallazgo%s · %d rutas · %d pantallas" % (len(hallazgos), "" if len(hallazgos) == 1 else "s", n_rutas, n_pantallas)
    salida(args, resumen, {"hallazgos": hallazgos, "rutas": n_rutas, "pantallas": n_pantallas}, lineas)
    if error_rutas:
        raise error_rutas
    return 1 if graves else 0


def cmd_sincronizar(args, ctx, perfil):
    requerir_activado(perfil, ctx)
    requerir_carpeta(ctx)
    hallazgos, _, _, _ = hacer_chequeo(ctx, perfil, sin_rutas=True)
    formato = [h for h in hallazgos if h["clase"] == "formato"]
    if formato:
        for h in formato:
            print("cb: formato · %s · %s" % (h["donde"], h["detalle"]), file=sys.stderr)
        raise CbError(3, "chequeo --sin-rutas encontró %d errores de formato; el mapa no se sincroniza" % len(formato))
    if args.commit:
        commit = git("rev-parse", "--verify", "--quiet", args.commit + "^{commit}", cwd=ctx.repo)
        if not commit or not COMMIT_RE.match(commit):
            raise CbError(4, "el commit «%s» no existe" % args.commit)
    else:
        commit = commit_principal(ctx, perfil)
        if not commit:
            raise CbError(4, "no se pudo leer el commit de la rama principal")
    mapa = leer_json(ctx.dir / "mapa.json")
    mapa["sincronizado"] = {"commit": commit, "fecha": ahora()}
    escribir_json(ctx.dir / "mapa.json", mapa)
    salida(args, "sincronizado · %s · %s" % (commit[:7], mapa["sincronizado"]["fecha"]), {"sincronizado": mapa["sincronizado"]})
    return 0


# ---- punto de entrada ------------------------------------------------------------------------------------

def extraer_opciones_globales(argv):
    """`--dir`, `--perfil`, `--repo` y `--json` valen antes o después del subcomando (así también para el canal)."""
    resto, globales, i = [], {"dir": None, "perfil": None, "repo": None, "json": False}, 0
    while i < len(argv):
        a = argv[i]
        if a == "--json":
            globales["json"] = True
        elif a in ("--dir", "--perfil", "--repo") and i + 1 < len(argv):
            globales[a[2:]] = argv[i + 1]
            i += 1
        elif a.startswith(("--dir=", "--perfil=", "--repo=")):
            clave, _, valor = a[2:].partition("=")
            globales[clave] = valor
        else:
            resto.append(a)
        i += 1
    return resto, globales


def montar_canal(sub):
    """Agrega los comandos del canal si existe `cb_canal.py` (interfaz.md §5). El canal registra sus subcomandos con
    `registrar(sub)` y deja en cada uno `set_defaults(func=...)`; `main` llama `func(args)` y usa su valor como
    código de salida."""
    if not (AQUI / "cb_canal.py").is_file():
        return
    try:
        import cb_canal
        cb_canal.registrar(sub)
    except Exception as e:      # un canal roto no debe impedir abrir el visor
        print("cb: no se pudo montar el canal del orquestador (%s)" % e, file=sys.stderr)


def construir_parser():
    p = argparse.ArgumentParser(prog="cb.py", description="Creative Board: tablero de pantallas y comentarios.",
                                epilog="Opciones globales (antes o después del comando): --dir RUTA, --perfil RUTA, --json.")
    sub = p.add_subparsers(dest="comando", metavar="comando")
    a = sub.add_parser("abrir", help="levanta el visor o reutiliza el que corre")
    a.add_argument("--puerto", type=int)
    a.add_argument("--sin-navegador", action="store_true")
    a.set_defaults(func=cmd_abrir, necesita_perfil=True)
    c = sub.add_parser("cerrar", help="apaga el visor y sus servidores")
    c.set_defaults(func=cmd_cerrar, necesita_perfil=False)
    q = sub.add_parser("chequeo", help="valida los archivos y contrasta el mapa con las rutas reales")
    q.add_argument("--worktree")
    q.add_argument("--sin-rutas", action="store_true")
    q.set_defaults(func=cmd_chequeo, necesita_perfil=True)
    s = sub.add_parser("sincronizar", help="anota en el mapa el commit contra el que quedó al día")
    s.add_argument("--commit")
    s.set_defaults(func=cmd_sincronizar, necesita_perfil=True)
    v = sub.add_parser("_servir")                  # interno: el proceso del visor
    v.add_argument("--puerto", type=int, default=PUERTO_LIENZO)
    v.set_defaults(func=cmd_servir, necesita_perfil=True)
    montar_canal(sub)
    return p


def main(argv=None):
    resto, globales = extraer_opciones_globales(list(sys.argv[1:] if argv is None else argv))
    parser = construir_parser()
    try:
        args = parser.parse_args(resto)
    except SystemExit as e:
        return 2 if e.code else 0
    for k, v in globales.items():                  # args.dir, args.perfil, args.repo y args.json, también para el canal
        setattr(args, k, v)
    if not getattr(args, "func", None):
        parser.print_usage(sys.stderr)
        print("cb: falta el comando", file=sys.stderr)
        return 2
    try:
        if not hasattr(args, "necesita_perfil"):   # comando del canal: `func(args)` resuelve lo suyo
            return int(args.func(args) or 0)
        ctx = resolver_contexto(args)
        perfil = leer_perfil(ctx.perfil) if args.necesita_perfil else None
        return int(args.func(args, ctx, perfil) or 0)
    except CbError as e:
        print("cb: %s" % e.mensaje, file=sys.stderr)
        return e.codigo
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
