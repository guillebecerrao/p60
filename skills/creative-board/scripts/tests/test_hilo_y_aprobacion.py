#!/usr/bin/env python3
"""Pruebas de BL-020 (la persona responde en el hilo) y BL-021 (aprobar un carril desde el tablero).

    python3 skills/creative-board/scripts/tests/test_hilo_y_aprobacion.py

Directorio temporal, sin visor ni navegador: el servidor se ejercita con `Comentarios` y con las rutas HTTP sobre un visor
de mentira, y el canal del orquestador, con el comando real.
"""
import http.client
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(AQUI.parent))
import cb  # noqa: E402
import cb_aprobaciones as AP  # noqa: E402
import cb_canal  # noqa: E402
import test_comentarios as TC  # noqa: E402
from cb_comentarios import Rechazo  # noqa: E402

CANAL = AQUI.parent / "cb_canal.py"


def escribir(ruta, datos):
    TC.escribir(ruta, datos)


class Canal(TC.Base):
    """Un tablero con comentarios reales y el comando real del canal."""

    def correr(self, *a, timeout=30):
        r = subprocess.run([sys.executable, str(CANAL), "--dir", str(self.cb), "--perfil", str(self.perfil), *a],
                           capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout, r.stderr

    def en_trabajo(self, por="orq-1", agente="agente-x", hilo_visto=0):
        """Un comentario que el orquestador `por` tiene tomado, con la respuesta del agente en el hilo."""
        c = self.nuevo()
        d = self.leer(c["id"])
        d["tomado"] = {"por": por, "fecha": cb_canal.iso(), "agente": agente, "hilo_visto": hilo_visto}
        cb_canal.registrar_estado(d, "en-trabajo", "orquestador", por)
        d["hilo"].append({"fecha": cb_canal.iso(), "rol": "agente", "por": agente, "texto": "¿Quieres quitar también el otro?"})
        escribir(self.cb / "comentarios" / (c["id"] + ".json"), d)
        return c["id"]

    def terminar(self, cid, estado, rol="agente", por="agente-x"):
        d = self.leer(cid)
        cb_canal.registrar_estado(d, estado, rol, por)
        escribir(self.cb / "comentarios" / (cid + ".json"), d)

    def responder(self, cid, texto="Sí, quita también el otro."):
        return self.svc.accion(cid, {"accion": "responder", "texto": texto})


class TestRespuestaDeLaPersona(Canal):
    def test_en_trabajo_agrega_al_hilo_sin_mover_el_estado(self):
        cid = self.en_trabajo()
        c = self.responder(cid)
        self.assertEqual(c["estado"], "en-trabajo")
        self.assertEqual(c["tomado"]["por"], "orq-1", "sigue tomado por su orquestador")
        self.assertEqual([h["rol"] for h in c["hilo"]], ["agente", "builder"])
        self.assertEqual(c["hilo"][-1]["por"], "Ana", "habla la persona responsable del perfil")
        self.assertEqual(len(c["historial"]), 2, "no es un cambio de estado: no se registra en el historial")
        self.validar(self.leer(cid))

    def test_esperar_entrega_la_respuesta_una_sola_vez_con_el_hilo_completo(self):
        cid = self.en_trabajo()
        self.assertEqual(self.correr("esperar", "--por", "orq-1", "--tiempo", "1")[0], 5, "nada que entregar todavía")
        self.responder(cid)
        cod, out, _ = self.correr("esperar", "--por", "orq-1", "--tiempo", "5")
        self.assertEqual(cod, 0)
        self.assertIn("1 envío: 1 respuesta de la persona", out)
        self.assertIn(cid + " · respuesta de la persona · agente agente-x", out)
        self.assertIn("agente agente-x: ¿Quieres quitar también el otro?", out, "el hilo completo, para el agente")
        self.assertIn("builder Ana: Sí, quita también el otro.", out)
        self.assertEqual(self.correr("esperar", "--por", "orq-1", "--tiempo", "1")[0], 5, "no se entrega de nuevo")
        self.assertEqual(self.leer(cid)["tomado"]["hilo_visto"], 2)
        self.responder(cid, "Y también el de la derecha.")           # una segunda respuesta, ya entregada la primera
        cod, out, _ = self.correr("esperar", "--por", "orq-1", "--tiempo", "5", "--json")
        datos = json.loads(out)
        self.assertEqual(cod, 0)
        self.assertEqual([r["id"] for r in datos["respuestas"]], [cid])
        self.assertEqual([x["texto"] for x in datos["respuestas"][0]["respuestas"]], ["Y también el de la derecha."])
        self.assertEqual(len(datos["respuestas"][0]["hilo"]), 3)

    def test_dos_respuestas_antes_de_entregar_salen_juntas(self):
        cid = self.en_trabajo()
        self.responder(cid, "Primero.")
        self.responder(cid, "Segundo.")
        cod, out, _ = self.correr("esperar", "--por", "orq-1", "--tiempo", "5", "--json")
        self.assertEqual([x["texto"] for x in json.loads(out)["respuestas"][0]["respuestas"]], ["Primero.", "Segundo."])

    def test_solo_la_recibe_quien_lo_tiene_tomado(self):
        cid = self.en_trabajo(por="orq-1")
        self.responder(cid)
        self.assertEqual(self.correr("esperar", "--por", "orq-2", "--tiempo", "1")[0], 5, "otro orquestador no la recibe")
        self.assertIn(cid, self.correr("pendientes", "--por", "orq-1")[1])
        self.assertEqual(self.correr("pendientes", "--por", "orq-2")[1].strip(), "sin pendientes")
        self.assertEqual(self.correr("esperar", "--por", "orq-1", "--tiempo", "5")[0], 0)

    def test_pendientes_no_la_consume(self):
        cid = self.en_trabajo()
        self.responder(cid)
        for _ in range(2):
            self.assertIn("respuesta de la persona", self.correr("pendientes", "--por", "orq-1")[1])
        self.assertEqual(self.leer(cid)["tomado"]["hilo_visto"], 0)

    def test_origen_ajeno_no_la_recibe(self):
        """Con el hogar en contexto, una sesión que atiende otro origen no recibe respuestas de comentarios que no son suyos."""
        cid = self.en_trabajo()
        self.responder(cid)
        d = self.leer(cid)
        d["origen"] = "web"
        escribir(self.cb / "comentarios" / (cid + ".json"), d)

        class Ctx:
            cb = self.cb

            def __init__(self, atiende):
                self.atiende = atiende

            def le_toca(self, c, pants):
                return c.get("origen") in self.atiende
        self.assertEqual([c["id"] for c in cb_canal.respuestas_de(Ctx(["web"]), "orq-1")], [cid])
        self.assertEqual(cb_canal.respuestas_de(Ctx(["panel"]), "orq-1"), [])
        self.assertEqual(cb_canal.respuestas_de(Ctx(["panel", "contexto"]), None), [])

    def test_la_marca_no_traga_una_respuesta_que_llego_despues_de_leer(self):
        cid = self.en_trabajo()
        self.responder(cid, "Primera.")
        leido = cb_canal.comentarios(self.cb)[0]               # lo que esperar leyó: hilo de 2
        self.responder(cid, "Llegó mientras se imprimía.")
        ctx = type("C", (), {"cb": self.cb})()
        cb_canal.marcar_entregadas(ctx, [leido], "orq-1")
        c = self.leer(cid)
        self.assertEqual(c["tomado"]["hilo_visto"], 2)
        self.assertEqual([h["texto"] for h in cb_canal.respuestas_nuevas(c)], ["Llegó mientras se imprimía."])

    def test_un_comentario_tomado_antes_de_este_campo_tambien_entrega(self):
        cid = self.en_trabajo()
        d = self.leer(cid)
        del d["tomado"]["hilo_visto"]
        escribir(self.cb / "comentarios" / (cid + ".json"), d)
        self.assertEqual(cb_canal.respuestas_nuevas(self.leer(cid)), [], "sin el campo, nada pendiente: no hay falsos")
        self.responder(cid)
        self.assertEqual(len(cb_canal.respuestas_nuevas(self.leer(cid))), 1)

    def test_tomar_deja_visto_lo_que_ya_hay_en_el_hilo(self):
        c = self.nuevo()
        self.responder(c["id"], "Una nota antes de que lo tomen.")     # enviado, sin tomar
        self.assertEqual(self.leer(c["id"])["estado"], "enviado")
        self.assertEqual(self.correr("tomar", c["id"], "--por", "orq-1")[0], 0)
        t = self.leer(c["id"])
        self.assertEqual(t["tomado"]["hilo_visto"], 1)
        self.assertEqual(cb_canal.respuestas_nuevas(t), [], "se entregó con el comentario, no como respuesta aparte")

    def test_resuelto_reabre_con_la_respuesta_como_motivo(self):
        cid = self.en_trabajo()
        self.terminar(cid, "resuelto")
        c = self.responder(cid)
        self.assertEqual((c["estado"], c["tomado"]), ("reabierto", None))
        self.assertEqual(c["hilo"][-1]["rol"], "builder")
        self.assertEqual(c["historial"][-1]["rol"], "builder")
        self.validar(self.leer(cid))
        self.assertEqual([x["id"] for x in cb_canal.envios(self.cb)[0]], [cid], "vuelve a entregarse como reabierto")

    def test_ya_no_aplica_sin_confirmar_se_reabre_y_confirmado_es_terminal(self):
        a = self.en_trabajo()
        self.terminar(a, "ya-no-aplica")
        self.assertEqual(self.responder(a)["estado"], "reabierto")
        b = self.en_trabajo()
        self.terminar(b, "ya-no-aplica")
        self.svc.accion(b, {"accion": "confirmar-no-aplica"})
        with self.assertRaises(Rechazo) as e:
            self.responder(b)
        self.assertEqual(e.exception.codigo, 409)

    def test_rechazos(self):
        v = self.en_trabajo()
        self.terminar(v, "resuelto")
        self.svc.accion(v, {"accion": "verificar"})
        with self.assertRaises(Rechazo) as e:
            self.responder(v)
        self.assertEqual(e.exception.codigo, 409, "verificado es terminal")
        borrador = self.nuevo({"tipo": "lienzo"})
        with self.assertRaises(Rechazo) as e:
            self.responder(borrador["id"])
        self.assertEqual(e.exception.codigo, 409, "un borrador se edita o se envía")
        with self.assertRaises(Rechazo) as e:
            self.responder(self.en_trabajo(), "   ")
        self.assertEqual(e.exception.codigo, 400)
        with self.assertRaises(Rechazo) as e:
            self.responder("CB-9999")
        self.assertEqual(e.exception.codigo, 404)

    def test_el_agente_sigue_respondiendo_con_responder_sin_estado(self):
        cid = self.en_trabajo()
        self.responder(cid)
        cod, _, _ = self.correr("responder", cid, "Listo, quité los dos.", "--rol", "agente", "--por", "agente-x")
        self.assertEqual(cod, 0)
        self.assertEqual([h["rol"] for h in self.leer(cid)["hilo"]], ["agente", "builder", "agente"], "el hilo, en orden")


class TestAprobacion(Canal):
    def datos(self, carril="BL-021", origen="app", **extra):
        d = {"origen": origen, "carril": carril, "item": carril, "titulo": "Aprobar", "rama": "feat/" + carril.lower(),
             "base": "main", "commit": "d" * 40, "worktree": "/ruta/al/worktree", "sucio": False,
             "resumen": {"agrega": ["pago"], "cambia": ["reservar"], "comentarios_abiertos": 2, "comentarios": ["CB-0001", "CB-0002"]},
             "autor": "Ana"}
        d.update(extra)
        return d

    def pedir(self, **kw):
        return AP.crear(self.cb, self.datos(**kw))

    def test_crear_escribe_un_archivo_por_solicitud(self):
        a = self.pedir()
        ruta = self.cb / ".local" / "aprobaciones" / (a["id"] + ".json")
        self.assertRegex(a["id"], r"^AP-[0-9a-hjkmnp-tv-z]{4}-[0-9a-hjkmnp-tv-z]{4}$")
        leido = json.loads(ruta.read_text(encoding="utf-8"))
        self.assertEqual((leido["version"], leido["estado"], leido["tomada"], leido["cierre"]), (1, "pedida", None, None))
        self.assertEqual(leido["historial"][0]["estado"], "pedida")
        self.assertEqual(list((self.cb / ".local" / "aprobaciones").glob(".*.tmp*")), [], "escritura atómica: sin temporales")
        self.assertEqual(len({self.pedir(carril="BL-0%d" % i)["id"] for i in range(30, 40)}), 10)

    def test_un_carril_no_tiene_dos_solicitudes_activas(self):
        a = self.pedir()
        with self.assertRaises(cb_canal.Fallo) as e:
            self.pedir()
        self.assertEqual(e.exception.codigo, 3)
        self.assertIn(a["id"], e.exception.mensaje)
        self.pedir(carril="BL-022")                                  # otro carril, sin problema
        self.pedir(origen="panel")                                   # mismo id en otro origen: otro carril

    def test_esperar_la_entrega_distinguible_de_un_comentario(self):
        a = self.pedir()
        cod, out, _ = self.correr("esperar", "--por", "orq-1", "--tiempo", "5")
        self.assertEqual(cod, 0)
        self.assertIn("1 envío: 1 aprobación de carril", out)
        self.assertIn("%s · aprobación · carril BL-021 · app · rama feat/bl-021 · agrega 1, cambia 1 pantallas · 2 comentarios abiertos" % a["id"], out)
        cod, out, _ = self.correr("esperar", "--por", "orq-1", "--tiempo", "5", "--json")
        j = json.loads(out)
        self.assertEqual((j["ahora"], j["rondas"], j["respuestas"]), ([], [], []))
        self.assertEqual((j["aprobaciones"][0]["id"], j["aprobaciones"][0]["worktree"]), (a["id"], "/ruta/al/worktree"))
        self.assertIn(a["id"], self.correr("pendientes")[1])

    def test_tomar_una_sola_vez(self):
        a = self.pedir()
        cod, out, _ = self.correr("tomar-aprobacion", a["id"], "--por", "orq-1")
        self.assertEqual((cod, out.strip()), (0, a["id"] + " tomada"))
        cod, out, err = self.correr("tomar-aprobacion", a["id"], "--por", "orq-2")
        self.assertEqual(cod, 3)
        self.assertIn("orq-1", err)
        cod, out, _ = self.correr("tomar-aprobacion", a["id"], "--por", "orq-1")
        self.assertEqual((cod, out.strip()), (0, a["id"] + " tomada (sin cambios)"), "la misma sesión no la toma dos veces")
        self.assertEqual(len(AP.leer(self.cb, a["id"])["historial"]), 2)
        self.assertEqual(self.correr("esperar", "--por", "orq-3", "--tiempo", "1")[0], 5, "tomada: ya no se entrega")
        self.assertEqual(self.correr("tomar-aprobacion", "AP-zzzz-zzzz", "--por", "orq-1")[0], 4)
        self.assertEqual(self.correr("tomar-aprobacion", "x", "--por", "orq-1")[0], 2)

    def test_hecha_solo_por_quien_la_tomo(self):
        a = self.pedir()
        self.assertEqual(self.correr("resolver-aprobacion", a["id"], "--por", "orq-1", "--estado", "hecha")[0], 3, "primero se toma")
        self.correr("tomar-aprobacion", a["id"], "--por", "orq-1")
        self.assertEqual(self.correr("resolver-aprobacion", a["id"], "--por", "orq-2", "--estado", "hecha")[0], 3)
        cod, out, _ = self.correr("resolver-aprobacion", a["id"], "--por", "orq-1", "--estado", "hecha", "--nota", "integrada en main")
        self.assertEqual((cod, out.strip()), (0, a["id"] + " hecha"))
        d = AP.leer(self.cb, a["id"])
        self.assertEqual((d["estado"], d["cierre"]["por"], d["cierre"]["nota"]), ("hecha", "orq-1", "integrada en main"))
        self.assertEqual([h["estado"] for h in d["historial"]], ["pedida", "tomada", "hecha"])
        self.assertEqual(self.correr("resolver-aprobacion", a["id"], "--por", "orq-1", "--estado", "rechazada", "--nota", "x")[0], 3, "terminal")
        self.assertEqual(self.correr("tomar-aprobacion", a["id"], "--por", "orq-1")[0], 3)
        self.pedir()                                                  # cerrada: el carril puede pedir otra vez

    def test_rechazada_exige_el_motivo(self):
        a = self.pedir()
        self.correr("tomar-aprobacion", a["id"], "--por", "orq-1")
        self.assertEqual(self.correr("resolver-aprobacion", a["id"], "--por", "orq-1", "--estado", "rechazada")[0], 2)
        cod, _, _ = self.correr("resolver-aprobacion", a["id"], "--por", "orq-1", "--estado", "rechazada", "--nota", "choca con BL-019")
        self.assertEqual(cod, 0)
        d = AP.leer(self.cb, a["id"])
        self.assertEqual((d["estado"], d["cierre"]["nota"]), ("rechazada", "choca con BL-019"))
        self.assertEqual(AP.para_estado(self.cb)[0]["cierre"]["nota"], "choca con BL-019", "la persona lo lee en el tablero")

    def test_retirar_solo_mientras_nadie_la_tomo(self):
        a = self.pedir()
        r = AP.retirar(self.cb, a["id"], "Ana")
        self.assertEqual(r["estado"], "retirada")
        self.assertEqual(self.correr("esperar", "--por", "orq-1", "--tiempo", "1")[0], 5, "retirada: no se entrega")
        self.assertEqual(AP.para_estado(self.cb), [], "el tablero ya no la muestra")
        self.assertEqual(self.correr("tomar-aprobacion", a["id"], "--por", "orq-1")[0], 3)
        b = self.pedir()                                              # y se puede volver a pedir
        self.correr("tomar-aprobacion", b["id"], "--por", "orq-1")
        with self.assertRaises(cb_canal.Fallo) as e:
            AP.retirar(self.cb, b["id"], "Ana")
        self.assertEqual(e.exception.codigo, 3)

    def test_listar_y_ver(self):
        a = self.pedir()
        self.assertIn(a["id"] + " · aprobación", self.correr("aprobaciones")[1])
        cod, out, _ = self.correr("aprobaciones", a["id"])
        self.assertEqual(cod, 0)
        self.assertIn("Pantallas que agrega: pago", out)
        self.assertIn("Comentarios abiertos: 2 (CB-0001, CB-0002)", out)
        AP.retirar(self.cb, a["id"], "Ana")
        self.assertIn("sin aprobaciones por atender", self.correr("aprobaciones")[1])
        self.assertIn(a["id"], self.correr("aprobaciones", "--todas")[1])

    def test_un_archivo_ilegible_no_detiene_el_canal(self):
        a = self.pedir()
        (self.cb / ".local" / "aprobaciones" / "AP-aaaa-bbbb.json").write_text("<<<<<<< HEAD", encoding="utf-8")
        cod, out, err = self.correr("esperar", "--por", "orq-1", "--tiempo", "5")
        self.assertEqual(cod, 0)
        self.assertIn(a["id"], out)

    def test_puesta_al_dia_las_menciona(self):
        a = self.pedir()
        cod, out, _ = self.correr("puesta-al-dia", "--por", "orq-1", "--ping-espera", "0")
        self.assertEqual(cod, 0)
        self.assertIn(a["id"] + " ", out)
        self.assertIn("pedida (tómala)", out)
        self.correr("tomar-aprobacion", a["id"], "--por", "orq-1")
        self.assertIn("tomada por ti", self.correr("puesta-al-dia", "--por", "orq-1", "--ping-espera", "0")[1])

    def test_resumen_del_carril_cuenta_los_comentarios_abiertos(self):
        mio = self.nuevo(contexto={"url": "/reservar/", "vista": TC.VISTA, "carril": "BL-021"})
        cerrado = self.nuevo(contexto={"url": "/reservar/", "vista": TC.VISTA, "carril": "BL-021"})
        d = self.leer(cerrado["id"])
        cb_canal.registrar_estado(d, "en-trabajo", "orquestador", "o")
        cb_canal.registrar_estado(d, "resuelto", "agente", "a")
        escribir(self.cb / "comentarios" / (cerrado["id"] + ".json"), d)
        self.svc.accion(cerrado["id"], {"accion": "verificar"})
        self.nuevo(contexto={"url": "/reservar/", "vista": TC.VISTA, "carril": "BL-099"})      # de otro carril
        self.nuevo()                                                                            # de la base
        visor = type("V", (), {"ctx": type("C", (), {"dir": self.cb})()})()
        r = AP.resumen_carril(visor, {"id": "BL-021", "origen": "app", "pantallas": {"agrega": ["pago"], "cambia": ["reservar"]}})
        self.assertEqual(r, {"agrega": ["pago"], "cambia": ["reservar"], "comentarios_abiertos": 1, "comentarios": [mio["id"]]})


class VisorFalso(TC.StubVisor):
    """Lo que las rutas de aprobación piden al visor: un carril derivado, sus orígenes y su perfil."""

    def __init__(self, base, wt):
        super().__init__(base)
        derivado = {"id": "BL-021", "origen": "app", "item": "BL-021", "titulo": "Aprobar", "rama": "feat/bl-021",
                    "worktree": str(wt), "commit": "e" * 40, "pantallas": {"agrega": ["pago"], "cambia": ["reservar"]}}
        self.carriles = type("K", (), {"lock": threading.RLock(), "derivados": [derivado],
                                       "_buscar": lambda s, i, o=None: next((d for d in s.derivados if d["id"] == i and (o is None or d["origen"] == o)), None)})()
        self.origenes = {}


class TestRutas(TC.Base):
    def setUp(self):
        super().setUp()
        self.wt = self.repo / "wt"
        self.wt.mkdir()
        self.visor = VisorFalso(self, self.wt)
        self.srv = cb.abrir_servidor(47700 + (os.getpid() % 200), cb.ManejadorLienzo)
        self.srv.visor = self.visor
        self.visor.puerto = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def post(self, ruta, cuerpo=None, origen="propio"):
        con = http.client.HTTPConnection("127.0.0.1", self.visor.puerto, timeout=10)
        cab = {"Host": "127.0.0.1:%d" % self.visor.puerto, "Content-Type": "application/json"}
        if origen == "propio":
            cab["Origin"] = "http://127.0.0.1:%d" % self.visor.puerto
        elif origen:
            cab["Origin"] = origen
        con.request("POST", ruta, body=json.dumps(cuerpo if cuerpo is not None else {}), headers=cab)
        r = con.getresponse()
        return r.status, json.loads(r.read() or b"null")

    def test_pedir_calcula_el_resumen_en_el_servidor(self):
        self.nuevo(contexto={"url": "/reservar/", "vista": TC.VISTA, "carril": "BL-021"})
        estado, a = self.post("/api/aprobaciones", {"origen": "app", "carril": "BL-021", "resumen": {"agrega": ["mentira"]}})
        self.assertEqual(estado, 200, a)
        self.assertEqual((a["estado"], a["rama"], a["base"], a["autor"]), ("pedida", "feat/bl-021", "main", "Ana"))
        self.assertEqual(a["resumen"]["agrega"], ["pago"], "no confía en lo que mande el navegador")
        self.assertEqual(a["resumen"]["comentarios_abiertos"], 1)
        self.assertEqual(a["worktree"], str(self.wt))
        self.assertTrue(any(e[1].get("tipo") == "aprobacion" for e in self.visor.eventos))
        self.assertEqual(AP.leer(self.cb, a["id"])["estado"], "pedida")

    def test_pedir_dos_veces_rechaza_y_carril_inexistente_404(self):
        self.assertEqual(self.post("/api/aprobaciones", {"carril": "BL-021"})[0], 200)
        self.assertEqual(self.post("/api/aprobaciones", {"carril": "BL-021"})[0], 409)
        self.assertEqual(self.post("/api/aprobaciones", {"carril": "BL-777"})[0], 404)
        self.assertEqual(self.post("/api/aprobaciones", {"carril": "a b; rm"})[0], 400)
        self.assertEqual(self.post("/api/aprobaciones", {})[0], 400)

    def test_retirar_y_origen_ajeno(self):
        _, a = self.post("/api/aprobaciones", {"carril": "BL-021"})
        self.assertEqual(self.post("/api/aprobaciones/%s/retirar" % a["id"], origen="http://evil.example")[0], 403)
        self.assertEqual(self.post("/api/aprobaciones", {"carril": "BL-021"}, origen=None)[0], 403)
        estado, r = self.post("/api/aprobaciones/%s/retirar" % a["id"])
        self.assertEqual((estado, r["estado"]), (200, "retirada"))
        self.assertEqual(self.post("/api/aprobaciones/%s/retirar" % a["id"])[0], 409, "ya no está pedida")
        _, b = self.post("/api/aprobaciones", {"carril": "BL-021"})
        AP.tomar(self.cb, b["id"], "orq-1")
        self.assertEqual(self.post("/api/aprobaciones/%s/retirar" % b["id"])[0], 409, "tomada: ya no se retira")


if __name__ == "__main__":
    unittest.main(verbosity=2)
