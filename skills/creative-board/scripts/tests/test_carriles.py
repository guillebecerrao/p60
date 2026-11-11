#!/usr/bin/env python3
"""Pruebas de cb_carriles.py. Repositorios, worktrees y backlog de mentira en un directorio temporal; los
«servidores de desarrollo» son `python3 -m http.server`. Sin navegador ni red externa.

    python3 skills/creative-board/scripts/tests/test_carriles.py
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AQUI))
import cb  # noqa: E402
import cb_carriles  # noqa: E402

PERFIL = """# Perfil

## Repo y verificación

- **Rama principal:** `main`

## Creative Board

- **Activado:** sí
- **Levantar la app:** `python3 -m http.server {puerto} --bind 127.0.0.1`
- **Listar rutas:** `python3 rutas.py`
- **Espera de arranque:** 20
- **Tope de servidores:** %d
"""

RUTAS_PY = ("import os\n"
            "for n in sorted(os.listdir('pages')):\n"
            "    print('/' if n == 'index' else '/' + n + '/')\n")

MAPA = {"version": 1, "producto": "Prueba", "sincronizado": None,
        "tamanos": {"movil": {"ancho": 390, "alto": 844}, "escritorio": {"ancho": 1440, "alto": 900}}, "flujos": []}


def pantalla(pid, ruta, archivos=None):
    return {"version": 1, "id": pid, "nombre": pid, "flujo": None, "origen": {"tipo": "ruta", "valor": ruta},
            "estado": {"nombre": "normal", "reproducible": True, "pasos": []}, "tamanos": ["escritorio"],
            "item": None, "archivos": archivos or [], "conexiones": [], "retirada": None}


def item(ident, estado, rama=None, worktree=None):
    return ("---\nid: %s\ntitulo: \"cosa %s\"\ntipo: historia\nestado: %s          # comentario\n"
            "asignacion: {carril: null, agente: \"a\", worktree: %s, rama: %s}\nlote: x\n---\n\ncuerpo\n"
            % (ident, ident, estado, json.dumps(worktree), json.dumps(rama)))


def sh(*args, cwd):
    r = subprocess.run(list(args), cwd=str(cwd), capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("%s: %s" % (args, r.stderr))
    return r.stdout.strip()


def escribir(ruta, texto):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(texto, encoding="utf-8")


def escribir_json(ruta, obj):
    escribir(ruta, json.dumps(obj, indent=2, ensure_ascii=False) + "\n")


def commit(cwd, msg):
    sh("git", "add", "-A", cwd=cwd)
    sh("git", "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", msg, cwd=cwd)


class Escenario(unittest.TestCase):
    """Un repo con la base, tres worktrees y un backlog:

      a   rama feat/a, ítem BL-001 en-curso (por la ruta del worktree): agrega una pantalla, cambia otra
      b   rama feat/b, sin ítem
      c   rama feat/c, ítem BL-003 en-revision (por la rama)
      viejo  rama old/viejo, creada ANTES de Creative Board (sin pantallas/), ítem BL-004 integrado (no cuenta)
    """
    tope = 3

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        t = Path(cls.tmp.name).resolve()
        cls.repo, cls.wts = t / "proj", t / "wts"
        r = cls.repo
        r.mkdir()
        sh("git", "init", "-q", "-b", "main", cwd=r)
        escribir(r / "rutas.py", RUTAS_PY)
        for n in ("index", "reservar"):
            escribir(r / "pages" / n, n)
        escribir(r / "backlog" / "PERFIL.md", PERFIL % cls.tope)
        escribir(r / "backlog" / "epicas" / "EP-1" / "BL-001-a.md", item("BL-001", "en-curso", "otra", "../wts/a"))
        escribir(r / "backlog" / "epicas" / "EP-1" / "BL-003-c.md", item("BL-003", "en-revision", "feat/c", None))
        escribir(r / "backlog" / "epicas" / "EP-1" / "BL-004-v.md", item("BL-004", "integrado", "old/viejo", "../wts/viejo"))
        commit(r, "antes de creative board")
        sh("git", "worktree", "add", "-q", str(cls.wts / "viejo"), "-b", "old/viejo", cwd=r)
        escribir(r / "creative-board" / "mapa.json", json.dumps(MAPA))
        escribir_json(r / "creative-board" / "pantallas" / "inicio.json", pantalla("inicio", "/", ["pages/index"]))
        escribir_json(r / "creative-board" / "pantallas" / "reservar.json", pantalla("reservar", "/reservar/", ["pages/reservar"]))
        commit(r, "creative board")
        for n in ("a", "b", "c"):
            sh("git", "worktree", "add", "-q", str(cls.wts / n), "-b", "feat/" + n, cwd=r)
        # a: pantalla nueva y reservar cambia (su JSON)
        a = cls.wts / "a"
        escribir_json(a / "creative-board" / "pantallas" / "pago.json", pantalla("pago", "/pago/"))
        p = pantalla("reservar", "/reservar/", ["pages/reservar"])
        p["nombre"] = "Reservar (nuevo)"
        escribir_json(a / "creative-board" / "pantallas" / "reservar.json", p)
        commit(a, "a")
        # c: cambia el código de la página de inicio (sin tocar el JSON): cruza por `archivos`
        escribir(cls.wts / "c" / "pages" / "index", "nuevo")
        commit(cls.wts / "c", "c")
        # la base avanza después de que nacieron las ramas: no debe verse como cambio de ellas
        escribir_json(r / "creative-board" / "pantallas" / "inicio.json", dict(pantalla("inicio", "/", ["pages/index"]), nombre="Inicio v2"))
        commit(r, "la base avanza")
        # viejo: una ruta nueva
        escribir(cls.wts / "viejo" / "pages" / "nueva", "x")
        commit(cls.wts / "viejo", "viejo")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def contexto(self):
        ctx = cb.Contexto(self.repo, self.repo / "creative-board", self.repo / "backlog" / "PERFIL.md")
        return ctx, cb.leer_perfil(ctx.perfil)


class TestDerivacion(Escenario):
    def test_carriles_desde_worktrees_y_backlog(self):
        cs = {c["id"]: c for c in cb_carriles.derivar_carriles(self.repo, self.repo / "backlog")}
        self.assertEqual(set(cs), {"BL-001", "feat/b", "BL-003", "old/viejo"})     # el principal no es un carril
        self.assertEqual(cs["BL-001"]["item"], "BL-001")            # por la ruta relativa del worktree
        self.assertEqual(cs["BL-001"]["rama"], "feat/a")
        self.assertEqual(cs["BL-001"]["titulo"], "cosa BL-001")
        self.assertEqual(cs["BL-003"]["item"], "BL-003")            # por la rama
        self.assertIsNone(cs["feat/b"]["item"])                     # sin ítem: el nombre de la rama
        self.assertIsNone(cs["old/viejo"]["item"])                  # ítem integrado: ya no es un carril del ítem
        self.assertEqual(len(cs["BL-001"]["commit"]), 40)

    def test_sin_backlog_se_derivan_igual(self):
        cs = cb_carriles.derivar_carriles(self.repo, self.repo / "no-existe")
        self.assertEqual(len(cs), 4)
        self.assertTrue(all(c["item"] is None for c in cs))

    def test_worktree_que_desaparece_deja_de_ser_carril(self):
        extra = self.wts / "efimero"
        sh("git", "worktree", "add", "-q", str(extra), "-b", "feat/efimero", cwd=self.repo)
        self.assertIn("feat/efimero", [c["id"] for c in cb_carriles.derivar_carriles(self.repo, self.repo / "backlog")])
        sh("git", "worktree", "remove", "--force", str(extra), cwd=self.repo)
        sh("git", "branch", "-D", "feat/efimero", cwd=self.repo)
        self.assertNotIn("feat/efimero", [c["id"] for c in cb_carriles.derivar_carriles(self.repo, self.repo / "backlog")])

    def test_frontmatter_con_comentarios_y_nulos(self):
        fm = cb_carriles._frontmatter(item("BL-009", "en-curso", None, None))
        self.assertEqual(cb_carriles._campo_raiz(fm, "estado"), "en-curso")
        self.assertIsNone(cb_carriles._campo_asignacion(fm, "rama"))
        self.assertEqual(cb_carriles._campo_asignacion(fm, "agente"), "a")


class TestPantallas(Escenario):
    def calcular(self, nombre, rutas_base=None):
        ctx, perfil = self.contexto()
        base = cb.commit_principal(ctx, perfil)
        return cb_carriles.calcular_pantallas(self.repo, ctx.dir, self.wts / nombre, base, perfil, MAPA["tamanos"], rutas_base)

    def test_agrega_y_cambia_por_mapa(self):
        r = self.calcular("a")
        self.assertEqual(r["origen_pantallas"], "mapa")
        self.assertEqual(r["agrega"], ["pago"])
        self.assertEqual(r["cambia"], ["reservar"])
        self.assertEqual({p["id"] for p in r["detalle"]}, {"pago", "reservar"})
        self.assertEqual(next(p for p in r["detalle"] if p["id"] == "reservar")["nombre"], "Reservar (nuevo)")

    def test_lo_que_la_base_cambio_despues_no_es_de_la_rama(self):
        # `inicio.json` cambió en la base tras nacer la rama b: no es un cambio de b
        r = self.calcular("b")
        self.assertEqual((r["agrega"], r["cambia"]), ([], []))

    def test_cambia_por_los_archivos_de_codigo(self):
        r = self.calcular("c")
        self.assertEqual((r["agrega"], r["cambia"]), ([], ["inicio"]))

    def test_cambio_sin_commitear_cuenta(self):
        escribir(self.wts / "b" / "pages" / "reservar", "sin commitear")
        try:
            self.assertEqual(self.calcular("b")["cambia"], ["reservar"])
        finally:
            sh("git", "checkout", "--", "pages/reservar", cwd=self.wts / "b")

    def test_pantalla_nueva_sin_commitear_cuenta(self):
        escribir_json(self.wts / "b" / "creative-board" / "pantallas" / "borrador.json", pantalla("borrador", "/borrador/"))
        try:
            self.assertEqual(self.calcular("b")["agrega"], ["borrador"])
        finally:
            os.remove(self.wts / "b" / "creative-board" / "pantallas" / "borrador.json")

    def test_pantalla_invalida_no_se_muestra_y_avisa(self):
        escribir(self.wts / "b" / "creative-board" / "pantallas" / "rota.json", '{"version": 1}')
        try:
            r = self.calcular("b")
            self.assertEqual(r["agrega"], [])
            self.assertIn("no cumplen el contrato", r["aviso"])
        finally:
            os.remove(self.wts / "b" / "creative-board" / "pantallas" / "rota.json")

    def test_rama_anterior_a_creative_board_compara_rutas(self):
        r = self.calcular("viejo")
        self.assertEqual(r["origen_pantallas"], "rutas")
        self.assertEqual(r["agrega"], ["nueva"])
        p = r["detalle"][0]
        self.assertEqual((p["origen"]["valor"], p["tamanos"], p["estado"]["nombre"]), ("/nueva/", ["escritorio"], "normal"))
        self.assertEqual(cb.validar_pantalla(p, "nueva", MAPA["tamanos"]), [])          # cumple el contrato

    def test_ruta_con_parametros_no_es_reproducible(self):
        p = cb_carriles._sintetica("/salas/[id]/", "BL-1", MAPA["tamanos"])
        self.assertFalse(p["estado"]["reproducible"])
        self.assertEqual(p["id"], "salas-id")
        self.assertEqual(cb_carriles.slug_ruta("/"), "inicio")

    def test_rutas_que_no_se_pueden_listar_no_rompen(self):
        ctx, perfil = self.contexto()
        perfil = dict(perfil, listar_rutas="python3 -c 'import sys; sys.exit(3)'")
        r = cb_carriles.calcular_pantallas(self.repo, ctx.dir, self.wts / "viejo", cb.commit_principal(ctx, perfil), perfil, MAPA["tamanos"])
        self.assertEqual(r["agrega"], [])
        self.assertIn("no se pudieron comparar", r["aviso"])


def esperar(cond, limite=25.0, paso=0.1):
    fin = time.time() + limite
    while time.time() < fin:
        if cond():
            return True
        time.sleep(paso)
    return False


class TestServidores(Escenario):
    """Servidores reales (`http.server`) con tope 2: la base más un carril."""
    tope = 2

    def setUp(self):
        ctx, perfil = self.contexto()
        self.visor = cb.Visor(ctx, perfil)
        self.visor.arrancar(4790)
        self.addCleanup(self.cerrar_visor)
        self.assertTrue(esperar(lambda: self.visor.base["estado"] == "vivo"), self.visor.base)
        self.car = self.visor.carriles
        self.assertEqual(len(self.car.derivados), 4)

    def cerrar_visor(self):
        self.visor.parar()
        time.sleep(0.5)

    def estado(self, ident):
        return next(c for c in self.car.lista() if c["id"] == ident)["servidor"]

    def vivo(self, ident):
        return esperar(lambda: self.estado(ident)["estado"] == "vivo")

    def test_abrir_levanta_su_servidor_con_puerto_e_intermediario_propios(self):
        self.assertEqual(self.estado("BL-001")["estado"], "apagado")
        self.car.abrir("BL-001")
        self.assertTrue(self.vivo("BL-001"), self.estado("BL-001"))
        s = self.estado("BL-001")
        self.assertEqual(len({s["puerto"], s["intermediario"], self.visor.base["puerto"], self.visor.base["intermediario"]}), 4)
        self.assertTrue(cb.responde_http(s["puerto"]))
        self.assertTrue(cb.responde_http(s["intermediario"]))
        self.assertTrue(cb.pid_vivo(s["pid"]))
        # el intermediario del carril sirve el worktree del carril, no la base
        escribir(self.wts / "a" / "solo-en-a.txt", "A")
        self.assertEqual(self.http(s["intermediario"], "/solo-en-a.txt"), 200)
        self.assertEqual(self.http(self.visor.base["intermediario"], "/solo-en-a.txt"), 404)
        os.remove(self.wts / "a" / "solo-en-a.txt")

    def http(self, puerto, ruta):
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", puerto, timeout=5)
        c.request("GET", ruta, headers={"Host": "127.0.0.1:%d" % puerto})
        r = c.getresponse()
        r.read()
        c.close()
        return r.status

    def test_el_estado_del_lienzo_incluye_carriles_con_sus_pantallas(self):
        est = self.visor.estado()
        c = next(x for x in est["carriles"]["carriles"] if x["id"] == "BL-001")
        self.assertEqual(c["pantallas"], {"agrega": ["pago"], "cambia": ["reservar"]})
        self.assertEqual(c["origen_pantallas"], "mapa")
        self.assertEqual({p["id"] for p in c["pantallas_detalle"]}, {"pago", "reservar"})
        archivo = json.loads((self.repo / "creative-board" / ".local" / "carriles.json").read_text())
        self.assertEqual(archivo["version"], 1)
        self.assertEqual(len(archivo["carriles"]), 4)
        self.assertNotIn("pantallas_detalle", archivo["carriles"][0])

    def test_tope_apaga_el_menos_usado_sin_pantallas_a_la_vista(self):
        self.car.abrir("BL-001")
        self.assertTrue(self.vivo("BL-001"))
        pid_a = self.estado("BL-001")["pid"]
        self.car.abrir("BL-003")                      # base + a = tope: a no tiene pantallas a la vista → se apaga
        self.assertTrue(self.vivo("BL-003"), self.estado("BL-003"))
        self.assertEqual(self.estado("BL-001")["estado"], "apagado")
        self.assertIn("tope", self.estado("BL-001")["aviso"])
        self.assertTrue(esperar(lambda: not cb.pid_vivo(pid_a)))

    def test_tope_con_todos_a_la_vista_deja_el_nuevo_apagado_con_aviso(self):
        self.car.abrir("BL-001")
        self.assertTrue(self.vivo("BL-001"))
        self.car.marcar_vista({"BL-001"})
        r = self.car.abrir("BL-003")
        self.assertEqual(r["servidor"]["estado"], "apagado")
        self.assertIn("tope de 2", r["servidor"]["aviso"])
        self.assertEqual(self.estado("BL-001")["estado"], "vivo")      # el que se ve no se toca
        self.assertEqual(self.visor.base["estado"], "vivo")            # ni la base

    def test_servidor_sin_uso_se_apaga(self):
        self.car.abrir("BL-001")
        self.assertTrue(self.vivo("BL-001"))
        pid = self.estado("BL-001")["pid"]
        self.car.inactividad = 0.2
        time.sleep(0.5)
        self.car.vigilar()
        self.assertEqual(self.estado("BL-001")["estado"], "apagado")
        self.assertTrue(esperar(lambda: not cb.pid_vivo(pid)))

    def test_servidor_con_pantallas_a_la_vista_no_se_apaga_por_inactividad(self):
        self.car.abrir("BL-001")
        self.assertTrue(self.vivo("BL-001"))
        self.car.inactividad = 0.0
        self.car.marcar_vista({"BL-001"})
        time.sleep(0.2)
        self.car.vigilar()
        self.assertEqual(self.estado("BL-001")["estado"], "vivo")

    def test_cerrar_un_carril(self):
        self.car.abrir("BL-001")
        self.assertTrue(self.vivo("BL-001"))
        pid = self.estado("BL-001")["pid"]
        self.assertEqual(self.car.cerrar("BL-001")["servidor"]["estado"], "apagado")
        self.assertTrue(esperar(lambda: not cb.pid_vivo(pid)))
        self.assertIsNone(self.car.cerrar("no-existe"))

    def test_carril_que_no_levanta_queda_en_construccion_sin_romper_lo_demas(self):
        self.visor.perfil["levantar"] = "python3 -c 'import sys; print(\"falta la dependencia\"); sys.exit(2)' {puerto}"
        self.car.abrir("BL-003")
        self.assertTrue(esperar(lambda: self.estado("BL-003")["estado"] == "en-construccion"), self.estado("BL-003"))
        s = self.estado("BL-003")
        self.assertIsNone(s["puerto"])
        self.assertIn("falta la dependencia", s["error"])
        self.assertEqual(self.visor.base["estado"], "vivo")
        self.assertEqual(len(self.visor.estado()["carriles"]["carriles"]), 4)      # el estado se sigue entregando
        # y se puede reintentar cuando se arregle
        self.visor.perfil["levantar"] = "python3 -m http.server {puerto} --bind 127.0.0.1"
        self.car.abrir("BL-003")
        self.assertTrue(self.vivo("BL-003"))

    def test_carril_sin_carpeta_de_app_no_corre_aislado(self):
        self.visor.perfil["carpeta"] = "no-existe"
        self.car.abrir("BL-003")
        self.assertTrue(esperar(lambda: self.estado("BL-003")["estado"] == "en-construccion"))
        self.assertIn("no puede correr aislada", self.estado("BL-003")["error"])

    def test_la_rama_integrada_apaga_su_servidor(self):
        extra = self.wts / "integrada"
        sh("git", "worktree", "add", "-q", str(extra), "-b", "feat/integrada", cwd=self.repo)
        self.car.refrescar()
        self.car.abrir("feat/integrada")
        self.assertTrue(self.vivo("feat/integrada"))
        pid = self.estado("feat/integrada")["pid"]
        sh("git", "worktree", "remove", "--force", str(extra), cwd=self.repo)
        sh("git", "branch", "-D", "feat/integrada", cwd=self.repo)
        self.car.refrescar()
        self.assertNotIn("feat/integrada", [c["id"] for c in self.car.lista()])
        self.assertTrue(esperar(lambda: not cb.pid_vivo(pid)))

    def test_parar_el_visor_no_deja_procesos(self):
        self.car.abrir("BL-001")
        self.assertTrue(self.vivo("BL-001"))
        s = self.estado("BL-001")
        pids = [s["pid"], self.visor.base["pid"]]
        puertos = [s["puerto"], s["intermediario"]]
        self.visor.parar()
        for pid in pids:
            self.assertTrue(esperar(lambda pid=pid: not cb.pid_vivo(pid)), "pid %s sigue vivo" % pid)
        for p in puertos:
            self.assertTrue(esperar(lambda p=p: not cb.responde_http(p, 0.3)), "el puerto %s sigue respondiendo" % p)
        self.assertEqual(self.car.lista()[0]["servidor"]["estado"], "apagado")

    def test_limpia_huerfanos_de_un_visor_que_cayo(self):
        self.car.abrir("BL-001")
        self.assertTrue(self.vivo("BL-001"))
        s = self.estado("BL-001")
        # simula un visor nuevo que arranca sobre el `carriles.json` del que cayó (sin `parar`)
        nuevo = cb_carriles.Carriles(self.visor)
        nuevo._limpiar_huerfanos()
        self.assertTrue(esperar(lambda: not cb.pid_vivo(s["pid"])))


class TestAppLenta(Escenario):
    """Una app que tarda más que «Espera de arranque» (hallazgos 1 y 2). Servidor de prueba: `sleep N; exec …`."""
    tope = 2
    SLEEP, ESPERA = 3, 1
    MARCA = "cbtest-lenta"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        p = (PERFIL % cls.tope).replace(
            "`python3 -m http.server {puerto} --bind 127.0.0.1`",
            "`sleep %d; exec python3 -m http.server {puerto} --bind 127.0.0.1 # %s`" % (cls.SLEEP, cls.MARCA)
        ).replace("Espera de arranque:** 20", "Espera de arranque:** %d" % cls.ESPERA)
        escribir(cls.repo / "backlog" / "PERFIL.md", p)

    def setUp(self):
        ctx, perfil = self.contexto()
        self.assertEqual(perfil["espera"], self.ESPERA)
        self.visor = cb.Visor(ctx, perfil)
        self.addCleanup(self.cerrar)
        self.visor.arrancar(4791)
        self.base = self.visor.bases["app"]

    def cerrar(self):
        self.visor.parar()
        time.sleep(0.5)
        subprocess.run(["pkill", "-f", self.MARCA])

    def test_la_app_lenta_se_recupera_sola(self):
        self.assertTrue(esperar(lambda: self.base.estado["estado"] == "error", 10), self.base.estado)
        self.assertTrue(esperar(lambda: self.base.estado["estado"] == "vivo", 15), self.base.estado)
        self.assertTrue(cb.responde_http(self.base.estado["puerto"]))

    def test_reintentar_una_base_en_error_no_deja_huerfano_el_servidor(self):
        self.assertTrue(esperar(lambda: self.base.estado["estado"] == "error", 10), self.base.estado)
        viejo, p_viejo = self.base.estado["pid"], self.base.estado["puerto"]
        self.assertTrue(cb.pid_vivo(viejo))
        self.visor.abrir_origen("app")
        self.assertTrue(esperar(lambda: not cb.pid_vivo(viejo), 8), "el servidor anterior quedó vivo")
        self.assertTrue(esperar(lambda: self.base.estado["pid"] not in (None, viejo), 8), self.base.estado)
        nuevo = self.base.estado["pid"]
        self.visor.parar()
        self.assertTrue(esperar(lambda: not cb.pid_vivo(nuevo), 8), "el servidor nuevo quedó vivo tras cerrar")
        self.assertTrue(esperar(lambda: not cb.responde_http(p_viejo, 0.3), 8))
        time.sleep(0.5)
        self.assertEqual(subprocess.run(["pgrep", "-f", self.MARCA], capture_output=True).returncode, 1)

    def test_cerrar_durante_el_arranque_no_deja_proceso_sin_registrar(self):
        # `setUp` ya lanzó el arranque: `detener` llega mientras `levantar` todavía no lanzó el proceso
        self.base.detener()
        time.sleep(self.SLEEP + 1.5)
        self.assertIsNone(self.base.proc)
        self.assertEqual(self.base.estado["estado"], "apagado")
        self.assertEqual(subprocess.run(["pgrep", "-f", self.MARCA], capture_output=True).returncode, 1,
                         "quedó un servidor que nadie registró")


class TestDosCarriles(Escenario):
    """Con tope 3 caben la base y dos carriles a la vez."""
    tope = 3
    setUp = TestServidores.setUp
    cerrar_visor = TestServidores.cerrar_visor
    estado = TestServidores.estado
    vivo = TestServidores.vivo

    def test_dos_carriles_abiertos_a_la_vez_no_comparten_puertos(self):
        for _ in range(3):                              # la carrera es de milisegundos: se repite para que se note
            self.car.abrir("BL-001")
            self.car.abrir("BL-003")
            self.assertTrue(self.vivo("BL-001") and self.vivo("BL-003"))
            a, b = self.estado("BL-001"), self.estado("BL-003")
            puertos = [a["puerto"], a["intermediario"], b["puerto"], b["intermediario"],
                       self.visor.base["puerto"], self.visor.base["intermediario"]]
            self.assertEqual(len(set(puertos)), 6, puertos)
            self.car.cerrar("BL-001")
            self.car.cerrar("BL-003")


class TestRutas(Escenario):
    def test_tabla_de_rutas(self):
        get, post = [], []
        cb_carriles.registrar_rutas(get, post)
        rutas = [p.pattern for p, _ in post]
        self.assertIn(r"^/api/carriles/([^/]+)/abrir$", rutas)
        self.assertIn(r"^/api/carriles/([^/]+)/cerrar$", rutas)
        self.assertTrue(any(p.match("/api/carriles/fix%2Fpie/abrir") for p, _ in post))
        self.assertTrue(any(p.match("/api/carriles/vista") for p, _ in post))
        self.assertTrue(any(p.pattern.startswith(r"^/api/carriles") for p, _ in cb.RUTAS_POST))   # cb.py las registró


class TestComentariosDelCarril(Escenario):
    """contrato.md §8.2: `contexto.carril` o commits del hilo que están en la rama y no en la base."""

    def test_asociacion(self):
        a = self.wts / "a"
        en_rama = sh("git", "rev-parse", "HEAD", cwd=a)
        en_base = sh("git", "rev-parse", "HEAD", cwd=self.repo)
        commits = cb_carriles.commits_de_rama(a, "main")
        self.assertIn(en_rama, commits)
        self.assertNotIn(en_base, commits)
        car = {"id": "BL-001", "origen": "app", "commits_rama": commits}
        def com(i, carril=None, *cs):
            return {"id": i, "contexto": {"carril": carril}, "hilo": [{"commit": k} for k in cs]}
        cs = [com("propio", "BL-001"), com("otro", "BL-009"), com("por-commit", None, en_rama),
              com("abreviado", None, en_rama[:7]), com("de-la-base", None, en_base), com("sin-nada")]
        self.assertEqual(cb_carriles.comentarios_del_carril(cs, car), ["propio", "por-commit", "abreviado"])
        self.assertEqual(cb_carriles.comentarios_del_carril(cs, dict(car, commits_rama=[])), ["propio"])   # sin git: solo el campo
        self.assertEqual(cb_carriles.comentarios_del_carril([dict(cs[0], origen="web")], car), [])

    def test_visor_dibuja_el_pin_atendido_en_la_tarjeta_del_carril(self):
        # BL-034: el pin sale de la misma lista de ids que el contador (`carriles[].comentarios`); sin copia de datos.
        v = Path(cb.__file__).parent / "visor"
        js, css = (v / "comentarios.js").read_text(), (v / "comentarios.css").read_text()
        self.assertIn("function atendidoEn", js)
        self.assertIn("x.comentarios || []", js)
        self.assertIn("if (!(c && atendidoEn(c, ficha))) guardarVigencia(r)", js)   # lo visto en la rama no pisa la vigencia
        self.assertIn(".cb-pin.atendido.aprox", css)
        # BL-036: «Ver en la rama» / «Ver donde se comentó» y el desplazamiento hasta el elemento
        self.assertIn("Ver en la rama", js)
        self.assertIn("cb:desplazar", js)
        self.assertIn("cb:desplazar", (v / "pantalla_comentarios.js").read_text())
        # la burbuja con contador muestra los comentarios de la pantalla; comentar es una acción aparte
        self.assertIn("+ Comentar esta pantalla", js)
        self.assertIn("C.pantallaFiltro = ficha.key", js)

    def test_sin_base_no_hay_commits(self):
        self.assertEqual(cb_carriles.commits_de_rama(self.wts / "a", None), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
