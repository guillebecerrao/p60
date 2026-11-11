#!/usr/bin/env python3
"""Pruebas de cb_comentarios.py (lado del servidor de la pieza «Comentarios»). Directorio temporal, sin navegador.

    python3 skills/creative-board/scripts/tests/test_comentarios.py
"""
import base64
import copy
import hashlib
import http.client
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AQUI))
import cb  # noqa: E402
import cb_canal  # noqa: E402
import cb_comentarios  # noqa: E402
from cb_comentarios import Comentarios, Rechazo  # noqa: E402

CB_PY = AQUI / "cb.py"
PERFIL = """# Perfil

## Personas

- **Responsable:** Ana. Aprueba alcance.

## Repo y verificación

- **Rama principal:** `main`

## Creative Board

- **Activado:** sí
- **Levantar la app:** `npm run dev -- --port {puerto} --host 127.0.0.1`
- **Listar rutas:** `python3 rutas.py`
"""
COMMIT = "c" * 40
ELEMENTO = {"tipo": "elemento", "pantalla": "reservar", "tamano": "movil", "selector": "#f > button:nth-of-type(2)",
            "etiqueta": "button", "texto": "Enviar", "huella_texto": "1k9x2af", "huella_html": "z81mq4",
            "html": "<button>Enviar</button>", "caja": {"x": 24, "y": 1312, "ancho": 342, "alto": 48},
            "fuente": {"archivo": "/ajeno/fuera/Form.astro", "linea": 41, "columna": 5}}
VISTA = {"ancho": 390, "alto": 844, "scroll_x": 0, "scroll_y": 760}


def pantalla(pid, **extra):
    p = {"version": 1, "id": pid, "nombre": pid, "flujo": None, "origen": {"tipo": "ruta", "valor": "/" + pid + "/"},
         "estado": {"nombre": "normal", "reproducible": True, "pasos": []}, "tamanos": ["movil", "escritorio"],
         "item": None, "conexiones": [], "retirada": None}
    p.update(extra)
    return p


def escribir(ruta, datos):
    Path(ruta).parent.mkdir(parents=True, exist_ok=True)
    Path(ruta).write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name).resolve()
        self.cb = self.repo / "creative-board"
        for d in ("comentarios", "rondas", "pantallas", ".local", "copias"):
            (self.cb / d).mkdir(parents=True)
        (self.repo / "backlog").mkdir()
        self.perfil = self.repo / "backlog" / "PERFIL.md"
        self.perfil.write_text(PERFIL, encoding="utf-8")
        escribir(self.cb / "mapa.json", {"version": 1, "producto": "Prueba", "tamanos": {
            "movil": {"ancho": 390, "alto": 844}, "escritorio": {"ancho": 1280, "alto": 800}},
            "flujos": [], "sincronizado": None})
        escribir(self.cb / "pantallas" / "reservar.json", pantalla("reservar", conexiones=[
            {"id": "ir-a-pago", "desde": None, "hacia": "pago", "tipo": "navegacion", "nota": None}]))
        escribir(self.cb / "pantallas" / "pago.json", pantalla("pago"))
        self.svc = Comentarios(self.cb, self.repo, self.perfil, "main", lambda: COMMIT)

    def tearDown(self):
        self._tmp.cleanup()

    def nuevo(self, ancla=None, **extra):
        cuerpo = {"texto": "Este botón se pierde.", "ancla": ancla or copy.deepcopy(ELEMENTO),
                  "contexto": {"url": "/reservar/", "vista": VISTA}}
        cuerpo.update(extra)
        return self.svc.crear(cuerpo)

    def leer(self, cid):
        return json.loads((self.cb / "comentarios" / (cid + ".json")).read_text(encoding="utf-8"))

    def validar(self, c):
        self.assertEqual(cb.validar_comentario(c, c["id"]), [])
        self.assertEqual(cb.estado_ilegitimo(c), [])

    def chequeo(self):
        r = subprocess.run([sys.executable, str(CB_PY), "--dir", str(self.cb), "--perfil", str(self.perfil),
                            "--json", "chequeo", "--sin-rutas"], capture_output=True, text=True, timeout=30)
        return r.returncode, json.loads(r.stdout) if r.stdout.strip().startswith("{") else r.stdout


