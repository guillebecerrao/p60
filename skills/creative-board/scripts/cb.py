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
sys.path.insert(0, str(AQUI))
import cb_hogar as H  # noqa: E402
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
CB_RE = H.ID_CB
RONDA_RE = H.ID_R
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
    """Dónde está el tablero (interfaz.md §1). Envuelve un `Hogar` y conserva `repo`, `dir`, `perfil` y `local`,
    que son los del repo desde el que se invoca el comando."""

    def __init__(self, repo, dir_cb, perfil, hogar=None):
        self.repo = Path(repo)
        self.dir = Path(dir_cb)
        self.perfil = Path(perfil)
        self.hogar = hogar if hogar is not None else H.Hogar(dir_cb, repo, perfil)

    @property
    def local(self):
        return self.dir / ".local"

    @property
    def en_contexto(self):
        return self.hogar.modo == "contexto"


checkout_principal = H.checkout_principal


def resolver_contexto(args):
    """Resuelve el hogar con la regla de contrato.md §2.1 (la única) y carga sus orígenes."""
    try:
        hogar = H.resolver_hogar(Path.cwd(), args.dir, args.perfil, args.repo)
        repo = hogar.repo_invocante or hogar.dir.parent
        perfil = hogar.perfil_invocante or (repo / "backlog" / "PERFIL.md")
        ctx = Contexto(repo, hogar.dir, perfil, hogar)
        if hogar.modo == "contexto" and hogar.dir.is_dir():
            with contextlib.suppress(OSError):
                H.registrar_repo_local(hogar)
            hogar.atiende = H.que_atiende(hogar, getattr(args, "origen", None))
    except H.ErrorHogar as e:
        raise CbError(e.codigo, e.mensaje)
    return ctx


def _valor_linea(valor):
    return H._valor_linea(valor)


def leer_perfil(ruta):
    """Sección principal «Creative Board» de PERFIL.md y la «Rama principal» del mismo perfil."""
    return H.seccion_principal(ruta)


def patrones_analitica(perfil):
    a = perfil["analitica"]
    if a.get("ninguna"):
        return []
    return (ANALITICA_POR_DEFECTO if a["por_defecto"] else []) + list(a["extra"])


def requerir_activado(perfil, ctx):
    """Código 4 si Creative Board no está activado o falta un dato obligatorio (contrato.md §9, «Qué significa
    activado»). Con el hogar en contexto el tablero existe si existe el hogar con su `origenes.json`; el perfil solo
    se exige cuando el comando corre desde un repo de código."""
    if ctx.en_contexto and not ctx.perfil.is_file():
        return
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
    if ctx.hogar.bajo_p60 and not (ctx.dir / "origenes.json").is_file():
        raise CbError(4, "falta origenes.json en %s (el primer uso lo crea la skill)" % ctx.dir)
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


def validar_mapa(m, en_contexto=False):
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
    if s is not None and en_contexto:
        h.append("sincronizado: en un hogar en contexto debe ser null; se usa sincronizado_origenes")
    elif s is not None:
        if not isinstance(s, dict) or not COMMIT_RE.match(str(s.get("commit", ""))) or not FECHA_RE.match(str(s.get("fecha", ""))):
            h.append("sincronizado: debe ser null o {commit de 40 caracteres, fecha ISO 8601 UTC}")
    so = m.get("sincronizado_origenes")
    if so is not None:
        if not isinstance(so, dict):
            h.append("sincronizado_origenes: debe ser un objeto origen → {commit, fecha}")
        else:
            for oid, d in so.items():
                if not ID_RE.match(str(oid)) or not isinstance(d, dict) or not COMMIT_RE.match(str(d.get("commit", ""))) \
                        or not FECHA_RE.match(str(d.get("fecha", ""))):
                    h.append("sincronizado_origenes.%s: debe ser {commit de 40 caracteres, fecha ISO 8601 UTC}" % oid)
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


def validar_pantalla(p, stem, tamanos_mapa=None, origenes=None):
    """Hallazgos de formato de `pantallas/<id>.json` (contrato.md §4). `origenes`: ids válidos (incluido
    `contexto`); sin él no se valida `origen.de`, como en modo de respaldo."""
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
    if origenes is not None and isinstance(o, dict):
        de = o.get("de")
        if de is not None:
            if de not in origenes:
                h.append("origen.de: «%s» no está en origenes.json" % de)
        elif o.get("tipo") == "ruta" and len([i for i in origenes if i != "contexto"]) != 1:
            h.append("origen.de: falta, y con más de una app (o ninguna) no se puede deducir")
    if p.get("trabajo") is not None and not _es_texto(p["trabajo"]):
        h.append("trabajo: debe ser texto o null")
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


def validar_comentario(c, stem, origenes=None):
    """Hallazgos de formato de `comentarios/CB-ID.json` (contrato.md §5), sin la legitimidad del historial."""
    if not isinstance(c, dict):
        return ["no es un objeto"]
    h = _faltan(c, ["version", "id", "texto", "autor", "creado", "actualizado", "camino", "estado", "ancla",
                    "contexto", "vigencia", "tomado", "ronda", "item", "hilo", "historial"])
    if h:
        return h
    if c["id"] != stem or not CB_RE.match(stem):
        h.append("id: «%s» no coincide con el nombre del archivo «%s» (CB-xxxx-xxxx o CB-NNNN)" % (c["id"], stem))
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
    if origenes is not None and c.get("origen") is not None and c["origen"] not in origenes:
        h.append("origen: «%s» no está en origenes.json" % c["origen"])
    if c.get("trabajo") is not None and not _es_texto(c["trabajo"]):
        h.append("trabajo: debe ser texto o null")
    if isinstance(x, dict) and x.get("tablero_rama") is not None and not _es_texto(x["tablero_rama"]):
        h.append("contexto.tablero_rama: debe ser texto")
    v = c["vigencia"]
    if not isinstance(v, dict) or v.get("marca") not in ("vigente", "cambio", "ancla-perdida", "por-revisar"):
        h.append("vigencia.marca: vigente, cambio, ancla-perdida o por-revisar")
    if c["tomado"] is not None and not (isinstance(c["tomado"], dict) and "por" in c["tomado"] and "fecha" in c["tomado"]):
        h.append("tomado: debe ser null o {por, fecha, agente}")
    if c["ronda"] is not None and not RONDA_RE.match(str(c["ronda"])):
        h.append("ronda: debe ser null o R-xxxx-xxxx (o R-NNN)")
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
        h.append("id: «%s» no coincide con el nombre del archivo «%s» (R-xxxx-xxxx o R-NNN)" % (r["id"], stem))
    if not FECHA_RE.match(str(r["enviada"])):
        h.append("enviada: fecha ISO 8601 UTC con segundos y Z")
    if not isinstance(r["comentarios"], list) or not r["comentarios"] or not all(CB_RE.match(str(x)) for x in r["comentarios"]):
        h.append("comentarios: lista de uno o más CB-xxxx-xxxx")
    return h


