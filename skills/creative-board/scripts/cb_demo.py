#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Creative Board: producto de ejemplo con guía.

    python3 cb_demo.py [--destino CARPETA] [--puerto N] [--sin-navegador] [--sin-abrir]

Arma, en una carpeta temporal nueva, un producto de ejemplo completo y abre su tablero:

  - «Plato Listo», una app de maqueta para pedir comida (`demo/app/`), en su propio repo de git;
  - su tablero ya armado (`demo/tablero/`): tres flujos, casos de borde, conexiones y comentarios en cada estado;
  - un carril con trabajo por revisar: la rama `feat/ingredientes` en un worktree, con una pantalla cambiada y una
    nueva (`demo/carril/`);
  - la guía «Empieza aquí» (`demo/guia/`), ocho láminas dentro del mismo lienzo.

Solo biblioteca estándar, Python 3.9 o superior. Nunca escribe en un repo de la persona: trabaja en una carpeta
nueva y se niega si `--destino` cae dentro de un repo de git. Los commits del ejemplo usan un autor fijo y no leen
la configuración de git de la máquina.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

AQUI = Path(__file__).resolve().parent
DEMO = AQUI.parent / "demo"
CB = AQUI / "cb.py"

NOMBRE_REPO = "plato-listo"
RAMA_CARRIL = "feat/ingredientes"
AUTOR = ["-c", "user.name=Ejemplo de Creative Board", "-c", "user.email=ejemplo@example.invalid",
         "-c", "commit.gpgsign=false", "-c", "init.defaultBranch=main"]
LEEME = """# Plato Listo · producto de ejemplo de Creative Board

Esta carpeta la armó `cb_demo.py` para mostrar cómo se trabaja con Creative Board. Es desechable: se puede borrar
cuando el tablero esté cerrado. No es un producto real ni el repo de nadie.

- `app/`: la maqueta de la app (HTML estático).
- `guia/`: las láminas «Empieza aquí» que se ven en el tablero.
- `p60/creative-board/`: el tablero (mapa, pantallas, comentarios).
- `backlog/`: el perfil que le dice al tablero cómo levantar la app.
"""


class ErrorDemo(Exception):
    def __init__(self, codigo, mensaje):
        super().__init__(mensaje)
        self.codigo, self.mensaje = codigo, mensaje


def _git(repo, *args):
    """git sobre el repo del ejemplo, con autor fijo y sin la configuración de la máquina."""
    env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull, GIT_TERMINAL_PROMPT="0")
    for clave in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        env.pop(clave, None)
    try:
        r = subprocess.run(["git"] + AUTOR + ["-C", str(repo)] + list(args), capture_output=True, text=True, env=env,
                           timeout=60)
    except (OSError, subprocess.SubprocessError) as e:
        raise ErrorDemo(70, "no se pudo ejecutar git: %s" % e)
    if r.returncode != 0:
        raise ErrorDemo(70, "git %s falló: %s" % (" ".join(args[:2]), (r.stderr or r.stdout).strip()[-400:]))
    return r.stdout.strip()


def _dentro_de_un_repo(carpeta):
    """True si la carpeta (o el primer ancestro que existe) está dentro de un repo de git."""
    p = Path(carpeta).resolve()
    while not p.exists() and p != p.parent:
        p = p.parent
    try:
        r = subprocess.run(["git", "-C", str(p), "rev-parse", "--show-toplevel"], capture_output=True, text=True,
                           timeout=20)
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0