class TestCrear(Base):
    ANCLAS = {
        "elemento": lambda: copy.deepcopy(ELEMENTO),
        "region": lambda: {"tipo": "region", "pantalla": "reservar", "tamano": "escritorio",
                           "caja": {"x": 10, "y": 20, "ancho": 300, "alto": 120}, "cerca": {
                               k: ELEMENTO[k] for k in ("selector", "etiqueta", "texto", "huella_texto",
                                                         "huella_html", "html", "caja", "fuente")}},
        "pantalla": lambda: {"tipo": "pantalla", "pantalla": "reservar", "tamano": "movil"},
        "conexion": lambda: {"tipo": "conexion", "pantalla": "reservar", "conexion": "ir-a-pago"},
        "lienzo": lambda: {"tipo": "lienzo"},
    }

    def test_cinco_tipos_crean_archivos_validos_y_chequeo_los_acepta(self):
        for tipo, mk in self.ANCLAS.items():
            c = self.nuevo(mk())
            self.validar(self.leer(c["id"]))
            self.assertEqual(c["ancla"]["tipo"], tipo)
        self.assertEqual(len(list((self.cb / "comentarios").glob("CB-*.json"))), 5)
        cod, salida = self.chequeo()
        self.assertEqual(cod, 0, salida)

    def test_camino_por_defecto_sale_del_ancla(self):
        esperado = {"elemento": ("ahora", "enviado"), "region": ("ahora", "enviado"), "pantalla": ("ronda", "borrador"),
                    "conexion": ("ronda", "borrador"), "lienzo": ("ronda", "borrador")}
        for tipo, mk in self.ANCLAS.items():
            c = self.nuevo(mk())
            self.assertEqual((c["camino"], c["estado"]), esperado[tipo], tipo)
            self.assertEqual(c["historial"][0]["rol"], "builder")

    def test_camino_se_cambia_y_ancla_de_conexion_o_lienzo_no_lleva_vista(self):
        c = self.nuevo(self.ANCLAS["conexion"](), camino="ahora")
        self.assertEqual((c["camino"], c["estado"]), ("ahora", "enviado"))
        self.assertIsNone(c["contexto"]["vista"])
        self.assertIsNone(c["contexto"]["url"])
        self.validar(c)

    def test_autor_es_el_responsable_del_perfil_y_contexto_git(self):
        c = self.nuevo()
        self.assertEqual(c["autor"], "Ana")
        self.assertEqual(c["contexto"]["commit"], COMMIT)
        self.assertEqual(c["contexto"]["rama"], "main")
        self.assertIs(c["contexto"]["sucio"], False)

    def test_fuente_absoluta_fuera_del_repo_se_descarta_y_dentro_se_relativiza(self):
        c = self.nuevo()
        self.assertIsNone(c["ancla"]["fuente"])
        a = copy.deepcopy(ELEMENTO)
        a["fuente"]["archivo"] = str(self.repo / "src" / "Form.astro")
        c = self.nuevo(a)
        self.assertEqual(c["ancla"]["fuente"], {"archivo": "src/Form.astro", "linea": 41, "columna": 5})

    def test_rechazos(self):
        casos = [
            {"texto": "  ", "ancla": {"tipo": "lienzo"}},
            {"texto": "x", "ancla": {"tipo": "otro"}},
            {"texto": "x", "ancla": {"tipo": "pantalla", "pantalla": "../etc", "tamano": "movil"}},
            {"texto": "x", "ancla": {"tipo": "pantalla", "pantalla": "no-existe", "tamano": "movil"}},
            {"texto": "x", "ancla": {"tipo": "pantalla", "pantalla": "reservar", "tamano": "tableta"},
             "contexto": {"vista": VISTA}},
            {"texto": "x", "ancla": {"tipo": "conexion", "pantalla": "reservar", "conexion": "no-hay"}},
            {"texto": "x", "ancla": {"tipo": "lienzo"}, "camino": "luego"},
            {"texto": "x", "ancla": {"tipo": "pantalla", "pantalla": "reservar", "tamano": "movil"}},   # sin vista
        ]
        for cuerpo in casos:
            with self.assertRaises(Rechazo, msg=str(cuerpo)) as cm:
                self.svc.crear(cuerpo)
            self.assertEqual(cm.exception.codigo, 400)
        self.assertEqual(list((self.cb / "comentarios").iterdir()), [])

    def test_con_copia_por_ahora_nace_borrador_y_adelantar_lo_envia(self):
        c = self.nuevo(contexto={"url": "/reservar/", "vista": VISTA, "con_copia": True})
        self.assertEqual((c["camino"], c["estado"]), ("ahora", "borrador"))
        self.assertEqual(cb_canal.envios(self.cb)[0], [], "aún no hay nada pendiente de entrega")
        c = self.svc.accion(c["id"], {"accion": "adelantar"})
        self.assertEqual(c["estado"], "enviado")
        self.validar(self.leer(c["id"]))
        self.assertEqual([x["id"] for x in cb_canal.envios(self.cb)[0]], [c["id"]])

    def test_identificadores_al_azar_y_sin_pisar(self):
        # Cambió a propósito (contrato §1): ya no hay correlativo; el identificador es al azar y no se repite.
        ids = [self.nuevo(self.ANCLAS["lienzo"]())["id"] for _ in range(3)]
        for i in ids:
            self.assertRegex(i, r"^CB-[0-9a-hjkmnp-tv-z]{4}-[0-9a-hjkmnp-tv-z]{4}$")
        self.assertEqual(len(set(ids)), 3)
        os.remove(self.cb / "comentarios" / ("%s.json" % ids[1]))
        nuevo = self.nuevo(self.ANCLAS["lienzo"]())["id"]
        self.assertNotIn(nuevo, ids)


