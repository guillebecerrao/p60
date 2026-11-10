#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lista las rutas de la maqueta, una por línea: cada carpeta con un `index.html` es una ruta.

Es el comando «Listar rutas» del perfil del ejemplo (`python3 rutas.py`, ejecutado en la carpeta de la app).
Solo biblioteca estándar.
"""
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))


def rutas(raiz=AQUI):
    salida = []
    for carpeta, subcarpetas, archivos in os.walk(raiz):
        subcarpetas[:] = sorted(d for d in subcarpetas if not d.startswith((".", "_")))
        if "index.html" in archivos:
            rel = os.path.relpath(carpeta, raiz).replace(os.sep, "/")
            salida.append("/" if rel == "." else "/%s/" % rel)
    return sorted(salida)


if __name__ == "__main__":
    sys.stdout.write("".join(r + "\n" for r in rutas()))
