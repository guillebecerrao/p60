#!/usr/bin/env python3
"""Pruebas de cb_canal.py. Armado en un directorio temporal, sin visor ni red.

    python3 skills/creative-board/scripts/tests/test_canal.py
"""
import argparse
import copy
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path

CANAL = Path(__file__).resolve().parent.parent / "cb_canal.py"
sys.path.insert(0, str(CANAL.parent))
import cb_canal  # noqa: E402

PERFIL_ACTIVO = """# Perfil

## Repo y verificación

- **Rama principal:** `main` (en `framework/`)

## Creative Board

- **Activado:** sí
- **Levantar la app:** `npm run dev -- --port {puerto} --host 127.0.0.1`
- **Listar rutas:** `python3 herramientas/rutas.py`

## Estrategia

- **Fuente:** x
"""

BASE = {
    "version": 1, "id": "CB-0001", "texto": "Este botón se pierde contra el fondo.", "autor": "Ana",
    "creado": "2026-11-11T14:03:22Z", "actualizado": "2026-11-11T14:03:22Z", "camino": "ahora", "estado": "enviado",
    "ancla": {"tipo": "elemento", "pantalla": "reservar", "tamano": "movil", "selector": "#f > button",
              "etiqueta": "button", "texto": "Enviar", "huella_texto": "1k9x2af", "huella_html": "z81mq4",
              "html": "<button>Enviar</button>", "caja": {"x": 24, "y": 1312, "ancho": 342, "alto": 48},
              "fuente": {"archivo": "src/components/Form.astro", "linea": 41, "columna": 5}},
    "contexto": {"url": "/reservar/", "rama": "main", "commit": "a" * 40, "sucio": False, "carril": None,
                 "vista": None, "copia": None},
    "vigencia": {"marca": "vigente", "revisado": "2026-11-11T14:03:22Z", "commit": "a" * 40},
    "tomado": None, "ronda": None, "item": None, "hilo": [],
    "historial": [{"estado": "enviado", "fecha": "2026-11-11T14:03:22Z", "rol": "builder", "por": "Ana"}],
}


def ahora_iso(delta=0):
    return (datetime.now(timezone.utc) + timedelta(seconds=delta)).strftime("%Y-%m-%dT%H:%M:%SZ")


def escribir(ruta: Path, datos):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.parent / f".{ruta.name}.tmp"
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, ruta)


