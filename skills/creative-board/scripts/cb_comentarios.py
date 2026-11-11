#!/usr/bin/env python3
"""Creative Board · pieza «Comentarios» del servidor del visor.

Escribe comentarios, rondas y copias de pantalla, y atiende el resto de `/api/` que el lienzo necesita para
comentar (references/interfaz.md §3 y §5; formatos en references/contrato.md §5, §6 y §7).

No arranca nada por sí mismo: `cb.py` la importa y le entrega sus tablas de rutas con `registrar()`. La lógica
vive en la clase `Comentarios`, que solo necesita la carpeta `creative-board/`, el repo y una función que dé el
commit actual; así se prueba sin servidor.

Reglas que cumple, todas del contrato:
- Toda escritura de un comentario o una ronda ocurre con el candado `.local/candado` de `cb_canal` y con su misma
  escritura atómica: el visor y el canal del orquestador conviven sobre los mismos archivos.
- Solo el builder, desde aquí, deja un comentario en `enviado`, `reabierto` o `verificado`; responder a uno resuelto lo
  reabre, y responder a uno en trabajo agrega al hilo lo que `esperar` entregará una sola vez.
- Nada se borra: descartar un borrador es moverlo a `ya-no-aplica`.
- Nunca escribe fuera de `creative-board/`: los nombres de archivo salen de identificadores validados y de hashes.
- Solo biblioteca estándar.
"""
from __future__ import annotations

import base64
import contextlib
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cb_canal  # noqa: E402  (candado, escritura atómica y lectura compartidos con el canal)
import cb_hogar as H  # noqa: E402

CB_RE = H.ID_CB
CB_ARCHIVO_RE = H.ARCHIVO_CB
R_ARCHIVO_RE = H.ARCHIVO_R
ID_RE = re.compile(r"^[a-z0-9-]{1,60}$")
BL_RE = re.compile(r"^BL-\d{3,}$")
HASH_EXT_RE = re.compile(r"^[0-9a-f]{16}\.[a-z0-9]{1,8}$")
REF_RE = re.compile(r"@@CB:(\d+)@@")
CAMINOS = ("ahora", "ronda")
TIPOS = ("elemento", "region", "pantalla", "conexion", "lienzo")
CAMINO_POR_ANCLA = {"elemento": "ahora", "region": "ahora", "pantalla": "ronda", "conexion": "ronda", "lienzo": "ronda"}
CON_COPIA = ("elemento", "region", "pantalla")
MARCAS = ("vigente", "cambio", "ancla-perdida")
ABIERTOS = ("borrador", "enviado", "en-trabajo", "reabierto")
LIMITE_COPIA = 150 * 1024 * 1024      # bytes de cuerpo de una copia (HTML + recursos en base64)
LIMITE_TEXTO = 20000


def _no_cerrado(c: dict) -> bool:
    """Abierto o esperando al builder (contrato §5.4): los únicos cuya vigencia se recalcula."""
    if c.get("estado") in ABIERTOS or c.get("estado") == "resuelto":
        return True
    ult = (c.get("historial") or [{}])[-1]
    return c.get("estado") == "ya-no-aplica" and ult.get("rol") != "builder"


class Rechazo(Exception):
    """Respuesta de error para el lienzo: 400 petición inválida, 404 no existe, 409 transición o candado."""

    def __init__(self, codigo: int, mensaje: str):
        super().__init__(mensaje)
        self.codigo = codigo
        self.mensaje = mensaje


def iso() -> str:
    return cb_canal.iso()


# ============================================================================================================
# Validación de lo que manda el lienzo
# ============================================================================================================

def _texto(v, campo, maximo=LIMITE_TEXTO, vacio=False) -> str:
    if not isinstance(v, str):
        raise Rechazo(400, "%s: debe ser texto" % campo)
    v = v.strip() if campo == "texto" else v
    if not vacio and not v.strip():
        raise Rechazo(400, "%s: no puede estar vacío" % campo)
    return v[:maximo]


def _num(v, campo) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or abs(v) > 1e7 or v != v:
        raise Rechazo(400, "%s: debe ser un número" % campo)
    return int(v) if float(v).is_integer() else round(float(v), 2)


def _caja(v, campo="caja") -> dict:
    if not isinstance(v, dict):
        raise Rechazo(400, "%s: debe ser {x, y, ancho, alto}" % campo)
    c = {k: _num(v.get(k), "%s.%s" % (campo, k)) for k in ("x", "y", "ancho", "alto")}
    if c["ancho"] < 0 or c["alto"] < 0:
        raise Rechazo(400, "%s: ancho y alto no pueden ser negativos" % campo)
    return c


def _vista(v) -> dict:
    if not isinstance(v, dict):
        raise Rechazo(400, "contexto.vista: debe ser {ancho, alto, scroll_x, scroll_y}")
    return {k: _num(v.get(k), "contexto.vista.%s" % k) for k in ("ancho", "alto", "scroll_x", "scroll_y")}


