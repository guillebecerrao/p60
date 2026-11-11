# -*- coding: utf-8 -*-
"""Pruebas del visor con varios orígenes: estado del lienzo, carriles por origen y posiciones.
    python3 skills/creative-board/scripts/tests/test_visor.py
"""
import argparse
import http.client
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
sys.path.insert(0, str(AQUI))
import cb  # noqa: E402
import cb_carriles  # noqa: E402
import cb_hogar as H  # noqa: E402
from producto import Producto, git, escribir, MAPA  # noqa: E402

PUERTO = 4850


def esperar(cond, t=20):
    fin = time.time() + t
    while time.time() < fin:
        if cond():
            return True
        time.sleep(0.2)
    return False


class Base(unittest.TestCase):
    def setUp(self):
        self._cwd = os.getcwd()
        self._tmp = tempfile.TemporaryDirectory()
        self.p = Producto(self._tmp.name)
        self.p.pantalla("inicio", "web", valor="/")
        self.p.pantalla("panel-inicio", "panel", valor="/")
        self.visor = None

    def tearDown(self):
        if self.visor is not None:
            self.visor.parar()
            time.sleep(0.5)
        os.chdir(self._cwd)
        self._tmp.cleanup()

    def crear_visor(self, cwd=None):
        os.chdir(cwd or self.p.ctx)
        ctx = cb.resolver_contexto(argparse.Namespace(dir=None, perfil=None, repo=None, origen=None))
        self.visor = cb.Visor(ctx, cb.leer_perfil(ctx.perfil))
        return self.visor

    def abrir(self):
        v = self.crear_visor()
        v.arrancar(PUERTO)
        return v

    def peticion(self, metodo, ruta, cuerpo=None, origen="auto"):
        c = http.client.HTTPConnection("127.0.0.1", self.visor.puerto, timeout=10)
        cab = {"Content-Type": "application/json"}
        if metodo == "POST" and origen == "auto":
            cab["Origin"] = "http://127.0.0.1:%d" % self.visor.puerto
        elif origen not in (None, "auto"):
            cab["Origin"] = origen
        c.request(metodo, ruta, body=json.dumps(cuerpo) if cuerpo is not None else None, headers=cab)
        r = c.getresponse()
        datos = r.read()
        c.close()
        return r.status, (json.loads(datos) if datos[:1] in (b"{", b"[") else datos)