class Base(unittest.TestCase):
    def setUp(self):
        self._procs = []
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name).resolve()
        self.cb = self.repo / "creative-board"
        for d in ("comentarios", "rondas", "pantallas", ".local"):
            (self.cb / d).mkdir(parents=True)
        (self.repo / "backlog").mkdir()
        self.perfil = self.repo / "backlog" / "PERFIL.md"
        self.perfil.write_text(PERFIL_ACTIVO, encoding="utf-8")

    def tearDown(self):
        for p in self._procs:
            if p.poll() is None:
                p.kill()
            p.communicate()
        self._tmp.cleanup()

    def comentario(self, n=1, **cambios):
        c = copy.deepcopy(BASE)
        c["id"] = f"CB-{n:04d}"
        c.update(cambios)
        escribir(self.cb / "comentarios" / f"{c['id']}.json", c)
        return c

    def ronda(self, n, ids):
        escribir(self.cb / "rondas" / f"R-{n:03d}.json",
                 {"version": 1, "id": f"R-{n:03d}", "enviada": ahora_iso(), "comentarios": ids})

    def leer(self, n):
        return json.loads((self.cb / "comentarios" / f"CB-{n:04d}.json").read_text(encoding="utf-8"))

    def args(self, *a):
        return ["--dir", str(self.cb), "--perfil", str(self.perfil), *a]

    def correr(self, *a, timeout=30):
        r = subprocess.run([sys.executable, str(CANAL), *self.args(*a)], capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout, r.stderr

    def lanzar(self, *a):
        p = subprocess.Popen([sys.executable, str(CANAL), *self.args(*a)], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True)
        self._procs.append(p)
        return p


class TestEsperar(Base):
    def test_con_pendientes_termina_de_inmediato(self):
        self.comentario(1)
        t0 = time.monotonic()
        cod, out, _ = self.correr("esperar", "--por", "orq-1", "--tiempo", "20")
        self.assertEqual(cod, 0)
        self.assertLess(time.monotonic() - t0, 5)
        self.assertIn("CB-0001 · ahora · elemento · reservar@movil · base", out)
        self.assertTrue((self.cb / ".local" / "orquestadores" / "orq-1.json").exists())

    def test_envio_posterior_despierta_en_2_segundos(self):
        p = self.lanzar("esperar", "--por", "orq-1", "--tiempo", "30")
        time.sleep(1.2)
        self.assertIsNone(p.poll(), "debe seguir esperando sin pendientes")
        t0 = time.monotonic()
        self.comentario(2)
        out, _ = p.communicate(timeout=10)
        self.assertEqual(p.returncode, 0)
        self.assertLessEqual(time.monotonic() - t0, 2.5)
        self.assertIn("CB-0002", out)

    def test_ronda_solo_cuenta_con_su_archivo(self):
        self.comentario(1, camino="ronda", ronda="R-001")
        self.comentario(2, camino="ronda", ronda="R-001")
        p = self.lanzar("esperar", "--por", "orq-1", "--tiempo", "30")
        time.sleep(1.2)
        self.assertIsNone(p.poll(), "una ronda sin su archivo no es un envío")
        self.ronda(1, ["CB-0001", "CB-0002"])
        out, _ = p.communicate(timeout=10)
        self.assertEqual(p.returncode, 0)
        self.assertIn("1 ronda (R-001, 2 comentarios)", out)
        self.assertLess(out.index("R-001\n"), out.index("CB-0002"))

    def test_reabierto_y_borrador_y_tomado(self):
        self.comentario(1, estado="borrador", camino="ronda")
        self.comentario(2, estado="en-trabajo", tomado={"por": "x", "fecha": ahora_iso(), "agente": None})
        cod, _, err = self.correr("esperar", "--por", "orq-1", "--tiempo", "1")
        self.assertEqual(cod, 5, err)
        self.comentario(3, estado="reabierto")
        cod, out, _ = self.correr("esperar", "--por", "orq-1", "--tiempo", "5")
        self.assertEqual(cod, 0)
        self.assertIn("1 reabierto", out)

    def test_json(self):
        self.comentario(1)
        cod, out, _ = self.correr("--json", "esperar", "--por", "orq-1")
        self.assertEqual(cod, 0)
        d = json.loads(out)
        self.assertEqual(d["ahora"][0]["id"], "CB-0001")
        self.assertEqual(d["rondas"], [])


class TestPerfil(Base):
    def test_sin_seccion_o_desactivado_es_4(self):
        self.perfil.write_text("# Perfil\n\n## Repo y verificación\n", encoding="utf-8")
        self.assertEqual(self.correr("pendientes")[0], 4)
        self.perfil.write_text("## Creative Board\n\n- **Activado:** no (2026-11-10, sin interfaz)\n", encoding="utf-8")
        cod, _, err = self.correr("pendientes")
        self.assertEqual(cod, 4)
        self.assertTrue(err.startswith("cb:"))

    def test_falta_dato_obligatorio_se_nombra(self):
        self.perfil.write_text("## Creative Board\n\n- **Activado:** sí\n- **Levantar la app:** `x {puerto}`\n",
                               encoding="utf-8")
        cod, _, err = self.correr("pendientes")
        self.assertEqual(cod, 4)
        self.assertIn("Listar rutas", err)

    def test_sin_carpeta_es_4(self):
        cod, _, _ = subprocess.run([sys.executable, str(CANAL), "--dir", str(self.repo / "no-existe"), "--perfil",
                                    str(self.perfil), "pendientes"], capture_output=True, text=True).returncode, 0, 0
        self.assertEqual(cod, 4)


class TestPendientesYVer(Base):
    def test_sin_pendientes(self):
        cod, out, _ = self.correr("pendientes")
        self.assertEqual((cod, out.strip()), (0, "sin pendientes"))

    def test_todos_y_filtro(self):
        self.comentario(1)
        self.comentario(2, estado="en-trabajo", tomado={"por": "orq-9", "fecha": ahora_iso(), "agente": "ag"})
        self.comentario(3, estado="resuelto")
        _, out, _ = self.correr("pendientes", "--todos")
        self.assertIn("CB-0001", out)
        self.assertIn("CB-0002 · tomado por orq-9", out)
        self.assertIn("CB-0003 · resuelto", out)
        self.assertEqual(self.correr("pendientes", "--camino", "ronda")[1].strip(), "sin pendientes")

    def test_ver(self):
        self.comentario(1, contexto=dict(BASE["contexto"], copia="copias/CB-0001.html", sucio=True))
        escribir(self.cb / "pantallas" / "reservar.json", {"version": 1, "id": "reservar", "nombre": "Reservar",
                 "origen": {"tipo": "ruta", "valor": "/reservar/"}, "estado": {"nombre": "normal", "reproducible": True,
                 "pasos": []}, "tamanos": ["movil"], "item": None, "conexiones": [], "retirada": None,
                 "archivos": ["src/pages/reservar.astro"]})
        cod, out, _ = self.correr("ver", "CB-0001")
        self.assertEqual(cod, 0)
        for s in ("Este botón se pierde", "#f > button", "src/components/Form.astro:41:5", "CAMBIOS SIN COMMITEAR",
                  str(self.cb.resolve() / "copias" / "CB-0001.html"), "src/pages/reservar.astro"):
            self.assertIn(s, out)
        cod, out, _ = self.correr("--json", "ver", "CB-0001")
        d = json.loads(out)
        self.assertTrue(d["copia_absoluta"].endswith("copias/CB-0001.html"))
        self.assertEqual(d["pantalla"]["id"], "reservar")
        self.assertEqual(self.correr("ver", "CB-0099")[0], 4)
        self.assertEqual(self.correr("ver", "malo")[0], 2)


class TestIlegiblesYAnclas(Base):
    """Hallazgos 3 y 4 de la revisión independiente."""

    def test_comentario_ilegible_no_detiene_pendientes_ni_esperar(self):
        self.comentario(1)
        (self.cb / "comentarios" / "CB-0002.json").write_text("<<<<<<< HEAD\n{}\n=======\n{}\n>>>>>>> otra\n", encoding="utf-8")
        escribir(self.cb / "comentarios" / "CB-0003.json", dict(copy.deepcopy(BASE), id="CB-0003", version=2))
        cod, out, err = self.correr("pendientes")
        self.assertEqual(cod, 0, err)
        self.assertIn("CB-0001", out)
        self.assertIn("CB-0002.json", err)                       # avisa por la salida de errores
        cod, out, err = self.correr("esperar", "--por", "orq-1", "--tiempo", "5")
        self.assertEqual(cod, 0, err)
        self.assertIn("CB-0001", out)

    def test_ilegible_pedido_por_nombre_sigue_siendo_70(self):
        (self.cb / "comentarios" / "CB-0002.json").write_text("<<<<<<< HEAD\n", encoding="utf-8")
        self.assertEqual(self.correr("ver", "CB-0002")[0], 70)

    def test_ver_con_ancla_de_pantalla_maliciosa_no_lee_fuera_del_tablero(self):
        escribir(self.repo / "secreto.json", {"version": 1, "id": "secreto", "nombre": "NO DEBE LEERSE",
                 "origen": {"tipo": "ruta", "valor": "/"}, "estado": {"nombre": "normal"}, "archivos": []})
        c = copy.deepcopy(BASE)
        c["ancla"]["pantalla"] = "../secreto"
        c["contexto"]["copia"] = "../secreto.json"
        escribir(self.cb / "comentarios" / "CB-0001.json", c)
        cod, out, err = self.correr("--json", "ver", "CB-0001")
        self.assertEqual(cod, 0, err)
        d = json.loads(out)
        self.assertIsNone(d["pantalla"])
        self.assertIsNone(d["copia_absoluta"])
        self.assertNotIn("NO DEBE LEERSE", out)
        cod, out, _ = self.correr("ver", "CB-0001")
        self.assertNotIn("NO DEBE LEERSE", out)
        self.assertNotIn("secreto.json", out)


class TestTomar(Base):
    def test_tomar_dos_veces(self):
        self.comentario(1)
        cod, out, _ = self.correr("tomar", "CB-0001", "--por", "orq-a", "--agente", "ag-1", "--item", "BL-014")
        self.assertEqual((cod, out.strip()), (0, "CB-0001 tomado"))
        c = self.leer(1)
        self.assertEqual(c["estado"], "en-trabajo")
        self.assertEqual((c["tomado"]["por"], c["tomado"]["agente"], c["item"]), ("orq-a", "ag-1", "BL-014"))
        self.assertEqual(c["historial"][-1]["rol"], "orquestador")
        cod, out, _ = self.correr("tomar", "CB-0001", "--por", "orq-b")
        self.assertEqual(cod, 3)
        self.assertIn("ya lo tomó orq-a", out)
        self.assertEqual(self.leer(1)["tomado"]["por"], "orq-a")
        # el mismo orquestador completa el agente sin cambiar el estado
        self.assertEqual(self.correr("tomar", "CB-0001", "--por", "orq-a", "--agente", "ag-2")[0], 0)
        self.assertEqual(self.leer(1)["tomado"]["agente"], "ag-2")
        self.assertEqual(len(self.leer(1)["historial"]), 2)

    def test_varios_y_no_existe(self):
        self.comentario(1)
        self.comentario(2)
        cod, out, _ = self.correr("tomar", "CB-0001", "CB-0099", "CB-0002", "--por", "orq-a")
        self.assertEqual(cod, 4)
        self.assertEqual(self.leer(1)["estado"], "en-trabajo")
        self.assertEqual(self.leer(2)["estado"], "en-trabajo")

    def test_no_se_toma_lo_que_no_esta_pendiente(self):
        self.comentario(1, estado="borrador", camino="ronda")
        self.comentario(2, estado="resuelto")
        self.comentario(3, camino="ronda", ronda="R-001")            # ronda sin archivo
        for n in (1, 2, 3):
            self.assertEqual(self.correr("tomar", f"CB-{n:04d}", "--por", "orq-a")[0], 3)

    def test_retomar_huerfano(self):
        self.comentario(1, estado="en-trabajo", tomado={"por": "orq-muerto", "fecha": ahora_iso(-7200), "agente": "a"})
        self.assertEqual(self.correr("tomar", "CB-0001", "--por", "orq-b")[0], 3)
        self.assertEqual(self.correr("tomar", "CB-0001", "--por", "orq-b", "--retomar")[0], 0)
        c = self.leer(1)
        self.assertEqual(c["tomado"]["por"], "orq-b")
        self.assertEqual(c["historial"][-1]["nota"], "retomado de orq-muerto")

    def test_carrera_un_solo_ganador(self):
        self.comentario(1)
        procs = [self.lanzar("tomar", "CB-0001", "--por", f"orq-{i}") for i in range(8)]
        codigos = sorted(p.wait(timeout=60) for p in procs)
        self.assertEqual(codigos, [0] + [3] * 7)
        c = self.leer(1)
        self.assertEqual(c["estado"], "en-trabajo")
        self.assertEqual(len([h for h in c["historial"] if h["estado"] == "en-trabajo"]), 1)


class TestResponderYMover(Base):
    def tomado(self, n=1):
        self.comentario(n, estado="en-trabajo", tomado={"por": "orq-a", "fecha": ahora_iso(), "agente": "ag"})

    def test_responder_resuelto(self):
        self.tomado()
        cod, out, _ = self.correr("responder", "CB-0001", "Listo: color principal.", "--rol", "agente", "--por", "ag",
                                  "--estado", "resuelto", "--commit", "b" * 40)
        self.assertEqual(cod, 0, out)
        c = self.leer(1)
        self.assertEqual(c["estado"], "resuelto")
        self.assertEqual(c["hilo"][0]["commit"], "b" * 40)
        self.assertEqual(c["historial"][-1], {**c["historial"][-1], "estado": "resuelto", "rol": "agente", "por": "ag"})

    def test_responder_rechazos(self):
        self.tomado()
        self.assertEqual(self.correr("responder", "CB-0001", "  ", "--rol", "agente", "--por", "ag")[0], 2)
        self.assertEqual(self.correr("responder", "CB-0001", "x", "--rol", "agente", "--por", "ag",
                                     "--estado", "verificado")[0], 2)
        self.assertEqual(self.correr("responder", "CB-0001", "x", "--rol", "agente", "--por", "ag",
                                     "--estado", "enviado")[0], 2)
        self.assertEqual(self.correr("responder", "CB-0001", "x", "--rol", "juez", "--por", "ag")[0], 2)
        self.assertEqual(self.correr("responder", "CB-0001", "x", "--rol", "agente", "--por", "ag",
                                     "--commit", "zzzz")[0], 2)
        self.assertEqual(self.correr("responder", "CB-0099", "x", "--rol", "agente", "--por", "ag")[0], 4)
        self.comentario(2)                                            # enviado: no se resuelve sin tomarlo
        self.assertEqual(self.correr("responder", "CB-0002", "x", "--rol", "agente", "--por", "ag",
                                     "--estado", "resuelto")[0], 3)
        self.assertEqual(self.leer(2)["estado"], "enviado")

    def test_responder_sin_estado_solo_anota(self):
        self.tomado()
        self.assertEqual(self.correr("responder", "CB-0001", "¿Es el botón de arriba?", "--rol", "agente", "--por", "ag")[0], 0)
        c = self.leer(1)
        self.assertEqual((c["estado"], len(c["hilo"]), len(c["historial"])), ("en-trabajo", 1, 1))

    def test_mover_ya_no_aplica_exige_nota(self):
        self.tomado()
        m = ["mover", "CB-0001", "ya-no-aplica", "--rol", "agente", "--por", "ag"]
        self.assertEqual(self.correr(*m)[0], 2)
        self.assertEqual(self.correr(*m, "--nota", "ya no aplica porque el botón se eliminó")[0], 0)
        c = self.leer(1)
        self.assertEqual(c["estado"], "ya-no-aplica")
        self.assertIn("se eliminó", c["hilo"][-1]["texto"])

    def test_mover_nunca_deja_estados_del_builder(self):
        self.tomado(1)
        self.comentario(2, estado="resuelto")
        for n in (1, 2):
            for est in ("verificado", "enviado", "reabierto", "en-trabajo"):
                cod, _, _ = self.correr("mover", f"CB-{n:04d}", est, "--rol", "orquestador", "--por", "orq-a",
                                        "--nota", "x")
                self.assertEqual(cod, 2, (n, est))
        self.assertEqual(self.leer(2)["estado"], "resuelto")
        self.assertEqual(self.leer(1)["estado"], "en-trabajo")
        self.assertEqual(self.correr("mover", "CB-0001", "fantasma", "--rol", "orquestador", "--por", "o")[0], 2)

    def test_devolver_a_la_ronda(self):
        self.tomado()
        m = ["mover", "CB-0001", "borrador", "--rol", "orquestador", "--por", "orq-a"]
        self.assertEqual(self.correr(*m, "--nota", "x")[0], 2)                      # sin --camino ronda
        self.assertEqual(self.correr(*m, "--camino", "ronda")[0], 2)                # sin nota
        self.assertEqual(self.correr("mover", "CB-0001", "borrador", "--rol", "agente", "--por", "ag",
                                     "--camino", "ronda", "--nota", "x")[0], 3)     # rol no permitido
        cod, _, _ = self.correr(*m, "--camino", "ronda", "--nota", "Es mayor: toca tres pantallas")
        self.assertEqual(cod, 0)
        c = self.leer(1)
        self.assertEqual((c["estado"], c["camino"], c["tomado"], c["ronda"]), ("borrador", "ronda", None, None))
        self.assertEqual(c["hilo"][-1]["texto"], "Es mayor: toca tres pantallas")
        self.assertEqual(self.correr(*m, "--camino", "ronda", "--nota", "otra vez")[0], 3)  # ya es borrador
        self.comentario(2, estado="resuelto")
        self.assertEqual(self.correr("mover", "CB-0002", "borrador", "--rol", "orquestador", "--por", "o",
                                     "--camino", "ronda", "--nota", "x")[0], 3)

    def test_mover_solo_item(self):
        self.tomado()
        cod, _, _ = self.correr("mover", "CB-0001", "en-trabajo", "--rol", "orquestador", "--por", "orq-a",
                                "--item", "BL-020")
        self.assertEqual(cod, 0)
        c = self.leer(1)
        self.assertEqual((c["estado"], c["item"], len(c["historial"])), ("en-trabajo", "BL-020", 1))
        self.assertEqual(self.correr("mover", "CB-0001", "en-trabajo", "--rol", "orquestador", "--por", "o",
                                     "--item", "20")[0], 2)

    def test_version_mayor_no_se_escribe(self):
        self.comentario(1, version=2)
        cod, _, err = self.correr("tomar", "CB-0001", "--por", "orq-a")
        self.assertEqual(cod, 70, err)
        self.assertEqual(self.leer(1)["version"], 2)

    def test_conserva_campos_desconocidos(self):
        self.comentario(1, extra={"x": 1})
        self.correr("tomar", "CB-0001", "--por", "orq-a")
        self.assertEqual(self.leer(1)["extra"], {"x": 1})


class TestConcurrencia(Base):
    def test_respuestas_simultaneas_no_se_pierden(self):
        self.comentario(1, estado="en-trabajo", tomado={"por": "orq-a", "fecha": ahora_iso(), "agente": None})
        n = 12
        procs = [self.lanzar("responder", "CB-0001", f"nota {i}", "--rol", "agente", "--por", f"ag{i}")
                 for i in range(n)]
        self.assertEqual([p.wait(timeout=60) for p in procs], [0] * n)
        c = self.leer(1)                                   # JSON válido y completo
        self.assertEqual(sorted(h["texto"] for h in c["hilo"]), sorted(f"nota {i}" for i in range(n)))
        self.assertEqual([f.name for f in (self.cb / "comentarios").iterdir()], ["CB-0001.json"])

    def test_hilos_en_el_mismo_proceso(self):
        self.comentario(1, estado="en-trabajo", tomado={"por": "orq-a", "fecha": ahora_iso(), "agente": None})
        errores = []

        def hacer(i):
            a = argparse.Namespace(dir=str(self.cb), perfil=str(self.perfil), json=False, id="CB-0001",
                                   texto=f"h{i}", rol="agente", por=f"ag{i}", estado=None, commit=None)
            cod = cb_canal._envolver(cb_canal.cmd_responder)(a)
            if cod != 0:
                errores.append(cod)
        hilos = [threading.Thread(target=hacer, args=(i,)) for i in range(10)]
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            [h.start() for h in hilos]
            [h.join() for h in hilos]
        self.assertEqual(errores, [])
        self.assertEqual(len(self.leer(1)["hilo"]), 10)

    def test_candado_abandonado_se_rompe(self):
        self.comentario(1)
        lock = self.cb / ".local" / "candado"
        lock.write_text("999 viejo\n")
        viejo = time.time() - 60
        os.utime(lock, (viejo, viejo))
        self.assertEqual(self.correr("tomar", "CB-0001", "--por", "orq-a")[0], 0)
        self.assertFalse(lock.exists())

    def test_candado_vivo_bloquea_hasta_liberarse(self):
        self.comentario(1)
        lock = self.cb / ".local" / "candado"
        lock.write_text("1 vivo\n")
        p = self.lanzar("tomar", "CB-0001", "--por", "orq-a")
        time.sleep(1)
        self.assertIsNone(p.poll())
        lock.unlink()
        self.assertEqual(p.wait(timeout=20), 0)


def git(repo, *a):
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@e.x", GIT_COMMITTER_NAME="t",
               GIT_COMMITTER_EMAIL="t@e.x")
    return subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True, text=True, env=env).stdout.strip()