def _fuente(v, repo: Path):
    """`{archivo, linea, columna}` con el archivo relativo a la raíz del repo; las rutas absolutas se relativizan.
    Si el archivo no cuelga del repo, la fuente se descarta: un archivo versionado nunca lleva rutas absolutas."""
    if not isinstance(v, dict) or not isinstance(v.get("archivo"), str) or not v["archivo"]:
        return None
    archivo = v["archivo"].replace("\\", "/")
    if archivo.startswith("/") or re.match(r"^[A-Za-z]:/", archivo):
        try:
            archivo = Path(archivo).resolve().relative_to(Path(repo).resolve()).as_posix()
        except (ValueError, OSError):
            return None
    if archivo.startswith("../") or "/../" in archivo:
        return None

    def entero(x):
        return x if isinstance(x, int) and not isinstance(x, bool) and x >= 0 else None
    return {"archivo": archivo, "linea": entero(v.get("linea")), "columna": entero(v.get("columna"))}


def _campos_elemento(a: dict, repo: Path, campo: str) -> dict:
    """Campos de un ancla de elemento (contrato §5.2), sin `pantalla` ni `tamano`."""
    out = {
        "selector": _texto(a.get("selector"), campo + ".selector", 2000),
        "etiqueta": _texto(a.get("etiqueta"), campo + ".etiqueta", 60).lower(),
        "texto": _texto(a.get("texto", ""), campo + ".texto", 300, vacio=True),
        "huella_texto": _texto(a.get("huella_texto"), campo + ".huella_texto", 20),
        "huella_html": _texto(a.get("huella_html"), campo + ".huella_html", 20),
        "html": _texto(a.get("html", ""), campo + ".html", 600, vacio=True),
        "caja": _caja(a.get("caja"), campo + ".caja"),
        "fuente": _fuente(a.get("fuente"), repo),
    }
    return out


# ============================================================================================================
# Lectura y escritura de archivos del tablero
# ============================================================================================================

