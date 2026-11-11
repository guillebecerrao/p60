# -*- coding: utf-8 -*-
"""Pruebas del scroll en pareja (BL-037): lógica pura de visor/scrollpareja.js, con node.
    python3 skills/creative-board/scripts/tests/test_scroll_pareja.py
"""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

VISOR = Path(__file__).resolve().parent.parent / "visor"
NODE = shutil.which("node")
C = "[{id:'a',top:0,h:1000},{id:'b',top:1000,h:1000},{id:'b1',top:1000,h:200},{id:'sin',top:1500,h:0}]"


def js(expr):
    prog = "const D=require(%s);console.log(JSON.stringify(%s))" % (json.dumps(str(VISOR / "scrollpareja.js")), expr)
    r = subprocess.run([NODE, "-e", prog], capture_output=True, text=True, timeout=20)
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(NODE, "node no está instalado")
class ScrollPareja(unittest.TestCase):
    def test_ancla_el_mas_especifico(self):
        a = js("D.ancla(%s,1100,2000)" % C)
        self.assertEqual(a["id"], "b1")
        self.assertAlmostEqual(a["f"], 0.5)

    def test_ancla_del_contenedor_cuando_no_hay_hijo(self):
        self.assertEqual(js("D.ancla(%s,1500,2000)" % C)["id"], "b")

    def test_sin_ancla_cae_a_proporcion(self):
        a = js("D.ancla([],500,2000)")
        self.assertEqual((a["id"], a["p"]), (None, 0.25))
        self.assertEqual(js("D.destino({id:null,f:null,p:0.25},null,4000)"), 1000)

    def test_destino_por_contenido(self):
        self.assertEqual(js("D.destino({id:'b',f:0.5,p:0.1},{top:3000,h:600},9000)"), 3300)

    def test_destino_id_ausente_usa_proporcion_y_se_acota(self):
        self.assertEqual(js("D.destino({id:'x',f:0.5,p:0.5},null,800)"), 400)
        self.assertEqual(js("D.destino({id:'b',f:1,p:1},{top:3000,h:600},3200)"), 3200)
        self.assertIsNone(js("D.destino(null,null,10)"))

    def test_mensaje_invalido(self):
        self.assertFalse(js("D.valido({id:'a',f:'x',p:0.2})"))
        self.assertFalse(js("D.valido(null)"))
        self.assertTrue(js("D.valido({id:null,f:null,p:0.2})"))

    def test_hermana(self):
        F = "[{key:1,p:{id:'h'},t:'escritorio',carril:null},{key:2,p:{id:'h'},t:'movil',carril:null}," \
            "{key:3,p:{id:'h'},t:'movil',carril:{id:'x',rol:'rama'}},{key:4,p:{id:'z'},t:'movil',carril:null}]"
        self.assertEqual(js("(f=>D.hermana(f,f[0]).key)(%s)" % F), 2)
        self.assertEqual(js("(f=>D.hermana(f,f[2]))(%s)" % F), None)


if __name__ == "__main__":
    unittest.main()