def validar_origenes(o):
    """Hallazgos de `origenes.json` (contrato.md §11)."""
    if not isinstance(o, dict):
        return ["no es un objeto"]
    h = _faltan(o, ["version", "origenes"])
    if h:
        return h
    if o["version"] != VERSION_FORMATO:
        h.append("version: debe ser %d" % VERSION_FORMATO)
    if o.get("tope_servidores") is not None and not (_es_entero(o["tope_servidores"]) and o["tope_servidores"] >= 1):
        h.append("tope_servidores: entero mayor o igual a 1")
    if not isinstance(o["origenes"], list):
        return h + ["origenes: debe ser una lista"]
    vistos = set()
    for i, d in enumerate(o["origenes"]):
        if not isinstance(d, dict):
            h.append("origenes[%d]: debe ser un objeto" % i)
            continue
        ident = d.get("id")
        if not isinstance(ident, str) or not ID_RE.match(ident):
            h.append("origenes[%d].id: debe ser un id (kebab-case)" % i)
        elif ident == "contexto":
            h.append("origenes[%d].id: «contexto» está reservado (existe siempre, no se declara)" % i)
        elif ident in vistos:
            h.append("origenes[%d].id: «%s» está repetido" % (i, ident))
        vistos.add(ident)
        if not _es_texto(d.get("nombre")):
            h.append("origenes[%d].nombre: texto no vacío" % i)
        if d.get("tipo") != "app":
            h.append("origenes[%d].tipo: hoy el único tipo es «app»" % i)
        if not _es_texto(d.get("repo")):
            h.append("origenes[%d].repo: ruta relativa a la raíz del repo de contexto" % i)
        if d.get("perfil") is not None and not _es_texto(d["perfil"]):
            h.append("origenes[%d].perfil: ruta relativa a repo, o ausente" % i)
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


def _origen_de_worktree(hogar, worktree):
    """El origen de tipo app cuyo repo contiene ese worktree (comparando `git worktree list`), o None."""
    wt = Path(worktree).resolve()
    principal = H.checkout_principal(wt)
    if principal is None:
        return None
    for ident, o in H.cargar_origenes(hogar).items():
        if o.tipo == "app" and o.repo is not None and o.repo.resolve() == principal.resolve():
            return ident
    return None


IGNORADOS_HOGAR = (".local/", "copias/")


def gitignore_faltante(hogar_dir):
    """Las entradas de `IGNORADOS_HOGAR` que el `.gitignore` del hogar no tiene (todas, si el archivo no existe)."""
    try:
        lineas = {l.strip().lstrip("/") for l in (Path(hogar_dir) / ".gitignore").read_text(encoding="utf-8").splitlines()}
    except (OSError, ValueError):
        lineas = set()
    return [e for e in IGNORADOS_HOGAR if e not in lineas and e.rstrip("/") not in lineas]


def asegurar_gitignore(hogar_dir):
    """Crea o completa el `.gitignore` del hogar para que `copias/` (DOM completo de la app, con lo que haya en los
    campos de texto) y `.local/` no se versionen. Solo escribe dentro del tablero; no corre git. Devuelve lo agregado."""
    faltan = gitignore_faltante(hogar_dir)
    if faltan:
        ruta = Path(hogar_dir) / ".gitignore"
        try:
            previo = ruta.read_text(encoding="utf-8")
        except (OSError, ValueError):
            previo = ""
        if previo and not previo.endswith("\n"):
            previo += "\n"
        with contextlib.suppress(OSError):
            ruta.write_text(previo + "".join(e + "\n" for e in faltan), encoding="utf-8")
    return faltan


