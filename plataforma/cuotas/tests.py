from datetime import date, timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from django.utils import timezone

from instituciones.actual import activar
from instituciones.models import Institucion
from instituciones.tests import Base
from personas.models import Vinculo

from . import reglas, servicios
from .models import Actividad, Cuota, Inscripcion, Pago, Reglas

PDF = b"%PDF-1.4 de prueba"


def cuota(**cambios):
    datos = {"base": 10000, "vence": date(2026, 3, 10), "anticipado_porcentaje": 10,
             "anticipado_hasta": date(2026, 3, 5), "descuento_hermanos": 2000, "combinar": "sumar",
             "mora_tipo": "", "mora_valor": 0}
    return Cuota(**{**datos, **cambios})


class Calculo(SimpleTestCase):
    def test_descuentos_que_se_suman_o_vale_el_mayor(self):
        self.assertEqual(reglas.importe(cuota(), date(2026, 3, 5)), 7000)
        self.assertEqual(reglas.importe(cuota(combinar="mayor"), date(2026, 3, 5)), 8000)
        self.assertEqual(reglas.importe(cuota(), date(2026, 3, 6)), 8000)

    def test_nunca_queda_en_negativo(self):
        self.assertEqual(reglas.importe(cuota(descuento_hermanos=9500), date(2026, 3, 1)), 0)

    def test_recargos(self):
        despues = date(2026, 3, 11)
        self.assertEqual(reglas.importe(cuota(mora_tipo="fijo", mora_valor=500), despues), 8500)
        self.assertEqual(reglas.importe(cuota(mora_tipo="unico", mora_valor=10), despues), 8800)
        mensual = cuota(mora_tipo="mensual", mora_valor=10)
        self.assertEqual(reglas.importe(mensual, date(2026, 3, 10)), 8000)
        self.assertEqual(reglas.importe(mensual, date(2026, 4, 9)), 8800)  # día 30
        self.assertEqual(reglas.importe(mensual, date(2026, 4, 10)), 9600)  # día 31

    def test_quienes_son_hermanos(self):
        vinculos = [("mama", 1), ("mama", 2), ("papa", 2), ("papa", 3), ("otra", 4)]
        totales = {1: 100, 2: 300, 3: 200, 4: 900}
        self.assertEqual(reglas.hermanos_con_descuento(vinculos, totales, "otros"), {1, 3})
        self.assertEqual(reglas.hermanos_con_descuento(vinculos, totales, "todos"), {1, 2, 3})
        self.assertEqual(reglas.hermanos_con_descuento(vinculos, totales, ""), set())


