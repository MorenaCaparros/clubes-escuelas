import json
from datetime import timedelta
from unittest import mock

from django.test import override_settings
from django.utils import timezone

from asistencia.models import AvisoDeFalta, Marca, Toma
from instituciones.actual import activar
from instituciones.models import Institucion
from instituciones.tests import Base

from . import ia, motor
from .consultas import Contexto
from .models import UsoAsistente
from .sensibles import limpiar


class Asistente(Base):
    def setUp(self):
        super().setUp()
        for inst in (self.a, self.b):
            Institucion.objects.filter(pk=inst.pk).update(modulos=[*inst.modulos, "asistente"])

    def preguntar(self, rol, texto, **extra):
        self.entrar(rol)
        return self.client.post("/asistente/", {"texto": texto}, headers={"Accept": "application/json"}, **extra).json()


class Guias(Asistente):
    def test_familia_pide_subir_un_comprobante(self):
        r = self.preguntar("familia", "¿Cómo subo un comprobante?")
        self.assertEqual(r["origen"], "guia")
        self.assertTrue(any("Enviar comprobante" in p for p in r["pasos"]))
        self.assertEqual(r["enlaces"][0]["url"], "/cuotas/")

    def test_cada_rol_ve_solo_sus_guias(self):
        self.assertEqual(self.preguntar("docente", "cómo genero las cuotas del mes")["origen"], "nada")
        self.assertEqual(self.preguntar("administracion", "cómo genero las cuotas del mes")["origen"], "guia")
        self.assertEqual(self.preguntar("familia", "cómo paso lista")["origen"], "nada")
        self.assertEqual(self.preguntar("docente", "cómo paso lista")["origen"], "guia")

    def test_avisar_una_falta_es_guia_y_no_consulta(self):
        self.assertEqual(self.preguntar("familia", "quiero avisar una falta")["origen"], "guia")

    def test_modulo_apagado_no_ofrece_su_guia(self):
        Institucion.objects.filter(pk=self.a.pk).update(modulos=["cuotas", "asistente"])
        self.assertEqual(self.preguntar("familia", "cómo pido un certificado")["origen"], "nada")

    def test_una_guia_no_inventa_botones(self):
        # Los textos entre «» de cada guía existen en alguna plantilla.
        import re
        from pathlib import Path

        from django.conf import settings

        from .guias import GUIAS
        texto = "".join(p.read_text() for p in (Path(settings.BASE_DIR) / "templates").rglob("*.html"))
        texto += "".join(p.read_text() for p in Path(settings.BASE_DIR).glob("*/forms.py"))
        texto += "".join(p.read_text() for p in Path(settings.BASE_DIR).glob("*/models.py"))
        faltan = []
        for guia in GUIAS:
            for paso in guia["pasos"]:
                for boton in re.findall(r"«([^»]+)»", paso):
                    base = boton.rstrip("… ").split(" de ")[0]
                    if base not in texto:
                        faltan.append((guia["id"], boton))
        self.assertEqual(faltan, [])