class TestCopia(Base):
    def png(self, extra=b""):
        return base64.b64encode(b"\x89PNG" + extra).decode()

    def test_copia_html_con_recursos_compartidos_por_hash(self):
        a, b = self.nuevo(), self.nuevo()
        html = ("<!doctype html><html><head><meta charset=\"utf-8\"><style data-cb-estilos>"
                "@font-face{src:url(\"@@CB:2@@\")}</style></head><body><img src=\"@@CB:1@@\">"
                "<script>scrollTo(0,760)</script></body></html>")
        recursos = [{"ref": 1, "ext": "PNG", "base64": self.png(b"uno")},
                    {"ref": 2, "ext": "woff2", "base64": self.png(b"fuente")}]
        r1 = self.svc.guardar_copia(a["id"], {"html": html, "recursos": recursos})
        r2 = self.svc.guardar_copia(b["id"], {"html": html, "recursos": recursos})
        self.assertEqual((r1["recursos_nuevos"], r2["recursos_nuevos"]), (2, 0), "la misma foto se guarda una vez")
        hash1 = hashlib.sha256(b"\x89PNG" + b"uno").hexdigest()[:16]
        self.assertTrue((self.cb / "copias" / "recursos" / (hash1 + ".png")).is_file())
        self.assertEqual(len(list((self.cb / "copias" / "recursos").iterdir())), 2)
        texto = (self.cb / "copias" / (a["id"] + ".html")).read_text(encoding="utf-8")
        self.assertNotIn("@@CB", texto)
        self.assertIn("recursos/%s.png" % hash1, texto)
        self.assertRegex(texto, r"<head><meta name=\"cb-copia\" content='\{.*\"comentario\":\"%s\"" % a["id"])
        meta = json.loads(texto.split("content='")[1].split("'>")[0])
        self.assertEqual((meta["commit"], meta["vista"]["scroll_y"]), (COMMIT, 760))
        c = self.leer(a["id"])
        self.assertEqual(c["contexto"]["copia"], "copias/%s.html" % a["id"])
        self.validar(c)

    def test_la_copia_se_abre_sin_servidor_ni_red(self):
        c = self.nuevo()
        self.svc.guardar_copia(c["id"], {"html": "<html><head></head><body><img src=\"@@CB:1@@\"></body></html>",
                                         "recursos": [{"ref": 1, "ext": "png", "base64": self.png()}]})
        import re
        texto = (self.cb / "copias" / (c["id"] + ".html")).read_text(encoding="utf-8")
        for ruta in re.findall(r'(?:src|href)="([^"]+)"', texto):
            self.assertFalse(ruta.startswith(("http:", "https:", "//", "/")), ruta)
            self.assertTrue((self.cb / "copias" / ruta).is_file(), ruta)

    def test_fallo_de_copia_conserva_el_comentario_con_el_motivo(self):
        c = self.nuevo()
        self.svc.guardar_copia(c["id"], {"error": "la pantalla no respondió"})
        c = self.leer(c["id"])
        self.assertIsNone(c["contexto"]["copia"])
        self.assertEqual(c["contexto"]["copia_error"], "la pantalla no respondió")
        self.validar(c)

    def test_recursos_no_escapan_de_copias(self):
        c = self.nuevo()
        self.svc.guardar_copia(c["id"], {"html": "<html><head></head><body>@@CB:1@@</body></html>", "recursos": [
            {"ref": 1, "ext": "../../x", "base64": self.png()}]})
        nombres = [p.name for p in (self.cb / "copias" / "recursos").iterdir()]
        self.assertTrue(all(n.endswith(".bin") for n in nombres), nombres)
        self.assertEqual([p.name for p in self.repo.iterdir()], ["backlog", "creative-board"])

    def test_ancla_de_lienzo_no_guarda_copia(self):
        c = self.nuevo({"tipo": "lienzo"})
        with self.assertRaises(Rechazo):
            self.svc.guardar_copia(c["id"], {"html": "<html></html>"})


