# -*- coding: utf-8 -*-
"""Pruebas de la numeración corta de comentarios (BL-035): lógica pura de visor/numeracion.js, con node.
    python3 skills/creative-board/scripts/tests/test_numeracion.py
"""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

VISOR = Path(__file__).resolve().parent.parent / "visor"
NODE = shutil.which("node")


def js(expr):
    prog = "const D=require(%s);console.log(JSON.stringify(%s))" % (json.dumps(str(VISOR / "numeracion.js")), expr)
    r = subprocess.run([NODE, "-e", prog], capture_output=True, text=True, timeout=20)
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(NODE, "node no está instalado")
class Numeracion(unittest.TestCase):
    def test_por_fecha_de_creacion(self):
        m = js("D.numerar([{id:'CB-b',creado:'2026-11-02T10:00:00Z'},{id:'CB-a',creado:'2026-11-03T10:00:00Z'},{id:'CB-c',creado:'2026-11-01T10:00:00Z'}])")
        self.assertEqual(m, {"CB-c": 1, "CB-b": 2, "CB-a": 3})

    def test_desempate_estable_por_id(self):
        a = js("D.numerar([{id:'CB-z',creado:'t'},{id:'CB-a',creado:'t'}])")
        b = js("D.numerar([{id:'CB-a',creado:'t'},{id:'CB-z',creado:'t'}])")
        self.assertEqual(a, {"CB-a": 1, "CB-z": 2})
        self.assertEqual(a, b)

    def test_vacio_y_sin_fecha(self):
        self.assertEqual(js("D.numerar([])"), {})
        self.assertEqual(js("D.numerar(null)"), {})
        self.assertEqual(js("D.numerar([{id:'CB-1'}])"), {"CB-1": 1})


if __name__ == "__main__":
    unittest.main()