def hacer_chequeo(ctx, perfil, worktree=None, sin_rutas=False, origenes=None):
    """Valida los archivos y los contrasta con las rutas reales. Devuelve (hallazgos, rutas, pantallas, error_rutas).

    Con el hogar en contexto, `origenes` son los ids que la sesión atiende (o los de `--origen`): las rutas se
    comparan por origen, cada uno contra la base de su repo. En modo de respaldo, como siempre."""
    hogar = ctx.hogar
    en_contexto = hogar.modo == "contexto"
    hallazgos = []

    def anotar(clase, donde, detalle, origen=None):
        h = {"clase": clase, "donde": donde, "detalle": detalle}
        if origen is not None and en_contexto:
            h["origen"] = origen
        hallazgos.append(h)

    falta_ig = gitignore_faltante(ctx.dir)
    if falta_ig:
        anotar("gitignore", ".gitignore", "el hogar no ignora %s: una copia lleva el DOM completo de la app, con los valores de "
               "los campos de texto, y un `git add -A` la subiría (`cb.py abrir` lo completa)" % " ni ".join(falta_ig))

    ids_origen = None
    if en_contexto:
        try:
            odatos = leer_json(ctx.dir / "origenes.json")
            for d in validar_origenes(odatos):
                anotar("formato", "origenes.json", d)
        except FileNotFoundError:
            anotar("formato", "origenes.json", "no existe")
        except CbError as e:
            anotar("formato", "origenes.json", e.mensaje)
        if not hogar.bajo_p60:
            anotar("formato", "origenes.json", "un hogar en el repo de código no lleva origenes.json: un producto que "
                   "junta dos repos primero crea su repo de contexto")
        todos = H.cargar_origenes(hogar)
        ids_origen = set(todos)
        for oid, o in todos.items():
            if o.estado != "listo":
                anotar("origen", oid, o.motivo or "no se pudo resolver en esta máquina")

    raiz_pant = Path(worktree).resolve() if worktree else ctx.repo
    carpeta_pant = (raiz_pant / "creative-board" / "pantallas") if (worktree and not en_contexto) else (ctx.dir / "pantallas")

    mapa = None
    try:
        mapa = leer_json(ctx.dir / "mapa.json")
        for d in validar_mapa(mapa, en_contexto):
            anotar("formato", "mapa.json", d)
    except FileNotFoundError:
        anotar("formato", "mapa.json", "no existe")
    except CbError as e:
        anotar("formato", "mapa.json", e.mensaje)
    tamanos = mapa["tamanos"] if isinstance(mapa, dict) and isinstance(mapa.get("tamanos"), dict) else None
    if (ctx.dir / "posiciones.json").is_file():              # solo se valida el formato: lo escribe el visor
        try:
            pos = leer_json(ctx.dir / "posiciones.json")
            if not isinstance(pos, dict) or not isinstance(pos.get("pantallas"), dict) or not all(
                    CLAVE_PANTALLA_RE.match(str(k)) and isinstance(v, dict) and _es_entero(v.get("x")) and _es_entero(v.get("y"))
                    for k, v in pos["pantallas"].items()):
                anotar("formato", "posiciones.json", "debe ser {version, pantallas: {<pantalla>@<tamano>: {x, y}}} con enteros")
        except CbError as e:
            anotar("formato", "posiciones.json", e.mensaje)

    pantallas, errores = leer_carpeta(carpeta_pant)
    for e in errores:
        anotar("formato", e["donde"], e["detalle"])
    validas = {}
    for pid, p in pantallas.items():
        det = validar_pantalla(p, pid, tamanos, ids_origen)
        for d in det:
            anotar("formato", "pantallas/%s.json" % pid, d)
        if not det:
            validas[pid] = p
    vigentes = {pid: p for pid, p in validas.items() if p["retirada"] is None}

    def repo_de(p):
        """Dónde buscar el archivo de un prototipo: el repo de su origen (en respaldo, el worktree o el repo)."""
        if not en_contexto:
            return raiz_pant
        o = H.cargar_origenes(hogar).get(H.origen_de_pantalla(p, hogar))
        return o.repo if o is not None and o.estado == "listo" else None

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
        if o["tipo"] == "prototipo":
            raiz = repo_de(p)
            if raiz is not None and not (raiz / o["valor"]).is_file():
                anotar("prototipo-sin-archivo", pid, "no existe el archivo %s" % o["valor"], H.origen_de_pantalla(p, hogar))

    # Comentarios y rondas: viven en la carpeta viva (checkout principal), no en el worktree.
    comentarios, errores = leer_carpeta(ctx.dir / "comentarios")
    for e in errores:
        anotar("formato", e["donde"], e["detalle"])
    rondas, errores = leer_carpeta(ctx.dir / "rondas")
    for e in errores:
        anotar("formato", e["donde"], e["detalle"])
    for cid, c in comentarios.items():
        det = validar_comentario(c, cid, ids_origen)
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
    if sin_rutas:
        return hallazgos, 0, len(vigentes), None
    if not en_contexto:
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

    # Hogar en contexto: rutas por origen, cada uno contra la base de su repo (y, con --worktree, contra ese worktree).
    todos = H.cargar_origenes(hogar)
    elegidos = [i for i in (origenes if origenes is not None else list(todos)) if i is not None and i != "contexto"]
    del_worktree = _origen_de_worktree(hogar, worktree) if worktree else None
    if worktree:
        if del_worktree is None:
            raise CbError(4, "el worktree %s no es de ningún origen de tipo app de origenes.json" % worktree)
        elegidos = [del_worktree] if del_worktree in elegidos else []
        if not elegidos:
            raise CbError(4, "esta sesión no atiende el origen «%s» del worktree" % del_worktree)
    n_rutas = 0
    for oid in elegidos:
        o = todos.get(oid)
        if o is None or o.estado != "listo" or not o.datos or not o.datos.get("listar_rutas"):
            continue                                  # ya se informó como `origen`
        propias = {pid: p for pid, p in vigentes.items() if p["origen"]["tipo"] == "ruta" and H.origen_de_pantalla(p, hogar) == oid}
        try:
            base = listar_rutas(o.datos, o.repo / o.datos["carpeta"])
            en_wt = listar_rutas(o.datos, Path(worktree).resolve() / o.datos["carpeta"]) if worktree else None
        except CbError as e:
            error_rutas = error_rutas or e
            continue
        revisar = en_wt if en_wt is not None else base
        n_rutas += len(revisar)
        for ruta in revisar:
            if not any(ruta_coincide(ruta, p["origen"]["valor"]) for p in propias.values()):
                anotar("ruta-sin-pantalla", ruta, "ninguna pantalla vigente de «%s» la tiene como origen" % oid, oid)
        existentes = list(base) + list(en_wt or [])
        sin_base = [pid for pid, p in propias.items() if not any(ruta_coincide(r, p["origen"]["valor"]) for r in existentes)]
        if sin_base and _CARRILES is not None:      # una pantalla cuyo código aún no se integra no es un hallazgo
            for w in _CARRILES.listar_worktrees(o.repo):
                if Path(w["worktree"]).resolve() in (o.repo.resolve(), Path(worktree).resolve() if worktree else None):
                    continue
                try:
                    existentes += listar_rutas(o.datos, Path(w["worktree"]) / o.datos["carpeta"])
                except CbError:
                    continue
        for pid in sin_base:
            p = propias[pid]
            if not any(ruta_coincide(r, p["origen"]["valor"]) for r in existentes):
                anotar("pantalla-sin-ruta", pid, "la ruta %s no existe en la base ni en ningún worktree de «%s»; candidata a retirarse"
                       % (p["origen"]["valor"], oid), oid)
    return hallazgos, n_rutas, len(vigentes), error_rutas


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
            fuente = (DIR_VISOR / "scrollpareja.js").read_bytes() + b"\n;\n" + (DIR_VISOR / "pantalla.js").read_bytes()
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


class Fachada:
    """Lo que el intermediario espera de `visor`, atado a un origen: su bloqueador de analítica y su marca de uso."""

    def __init__(self, visor, bloqueador, marcar=None):
        self._visor, self.bloqueador, self._marcar = visor, bloqueador, marcar

    def origen_lienzo(self):
        return self._visor.origen_lienzo()

    def marcar_uso(self):
        if self._marcar:
            self._marcar()


def _puerto_disponible(p):
    try:
        puerto_libre(p, tope=1)
        return True
    except CbError:
        return False