class Consultas(Asistente):
    def test_familia_ve_las_faltas_de_su_hijo(self):
        r = self.preguntar("familia", "cuántas faltas tiene Menor propia")
        self.assertEqual(r["origen"], "consulta")
        self.assertIn("Ausencias: 1", r["texto"])

    def test_nunca_aparece_el_motivo_de_una_falta(self):
        for rol in ("familia", "direccion", "preceptor"):
            r = self.preguntar(rol, "cuántas faltas tiene Menor propia")
            self.assertNotIn("Motivo", json.dumps(r))

    def test_no_se_consulta_a_quien_no_es_de_la_familia(self):
        r = self.preguntar("familia", "cuántas faltas tiene Otro propia")
        self.assertNotIn("Otro propia", r["texto"])

    def test_no_se_ve_nada_de_otra_institucion(self):
        r = self.preguntar("direccion", f"cuántas faltas tiene Menor {self.datos_b['menor'].nombre.split()[-1]}")
        self.assertNotIn("secretob", json.dumps(r))

    def test_adolescente_no_ve_cuotas_ni_otras_personas(self):
        r = self.preguntar("adolescente", "cuánto debo")
        self.assertNotIn("$", r["texto"])
        r = self.preguntar("adolescente", "cuántas faltas tengo")
        self.assertEqual(r["origen"], "consulta")
        self.assertNotIn("Tutor", r["texto"])

    def test_cuotas_de_la_familia(self):
        Institucion.objects.filter(pk=self.a.pk).update(modulos=[*self.a.modulos, "asistente"])
        with activar(self.a):
            pago = self.datos_a["pago"]
            pago.__class__.objects.filter(pk=pago.pk).delete()
        r = self.preguntar("familia", "cuánto debo de Menor propia")
        self.assertEqual(r["origen"], "consulta")
        self.assertIn("$1.000", r["texto"])
        self.assertEqual(r["enlaces"][0]["url"], "/cuotas/")

    def test_docente_ve_quienes_vienen_hoy_solo_en_sus_actividades(self):
        r = self.preguntar("docente", "quiénes vienen hoy")
        self.assertEqual(r["origen"], "consulta")
        self.assertIn(self.datos_a["actividad"].nombre, r["texto"])
        self.assertNotIn(self.datos_b["actividad"].nombre, r["texto"])

    def test_quien_avisó_que_no_viene_figura_aparte(self):
        r = self.preguntar("preceptor", "quiénes vienen hoy")
        self.assertIn("Avisaron que no vienen", r["texto"])

    def test_la_familia_no_puede_ver_quienes_vienen(self):
        self.assertNotEqual(self.preguntar("familia", "quiénes vienen hoy")["origen"], "consulta")

    def test_cuantas_faltas_le_quedan(self):
        Institucion.objects.filter(pk=self.a.pk).update(faltas_permitidas=3)
        r = self.preguntar("familia", "cuántas faltas tiene Menor propia")
        self.assertIn("quedan 2", r["texto"])

    def test_el_personal_tiene_que_decir_de_quien(self):
        r = self.preguntar("direccion", "cuántas faltas tiene")
        self.assertTrue(r["texto"].startswith("¿De quién?"))

    def test_un_dia_en_que_despues_estuvo_no_cuenta_como_falta(self):
        with activar(self.a):
            toma = Toma.objects.create(actividad=self.datos_a["actividad"], fecha=timezone.localdate() - timedelta(days=1),
                                       momento="Salida")
            Marca.objects.create(toma=toma, persona=self.datos_a["menor"], estado="presente")
        r = self.preguntar("familia", "cuántas faltas tiene Menor propia")
        self.assertIn("Ausencias: 0", r["texto"])


class Acceso(Asistente):
    def test_modulo_apagado_no_existe(self):
        Institucion.objects.filter(pk=self.a.pk).update(modulos=["cuotas"])
        self.entrar("familia")
        self.assertEqual(self.client.get("/asistente/").status_code, 404)

    def test_exige_sesion(self):
        self.assertEqual(self.client.get("/asistente/").status_code, 302)

    def test_todos_los_roles_entran_y_el_microfono_solo_ahi(self):
        for rol in ("direccion", "administracion", "preceptor", "docente", "familia", "adolescente"):
            self.entrar(rol)
            r = self.client.get("/asistente/")
            self.assertEqual(r.status_code, 200, rol)
            self.assertIn("microphone=(self)", r.headers["Permissions-Policy"])
        self.assertIn("microphone=()", self.client.get("/").headers["Permissions-Policy"])

    def test_funciona_sin_javascript(self):
        self.entrar("familia")
        r = self.client.post("/asistente/", {"texto": "cómo subo un comprobante"})
        self.assertContains(r, "Enviar comprobante")

    def test_no_se_guarda_ninguna_pregunta(self):
        self.preguntar("familia", "cuántas faltas tiene Menor propia")
        self.assertFalse(UsoAsistente.todos.exists())


