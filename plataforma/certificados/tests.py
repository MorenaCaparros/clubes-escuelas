from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from instituciones.actual import activar
from instituciones.tests import Base
from notificaciones.models import Aviso
from personas.models import Persona

from . import servicios
from .models import Certificado, Documento, Tipo


class Certificados(Base):
    def setUp(self):
        super().setUp()
        with activar(self.a):
            Tipo.objects.all().filter(nombre__startswith="Tipo").update(activo=False)
            servicios.tipos_iniciales()
            Tipo.objects.bulk_create([Tipo(nombre=n, clase=c, sale_solo=s, texto=t)
                                      for n, c, s, t in servicios.INICIALES], ignore_conflicts=True)

    def tipo(self, clase):
        return Tipo.todos.get(institucion=self.a, clase=clase, activo=True)

    def pedir(self, clase, rol="familia", persona="menor"):
        self.entrar(rol)
        return self.client.post(f"/certificados/pedir/{self.datos_a[persona].pk}/",
                                {"tipo": self.tipo(clase).pk, "para": "el club"})

    def ultimo(self):
        return Certificado.todos.filter(institucion=self.a).exclude(tipo__clase="otro").first()

    def vencer_la_cuota(self):
        self.datos_a["cuota"].__class__.todos.filter(pk=self.datos_a["cuota"].pk).update(
            vence=timezone.localdate() - timedelta(days=1))
        self.datos_a["pago"].__class__.todos.filter(pk=self.datos_a["pago"].pk).update(estado="rechazado")

    def test_el_que_sale_solo_queda_listo_y_con_el_nombre(self):
        respuesta = self.pedir("inscripto")
        certificado = self.ultimo()
        self.assertRedirects(respuesta, f"/certificados/{certificado.pk}/")
        self.assertEqual(certificado.estado, "emitido")
        self.assertIn("Menor propia", certificado.texto)
        self.assertIn("Actividad propia", certificado.texto)
        self.assertContains(self.client.get(f"/certificados/{certificado.pk}/"), "sin firma")

    def test_deber_no_traba_ningun_otro_certificado(self):
        self.vencer_la_cuota()
        self.pedir("inscripto")
        self.assertEqual(self.ultimo().estado, "emitido")

    def test_libre_deuda_solo_sin_deuda(self):
        self.vencer_la_cuota()
        self.assertContains(self.pedir("libre_deuda"), "cuotas vencidas")
        self.assertIsNone(self.ultimo())

    def test_el_libre_deuda_no_lo_ve_un_adolescente(self):
        with activar(self.a):
            certificado = servicios.pedir(self.tipo("libre_deuda"), self.datos_a["menor"], None)
        self.entrar("adolescente")
        self.assertEqual(self.client.get(f"/certificados/{certificado.pk}/").status_code, 404)
        self.assertNotContains(self.client.get(f"/certificados/pedir/{self.datos_a['menor'].pk}/"), "Libre deuda")

    def test_el_que_se_revisa_espera_y_avisa_al_aprobar(self):
        Persona.todos.filter(pk=self.datos_a["menor"].pk).update(egreso=timezone.localdate())
        self.pedir("egreso")
        certificado = self.ultimo()
        self.assertEqual((certificado.estado, certificado.texto), ("pedido", ""))
        self.assertContains(self.pedir("egreso"), "ya está pedido")
        self.entrar("administracion")
        self.client.post(f"/certificados/{certificado.pk}/resolver/", {"decision": "aprobar"})
        certificado.refresh_from_db()
        self.assertEqual(certificado.estado, "emitido")
        self.assertTrue(Aviso.todos.filter(usuario=self.cuentas_a["familia"],
                                           titulo="Tu certificado está listo").exists())

    def test_egreso_solo_para_quien_egreso(self):
        self.assertContains(self.pedir("egreso"), "No figura como egresado")

    def test_el_docente_no_entra(self):
        self.entrar("docente")
        self.assertEqual(self.client.get("/certificados/").status_code, 403)

    def test_no_se_puede_retener_otro_certificado_por_deuda(self):
        # El texto del libre deuda es fijo y ninguna otra clase mira la deuda.
        self.entrar("direccion")
        self.client.post("/certificados/tipos/nuevo/", {"nombre": "Otro libre", "clase": "libre_deuda",
                                                        "texto": "alumno regular", "activo": "on"})
        self.assertEqual(Tipo.todos.get(nombre="Otro libre").texto, servicios.LIBRE_DEUDA)

    def test_documento_se_sube_y_lo_baja_la_familia_pero_no_otros(self):
        self.entrar("administracion")
        self.client.post(f"/documentos/nuevo/{self.datos_a['otro'].pk}/", {
            "titulo": "Analítico", "archivo": SimpleUploadedFile("a.pdf", b"%PDF-1")})
        documento = Documento.todos.get(titulo="Analítico")
        url = f"/documentos/{documento.pk}/"
        self.assertEqual(self.client.get(url).status_code, 200)
        for rol, codigo in (("familia", 404), ("preceptor", 403)):
            self.entrar(rol)
            self.assertEqual(self.client.get(url).status_code, codigo)
        self.entrar("familia")
        self.assertEqual(self.client.get(f"/documentos/{self.datos_a['documento'].pk}/").status_code, 200)
