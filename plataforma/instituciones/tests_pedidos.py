"""Lo que pidió cada institución poder decidir: prorrateo, promociones, retención, docentes, citas."""

from datetime import date, timedelta
from io import StringIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone

from asistencia.models import Docencia
from certificados.models import Certificado
from cuotas import reglas as calculo
from cuotas import servicios as cuotas
from cuotas.models import Actividad, Cuota, Inscripcion, Pago, Promocion, Reglas
from entrevistas.models import Entrevista, Horario
from notificaciones.models import Aviso
from personas.models import Persona
from turnos.models import Compra

from .actual import activar
from notificaciones.management.commands.recordar_vencimientos import recordar

from .models import Institucion, Membresia
from .tests import Base


class Prorrateo(Base):
    def test_proporcional_a_los_dias_que_quedan(self):
        # Diciembre tiene 31 días: desde el 16 quedan 16.
        self.assertEqual(calculo.proporcional(3100, date(2026, 12, 16), date(2026, 12, 31)), 1600)
        self.assertEqual(calculo.proporcional(3100, date(2026, 12, 1), date(2026, 12, 31)), 3100)

    def _inscribir_a_mitad(self, prorrateo):
        with activar(self.a):
            Reglas.objects.update(prorrateo=prorrateo)
            nueva = Persona.objects.create(nombre="Nueva", apellido="Alta")
            Inscripcion.objects.create(persona=nueva, actividad=self.datos_a["actividad"],
                                       desde=date(2026, 12, 16))
            cuotas.generar(date(2026, 12, 1))
            return Cuota.objects.get(inscripcion__persona=nueva).base

    def test_con_prorrateo_cobra_proporcional(self):
        self.assertEqual(self._inscribir_a_mitad("dias"), 516)  # 1000 * 16 / 31

    def test_sin_prorrateo_cobra_el_mes_entero(self):
        self.assertEqual(self._inscribir_a_mitad(""), 1000)


class Promociones(Base):
    def setUp(self):
        super().setUp()
        with activar(self.a):  # la cuota de ejemplo trae un comprobante en revisión: se libera
            Pago.objects.filter(cuota=self.datos_a["cuota"]).delete()

    def test_por_fecha_se_aplica_sola_y_queda_en_la_cuota(self):
        with activar(self.a):
            Promocion.objects.create(nombre="Verano", porcentaje=20, desde=date(2027, 1, 1), hasta=date(2027, 2, 28))
            cuotas.generar(date(2027, 1, 1))
            cuota = Cuota.objects.get(periodo=date(2027, 1, 1), inscripcion=self.datos_a["inscripcion"])
            self.assertEqual((cuota.promocion, cuota.descuento_promocion), ("Verano", 200))
            self.assertEqual(calculo.importe(cuota, date(2027, 1, 8)), 800)
            cuotas.generar(date(2027, 3, 1))
            self.assertEqual(Cuota.objects.get(periodo=date(2027, 3, 1)).descuento_promocion, 0)

    def test_con_codigo_lo_aplica_la_familia(self):
        with activar(self.a):
            Promocion.objects.create(nombre="Amigos", porcentaje=50, codigo="AMIGOS")
            cuota = self.datos_a["cuota"]
        self.entrar("familia")
        self.client.post(f"/cuotas/{cuota.pk}/codigo/", {"codigo": " amigos "})
        with activar(self.a):
            self.assertEqual(Cuota.objects.get(pk=cuota.pk).descuento_promocion, 500)

    def test_codigo_equivocado_o_vencido_no_sirve(self):
        with activar(self.a):
            Promocion.objects.create(nombre="Viejo", porcentaje=50, codigo="VIEJO",
                                     hasta=date.today() - timedelta(days=1))
            cuota = self.datos_a["cuota"]
            for codigo in ("NOEXISTE", "VIEJO", self.datos_b["promocion"].codigo):
                with self.assertRaises(cuotas.NoSePuede):
                    cuotas.aplicar_codigo(cuota.pk, codigo)

    def test_no_se_cambia_una_promocion_por_otra_peor(self):
        with activar(self.a):
            Promocion.objects.create(nombre="Grande", porcentaje=50, codigo="GRANDE")
            Promocion.objects.create(nombre="Chica", porcentaje=10, codigo="CHICA")
            cuota = self.datos_a["cuota"]
            cuotas.aplicar_codigo(cuota.pk, "GRANDE")
            with self.assertRaises(cuotas.NoSePuede):
                cuotas.aplicar_codigo(cuota.pk, "CHICA")

    def test_la_institucion_las_gestiona_y_la_familia_no(self):
        self.entrar("administracion")
        self.assertEqual(self.client.post("/cuotas/promociones/nueva/", {
            "nombre": "Hermanos", "porcentaje": 15, "codigo": "hermanos", "activa": "on"}).status_code, 302)
        with activar(self.a):
            self.assertTrue(Promocion.objects.filter(codigo="HERMANOS").exists())
        self.entrar("familia")
        self.assertEqual(self.client.get("/cuotas/promociones/").status_code, 403)