class TestPuestaAlDia(Base):
    def setUp(self):
        super().setUp()
        git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "src" / "pages").mkdir(parents=True)
        (self.repo / "src" / "pages" / "reservar.astro").write_text("a\n")
        (self.repo / "src" / "pages" / "inicio.astro").write_text("a\n")
        (self.repo / "src" / "pages" / "nueva.astro").write_text("a\n")
        git(self.repo, "add", "src")
        git(self.repo, "commit", "-qm", "base")
        self.c0 = git(self.repo, "rev-parse", "HEAD")
        pant = lambda i, arch: {"version": 1, "id": i, "nombre": i, "origen": {"tipo": "ruta", "valor": f"/{i}/"},
                                "estado": {"nombre": "normal", "reproducible": True, "pasos": []},
                                "tamanos": ["movil"], "item": None, "conexiones": [], "retirada": None,
                                **({"archivos": arch} if arch else {})}
        escribir(self.cb / "pantallas" / "reservar.json", pant("reservar", ["src/pages/reservar.astro"]))
        escribir(self.cb / "pantallas" / "inicio.json", pant("inicio", ["src/pages/inicio.astro"]))
        escribir(self.cb / "pantallas" / "suelta.json", pant("suelta", None))
        retirada = pant("vieja", ["src/pages/vieja.astro"])
        retirada["retirada"] = {"fecha": ahora_iso(), "commit": self.c0, "motivo": "m"}
        escribir(self.cb / "pantallas" / "vieja.json", retirada)
        escribir(self.cb / "mapa.json", {"version": 1, "producto": "Agenda Vecinal", "tamanos": {},
                                         "flujos": [], "sincronizado": {"commit": self.c0, "fecha": ahora_iso()}})
        # los comentarios del tablero no se versionan en este repo de prueba
        (self.repo / ".gitignore").write_text("creative-board/\nbacklog/\n")

    def pda(self, *extra):
        # --ping-espera 0: sin ping, para no esperar a sesiones muertas (el ping tiene sus propias pruebas)
        return self.correr("--json", "puesta-al-dia", "--por", "orq-nuevo", "--ping-espera", "0", *extra)

    def vig(self, n):
        return self.leer(n)["vigencia"]["marca"]

    def comentar_vigente(self, n, pantalla, **extra):
        a = extra.pop("ancla", None) or dict(BASE["ancla"], pantalla=pantalla, fuente=None)
        self.comentario(n, ancla=a, vigencia={"marca": "vigente", "revisado": ahora_iso(), "commit": self.c0}, **extra)

    def test_huerfanos_por_senal_de_vida(self):
        for n, por in ((1, "orq-nuevo"), (2, "orq-vivo"), (3, "orq-viejo"), (4, "orq-sin-senal")):
            self.comentario(n, estado="en-trabajo", tomado={"por": por, "fecha": ahora_iso(-9000), "agente": "a"})
        self.comentario(5)
        escribir(self.cb / ".local" / "orquestadores" / "orq-vivo.json",
                 {"version": 1, "id": "orq-vivo", "latido": ahora_iso(-120)})
        escribir(self.cb / ".local" / "orquestadores" / "orq-viejo.json",
                 {"version": 1, "id": "orq-viejo", "latido": ahora_iso(-3600)})
        cod, out, err = self.pda()
        self.assertEqual(cod, 0, err)
        s = json.loads(out)["sin_atender"]
        ids = lambda k: [x["id"] for x in s[k]]
        self.assertEqual(ids("pendientes"), ["CB-0005"])
        self.assertEqual(ids("propios"), ["CB-0001"])
        self.assertEqual(ids("ajenos_vivos"), ["CB-0002"])
        self.assertEqual(sorted(ids("huerfanos")), ["CB-0003", "CB-0004"])
        # no toma nada
        self.assertEqual(self.leer(3)["tomado"]["por"], "orq-viejo")
        self.assertEqual(self.leer(5)["estado"], "enviado")
        # --vida-min cambia la frontera
        s = json.loads(self.pda("--vida-min", "1")[1])["sin_atender"]
        self.assertIn("CB-0002", [x["id"] for x in s["huerfanos"]])
        # texto: el primer renglón es el resumen
        cod, out, _ = self.correr("puesta-al-dia", "--por", "orq-nuevo", "--ping-espera", "0")
        self.assertTrue(out.startswith("puesta al día ·"))
        for b in ("1. Sin atender", "2. Mapa contra código", "3. Vigencia"):
            self.assertIn(b, out)

    def _tomados(self, por, n=3):
        self.comentario(n, estado="en-trabajo", tomado={"por": por, "fecha": ahora_iso(-9000), "agente": "a"})
        escribir(self.cb / ".local" / "orquestadores" / f"{por}.json",
                 {"version": 1, "id": por, "latido": ahora_iso(-3600)})

    def huerfanos(self, out):
        return [x["id"] for x in json.loads(out)["sin_atender"]["huerfanos"]]

    def test_ping_sesion_viva_responde(self):
        self._tomados("orq-ocupado")
        esp = self.lanzar("esperar", "--por", "orq-ocupado", "--intervalo", "0.1")
        time.sleep(0.5)  # ya hizo su latido inicial: lo envejecemos de nuevo
        escribir(self.cb / ".local" / "orquestadores" / "orq-ocupado.json",
                 {"version": 1, "id": "orq-ocupado", "latido": ahora_iso(-3600)})
        t0 = time.monotonic()
        cod, out, err = self.correr("--json", "puesta-al-dia", "--por", "orq-nuevo", "--ping-espera", "15")
        self.assertEqual(cod, 0, err)
        self.assertLess(time.monotonic() - t0, 10)
        s = json.loads(out)["sin_atender"]
        self.assertEqual(self.huerfanos(out), [])
        self.assertEqual([x["id"] for x in s["ajenos_vivos"]], ["CB-0003"])
        self.assertIsNone(esp.poll(), "el esperar no debe terminar al responder")
        self.assertEqual(list((self.cb / ".local" / "pings").glob("ping-*")), [])
        self.assertEqual(self.leer(3)["tomado"]["por"], "orq-ocupado")  # nunca se retoma solo
        # el esperar sigue vivo y atiende envíos
        self.comentario(7)
        self.ronda(1, ["CB-0007"])
        self.assertTrue(esp.communicate(timeout=10)[0])

    def test_ping_sesion_muerta_es_huerfana(self):
        self._tomados("orq-muerto")
        t0 = time.monotonic()
        cod, out, _ = self.correr("--json", "puesta-al-dia", "--por", "orq-nuevo", "--ping-espera", "1.5")
        self.assertEqual(cod, 0)
        self.assertGreaterEqual(time.monotonic() - t0, 1.4)
        self.assertEqual(self.huerfanos(out), ["CB-0003"])
        self.assertEqual(list((self.cb / ".local" / "pings").glob("ping-*")), [])  # limpia su ping

    def test_dos_puestas_al_dia_pinguean_a_la_vez(self):
        self._tomados("orq-ocupado")
        self._tomados("orq-muerto", 4)
        self.lanzar("esperar", "--por", "orq-ocupado", "--intervalo", "0.1")
        time.sleep(0.5)
        escribir(self.cb / ".local" / "orquestadores" / "orq-ocupado.json",
                 {"version": 1, "id": "orq-ocupado", "latido": ahora_iso(-3600)})
        ps = [subprocess.Popen([sys.executable, str(CANAL), *self.args("--json", "puesta-al-dia", "--por", por,
                                                                        "--ping-espera", "6")],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
              for por in ("orq-a", "orq-b")]
        self._procs += ps
        for p in ps:
            out, err = p.communicate(timeout=30)
            self.assertEqual(p.returncode, 0, err)
            self.assertEqual(self.huerfanos(out), ["CB-0004"])
        self.assertEqual(list((self.cb / ".local" / "pings").glob("ping-*")), [])

    def test_ping_viejo_se_limpia_y_atender_ignora_ajenos(self):
        d = self.cb / ".local" / "pings"
        viejo = d / "ping-orq-x--orq-y.json"
        escribir(viejo, {"version": 1, "para": "orq-x", "de": "orq-y", "enviado": ahora_iso(-9000)})
        os.utime(viejo, (time.time() - 9000, time.time() - 9000))
        ajeno = d / "ping-otro--orq-y.json"
        escribir(ajeno, {"version": 1, "para": "otro", "de": "orq-y", "enviado": ahora_iso()})
        self.assertFalse(cb_canal.atender_pings(self.cb, "orq-z"))
        cb_canal.limpiar_pings_viejos(self.cb)
        self.assertFalse(viejo.exists())
        self.assertTrue(ajeno.exists())
        self.assertTrue(cb_canal.atender_pings(self.cb, "otro"))
        self.assertFalse(ajeno.exists())

    def test_mapa_contra_codigo(self):
        (self.repo / "src" / "pages" / "reservar.astro").write_text("b\n")
        (self.repo / "src" / "pages" / "nueva.astro").write_text("b\n")
        (self.repo / "README.md").write_text("x\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "cambia reservar y nueva")
        cod, out, err = self.pda()
        self.assertEqual(cod, 0, err)
        m = json.loads(out)["mapa"]
        self.assertEqual(m["desde"], self.c0)
        self.assertEqual(m["commits"], 1)
        self.assertEqual([p["id"] for p in m["pantallas_afectadas"]], ["reservar"])
        self.assertEqual(m["archivos_sin_pantalla"], ["src/pages/nueva.astro"])
        self.assertEqual(m["pantallas_sin_archivos"], ["suelta"])

    def test_mapa_sin_sincronizar(self):
        mapa = json.loads((self.cb / "mapa.json").read_text())
        mapa["sincronizado"] = None
        escribir(self.cb / "mapa.json", mapa)
        cod, out, _ = self.pda()
        self.assertEqual(cod, 0)
        self.assertIsNone(json.loads(out)["mapa"]["desde"])

    def test_vigencia_sin_navegador(self):
        self.comentar_vigente(1, "reservar")
        self.comentar_vigente(2, "inicio")
        self.comentar_vigente(3, "suelta")
        self.comentar_vigente(4, "vieja")
        self.comentar_vigente(5, "reservar", ancla={"tipo": "lienzo"})
        self.comentar_vigente(6, "reservar", estado="verificado")
        self.comentar_vigente(7, "reservar", estado="resuelto")
        c8 = copy.deepcopy(BASE["ancla"])
        c8.update(tipo="conexion", pantalla="inicio", conexion="no-esta")
        c8.pop("tamano")
        self.comentar_vigente(8, "inicio", ancla=c8)
        self.comentar_vigente(9, "reservar")
        c9 = self.leer(9)
        c9["vigencia"]["marca"] = "cambio"
        escribir(self.cb / "comentarios" / "CB-0009.json", c9)
        (self.repo / "src" / "pages" / "reservar.astro").write_text("b\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "cambia reservar")
        antes_actualizado = self.leer(1)["actualizado"]
        cod, out, err = self.pda()
        self.assertEqual(cod, 0, err)
        self.assertEqual(self.vig(1), "por-revisar")
        self.assertEqual(self.vig(2), "vigente")
        self.assertEqual(self.vig(3), "por-revisar")        # la pantalla no declara archivos
        self.assertEqual(self.vig(4), "ancla-perdida")       # pantalla retirada
        self.assertEqual(self.vig(5), "vigente")             # lienzo
        self.assertEqual(self.vig(6), "vigente")             # cerrado: no se recalcula
        self.assertEqual(self.leer(6)["vigencia"]["commit"], self.c0)
        self.assertEqual(self.vig(7), "por-revisar")         # espera al builder: sí
        self.assertEqual(self.vig(8), "ancla-perdida")       # conexión que ya no está
        self.assertEqual(self.vig(9), "cambio")              # lo fijó el visor: no se degrada
        self.assertEqual(self.leer(1)["vigencia"]["commit"], git(self.repo, "rev-parse", "main"))
        self.assertEqual(self.leer(1)["actualizado"], antes_actualizado)
        cambios = {x["id"]: (x["antes"], x["ahora"]) for x in json.loads(out)["vigencia"]}
        self.assertEqual(cambios["CB-0001"], ("vigente", "por-revisar"))
        self.assertNotIn("CB-0002", cambios)
        # segunda corrida: sin novedades
        self.assertEqual(json.loads(self.pda()[1])["vigencia"], [])

    def test_archivo_fuente_del_ancla_cuenta(self):
        a = dict(BASE["ancla"], pantalla="inicio")
        a["fuente"] = {"archivo": "src/pages/reservar.astro", "linea": 1, "columna": 1}
        self.comentario(1, ancla=a, vigencia={"marca": "vigente", "revisado": ahora_iso(), "commit": self.c0})
        (self.repo / "src" / "pages" / "reservar.astro").write_text("b\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "x")
        self.pda()
        self.assertEqual(self.vig(1), "por-revisar")


class TestRegistrar(Base):
    def test_registrar_en_otro_analizador(self):
        ap = argparse.ArgumentParser()
        ap.add_argument("--dir")
        ap.add_argument("--perfil")
        ap.add_argument("--json", action="store_true")
        sub = ap.add_subparsers(dest="cmd")
        nombres = cb_canal.registrar(sub)
        self.assertEqual(set(nombres), {"esperar", "pendientes", "ver", "tomar", "responder", "mover", "puesta-al-dia",
                                     "aprobaciones", "tomar-aprobacion", "resolver-aprobacion"})
        self.comentario(1)
        a = ap.parse_args(["--dir", str(self.cb), "--perfil", str(self.perfil), "--json", "pendientes"])
        buf = io.StringIO()
        with redirect_stdout(buf):
            cod = a.func(a)
        self.assertEqual(cod, 0)
        self.assertEqual(json.loads(buf.getvalue())["ahora"][0]["id"], "CB-0001")
        # las opciones globales también valen después del subcomando
        a = ap.parse_args(["pendientes", "--dir", str(self.cb), "--perfil", str(self.perfil)])
        with redirect_stdout(io.StringIO()):
            self.assertEqual(a.func(a), 0)


if __name__ == "__main__":
    unittest.main(verbosity=1)