class Base:
    """La app de la rama principal de un origen: su servidor de desarrollo y su intermediario (contrato.md §8)."""

    def __init__(self, visor, origen, perfil):
        self.visor, self.origen, self.perfil = visor, origen, perfil
        self.id = origen.id
        self.repo = Path(origen.repo)
        self.estado = {"estado": "apagado", "puerto": None, "intermediario": None, "pid": None, "ultimo_uso": None}
        self.salida = collections.deque(maxlen=40)
        self.proc = None
        self.inter = None
        self.gen = 0
        self._cierre = threading.Lock()     # `detener` y el lanzamiento del proceso no se cruzan
        self.bloqueador = Bloqueador(patrones_analitica(perfil))
        self.fachada = Fachada(visor, self.bloqueador, self.marcar_uso)

    def marcar_uso(self):
        self.estado["ultimo_uso"] = ahora()

    def ocupa(self):
        return self.proc is not None and self.proc.poll() is None

    def _cambiar(self, gen=None, **campos):
        if gen is not None and gen != self.gen:
            return False
        self.estado.update(campos)
        with contextlib.suppress(OSError, CbError):
            self.visor._guardar_carriles()
        self.visor.emitir("cambio", {"tipo": "carril", "id": "base" if not self.visor.en_contexto else "base:" + self.id})
        return True

    def arrancar(self):
        with self._cierre:
            self.gen += 1
            gen = self.gen
        self.salida.clear()
        threading.Thread(target=self.levantar, args=(gen,), daemon=True, name="app-" + self.id).start()

    def levantar(self, gen):
        """Levanta la app de la rama principal con el comando del perfil y espera a que responda."""
        perfil, v = self.perfil, self.visor
        try:
            if "{puerto}" not in (perfil["levantar"] or ""):
                raise CbError(4, "«Levantar la app» debe contener {puerto}")
            with v.lock_puertos:
                inter = Intermediario(self.fachada, "app", None, PUERTO_INTERMEDIARIO, tuple(v.puertos_usados()))
                with self._cierre:
                    if gen != self.gen:             # llegó un `cerrar` (u otro arranque) antes de empezar
                        inter.cerrar()
                        return
                    self.inter = inter
                if perfil.get("puerto"):
                    puerto_app = perfil["puerto"]
                    if not _puerto_disponible(puerto_app):
                        raise CbError(70, "el puerto %d, fijo en el perfil, está ocupado por otra cosa" % puerto_app)
                else:
                    puerto_app = puerto_libre(PUERTO_APP, excluir=tuple(v.puertos_usados() | {self.inter.puerto}))
                self.inter.destino = puerto_app
                self._cambiar(gen, estado="levantando", puerto=puerto_app, intermediario=self.inter.puerto)
            comando = perfil["levantar"].replace("{puerto}", str(puerto_app))
            carpeta = self.repo / perfil["carpeta"]
            with self._cierre:
                if gen != self.gen or v.parar_ev.is_set():      # `detener` ya pasó: no se lanza nada que nadie registre
                    return
                self.proc = proc = subprocess.Popen(comando, shell=True, cwd=str(carpeta), stdin=subprocess.DEVNULL,
                                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                                    errors="replace", start_new_session=True)
            self._cambiar(gen, pid=proc.pid)
            threading.Thread(target=self._leer_salida, args=(proc,), daemon=True).start()
            limite = time.time() + perfil["espera"]
            while time.time() < limite and not v.parar_ev.is_set() and gen == self.gen:
                if proc.poll() is not None:
                    return self._cambiar(gen, estado="error", error=self._ultimas_lineas())
                if responde_http(puerto_app):
                    self._cambiar(gen, estado="vivo", error=None)
                    return self._vigilar(gen)
                time.sleep(0.5)
            if not v.parar_ev.is_set() and gen == self.gen:
                self._cambiar(gen, estado="error", error="no respondió en %d s\n%s" % (perfil["espera"], self._ultimas_lineas()))
                # el proceso sigue: un servidor de desarrollo real puede tardar. Se sigue vigilando el puerto y,
                # cuando responda, pasa solo a `vivo`.
                self._vigilar(gen)
        except (CbError, OSError) as e:
            self._cambiar(gen, estado="error", error=getattr(e, "mensaje", str(e)))

    def _leer_salida(self, proc):
        with contextlib.suppress(ValueError, OSError):
            for linea in proc.stdout:
                self.salida.append(linea.rstrip())

    def _ultimas_lineas(self):
        return "\n".join(list(self.salida)[-15:])

    def _vigilar(self, gen):
        """Mientras el visor vive, el estado de la app sigue a lo que responde el puerto: si cae pasa a `error`, y si
        alguien la vuelve a levantar en ese puerto, vuelve a `vivo`."""
        while not self.visor.parar_ev.wait(2.0) and gen == self.gen:
            vivo = responde_http(self.estado["puerto"], 1.5)
            if vivo and self.estado["estado"] == "error":
                self._cambiar(gen, estado="vivo", error=None)
            elif not vivo and self.estado["estado"] == "vivo":
                self._cambiar(gen, estado="error", error="el servidor de desarrollo dejó de responder\n" + self._ultimas_lineas())

    def detener(self, guardar=True):
        """Apaga el servidor y su intermediario (cierra el visor, o el builder la apaga a mano)."""
        with self._cierre:
            self.gen += 1
            proc, inter = self.proc, self.inter
            self.proc = self.inter = None
        if proc is not None:
            detener_proceso(proc)
            with contextlib.suppress(Exception):
                proc.stdout.close()
        if inter is not None:
            inter.cerrar()
        self.estado.update(estado="apagado", puerto=None, intermediario=None, pid=None, error=None)
        if guardar:
            self._cambiar()