class Retencion(Base):
    def _viejo(self, dias):
        return timezone.now() - timedelta(days=dias)

    def test_se_archiva_a_los_90_y_se_borra_al_ano(self):
        with activar(self.a):
            pago, compra = self.datos_a["pago"], self.datos_a["compra"]
            Pago.objects.filter(pk=pago.pk).update(cargado=self._viejo(100), estado="aprobado")
            Compra.objects.filter(pk=compra.pk).update(cargado=self._viejo(100), estado="aprobada")
        call_command("depurar", stdout=StringIO())
        with activar(self.a):
            pago.refresh_from_db()
            self.assertTrue(pago.archivado)
            self.assertTrue(pago.archivo)  # se conserva
            Pago.objects.filter(pk=pago.pk).update(cargado=self._viejo(400))
        self.entrar("direccion")
        self.assertEqual(self.client.get(f"/comprobantes/{pago.pk}/archivo/").status_code, 404)
        call_command("depurar", stdout=StringIO())
        with activar(self.a):
            pago.refresh_from_db()
            self.assertFalse(pago.archivo)
            self.assertEqual(pago.importe, 1000)  # el registro queda

    def test_el_plazo_lo_elige_cada_institucion(self):
        self.a.dias_comprobantes = 200
        self.a.save()
        with activar(self.a):
            Pago.objects.filter(pk=self.datos_a["pago"].pk).update(cargado=self._viejo(100))
        call_command("depurar", stdout=StringIO())
        with activar(self.a):
            self.assertFalse(Pago.objects.get(pk=self.datos_a["pago"].pk).archivado)

    def test_no_toca_lo_que_esta_en_revision_ni_a_la_otra_institucion(self):
        with activar(self.a):
            Pago.objects.filter(pk=self.datos_a["pago"].pk).update(cargado=self._viejo(500), estado="revision")
        call_command("depurar", stdout=StringIO())
        with activar(self.a):
            self.assertFalse(Pago.objects.get(pk=self.datos_a["pago"].pk).archivado)
        with activar(self.b):
            self.assertFalse(Pago.objects.get(pk=self.datos_b["pago"].pk).archivado)

    def test_certificados_se_ocultan_y_al_ano_se_borran(self):
        with activar(self.a):
            c = self.datos_a["certificado"]
            Certificado.objects.filter(pk=c.pk).update(estado="emitido", resuelto=self._viejo(100))
        self.entrar("direccion")
        call_command("depurar", stdout=StringIO())
        self.assertEqual(self.client.get(f"/certificados/{c.pk}/").status_code, 404)
        with activar(self.a):
            self.assertTrue(Certificado.objects.filter(pk=c.pk).exists())
            Certificado.objects.filter(pk=c.pk).update(resuelto=self._viejo(400))
        call_command("depurar", stdout=StringIO())
        with activar(self.a):
            self.assertFalse(Certificado.objects.filter(pk=c.pk).exists())


class AclaracionDeCertificados(Base):
    def _emitido(self):
        with activar(self.a):
            c = self.datos_a["certificado"]
            Certificado.objects.filter(pk=c.pk).update(estado="emitido", texto="Texto", resuelto=timezone.now())
        self.entrar("familia")
        return self.client.get(f"/certificados/{c.pk}/")

    def test_muestra_la_aclaracion_de_la_institucion(self):
        self.a.aclaracion_certificados = "Se comprueba llamando a secretaría."
        self.a.save()
        self.assertContains(self._emitido(), "Se comprueba llamando a secretaría.")

    def test_si_firman_a_mano_se_puede_dejar_vacia(self):
        self.a.aclaracion_certificados = ""
        self.a.save()
        self.assertNotContains(self._emitido(), "sin firma")


class DocentesComunican(Base):
    def _enviar(self, actividad):
        self.entrar("docente")
        return self.client.post("/avisos/comunicar/", {"titulo": "Hoy no hay", "texto": "x", "actividad": actividad.pk})

    def test_por_defecto_no(self):
        self.assertEqual(self.client.get("/avisos/comunicar/").status_code, 302)
        self.entrar("docente")
        self.assertEqual(self.client.get("/avisos/comunicar/").status_code, 403)

    def test_si_lo_define_la_direccion_solo_a_sus_actividades(self):
        self.a.docentes_comunican = True
        self.a.save()
        self.assertEqual(self._enviar(self.datos_a["actividad"]).status_code, 302)
        with activar(self.a):
            ajena = Actividad.objects.create(nombre="Ajena", precio=1)
        respuesta = self._enviar(ajena)
        self.assertEqual(respuesta.status_code, 200)  # vuelve con el error
        with activar(self.a):
            self.assertEqual(Aviso.objects.filter(titulo="Nuevo comunicado").count() > 0, True)

    def test_un_docente_no_puede_mandar_a_todas_las_familias(self):
        self.a.docentes_comunican = True
        self.a.save()
        self.entrar("docente")
        r = self.client.post("/avisos/comunicar/", {"titulo": "x", "texto": "x", "actividad": ""})
        self.assertEqual(r.status_code, 200)