class TestAcciones(Base):
    def test_solo_el_builder_deja_enviado_verificado_reabierto(self):
        c = self.nuevo()
        cid = c["id"]
        # el canal (orquestador y agente) lleva el comentario hasta `resuelto`
        cb_canal.registrar_estado(c2 := self.leer(cid), "en-trabajo", "orquestador", "orq-1")
        c2["tomado"] = {"por": "orq-1", "fecha": cb_canal.iso(), "agente": None}
        cb_canal.registrar_estado(c2, "resuelto", "agente", "ag")
        escribir(self.cb / "comentarios" / (cid + ".json"), c2)
        c3 = self.svc.accion(cid, {"accion": "reabrir", "texto": "Sigue igual"})
        self.assertEqual((c3["estado"], c3["tomado"]), ("reabierto", None))
        self.assertEqual(c3["hilo"][-1]["rol"], "builder")
        self.assertEqual([r["estado"] for r in c3["historial"]], ["enviado", "en-trabajo", "resuelto", "reabierto"])
        self.validar(self.leer(cid))
        self.assertEqual([x["id"] for x in cb_canal.envios(self.cb)[0]], [cid], "reabierto vuelve a entregarse")

    def test_verificar_solo_desde_resuelto(self):
        c = self.nuevo()
        with self.assertRaises(Rechazo) as cm:
            self.svc.accion(c["id"], {"accion": "verificar"})
        self.assertEqual(cm.exception.codigo, 409)
        d = self.leer(c["id"])
        cb_canal.registrar_estado(d, "en-trabajo", "orquestador", "o")
        cb_canal.registrar_estado(d, "resuelto", "agente", "a")
        escribir(self.cb / "comentarios" / (c["id"] + ".json"), d)
        v = self.svc.accion(c["id"], {"accion": "verificar"})
        self.assertEqual(v["estado"], "verificado")
        self.assertEqual(v["historial"][-1]["rol"], "builder")
        with self.assertRaises(Rechazo):                       # terminal: no se reabre
            self.svc.accion(c["id"], {"accion": "reabrir", "texto": "x"})
        self.validar(self.leer(c["id"]))

    def test_borrador_se_edita_cambia_de_camino_y_se_descarta_sin_borrar(self):
        c = self.nuevo({"tipo": "lienzo"})
        c = self.svc.accion(c["id"], {"accion": "editar", "texto": "Otro texto"})
        self.assertEqual(c["texto"], "Otro texto")
        c = self.svc.accion(c["id"], {"accion": "cambiar-camino", "camino": "ahora"})
        self.assertEqual((c["camino"], c["estado"]), ("ahora", "borrador"))
        c = self.svc.accion(c["id"], {"accion": "descartar"})
        self.assertEqual(c["estado"], "ya-no-aplica")
        self.assertTrue((self.cb / "comentarios" / (c["id"] + ".json")).is_file())
        with self.assertRaises(Rechazo):
            self.svc.accion(c["id"], {"accion": "editar", "texto": "x"})
        self.validar(self.leer(c["id"]))

    def test_confirmar_no_aplica_de_un_agente(self):
        c = self.nuevo()
        d = self.leer(c["id"])
        cb_canal.registrar_estado(d, "en-trabajo", "orquestador", "o")
        cb_canal.registrar_estado(d, "ya-no-aplica", "agente", "a")
        escribir(self.cb / "comentarios" / (c["id"] + ".json"), d)
        c = self.svc.accion(c["id"], {"accion": "confirmar-no-aplica"})
        self.assertEqual(c["historial"][-1]["rol"], "builder")
        with self.assertRaises(Rechazo):
            self.svc.accion(c["id"], {"accion": "confirmar-no-aplica"})
        self.validar(self.leer(c["id"]))

    def test_accion_desconocida_o_id_invalido(self):
        c = self.nuevo()
        for cid, cuerpo in ((c["id"], {"accion": "forzar"}), ("../x", {"accion": "editar", "texto": "x"}),
                            ("CB-9999", {"accion": "adelantar"})):
            with self.assertRaises(Rechazo):
                self.svc.accion(cid, cuerpo)


