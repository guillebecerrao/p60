#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Creative Board: pieza «Carriles» (interfaz.md §5; contrato.md §8).

Solo biblioteca estándar, Python 3.9 o superior. `cb.py` carga este archivo si existe y le deja sus puntos de
extensión: las tablas `RUTAS_GET` y `RUTAS_POST` y el objeto `Visor.carriles`. Nada de aquí se ejecuta solo.

Qué hace:

  1. Deriva los carriles (no se declaran): un carril por cada worktree de `git worktree list` distinto del
     checkout principal, con el `BL-NNN` del ítem del backlog en `en-curso`, `en-revision` o `en-validacion` cuya
     `asignacion` apunta a ese worktree o a esa rama (`derivar_carriles`).
  2. Calcula qué pantallas agrega o cambia cada rama frente a la base (`calcular_pantallas`): comparando
     `creative-board/pantallas/` o, en una rama anterior a Creative Board, comparando rutas con la base.
  3. Maneja la vida de los servidores de desarrollo de los carriles (`Carriles`): los levanta al abrir el carril con
     el comando del perfil, cada uno con su propio puerto y su propio intermediario, respeta el «Tope de
     servidores», apaga los que nadie usa y los que ya no tienen worktree, y los apaga todos al cerrar el visor.
  4. Registra las rutas `POST /api/carriles/<id>/abrir`, `POST /api/carriles/<id>/cerrar` y
     `POST /api/carriles/vista` (el lienzo avisa qué carriles tiene a la vista).