def _git(repo: Path, *args) -> str | None:
    """Solo lectura, sin tomar candados de git (`--no-optional-locks`): el visor nunca escribe en .git."""
    try:
        r = subprocess.run(["git", "--no-optional-locks"] + list(args), cwd=str(repo), capture_output=True,
                           text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def _escribir_exclusivo(ruta: Path, datos) -> bool:
    """Crea `ruta` completa y de una vez, solo si no existe (contrato §5: «apertura exclusiva»).
    Escribe un temporal y lo enlaza al nombre definitivo: `link` falla si el nombre ya existe, y quien lee nunca
    ve un archivo a medio escribir. Devuelve False si el nombre estaba ocupado."""
    tmp = ruta.parent / (".%s.tmp-%d-%d" % (ruta.name, os.getpid(), threading.get_ident()))
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(cb_canal.volcar(datos))
        try:
            os.link(tmp, ruta)
        except FileExistsError:
            return False
        except OSError:               # sistema de archivos sin enlaces duros: apertura exclusiva y copia
            try:
                fd = os.open(ruta, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                return False
            os.close(fd)
            os.replace(tmp, ruta)
        return True
    finally:
        with contextlib.suppress(OSError):
            tmp.unlink()


def _escribir_bytes(ruta: Path, datos: bytes) -> None:
    tmp = ruta.parent / (".%s.tmp-%d-%d" % (ruta.name, os.getpid(), threading.get_ident()))
    try:
        with open(tmp, "wb") as f:
            f.write(datos)
        os.replace(tmp, ruta)
    finally:
        with contextlib.suppress(OSError):
            tmp.unlink()


def _responsable(perfil_ruta: Path) -> str:
    """Persona «Responsable» del perfil (contrato §5.1, `autor`). Sin ella, «builder»."""
    try:
        for linea in Path(perfil_ruta).read_text(encoding="utf-8").splitlines():
            m = re.match(r"^\s*[-*]\s*\*\*Responsable:?\*\*:?\s*(.+)$", linea)
            if m:
                nombre = re.split(r"[.;(]", m.group(1).strip().strip("`"))[0].strip()
                if nombre:
                    return nombre[:80]
    except OSError:
        pass
    return "builder"


# ============================================================================================================
# El servicio
# ============================================================================================================

class Comentarios:
    """Todo lo que escribe esta pieza. `commit_fn()` devuelve el commit actual de la rama principal."""

    def __init__(self, cb: Path, repo: Path, perfil_ruta: Path, rama: str | None, commit_fn, emitir=None,
                 carriles_fn=None, hogar=None, origen_fn=None):
        self.cb = Path(cb)
        self.repo = Path(repo)
        self.perfil_ruta = Path(perfil_ruta) if perfil_ruta else None
        self.hogar = hogar                       # cb_hogar.Hogar; en contexto el comentario nace con su origen
        self.origen_fn = origen_fn or (lambda oid: None)   # origen → (repo, rama, commit_fn) del checkout que lo muestra
        self.rama = rama
        self.commit_fn = commit_fn
        self.emitir = emitir or (lambda *a, **k: None)
        self.carriles_fn = carriles_fn or (lambda ident: None)   # id de carril → {pid: pantalla} de esa rama, o None

    # ---- lectura -------------------------------------------------------------------------------------
    @property
    def en_contexto(self) -> bool:
        return self.hogar is not None and self.hogar.modo == "contexto"

    def autor(self) -> str:
        """Responsable del perfil; sin perfil y con el hogar en contexto, `user.name` de git del repo de contexto."""
        if self.perfil_ruta is not None and self.perfil_ruta.is_file():
            return _responsable(self.perfil_ruta)
        if self.en_contexto and self.hogar.repo_contexto is not None:
            return _git(self.hogar.repo_contexto, "config", "user.name") or "builder"
        return "builder"

    def _ruta_c(self, cid: str) -> Path:
        if not isinstance(cid, str) or not CB_RE.match(cid):
            raise Rechazo(400, "identificador de comentario inválido")
        return self.cb / "comentarios" / (cid + ".json")

    def leer(self, cid: str) -> dict:
        try:
            return cb_canal.leer_json(self._ruta_c(cid))
        except FileNotFoundError:
            raise Rechazo(404, "%s no existe" % cid)

    def pantalla(self, pid: str, carril=None) -> dict:
        if not isinstance(pid, str) or not ID_RE.match(pid):
            raise Rechazo(400, "pantalla: identificador inválido")
        if carril:                                   # la rama de un carril puede agregar pantallas que la base no tiene
            propia = (self.carriles_fn(carril) or {}).get(pid)
            if propia:
                return propia
        try:
            return cb_canal.leer_json(self.cb / "pantallas" / (pid + ".json"))
        except FileNotFoundError:
            raise Rechazo(400, "la pantalla «%s» no existe en pantallas/%s" % (pid, (" ni en el carril «%s»" % carril) if carril else ""))

    def todas_las_pantallas(self) -> dict:
        out = {}
        with contextlib.suppress(OSError):
            for n in sorted(os.listdir(self.cb / "pantallas")):
                if n.endswith(".json") and not n.startswith("."):
                    with contextlib.suppress(FileNotFoundError, cb_canal.Fallo):
                        out[n[:-5]] = cb_canal.leer_json(self.cb / "pantallas" / n)
        return out

    def todos_los_comentarios(self) -> list:
        return cb_canal.comentarios(self.cb)

    # ---- contexto git (solo lectura) -----------------------------------------------------------------
    def _contexto_git(self, rama=None, origen=None) -> dict:
        """Rama, commit y suciedad del checkout que mostraba la pantalla: el del repo **del origen** (contrato §5.1)."""
        repo, rama_base, commit_fn = self.repo, self.rama, self.commit_fn
        if self.en_contexto:
            propio = self.origen_fn(origen if origen else "contexto")
            if propio is not None:
                repo, rama_base, commit_fn = propio
        commit = None
        if rama:
            commit = _git(repo, "rev-parse", "--verify", "--quiet", rama + "^{commit}")
        if not commit:
            commit = commit_fn()
        nombre = rama or rama_base or _git(repo, "rev-parse", "--abbrev-ref", "HEAD") or "main"
        try:
            rel = self.cb.resolve().relative_to(Path(repo).resolve()).as_posix()
        except ValueError:
            rel = None
        args = ["status", "--porcelain", "--", "."]
        if rel:
            args.append(":(exclude)" + rel)           # los propios comentarios no ensucian el árbol
        estado = _git(repo, *args)
        return {"rama": nombre, "commit": commit or ("0" * 40), "sucio": bool(estado)}

    # ---- escritura de un comentario, siempre con el candado -----------------------------------------
    def _mutar(self, cid: str, fn, tocar=True):
        ruta = self._ruta_c(cid)
        try:
            with cb_canal.candado(self.cb):
                try:
                    c = cb_canal.leer_json(ruta)
                except FileNotFoundError:
                    raise Rechazo(404, "%s no existe" % cid)
                if fn(c) is False:
                    return c
                if tocar:
                    c["actualizado"] = iso()
                cb_canal.escribir_json(ruta, c)
        except cb_canal.Fallo as e:
            raise Rechazo(409 if e.codigo == 3 else 500, e.mensaje)
        return c

    @staticmethod
    def _registrar(c: dict, estado: str, por: str, nota=None) -> None:
        reg = {"estado": estado, "fecha": iso(), "rol": "builder", "por": por}
        if nota:
            reg["nota"] = nota
        c["historial"].append(reg)
        c["estado"] = estado

    # ---- 1. crear -------------------------------------------------------------------------------------
    def _ancla(self, a, carril=None) -> dict:
        if not isinstance(a, dict) or a.get("tipo") not in TIPOS:
            raise Rechazo(400, "ancla.tipo: elemento, region, pantalla, conexion o lienzo")
        tipo = a["tipo"]
        if tipo == "lienzo":
            out = {"tipo": "lienzo"}
            if a.get("flujo") is not None:
                if not isinstance(a["flujo"], str) or not ID_RE.match(a["flujo"]):
                    raise Rechazo(400, "ancla.flujo: identificador inválido")
                out["flujo"] = a["flujo"]
            return out
        p = self.pantalla(a.get("pantalla"), carril)
        if p.get("retirada"):
            raise Rechazo(400, "la pantalla «%s» está retirada: no admite comentarios nuevos" % p["id"])
        out = {"tipo": tipo, "pantalla": p["id"]}
        if tipo == "conexion":
            con = a.get("conexion")
            if not isinstance(con, str) or con not in [c.get("id") for c in p.get("conexiones", [])]:
                raise Rechazo(400, "la conexión «%s» no existe en la pantalla «%s»" % (con, p["id"]))
            out["conexion"] = con
            return out
        if a.get("tamano") not in p.get("tamanos", []):
            raise Rechazo(400, "ancla.tamano: la pantalla «%s» no tiene el tamaño «%s»" % (p["id"], a.get("tamano")))
        out["tamano"] = a["tamano"]
        if tipo == "elemento":
            out.update(_campos_elemento(a, self.repo, "ancla"))
        elif tipo == "region":
            out["caja"] = _caja(a.get("caja"))
            if a.get("cerca") is not None:
                if not isinstance(a["cerca"], dict):
                    raise Rechazo(400, "ancla.cerca: debe ser un objeto")
                out["cerca"] = _campos_elemento(a["cerca"], self.repo, "ancla.cerca")
        return out

    def crear(self, cuerpo) -> dict:
        """`POST /api/comentarios`. Con `contexto.con_copia`, un comentario del camino `ahora` nace `borrador` y el
        lienzo lo adelanta a `enviado` cuando la copia quedó escrita: así quien espera no lo recibe antes de que
        exista la copia. Sin copia por hacer, nace `enviado` (contrato §5.3)."""
        if not isinstance(cuerpo, dict):
            raise Rechazo(400, "el cuerpo debe ser un objeto")
        texto = _texto(cuerpo.get("texto"), "texto")
        _ctx = cuerpo.get("contexto")
        _carril = _ctx.get("carril") if isinstance(_ctx, dict) and isinstance(_ctx.get("carril"), str) else None
        ancla = self._ancla(cuerpo.get("ancla"), _carril)
        tipo = ancla["tipo"]
        camino = cuerpo.get("camino") or CAMINO_POR_ANCLA[tipo]
        if camino not in CAMINOS:
            raise Rechazo(400, "camino: ahora o ronda")
        ctx_in = cuerpo.get("contexto") or {}
        if not isinstance(ctx_in, dict):
            raise Rechazo(400, "contexto: debe ser un objeto")
        con_vista = tipo in CON_COPIA
        url = None
        vista = None
        if con_vista:
            url = ctx_in.get("url")
            if url is not None:
                url = _texto(url, "contexto.url", 2000, vacio=True)
            vista = _vista(ctx_in.get("vista"))
        carril = ctx_in.get("carril")
        if carril is not None and not (isinstance(carril, str) and re.match(r"^[A-Za-z0-9._/-]{1,60}$", carril)):
            raise Rechazo(400, "contexto.carril: BL-NNN, o el nombre de la rama, sin espacios")
        rama = ctx_in.get("rama")
        if rama is not None and not (isinstance(rama, str) and re.match(r"^[\w./-]{1,200}$", rama)):
            raise Rechazo(400, "contexto.rama inválida")
        origen, trabajo = None, None
        if self.en_contexto:
            pant = self.pantalla(ancla["pantalla"], carril) if ancla.get("pantalla") else None
            origen = H.origen_de_comentario({"ancla": ancla}, {ancla["pantalla"]: pant} if pant else {}, self.hogar)
            if origen in ("contexto", None):
                trabajo = (pant or {}).get("trabajo") or (H.trabajo_de(pant["origen"]["valor"])
                                                          if pant and pant["origen"]["tipo"] == "prototipo" else None)
        git_ctx = self._contexto_git(rama, origen)
        espera_copia = bool(ctx_in.get("con_copia")) and camino == "ahora" and con_vista
        estado = "borrador" if (camino == "ronda" or espera_copia) else "enviado"
        autor = self.autor()
        ahora = iso()
        c = {
            "version": 1, "id": None, "texto": texto, "autor": autor, "creado": ahora, "actualizado": ahora,
            "camino": camino, "estado": estado, "ancla": ancla,
            "contexto": {"url": url, "rama": git_ctx["rama"], "commit": git_ctx["commit"], "sucio": git_ctx["sucio"],
                         "carril": carril, "vista": vista, "copia": None},
            "vigencia": {"marca": "vigente", "revisado": ahora, "commit": git_ctx["commit"]},
            "tomado": None, "ronda": None, "item": None, "hilo": [],
            "historial": [{"estado": estado, "fecha": ahora, "rol": "builder", "por": autor}],
        }
        if self.en_contexto:                          # el comentario nace con su origen (contrato §5.1)
            c["origen"] = origen
            c["contexto"]["tablero_rama"] = H.rama_actual(self.hogar.dir)
            if origen in ("contexto", None):
                c["trabajo"] = trabajo
        carpeta = self.cb / "comentarios"
        try:
            with cb_canal.candado(self.cb):
                carpeta.mkdir(parents=True, exist_ok=True)
                for _ in range(50):                       # al azar; si el nombre existe, otro
                    c["id"] = H.nuevo_id("CB")
                    if _escribir_exclusivo(carpeta / (c["id"] + ".json"), c):
                        break
                else:
                    raise Rechazo(409, "no se pudo crear un identificador libre")
        except cb_canal.Fallo as e:
            raise Rechazo(409, e.mensaje)
        return c

    # ---- 2. copia de pantalla (contrato §7) ---------------------------------------------------------
    def guardar_copia(self, cid: str, cuerpo) -> dict:
        """`POST /api/comentarios/<id>/copia`. Cuerpo: `{html, recursos: [{ref, ext, base64}]}` o `{error}`.
        El HTML trae marcadores `@@CB:n@@` donde va cada recurso; aquí se reemplazan por `recursos/<hash>.<ext>`,
        con el hash de 16 caracteres del SHA-256 del contenido. Un recurso que ya existe no se reescribe."""
        c = self.leer(cid)
        if c["ancla"]["tipo"] not in CON_COPIA:
            raise Rechazo(400, "este tipo de ancla no guarda copia")
        if not isinstance(cuerpo, dict):
            raise Rechazo(400, "el cuerpo debe ser un objeto")
        if cuerpo.get("error"):
            motivo = _texto(cuerpo["error"], "error", 500)
            self._mutar(cid, lambda x: x["contexto"].update({"copia": None, "copia_error": motivo}))
            return {"copia": None, "copia_error": motivo}
        html = cuerpo.get("html")
        if not isinstance(html, str) or "<" not in html:
            raise Rechazo(400, "html: se esperaba el documento de la copia")
        recursos = cuerpo.get("recursos") or []
        if not isinstance(recursos, list):
            raise Rechazo(400, "recursos: debe ser una lista")
        carpeta = self.cb / "copias"
        rec_dir = carpeta / "recursos"
        rec_dir.mkdir(parents=True, exist_ok=True)
        rutas, escritos = {}, 0
        for r in recursos:
            if not isinstance(r, dict) or not isinstance(r.get("base64"), str):
                raise Rechazo(400, "recursos[]: necesita ref y base64")
            try:
                datos = base64.b64decode(r["base64"], validate=False)
            except ValueError:
                raise Rechazo(400, "recursos[]: base64 inválido")
            ext = str(r.get("ext") or "").lower().lstrip(".")
            ext = ext if re.match(r"^[a-z0-9]{1,8}$", ext) else "bin"
            nombre = "%s.%s" % (hashlib.sha256(datos).hexdigest()[:16], ext)
            destino = rec_dir / nombre
            if not destino.exists():
                _escribir_bytes(destino, datos)
                escritos += 1
            rutas[str(r.get("ref"))] = "recursos/" + nombre
        html = REF_RE.sub(lambda m: rutas.get(m.group(1), ""), html)
        meta = {"version": 1, "comentario": cid, "url": c["contexto"]["url"], "fecha": iso(),
                "commit": c["contexto"]["commit"], "vista": c["contexto"]["vista"]}
        etiqueta = "<meta name=\"cb-copia\" content='%s'>" % json.dumps(meta, ensure_ascii=False,
                                                                       separators=(",", ":")).replace("'", "&#39;")
        m = re.search(r"<head(\s[^>]*)?>", html, re.I)
        if m:
            html = html[:m.end()] + etiqueta + html[m.end():]
        else:
            html = "<!doctype html>\n<html><head><meta charset=\"utf-8\">" + etiqueta + "</head><body>" + html + "</body></html>"
        bytes_html = html.encode("utf-8")
        _escribir_bytes(carpeta / (cid + ".html"), bytes_html)
        ruta_rel = "copias/%s.html" % cid

        def poner(x):
            x["contexto"]["copia"] = ruta_rel
            x["contexto"].pop("copia_error", None)
        self._mutar(cid, poner)
        return {"copia": ruta_rel, "bytes": len(bytes_html), "recursos": len(rutas), "recursos_nuevos": escritos}

    # ---- 3. acciones del builder -----------------------------------------------------------------------
    def accion(self, cid: str, cuerpo) -> dict:
        """`POST /api/comentarios/<id>/accion`. Aquí viven las únicas transiciones que solo el builder puede hacer."""
        if not isinstance(cuerpo, dict) or not isinstance(cuerpo.get("accion"), str):
            raise Rechazo(400, "falta «accion»")
        acc = cuerpo["accion"]
        por = self.autor()

        def exigir(c, *estados):
            if c["estado"] not in estados:
                raise Rechazo(409, "«%s» no se puede hacer con el comentario en «%s»" % (acc, c["estado"]))

        def espera_al_builder(c):
            ult = c["historial"][-1] if c["historial"] else {}
            return c["estado"] == "resuelto" or (c["estado"] == "ya-no-aplica" and ult.get("rol") != "builder")

        if acc == "editar":
            texto = _texto(cuerpo.get("texto"), "texto")

            def f(c):
                exigir(c, "borrador")
                c["texto"] = texto
        elif acc == "cambiar-camino":
            camino = cuerpo.get("camino")
            if camino not in CAMINOS:
                raise Rechazo(400, "camino: ahora o ronda")

            def f(c):
                exigir(c, "borrador")
                c["camino"] = camino
        elif acc == "adelantar":
            def f(c):
                exigir(c, "borrador")
                c["camino"] = "ahora"
                c["ronda"] = None
                self._registrar(c, "enviado", por)
        elif acc == "descartar":
            def f(c):
                exigir(c, "borrador")
                self._registrar(c, "ya-no-aplica", por, "descartado por el builder")
        elif acc == "verificar":
            def f(c):
                exigir(c, "resuelto")
                self._registrar(c, "verificado", por)
        elif acc == "reabrir":
            texto = _texto(cuerpo.get("texto"), "texto")

            def f(c):
                exigir(c, "resuelto", "ya-no-aplica")
                if c["estado"] == "ya-no-aplica" and not espera_al_builder(c):
                    raise Rechazo(409, "el builder ya cerró este comentario")
                c["hilo"].append({"fecha": iso(), "rol": "builder", "por": por, "texto": texto})
                c["tomado"] = None
                self._registrar(c, "reabierto", por)
        elif acc == "responder":
            texto = _texto(cuerpo.get("texto"), "texto")

            def f(c):
                # Contrato §5.4, «Responder»: la persona contesta en el hilo mientras el comentario no esté cerrado.
                if c["estado"] in ("resuelto", "ya-no-aplica"):
                    if not espera_al_builder(c):
                        raise Rechazo(409, "el builder ya cerró este comentario")
                    # Contestar a un trabajo ya hecho es pedir más: es el mismo `reabierto` de siempre, con la
                    # respuesta como motivo; ya viaja por el canal como reabierto y se entrega al orquestador.
                    c["hilo"].append({"fecha": iso(), "rol": "builder", "por": por, "texto": texto})
                    c["tomado"] = None
                    self._registrar(c, "reabierto", por)
                    return
                if c["estado"] not in ("enviado", "en-trabajo", "reabierto"):
                    raise Rechazo(409, "no se responde un comentario en «%s»%s" % (
                        c["estado"], ": edítalo o envíalo" if c["estado"] == "borrador" else ""))
                t = c.get("tomado")
                if c["estado"] == "en-trabajo" and isinstance(t, dict) and not isinstance(t.get("hilo_visto"), int):
                    t["hilo_visto"] = len(c["hilo"])       # tomado antes de este campo: lo de antes ya se vio
                # Sin cambio de estado: lo que se le debe al orquestador lo marca `tomado.hilo_visto` y lo entrega
                # `esperar` una sola vez. Un comentario aún sin tomar se entrega entero, con su hilo.
                c["hilo"].append({"fecha": iso(), "rol": "builder", "por": por, "texto": texto})
        elif acc == "confirmar-no-aplica":
            def f(c):
                exigir(c, "ya-no-aplica")
                if not espera_al_builder(c):
                    raise Rechazo(409, "ya está confirmado")
                self._registrar(c, "ya-no-aplica", por, "confirmado por el builder")
        else:
            raise Rechazo(400, "acción desconocida: %s" % acc)
        return self._mutar(cid, f)

    # ---- 4. vigencia --------------------------------------------------------------------------------
    def vigencia(self, cid: str, cuerpo) -> dict:
        """`POST /api/comentarios/<id>/vigencia`: la marca que el lienzo calculó al cargar la pantalla.
        No reescribe el archivo si nada cambió (cada escritura despierta al lienzo y lo haría volver a revisar)."""
        if not isinstance(cuerpo, dict) or cuerpo.get("marca") not in MARCAS:
            raise Rechazo(400, "marca: vigente, cambio o ancla-perdida")
        marca = cuerpo["marca"]
        detalle = cuerpo.get("detalle")
        if detalle is not None:
            if not isinstance(detalle, dict):
                raise Rechazo(400, "detalle: debe ser {texto, html, movida}")
            detalle = {k: bool(detalle.get(k)) for k in ("texto", "html", "movida")}
        selector = cuerpo.get("selector")
        caja = _caja(cuerpo["caja"]) if cuerpo.get("caja") is not None else None
        commit = self.commit_fn() or None

        def f(c):
            if not _no_cerrado(c):
                return False                                  # cerrado: no se recalcula (contrato §5.5)
            v = c["vigencia"]
            nuevo = {"marca": marca, "revisado": iso(), "commit": commit or v.get("commit")}
            if detalle is not None:
                nuevo["detalle"] = detalle
            a = c["ancla"]
            mueve = False
            if marca == "vigente" and a.get("tipo") == "elemento" and isinstance(selector, str) and selector:
                if selector != a.get("selector") or (caja is not None and caja != a.get("caja")):
                    mueve = True
            igual = (v.get("marca") == marca and v.get("commit") == nuevo["commit"] and v.get("detalle") == detalle)
            if igual and not mueve:
                return False
            if mueve:
                a["selector"] = selector[:2000]
                if caja is not None:
                    a["caja"] = caja
            c["vigencia"] = nuevo
        return self._mutar(cid, f, tocar=False)

    def revisar_retiradas(self) -> list:
        """Deja `ancla-perdida` en los comentarios abiertos o que esperan al builder cuya pantalla se retiró o cuya
        conexión ya no está en el mapa (contrato §5.5). Devuelve los ids que cambiaron."""
        pantallas = self.todas_las_pantallas()
        cambiados = []
        for c in self.todos_los_comentarios():
            a = c.get("ancla", {})
            if a.get("tipo") == "lienzo" or not _no_cerrado(c):
                continue
            p = pantallas.get(a.get("pantalla"))
            carril = (c.get("contexto") or {}).get("carril")
            if p is None and carril:                      # una pantalla que solo existe en la rama de su carril
                p = (self.carriles_fn(carril) or {}).get(a.get("pantalla"))
            perdida = p is None or bool(p.get("retirada")) or (
                a.get("tipo") == "conexion" and a.get("conexion") not in [x.get("id") for x in p.get("conexiones", [])])
            if perdida and c["vigencia"].get("marca") != "ancla-perdida":
                self.vigencia(c["id"], {"marca": "ancla-perdida"})
                cambiados.append(c["id"])
        return cambiados

    # ---- 5. rondas (contrato §6) ---------------------------------------------------------------------
    def enviar_ronda(self, cuerpo) -> dict:
        """`POST /api/rondas`: envía los borradores del camino `ronda` que el builder confirmó. Cada uno pasa a
        `enviado` con su `R-NNN` y, AL FINAL, se escribe el archivo de la ronda: es la señal de envío."""
        ids = cuerpo.get("comentarios") if isinstance(cuerpo, dict) else None
        if not isinstance(ids, list) or not ids or not all(isinstance(i, str) and CB_RE.match(i) for i in ids):
            raise Rechazo(400, "comentarios: lista de CB-xxxx-xxxx con al menos un borrador")
        ids = list(dict.fromkeys(ids))
        por = self.autor()
        carpeta = self.cb / "rondas"
        try:
            with cb_canal.candado(self.cb):
                actuales = {}
                for i in ids:
                    try:
                        actuales[i] = cb_canal.leer_json(self._ruta_c(i))
                    except FileNotFoundError:
                        raise Rechazo(404, "%s no existe" % i)
                    c = actuales[i]
                    if c["estado"] != "borrador" or c["camino"] != "ronda":
                        raise Rechazo(409, "%s no es un borrador del camino ronda (está «%s»)" % (i, c["estado"]))
                carpeta.mkdir(parents=True, exist_ok=True)
                rid = H.nuevo_id("R")
                while (carpeta / (rid + ".json")).exists():
                    rid = H.nuevo_id("R")
                for i in sorted(ids, key=lambda k: actuales[k]["creado"]):   # estable: a igual segundo, el orden confirmado
                    c = actuales[i]
                    c["ronda"] = rid
                    self._registrar(c, "enviado", por)
                    c["actualizado"] = iso()
                    cb_canal.escribir_json(self._ruta_c(i), c)
                orden = sorted(ids, key=lambda k: actuales[k]["creado"])   # estable: a igual segundo, el orden confirmado
                ronda = {"version": 1, "id": rid, "enviada": iso(), "comentarios": orden}
                _escribir_exclusivo(carpeta / (rid + ".json"), ronda)
        except cb_canal.Fallo as e:
            raise Rechazo(409, e.mensaje)
        return ronda

    # ---- 6. retiradas (contrato §4, `retirada`) -------------------------------------------------------
    def retiradas(self) -> list:
        """Pantallas retiradas con su última copia y sus comentarios (zona «Retiradas»)."""
        coment = self.todos_los_comentarios()
        out = []
        for pid, p in self.todas_las_pantallas().items():
            r = p.get("retirada")
            if not r:
                continue
            propios = sorted((c for c in coment if c.get("ancla", {}).get("pantalla") == pid),
                             key=lambda c: c["creado"])
            copia = r.get("copia")
            if not (copia and (self.cb / copia).is_file()):
                copia = None
                for c in reversed(propios):                       # la última que existe en disco
                    cp = c["contexto"].get("copia")
                    if cp and (self.cb / cp).is_file():
                        copia = cp
                        break
            out.append({"id": pid, "nombre": p.get("nombre", pid), "retirada": r, "copia": copia,
                        "comentarios": [c["id"] for c in propios]})
        return out

    # ---- 7. archivos de copia (solo lectura) ------------------------------------------------------------
    def archivo_copia(self, nombre: str):
        """Ruta de `copias/CB-NNNN.html` o `copias/recursos/<hash>.<ext>`, o None. Solo esas dos formas."""
        if H.ARCHIVO_CB.match(nombre[:-5] + ".json") and nombre.endswith(".html"):
            ruta = self.cb / "copias" / nombre
        elif nombre.startswith("recursos/") and HASH_EXT_RE.match(nombre[len("recursos/"):]):
            ruta = self.cb / "copias" / nombre
        else:
            return None
        return ruta if ruta.is_file() else None


# ============================================================================================================
# Rutas HTTP: se agregan a las tablas de `cb.py` (interfaz.md §3)
# ============================================================================================================

def _servicio(h) -> Comentarios:
    v = h.visor
    s = getattr(v, "_comentarios", None)
    if s is None:
        rama = (getattr(v, "perfil", None) or {}).get("rama")
        def detalle_carril(ident):
            cs = getattr(v, "carriles", None)
            if not cs:
                return None
            for k in cs.lista(detalle=True):
                if k["id"] == ident:
                    return {p["id"]: p for p in k.get("pantallas_detalle", [])}
            return None
        hogar = getattr(v.ctx, "hogar", None)

        def origen_fn(oid):
            o = H.cargar_origenes(hogar).get(oid) if hogar is not None else None
            if o is None or o.repo is None or o.estado != "listo":
                return None
            return o.repo, (H.rama_actual(o.repo) if oid == "contexto" else o.rama), (lambda: v.commit_de(oid))
        s = v._comentarios = Comentarios(v.ctx.dir, v.ctx.repo, v.ctx.perfil, rama, v.commit_actual, v.emitir,
                                         detalle_carril, hogar, origen_fn)
    return s


def _cuerpo(h, limite=1_000_000):
    n = int(h.headers.get("Content-Length") or 0)
    if n > limite:
        raise Rechazo(400, "cuerpo demasiado grande")
    try:
        return json.loads(h.rfile.read(n) or b"null")
    except ValueError:
        raise Rechazo(400, "el cuerpo no es JSON válido")


def _ejecutar(h, fn):
    try:
        h.json(200, fn())
    except Rechazo as e:
        h.json(e.codigo, {"error": e.mensaje})
    except cb_canal.Fallo as e:
        h.json({3: 409, 4: 404}.get(e.codigo, 500), {"error": e.mensaje})


def _post_comentarios(h, m):
    _ejecutar(h, lambda: _servicio(h).crear(_cuerpo(h)))


def _post_copia(h, m):
    _ejecutar(h, lambda: _servicio(h).guardar_copia(m.group(1), _cuerpo(h, LIMITE_COPIA)))


def _post_accion(h, m):
    _ejecutar(h, lambda: _servicio(h).accion(m.group(1), _cuerpo(h)))


def _post_vigencia(h, m):
    _ejecutar(h, lambda: _servicio(h).vigencia(m.group(1), _cuerpo(h)))


def _post_vigencia_retiradas(h, m):
    _ejecutar(h, lambda: {"cambiados": _servicio(h).revisar_retiradas()})


def _post_rondas(h, m):
    _ejecutar(h, lambda: _servicio(h).enviar_ronda(_cuerpo(h)))


def _get_retiradas(h, m):
    _ejecutar(h, lambda: {"retiradas": _servicio(h).retiradas()})


def _get_copia(h, m):
    """Sirve una copia desde el disco para abrirla en otra pestaña. `sandbox allow-scripts` la deja sin el origen del
    lienzo: ni su script de desplazamiento ni nada de lo copiado puede llamar a la interfaz de datos."""
    nombre = m.group(1)
    ruta = _servicio(h).archivo_copia(nombre)
    if ruta is None:
        return h.json(404, {"error": "no existe"})
    cuerpo = ruta.read_bytes()
    h.send_response(200)
    if nombre.endswith(".html"):
        h.send_header("Content-Type", "text/html; charset=utf-8")
        h.send_header("Content-Security-Policy", "sandbox allow-scripts")
    else:
        import mimetypes
        h.send_header("Content-Type", mimetypes.guess_type(nombre)[0] or "application/octet-stream")
        h.send_header("Access-Control-Allow-Origin", "*")         # las fuentes de la copia piden CORS (origen opaco)
    h.send_header("Content-Length", str(len(cuerpo)))
    h.send_header("Cache-Control", "no-store")
    h.send_header("X-Content-Type-Options", "nosniff")
    h.end_headers()
    if h.command != "HEAD":
        h.wfile.write(cuerpo)


def registrar(rutas_get: list, rutas_post: list) -> None:
    """Agrega las rutas de esta pieza a las tablas de `cb.py` (`RUTAS_GET`, `RUTAS_POST`)."""
    c = r"(CB-(?:\d{4,}|[0-9a-hjkmnp-tv-z]{4}-[0-9a-hjkmnp-tv-z]{4}))"
    rutas_post.extend([
        (re.compile(r"^/api/comentarios$"), _post_comentarios),
        (re.compile(r"^/api/comentarios/%s/copia$" % c), _post_copia),
        (re.compile(r"^/api/comentarios/%s/accion$" % c), _post_accion),
        (re.compile(r"^/api/comentarios/%s/vigencia$" % c), _post_vigencia),
        (re.compile(r"^/api/vigencia/retiradas$"), _post_vigencia_retiradas),
        (re.compile(r"^/api/rondas$"), _post_rondas),
    ])
    rutas_get.extend([
        (re.compile(r"^/api/retiradas$"), _get_retiradas),
        (re.compile(r"^/copias/(CB-(?:\d{4,}|[0-9a-hjkmnp-tv-z]{4}-[0-9a-hjkmnp-tv-z]{4})\.html|recursos/[0-9a-f]{16}\.[a-z0-9]{1,8})$"), _get_copia),
    ])