class TestVigencia(Base):
    def test_marca_y_relocalizacion_solo_escriben_si_cambia(self):
        c = self.nuevo()
        mtime = lambda: (self.cb / "comentarios" / (c["id"] + ".json")).stat().st_mtime_ns  # noqa: E731
        self.svc.vigencia(c["id"], {"marca": "cambio", "detalle": {"texto": True, "html": True, "movida": False}})
        d = self.leer(c["id"])
        self.assertEqual(d["vigencia"]["marca"], "cambio")
        self.validar(d)
        antes = mtime()
        self.svc.vigencia(c["id"], {"marca": "cambio", "detalle": {"texto": True, "html": True, "movida": False}})
        self.assertEqual(mtime(), antes, "sin cambios no se reescribe: evita bucles con los eventos del lienzo")
        self.svc.vigencia(c["id"], {"marca": "vigente", "detalle": {"movida": True}, "selector": "#otro > button",
                                    "caja": {"x": 1, "y": 2, "ancho": 3, "alto": 4}})
        d = self.leer(c["id"])
        self.assertEqual((d["ancla"]["selector"], d["ancla"]["caja"]["y"]), ("#otro > button", 2))
        with self.assertRaises(Rechazo):
            self.svc.vigencia(c["id"], {"marca": "por-revisar"})