class TestEstado(Base):
    def test_estado_con_dos_origenes(self):
        self.abrir()
        self.assertTrue(esperar(lambda: all(b.estado["estado"] == "vivo" for b in self.visor.bases.values())),
                        [b.estado for b in self.visor.bases.values()])
        est, e = self.peticion("GET", "/api/estado")
        self.assertEqual(est, 200)
        self.assertEqual([o["id"] for o in e["origenes"]], ["web", "panel", "contexto"])
        self.assertEqual(e["hogar"]["modo"], "contexto")
        self.assertEqual(e["tablero"]["rama"], "main")
        bases = e["carriles"]["bases"]
        self.assertEqual(sorted(bases), ["contexto", "panel", "web"])
        self.assertNotIn("base", e["carriles"], "`base` solo se escribe en modo de respaldo")
        self.assertEqual(bases["web"]["servidor"]["estado"], "vivo")
        self.assertNotEqual(bases["web"]["servidor"]["intermediario"], bases["panel"]["servidor"]["intermediario"])
        self.assertEqual(sorted(d["origen"] for d in e["destinos"]), ["contexto", "panel", "web"])
        self.assertEqual(e["perfiles"]["web"]["carpeta"], ".")
        guardado = json.loads((self.p.hogar / ".local" / "carriles.json").read_text())
        self.assertIn("bases", guardado)
        self.assertNotIn("base", guardado)

    def test_el_tope_es_el_del_hogar(self):
        v = self.crear_visor()
        self.assertEqual(v.tope(), 4, "por defecto: 2 más la cantidad de apps")
        escribir(self.p.hogar / "origenes.json", {"version": 1, "tope_servidores": 3, "origenes": [
            {"id": "web", "nombre": "Sitio", "tipo": "app", "repo": "../agenda-web"}]})
        self.assertEqual(v.tope(), 3)

    def test_un_origen_sin_repo_no_se_levanta_y_se_dice(self):
        self.p.panel.rename(self.p.raiz / "movido")
        self.abrir()
        _, e = self.peticion("GET", "/api/estado")
        self.assertEqual([o["estado"] for o in e["origenes"]], ["listo", "sin-repo", "listo"])
        self.assertEqual(e["carriles"]["bases"]["panel"]["servidor"]["estado"], "sin-repo")
        self.assertEqual(e["carriles"]["bases"]["panel"]["servidor"]["error"], e["origenes"][1]["motivo"])

    def test_pantallas_con_origen_no_declarado_van_a_errores(self):
        self.p.pantalla("fantasma", "nube")
        self.abrir()
        _, e = self.peticion("GET", "/api/estado")
        self.assertIn("fantasma", " ".join(x["donde"] for x in e["errores"]))
        self.assertNotIn("fantasma", [x["id"] for x in e["pantallas"]])

    def test_abrir_y_cerrar_una_base_a_mano(self):
        self.abrir()
        self.assertTrue(esperar(lambda: self.visor.bases["web"].estado["estado"] == "vivo"))
        est, r = self.peticion("POST", "/api/origenes/web/cerrar", {})
        self.assertEqual((est, r["estado"]), (200, "apagado"))
        est, r = self.peticion("POST", "/api/origenes/web/abrir", {})
        self.assertEqual(est, 200)
        self.assertTrue(esperar(lambda: self.visor.bases["web"].estado["estado"] == "vivo"))
        self.assertEqual(self.peticion("POST", "/api/origenes/contexto/abrir", {})[0], 404)
        self.assertEqual(self.peticion("POST", "/api/origenes/web/abrir", {}, origen="http://evil.example")[0], 403)

    def test_sin_ruta_solo_en_carril_y_prototipo_sin_archivo(self):
        self.p.pantalla("vieja", "web", valor="/vieja/")
        self.p.pantalla("nueva", "web", valor="/nueva/")
        self.p.pantalla("proto-x", "contexto", tipo="prototipo", valor="p60/no-existe.html")
        wt = self.p.raiz / "web-rama"
        git(self.p.web, "worktree", "add", "-q", "-b", "feat/nueva", str(wt))
        (wt / "rutas.txt").write_text("/\n/reservar/\n/nueva/\n", encoding="utf-8")
        self.crear_visor()
        self.visor.carriles.refrescar(avisar=False)
        for _ in range(60):
            _, e = self.peticion_directa()
            if "vieja" in e["sin_ruta"]:
                break
            time.sleep(0.25)
        self.assertEqual((e["sin_ruta"], e["solo_en_carril"], e["sin_archivo"]), (["vieja"], ["nueva"], ["proto-x"]))

    def peticion_directa(self):
        return 200, self.visor.estado()