class Cobro(Base):
    def setUp(self):
        super().setUp()
        self.hoy = timezone.localdate()
        self.mes = self.hoy.replace(day=1)
        self.cuota = self.datos_a["cuota"]
        Pago.todos.filter(pk=self.datos_a["pago"].pk).delete()

    def subir(self, nombre="c.pdf", contenido=PDF):
        self.entrar("familia")
        return self.client.post(f"/cuotas/{self.cuota.pk}/comprobante/",
                                {"archivo": SimpleUploadedFile(nombre, contenido)}, follow=True)

    def estado(self):
        with activar(self.a):
            return servicios.cuotas_con_datos().get(pk=self.cuota.pk).estado()

    def resolver(self, decision, motivo=""):
        pago = Pago.todos.get(cuota=self.cuota, estado="revision")
        self.entrar("administracion")
        self.client.post(f"/comprobantes/{pago.pk}/", {"decision": decision, "motivo": motivo})
        pago.refresh_from_db()
        return pago

    def test_comprobante_en_revision_hasta_que_lo_resuelve_una_persona(self):
        self.subir()
        self.assertEqual(self.estado(), "revision")
        self.assertContains(self.subir(), "Ya hay un comprobante en revisión")
        self.assertEqual(self.resolver("rechazar").estado, "revision")  # sin motivo no se rechaza
        self.assertEqual(self.resolver("rechazar", "ilegible").estado, "rechazado")
        self.assertEqual(self.estado(), "pendiente")
        self.subir()
        with activar(self.a):
            self.assertTrue(Pago.objects.get(estado="revision").repetido())
        self.assertEqual(self.resolver("aprobar").estado, "aprobado")
        self.assertEqual(self.estado(), "pagada")

    def test_no_entra_un_archivo_disfrazado(self):
        for nombre, contenido in (("a.pdf", b"<html>"), ("a.html", b"%PDF-"), ("a.exe", b"MZ")):
            self.subir(nombre, contenido)
        self.assertEqual(self.estado(), "pendiente")

    def test_quien_puede_ver_el_archivo(self):
        self.subir()
        url = f"/comprobantes/{Pago.todos.get(cuota=self.cuota).pk}/archivo/"
        for rol, codigo in (("familia", 200), ("administracion", 200), ("docente", 403), ("adolescente", 403)):
            self.entrar(rol)
            self.assertEqual(self.client.get(url).status_code, codigo, rol)
        Vinculo.todos.filter(pk=self.datos_a["vinculo"].pk).update(puede_pagar=False)
        self.entrar("familia")
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)

    def test_la_familia_no_aprueba_ni_anota_pagos(self):
        self.subir()
        pago = Pago.todos.get(cuota=self.cuota)
        self.assertEqual(self.client.post(f"/comprobantes/{pago.pk}/", {"decision": "aprobar"}).status_code, 403)
        self.assertEqual(self.client.post(f"/cuotas/{self.cuota.pk}/pago/", {"fecha": self.hoy}).status_code, 403)
        self.assertEqual(self.estado(), "revision")

    def test_pago_en_secretaria_sin_modulo_de_comprobantes(self):
        Institucion.objects.filter(pk=self.a.pk).update(modulos=["cuotas"])
        self.assertEqual(self.subir().status_code, 404)
        self.entrar("administracion")
        self.client.post(f"/cuotas/{self.cuota.pk}/pago/", {"fecha": self.hoy.isoformat()})
        self.assertEqual(self.estado(), "pagada")

    def test_generar_aplica_las_reglas_y_no_duplica(self):
        with activar(self.a):
            Reglas.objects.update(hermanos="otros", hermanos_porcentaje=50)
            Cuota.objects.all().delete()
            Vinculo.objects.create(tutor=self.datos_a["tutor"], a_cargo=self.datos_a["otro"], relacion="tutor")
            caro = Actividad.objects.create(nombre="Natacion", precio=3000)
            Inscripcion.objects.create(persona=self.datos_a["otro"], actividad=caro)
            self.assertEqual(servicios.generar(self.mes), 2)
            self.assertEqual(servicios.generar(self.mes), 0)
            descuentos = {c.base: c.descuento_hermanos for c in Cuota.objects.all()}
        self.assertEqual(descuentos, {3000: 0, 1000: 500})

    def test_una_baja_anterior_no_genera_cuota(self):
        antes = self.mes - timedelta(days=1)
        with activar(self.a):
            Cuota.objects.all().delete()
            Inscripcion.objects.update(desde=antes, hasta=antes)
            self.assertEqual(servicios.generar(self.mes), 0)

    def test_cambiar_el_precio_avisa_y_no_toca_lo_generado(self):
        url = f"/actividades/{self.datos_a['actividad'].pk}/"
        datos = {"nombre": "Actividad propia", "precio": 1500, "activa": "on"}
        self.entrar("direccion")
        self.assertContains(self.client.post(url, datos), "Cuotas ya generadas que no cambian: 1")
        self.assertEqual(Actividad.todos.get(pk=self.datos_a["actividad"].pk).precio, 1000)
        self.assertEqual(self.client.post(url, {**datos, "confirmo": "on"}).status_code, 302)
        self.assertEqual(Cuota.todos.get(pk=self.cuota.pk).base, 1000)
        self.entrar("familia")
        self.assertContains(self.client.get("/cuotas/"), "Cambió el precio")