class Citas(Base):
    def _libre(self):
        with activar(self.a):
            docente = Membresia.objects.get(institucion=self.a, rol="docente")
            Docencia.objects.get_or_create(actividad=self.datos_a["actividad"], membresia=docente)
            return Horario.objects.create(membresia=docente, con_quien="Prof",
                                          inicio=timezone.now() + timedelta(days=4))

    def test_el_personal_cita_y_la_familia_lo_ve(self):
        horario = self._libre()
        self.entrar("docente")
        r = self.client.post(f"/entrevistas/horarios/{horario.pk}/citar/",
                             {"persona": self.datos_a["menor"].pk, "motivo": "Notas"})
        self.assertEqual(r.status_code, 302)
        with activar(self.a):
            e = Entrevista.objects.get(horario=horario)
            self.assertTrue(e.citada)
            self.assertTrue(Aviso.objects.filter(usuario=self.cuentas_a["familia"], titulo="Te citaron a una entrevista").exists())
        self.entrar("familia")
        self.assertContains(self.client.get(f"/entrevistas/{e.pk}/"), "La pidió la institución")

    def test_la_familia_puede_cancelar_una_citada(self):
        horario = self._libre()
        self.entrar("docente")
        self.client.post(f"/entrevistas/horarios/{horario.pk}/citar/", {"persona": self.datos_a["menor"].pk})
        with activar(self.a):
            e = Entrevista.objects.get(horario=horario)
        self.entrar("familia")
        self.client.post(f"/entrevistas/{e.pk}/cancelar/")
        with activar(self.a):
            self.assertEqual(Entrevista.objects.get(pk=e.pk).estado, "cancelada")

    def test_un_docente_no_cita_a_quien_no_cursa_con_el(self):
        horario = self._libre()
        self.entrar("docente")
        r = self.client.post(f"/entrevistas/horarios/{horario.pk}/citar/", {"persona": self.datos_a["otro"].pk})
        self.assertEqual(r.status_code, 404)

    def test_la_familia_no_puede_citar(self):
        horario = self._libre()
        self.entrar("familia")
        self.assertEqual(self.client.get(f"/entrevistas/horarios/{horario.pk}/citar/").status_code, 403)


class RecordatorioDeCuotas(Base):
    def _avisos(self):
        return Aviso.todos.filter(titulo="Una cuota está por vencer").count()

    def _vence(self):
        return self.datos_a["cuota"].vence

    def _sin_pago(self):
        pago = self.datos_a["pago"]
        pago.__class__.todos.filter(pk=pago.pk).delete()

    def test_por_defecto_esta_apagado(self):
        self.assertFalse(self.a.recordar_cuotas)
        self._sin_pago()
        self.assertEqual(recordar(self._vence() - timedelta(days=1)), 0)
        self.assertEqual(self._avisos(), 0)

    def test_solo_avisa_la_que_lo_activo(self):
        self._sin_pago()
        Institucion.objects.filter(pk=self.a.pk).update(recordar_cuotas=True)
        recordar(self._vence() - timedelta(days=1))
        with activar(self.a):
            self.assertEqual(self._avisos(), 1)
        self.assertEqual(Aviso.todos.filter(institucion=self.b, titulo="Una cuota está por vencer").count(), 0)

    def test_respeta_los_dias_de_anticipacion(self):
        self._sin_pago()
        Institucion.objects.filter(pk=self.a.pk).update(recordar_cuotas=True, dias_recordatorio=1)
        recordar(self._vence() - timedelta(days=2))
        self.assertEqual(self._avisos(), 0)
        recordar(self._vence() - timedelta(days=1))
        self.assertEqual(self._avisos(), 1)

    def test_apagarlo_no_borra_lo_ya_enviado(self):
        self._sin_pago()
        Institucion.objects.filter(pk=self.a.pk).update(recordar_cuotas=True)
        recordar(self._vence() - timedelta(days=1))
        Institucion.objects.filter(pk=self.a.pk).update(recordar_cuotas=False)
        recordar(self._vence() - timedelta(days=1))
        self.assertEqual(self._avisos(), 1)

    def test_la_direccion_lo_cambia_en_ajustes(self):
        self.entrar("direccion")
        datos = {"nombre": self.a.nombre, "tipo": self.a.tipo, "color": self.a.color,
                 "palabra_integrante": "alumno", "palabra_integrantes": "alumnos", "edad_minima": 13,
                 "dias_comprobantes": 90, "dias_certificados": 90, "aclaracion_certificados": "",
                 "elegidos": self.a.modulos, "recordar_cuotas": "on", "dias_recordatorio": 5, "dias_pendientes": 3}
        self.client.post("/configuracion/", datos)
        self.a.refresh_from_db()
        self.assertTrue(self.a.recordar_cuotas)
        self.assertEqual(self.a.dias_recordatorio, 5)
        self.client.post("/configuracion/", {**datos, "dias_recordatorio": 40})
        self.a.refresh_from_db()
        self.assertEqual(self.a.dias_recordatorio, 5)