class TestPosiciones(Base):
    def test_mezcla_por_clave_quita_y_rechaza(self):
        self.abrir()
        ruta = self.p.hogar / "posiciones.json"
        est, d = self.peticion("POST", "/api/posiciones", {"mover": {"inicio@movil": {"x": 10.4, "y": -20}}})
        self.assertEqual((est, d["pantallas"]), (200, {"inicio@movil": {"x": 10, "y": -20}}))
        est, d = self.peticion("POST", "/api/posiciones", {"mover": {"panel-inicio@movil": {"x": 1, "y": 2}}})
        self.assertEqual(sorted(d["pantallas"]), ["inicio@movil", "panel-inicio@movil"], "mezcla: no pisa las demás claves")
        est, d = self.peticion("POST", "/api/posiciones", {"quitar": ["inicio@movil"]})
        self.assertEqual(sorted(d["pantallas"]), ["panel-inicio@movil"])
        self.assertEqual(json.loads(ruta.read_text())["pantallas"], d["pantallas"])
        self.assertEqual(self.peticion("GET", "/api/estado")[1]["posiciones"]["pantallas"], d["pantallas"])
        est, d = self.peticion("POST", "/api/posiciones", {"quitar_todo": True})
        self.assertEqual((est, d["pantallas"]), (200, {}))
        # El archivo es compartido y versionado: claves ordenadas, una entrada por línea, sin fechas.
        self.peticion("POST", "/api/posiciones", {"mover": {"b@movil": {"x": 2, "y": 3}, "a@movil": {"x": 1, "y": 1}}})
        self.assertEqual(ruta.read_text(), '{\n  "version": 1,\n  "pantallas": {\n    "a@movil": {"x": 1, "y": 1},\n    "b@movil": {"x": 2, "y": 3}\n  }\n}\n')
        ruta.write_text("<<<<<<< HEAD\n{}\n=======\n{}\n>>>>>>> otra\n", encoding="utf-8")        # un conflicto sin resolver
        self.assertEqual(self.peticion("POST", "/api/posiciones", {"mover": {"a@movil": {"x": 9, "y": 9}}})[0], 409)
        self.assertIn("<<<<<<<", ruta.read_text(), "no se pisa un archivo con conflicto")
        self.assertTrue(any(e["donde"] == "posiciones.json" for e in self.peticion("GET", "/api/estado")[1]["errores"]))
        ruta.unlink()
        self.assertEqual(self.peticion("POST", "/api/posiciones", {"mover": {"mala clave": {"x": 1, "y": 1}}})[0], 400)
        self.assertEqual(self.peticion("POST", "/api/posiciones", {"mover": {"a@movil": {"x": "1", "y": 1}}})[0], 400)
        self.assertEqual(self.peticion("POST", "/api/posiciones", {"quitar_todo": True}, origen="http://evil.example")[0], 403)

    def test_ningun_comando_de_cb_toca_posiciones_json(self):
        import subprocess
        ruta = self.p.hogar / "posiciones.json"
        escribir(ruta, {"version": 1, "pantallas": {"inicio@movil": {"x": 1, "y": 2}}})
        antes = ruta.stat().st_mtime_ns
        for args in (["hogar"], ["chequeo", "--sin-rutas"], ["pendientes"], ["sincronizar", "--origen", "contexto"],
                     ["puesta-al-dia", "--por", "ctx-t", "--ping-espera", "0"], ["esperar", "--por", "ctx-t", "--tiempo", "1"], ["chequeo"]):
            subprocess.run([sys.executable, str(AQUI.parent / "cb.py"), *args], cwd=str(self.p.ctx), capture_output=True, timeout=60)
        self.assertEqual(ruta.stat().st_mtime_ns, antes)
        for f in ("cb_canal.py", "cb_comentarios.py", "cb_carriles.py", "cb_hogar.py"):
            self.assertNotIn("posiciones", (AQUI.parent / f).read_text(encoding="utf-8"), f)