class Visor:
    """Estado del visor en ejecución: lectura de archivos, eventos hacia el lienzo y servidores de cada origen."""

    def __init__(self, ctx, perfil):
        self.ctx, self.perfil = ctx, perfil
        self.hogar = ctx.hogar
        self.en_contexto = self.hogar.modo == "contexto"
        if self.en_contexto:
            self.origenes = dict(H.cargar_origenes(self.hogar))
        else:       # modo de respaldo: un hogar con un solo origen, `app`, cuyo repo es el del perfil
            self.origenes = {"app": H.Origen("app", "app", "app", ctx.repo, ctx.perfil, perfil, perfil.get("rama") or "main")}
        self.bases = {o.id: Base(self, o, o.datos if self.en_contexto else perfil)
                      for o in self.origenes.values() if o.tipo == "app" and o.estado == "listo" and o.datos}
        self.bloqueador = next(iter(self.bases.values())).bloqueador if self.bases else Bloqueador(ANALITICA_POR_DEFECTO)
        self.puerto = None
        self.srv = None
        self.parar_ev = threading.Event()
        self.suscriptores = []
        self.lock_sub = threading.Lock()
        self.lock_visita = threading.Lock()
        self.lock_carriles = threading.Lock()
        self.lock_puertos = threading.RLock()
        self.lock_posiciones = threading.Lock()
        self.inter_protos = {}
        self._commit_cache = {}
        self._rama_cache = (0.0, None)
        self._rutas_cache, self._rutas_pend = {}, set()
        self._novedades_cache = {}
        self.carriles = _CARRILES.Carriles(self) if _CARRILES else None      # pieza «Carriles» (cb_carriles.py)

    # ---- alias del modo de respaldo -----------------------------------------------------------------------
    @property
    def base(self):
        """Estado de la base del origen `app` (modo de respaldo), o de la primera base."""
        b = self.bases.get("app") or next(iter(self.bases.values()), None)
        return b.estado if b else {"estado": "sin-repo", "puerto": None, "intermediario": None, "pid": None, "ultimo_uso": None}

    @property
    def proc_base(self):
        b = self.bases.get("app") or next(iter(self.bases.values()), None)
        return b.proc if b else None

    def marcar_uso(self):
        for b in self.bases.values():
            if b.id == "app":
                b.marcar_uso()

    def origenes_app(self):
        return [o for o in self.origenes.values() if o.tipo == "app" and o.estado == "listo"]

    def tope(self):
        """Servidores de desarrollo simultáneos en todo el tablero (contrato.md §8)."""
        if self.en_contexto:
            d = {}
            with contextlib.suppress(FileNotFoundError, CbError):
                d = leer_json(self.hogar.dir / "origenes.json")
            n = d.get("tope_servidores") if isinstance(d, dict) else None
            if _es_entero(n) and n >= 1:
                return n
            return 2 + len([o for o in self.origenes.values() if o.tipo == "app"])
        return self.perfil["tope"]

    def bases_ocupadas(self):
        return [b for b in self.bases.values() if b.ocupa()]

    def puertos_usados(self):
        usados = {self.puerto} if self.puerto else set()
        for b in self.bases.values():
            usados.update(p for p in (b.estado.get("puerto"), b.estado.get("intermediario")) if p)
        usados.update(i.puerto for i in self.inter_protos.values())
        if self.carriles:
            usados.update(self.carriles.puertos())
        return usados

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
        tope = self.tope()
        for i, b in enumerate(self.bases.values()):          # en el orden de origenes.json, hasta el tope
            if i < tope:
                b.arrancar()

    def _escribir_visor_json(self):
        escribir_json(self.ctx.local / "visor.json", {
            "version": 1, "pid": os.getpid(), "puerto": self.puerto,
            "url": "http://127.0.0.1:%d/" % self.puerto, "iniciado": ahora()})

    def parar(self):
        self.parar_ev.set()
        if self.carriles:
            self.carriles.parar()                      # los servidores de los carriles no quedan huérfanos
        for b in self.bases.values():
            b.detener(guardar=False)
        for i in self.inter_protos.values():
            i.cerrar()
        with contextlib.suppress(OSError, CbError):
            self._guardar_carriles()
        with contextlib.suppress(OSError, ValueError, CbError):
            info = leer_json(self.ctx.local / "visor.json")
            if info.get("pid") == os.getpid():
                os.remove(self.ctx.local / "visor.json")
        if self.srv is not None:
            threading.Thread(target=self.srv.shutdown, daemon=True).start()

    # ---- bases: abrir y cerrar a mano ------------------------------------------------------------------------
    def abrir_origen(self, oid):
        """`POST /api/origenes/<id>/abrir`. Con el tope alcanzado se apaga un carril sin uso; las bases solo ceden
        su lugar a otra base abierta a mano. Devuelve el estado de la base, o None si el origen no tiene servidor."""
        b = self.bases.get(oid)
        if b is None:
            return None
        if b.estado["estado"] in ("levantando", "vivo"):
            return b.estado
        if b.estado["estado"] == "error" or b.ocupa():
            b.detener()                     # un reintento no deja huérfano el servidor anterior
        ocupados = len(self.bases_ocupadas()) + (self.carriles.ocupados() if self.carriles else 0)
        if ocupados >= self.tope():
            liberado = self.carriles.liberar() if self.carriles else False
            if not liberado:
                otras = sorted((x for x in self.bases_ocupadas() if x is not b), key=lambda x: x.estado.get("ultimo_uso") or "")
                if otras:
                    otras[0].detener()
                else:
                    b.estado["error"] = "tope de %d servidores alcanzado" % self.tope()
                    return b.estado
        b.estado["error"] = None
        b.arrancar()
        return b.estado

    def cerrar_origen(self, oid):
        b = self.bases.get(oid)
        if b is None:
            return None
        b.detener()
        return b.estado

    # ---- servidores de prototipos --------------------------------------------------------------------------------
    def intermediario_prototipos(self, oid="app"):
        """Un intermediario de archivos por origen, con raíz en el repo de ese origen (para `contexto`, el repo de
        contexto en la rama del tablero)."""
        with self.lock_puertos:
            if oid not in self.inter_protos:
                o = self.origenes.get(oid)
                raiz = o.repo if o is not None and o.repo else self.ctx.repo
                bloq = self.bases[oid].bloqueador if oid in self.bases else Bloqueador(ANALITICA_POR_DEFECTO)
                self.inter_protos[oid] = Intermediario(Fachada(self, bloq), "estatico", raiz, PUERTO_INTERMEDIARIO,
                                                       tuple(self.puertos_usados()))
            return self.inter_protos[oid]

    # ---- carriles.json ---------------------------------------------------------------------------------------------
    def carriles_estado(self, detalle=False):
        bases = {}
        for oid, o in self.origenes.items():
            if oid in self.bases:
                b = self.bases[oid]
                srv = {k: b.estado.get(k) for k in ("estado", "puerto", "intermediario", "pid", "ultimo_uso", "error") if k in b.estado}
                if srv.get("error") is None:
                    srv.pop("error", None)
                bases[oid] = {"rama": (o.datos or {}).get("rama") or "main", "commit": self.commit_de(oid), "servidor": srv}
            elif o.tipo == "app":                                            # `sin-repo`
                bases[oid] = {"rama": None, "commit": None, "servidor": {
                    "estado": "sin-repo", "puerto": None, "intermediario": None, "pid": None, "ultimo_uso": None, "error": o.motivo}}
        if self.en_contexto:
            ip = self.inter_protos.get("contexto")
            bases["contexto"] = {"rama": H.rama_actual(self.hogar.dir), "commit": self.commit_de("contexto"), "servidor": {
                "estado": "vivo" if ip else "apagado", "puerto": None, "intermediario": ip.puerto if ip else None,
                "pid": None, "ultimo_uso": None}}
        salida = {"version": 1, "actualizado": ahora(), "bases": bases,
                  "carriles": self.carriles.lista(detalle=detalle) if self.carriles else []}
        if not self.en_contexto:
            salida["base"] = bases.get("app") or next(iter(bases.values()), None)
        return salida

    def _guardar_carriles(self):
        """`.local/carriles.json` (contrato.md §8): `bases` siempre y `base` solo en modo de respaldo."""
        with self.lock_carriles:
            escribir_json(self.ctx.local / "carriles.json", self.carriles_estado())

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
        for tipo, nombre in (("mapa", "mapa.json"), ("origen", "origenes.json"), ("posiciones", "posiciones.json")):
            with contextlib.suppress(OSError):
                st = os.stat(d / nombre)
                resultado[(tipo, tipo)] = (st.st_mtime_ns, st.st_size)
        for tipo, carpeta in (("pantalla", "pantallas"), ("comentario", "comentarios"), ("ronda", "rondas"),
                              ("aprobacion", ".local/aprobaciones")):
            with contextlib.suppress(OSError):
                with os.scandir(d / carpeta) as it:
                    for e in it:
                        if e.name.endswith(".json") and not e.name.startswith("."):
                            with contextlib.suppress(OSError):
                                st = e.stat()
                                resultado[(tipo, e.name[:-5])] = (st.st_mtime_ns, st.st_size)
        if self.en_contexto:                      # la rama del repo de contexto cambió: otro tablero (contrato.md §12)
            if time.time() - self._rama_cache[0] > 2:
                self._rama_cache = (time.time(), H.rama_actual(self.hogar.dir) or "")
            resultado[("tablero", self._rama_cache[1])] = (0, 0)
        return resultado

    def _vigilar(self):
        """Avisa cuando un archivo cambia en disco, lo haya escrito quien lo haya escrito (interfaz.md §3)."""
        previo = self._instantanea()
        while not self.parar_ev.wait(0.5):
            actual = self._instantanea()
            for clave in sorted(set(previo) | set(actual), key=lambda k: (k[0], str(k[1]))):
                if previo.get(clave) != actual.get(clave):
                    self.emitir("cambio", {"tipo": clave[0], "id": clave[1]})
            previo = actual

    # ---- lectura de estado --------------------------------------------------------------------------------
    def commit_de(self, oid):
        """Commit de la rama principal del repo de un origen (para `contexto`, `HEAD` del repo de contexto)."""
        t, valor = self._commit_cache.get(oid, (0.0, None))
        if time.time() - t > 2:
            o = self.origenes.get(oid)
            valor = None
            if o is not None and o.repo is not None:
                rama = None if oid == "contexto" else (o.datos or {}).get("rama")
                for ref in ([rama] if rama else []) + ["HEAD"]:
                    h = git("rev-parse", "--verify", "--quiet", ref + "^{commit}", cwd=o.repo)
                    if h and COMMIT_RE.match(h):
                        valor = h
                        break
            self._commit_cache[oid] = (time.time(), valor)
        return valor

    def commit_actual(self):
        return self.commit_de("contexto" if self.en_contexto else "app")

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

    def leer_posiciones(self, estricto=False):
        """`posiciones.json` del hogar (contrato.md §10): compartido y versionado, lo escribe solo el visor. Si existe
        pero no se puede leer (marcas de conflicto de un merge), con `estricto` lanza CbError y sin él devuelve vacío."""
        try:
            p = leer_json(self.ctx.dir / "posiciones.json")
            if isinstance(p, dict) and isinstance(p.get("pantallas"), dict):
                return p
            raise CbError(70, "posiciones.json: se esperaba {version, pantallas}")
        except FileNotFoundError:
            pass
        except CbError:
            if estricto:
                raise
        return {"version": 1, "pantallas": {}}

    def _rutas_base(self, oid):
        """Rutas de la base de un origen, calculadas aparte (el comando del perfil puede tardar) y guardadas por commit.
        None mientras no se sepan: el lienzo no marca nada hasta entonces."""
        o = self.origenes.get(oid)
        if o is None or o.estado != "listo" or not o.datos or not o.datos.get("listar_rutas"):
            return None
        commit = self.commit_de(oid)
        previo = self._rutas_cache.get(oid)
        if (previo is None or previo[0] != commit) and oid not in self._rutas_pend:
            self._rutas_pend.add(oid)

            def calcular():
                try:
                    rutas = listar_rutas(o.datos, o.repo / o.datos["carpeta"])
                except CbError:
                    rutas = None
                self._rutas_cache[oid] = (commit, rutas)
                self._rutas_pend.discard(oid)
                self.emitir("cambio", {"tipo": "origen", "id": oid})
            threading.Thread(target=calcular, daemon=True, name="rutas-" + oid).start()
        return previo[1] if previo else None

    def marcas_de_pantallas(self, pantallas):
        """Con el hogar en contexto, dónde se dibuja cada pantalla (contrato.md §8): `sin_ruta` (la ruta no existe en
        ningún checkout), `solo_en_carril` (existe solo en una rama en curso) y `sin_archivo` (prototipo sin archivo)."""
        sin_ruta, solo_carril, sin_archivo = [], [], []
        if not self.en_contexto:
            return sin_ruta, solo_carril, sin_archivo
        agregadas = set()
        for k in (self.carriles.derivados if self.carriles else []):
            agregadas.update((k["origen"], pid) for pid in k["pantallas"]["agrega"])
        for p in pantallas:
            if p["retirada"] is not None:
                continue
            oid = H.origen_de_pantalla(p, self.hogar)
            o = self.origenes.get(oid)
            if p["origen"]["tipo"] == "prototipo":
                if o is not None and o.repo is not None and not (o.repo / p["origen"]["valor"]).is_file():
                    sin_archivo.append(p["id"])
            elif o is not None and o.tipo == "app" and o.estado == "listo":
                rutas = self._rutas_base(oid)
                if rutas is None or any(ruta_coincide(r, p["origen"]["valor"]) for r in rutas):
                    continue
                (solo_carril if (oid, p["id"]) in agregadas else sin_ruta).append(p["id"])
        return sin_ruta, solo_carril, sin_archivo

    def guardar_posiciones(self, cuerpo):
        """`POST /api/posiciones` (contrato.md §10): mezcla solo las claves que llegan en `posiciones.json` y devuelve
        el archivo completo. Es la única escritura de ese archivo: ningún comando de `cb.py` lo toca. El archivo se
        escribe con claves ordenadas y una entrada por línea, para que git solo marque conflicto si dos ramas movieron
        la misma pantalla. Con el archivo ilegible (un conflicto sin resolver) no escribe: CbError."""
        if not isinstance(cuerpo, dict):
            raise ValueError("el cuerpo debe ser un objeto")
        mover, quitar, todo = cuerpo.get("mover") or {}, cuerpo.get("quitar") or [], cuerpo.get("quitar_todo") is True
        if not isinstance(mover, dict) or not isinstance(quitar, list):
            raise ValueError("«mover» es un objeto y «quitar» una lista")
        nuevos = {}
        for k, v in mover.items():
            if not CLAVE_PANTALLA_RE.match(str(k)):
                raise ValueError("clave inválida: %r (debe ser <pantalla>@<tamano>)" % k)
            if not isinstance(v, dict) or not all(isinstance(v.get(c), (int, float)) and not isinstance(v.get(c), bool)
                                                  and abs(v[c]) < 1e7 for c in ("x", "y")):
                raise ValueError("%s: debe ser {x, y} con números" % k)
            nuevos[k] = {"x": int(round(v["x"])), "y": int(round(v["y"]))}
        if not all(isinstance(k, str) and CLAVE_PANTALLA_RE.match(k) for k in quitar):
            raise ValueError("«quitar» debe ser una lista de <pantalla>@<tamano>")
        with self.lock_posiciones:
            p = self.leer_posiciones(estricto=True)
            if todo:
                p["pantallas"] = {}
            for k in quitar:
                p["pantallas"].pop(k, None)
            p["pantallas"].update(nuevos)
            p = {"version": 1, "pantallas": dict(sorted(p["pantallas"].items()))}
            entradas = ",\n".join('    %s: {"x": %d, "y": %d}' % (json.dumps(k), v["x"], v["y"]) for k, v in p["pantallas"].items())
            texto = '{\n  "version": 1,\n  "pantallas": {' + (("\n" + entradas + "\n  ") if entradas else "") + "}\n}\n"
            ruta = self.ctx.dir / "posiciones.json"
            tmp = ruta.parent / (".%s.tmp-%d" % (ruta.name, os.getpid()))
            tmp.write_text(texto, encoding="utf-8")
            os.replace(tmp, ruta)
        return p

    def destinos(self, comentarios, rondas, pantallas):
        """Cuántos comentarios esperan en cada destino y qué sesiones vivas lo atienden (interfaz.md §3)."""
        import cb_canal
        rs = {r["id"]: r for r in rondas if isinstance(r, dict) and "id" in r}
        por_id = {p["id"]: p for p in pantallas}
        cuenta = {}
        for c in comentarios:
            if cb_canal.es_pendiente(c, rs):
                o = H.origen_de_comentario(c, por_id, self.hogar) or "contexto"
                cuenta[o] = cuenta.get(o, 0) + 1
        vivas = cb_canal.sesiones_vivas(self.ctx.dir)
        salida = []
        for oid in self.origenes:
            quien = sorted(i for i, at in vivas if at is None or oid in at)
            salida.append({"origen": oid, "pendientes": cuenta.get(oid, 0), "atendido_por": quien})
        return salida

    def estado(self):
        """Todo lo que el lienzo necesita para dibujar (`GET /api/estado`)."""
        d = self.ctx.dir
        errores = []
        try:
            mapa = leer_json(d / "mapa.json")
            for det in validar_mapa(mapa, self.en_contexto):
                errores.append({"donde": "mapa.json", "detalle": det})
            if errores:
                mapa = None
        except FileNotFoundError:
            mapa = None
            errores.append({"donde": "mapa.json", "detalle": "no existe"})
        except CbError as e:
            mapa = None
            errores.append({"donde": "mapa.json", "detalle": e.mensaje})
        ids_origen = set(self.origenes) if self.en_contexto else None
        crudas, e1 = leer_carpeta(d / "pantallas")
        errores += e1
        pantallas = []
        for pid, p in crudas.items():
            det = validar_pantalla(p, pid, mapa["tamanos"] if mapa else None, ids_origen)
            if det:
                errores += [{"donde": "pantallas/%s.json" % pid, "detalle": x} for x in det]
            else:
                pantallas.append(p)
        comentarios, e2 = leer_carpeta(d / "comentarios")
        rondas, e3 = leer_carpeta(d / "rondas")
        errores += e2 + e3
        try:
            self.leer_posiciones(estricto=True)
        except CbError as e:
            errores.append({"donde": "posiciones.json", "detalle": e.mensaje})
        visita = self.leer_visita()
        commit = self.commit_actual()
        with self.lock_carriles:
            carriles = self.carriles_estado(detalle=True)
        for car in carriles.get("carriles", []):
            car["comentarios"] = _CARRILES.comentarios_del_carril(list(comentarios.values()), car) if _CARRILES else []
            car.pop("commits_rama", None)
        prototipos = None
        con_proto = {H.origen_de_pantalla(p, self.hogar) for p in pantallas
                     if p["origen"]["tipo"] == "prototipo" and p["retirada"] is None}
        for oid in con_proto:
            if oid in self.origenes:
                self.intermediario_prototipos(oid)
        if not self.en_contexto and "app" in con_proto:
            prototipos = {"intermediario": self.intermediario_prototipos("app").puerto}
        pf = self.perfil
        sin_ruta, solo_carril, sin_archivo = self.marcas_de_pantallas(pantallas)
        datos = {
            "sin_ruta": sin_ruta, "solo_en_carril": solo_carril, "sin_archivo": sin_archivo,
            "mapa": mapa, "pantallas": pantallas, "comentarios": list(comentarios.values()),
            "rondas": list(rondas.values()), "carriles": carriles, "visita": visita, "commit": commit,
            "perfil": {"activado": pf["activado"], "levantar": pf["levantar"], "carpeta": pf["carpeta"],
                       "listar_rutas": pf["listar_rutas"], "espera": pf["espera"], "tope": self.tope(),
                       "analitica": pf["analitica"]},
            "posiciones": self.leer_posiciones(),
            # Añadidos de esta pieza (los campos desconocidos se ignoran, contrato.md §1):
            "prototipos": prototipos, "errores": errores,
            "novedades": {"cambiadas": self._pantallas_cambiadas(pantallas, visita)},
            "hogar": {"modo": self.hogar.modo, "ruta": str(self.hogar.dir)},
            "tablero": H.estado_tablero(self.hogar) if self.en_contexto else None,
            "origenes": [{"id": o.id, "nombre": o.nombre, "tipo": o.tipo, "estado": o.estado, "motivo": o.motivo,
                          "rama": (H.rama_actual(o.repo) if o.id == "contexto" and o.repo else (o.datos or {}).get("rama") or o.rama),
                          "commit": self.commit_de(o.id),
                          "intermediario": (self.inter_protos[o.id].puerto if o.id in self.inter_protos else None)}
                         for o in self.origenes.values()],
            "perfiles": {o.id: {k: o.datos[k] for k in ("levantar", "carpeta", "listar_rutas", "espera", "puerto", "analitica")}
                         for o in self.origenes.values() if o.datos},
            "destinos": self.destinos(list(comentarios.values()), list(rondas.values()), pantallas) if self.en_contexto else [],
            "aprobaciones": cb_aprobaciones.para_estado(d) if cb_aprobaciones else [],
        }
        return datos

    def _pantallas_cambiadas(self, pantallas, visita):
        """Pantallas cuyos `archivos` cambiaron entre la última visita y hoy, en el repo de su origen (contrato.md §10)."""
        ult = visita.get("ultima_visita") or {}
        previos = dict(ult.get("commits") or {})
        if not self.en_contexto and ult.get("commit"):
            previos.setdefault("app", ult["commit"])
        cambiadas = []
        for oid, previo in previos.items():
            o = self.origenes.get(oid)
            actual = self.commit_de(oid)
            if o is None or o.repo is None or not previo or not actual or previo == actual:
                continue
            clave = (oid, previo, actual)
            if self._novedades_cache.get("clave:" + oid) != clave:
                salida = git("diff", "--name-only", previo, actual, cwd=o.repo)
                self._novedades_cache["clave:" + oid] = clave
                self._novedades_cache["archivos:" + oid] = (salida or "").splitlines()
            archivos = self._novedades_cache["archivos:" + oid]
            for p in pantallas:
                if H.origen_de_pantalla(p, self.hogar) != oid:
                    continue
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
                if self.en_contexto:
                    v["ultima_visita"]["commits"] = {oid: self.commit_de(oid) for oid in self.origenes if self.commit_de(oid)}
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


