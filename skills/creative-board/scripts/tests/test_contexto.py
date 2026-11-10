# -*- coding: utf-8 -*-
"""Pruebas del hogar en contexto: ruteo por origen, modo de respaldo, comandos propios, comentarios y ramas.
    python3 skills/creative-board/scripts/tests/test_contexto.py
Repos git temporales en `setUp`; sin visor ni red.
"""
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
SCRIPTS = AQUI.parent
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(AQUI))
import cb_comentarios  # noqa: E402
import cb_hogar as H  # noqa: E402
from producto import Producto, git, escribir, repo_git, MAPA  # noqa: E402

CB = SCRIPTS / "cb.py"
PROTO = "p60/handoff-delivery/epicas/reservas/features/recurrente/prototipo/index.html"


def cb(cwd, *args, timeout=60):
    r = subprocess.run([sys.executable, str(CB), *args], cwd=str(cwd), capture_output=True, text=True, timeout=timeout)
    return r.returncode, r.stdout, r.stderr


def cbj(cwd, *args):
    cod, out, err = cb(cwd, "--json", *args)
    return cod, (json.loads(out) if out.strip().startswith(("{", "[")) else out), err


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.p = Producto(self._tmp.name)
        self.p.pantalla("inicio", "web")
        self.p.pantalla("panel-inicio", "panel")
        self.p.pantalla("proto-recurrente", "contexto", tipo="prototipo", valor=PROTO)
        (self.p.ctx / PROTO).parent.mkdir(parents=True, exist_ok=True)
        (self.p.ctx / PROTO).write_text("<html><body>proto</body></html>", encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def ids(self, datos):
        return [c["id"] for c in datos["ahora"]] + [c["id"] for r in datos["rondas"] for c in r["comentarios"]]


class TestRuteo(Base):
    def setUp(self):
        super().setUp()
        self.web = self.p.comentario("CB-web0-0001", "inicio")
        self.panel = self.p.comentario("CB-pan0-0002", "panel-inicio")
        self.proto = self.p.comentario("CB-prx0-0003", "proto-recurrente")
        self.lienzo = self.p.comentario("CB-zze0-0004", "x", ancla={"tipo": "lienzo"})

    def esperar(self, cwd, *extra):
        return cbj(cwd, "esperar", "--por", "orq-t", "--tiempo", "2", *extra)

    def test_cada_sesion_despierta_solo_con_lo_suyo(self):
        cod, d, _ = self.esperar(self.p.web)
        self.assertEqual((cod, self.ids(d)), (0, ["CB-web0-0001"]))
        cod, d, _ = self.esperar(self.p.panel)
        self.assertEqual(self.ids(d), ["CB-pan0-0002"])
        cod, d, _ = cbj(self.p.ctx, "esperar", "--por", "ctx-t", "--tiempo", "2")
        self.assertEqual(sorted(self.ids(d)), ["CB-prx0-0003", "CB-zze0-0004"])

    def test_el_resumen_lleva_origen_y_la_linea_tambien(self):
        _, d, _ = self.esperar(self.p.web)
        self.assertEqual(d["ahora"][0]["origen"], "web")
        _, out, _ = cb(self.p.web, "esperar", "--por", "orq-t", "--tiempo", "2")
        self.assertIn("inicio@movil · web · base", out)

    def test_sin_nada_para_su_destino_no_despierta(self):
        for c in ("CB-web0-0001", "CB-prx0-0003", "CB-zze0-0004"):
            (self.p.hogar / "comentarios" / ("%s.json" % c)).unlink()
        cod, _, err = self.esperar(self.p.web)
        self.assertEqual(cod, 5, err)

    def test_tomar_de_otro_destino_es_3_y_dice_a_quien(self):
        cod, out, _ = cb(self.p.web, "tomar", "CB-prx0-0003", "--por", "orq-t")
        self.assertEqual(cod, 3)
        self.assertIn("es de contexto", out)
        cod, out, _ = cb(self.p.web, "tomar", "CB-pan0-0002", "--por", "orq-t")
        self.assertEqual(cod, 3)
        self.assertIn("panel", out)
        self.assertIsNone(self.p.leer("CB-pan0-0002")["tomado"])
        self.assertEqual(cb(self.p.web, "tomar", "CB-web0-0001", "--por", "orq-t")[0], 0)

    def test_trabajo_e_item_cruzados_son_2(self):
        self.assertEqual(cb(self.p.web, "tomar", "CB-web0-0001", "--por", "orq-t", "--trabajo", "a/b")[0], 2)
        self.assertEqual(cb(self.p.ctx, "tomar", "CB-prx0-0003", "--por", "ctx-t", "--item", "BL-001")[0], 2)
        self.assertEqual(cb(self.p.ctx, "tomar", "CB-prx0-0003", "--por", "ctx-t", "--trabajo", "reservas/recurrente")[0], 0)
        self.assertEqual(self.p.leer("CB-prx0-0003")["trabajo"], "reservas/recurrente")

    def test_ronda_mixta_cada_sesion_ve_su_parte(self):
        for cid in ("CB-web0-0001", "CB-pan0-0002", "CB-prx0-0003"):
            c = self.p.leer(cid)
            c.update(camino="ronda", ronda="R-abcd-efgh")
            escribir(self.p.hogar / "comentarios" / ("%s.json" % cid), c)
        escribir(self.p.hogar / "rondas" / "R-abcd-efgh.json", {"version": 1, "id": "R-abcd-efgh", "enviada": "2026-11-11T15:00:00Z",
                                                               "comentarios": ["CB-web0-0001", "CB-pan0-0002", "CB-prx0-0003"]})
        for cwd, esperado in ((self.p.web, ["CB-web0-0001"]), (self.p.panel, ["CB-pan0-0002"])):
            _, d, _ = self.esperar(cwd)
            self.assertEqual(d["rondas"][0]["comentarios"][0]["id"], esperado[0])
            self.assertEqual(len(d["rondas"][0]["comentarios"]), 1)

    def test_pendientes_lista_otros_destinos(self):
        _, out, _ = cb(self.p.web, "pendientes")
        self.assertIn("otros destinos:", out)
        self.assertIn("panel 1", out)
        self.assertIn("contexto 1", out)
        self.assertIn("producto 1", out)

    def test_con_contexto_punto_una_sesion_ve_todo(self):
        unico = repo_git(self.p.raiz / "unico")
        hogar = unico / "p60" / "creative-board"
        for d in ("pantallas", "comentarios", "rondas"):
            (hogar / d).mkdir(parents=True)
        escribir(hogar / "origenes.json", {"version": 1, "origenes": [{"id": "web", "nombre": "W", "tipo": "app", "repo": "."}]})
        escribir(hogar / "mapa.json", MAPA)
        self.p.perfil(unico, "web", ".")
        for nombre, origen, tipo in (("inicio", "web", "ruta"), ("proto-x", "contexto", "prototipo")):
            q = Producto.pantalla  # noqa: F841  (la pantalla se escribe a mano: el helper apunta a otro hogar)
            escribir(hogar / "pantallas" / ("%s.json" % nombre), json.loads((self.p.hogar / "pantallas" / ("%s.json" % ("inicio" if tipo == "ruta" else "proto-recurrente"))).read_text()) | {"id": nombre})
        for cid, pant in (("CB-zn10-0001", "inicio"), ("CB-zn10-0002", "proto-x")):
            c = json.loads((self.p.hogar / "comentarios" / "CB-web0-0001.json").read_text())
            c.update(id=cid)
            c["ancla"]["pantalla"] = pant
            escribir(hogar / "comentarios" / ("%s.json" % cid), c)
        cod, d, err = cbj(unico, "esperar", "--por", "orq-u", "--tiempo", "2")
        self.assertEqual((cod, sorted(self.ids(d))), (0, ["CB-zn10-0001", "CB-zn10-0002"]), err)


class TestRespaldo(unittest.TestCase):
    """Un hogar sin `origenes.json`, con archivos del formato anterior, se comporta como siempre."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = repo_git(Path(self._tmp.name) / "solo")
        self.p = Producto(self._tmp.name)
        self.p.perfil(self.repo, "app", "")
        self.hogar = self.repo / "creative-board"
        for d in ("pantallas", "comentarios", "rondas"):
            (self.hogar / d).mkdir(parents=True)
        self.c = json.loads(json.dumps(__import__("producto").COMENTARIO))
        self.c["id"] = "CB-0007"
        escribir(self.hogar / "comentarios" / "CB-0007.json", self.c)

    def tearDown(self):
        self._tmp.cleanup()

    def test_se_espera_toma_y_responde_igual_que_antes(self):
        cod, out, err = cb(self.repo, "esperar", "--por", "orq-t", "--tiempo", "2")
        self.assertEqual(cod, 0, err)
        self.assertEqual(out.splitlines()[0], "1 envío: 1 ahora")
        self.assertEqual(out.splitlines()[1], "CB-0007 · ahora · pantalla · x@movil · base · «Texto del comentario.»")
        self.assertEqual(cb(self.repo, "tomar", "CB-0007", "--por", "orq-t")[1].strip(), "CB-0007 tomado")
        cod, out, _ = cb(self.repo, "responder", "CB-0007", "Hecho.", "--rol", "orquestador", "--por", "orq-t", "--estado", "resuelto")
        self.assertEqual((cod, out.strip()), (0, "CB-0007 resuelto · "[:-3].strip()))
        self.assertEqual(cb(self.repo, "pendientes")[1].strip(), "sin pendientes")

    def test_hogar_en_respaldo(self):
        cod, d, _ = cbj(self.repo, "hogar")
        self.assertEqual((cod, d["modo"], d["tablero"], d["atiende"]), (0, "respaldo", None, None))
        self.assertEqual([o["id"] for o in d["origenes"]], ["app"])


class TestComandos(Base):
    def test_hogar_en_contexto(self):
        cod, d, _ = cbj(self.p.web, "hogar")
        self.assertEqual(cod, 0)
        self.assertEqual((d["modo"], d["atiende"]), ("contexto", ["web"]))
        self.assertEqual(Path(d["hogar"]), self.p.hogar)
        self.assertEqual([o["id"] for o in d["origenes"]], ["web", "panel", "contexto"])
        self.assertEqual(d["tablero"]["rama"], "main")
        cod, out, _ = cb(self.p.ctx, "hogar")
        self.assertIn("en contexto", out.splitlines()[0])

    def test_hogar_sin_carpeta_es_4_y_dice_cual(self):
        solo = repo_git(self.p.raiz / "solo")
        self.p.perfil(solo, "app", "")
        cod, _, err = cb(solo, "hogar")
        self.assertEqual(cod, 4)
        self.assertIn("creative-board", err)

    def test_chequeo_por_origen(self):
        self.p.pantalla("reservar", "web", valor="/reservar/")
        self.p.pantalla("vieja", "web", valor="/vieja/")
        cod, d, _ = cbj(self.p.web, "chequeo")
        clases = sorted((h["clase"], h["donde"]) for h in d["hallazgos"])
        self.assertIn(("pantalla-sin-ruta", "vieja"), clases)
        self.assertEqual([h for h in d["hallazgos"] if h["clase"] == "pantalla-sin-ruta"][0]["origen"], "web")
        self.assertEqual(cod, 1)

    def test_chequeo_denuncia_un_origen_no_declarado_y_avisa_de_un_origen_sin_repo(self):
        self.p.pantalla("fantasma", "nube")
        self.p.panel.rename(self.p.raiz / "movido")
        cod, d, _ = cbj(self.p.ctx, "chequeo", "--sin-rutas")
        clases = {h["clase"] for h in d["hallazgos"]}
        self.assertIn("formato", clases)
        self.assertIn("origen", clases)
        self.assertEqual(cod, 1)
        # el aviso `origen` solo no cambia el código de salida
        (self.p.hogar / "pantallas" / "fantasma.json").unlink()
        self.assertEqual(cb(self.p.ctx, "chequeo", "--sin-rutas")[0], 0)

    def test_chequeo_denuncia_origenes_json_invalido(self):
        escribir(self.p.hogar / "origenes.json", {"version": 1, "origenes": [
            {"id": "contexto", "nombre": "C", "tipo": "app", "repo": "."},
            {"id": "web", "nombre": "A", "tipo": "app", "repo": "../agenda-web"},
            {"id": "web", "nombre": "B", "tipo": "app", "repo": "../agenda-web"}]})
        _, d, _ = cbj(self.p.ctx, "chequeo", "--sin-rutas")
        detalles = " ".join(h["detalle"] for h in d["hallazgos"] if h["donde"] == "origenes.json")
        self.assertIn("reservado", detalles)
        self.assertIn("repetido", detalles)

    def test_sincronizar_por_origen(self):
        cod, _, err = cb(self.p.web, "sincronizar")
        self.assertEqual(cod, 0, err)
        m = json.loads((self.p.hogar / "mapa.json").read_text())
        self.assertEqual(m["sincronizado_origenes"]["web"]["commit"], git(self.p.web, "rev-parse", "HEAD"))
        self.assertIsNone(m["sincronizado"])
        cod, _, err = cb(self.p.ctx, "sincronizar", "--origen", "panel")
        self.assertEqual(cod, 0, err)
        self.assertIn("panel", json.loads((self.p.hogar / "mapa.json").read_text())["sincronizado_origenes"])
        self.assertEqual(cb(self.p.web, "--origen", "web", "--origen", "panel", "sincronizar")[0], 2)

    def test_puesta_al_dia_en_contexto(self):
        self.p.comentario("CB-web0-0001", "inicio")
        self.p.comentario("CB-pan0-0002", "panel-inicio")
        cb(self.p.web, "sincronizar")
        (self.p.web / "nuevo.txt").write_text("x", encoding="utf-8")
        git(self.p.web, "add", "-A")
        git(self.p.web, "commit", "-q", "-m", "cambio")
        cod, d, err = cbj(self.p.web, "puesta-al-dia", "--por", "orq-t", "--ping-espera", "0")
        self.assertEqual(cod, 0, err)
        self.assertEqual([c["id"] for c in d["sin_atender"]["pendientes"]], ["CB-web0-0001"])
        self.assertEqual(d["mapas"]["web"]["commits"], 1, "git corre en el repo del origen")
        self.assertEqual(d["mapa"]["commits"], 1)
        self.assertEqual(d["tablero"]["rama"], "main")
        self.assertEqual([(o["origen"], o["pendientes"]) for o in d["otros_destinos"]], [("panel", 1)])
        cb(self.p.panel, "esperar", "--por", "orq-p", "--tiempo", "1")
        _, d, _ = cbj(self.p.web, "puesta-al-dia", "--por", "orq-t", "--ping-espera", "0")
        self.assertEqual(d["otros_destinos"][0]["atendido_por"], ["orq-p"])
        senal = json.loads((self.p.hogar / ".local" / "orquestadores" / "orq-p.json").read_text())
        self.assertEqual(senal["atiende"], ["panel"])

    def test_un_perfil_con_un_origen_ausente_es_4(self):
        self.p.perfil(self.p.web, "fantasma", "../agenda-contexto")
        cod, _, err = cb(self.p.web, "pendientes")
        self.assertEqual(cod, 4)
        self.assertIn("origenes.json", err)

    def test_ver_en_contexto_dice_origen_repo_y_copia_ausente(self):
        c = self.p.comentario("CB-web0-0001", "inicio")
        c["contexto"]["copia"] = "copias/CB-web0-0001.html"
        escribir(self.p.hogar / "comentarios" / "CB-web0-0001.json", c)
        _, d, _ = cbj(self.p.web, "ver", "CB-web0-0001")
        self.assertEqual((d["origen"], d["copia_absoluta"], Path(d["repo_origen"])), ("web", None, self.p.web))
        _, out, _ = cb(self.p.web, "ver", "CB-web0-0001")
        self.assertIn("la copia se hizo en otra máquina", out)
        cod, _, err = cb(self.p.web, "ver", "CB-nn00-0000")
        self.assertEqual(cod, 4)
        self.assertIn("main", err)


class TestCrear(Base):
    def servicio(self):
        h = H.resolver_hogar(self.p.ctx)
        H.cargar_origenes(h)

        def origen_fn(oid):
            o = h.origenes.get(oid)
            if o is None or o.repo is None:
                return None
            return o.repo, (H.rama_actual(o.repo) if oid == "contexto" else o.rama), (lambda: git(o.repo, "rev-parse", "HEAD"))
        return cb_comentarios.Comentarios(h.dir, self.p.ctx, None, "main", lambda: git(self.p.ctx, "rev-parse", "HEAD"),
                                          hogar=h, origen_fn=origen_fn)

    def nuevo(self, svc, pantalla, tipo="pantalla", **extra):
        ancla = {"tipo": tipo, "pantalla": pantalla, "tamano": "movil"} if tipo != "lienzo" else {"tipo": "lienzo"}
        return svc.crear({"texto": "Un comentario.", "ancla": ancla, "contexto": {"url": "/", "con_copia": False, "vista": {"ancho": 390, "alto": 844, "scroll_x": 0, "scroll_y": 0}}, **extra})

    def test_nace_con_origen_trabajo_y_rama_del_tablero(self):
        (self.p.web / "otro.txt").write_text("distinto", encoding="utf-8")
        git(self.p.web, "add", "-A")
        git(self.p.web, "commit", "-q", "-m", "otro")
        svc = self.servicio()
        c = self.nuevo(svc, "inicio")
        self.assertEqual((c["origen"], c["contexto"]["tablero_rama"], c["contexto"]["rama"]), ("web", "main", "main"))
        self.assertEqual(c["contexto"]["commit"], git(self.p.web, "rev-parse", "HEAD"), "el commit es el del repo del origen")
        self.assertNotIn("trabajo", c)
        c = self.nuevo(svc, "proto-recurrente")
        self.assertEqual((c["origen"], c["trabajo"]), ("contexto", "reservas/recurrente"))
        self.assertEqual(c["contexto"]["commit"], git(self.p.ctx, "rev-parse", "HEAD"))
        c = self.nuevo(svc, None, tipo="lienzo")
        self.assertIsNone(c["origen"])
        self.assertRegex(c["id"], r"^CB-[0-9a-hjkmnp-tv-z]{4}-[0-9a-hjkmnp-tv-z]{4}$")
        self.assertEqual(self.p.leer(c["id"])["origen"], None)

    def test_el_autor_sale_de_git_en_contexto_sin_perfil(self):
        git(self.p.ctx, "config", "user.name", "Persona de Prueba")
        self.assertEqual(self.nuevo(self.servicio(), "inicio")["autor"], "Persona de Prueba")

    def test_dos_servicios_creando_a_la_vez_no_chocan(self):
        a, b = self.servicio(), self.servicio()
        salida = []

        def crear(svc):
            for _ in range(25):
                salida.append(self.nuevo(svc, "inicio", tipo="pantalla")["id"])
        hilos = [threading.Thread(target=crear, args=(s,)) for s in (a, b)]
        [t.start() for t in hilos]
        [t.join() for t in hilos]
        self.assertEqual(len(set(salida)), 50)
        self.assertEqual(len(list((self.p.hogar / "comentarios").glob("CB-*.json"))), 50)


class TestRamas(Base):
    def rama(self, nombre, cid, rid, pid):
        git(self.p.ctx, "checkout", "-q", "-b", nombre, "main")
        self.p.pantalla(pid, "web", valor="/%s/" % pid)
        self.p.comentario(cid, pid)
        escribir(self.p.hogar / "rondas" / ("%s.json" % rid), {"version": 1, "id": rid, "enviada": "2026-11-11T15:00:00Z", "comentarios": [cid]})
        git(self.p.ctx, "add", "p60/creative-board")
        git(self.p.ctx, "commit", "-q", "-m", "tablero " + nombre)
        git(self.p.ctx, "checkout", "-q", "main")

    def setUp(self):
        super().setUp()
        git(self.p.ctx, "add", "p60/creative-board")
        git(self.p.ctx, "commit", "-q", "-m", "tablero base")

    def test_dos_ramas_se_integran_sin_conflicto_y_el_chequeo_pasa(self):
        self.rama("tablero/ana", "CB-ana0-0001", "R-ana0-0001", "ana-pantalla")
        self.rama("tablero/luis", "CB-wzs0-0001", "R-wzs0-0001", "luis-pantalla")
        git(self.p.ctx, "merge", "-q", "--no-edit", "tablero/ana")
        git(self.p.ctx, "merge", "-q", "--no-edit", "tablero/luis")
        cod, d, err = cbj(self.p.ctx, "chequeo", "--sin-rutas")
        self.assertEqual([h for h in d["hallazgos"] if h["clase"] == "formato"], [], err)
        self.assertEqual(len(list((self.p.hogar / "comentarios").glob("CB-*.json"))), 2)

    def mover(self, rama, claves):
        """Como el visor: claves ordenadas, una entrada por línea."""
        git(self.p.ctx, "checkout", "-q", rama)
        ruta = self.p.hogar / "posiciones.json"
        actual = {k: (v["x"], v["y"]) for k, v in json.loads(ruta.read_text())["pantallas"].items()} if ruta.exists() else {}
        actual.update(claves)
        ent = ",\n".join('    "%s": {"x": %d, "y": %d}' % (k, v[0], v[1]) for k, v in sorted(actual.items()))
        ruta.write_text('{\n  "version": 1,\n  "pantallas": {\n%s\n  }\n}\n' % ent, encoding="utf-8")
        git(self.p.ctx, "add", "p60/creative-board")
        git(self.p.ctx, "commit", "-q", "-m", "orden " + rama)
        git(self.p.ctx, "checkout", "-q", "main")

    def test_posiciones_de_dos_ramas_solo_chocan_si_mueven_la_misma_pantalla(self):
        git(self.p.ctx, "branch", "aux", "main")
        self.mover("aux", {"inicio@movil": (0, 0), "p1@movil": (0, 0), "p2@movil": (0, 0), "p3@movil": (0, 0), "panel-inicio@movil": (0, 0)})
        git(self.p.ctx, "merge", "-q", "--no-edit", "aux")                   # el archivo ya existe en la rama principal
        for r in ("tablero/ana", "tablero/luis"):
            git(self.p.ctx, "branch", r, "main")
        self.mover("tablero/ana", {"inicio@movil": (1, 1)})
        self.mover("tablero/luis", {"panel-inicio@movil": (2, 2)})
        git(self.p.ctx, "merge", "-q", "--no-edit", "tablero/ana")
        git(self.p.ctx, "merge", "-q", "--no-edit", "tablero/luis")       # distintas pantallas: sin conflicto
        self.assertEqual(sorted(json.loads((self.p.hogar / "posiciones.json").read_text())["pantallas"]), ["inicio@movil", "p1@movil", "p2@movil", "p3@movil", "panel-inicio@movil"])
        self.assertEqual([h for h in cbj(self.p.ctx, "chequeo", "--sin-rutas")[1]["hallazgos"] if h["clase"] == "formato"], [])
        git(self.p.ctx, "branch", "otra", "tablero/luis")
        self.mover("otra", {"inicio@movil": (5, 5)})
        self.mover("tablero/ana", {"inicio@movil": (7, 7)})
        git(self.p.ctx, "merge", "-q", "--no-edit", "tablero/ana")
        r = subprocess.run(["git", "-C", str(self.p.ctx), "merge", "--no-edit", "otra"], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0, "la misma pantalla movida en dos ramas es un conflicto real")
        cod, d, _ = cbj(self.p.ctx, "chequeo", "--sin-rutas")
        self.assertTrue(any(h["clase"] == "formato" and h["donde"] == "posiciones.json" for h in d["hallazgos"]))
        git(self.p.ctx, "merge", "--abort")

    def test_marcas_de_conflicto_son_formato(self):
        self.p.comentario("CB-aaaa-bbbb", "inicio")
        ruta = self.p.hogar / "comentarios" / "CB-aaaa-bbbb.json"
        ruta.write_text("<<<<<<< HEAD\n{}\n=======\n{}\n>>>>>>> otra\n", encoding="utf-8")
        cod, d, _ = cbj(self.p.ctx, "chequeo", "--sin-rutas")
        self.assertTrue(any(h["clase"] == "formato" and "CB-aaaa-bbbb" in h["donde"] for h in d["hallazgos"]))
        self.assertEqual(cod, 1)


if __name__ == "__main__":
    unittest.main(verbosity=1)
