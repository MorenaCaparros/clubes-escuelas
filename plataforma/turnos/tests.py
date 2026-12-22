from datetime import timedelta

from django.utils import timezone

from instituciones.actual import activar
from instituciones.tests import Base
from notificaciones.models import Aviso
from personas.models import Persona, Vinculo

from cuotas import servicios as cobro

from . import servicios
from .models import Incluidos, Lote, Reserva, ReglasTurnos, Turno


class Turnos(Base):
    def setUp(self):
        super().setUp()
        self.marco = activar(self.a)
        self.marco.__enter__()
        self.addCleanup(self.marco.__exit__, None, None, None)
        Turno.objects.all().delete()
        Lote.objects.all().delete()
        self.menor, self.otro = self.datos_a["menor"], self.datos_a["otro"]
        for persona in (self.menor, self.otro):
            servicios.acreditar(persona, 3, None, "prueba", f"p-{persona.pk}")

    def turno(self, horas=48, cupo=1):
        return Turno.objects.create(actividad=self.datos_a["actividad"], cupo=cupo,
                                    inicio=timezone.now() + timedelta(hours=horas))

    def reglas(self, **cambios):
        ReglasTurnos.objects.update(**cambios)

    def test_cancelar_a_tiempo_devuelve_y_tarde_no(self):
        lejos, cerca = self.turno(48), self.turno(1.5)
        a = servicios.reservar(lejos.pk, self.menor)
        b = servicios.reservar(cerca.pk, self.menor)
        self.assertEqual(servicios.saldo(self.menor), 1)
        self.assertTrue(servicios.cancelar_reserva(a.pk))
        self.assertFalse(servicios.cancelar_reserva(b.pk))
        self.assertEqual(servicios.saldo(self.menor), 2)

    def test_cierre_de_reserva_y_sin_creditos(self):
        with self.assertRaises(servicios.NoSePuede):
            servicios.reservar(self.turno(0.5).pk, self.menor)
        caro = self.turno(48)
        Turno.objects.filter(pk=caro.pk).update(creditos=4)
        with self.assertRaises(servicios.NoSePuede):
            servicios.reservar(caro.pk, self.menor)
        self.assertEqual((servicios.saldo(self.menor), Reserva.objects.count()), (3, 0))

    def test_no_usa_creditos_que_vencen_antes_del_turno(self):
        Lote.objects.filter(persona=self.menor).update(vence=timezone.localdate())
        with self.assertRaises(servicios.NoSePuede):
            servicios.reservar(self.turno(72).pk, self.menor)

    def test_espera_automatica(self):
        self.reglas(espera="automatica")
        turno = self.turno()
        primero = servicios.reservar(turno.pk, self.menor)
        espera = servicios.reservar(turno.pk, self.otro)
        self.assertEqual((espera.estado, servicios.saldo(self.otro)), ("espera", 3))
        servicios.cancelar_reserva(primero.pk)
        espera.refresh_from_db()
        self.assertEqual((espera.estado, servicios.saldo(self.otro)), ("reservada", 2))

    def test_espera_con_aviso_y_sin_lista(self):
        Vinculo.objects.create(tutor=self.datos_a["tutor"], a_cargo=self.otro, relacion="tutor")
        Aviso.objects.all().delete()
        turno = self.turno()
        primero = servicios.reservar(turno.pk, self.menor)
        espera = servicios.reservar(turno.pk, self.otro)
        servicios.cancelar_reserva(primero.pk)
        espera.refresh_from_db()
        self.assertEqual(espera.estado, "espera")
        self.assertTrue(Aviso.objects.filter(titulo="Se liberó un lugar").exists())
        self.assertEqual(servicios.reservar(turno.pk, self.otro).estado, "reservada")
        self.reglas(espera="")
        with self.assertRaises(servicios.NoSePuede):
            servicios.reservar(turno.pk, self.menor)

    def test_la_falta_segun_la_regla(self):
        turno = self.turno(48)
        reserva = servicios.reservar(turno.pk, self.menor)
        Turno.objects.filter(pk=turno.pk).update(inicio=timezone.now())
        servicios.marcar(reserva.pk, "falto")
        self.assertEqual(servicios.saldo(self.menor), 2)
        self.reglas(falta_pierde=False)
        servicios.marcar(reserva.pk, "falto")
        self.assertEqual(servicios.saldo(self.menor), 3)
        servicios.marcar(reserva.pk, "vino")  # estaba mal marcado
        self.assertEqual(servicios.saldo(self.menor), 2)

    def test_si_cancela_la_institucion_vuelve_todo(self):
        turno = self.turno(1.5)
        servicios.reservar(turno.pk, self.menor)
        servicios.cancelar_turno(turno.pk)
        self.assertEqual(servicios.saldo(self.menor), 3)

    def test_creditos_incluidos_en_la_cuota(self):
        cuota = self.datos_a["cuota"]
        self.datos_a["pago"].delete()
        cobro.anotar_pago(cuota.pk, timezone.localdate(), self.cuentas_a["administracion"])
        self.assertEqual(servicios.saldo(self.menor), 5)
        servicios.por_cuota(cuota, "al_pagar")  # no se entrega dos veces
        self.assertEqual(servicios.saldo(self.menor), 5)

    def test_acumular_respeta_el_tope(self):
        self.reglas(sin_usar="acumulan", tope=3, incluidos_cuando="al_generar")
        Incluidos.objects.update(cantidad=2)
        cobro.generar(timezone.localdate())
        siguiente = (timezone.localdate().replace(day=1) + timedelta(days=32))
        cobro.generar(siguiente)
        incluidos = sum(l.restante for l in Lote.objects.filter(clave__startswith="cuota-"))
        self.assertEqual(incluidos, 3)

    def test_compra_con_comprobante_y_adolescentes(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        from .models import Compra

        Compra.objects.all().delete()
        self.entrar("familia")
        self.client.post(f"/creditos/comprar/{self.menor.pk}/", {
            "paquete": self.datos_a["paquete"].pk, "archivo": SimpleUploadedFile("a.pdf", b"%PDF-1")})
        compra = Compra.todos.get(institucion=self.a)
        with activar(self.a):
            self.assertEqual(servicios.saldo(self.menor), 3)  # todavía no se aprobó
        self.assertEqual(self.client.post(f"/creditos/compras/{compra.pk}/", {"decision": "aprobar"}).status_code, 403)
        self.entrar("administracion")
        self.client.post(f"/creditos/compras/{compra.pk}/", {"decision": "aprobar"})
        with activar(self.a):
            self.assertEqual(servicios.saldo(self.menor), 7)
        turno = self.turno()
        self.entrar("adolescente")
        self.assertEqual(self.client.post(f"/turnos/{turno.pk}/reservar/", {"persona": self.menor.pk}).status_code, 404)
        self.assertEqual(self.client.get("/creditos/").status_code, 403)
