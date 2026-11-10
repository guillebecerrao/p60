# -*- coding: utf-8 -*-
"""Producto de ejemplo (`cb_demo.py`): se arma en una carpeta temporal, sin abrir el visor, y el tablero que deja es
válido para `cb.py chequeo`. Sin rutas reales ni nombres de personas ni de productos."""
import argparse
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
import cb_demo  # noqa: E402

CB = AQUI.parent / "cb.py"


def cb(repo, *args):
    r = subprocess.run([sys.executable, str(CB), "--json"] + list(args), cwd=str(repo), capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


class TestDemo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.ej = cb_demo.armar(Path(cls.tmp.name) / "ejemplo")
        cls.repo, cls.hogar = Path(cls.ej["repo"]), Path(cls.ej["hogar"])

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def git(self, *args, repo=None):
        r = subprocess.run(["git", "-C", str(repo or self.repo)] + list(args), capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def comentarios(self):
        return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((self.hogar / "comentarios").glob("*.json"))]

    def test_el_chequeo_no_encuentra_nada(self):
        codigo, salida, error = cb(self.repo, "chequeo")
        self.assertEqual(codigo, 0, salida + error)
        datos = json.loads(salida)
        self.assertEqual(datos["hallazgos"], [])
        self.assertEqual(datos["rutas"], 7)
        self.assertEqual(datos["pantallas"], 21)

    def test_el_chequeo_del_worktree_del_carril_tampoco(self):
        codigo, salida, error = cb(self.repo, "chequeo", "--worktree", self.ej["carril"])
        self.assertEqual(codigo, 0, salida + error)
        self.assertEqual(json.loads(salida)["rutas"], 8)            # la rama agrega /ingredientes/

    def test_el_hogar_es_uno_y_sus_origenes_estan_listos(self):
        codigo, salida, error = cb(self.repo, "hogar")
        self.assertEqual(codigo, 0, error)
        datos = json.loads(salida)
        self.assertEqual(datos["modo"], "contexto")
        self.assertEqual(Path(datos["hogar"]).resolve(), self.hogar.resolve())
        self.assertEqual({o["id"]: o["estado"] for o in datos["origenes"]}, {"web": "listo", "contexto": "listo"})
        self.assertEqual(datos["tablero"]["sucio"], 0)              # todo quedó commiteado

    def test_el_repo_del_ejemplo_tiene_su_rama_y_su_worktree(self):
        self.assertEqual(self.git("branch", "--show-current"), "main")
        self.assertEqual(self.git("branch", "--show-current", repo=self.ej["carril"]), cb_demo.RAMA_CARRIL)
        self.assertEqual(self.git("status", "--porcelain"), "")
        autores = set(self.git("log", "--all", "--format=%ae").splitlines())
        self.assertEqual(autores, {"ejemplo@example.invalid"})     # no usa la configuración de git de la máquina

    def test_el_carril_trae_una_pantalla_cambiada_y_una_nueva(self):
        import cb as modulo
        import cb_carriles
        cb_carriles.CB = modulo
        hogar = modulo.H.resolver_hogar(cwd=self.repo)
        origen = modulo.H.cargar_origenes(hogar)["web"]
        carriles = cb_carriles.derivar_carriles(origen.repo, origen.backlog)
        self.assertEqual([(c["id"], c["rama"]) for c in carriles], [("BL-012", cb_demo.RAMA_CARRIL)])
        res = cb_carriles.calcular_pantallas(origen.repo, hogar.dir, carriles[0]["worktree"], "main", origen.datos,
                                             origen="web", hogar=hogar)
        self.assertEqual(res["agrega"], ["ingredientes"])
        self.assertEqual(res["cambia"], ["plato"])

    def test_hay_un_comentario_en_cada_estado_y_uno_sobre_el_carril(self):
        cs = self.comentarios()
        self.assertEqual(sorted(c["estado"] for c in cs), ["borrador", "en-trabajo", "enviado", "enviado", "resuelto", "verificado"])
        borrador = next(c for c in cs if c["estado"] == "borrador")
        self.assertEqual(borrador["camino"], "ronda")
        resuelto = next(c for c in cs if c["estado"] == "resuelto")
        self.assertIn("?", resuelto["hilo"][-1]["texto"])           # el agente deja una pregunta
        del_carril = [c for c in cs if c["contexto"]["carril"]]
        self.assertEqual([(c["contexto"]["carril"], c["contexto"]["rama"]) for c in del_carril], [("BL-012", cb_demo.RAMA_CARRIL)])
        self.assertEqual(del_carril[0]["contexto"]["commit"], self.ej["commit_carril"])
        for c in cs:                                                # los commits citados existen en el repo del ejemplo
            for h in [c["contexto"]["commit"], c["vigencia"]["commit"]] + [x["commit"] for x in c["hilo"] if x.get("commit")]:
                self.assertEqual(self.git("cat-file", "-t", h), "commit")

    def test_las_anclas_nombran_elementos_que_estan_en_la_maqueta(self):
        pantallas = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (self.hogar / "pantallas").glob("*.json")}
        for c in self.comentarios():
            a = c["ancla"]
            if a["tipo"] != "elemento":
                continue
            raiz = Path(self.ej["carril"]) if c["contexto"]["carril"] else self.repo
            pagina = (raiz / pantallas[a["pantalla"]]["archivos"][0]).read_text(encoding="utf-8")
            self.assertIn('id="%s"' % a["selector"].split(" ")[0].lstrip("#"), pagina, c["id"])
            for palabra in a["texto"].split()[:3]:
                self.assertIn(palabra, pagina, c["id"])

    def test_la_guia_es_el_primer_flujo_y_sus_laminas_existen(self):
        mapa = json.loads((self.hogar / "mapa.json").read_text(encoding="utf-8"))
        self.assertEqual(mapa["flujos"][0]["id"], "empieza-aqui")
        self.assertEqual(len(mapa["flujos"][0]["orden"]), 8)
        self.assertEqual(sorted(mapa["sincronizado_origenes"]), ["contexto", "web"])
        for pid in mapa["flujos"][0]["orden"]:
            p = json.loads((self.hogar / "pantallas" / (pid + ".json")).read_text(encoding="utf-8"))
            self.assertEqual(p["origen"]["tipo"], "prototipo")
            self.assertTrue((self.repo / p["origen"]["valor"]).is_file(), pid)

    def test_las_conexiones_son_de_los_tres_tipos(self):
        tipos = set()
        for p in (self.hogar / "pantallas").glob("*.json"):
            tipos.update(c["tipo"] for c in json.loads(p.read_text(encoding="utf-8"))["conexiones"])
        self.assertEqual(tipos, {"navegacion", "cambio-estado", "error"})

    def test_listar_rutas_imprime_las_de_la_maqueta(self):
        r = subprocess.run([sys.executable, "rutas.py"], cwd=str(self.repo / "app"), capture_output=True, text=True)
        self.assertEqual(r.stdout.split(), ["/", "/carrito/", "/confirmado/", "/menu/", "/pago/", "/plato/", "/seguimiento/"])

    def test_no_arma_dentro_de_un_repo_ni_sobre_una_carpeta_con_contenido(self):
        with self.assertRaises(cb_demo.ErrorDemo) as e:
            cb_demo.armar(self.repo / "dentro")                     # dentro del repo del propio ejemplo
        self.assertEqual(e.exception.codigo, 2)
        self.assertFalse((self.repo / "dentro").exists())
        with self.assertRaises(cb_demo.ErrorDemo) as e:
            cb_demo.armar(self.ej["raiz"])                          # ya tiene contenido
        self.assertEqual(e.exception.codigo, 2)

    def test_sin_abrir_no_levanta_nada(self):
        with tempfile.TemporaryDirectory() as t:
            destino = Path(t) / "otro"
            r = subprocess.run([sys.executable, str(AQUI.parent / "cb_demo.py"), "--destino", str(destino), "--sin-abrir"],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("ejemplo armado en", r.stdout)
            self.assertFalse((destino / "plato-listo" / "p60" / "creative-board" / ".local").exists())

    def test_registrar_agrega_el_comando_demo(self):
        p = argparse.ArgumentParser()
        cb_demo.registrar(p.add_subparsers())
        args = p.parse_args(["demo", "--sin-abrir", "--puerto", "4900"])
        self.assertIs(args.func, cb_demo.ejecutar)
        self.assertTrue(args.sin_abrir)
        self.assertEqual(args.puerto, 4900)


if __name__ == "__main__":
    unittest.main()
