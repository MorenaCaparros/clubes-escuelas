from datetime import timedelta
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from instituciones.actual import activar
from instituciones.models import Membresia
from instituciones.tests import Base
from notificaciones.models import Aviso

from . import servicios, transcripcion
from .models import Entrevista, Horario, ReglasEntrevistas

WEBM = b"\x1a\x45\xdf\xa3" + b"0" * 40


class Entrevistas(Base):
    def setUp(self):
        super().setUp()
        self.docente = Membresia.objects.get(institucion=self.a, rol="docente")
        with activar(self.a):
            self.horario = Horario.objects.create(membresia=self.docente, con_quien="Profe",
                                                  inicio=timezone.now() + timedelta(minutes=5))

    def reservar(self):
        self.entrar("familia")
        self.client.post(f"/entrevistas/horarios/{self.horario.pk}/pedir/",
                         {"persona": self.datos_a["menor"].pk, "motivo": "Cómo viene"})
        self.e = Entrevista.todos.get(horario=self.horario, estado="reservada")
        self.url = f"/entrevistas/{self.e.pk}/"

    def permiso(self, rol, decision="acepto"):
        self.entrar(rol)
        self.client.post(self.url + "permiso/", {"decision": decision})

    def subir(self, contenido=WEBM, rol="docente"):
        self.entrar(rol)
        return self.client.post(self.url + "grabacion/", {"audio": SimpleUploadedFile("e.webm", contenido)},
                                headers={"X-Grabador": "1"})

    def leer(self):
        self.e.refresh_from_db(from_queryset=Entrevista.todos.all())
        return self.e

    def test_un_horario_se_reserva_una_sola_vez_y_avisa(self):
        self.reservar()
        with activar(self.a), self.assertRaises(servicios.NoSePuede):
            servicios.reservar(self.horario.pk, self.datos_a["tutor"], self.cuentas_a["familia"])
        self.assertTrue(Aviso.todos.filter(usuario=self.cuentas_a["docente"]).exists())

    def test_solo_la_ven_sus_participantes_y_direccion(self):
        self.reservar()
        for rol, codigo in (("familia", 200), ("docente", 200), ("direccion", 200),
                            ("preceptor", 404), ("administracion", 404), ("adolescente", 403)):
            self.entrar(rol)
            self.assertEqual(self.client.get(self.url).status_code, codigo, rol)

    def test_el_microfono_se_habilita_solo_para_quien_la_da(self):
        self.reservar()
        self.assertIn("microphone=()", self.client.get(self.url).headers["Permissions-Policy"])
        self.entrar("docente")
        self.assertIn("microphone=(self)", self.client.get(self.url).headers["Permissions-Policy"])

    def test_sin_los_dos_permisos_no_se_guarda_audio(self):
        self.reservar()
        self.permiso("docente")
        self.assertEqual(self.subir().status_code, 400)
        self.permiso("direccion")  # no participa: no puede dar permiso por nadie
        self.assertIsNone(self.leer().permiso_familia)
        self.permiso("familia")
        self.assertEqual(self.subir().status_code, 204)
        self.assertEqual(self.leer().estado_transcripcion, "pendiente")

    def test_rechaza_lo_que_no_es_audio(self):
        self.reservar()
        self.permiso("docente")
        self.permiso("familia")
        self.assertEqual(self.subir(b"<html>").status_code, 400)

    def grabada(self):
        self.reservar()
        self.permiso("docente")
        self.permiso("familia")
        self.subir()

    def test_se_transcribe_y_la_familia_ve_el_texto_pero_no_el_audio(self):
        self.grabada()
        with mock.patch.object(transcripcion, "texto_de", return_value="[00:00] Hola"):
            self.assertTrue(transcripcion.procesar(self.a.pk, self.e.pk))
        self.entrar("familia")
        self.assertContains(self.client.get(self.url), "Hola")
        self.assertEqual(self.client.get(self.url + "audio/").status_code, 404)
        self.entrar("docente")
        self.assertEqual(self.client.get(self.url + "audio/").status_code, 200)
        with activar(self.a):
            ReglasEntrevistas.objects.update(familia_ve_transcripcion=False)
        self.entrar("familia")
        self.assertNotContains(self.client.get(self.url), "Hola")

    def test_retirar_el_permiso_borra_audio_y_texto(self):
        self.grabada()
        archivo = self.leer().audio.path
        self.permiso("familia", "retiro")
        e = self.leer()
        self.assertEqual((bool(e.audio), e.transcripcion, e.estado_transcripcion), (False, "", ""))
        with self.assertRaises(FileNotFoundError):
            open(archivo)

    def test_si_retiran_el_permiso_mientras_transcribe_no_queda_el_texto(self):
        self.grabada()

        def retira_en_el_medio(ruta):
            servicios.permiso(self.e.pk, "familia", False)
            return "texto que no debe quedar"

        with mock.patch.object(transcripcion, "texto_de", side_effect=retira_en_el_medio):
            self.assertFalse(transcripcion.procesar(self.a.pk, self.e.pk))
        self.assertEqual(self.leer().transcripcion, "")

    def test_el_audio_vencido_se_borra_y_queda_el_texto(self):
        self.grabada()
        with mock.patch.object(transcripcion, "texto_de", return_value="queda"):
            transcripcion.procesar(self.a.pk, self.e.pk)
        Entrevista.todos.filter(pk=self.e.pk).update(grabada=timezone.now() - timedelta(days=31))
        with activar(self.a):
            servicios.purgar_audios()
        self.assertEqual((bool(self.leer().audio), self.e.transcripcion), (False, "queda"))

    def test_la_familia_no_cancela_fuera_de_plazo(self):
        self.reservar()
        self.client.post(self.url + "cancelar/")
        self.assertEqual(self.leer().estado, "reservada")
        self.entrar("docente")
        self.client.post(self.url + "cancelar/")
        self.assertEqual(self.leer().estado, "cancelada")