def _ruta_origen(accion):
    def f(h, m):
        v = h.visor
        oid = urllib.parse.unquote(m.group(1))
        res = v.abrir_origen(oid) if accion == "abrir" else v.cerrar_origen(oid)
        if res is None:
            return h.json(404, {"error": "ese origen no tiene servidor de desarrollo"})
        h.json(200, {k: res.get(k) for k in ("estado", "puerto", "intermediario", "pid", "ultimo_uso", "error")})
    return f


RUTAS_GET = [(re.compile(r"^/api/ping$"), _ruta_ping),
             (re.compile(r"^/api/estado$"), _ruta_estado),
             (re.compile(r"^/api/eventos$"), _ruta_eventos)]
def _ruta_posiciones(h, m):
    try:
        h.json(200, h.visor.guardar_posiciones(h.cuerpo_json()))
    except ValueError as e:
        h.json(400, {"error": str(e)})
    except CbError as e:
        h.json(409, {"error": "no se escribe: " + e.mensaje})


RUTAS_POST = [(re.compile(r"^/api/visita$"), _ruta_visita),
              (re.compile(r"^/api/posiciones$"), _ruta_posiciones),
              (re.compile(r"^/api/origenes/([^/]+)/abrir$"), _ruta_origen("abrir")),
              (re.compile(r"^/api/origenes/([^/]+)/cerrar$"), _ruta_origen("cerrar"))]