class TestRonda(Base):
    def test_ronda_envia_los_confirmados_y_escribe_el_archivo_al_final(self):
        ids = [self.nuevo(a)["id"] for a in ({"tipo": "lienzo"}, {"tipo": "conexion", "pantalla": "reservar",
                                                                    "conexion": "ir-a-pago"},
                                              {"tipo": "pantalla", "pantalla": "pago", "tamano": "movil"})]
        r = self.svc.enviar_ronda({"comentarios": ids[:2]})
        rid = r["id"]
        self.assertRegex(rid, r"^R-[0-9a-hjkmnp-tv-z]{4}-[0-9a-hjkmnp-tv-z]{4}$")      # al azar (contrato §1)
        self.assertEqual(r["comentarios"], ids[:2])
        for i in ids[:2]:
            c = self.leer(i)
            self.assertEqual((c["estado"], c["ronda"]), ("enviado", rid))
            self.assertEqual(c["historial"][-1]["rol"], "builder")
            self.validar(c)
        self.assertEqual(self.leer(ids[2])["estado"], "borrador", "el no confirmado sigue en borrador")
        self.assertEqual(json.loads((self.cb / "rondas" / ("%s.json" % rid)).read_text())["comentarios"], ids[:2])
        self.assertNotEqual(self.svc.enviar_ronda({"comentarios": [ids[2]]})["id"], rid)

    def test_ronda_sin_borradores_no_se_crea(self):
        c = self.nuevo()                                         # elemento: nace enviado, no es borrador
        for cuerpo in ({"comentarios": []}, {"comentarios": [c["id"]]}, {}, {"comentarios": ["CB-0099"]}):
            with self.assertRaises(Rechazo):
                self.svc.enviar_ronda(cuerpo)
        self.assertEqual(list((self.cb / "rondas").iterdir()), [])

    def test_esperar_entrega_la_ronda_junta_con_el_canal_real(self):
        ids = [self.nuevo({"tipo": "lienzo"})["id"] for _ in range(2)]
        r = subprocess.run([sys.executable, str(CB_PY), "--dir", str(self.cb), "--perfil", str(self.perfil),
                            "--json", "esperar", "--por", "orq-1", "--tiempo", "1"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 5, "los borradores no se entregan")
        self.svc.enviar_ronda({"comentarios": ids})
        r = subprocess.run([sys.executable, str(CB_PY), "--dir", str(self.cb), "--perfil", str(self.perfil),
                            "--json", "esperar", "--por", "orq-1", "--tiempo", "5"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        datos = json.loads(r.stdout)
        self.assertEqual((datos["rondas"][0]["id"], [x["id"] for x in datos["rondas"][0]["comentarios"]]), (datos["rondas"][0]["id"], ids))
        self.assertRegex(datos["rondas"][0]["id"], r"^R-[0-9a-hjkmnp-tv-z]{4}-[0-9a-hjkmnp-tv-z]{4}$")


class TestRetiradas(Base):
    def test_pantalla_retirada_con_ultima_copia_y_comentarios(self):
        a = self.nuevo()
        self.svc.guardar_copia(a["id"], {"html": "<html><head></head><body>1</body></html>"})
        b = self.nuevo({"tipo": "pantalla", "pantalla": "reservar", "tamano": "movil"})
        self.svc.guardar_copia(b["id"], {"html": "<html><head></head><body>2</body></html>"})
        con = self.nuevo({"tipo": "conexion", "pantalla": "reservar", "conexion": "ir-a-pago"})
        p = json.loads((self.cb / "pantallas" / "reservar.json").read_text())
        p["retirada"] = {"fecha": cb_canal.iso(), "commit": COMMIT, "motivo": "duplicada", "comentario": a["id"],
                         "copia": None}
        escribir(self.cb / "pantallas" / "reservar.json", p)
        # El orden lo da `creado` (contrato §1), no el identificador, que ahora es al azar: se fijan segundos distintos.
        for n, x in enumerate((a, b, con)):
            d = self.leer(x["id"])
            d["creado"] = "2026-11-11T14:00:0%dZ" % n
            escribir(self.cb / "comentarios" / ("%s.json" % x["id"]), d)
        out = self.svc.retiradas()
        self.assertEqual(len(out), 1)
        self.assertEqual((out[0]["id"], out[0]["copia"], out[0]["comentarios"]),
                         ("reservar", "copias/%s.html" % b["id"], [a["id"], b["id"], con["id"]]))
        self.assertEqual(sorted(self.svc.revisar_retiradas()), sorted([a["id"], b["id"], con["id"]]))
        self.assertEqual(self.leer(a["id"])["vigencia"]["marca"], "ancla-perdida")
        self.assertEqual(self.svc.revisar_retiradas(), [], "idempotente")
        with self.assertRaises(Rechazo):
            self.nuevo()                                         # una retirada no admite comentarios nuevos
        self.assertTrue((self.cb / "copias" / (a["id"] + ".html")).is_file(), "nada se borra")

    def test_conexion_que_ya_no_esta_queda_ancla_perdida(self):
        c = self.nuevo({"tipo": "conexion", "pantalla": "reservar", "conexion": "ir-a-pago"})
        p = json.loads((self.cb / "pantallas" / "reservar.json").read_text())
        p["conexiones"] = []
        escribir(self.cb / "pantallas" / "reservar.json", p)
        self.assertEqual(self.svc.revisar_retiradas(), [c["id"]])


class TestCandado(Base):
    def test_convive_con_el_candado_del_canal(self):
        """El canal toma el candado; la escritura del visor espera y no se pisan."""
        liberar = threading.Event()
        tomado = threading.Event()

        def canal():
            with cb_canal.candado(self.cb):
                tomado.set()
                liberar.wait(5)

        t = threading.Thread(target=canal)
        t.start()
        tomado.wait(5)
        resultado = {}
        t2 = threading.Thread(target=lambda: resultado.setdefault("c", self.nuevo({"tipo": "lienzo"})))
        t2.start()
        time.sleep(0.4)
        self.assertNotIn("c", resultado, "el visor espera el candado del canal")
        liberar.set()
        t.join()
        t2.join(5)
        self.assertRegex(resultado["c"]["id"], r"^CB-[0-9a-hjkmnp-tv-z]{4}-[0-9a-hjkmnp-tv-z]{4}$")
        self.assertFalse((self.cb / ".local" / "candado").exists(), "el candado se libera")

    def test_escrituras_simultaneas_no_repiten_ids_ni_corrompen(self):
        ids, errores = [], []

        def crear():
            try:
                ids.append(self.nuevo({"tipo": "lienzo"})["id"])
            except Exception as e:                            # noqa: BLE001
                errores.append(e)
        hilos = [threading.Thread(target=crear) for _ in range(12)]
        [h.start() for h in hilos]
        [h.join(30) for h in hilos]
        self.assertEqual(errores, [])
        self.assertEqual(len(set(ids)), 12)
        # el canal toma uno mientras el visor adelanta otro
        ids2 = [self.nuevo()["id"] for _ in range(2)]
        c = self.leer(ids2[0])
        res = []
        hilos = [threading.Thread(target=lambda: res.append(cb_canal.mutar(
            type("X", (), {"cb": self.cb})(), ids2[0], lambda x: ("ok", cb_canal.registrar_estado(
                x, "en-trabajo", "orquestador", "orq-1") or True)))),
                 threading.Thread(target=lambda: res.append(self.svc.vigencia(ids2[1], {"marca": "cambio"})))]
        [h.start() for h in hilos]
        [h.join(30) for h in hilos]
        self.assertEqual(self.leer(ids2[0])["estado"], "en-trabajo")
        self.assertEqual(self.leer(ids2[1])["vigencia"]["marca"], "cambio")
        self.assertEqual(c["id"], ids2[0])
        cod, salida = self.chequeo()
        self.assertEqual(cod, 0, salida)


class StubVisor:
    """Lo mínimo del visor que usan las rutas de esta pieza."""

    def __init__(self, base):
        self.ctx = type("C", (), {"dir": base.cb, "repo": base.repo, "perfil": base.perfil})()
        self.perfil = {"rama": "main"}
        self.puerto = None
        self.eventos = []

    def commit_actual(self):
        return COMMIT

    def emitir(self, *a):
        self.eventos.append(a)


class TestCarril(Base):
    """Comentar sobre la rama de un carril (BL-016)."""

    def con_carril(self, detalle):
        self.svc = Comentarios(self.cb, self.repo, self.perfil, "main", lambda: COMMIT,
                               carriles_fn=lambda i: detalle if i == "BL-001" else None)

    def ancla(self, pid):
        return {"tipo": "pantalla", "pantalla": pid, "tamano": "movil"}

    def crear(self, pid, carril):
        return self.svc.crear({"texto": "Va en la rama.", "ancla": self.ancla(pid),
                               "contexto": {"url": "/" + pid + "/", "vista": VISTA, "carril": carril, "rama": "main"}})

    def test_pantalla_que_solo_existe_en_el_carril(self):
        self.con_carril({"nueva": pantalla("nueva")})
        c = self.crear("nueva", "BL-001")
        self.validar(self.leer(c["id"]))
        self.assertEqual(c["contexto"]["carril"], "BL-001")
        self.assertEqual(c["contexto"]["rama"], "main")
        self.assertEqual(len(c["contexto"]["commit"]), 40)
        self.assertEqual(self.svc.revisar_retiradas(), [])      # no queda ancla-perdida

    def test_rechaza_si_no_existe_ni_en_la_base_ni_en_el_carril(self):
        self.con_carril({"nueva": pantalla("nueva")})
        with self.assertRaises(Rechazo) as e:
            self.crear("fantasma", "BL-001")
        self.assertEqual(e.exception.codigo, 400)
        with self.assertRaises(Rechazo):
            self.crear("nueva", None)                           # sin carril, la base no la tiene
        with self.assertRaises(Rechazo):
            self.crear("nueva", "BL-999")                       # otro carril: tampoco

    def test_tras_integrarse_la_rama_el_comentario_vale_en_la_base(self):
        self.con_carril({"nueva": pantalla("nueva")})
        c = self.crear("nueva", "BL-001")
        escribir(self.cb / "pantallas" / "nueva.json", pantalla("nueva"))   # la rama se integró
        self.con_carril({})                                                  # el carril ya no existe
        self.assertEqual(self.svc.revisar_retiradas(), [])
        self.assertEqual(self.leer(c["id"])["vigencia"]["marca"], "vigente")


class TestHttp(Base):
    def setUp(self):
        super().setUp()
        self.visor = StubVisor(self)
        self.srv = cb.abrir_servidor(47500 + (os.getpid() % 200), cb.ManejadorLienzo)
        self.srv.visor = self.visor
        self.visor.puerto = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def peticion(self, metodo, ruta, cuerpo=None, origen="propio", host=None):
        con = http.client.HTTPConnection("127.0.0.1", self.visor.puerto, timeout=10)
        cab = {"Host": host or "127.0.0.1:%d" % self.visor.puerto, "Content-Type": "application/json"}
        if origen == "propio":
            cab["Origin"] = "http://127.0.0.1:%d" % self.visor.puerto
        elif origen:
            cab["Origin"] = origen
        con.request(metodo, ruta, body=json.dumps(cuerpo) if cuerpo is not None else None, headers=cab)
        r = con.getresponse()
        datos = r.read()
        return r.status, dict(r.getheaders()), datos

    def test_rechaza_escrituras_de_origen_ajeno_o_sin_origen(self):
        cuerpo = {"texto": "x", "ancla": {"tipo": "lienzo"}}
        for origen in ("http://127.0.0.1:1", "http://evil.example", None):
            estado, _, _ = self.peticion("POST", "/api/comentarios", cuerpo, origen=origen)
            self.assertEqual(estado, 403, origen)
        estado, _, _ = self.peticion("POST", "/api/rondas", {"comentarios": ["CB-0001"]}, origen="http://evil.example")
        self.assertEqual(estado, 403)
        self.assertEqual(list((self.cb / "comentarios").iterdir()), [], "no se escribió nada")
        estado, _, datos = self.peticion("POST", "/api/comentarios", cuerpo)
        self.assertEqual(estado, 200, datos)

    def test_flujo_completo_por_http(self):
        est, _, d = self.peticion("POST", "/api/comentarios", {"texto": "Hola", "ancla": ELEMENTO,
                                                               "contexto": {"url": "/reservar/", "vista": VISTA,
                                                                             "con_copia": True}})
        self.assertEqual(est, 200, d)
        cid = json.loads(d)["id"]
        est, _, d = self.peticion("POST", "/api/comentarios/%s/copia" % cid, {
            "html": "<html><head></head><body><img src=\"@@CB:1@@\"></body></html>",
            "recursos": [{"ref": 1, "ext": "png", "base64": base64.b64encode(b"abc").decode()}]})
        self.assertEqual(est, 200, d)
        est, _, d = self.peticion("POST", "/api/comentarios/%s/accion" % cid, {"accion": "adelantar"})
        self.assertEqual((est, json.loads(d)["estado"]), (200, "enviado"))
        est, _, d = self.peticion("POST", "/api/comentarios/%s/accion" % cid, {"accion": "verificar"})
        self.assertEqual(est, 409)
        est, _, d = self.peticion("POST", "/api/comentarios/CB-0099/accion", {"accion": "adelantar"})
        self.assertEqual(est, 404)
        est, _, d = self.peticion("POST", "/api/comentarios", {"texto": "", "ancla": {"tipo": "lienzo"}})
        self.assertEqual(est, 400)
        # la copia se sirve desde el disco, en una caja de arena, con sus recursos
        est, cab, cuerpo = self.peticion("GET", "/copias/%s.html" % cid)
        self.assertEqual(est, 200)
        self.assertIn("sandbox", {k.lower(): v for k, v in cab.items()}["content-security-policy"])
        import re
        recurso = re.search(rb'src="(recursos/[^"]+)"', cuerpo).group(1).decode()
        est, cab, cuerpo = self.peticion("GET", "/copias/" + recurso)
        self.assertEqual((est, cuerpo), (200, b"abc"))
        for mala in ("/copias/../mapa.json", "/copias/CB-0001.json", "/copias/recursos/../../mapa.json",
                     "/copias/recursos/zzzz.png", "/copias/CB-0042.html"):
            self.assertEqual(self.peticion("GET", mala)[0], 404, mala)

    def test_esperar_termina_en_2_segundos_con_el_canal_real(self):
        """Criterio de aceptación: un comentario `ahora` guardado desde el visor despierta a `cb.py esperar`."""
        p = subprocess.Popen([sys.executable, str(CB_PY), "--dir", str(self.cb), "--perfil", str(self.perfil),
                              "esperar", "--por", "orq-1", "--tiempo", "30"], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True)
        try:
            time.sleep(1.5)
            self.assertIsNone(p.poll(), "debe seguir esperando")
            t0 = time.monotonic()
            est, _, d = self.peticion("POST", "/api/comentarios", {"texto": "ya", "ancla": ELEMENTO,
                                                                   "contexto": {"url": "/reservar/", "vista": VISTA}})
            self.assertEqual(est, 200, d)
            salida, _ = p.communicate(timeout=10)
            dt = time.monotonic() - t0
            self.assertEqual(p.returncode, 0)
            self.assertLessEqual(dt, 2.0, "tardó %.2f s" % dt)
            self.assertIn(json.loads(d)["id"], salida)
        finally:
            if p.poll() is None:
                p.kill()
                p.communicate()


if __name__ == "__main__":
    unittest.main(verbosity=1)