def _json(ruta, datos):
    Path(ruta).write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def armar(destino=None):
    """Arma el ejemplo en `destino` (una carpeta nueva; sin ella, una temporal) y no abre nada.

    Devuelve `{raiz, repo, carril, hogar, rama_carril, commit_base, commit_carril}` con rutas absolutas."""
    if not (DEMO / "app").is_dir() or not (DEMO / "tablero" / "mapa.json").is_file():
        raise ErrorDemo(4, "no está el ejemplo en %s" % DEMO)
    if destino is None:
        raiz = Path(tempfile.mkdtemp(prefix="creative-board-ejemplo-"))
    else:
        raiz = Path(destino).expanduser()
        if raiz.exists() and (not raiz.is_dir() or any(raiz.iterdir())):
            raise ErrorDemo(2, "%s ya existe y no está vacía: el ejemplo se arma en una carpeta nueva" % raiz)
    if _dentro_de_un_repo(raiz):
        raise ErrorDemo(2, "%s está dentro de un repo de git: el ejemplo no se arma dentro de un repo" % raiz)
    raiz.mkdir(parents=True, exist_ok=True)
    raiz = raiz.resolve()
    repo, carril = raiz / NOMBRE_REPO, raiz / (NOMBRE_REPO + "-ingredientes")
    hogar = repo / "p60" / "creative-board"
    ignorar = shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store")

    # 1. El producto en su rama principal: la app, la guía, el perfil y el tablero, todavía sin comentarios.
    repo.mkdir()
    for nombre in ("app", "guia", "backlog"):
        shutil.copytree(DEMO / nombre, repo / nombre, ignore=ignorar)
    shutil.copytree(DEMO / "tablero", hogar, ignore=shutil.ignore_patterns("comentarios", "rondas", "__pycache__", ".DS_Store"))
    (hogar / ".gitignore").write_text(".local/\ncopias/\n", encoding="utf-8")
    (repo / "LEEME.md").write_text(LEEME, encoding="utf-8")
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "Plato Listo: maqueta, guía y tablero de ejemplo")
    commit_base = _git(repo, "rev-parse", "HEAD")

    # 2. El carril: una rama en su propio worktree, con una pantalla cambiada y una nueva.
    _git(repo, "worktree", "add", "-q", "-b", RAMA_CARRIL, str(carril), "main")
    shutil.copytree(DEMO / "carril", carril, dirs_exist_ok=True, ignore=ignorar)
    _git(carril, "add", "-A")
    _git(carril, "commit", "-q", "-m", "Ingredientes y alérgenos en el detalle del plato (BL-012)")
    commit_carril = _git(carril, "rev-parse", "HEAD")

    # 3. De vuelta en la principal: el mapa anota contra qué commit quedó al día, y entran los comentarios, que
    #    citan los commits recién creados.
    ahora = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    mapa = json.loads((hogar / "mapa.json").read_text(encoding="utf-8"))
    mapa["sincronizado_origenes"] = {"web": {"commit": commit_base, "fecha": ahora},
                                     "contexto": {"commit": commit_base, "fecha": ahora}}
    _json(hogar / "mapa.json", mapa)
    for carpeta in ("comentarios", "rondas"):
        origen = DEMO / "tablero" / carpeta
        if not origen.is_dir():
            continue
        (hogar / carpeta).mkdir(exist_ok=True)
        for archivo in sorted(origen.glob("*.json")):
            texto = archivo.read_text(encoding="utf-8")
            texto = texto.replace("{commit_base}", commit_base).replace("{commit_carril}", commit_carril)
            (hogar / carpeta / archivo.name).write_text(texto, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "Tablero: mapa al día y comentarios de ejemplo")
    return {"raiz": str(raiz), "repo": str(repo), "carril": str(carril), "hogar": str(hogar),
            "rama_carril": RAMA_CARRIL, "commit_base": commit_base, "commit_carril": commit_carril}


def abrir(repo, puerto=None, sin_navegador=False):
    """Abre el tablero del ejemplo con `cb.py abrir`. Devuelve `{url, puerto, pid, reutilizado}`."""
    cmd = [sys.executable, str(CB), "--json", "abrir"]
    if puerto:
        cmd += ["--puerto", str(puerto)]
    if sin_navegador:
        cmd.append("--sin-navegador")
    r = subprocess.run(cmd, cwd=str(repo), capture_output=True, text=True)
    if r.returncode != 0:
        raise ErrorDemo(r.returncode, "no se pudo abrir el tablero: %s" % (r.stderr or r.stdout).strip()[-400:])
    return json.loads(r.stdout.strip().splitlines()[-1])


def ejecutar(args):
    try:
        ejemplo = armar(args.destino)
        print("ejemplo armado en %s" % ejemplo["raiz"])
        if args.sin_abrir:
            print("para abrirlo: cd \"%s\" && python3 \"%s\" abrir" % (ejemplo["repo"], CB))
            return 0
        info = abrir(ejemplo["repo"], args.puerto, args.sin_navegador)
    except ErrorDemo as e:
        print("cb: %s" % e.mensaje, file=sys.stderr)
        return e.codigo
    print("tablero %s" % info["url"])
    print("empieza por la franja «Empieza aquí», arriba a la izquierda: son ocho láminas, de izquierda a derecha")
    print("para cerrarlo: python3 \"%s\" --repo \"%s\" cerrar" % (CB, ejemplo["repo"]))
    print("después puedes borrar la carpeta %s" % ejemplo["raiz"])
    return 0


def _opciones(p):
    p.add_argument("--destino", help="carpeta nueva donde armar el ejemplo (por defecto, una temporal)")
    p.add_argument("--puerto", type=int, help="puerto del tablero (por defecto, el de `cb.py abrir`)")
    p.add_argument("--sin-navegador", action="store_true", help="no abre el navegador del sistema")
    p.add_argument("--sin-abrir", action="store_true", help="solo arma la carpeta; no levanta el tablero")


def registrar(sub):
    """Agrega el comando `demo` a un analizador de argumentos (el de `cb.py`), como hace el canal."""
    p = sub.add_parser("demo", help="arma un producto de ejemplo con guía en una carpeta temporal y abre su tablero")
    _opciones(p)
    p.set_defaults(func=ejecutar)


def main(argv=None):
    p = argparse.ArgumentParser(prog="cb_demo.py", description="Creative Board: producto de ejemplo con guía.")
    _opciones(p)
    try:
        args = p.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    return ejecutar(args)


if __name__ == "__main__":
    sys.exit(main())