try:                                    # pieza «Comentarios» (interfaz.md §5): agrega sus rutas a estas tablas
    import cb_comentarios
    cb_comentarios.registrar(RUTAS_GET, RUTAS_POST)
except ImportError:
    pass
if _CARRILES:
    _CARRILES.registrar_rutas(RUTAS_GET, RUTAS_POST)
try:                                    # aprobación de un carril (interfaz.md §3): solicitud por el canal, sin git
    import cb_aprobaciones
    cb_aprobaciones.registrar_rutas(RUTAS_GET, RUTAS_POST)
except ImportError:
    cb_aprobaciones = None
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
    asegurar_gitignore(ctx.dir)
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
        servidores = [b.get("servidor", {}) for b in (c.get("bases") or {"app": c.get("base") or {}}).values()] \
            + [x.get("servidor", {}) for x in c.get("carriles", [])]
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


AVISOS = ("copia-ausente", "origen", "gitignore")


def cmd_chequeo(args, ctx, perfil):
    requerir_activado(perfil, ctx)
    requerir_carpeta(ctx)
    if args.worktree and not Path(args.worktree).is_dir():
        raise CbError(4, "no existe el worktree %s" % args.worktree)
    origenes = ctx.hogar.atiende if ctx.en_contexto else None
    hallazgos, n_rutas, n_pantallas, error_rutas = hacer_chequeo(ctx, perfil, args.worktree, args.sin_rutas, origenes)
    graves = [h for h in hallazgos if h["clase"] not in AVISOS]      # los avisos no cambian el código
    lineas = ["%s · %s · %s" % (h["clase"], h["donde"], h["detalle"]) for h in hallazgos]
    resumen = "chequeo · %d hallazgo%s · %d rutas · %d pantallas" % (len(hallazgos), "" if len(hallazgos) == 1 else "s", n_rutas, n_pantallas)
    salida(args, resumen, {"hallazgos": hallazgos, "rutas": n_rutas, "pantallas": n_pantallas}, lineas)
    if error_rutas:
        raise error_rutas
    return 1 if graves else 0


