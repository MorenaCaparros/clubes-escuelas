from datetime import timedelta
from unittest import mock

from django.test import override_settings
from django.utils import timezone

from instituciones.actual import activar
from instituciones.models import Institucion
from instituciones.tests import Base
from notificaciones.management.commands.recordar_vencimientos import recordar
from notificaciones.models import Aviso, Suscripcion

from .models import AvisoDeFalta, Marca, Toma


class Asistencia(Base):
    def setUp(self):
        super().setUp()
        self.hoy = timezone.localdate()
        self.menor = self.datos_a["menor"]
        self.url = f"/asistencia/actividad/{self.datos_a['actividad'].pk}/"
        AvisoDeFalta.todos.all().delete()
        Aviso.todos.all().delete()

    def lista(self, estado, momento="Entrada", rol="preceptor"):
        self.entrar(rol)
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(self.url, {"fecha": self.hoy.isoformat(), "momento": momento,
                                               f"p{self.menor.pk}": estado})

    def titulos(self, rol):
        return [a.titulo for a in Aviso.todos.filter(usuario=self.cuentas_a[rol]).order_by("pk")]

    def test_estaba_y_ya_no_esta(self):
        self.lista("presente")
        self.assertEqual(self.titulos("familia"), [])
        self.lista("ausente", "Segunda hora", rol="docente")
        self.assertEqual(self.titulos("familia"), ["Revisá la asistencia de hoy"])
        self.assertEqual(self.titulos("preceptor"), ["Alguien que estaba ya no está"])
        self.entrar("preceptor")
        self.assertContains(self.client.get("/asistencia/"), "Estaban y ahora figuran ausentes")

    def test_falta_se_avisa_una_vez_y_se_puede_corregir(self):
        self.lista("ausente")
        self.lista("ausente", "Segunda hora")
        self.assertEqual(self.titulos("familia"), ["Se registró una falta"])
        self.assertEqual(Toma.todos.filter(fecha=self.hoy).count(), 2)
        self.lista("presente")
        # Estaba en la entrada pero en la segunda lista sigue ausente: se nombra esa.
        aviso = Aviso.todos.filter(usuario=self.cuentas_a["familia"]).order_by("-pk").first()
        self.assertIn("«Segunda hora»", aviso.texto)
        self.lista("presente", "Segunda hora")
        self.assertEqual(self.titulos("familia")[-1], "Se corrigió la asistencia")
        self.assertEqual(Marca.todos.filter(toma__fecha=self.hoy).count(), 2)  # corregir no duplica

    def test_si_la_familia_aviso_no_se_le_avisa(self):
        self.entrar("familia")
        self.client.post(f"/asistencia/avisar/{self.menor.pk}/",
                         {"desde": self.hoy, "hasta": self.hoy, "motivo": "Turno médico"})
        self.assertEqual(self.titulos("preceptor"), ["Hay un aviso de falta"])
        self.lista("ausente")
        self.assertEqual(self.titulos("familia"), [])

    def test_cada_docente_solo_en_lo_suyo(self):
        with activar(self.a):
            from cuotas.models import Actividad
            ajena = Actividad.objects.create(nombre="Otra", precio=1)
        self.entrar("docente")
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(self.client.get(f"/asistencia/actividad/{ajena.pk}/").status_code, 404)
        self.entrar("preceptor")
        self.assertEqual(self.client.get(f"/asistencia/actividad/{ajena.pk}/").status_code, 200)
        for rol in ("administracion", "familia"):
            self.entrar(rol)
            self.assertEqual(self.client.get(self.url).status_code, 403, rol)

    def test_quien_ve_un_certificado(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        self.entrar("familia")
        self.client.post(f"/asistencia/avisar/{self.menor.pk}/", {
            "desde": self.hoy, "hasta": self.hoy, "motivo": "Reposo",
            "adjunto": SimpleUploadedFile("c.pdf", b"%PDF-1.4")})
        falta = AvisoDeFalta.todos.get()
        url = f"/asistencia/faltas/{falta.pk}/adjunto/"
        for rol, codigo in (("familia", 200), ("preceptor", 200), ("direccion", 200), ("docente", 403),
                            ("administracion", 403), ("adolescente", 403)):
            self.entrar(rol)
            self.assertEqual(self.client.get(url).status_code, codigo, rol)
        self.entrar("preceptor")
        self.client.post(f"/asistencia/faltas/{falta.pk}/", {"decision": "aceptar"})
        self.assertEqual(self.titulos("familia"), ["Revisaron tu aviso de falta"])

    @override_settings(VAPID_PUBLICA="publica", VAPID_PRIVADA="privada")
    def test_al_celular_no_va_ningun_nombre(self):
        with mock.patch("notificaciones.envio.threading.Thread") as hilo:
            self.lista("ausente")
        datos = hilo.call_args.kwargs["args"][1]
        self.assertNotIn(self.menor.nombre, str(datos))
        self.assertEqual(datos["cuerpo"], "Se registró una falta")

    def test_con_el_modulo_apagado_no_hay_avisos(self):
        Institucion.objects.filter(pk=self.a.pk).update(modulos=["asistencia"])
        self.lista("ausente")
        self.assertFalse(Aviso.todos.exists())
        self.assertEqual(self.client.get("/avisos/comunicar/").status_code, 404)

    def test_comunicado_y_vencimiento_sin_repetir(self):
        self.entrar("preceptor")
        self.client.post("/avisos/comunicar/", {"titulo": "Acto", "texto": "El viernes."})
        self.assertEqual(self.titulos("familia"), ["Nuevo comunicado"])
        self.assertEqual(self.titulos("docente"), [])
        self.datos_a["pago"].__class__.todos.filter(pk=self.datos_a["pago"].pk).delete()
        Institucion.objects.filter(pk=self.a.pk).update(recordar_cuotas=True)
        recordar(self.datos_a["cuota"].vence - timedelta(days=2))
        recordar(self.datos_a["cuota"].vence - timedelta(days=1))
        self.assertEqual(self.titulos("familia").count("Una cuota está por vencer"), 1)
        self.assertNotIn("Una cuota está por vencer", self.titulos("adolescente"))

    def test_solo_servicios_de_avisos_conocidos(self):
        self.entrar("familia")
        datos = {"endpoint": "https://example.com/x", "keys": {"p256dh": "a", "auth": "b"}}
        mal = self.client.post("/avisos/equipo/suscribir/", datos, content_type="application/json")
        self.assertEqual(mal.status_code, 400)
        datos["endpoint"] = "https://fcm.googleapis.com/fcm/send/abc"
        bien = self.client.post("/avisos/equipo/suscribir/", datos, content_type="application/json")
        self.assertEqual((bien.status_code, Suscripcion.objects.count()), (200, 1))
