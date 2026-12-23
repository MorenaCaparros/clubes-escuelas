from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone

from asistencia.models import Docencia
from cuentas.models import Usuario
from cuotas.models import Actividad, Inscripcion
from instituciones.actual import activar
from instituciones.models import Institucion, Membresia
from personas.models import Persona, Vinculo

from .models import Pendiente

CLAVE = "una-clave-larga-de-prueba"


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class Tareas(TestCase):
    def setUp(self):
        self.hoy = timezone.localdate()
        self.inst = Institucion.objects.create(nombre="Cole", tipo="escuela", modulos=["tareas", "cuotas", "asistencia"])
        self.cuentas = {}
        for rol in ("direccion", "docente", "familia", "otra"):
            u = Usuario.objects.create_user(rol, password=CLAVE)
            Membresia.objects.create(institucion=self.inst, usuario=u, rol="familia" if rol == "otra" else rol)
            self.cuentas[rol] = u
        with activar(self.inst):
            self.mate = Actividad.objects.create(nombre="Matemática 3", precio=1000)
            self.lengua = Actividad.objects.create(nombre="Lengua 3", precio=1000)
            tutor = Persona.objects.create(nombre="Mamá", apellido="X", usuario=self.cuentas["familia"], es_integrante=False)
            self.hijo = Persona.objects.create(nombre="Carlito", apellido="X")
            Vinculo.objects.create(tutor=tutor, a_cargo=self.hijo, relacion="Madre, padre o tutor")
            Inscripcion.objects.create(persona=self.hijo, actividad=self.mate)
            Docencia.objects.create(actividad=self.mate, membresia=Membresia.objects.get(usuario=self.cuentas["docente"]))

    def entrar(self, usuario):
        self.client.login(username=usuario, password=CLAVE)

    def cargar(self, actividad, dias, tipo="examen", titulo="Fracciones"):
        with activar(self.inst):
            return Pendiente.objects.create(actividad=actividad, tipo=tipo, titulo=titulo,
                                            fecha=self.hoy + timedelta(days=dias))

    def test_la_familia_ve_solo_lo_de_la_actividad_de_su_hijo(self):
        self.cargar(self.mate, 2)
        self.cargar(self.lengua, 2, titulo="Lectura")
        self.entrar("familia")
        r = self.client.get("/tareas/")
        self.assertContains(r, "Fracciones")
        self.assertContains(r, "Carlito")
        self.assertNotContains(r, "Lectura")

    def test_otra_familia_no_ve_nada(self):
        self.cargar(self.mate, 2)
        self.entrar("otra")
        self.assertNotContains(self.client.get("/tareas/"), "Fracciones")

    def test_el_inicio_muestra_solo_lo_cercano_segun_los_dias_de_la_institucion(self):
        self.cargar(self.mate, 2, titulo="Cercano")
        self.cargar(self.mate, 10, titulo="Lejano")
        self.entrar("familia")
        r = self.client.get("/")
        self.assertContains(r, "Cercano")
        self.assertNotContains(r, "Lejano")
        Institucion.objects.filter(pk=self.inst.pk).update(dias_pendientes=15)
        self.assertContains(self.client.get("/"), "Lejano")

    def test_lo_vencido_ya_no_aparece(self):
        self.cargar(self.mate, -1, titulo="Viejo")
        self.entrar("familia")
        self.assertNotContains(self.client.get("/tareas/"), "Viejo")

    def test_el_docente_solo_carga_en_sus_actividades(self):
        self.entrar("docente")
        datos = {"tipo": "tarea", "titulo": "Ejercicios", "fecha": (self.hoy + timedelta(days=1)).isoformat()}
        self.assertEqual(self.client.post("/tareas/nueva/", {**datos, "actividad": self.lengua.pk}).status_code, 200)
        self.assertFalse(Pendiente.todos.filter(institucion=self.inst).exists())
        self.assertRedirects(self.client.post("/tareas/nueva/", {**datos, "actividad": self.mate.pk}), "/tareas/")
        self.assertEqual(Pendiente.todos.get(institucion=self.inst).cargado_por, self.cuentas["docente"])

    def test_direccion_carga_en_cualquiera_y_no_en_el_pasado(self):
        self.entrar("direccion")
        datos = {"tipo": "examen", "titulo": "Oral", "actividad": self.lengua.pk}
        self.client.post("/tareas/nueva/", {**datos, "fecha": (self.hoy - timedelta(days=1)).isoformat()})
        self.assertFalse(Pendiente.todos.filter(institucion=self.inst).exists())
        self.client.post("/tareas/nueva/", {**datos, "fecha": self.hoy.isoformat()})
        self.assertTrue(Pendiente.todos.filter(institucion=self.inst).exists())

    def test_la_familia_no_puede_cargar_ni_quitar(self):
        cosa = self.cargar(self.mate, 2)
        self.entrar("familia")
        self.assertEqual(self.client.get("/tareas/nueva/").status_code, 403)
        self.assertEqual(self.client.post(f"/tareas/{cosa.pk}/quitar/").status_code, 403)

    def test_el_docente_no_quita_lo_de_otra_actividad(self):
        ajena = self.cargar(self.lengua, 2)
        self.entrar("docente")
        self.assertEqual(self.client.post(f"/tareas/{ajena.pk}/quitar/").status_code, 404)

    def test_apagado_no_existe(self):
        Institucion.objects.filter(pk=self.inst.pk).update(modulos=["cuotas"])
        self.entrar("familia")
        self.assertEqual(self.client.get("/tareas/").status_code, 404)

    def test_el_inicio_de_familia_tiene_botones_y_a_los_chicos(self):
        self.entrar("familia")
        r = self.client.get("/")
        self.assertContains(r, "Qué tengo que pagar")
        self.assertContains(r, "Tareas y exámenes")
        self.assertContains(r, "Carlito")