`cb.py` y este archivo se importan en un solo sentido: `cb.py` asigna `cb_carriles.CB = <su propio módulo>` antes de
usarlo, así no se carga dos veces cuando corre como script. Las pruebas importan este archivo solo y `cb()` carga
`cb.py` bajo demanda.
"""
from __future__ import annotations

import collections
import contextlib
import types
import json
import os
import re
import subprocess
import threading
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

CB = None                       # el módulo cb.py; lo asigna cb.py, o `cb()` lo importa

ESTADOS_EN_CURSO = ("en-curso", "en-revision", "en-validacion")     # contrato.md §8
INACTIVIDAD_S = 600             # un servidor de carril sin pantallas a la vista por este tiempo se apaga
VENTANA_VISTA_S = 20            # cuánto vale un aviso «a la vista» del lienzo (él repite cada pocos segundos)
TICK_S = 3.0                    # cada cuánto se rederivan los carriles y se revisan los servidores
FALLOS_PARA_ERROR = 2           # respuestas fallidas seguidas para pasar de `vivo` a `error`


def cb():
    global CB
    if CB is None:
        import cb as modulo
        CB = modulo
    return CB


def ahora_ts():
    return time.time()


def iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if ts else None


# ============================================================================================================
# 1. Derivación de carriles: git worktree list + asignacion de los ítems del backlog
# ============================================================================================================

def listar_worktrees(repo):
    """Los worktrees de `git worktree list --porcelain`, el principal primero. Cada uno: {worktree, commit, rama}.
    `rama` es None con HEAD suelto."""
    salida = cb().git("worktree", "list", "--porcelain", cwd=repo)
    resultado, actual = [], None
    for linea in (salida or "").splitlines() + [""]:
        if not linea.strip():
            if actual and actual.get("worktree"):
                resultado.append(actual)
            actual = None
            continue
        clave, _, valor = linea.partition(" ")
        if clave == "worktree":
            actual = {"worktree": valor, "commit": None, "rama": None, "prunable": False}
        elif actual is not None:
            if clave == "HEAD":
                actual["commit"] = valor
            elif clave == "branch":
                actual["rama"] = valor[len("refs/heads/"):] if valor.startswith("refs/heads/") else valor
            elif clave == "prunable":
                actual["prunable"] = True
    return resultado


def _frontmatter(texto):
    m = re.match(r"^---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)", texto, re.S)
    return m.group(1) if m else None


def _escalar(texto):
    texto = texto.strip()
    if texto.startswith('"'):
        with contextlib.suppress(ValueError):
            return json.loads(texto)
    return None if texto in ("", "null", "~") else texto.strip("'\"")


def _campo_raiz(fm, clave):
    """Valor de un campo de primer nivel del frontmatter (`clave: valor  # comentario`)."""
    m = re.search(r'^%s:[ \t]*("(?:[^"\\]|\\.)*"|[^#\n]*?)[ \t]*(?:#.*)?$' % re.escape(clave), fm, re.M)
    return _escalar(m.group(1)) if m else None


def _campo_asignacion(fm, clave):
    """Valor de `clave` dentro de `asignacion: {carril: …, agente: …, worktree: …, rama: …}`."""
    m = re.search(r"^asignacion:[ \t]*\{(.*)\}", fm, re.M)
    if not m:
        return None
    n = re.search(r'(?:^|[,{\s])%s:[ \t]*("(?:[^"\\]|\\.)*"|[^,}\s]+)' % re.escape(clave), m.group(1))
    return _escalar(n.group(1)) if n else None


def leer_items(dir_backlog, tope=3000):
    """Ítems del backlog (`BL-*.md`, a cualquier profundidad) con lo que los carriles necesitan."""
    items = []
    base = Path(dir_backlog)
    if not base.is_dir():
        return items
    for i, ruta in enumerate(sorted(base.rglob("BL-*.md"))):
        if i >= tope:
            break
        try:
            fm = _frontmatter(ruta.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            continue
        if not fm:
            continue
        ident = _campo_raiz(fm, "id")
        if not ident or not re.match(r"^BL-\d+$", ident):
            continue
        items.append({"id": ident, "titulo": _campo_raiz(fm, "titulo"), "estado": _campo_raiz(fm, "estado"),
                      "rama": _campo_asignacion(fm, "rama"), "worktree": _campo_asignacion(fm, "worktree")})
    return items


def _real(ruta):
    return os.path.realpath(str(ruta))


def _item_de(wt, items, raices):
    """El ítem en curso asignado a este worktree, por su ruta o por su rama."""
    real = _real(wt["worktree"])
    for it in items:
        if it["estado"] not in ESTADOS_EN_CURSO:
            continue
        if it["rama"] and wt["rama"] and it["rama"] == wt["rama"]:
            return it
        if it["worktree"]:
            candidatas = [Path(it["worktree"])] if os.path.isabs(it["worktree"]) else [Path(r) / it["worktree"] for r in raices]
            if any(_real(c) == real for c in candidatas):
                return it
    return None


def derivar_carriles(repo, dir_backlog, raices=None):
    """Carriles derivados de los worktrees y del backlog (contrato.md §8). Cada uno: {id, item, titulo, rama,
    worktree, commit}. El checkout principal (el primero de la lista) no es un carril."""
    wts = listar_worktrees(repo)[1:]
    items = leer_items(dir_backlog)
    raices = list(raices or []) + [Path(dir_backlog).parent, Path(repo), Path(repo).parent]
    carriles, usados = [], set()
    for wt in wts:
        if wt.get("prunable") or not Path(wt["worktree"]).is_dir():
            continue
        it = _item_de(wt, items, raices)
        nombre = (it and it["id"]) or wt["rama"] or Path(wt["worktree"]).name
        ident, n = nombre, 1
        while ident in usados:                     # dos worktrees con el mismo ítem: el segundo se distingue
            n += 1
            ident = "%s-%d" % (nombre, n)
        usados.add(ident)
        carriles.append({"id": ident, "item": it["id"] if it else None, "titulo": it["titulo"] if it else None,
                         "rama": wt["rama"] or "(HEAD suelto)", "worktree": wt["worktree"], "commit": wt["commit"]})
    return carriles


# ============================================================================================================
# 2. Pantallas de una rama frente a la base
# ============================================================================================================

def _rel_cb(repo, dir_cb):
    try:
        return Path(dir_cb).resolve().relative_to(Path(repo).resolve())
    except ValueError:
        return Path("creative-board")


def commits_de_rama(worktree, base_ref):
    """Commits completos que la rama tiene y la base no (`git rev-list base..HEAD`); vacío si no se pueden leer."""
    if not base_ref:
        return []
    salida = cb().git("rev-list", "--max-count=2000", base_ref + "..HEAD", cwd=worktree)
    return (salida or "").split()


def comentarios_del_carril(comentarios, carril):
    """Ids de los comentarios que pertenecen a un carril (contrato.md §8.2): `contexto.carril` es su `id`, o algún
    `commit` registrado en su hilo está entre los commits de la rama que la base no tiene. Una sola fuente: el
    comentario; lo demás se deriva de git."""
    commits = carril.get("commits_rama") or []
    ids = []
    for c in comentarios:
        ctx = c.get("contexto") or {}
        if c.get("origen") not in (None, carril.get("origen")):
            continue
        propio = ctx.get("carril") == carril["id"]
        if not propio and commits:
            for m in c.get("hilo") or []:
                k = m.get("commit") if isinstance(m, dict) else None
                if isinstance(k, str) and len(k) >= 7 and any(x.startswith(k) for x in commits):
                    propio = True
                    break
        if propio:
            ids.append(c["id"])
    return ids


def archivos_cambiados(worktree, base_ref):
    """Rutas (relativas a la raíz del repo) que la rama cambió desde que se separó de la base, más los cambios sin
    commitear del worktree. Devuelve {ruta: 'A'|'M'|'D'}."""
    git = cb().git
    cambios = {}
    if base_ref:
        salida = git("diff", "--name-status", "--no-renames", "-z", base_ref + "...HEAD", cwd=worktree)
        t = [x for x in (salida or "").split("\0")]
        for i in range(0, len(t) - 1, 2):
            if t[i]:
                cambios[t[i + 1]] = t[i][0]
    try:        # sin `strip()`: el primer registro puede empezar con un espacio (« M ruta»)
        salida = subprocess.run(["git", "-c", "core.quotepath=false", "status", "--porcelain", "-z", "-uall",
                                 "--no-renames"], cwd=str(worktree), capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        salida = ""
    for reg in salida.split("\0"):
        if len(reg) > 3:
            xy, ruta = reg[:2], reg[3:]
            cambios[ruta] = "A" if xy == "??" or "A" in xy else ("D" if "D" in xy else "M")
    return cambios


def slug_ruta(ruta):
    s = re.sub(r"[^a-z0-9]+", "-", ruta.strip("/").lower()).strip("-")
    return (s or "inicio")[:60].strip("-") or "inicio"


def _sintetica(ruta, item, tamanos, origen=None):
    """Pantalla de una ruta nueva en una rama sin `pantallas/`: estado normal, tamaño escritorio (contrato.md §8)."""
    tam = "escritorio" if not tamanos or "escritorio" in tamanos else sorted(tamanos)[0]
    con_param = "[" in ruta
    estado = {"nombre": "normal", "reproducible": not con_param, "pasos": []}
    if con_param:
        estado["nota"] = "Ruta con parámetros: no hay un valor real con el que cargarla."
    return {"version": 1, "id": slug_ruta(ruta), "nombre": ruta, "flujo": None,
            "origen": dict({"tipo": "ruta", "valor": ruta}, **({"de": origen} if origen else {})), "estado": estado, "tamanos": [tam], "item": item,
            "conexiones": [], "retirada": None}


def calcular_pantallas(repo, dir_cb, worktree, base_ref, perfil, tamanos=None, rutas_base=None, item=None,
                       origen=None, hogar=None):
    """Qué pantallas agrega o cambia la rama del worktree frente a la base (contrato.md §8).

    Con el hogar en contexto (`hogar` dado) siempre se comparan rutas —la carpeta `pantallas/` de un worktree es una
    copia vieja del hogar— y solo cuentan las pantallas de `origen` (contrato.md §8).

    Devuelve {agrega: [id], cambia: [id], origen_pantallas: 'mapa'|'rutas', detalle: [pantalla], aviso: str|None}.
    `detalle` trae la definición de cada pantalla tal como la ve la rama, para que el lienzo la dibuje.
    """
    c = cb()
    rel = _rel_cb(repo, dir_cb)
    wt = Path(worktree)
    cambios = archivos_cambiados(wt, base_ref)
    prefijo = rel.as_posix() + "/"
    del_codigo = [p for p, e in cambios.items() if not p.startswith(prefijo) and e != "D"]
    base_p, _ = c.leer_carpeta(Path(dir_cb) / "pantallas")
    en_ctx = hogar is not None and hogar.modo == "contexto"
    if en_ctx:
        base_p = {pid: p for pid, p in base_p.items() if not c.validar_pantalla(p, pid)
                  and c.H.origen_de_pantalla(p, hogar) == origen}
    aviso = None
    agrega, cambia, detalle = [], [], {}

    if not en_ctx and (wt / rel / "pantallas").is_dir():
        origen_pant = "mapa"
        crudas, _ = c.leer_carpeta(wt / rel / "pantallas")
        propias = {pid: p for pid, p in crudas.items() if not c.validar_pantalla(p, pid, tamanos)}
        if len(propias) < len(crudas):
            aviso = "%d pantallas de la rama no cumplen el contrato y no se muestran" % (len(crudas) - len(propias))
        for pid, p in propias.items():
            if pid not in base_p:
                agrega.append(pid)
                detalle[pid] = p
            elif p != base_p[pid] and cambios.get("%spantallas/%s.json" % (prefijo, pid)):
                cambia.append(pid)
                detalle[pid] = p
        for pid, p in {**base_p, **propias}.items():       # por los archivos de código que dibujan la pantalla
            if pid in detalle or p.get("retirada"):
                continue
            regs = [c.glob_a_regex(g) for g in (p.get("archivos") or [])]
            if any(r.match(f) for r in regs for f in del_codigo):
                cambia.append(pid)
                detalle[pid] = p
    else:
        origen_pant = "rutas"
        try:
            rutas_rama = c.listar_rutas(perfil, wt / perfil["carpeta"])
            if rutas_base is None:
                rutas_base = c.listar_rutas(perfil, Path(repo) / perfil["carpeta"])
            vistas = set()
            for r in rutas_rama:
                if any(c.ruta_coincide(b, r) for b in rutas_base):
                    continue
                declarada = next((q for q in base_p.values() if q["origen"]["tipo"] == "ruta" and q["retirada"] is None
                                  and c.ruta_coincide(q["origen"]["valor"], r)), None) if en_ctx else None
                if declarada is not None:           # la pantalla del hogar que declara esa ruta, y no una provisoria
                    for q in base_p.values():
                        if q["origen"]["tipo"] == "ruta" and q["retirada"] is None and c.ruta_coincide(q["origen"]["valor"], r) \
                                and q["id"] not in vistas:
                            vistas.add(q["id"])
                            agrega.append(q["id"])
                            detalle[q["id"]] = q
                    continue
                p = _sintetica(r, item, tamanos, origen if en_ctx else None)
                if p["id"] not in vistas and p["id"] not in base_p:
                    vistas.add(p["id"])
                    agrega.append(p["id"])
                    detalle[p["id"]] = p
        except c.CbError as e:
            aviso = "no se pudieron comparar las rutas con la base: %s" % e.mensaje
        for pid, p in base_p.items():
            regs = [c.glob_a_regex(g) for g in (p.get("archivos") or [])]
            if not p.get("retirada") and any(r.match(f) for r in regs for f in del_codigo):
                cambia.append(pid)
                detalle[pid] = p
    cambia = [pid for pid in cambia if pid not in agrega]
    return {"agrega": sorted(agrega), "cambia": sorted(set(cambia)), "origen_pantallas": origen_pant,
            "detalle": [detalle[k] for k in sorted(detalle)], "aviso": aviso}


def _firma_dir(ruta):
    """Huella barata de una carpeta de JSON: nombre, fecha y tamaño de cada archivo."""
    firma = []
    with contextlib.suppress(OSError):
        with os.scandir(ruta) as it:
            for e in it:
                if e.name.endswith(".json") and not e.name.startswith("."):
                    with contextlib.suppress(OSError):
                        st = e.stat()
                        firma.append((e.name, st.st_mtime_ns, st.st_size))
    return tuple(sorted(firma))


# ============================================================================================================
# 3. Servidores de los carriles
# ============================================================================================================

class _VisorCarril:
    """Lo que el intermediario espera de `visor`, atado a un carril: cada petición que pasa marca el uso de ESE
    carril. Así `cb.py` sirve más de un origen sin cambiar su intermediario."""

    def __init__(self, visor, carriles, worktree, bloqueador=None):
        self._visor, self._carriles, self._wt = visor, carriles, worktree
        self.bloqueador = bloqueador or visor.bloqueador

    def origen_lienzo(self):
        return self._visor.origen_lienzo()

    def marcar_uso(self):
        self._carriles.marcar_uso_wt(self._wt)


def _servidor_nuevo():
    return {"estado": "apagado", "puerto": None, "intermediario": None, "pid": None, "ultimo_uso": None,
            "error": None, "aviso": None, "proc": None, "inter": None, "salida": collections.deque(maxlen=40),
            "uso_ts": 0.0, "vista_hasta": 0.0, "gen": 0, "fallos": 0}


class Carriles:
    """Carriles derivados y la vida de sus servidores de desarrollo. Una instancia por visor (`visor.carriles`).

    Regla de bloqueo: nada que pueda tomar `visor.lock_carriles` (guardar, emitir) se llama con `self.lock`
    tomado; y nada lento (matar procesos, git) corre con él tomado."""

    def __init__(self, visor, inactividad=INACTIVIDAD_S, tick=TICK_S):
        self.visor = visor
        self.lock = threading.RLock()
        self.inactividad, self.tick = inactividad, tick
        self.derivados = []          # carriles derivados con sus pantallas, sin servidor
        self.servidores = {}         # worktree → servidor (estado de ejecución)
        self.cache = {}              # worktree → (huella, resultado de calcular_pantallas)
        self.rutas_base = {}         # origen → (commit de la base, rutas de la base)
        self.parar_ev = threading.Event()
        self.hilo = None
        self._ultimo_json = None

    # ---- ciclo de vida ----------------------------------------------------------------------------------------
    def iniciar(self):
        self._limpiar_huerfanos()
        self.refrescar(avisar=False)
        self.hilo = threading.Thread(target=self._bucle, daemon=True, name="carriles")
        self.hilo.start()

    def parar(self):
        """Apaga todos los servidores de los carriles y sus intermediarios. No deja procesos huérfanos."""
        self.parar_ev.set()
        with self.lock:
            pendientes = [self._soltar(s, "el visor se cerró") for s in self.servidores.values()]
        for proc, inter in pendientes:
            self._matar(proc, inter)

    def _limpiar_huerfanos(self):
        """Servidores de carriles que dejó un visor anterior que cayó sin limpiar (SIGKILL, corte de luz)."""
        c = cb()
        with contextlib.suppress(FileNotFoundError, c.CbError, OSError):
            previo = c.leer_json(self.visor.ctx.local / "carriles.json")
            viejos = list(previo.get("carriles", [])) if isinstance(previo, dict) else []
            if isinstance(previo, dict):
                viejos += [{"servidor": b.get("servidor")} for b in (previo.get("bases") or {}).values() if isinstance(b, dict)]
            for car in viejos:
                s = car.get("servidor") or {}
                if c.pid_vivo(s.get("pid")) and s.get("puerto") and c.proceso_coincide(s["pid"], str(s["puerto"])):
                    c.matar_grupo(s["pid"])

    # ---- lectura ------------------------------------------------------------------------------------------------
    @staticmethod
    def _publico(s):
        d = {k: s[k] for k in ("estado", "puerto", "intermediario", "pid")}
        d["ultimo_uso"] = iso(s["uso_ts"])
        if s["error"]:
            d["error"] = s["error"]
        if s["aviso"]:
            d["aviso"] = s["aviso"]
        return d

    def lista(self, detalle=False):
        """Los carriles con su servidor. Sin `detalle`, tal como van a `.local/carriles.json`; con él, como los
        necesita el lienzo (`GET /api/estado`), con la definición de las pantallas de cada rama."""
        with self.lock:
            salida = []
            for d in self.derivados:
                c = {k: v for k, v in d.items() if k not in ("detalle", "aviso_pantallas")}
                c["pantallas"] = {"agrega": list(d["pantallas"]["agrega"]), "cambia": list(d["pantallas"]["cambia"])}
                s = self.servidores.get(d["worktree"])
                c["servidor"] = self._publico(s) if s else {"estado": "apagado", "puerto": None, "intermediario": None,
                                                           "pid": None, "ultimo_uso": None}
                if detalle:
                    c["pantallas_detalle"] = d.get("detalle", [])
                else:
                    c.pop("commits_rama", None)
                    if d.get("aviso_pantallas"):
                        c["aviso"] = d["aviso_pantallas"]
                salida.append(c)
            return salida

    def _buscar(self, ident, origen=None):
        """Un carril se identifica por el par origen + id (contrato.md §8); sin origen, el primero con ese id."""
        for d in self.derivados:
            if d["id"] == ident and (origen is None or d["origen"] == origen):
                return d
        return None

    def puertos(self):
        with self.lock:
            return {p for s in self.servidores.values() for p in (s["puerto"], s["intermediario"]) if p}

    def ocupados(self):
        with self.lock:
            return sum(1 for s in self.servidores.values() if self._ocupa(s))

    def liberar(self):
        """Apaga el carril de uso más antiguo que no tenga pantallas a la vista, para hacer lugar a una base abierta
        a mano. True si apagó alguno."""
        with self.lock:
            t = ahora_ts()
            cand = [(x["uso_ts"], k) for k, x in self.servidores.items()
                    if self._ocupa(x) and x["estado"] in ("vivo", "error") and x["vista_hasta"] < t]
            if not cand:
                return False
            pend = self._soltar(self.servidores[min(cand)[1]], "apagado para abrir una base (tope de servidores)")
        self._matar(*pend)
        self._avisar()
        return True

    # ---- derivación (con caché) ------------------------------------------------------------------------------------
    def refrescar(self, avisar=True):
        """Rederiva los carriles de cada origen de tipo app y recalcula las pantallas de los que cambiaron. Apaga los
        servidores de worktrees que ya no existen (la rama se integró). Devuelve True si algo cambió."""
        c, v = cb(), self.visor
        ctx, en_ctx = v.ctx, v.en_contexto
        tamanos = None
        with contextlib.suppress(FileNotFoundError, c.CbError):
            tamanos = (c.leer_json(ctx.dir / "mapa.json") or {}).get("tamanos")
        base_firma = _firma_dir(ctx.dir / "pantallas")
        nuevos = []
        for o in v.origenes_app():
            perfil = o.datos if en_ctx else v.perfil
            repo = o.repo
            backlog = o.perfil_ruta.parent if o.perfil_ruta else ctx.perfil.parent
            base = c.commit_principal(types.SimpleNamespace(repo=repo), perfil)
            rel = _rel_cb(repo, ctx.dir)
            for car in derivar_carriles(repo, backlog):
                wt = car["worktree"]
                st = c.git("status", "--porcelain", "-uall", cwd=wt)
                huella = (car["commit"], base, st, base_firma, _firma_dir(Path(wt) / rel / "pantallas"), car["item"],
                          tamanos and sorted(tamanos), o.id)
                previo = self.cache.get(wt)
                if previo and previo[0] == huella:
                    res = previo[1]
                else:
                    if not en_ctx and (Path(wt) / rel / "pantallas").is_dir():
                        rutas = None
                    else:                                       # solo hace falta (y cuesta) sin `pantallas/`
                        if self.rutas_base.get(o.id, (None, None))[0] != base:
                            try:
                                self.rutas_base[o.id] = (base, c.listar_rutas(perfil, repo / perfil["carpeta"]))
                            except c.CbError:
                                self.rutas_base[o.id] = (base, None)
                        rutas = self.rutas_base[o.id][1]
                    res = calcular_pantallas(repo, ctx.dir, wt, base, perfil, tamanos, rutas, car["item"],
                                             origen=o.id, hogar=v.hogar if en_ctx else None)
                    self.cache[wt] = (huella, res)
                nuevos.append(dict(car, origen=o.id, commits_rama=commits_de_rama(wt, base), pantallas={"agrega": res["agrega"], "cambia": res["cambia"]},
                                   origen_pantallas=res["origen_pantallas"], detalle=res["detalle"],
                                   aviso_pantallas=res["aviso"]))
        vistos = {n["worktree"] for n in nuevos}
        with self.lock:
            self.derivados = nuevos
            huerfanos = [self._soltar(s, "la rama se integró o el worktree ya no existe")
                         for wt, s in self.servidores.items() if wt not in vistos and s["estado"] != "apagado"]
            for wt in [w for w in self.cache if w not in vistos]:
                del self.cache[wt]
            firma = json.dumps(self.lista(detalle=True), sort_keys=True, default=str)
            cambio = firma != self._ultimo_json
            self._ultimo_json = firma
        for proc, inter in huerfanos:
            self._matar(proc, inter)
        if (cambio or huerfanos) and avisar:
            self._avisar()
        return cambio

    # ---- servidores --------------------------------------------------------------------------------------------------
    def _srv(self, wt):
        if wt not in self.servidores:
            self.servidores[wt] = _servidor_nuevo()
        return self.servidores[wt]

    @staticmethod
    def _ocupa(s):
        return s["proc"] is not None and s["proc"].poll() is None

    def _soltar(self, s, motivo):
        """Marca el servidor como apagado (con `self.lock` tomado) y devuelve lo que hay que matar después."""
        proc, inter = s["proc"], s["inter"]
        s.update(estado="apagado", puerto=None, intermediario=None, pid=None, proc=None, inter=None,
                 error=None, aviso=motivo, gen=s["gen"] + 1, fallos=0)
        return proc, inter

    def _matar(self, proc, inter):
        c = cb()
        if proc is not None:
            c.detener_proceso(proc)
        if inter is not None:
            with contextlib.suppress(Exception):
                inter.cerrar()
        if proc is not None and proc.stdout is not None:
            with contextlib.suppress(Exception):
                proc.stdout.close()

    def _avisar(self, *ids):
        with contextlib.suppress(OSError, cb().CbError):
            self.visor._guardar_carriles()
        for i in ids or ("*",):
            self.visor.emitir("cambio", {"tipo": "carril", "id": i})

    def marcar_uso_wt(self, wt):
        s = self.servidores.get(wt)
        if s is not None:
            s["uso_ts"] = ahora_ts()

    def marcar_vista(self, ids):
        """El lienzo avisa qué carriles tiene a la vista (`base` incluida). Cuenta como uso."""
        t = ahora_ts()
        with self.lock:
            for d in self.derivados:
                if d["id"] in ids or "%s/%s" % (d["origen"], d["id"]) in ids:
                    s = self._srv(d["worktree"])
                    s["vista_hasta"] = t + VENTANA_VISTA_S
                    s["uso_ts"] = t
        for oid in [i[5:] for i in ids if i.startswith("base:")] + (["app"] if "base" in ids else []):
            b = self.visor.bases.get(oid)
            if b is not None:
                b.marcar_uso()

    def abrir(self, ident, origen=None):
        """Levanta el servidor del carril. Con el tope alcanzado apaga el de uso más antiguo sin pantallas a la
        vista; si todos las tienen, el carril queda apagado con un aviso. Devuelve el carril, o None si no existe."""
        victima = None
        with self.lock:
            d = self._buscar(ident, origen)
            if d is None:
                return None
            wt = d["worktree"]
            s = self._srv(wt)
            if s["estado"] in ("levantando", "vivo"):
                return self._con_servidor(d)
            tope = self.visor.tope()
            ocupados = len(self.visor.bases_ocupadas()) + sum(1 for k, x in self.servidores.items() if k != wt and self._ocupa(x))
            if ocupados >= tope:
                t = ahora_ts()
                candidatos = [(x["uso_ts"], k) for k, x in self.servidores.items()
                              if k != wt and self._ocupa(x) and x["estado"] in ("vivo", "error") and x["vista_hasta"] < t]
                if not candidatos:
                    s["aviso"] = ("tope de %d servidores alcanzado y todos tienen pantallas a la vista: "
                                  "cierra uno para abrir este carril" % tope)
                    s["estado"] = "apagado"
                    resultado = self._con_servidor(d)
                else:
                    resultado = None
                    wt_victima = min(candidatos)[1]
                    victima = self._soltar(self.servidores[wt_victima],
                                           "apagado para abrir %s (tope de %d servidores)" % (ident, tope))
            if ocupados < tope or victima is not None:
                s.update(estado="levantando", puerto=None, intermediario=None, pid=None, error=None, aviso=None,
                         uso_ts=ahora_ts(), gen=s["gen"] + 1, fallos=0)
                s["salida"].clear()
                gen = s["gen"]
                threading.Thread(target=self._levantar, args=(wt, gen), daemon=True, name="carril-" + ident).start()
                resultado = self._con_servidor(d)
        if victima is not None:
            self._matar(*victima)
        self._avisar(ident)
        return resultado

    def _con_servidor(self, d):
        return next((c for c in self.lista(detalle=True) if c["id"] == d["id"] and c["origen"] == d["origen"]), None)

    def cerrar(self, ident, origen=None):
        with self.lock:
            d = self._buscar(ident, origen)
            if d is None:
                return None
            pend = self._soltar(self._srv(d["worktree"]), None)
        self._matar(*pend)
        self._avisar(ident)
        return self._con_servidor(d)

    def _fallar(self, wt, gen, mensaje):
        """El servidor no levantó: el carril se muestra «en construcción», sin pantalla viva (contrato.md §8)."""
        with self.lock:
            s = self.servidores.get(wt)
            if s is None or s["gen"] != gen:
                return
            proc, inter = s["proc"], s["inter"]
            s.update(estado="en-construccion", puerto=None, intermediario=None, pid=None, proc=None, inter=None,
                     error=mensaje)
        self._matar(proc, inter)
        d = next((x for x in self.derivados if x["worktree"] == wt), None)
        self._avisar(d["id"] if d else "*")

    def _cambiar(self, wt, gen, **campos):
        with self.lock:
            s = self.servidores.get(wt)
            if s is None or s["gen"] != gen:
                return False
            s.update(campos)
            d = next((x for x in self.derivados if x["worktree"] == wt), None)
        self._avisar(d["id"] if d else "*")
        return True

    def _levantar(self, wt, gen):
        """Levanta el servidor de desarrollo de un worktree con el comando del perfil, en su propio puerto y con su
        propio intermediario, y espera a que responda (contrato.md §8, «Vida del servidor»)."""
        c, v = cb(), self.visor
        with self.lock:
            d = next((x for x in self.derivados if x["worktree"] == wt), None)
        origen = v.origenes.get(d["origen"]) if d else None
        perfil = origen.datos if (v.en_contexto and origen is not None) else v.perfil
        bloqueador = v.bases[origen.id].bloqueador if origen is not None and origen.id in v.bases else v.bloqueador
        inter = None
        try:
            if "{puerto}" not in (perfil["levantar"] or ""):
                return self._fallar(wt, gen, "«Levantar la app» debe contener {puerto}")
            carpeta = Path(wt) / perfil["carpeta"]
            if not carpeta.is_dir():
                return self._fallar(wt, gen, "la carpeta de la app («%s») no existe en esta rama: no puede correr aislada" % perfil["carpeta"])
            with v.lock_puertos, self.lock:   # el puerto se reserva dentro del candado: dos servidores que abren a la vez no lo comparten
                usados = set(v.puertos_usados())
                puerto_app = c.puerto_libre(c.PUERTO_APP, excluir=tuple(usados))
                st = self.servidores.get(wt)
                if st is None or st["gen"] != gen:
                    return
                st["puerto"] = puerto_app
            inter = c.Intermediario(_VisorCarril(v, self, wt, bloqueador), "app", None, c.PUERTO_INTERMEDIARIO, tuple(usados | {puerto_app}))
            inter.destino = puerto_app
            if not self._cambiar(wt, gen, puerto=puerto_app, intermediario=inter.puerto, inter=inter):
                return inter.cerrar()
            comando = perfil["levantar"].replace("{puerto}", str(puerto_app))
            proc = subprocess.Popen(comando, shell=True, cwd=str(carpeta), stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
                                    start_new_session=True)
            if not self._cambiar(wt, gen, pid=proc.pid, proc=proc):
                return self._matar(proc, inter)
            salida = self.servidores[wt]["salida"]

            def leer():
                with contextlib.suppress(ValueError, OSError):      # el pipe se cierra al apagar el servidor
                    for linea in proc.stdout:
                        salida.append(linea.rstrip())
            threading.Thread(target=leer, daemon=True).start()
            limite = time.time() + perfil["espera"]
            while time.time() < limite and not self.parar_ev.is_set():
                with self.lock:
                    s = self.servidores.get(wt)
                    if s is None or s["gen"] != gen:
                        return                         # lo apagaron mientras levantaba: quien apagó ya lo limpió
                if proc.poll() is not None:
                    time.sleep(0.2)
                    return self._fallar(wt, gen, "el servidor terminó con código %s al arrancar\n%s" % (proc.returncode, "\n".join(list(salida)[-15:])))
                if c.responde_http(puerto_app):
                    self._cambiar(wt, gen, estado="vivo", error=None, uso_ts=ahora_ts())
                    return
                time.sleep(0.5)
            if not self.parar_ev.is_set():
                self._fallar(wt, gen, "no respondió en %d s\n%s" % (perfil["espera"], "\n".join(list(salida)[-15:])))
        except (c.CbError, OSError) as e:
            self._fallar(wt, gen, getattr(e, "mensaje", str(e)))

    # ---- vigilancia -------------------------------------------------------------------------------------------------------
    def _bucle(self):
        while not self.parar_ev.wait(self.tick):
            try:
                self.refrescar()
                self.vigilar()
            except Exception as e:                      # un fallo de un ciclo no debe tumbar el visor
                print("cb: carriles: %s" % e, flush=True)

    def vigilar(self):
        """Salud de los servidores vivos y apagado de los que nadie usa."""
        c = cb()
        t = ahora_ts()
        revisar, apagar = [], []
        with self.lock:
            for wt, s in self.servidores.items():
                if s["estado"] in ("vivo", "error") and self._ocupa(s) and s["puerto"]:
                    revisar.append((wt, s["gen"], s["puerto"], s["estado"]))
        cambios = []
        for wt, gen, puerto, estado in revisar:
            vivo = c.responde_http(puerto, 1.5)
            with self.lock:
                s = self.servidores.get(wt)
                if s is None or s["gen"] != gen:
                    continue
                if vivo:
                    s["fallos"] = 0
                    if s["estado"] == "error":
                        s.update(estado="vivo", error=None)
                        cambios.append(wt)
                else:
                    s["fallos"] += 1
                    if s["estado"] == "vivo" and (s["fallos"] >= FALLOS_PARA_ERROR or s["proc"].poll() is not None):
                        s.update(estado="error", error="el servidor de desarrollo dejó de responder\n" + "\n".join(list(s["salida"])[-15:]))
                        cambios.append(wt)
        with self.lock:
            for wt, s in self.servidores.items():
                if s["estado"] in ("vivo", "error") and s["vista_hasta"] < t and t - (s["uso_ts"] or 0) > self.inactividad:
                    apagar.append(self._soltar(s, "apagado por falta de uso"))
                    cambios.append(wt)
        for pend in apagar:
            self._matar(*pend)
        if cambios:
            self._avisar(*[d["id"] for d in self.derivados if d["worktree"] in cambios] or ("*",))


# ============================================================================================================
# 4. Rutas HTTP del lienzo
# ============================================================================================================

def _origen_del_cuerpo(h):
    """`{"origen": "<id>"}` en el cuerpo, o None (el primer carril con ese id: lo que vale en modo de respaldo)."""
    try:
        cuerpo = h.cuerpo_json()
    except ValueError:
        return None
    return cuerpo.get("origen") if isinstance(cuerpo, dict) and isinstance(cuerpo.get("origen"), str) else None


def _ruta_abrir(h, m):
    car = h.visor.carriles
    res = car.abrir(urllib.parse.unquote(m.group(1)), _origen_del_cuerpo(h)) if car else None
    h.json(200, res) if res else h.json(404, {"error": "no existe ese carril"})


def _ruta_cerrar(h, m):
    car = h.visor.carriles
    res = car.cerrar(urllib.parse.unquote(m.group(1)), _origen_del_cuerpo(h)) if car else None
    h.json(200, res) if res else h.json(404, {"error": "no existe ese carril"})


def _ruta_vista(h, m):
    """El lienzo avisa qué carriles tiene a la vista: `{vistos: ["base", "BL-014", …]}`."""
    try:
        cuerpo = h.cuerpo_json()
        vistos = cuerpo.get("vistos") if isinstance(cuerpo, dict) else None
        if not (isinstance(vistos, list) and all(isinstance(x, str) for x in vistos)):
            raise ValueError("«vistos» debe ser una lista de carriles")
    except ValueError as e:
        return h.json(400, {"error": str(e)})
    if h.visor.carriles:
        h.visor.carriles.marcar_vista(set(vistos))
    h.json(200, {"ok": True})


def registrar_rutas(rutas_get, rutas_post):
    """Agrega las rutas de carriles a las tablas de `cb.py`."""
    rutas_post.append((re.compile(r"^/api/carriles/vista$"), _ruta_vista))
    rutas_post.append((re.compile(r"^/api/carriles/([^/]+)/abrir$"), _ruta_abrir))
    rutas_post.append((re.compile(r"^/api/carriles/([^/]+)/cerrar$"), _ruta_cerrar))
