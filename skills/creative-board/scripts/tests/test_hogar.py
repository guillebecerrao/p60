# -*- coding: utf-8 -*-
"""Pruebas de cb_hogar.py: regla de hogar, perfil, orígenes, qué atiende cada sesión e identificadores.
    python3 skills/creative-board/scripts/tests/test_hogar.py
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
sys.path.insert(0, str(AQUI))
import cb_hogar as H  # noqa: E402
from producto import Producto, git, escribir, repo_git  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.p = Producto(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def hogar(self, cwd, **kw):
        h = H.resolver_hogar(cwd, **kw)
        H.cargar_origenes(h)
        return h


class TestReglaDeHogar(Base):
    def test_tres_lugares_llegan_al_mismo_hogar(self):
        wt = self.p.raiz / "agenda-web-rama"
        git(self.p.web, "worktree", "add", "-q", "-b", "feat/x", str(wt))
        for cwd in (self.p.web, wt, self.p.ctx):
            self.assertEqual(H.resolver_hogar(cwd).dir, self.p.hogar.resolve(), cwd)

    def test_dir_manda(self):
        otra = self.p.raiz / "otra"
        otra.mkdir()
        self.assertEqual(H.resolver_hogar(self.p.web, dir=str(otra)).dir, otra.resolve())

    def test_contexto_inexistente_es_4_y_no_crea_ni_usa_el_del_repo_de_codigo(self):
        self.p.perfil(self.p.web, "web", "../no-existe")
        (self.p.web / "creative-board").mkdir()
        with self.assertRaises(H.ErrorHogar) as e:
            H.resolver_hogar(self.p.web)
        self.assertEqual(e.exception.codigo, 4)
        self.assertIn("no-existe", e.exception.mensaje)
        self.assertFalse((self.p.raiz / "no-existe").exists())

    def test_tablero_viejo_en_el_repo_de_codigo_pide_mudanza(self):
        self.p.hogar.rename(self.p.ctx / "p60" / "viejo")
        (self.p.web / "creative-board").mkdir()
        with self.assertRaises(H.ErrorHogar) as e:
            H.resolver_hogar(self.p.web)
        self.assertEqual(e.exception.codigo, 4)
        self.assertIn("mudar", e.exception.mensaje)

    def test_sin_perfil_y_sin_hogar_es_4(self):
        solo = repo_git(self.p.raiz / "solo")
        with self.assertRaises(H.ErrorHogar) as e:
            H.resolver_hogar(solo)
        self.assertEqual(e.exception.codigo, 4)

    def test_contexto_y_codigo_en_el_mismo_repo(self):
        unico = repo_git(self.p.raiz / "unico")
        (unico / "p60" / "creative-board").mkdir(parents=True)
        self.p.perfil(unico, "web", ".")
        self.assertEqual(H.resolver_hogar(unico).dir, (unico / "p60" / "creative-board").resolve())

    def test_sin_contexto_el_hogar_es_el_del_repo_de_codigo(self):
        solo = repo_git(self.p.raiz / "solo")
        self.p.perfil(solo, "app", "")
        h = H.resolver_hogar(solo)
        self.assertEqual(h.dir, solo / "creative-board")
        self.assertEqual(h.modo, "respaldo")


class TestPerfil(Base):
    def test_contexto_del_perfil(self):
        f = self.p.raiz / "perfil.md"
        for texto, esperado in (("---\ncontexto: ../x   # ojo\n---\n", "../x"), ("---\ncontexto: \"../x\"\n---\n", "../x"),
                                ("---\ncontexto:\n---\n", None), ("---\nproyecto: a\n---\n", None), ("# sin frontmatter\n", None),
                                ("---\ncontexto: .\n---\n", ".")):
            f.write_text(texto, encoding="utf-8")
            self.assertEqual(H.contexto_del_perfil(f), esperado, texto)
        self.assertIsNone(H.contexto_del_perfil(self.p.raiz / "no-existe.md"))

    def test_secciones(self):
        self.p.perfil(self.p.web, "web", "../agenda-contexto", extra=(
            "- **Puerto:** 5180\n\n## Creative Board: estado\n\n- **Levantar la app:** `x {puerto}`\n"
            "- **Listar rutas:** `y`\n- **Puerto:** 5190\n"))
        s = H.secciones_perfil(self.p.web / "backlog" / "PERFIL.md")
        self.assertEqual(list(s), ["web", "estado"])
        self.assertEqual((s["web"]["puerto"], s["estado"]["puerto"]), (5180, 5190))
        self.assertTrue(s["estado"]["activado"], "la adicional hereda `activado`")
        self.assertEqual(s["web"]["rama"], "main")

    def test_sin_origen_vale_app_y_sin_seccion_no_falla(self):
        f = self.p.raiz / "p.md"
        f.write_text("## Creative Board\n\n- **Activado:** no (motivo)\n", encoding="utf-8")
        s = H.secciones_perfil(f)
        self.assertEqual(list(s), ["app"])
        self.assertIs(s["app"]["activado"], False)
        f.write_text("# nada\n", encoding="utf-8")
        self.assertFalse(H.secciones_perfil(f)["app"]["seccion"])
        self.assertFalse(H.secciones_perfil(self.p.raiz / "no.md")["app"]["seccion"])


class TestOrigenes(Base):
    def test_origenes_listos_y_contexto_implicito(self):
        h = self.hogar(self.p.ctx)
        self.assertEqual(list(h.origenes), ["web", "panel", "contexto"])
        self.assertEqual([o.estado for o in h.origenes.values()], ["listo"] * 3)
        self.assertEqual(h.origenes["web"].repo, self.p.web)
        self.assertEqual(h.origenes["contexto"].tipo, "prototipos")

    def test_sin_repo_por_repo_perfil_seccion_o_desactivado(self):
        self.p.web.rename(self.p.raiz / "movido")
        (self.p.panel / "backlog" / "PERFIL.md").write_text("# sin seccion\n", encoding="utf-8")
        h = self.hogar(self.p.ctx)
        self.assertEqual(h.origenes["web"].estado, "sin-repo")
        self.assertIn("no está en esta máquina", h.origenes["web"].motivo)
        self.assertEqual(h.origenes["panel"].estado, "sin-repo")
        self.assertIn("sección", h.origenes["panel"].motivo)
        self.p.perfil(self.p.panel, "panel", "../agenda-contexto")
        (self.p.panel / "backlog" / "PERFIL.md").write_text(
            (self.p.panel / "backlog" / "PERFIL.md").read_text().replace("**Activado:** sí", "**Activado:** no"), encoding="utf-8")
        h = self.hogar(self.p.ctx)
        self.assertIn("Activado: no", h.origenes["panel"].motivo)

    def test_local_tiene_prioridad_y_el_autorregistro_lo_escribe(self):
        nuevo = self.p.raiz / "otro-lugar" / "agenda-web"
        self.p.web.rename(self.p.raiz / "tmp-web")
        nuevo.parent.mkdir()
        (self.p.raiz / "tmp-web").rename(nuevo)
        h = self.hogar(self.p.ctx)
        self.assertEqual(h.origenes["web"].estado, "sin-repo")
        h = H.resolver_hogar(nuevo.resolve(), dir=str(self.p.hogar))     # corre desde el repo movido (su `contexto:` relativo ya no apunta)
        H.cargar_origenes(h)
        self.assertEqual(H.registrar_repo_local(h), ["web"])
        local = json.loads((self.p.hogar / ".local" / "origenes.json").read_text())
        self.assertEqual(local["repos"]["web"], str(nuevo.resolve()))
        self.assertEqual(self.hogar(self.p.ctx).origenes["web"].repo, nuevo.resolve())
        h2 = H.resolver_hogar(nuevo.resolve(), dir=str(self.p.hogar))
        H.cargar_origenes(h2)
        self.assertEqual(H.registrar_repo_local(h2), [], "ya está registrado: no reescribe")

    def test_sin_apps_solo_prototipos(self):
        escribir(self.p.hogar / "origenes.json", {"version": 1, "origenes": []})
        self.assertEqual(list(self.hogar(self.p.ctx).origenes), ["contexto"])

    def test_respaldo_es_un_hogar_con_un_origen_app(self):
        solo = repo_git(self.p.raiz / "solo")
        self.p.perfil(solo, "app", "")
        (solo / "creative-board").mkdir()
        h = self.hogar(solo)
        self.assertEqual(list(h.origenes), ["app"])
        self.assertEqual(h.origenes["app"].repo, solo)
        self.assertIsNone(H.que_atiende(h))


class TestAtiende(Base):
    def test_las_filas_de_la_tabla(self):
        self.assertEqual(H.que_atiende(self.hogar(self.p.web)), ["web"])
        self.assertEqual(H.que_atiende(self.hogar(self.p.ctx)), ["contexto", None])
        unico = repo_git(self.p.raiz / "unico")
        (unico / "p60" / "creative-board").mkdir(parents=True)
        escribir(unico / "p60" / "creative-board" / "origenes.json",
                 {"version": 1, "origenes": [{"id": "web", "nombre": "W", "tipo": "app", "repo": "."}]})
        self.p.perfil(unico, "web", ".")
        self.assertEqual(H.que_atiende(self.hogar(unico)), ["web", "contexto", None])

    def test_opcion_origen(self):
        h = self.hogar(self.p.web)
        self.assertEqual(H.que_atiende(h, ["contexto"]), ["contexto", None])
        self.assertIsNone(H.que_atiende(h, ["todos"]))
        self.assertEqual(H.que_atiende(h, ["web", "panel"]), ["web", "panel"])
        with self.assertRaises(H.ErrorHogar) as e:
            H.que_atiende(h, ["no-hay"])
        self.assertEqual(e.exception.codigo, 4)

    def test_perfil_que_declara_un_origen_ausente_es_4(self):
        self.p.perfil(self.p.web, "fantasma", "../agenda-contexto")
        with self.assertRaises(H.ErrorHogar) as e:
            H.que_atiende(self.hogar(self.p.web))
        self.assertEqual(e.exception.codigo, 4)
        self.assertIn("origenes.json", e.exception.mensaje)


class TestIdentificadores(Base):
    def test_nuevo_id_cumple_la_expresion_y_no_se_repite(self):
        vistos = set()
        for _ in range(10000):
            i = H.nuevo_id("CB")
            self.assertRegex(i, r"^CB-[0-9a-hjkmnp-tv-z]{4}-[0-9a-hjkmnp-tv-z]{4}$")
            vistos.add(i)
        self.assertEqual(len(vistos), 10000)
        self.assertRegex(H.nuevo_id("R"), r"^R-[0-9a-hjkmnp-tv-z]{4}-[0-9a-hjkmnp-tv-z]{4}$")

    def test_las_expresiones_aceptan_el_formato_anterior(self):
        for i in ("CB-0007", "CB-k3f9-w7qz", "CB-12345"):
            self.assertTrue(H.ID_CB.match(i), i)
        for i in ("R-003", "R-h4ws-8k1m"):
            self.assertTrue(H.ID_R.match(i), i)
        for i in ("CB-k3f9-w7qu", "CB-k3f9", "CB-007", "CB-ABCD-EFGH", "R-12"):
            self.assertFalse(H.ID_CB.match(i) or H.ID_R.match(i), i)

    def test_origenes_y_trabajo(self):
        self.assertEqual(H.trabajo_de("p60/handoff-delivery/epicas/ep-1/features/feat-a/prototipo/index.html"), "ep-1/feat-a")
        self.assertEqual(H.trabajo_de("p60/validate/oportunidades/op-1/idea-b/proto.html"), "validate:op-1/idea-b")
        self.assertIsNone(H.trabajo_de("otra/cosa.html"))

class TestGitignoreDelHogar(unittest.TestCase):
    """Hallazgo 7: el hogar ignora `copias/` y `.local/`."""

    def test_se_crea_y_se_completa_sin_pisar(self):
        import cb
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(cb.gitignore_faltante(d), [".local/", "copias/"])
            cb.asegurar_gitignore(d)
            self.assertEqual(cb.gitignore_faltante(d), [])
            (Path(d) / ".gitignore").write_text("node_modules/\ncopias/", encoding="utf-8")   # sin salto final
            self.assertEqual(cb.gitignore_faltante(d), [".local/"])
            cb.asegurar_gitignore(d)
            self.assertEqual((Path(d) / ".gitignore").read_text(encoding="utf-8"), "node_modules/\ncopias/\n.local/\n")
            cb.asegurar_gitignore(d)                                                          # idempotente
            self.assertEqual((Path(d) / ".gitignore").read_text(encoding="utf-8").count(".local/"), 1)



if __name__ == "__main__":
    unittest.main(verbosity=1)