class TestVariosOrigenes(Base):
    def setUp(self):
        super().setUp()
        self.wt_web = self.p.raiz / "web-rama"
        self.wt_panel = self.p.raiz / "panel-rama"
        git(self.p.web, "worktree", "add", "-q", "-b", "feat/mismo", str(self.wt_web))
        git(self.p.panel, "worktree", "add", "-q", "-b", "feat/mismo", str(self.wt_panel))

    def test_carriles_de_cada_repo_con_su_origen(self):
        (self.wt_web / "rutas.txt").write_text("/\n/reservar/\n/nueva/\n", encoding="utf-8")
        self.p.pantalla("nueva", "web", valor="/nueva/")
        v = self.crear_visor()
        v.carriles.refrescar(avisar=False)
        lista = v.carriles.lista()
        self.assertEqual(sorted((c["origen"], c["id"]) for c in lista), [("panel", "feat/mismo"), ("web", "feat/mismo")],
                         "el mismo nombre en dos repos no se confunde")
        web = next(c for c in lista if c["origen"] == "web")
        self.assertEqual((web["pantallas"]["agrega"], web["origen_pantallas"]), (["nueva"], "rutas"))
        self.assertEqual(next(c for c in lista if c["origen"] == "panel")["pantallas"], {"agrega": [], "cambia": []})
        self.assertEqual(v.carriles._buscar("feat/mismo", "panel")["worktree"], str(self.wt_panel))

    def calcular(self, wt, origen, repo):
        os.chdir(self.p.ctx)
        ctx = cb.resolver_contexto(argparse.Namespace(dir=None, perfil=None, repo=None, origen=None))
        o = H.cargar_origenes(ctx.hogar)[origen]
        return cb_carriles.calcular_pantallas(repo, ctx.dir, wt, cb.git("rev-parse", "HEAD", cwd=repo), o.datos,
                                              MAPA["tamanos"], None, None, origen=origen, hogar=ctx.hogar)

    def test_usa_la_pantalla_declarada_o_una_provisoria_y_ignora_pantallas_del_worktree(self):
        self.p.pantalla("nueva", "web", valor="/nueva/")
        (self.wt_web / "rutas.txt").write_text("/\n/reservar/\n/nueva/\n/otra/\n", encoding="utf-8")
        (self.wt_web / "creative-board" / "pantallas").mkdir(parents=True)
        escribir(self.wt_web / "creative-board" / "pantallas" / "copia-vieja.json", {"basura": True})
        r = self.calcular(self.wt_web, "web", self.p.web)
        self.assertEqual(r["origen_pantallas"], "rutas", "con el hogar en contexto, siempre por rutas")
        self.assertEqual(sorted(r["agrega"]), ["nueva", "otra"])
        provisoria = next(p for p in r["detalle"] if p["id"] == "otra")
        self.assertEqual(provisoria["origen"]["de"], "web")
        declarada = next(p for p in r["detalle"] if p["id"] == "nueva")
        self.assertEqual(declarada["nombre"], "nueva", "es la del hogar, no una provisoria")

    def test_cambia_solo_cuenta_pantallas_del_origen(self):
        self.p.pantalla("inicio", "web", valor="/", archivos=["src/**"])
        self.p.pantalla("panel-inicio", "panel", valor="/", archivos=["src/**"])
        (self.wt_web / "src").mkdir()
        (self.wt_web / "src" / "a.txt").write_text("x", encoding="utf-8")
        r = self.calcular(self.wt_web, "web", self.p.web)
        self.assertEqual(r["cambia"], ["inicio"])


class PantallaVivaDirectaTest(unittest.TestCase):
    """BL-031: una pantalla encendida se usa directo; sin paso «Usar». La interacción real se verifica en navegador."""
    V = Path(__file__).resolve().parents[1] / "visor"

    def leer(self, n):
        return (self.V / n).read_text(encoding="utf-8")

    def test_no_queda_el_paso_usar(self):
        js, css = self.leer("lienzo.js"), self.leer("lienzo.css")
        for rastro in ("S.activa", "activar(", "'Usar'", "addEventListener('dblclick'"):
            self.assertNotIn(rastro, js)
        self.assertNotIn(".tarjeta.activa", css)

    def test_el_marco_recibe_el_puntero_salvo_al_mover_la_vista(self):
        css = self.leer("lienzo.css")
        self.assertRegex(css, r"\.marco iframe \{[^}]*pointer-events: auto")
        self.assertIn("#escenario.mano .marco iframe, #escenario.arrastrando .marco iframe { pointer-events: none; }", css)

    def test_la_pantalla_pasa_la_rueda_y_el_espacio_al_lienzo(self):
        pantalla, js = self.leer("pantalla.js"), self.leer("lienzo.js")
        for m in ("cb:pan", "cb:espacio"):
            self.assertIn(m, pantalla)
            self.assertIn("alMensaje['%s']" % m, js)


    def test_topes_de_la_rueda(self):
        """Safari no respeta overscroll-behavior: en el tope se frena a mano; sin nada que desplazar, va al lienzo."""
        import re
        import shutil
        import subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("sin node")
        m = re.search(r"cb\.decidirRueda = (function.*?\n?\};)", self.leer("pantalla.js"), re.S)
        self.assertTrue(m, "falta cb.decidirRueda")
        prog = "var f=%s\nconsole.log([f(true,true),f(false,true),f(false,false)].join())" % m.group(1).rstrip(";")
        r = subprocess.run([node, "-e", prog], capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), "nativa,frenar,lienzo", r.stderr)

    def test_el_lienzo_ignora_la_rueda_de_una_pantalla_viva(self):
        self.assertIn("e.target.tagName === 'IFRAME'", self.leer("lienzo.js"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