def _commit_de_origen(ctx, perfil, origen, commit):
    """Commit a anotar: el pedido (resuelto en el repo del origen) o `HEAD` de la rama principal de ese repo."""
    repo = origen.repo if origen is not None else ctx.repo
    rama = None if origen is None or origen.id == "contexto" else (origen.datos or {}).get("rama")
    if commit:
        h = git("rev-parse", "--verify", "--quiet", commit + "^{commit}", cwd=repo)
        if not h or not COMMIT_RE.match(h):
            raise CbError(4, "el commit «%s» no existe" % commit)
        return h
    for ref in ([rama] if rama else []) + ["HEAD"]:
        h = git("rev-parse", "--verify", "--quiet", ref + "^{commit}", cwd=repo)
        if h and COMMIT_RE.match(h):
            return h
    raise CbError(4, "no se pudo leer el commit de la rama principal")


def cmd_sincronizar(args, ctx, perfil):
    requerir_activado(perfil, ctx)
    requerir_carpeta(ctx)
    hallazgos, _, _, _ = hacer_chequeo(ctx, perfil, sin_rutas=True)
    formato = [h for h in hallazgos if h["clase"] == "formato"]
    if formato:
        for h in formato:
            print("cb: formato · %s · %s" % (h["donde"], h["detalle"]), file=sys.stderr)
        raise CbError(3, "chequeo --sin-rutas encontró %d errores de formato; el mapa no se sincroniza" % len(formato))
    if not ctx.en_contexto:
        commit = _commit_de_origen(ctx, perfil, None, args.commit) if args.commit else commit_principal(ctx, perfil)
        if not commit:
            raise CbError(4, "no se pudo leer el commit de la rama principal")
        mapa = leer_json(ctx.dir / "mapa.json")
        mapa["sincronizado"] = {"commit": commit, "fecha": ahora()}
        escribir_json(ctx.dir / "mapa.json", mapa)
        salida(args, "sincronizado · %s · %s" % (commit[:7], mapa["sincronizado"]["fecha"]), {"sincronizado": mapa["sincronizado"]})
        return 0
    pedidos = [i for i in (args.origen or []) if i != "todos"]
    candidatos = pedidos or [i for i in (ctx.hogar.atiende or []) if i is not None]
    if len(candidatos) != 1:
        raise CbError(2, "esta sesión atiende %s: di cuál sincronizar con --origen ID" %
                      (", ".join(candidatos) if candidatos else "ningún origen"))
    oid = candidatos[0]
    origen = H.cargar_origenes(ctx.hogar).get(oid)
    if origen is None:
        raise CbError(4, "el origen «%s» no está en origenes.json" % oid)
    if origen.estado != "listo":
        raise CbError(4, "el origen «%s» no se puede resolver en esta máquina: %s" % (oid, origen.motivo))
    commit = _commit_de_origen(ctx, perfil, origen, args.commit)
    mapa = leer_json(ctx.dir / "mapa.json")
    mapa.setdefault("sincronizado_origenes", {})[oid] = {"commit": commit, "fecha": ahora()}
    escribir_json(ctx.dir / "mapa.json", mapa)
    salida(args, "sincronizado · %s · %s · %s" % (oid, commit[:7], mapa["sincronizado_origenes"][oid]["fecha"]),
           {"origen": oid, "sincronizado": mapa["sincronizado_origenes"][oid]})
    return 0


def cmd_hogar(args, ctx, perfil):
    """Dice dónde vive el tablero, en qué rama y con qué orígenes. No escribe ni exige activación."""
    h = ctx.hogar
    if not h.dir.is_dir():
        raise CbError(4, "el hogar debe estar en %s, que todavía no existe (lo crea el primer uso: references/primer-uso.md)" % h.dir)
    origenes = H.cargar_origenes(h)
    tablero = H.estado_tablero(h)
    atiende = h.atiende
    pantallas = h.pantallas_carpeta(Path.cwd() if not h.bajo_p60 else None)
    if not h.bajo_p60:
        raiz = H.raiz_checkout(Path.cwd())
        pantallas = h.pantallas_carpeta(raiz or ctx.repo)
    modo = h.modo
    datos = {"hogar": str(h.dir), "modo": modo, "pantallas": str(pantallas), "tablero": tablero,
             "atiende": ["producto" if i is None else i for i in atiende] if atiende is not None else None,
             "origenes": [{k: v for k, v in o.como_dict().items()} for o in origenes.values()]}
    cabecera = "hogar %s · %s" % (h.dir, "en contexto" if modo == "contexto" else "modo de respaldo")
    if tablero:
        cabecera += " · rama %s · %d archivo%s sin commitear" % (tablero["rama"] or "?", tablero["sucio"], "" if tablero["sucio"] == 1 else "s")
    lineas = ["pantallas %s" % pantallas]
    if modo == "contexto":
        lineas.append("atiendes %s" % (" ".join(i for i in atiende if i) or "nada") if atiende is not None else "atiendes todo")
    for o in origenes.values():
        lineas.append("%s · %s · %s · %s · %s" % (o.id, o.tipo, o.repo or "—", o.rama or "—",
                                                  "listo" if o.estado == "listo" else "sin-repo (%s)" % o.motivo))
    salida(args, cabecera, datos, lineas)
    return 0


# ---- punto de entrada ------------------------------------------------------------------------------------

def extraer_opciones_globales(argv):
    """`--dir`, `--perfil`, `--repo` y `--json` valen antes o después del subcomando (así también para el canal)."""
    resto, globales, i = [], {"dir": None, "perfil": None, "repo": None, "origen": None, "json": False}, 0
    while i < len(argv):
        a = argv[i]
        if a == "--json":
            globales["json"] = True
        elif a == "--origen" and i + 1 < len(argv):
            globales["origen"] = (globales["origen"] or []) + [argv[i + 1]]
            i += 1
        elif a.startswith("--origen="):
            globales["origen"] = (globales["origen"] or []) + [a.partition("=")[2]]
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
                                epilog="Opciones globales (antes o después del comando): --dir RUTA, --perfil RUTA, --repo RUTA, --origen ID, --json.")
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
    g = sub.add_parser("hogar", help="dice dónde vive el tablero, en qué rama y con qué orígenes")
    g.set_defaults(func=cmd_hogar, necesita_perfil=True, sin_activar=True)
    v = sub.add_parser("_servir")                  # interno: el proceso del visor
    v.add_argument("--puerto", type=int, default=PUERTO_LIENZO)
    v.set_defaults(func=cmd_servir, necesita_perfil=True)
    montar_canal(sub)
    with contextlib.suppress(ImportError):      # comando `demo`: arma y abre el tablero de ejemplo
        import cb_demo
        cb_demo.registrar(sub)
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