class AltaDeInstitucion(Base):
    def _crear(self, *args):
        salida = StringIO()
        call_command("crear_institucion", *args, stdout=salida)
        texto = salida.getvalue()
        return texto, next(l for l in texto.splitlines() if "/invitacion/" in l).strip()

    def test_la_direccion_crea_su_cuenta_con_el_enlace(self):
        texto, enlace = self._crear("Club Nuevo", "--tipo", "club", "--sitio", "https://patio.test")
        self.assertTrue(enlace.startswith("https://patio.test/invitacion/"))
        ruta = enlace.removeprefix("https://patio.test")
        self.assertEqual(self.client.get(ruta).status_code, 200)
        r = self.client.post(ruta, {"username": "nueva-direccion", "password1": "una-clave-larga-123", "password2": "una-clave-larga-123"})
        self.assertEqual(r.status_code, 302)
        inst = Institucion.objects.get(nombre="Club Nuevo")
        miembro = Membresia.objects.get(institucion=inst)
        self.assertEqual((miembro.usuario.username, miembro.rol), ("nueva-direccion", "direccion"))
        self.assertEqual(self.client.get(ruta).status_code, 410)  # un solo uso

    def test_arranca_con_modulos_basicos_y_certificados_de_arranque(self):
        self._crear("Colegio Nuevo", "--tipo", "escuela")
        inst = Institucion.objects.get(nombre="Colegio Nuevo")
        self.assertEqual(inst.modulos, ["cuotas", "comprobantes", "asistencia", "avisos", "asistente"])
        self.assertEqual((inst.palabra_integrante, inst.palabra_integrantes), ("alumno", "alumnos"))
        with activar(inst):
            from certificados.models import Tipo
            self.assertTrue(Tipo.objects.exists())

    def test_no_se_pisa_ni_se_acepta_cualquier_cosa(self):
        from django.core.management.base import CommandError
        self._crear("Club Repetido")
        for args in (("club repetido",), ("Otro", "--modulos", "inventado"), ("Otro", "--color", "#ffff00")):
            with self.assertRaises(CommandError):
                self._crear(*args)
        self.assertEqual(Institucion.objects.filter(nombre__icontains="otro").count(), 0)

    def test_no_toca_a_las_demas_instituciones(self):
        antes = list(Institucion.objects.order_by("pk").values_list("pk", "modulos"))
        self._crear("Club Aparte")
        self.assertEqual(list(Institucion.objects.filter(pk__in=[a for a, _ in antes]).order_by("pk")
                              .values_list("pk", "modulos")), antes)


@override_settings(TAREAS_CLAVE="clave-de-las-tareas")
class TareasDiarias(Base):
    def _post(self, clave="clave-de-las-tareas"):
        cabeceras = {"Authorization": f"Bearer {clave}"} if clave else {}
        return self.client.post("/tareas/diarias/", headers=cabeceras)

    def test_sin_clave_configurada_no_existe(self):
        with override_settings(TAREAS_CLAVE=""):
            self.assertEqual(self._post("").status_code, 404)
            self.assertEqual(self._post("cualquiera").status_code, 404)

    def test_clave_incorrecta_o_ausente(self):
        self.assertEqual(self._post("otra").status_code, 403)
        self.assertEqual(self._post("").status_code, 403)

    def test_solo_post(self):
        self.assertEqual(self.client.get("/tareas/diarias/", headers={"Authorization": "Bearer clave-de-las-tareas"}).status_code, 405)

    def test_con_la_clave_manda_los_recordatorios_de_quien_los_activo(self):
        Institucion.objects.filter(pk=self.a.pk).update(recordar_cuotas=True, dias_recordatorio=15)
        pago = self.datos_a["pago"]
        pago.__class__.todos.filter(pk=pago.pk).delete()
        r = self._post()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["avisos_de_cuotas"], 1)
        self.assertEqual(self._post().json()["avisos_de_cuotas"], 0)  # sin repetir