class Sensibles(Asistente):
    def test_se_limpian_documentos_correos_y_telefonos(self):
        self.assertEqual(limpiar("dni 12.345.678"), "dni [documento]")
        self.assertEqual(limpiar("a@b.com"), "[correo]")
        self.assertEqual(limpiar("+54 11 5555-4444"), "[número]")
        self.assertEqual(limpiar("la cuota de 22.000"), "la cuota de 22.000")


@override_settings(OPENROUTER_CLAVE="clave-de-prueba", ASISTENTE_IA_POR_DIA=2)
class ConIA(Asistente):
    def activar(self):
        Institucion.objects.filter(pk=self.a.pk).update(asistente_ia=True)

    def _texto(self, contenido):
        return {"choices": [{"message": {"content": contenido}}]}

    def test_apagada_por_defecto_no_sale_a_internet(self):
        with mock.patch("asistente.ia._llamar") as llamar:
            r = self.preguntar("familia", "contame un chiste")
        llamar.assert_not_called()
        self.assertEqual(r["origen"], "nada")

    def test_sin_clave_no_se_usa(self):
        self.activar()
        with override_settings(OPENROUTER_CLAVE=""), mock.patch("asistente.ia._llamar") as llamar:
            self.preguntar("familia", "contame un chiste")
        llamar.assert_not_called()

    def test_lo_que_entiende_el_motor_no_va_a_la_ia(self):
        self.activar()
        with mock.patch("asistente.ia._llamar") as llamar:
            self.preguntar("familia", "cómo subo un comprobante")
        llamar.assert_not_called()

    def test_la_pregunta_sale_limpia_y_pide_proveedores_que_no_guardan(self):
        self.activar()
        with mock.patch("asistente.ia._llamar", return_value=self._texto("Hola")) as llamar:
            r = self.preguntar("familia", "mi dni es 12.345.678, mail a@b.com: contame un chiste")
        self.assertEqual(r["origen"], "ia")
        cuerpo = llamar.call_args.args[0]
        enviado = json.dumps(cuerpo)
        self.assertNotIn("12.345.678", enviado)
        self.assertNotIn("a@b.com", enviado)
        self.assertEqual(cuerpo["provider"], {"data_collection": "deny"})

    def test_la_ia_pide_datos_con_los_permisos_de_quien_pregunta(self):
        self.activar()
        otro = self.datos_a["otro"].pk  # no es de la familia
        menor = self.datos_a["menor"].pk
        pedidos = [{"choices": [{"message": {"content": None, "tool_calls": [
            {"id": "1", "type": "function", "function": {"name": "faltas", "arguments": json.dumps({"persona_id": otro})}},
            {"id": "2", "type": "function", "function": {"name": "faltas", "arguments": json.dumps({"persona_id": menor})}},
        ]}}]}, self._texto("Listo")]
        with mock.patch("asistente.ia._llamar", side_effect=pedidos) as llamar:
            r = self.preguntar("familia", "contame algo raro")
        self.assertEqual(r["texto"], "Listo")
        herramientas = [m for m in llamar.call_args_list[1].args[0]["messages"] if m["role"] == "tool"]
        self.assertIn("No podés consultar", herramientas[0]["content"])
        self.assertIn("ausencias", herramientas[1]["content"])
        self.assertNotIn("Motivo", json.dumps(llamar.call_args_list[1].args[0]))

    def test_tope_diario(self):
        self.activar()
        with mock.patch("asistente.ia._llamar", return_value=self._texto("ok")) as llamar:
            for _ in range(3):
                r = self.preguntar("familia", "contame un chiste")
        self.assertEqual(llamar.call_count, 2)
        self.assertIn("máximo", r["texto"])

    def test_si_falla_la_red_se_dice_sin_romper(self):
        self.activar()
        import urllib.error
        with mock.patch("asistente.ia._llamar", side_effect=urllib.error.URLError("x")):
            r = self.preguntar("familia", "contame un chiste")
        self.assertEqual(r["origen"], "nada")
        self.assertIn("no puedo consultar", r["texto"])
