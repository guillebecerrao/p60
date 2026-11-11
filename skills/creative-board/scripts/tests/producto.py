# -*- coding: utf-8 -*-
"""Ayudante de las pruebas: un producto de ejemplo con un repo de contexto y dos repos de código, en una carpeta
temporal. Sin rutas reales ni nombres de personas ni de productos."""
import copy
import json
import os
import subprocess
from pathlib import Path

PERFIL = """---
proyecto: %(nombre)s
contexto: %(contexto)s
---

# Perfil

## Repo y verificación

- **Rama principal:** `main`

## Creative Board

- **Activado:** sí
- **Origen:** `%(origen)s`
- **Levantar la app:** `python3 -m http.server {puerto} --bind 127.0.0.1`
- **Listar rutas:** `cat rutas.txt`
%(extra)s
## Estrategia

- **Fuente:** x
"""

PANTALLA = {
    "version": 1, "id": "x", "nombre": "X", "origen": {"tipo": "ruta", "valor": "/"},
    "estado": {"nombre": "normal", "reproducible": True, "pasos": []}, "tamanos": ["movil"], "item": None,
    "conexiones": [], "retirada": None,
}

COMENTARIO = {
    "version": 1, "id": "CB-aaaa-bbbb", "texto": "Texto del comentario.", "autor": "Ana",
    "creado": "2026-11-11T14:03:22Z", "actualizado": "2026-11-11T14:03:22Z", "camino": "ahora", "estado": "enviado",
    "ancla": {"tipo": "pantalla", "pantalla": "x", "tamano": "movil"},
    "contexto": {"url": "/", "rama": "main", "commit": "a" * 40, "sucio": False, "carril": None, "vista": None,
                 "copia": None},
    "vigencia": {"marca": "vigente", "revisado": "2026-11-11T14:03:22Z", "commit": "a" * 40},
    "tomado": None, "ronda": None, "item": None, "hilo": [],
    "historial": [{"estado": "enviado", "fecha": "2026-11-11T14:03:22Z", "rol": "builder", "por": "Ana"}],
}

MAPA = {"version": 1, "producto": "Agenda", "sincronizado": None,
        "tamanos": {"movil": {"ancho": 390, "alto": 844}, "escritorio": {"ancho": 1440, "alto": 900}}, "flujos": []}


def escribir(ruta, datos):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def git(repo, *a):
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com", GIT_COMMITTER_NAME="t",
               GIT_COMMITTER_EMAIL="t@example.com", GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null")
    r = subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def repo_git(ruta):
    Path(ruta).mkdir(parents=True, exist_ok=True)
    git(ruta, "init", "-q", "-b", "main")
    (Path(ruta) / "LEEME.md").write_text("x\n", encoding="utf-8")
    git(ruta, "add", "-A")
    git(ruta, "commit", "-q", "-m", "inicio")
    return Path(ruta).resolve()


class Producto:
    """`contexto/` con su hogar en `p60/creative-board/`, y `web/` y `panel/` como repos de código."""

    def __init__(self, raiz):
        self.raiz = Path(raiz).resolve()
        self.ctx = self.raiz / "agenda-contexto"
        self.web = self.raiz / "agenda-web"
        self.panel = self.raiz / "agenda-panel"
        for r in (self.ctx, self.web, self.panel):
            repo_git(r)
        for r in (self.web, self.panel):
            (r / "rutas.txt").write_text("/\n/reservar/\n", encoding="utf-8")
            git(r, "add", "-A")
            git(r, "commit", "-q", "-m", "rutas")
        self.hogar = self.ctx / "p60" / "creative-board"
        for d in ("pantallas", "comentarios", "rondas", ".local"):
            (self.hogar / d).mkdir(parents=True)
        escribir(self.hogar / "origenes.json", {"version": 1, "origenes": [
            {"id": "web", "nombre": "Sitio", "tipo": "app", "repo": "../agenda-web"},
            {"id": "panel", "nombre": "Panel", "tipo": "app", "repo": "../agenda-panel"}]})
        escribir(self.hogar / "mapa.json", copy.deepcopy(MAPA))
        for repo, ident in ((self.web, "web"), (self.panel, "panel")):
            self.perfil(repo, ident, "../agenda-contexto")

    def perfil(self, repo, origen, contexto, extra=""):
        (repo / "backlog").mkdir(exist_ok=True)
        (repo / "backlog" / "PERFIL.md").write_text(PERFIL % {"nombre": repo.name, "contexto": contexto,
                                                              "origen": origen, "extra": extra}, encoding="utf-8")

    def pantalla(self, pid, origen=None, tipo="ruta", valor="/", **campos):
        p = copy.deepcopy(PANTALLA)
        p.update(id=pid, nombre=pid)
        p["origen"] = {"tipo": tipo, "valor": valor}
        if origen:
            p["origen"]["de"] = origen
        p.update(campos)
        escribir(self.hogar / "pantallas" / ("%s.json" % pid), p)
        return p

    def comentario(self, cid, pantalla="x", **campos):
        c = copy.deepcopy(COMENTARIO)
        c.update(id=cid)
        c["ancla"]["pantalla"] = pantalla
        c.update(campos)
        escribir(self.hogar / "comentarios" / ("%s.json" % cid), c)
        return c

    def leer(self, cid):
        return json.loads((self.hogar / "comentarios" / ("%s.json" % cid)).read_text(encoding="utf-8"))
