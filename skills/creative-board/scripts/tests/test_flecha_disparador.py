# -*- coding: utf-8 -*-
"""Pruebas de la flecha que nace del elemento que la dispara (BL-029): lógica pura de visor/disparador.js, con node.
    python3 skills/creative-board/scripts/tests/test_flecha_disparador.py
"""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

VISOR = Path(__file__).resolve().parent.parent / "visor"
NODE = shutil.which("node")


def js(expr):
    prog = "const D=require(%s);console.log(JSON.stringify(%s))" % (json.dumps(str(VISOR / "disparador.js")), expr)
    r = subprocess.run([NODE, "-e", prog], capture_output=True, text=True, timeout=20)
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(NODE, "node no está instalado")
class Disparador(unittest.TestCase):
    TARJETA = "{x:1000,y:200,w:390,h:800}"

    def test_salida_en_mundo_y_anillo(self):
        r = js("D.salida(%s,{x:20,y:100,w:100,h:40})" % self.TARJETA)
        self.assertEqual((r["x"], r["y"]), (1070, 320))
        self.assertEqual(r["anillo"], {"x": 1020, "y": 300, "w": 100, "h": 40})

    def test_sigue_a_la_tarjeta_al_moverla(self):        # misma caja, otra posición de la tarjeta
        r = js("D.salida({x:50,y:10,w:390,h:800},{x:20,y:100,w:100,h:40})")
        self.assertEqual((r["x"], r["y"]), (120, 130))

    def test_sin_caja_o_fuera_de_la_ventana(self):
        self.assertIsNone(js("D.salida(%s,null)" % self.TARJETA))
        self.assertIsNone(js("D.salida(%s,{x:20,y:900,w:100,h:40})" % self.TARJETA))   # bajo la ventana
        self.assertIsNone(js("D.salida(%s,{x:20,y:-80,w:100,h:40})" % self.TARJETA))
        self.assertIsNone(js("D.salida(%s,{x:20,y:10,w:0,h:0})" % self.TARJETA))

    def test_anillo_se_recorta_a_la_tarjeta(self):
        r = js("D.salida(%s,{x:300,y:100,w:150,h:40})" % self.TARJETA)
        self.assertEqual(r["anillo"]["w"], 90)

    def test_describir_cuatro_casos(self):
        con = "{id:'c1',desde:{selector:'#ok',texto:'Pedir la serie'}}"
        caja = "{x:20,y:100,w:100,h:40}"
        elemento = js("D.describir(%s,%s,true,%s)" % (con, caja, self.TARJETA))
        self.assertEqual((elemento["modo"], elemento["texto"], elemento["aviso"]), ("elemento", "Pedir la serie", False))
        perdida = js("D.describir(%s,null,true,%s)" % (con, self.TARJETA))
        self.assertEqual((perdida["modo"], perdida["aviso"]), ("perdida", True))
        self.assertIn("pudo cambiar", perdida["ayuda"])
        sin_medir = js("D.describir(%s,null,false,%s)" % (con, self.TARJETA))
        self.assertEqual((sin_medir["modo"], sin_medir["aviso"]), ("borde", False))
        auto = js("D.describir({id:'c2',desde:null},null,true,%s)" % self.TARJETA)
        self.assertEqual((auto["modo"], auto["texto"], auto["aviso"]), ("automatica", "automática", False))

    def test_camino_por_abajo_sale_derecho_hacia_abajo(self):
        pts = "[{x:1195,y:1000},{x:1195,y:1100},{x:2000,y:1100}]"
        r = js("D.conSalida(%s,{x:1070,y:320},%s)" % (pts, self.TARJETA))
        self.assertEqual(r[0], {"x": 1070, "y": 320})
        self.assertEqual(r[1], {"x": 1070, "y": 1000})        # borde inferior, bajo el elemento
        self.assertEqual(r[2:], [{"x": 1070, "y": 1100}, {"x": 2000, "y": 1100}])   # sin volver hacia atrás
        self.assertEqual(js("D.conSalida(%s,null,%s)" % (pts, self.TARJETA)), json.loads(pts.replace("x:", '"x":').replace("y:", '"y":')))

    def test_camino_por_el_costado_sale_a_la_altura_del_elemento(self):
        # la ruta de siempre sale por el borde derecho a y=600, va a un pasillo x=1500 y sube al destino
        pts = "[{x:1390,y:600},{x:1500,y:600},{x:1500,y:250},{x:1700,y:250}]"
        r = js("D.conSalida(%s,{x:1200,y:800},%s)" % (pts, self.TARJETA))
        self.assertEqual(r, [{"x": 1200, "y": 800}, {"x": 1390, "y": 800}, {"x": 1500, "y": 800},
                             {"x": 1500, "y": 250}, {"x": 1700, "y": 250}])
        ys = [p["y"] for p in r[:3]]
        self.assertTrue(all(y == 800 for y in ys))           # no baja al borde inferior de la tarjeta

    def test_selectores_distintos(self):
        p = "{conexiones:[{desde:{selector:'#a'}},{desde:null},{desde:{selector:'#a'}},{desde:{selector:'.b'}}]}"
        self.assertEqual(js("D.selectoresDe(%s)" % p), ["#a", ".b"])
        self.assertEqual(js("D.selectoresDe(null)"), [])


if __name__ == "__main__":
    unittest.main()
