from django.test import TestCase, override_settings

from instituciones.models import Institucion, Membresia

from . import segundo_paso
from .models import Usuario

CLAVE = "una-clave-larga-de-prueba"
HASH = override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])


def cuenta(rol, nombre="ana"):
    inst = Institucion.objects.create(nombre="Club", tipo="club")
    usuario = Usuario.objects.create_user(nombre, password=CLAVE)
    Membresia.objects.create(institucion=inst, usuario=usuario, rol=rol)
    return usuario


def con_segundo_paso(usuario):
    secreto = segundo_paso.nuevo_secreto()
    codigos = segundo_paso.activar(usuario, secreto, 0)
    return secreto, codigos


ENCENDIDO = override_settings(SEGUNDO_PASO_DISPONIBLE=True)


@HASH
@ENCENDIDO
class SegundoPaso(TestCase):
    def test_codigo_de_la_aplicacion_entra_una_sola_vez(self):
        usuario = cuenta("familia")
        secreto, _ = con_segundo_paso(usuario)
        paso = segundo_paso.paso_actual()
        bueno = segundo_paso.codigo(secreto, paso)
        self.assertEqual(segundo_paso.usar(usuario.pk, bueno), "aplicacion")
        self.assertIsNone(segundo_paso.usar(usuario.pk, bueno))

    def test_codigo_de_recuperacion_sirve_una_vez(self):
        usuario = cuenta("familia")
        _, codigos = con_segundo_paso(usuario)
        self.assertEqual(segundo_paso.usar(usuario.pk, codigos[0]), "recuperacion")
        self.assertIsNone(segundo_paso.usar(usuario.pk, codigos[0]))

    def test_la_clave_sola_no_abre_sesion(self):
        usuario = cuenta("direccion")
        con_segundo_paso(usuario)
        r = self.client.post("/ingresar/", {"username": "ana", "password": CLAVE})
        self.assertRedirects(r, "/ingresar/codigo/", fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_con_clave_y_codigo_entra(self):
        usuario = cuenta("direccion")
        secreto, _ = con_segundo_paso(usuario)
        self.client.post("/ingresar/", {"username": "ana", "password": CLAVE})
        mal = self.client.post("/ingresar/codigo/", {"codigo": "000000"})
        self.assertContains(mal, "no sirve")
        self.assertNotIn("_auth_user_id", self.client.session)
        bueno = segundo_paso.codigo(secreto, segundo_paso.paso_actual())
        self.client.post("/ingresar/codigo/", {"codigo": bueno})
        self.assertEqual(int(self.client.session["_auth_user_id"]), usuario.pk)

    def test_sin_haber_puesto_la_clave_no_hay_pantalla_de_codigo(self):
        r = self.client.get("/ingresar/codigo/")
        self.assertRedirects(r, "/ingresar/", fetch_redirect_response=False)

    def test_los_codigos_equivocados_cuentan_para_el_freno(self):
        usuario = cuenta("direccion")
        con_segundo_paso(usuario)
        self.client.post("/ingresar/", {"username": "ana", "password": CLAVE})
        for _ in range(6):
            self.client.post("/ingresar/codigo/", {"codigo": "000000"})
        r = self.client.post("/ingresar/codigo/", {"codigo": "000000"})
        self.assertContains(r, "Demasiados intentos")


@HASH
@ENCENDIDO
class Obligatorio(TestCase):
    def test_direccion_sin_segundo_paso_solo_ve_seguridad(self):
        cuenta("direccion")
        self.client.login(username="ana", password=CLAVE)
        self.assertRedirects(self.client.get("/personas/"), "/seguridad/", fetch_redirect_response=False)
        self.assertEqual(self.client.get("/seguridad/").status_code, 200)

    def test_familia_no_lo_necesita(self):
        cuenta("familia")
        self.client.login(username="ana", password=CLAVE)
        self.assertNotEqual(self.client.get("/seguridad/").status_code, 302)
        self.assertNotIn("/seguridad/", self.client.get("/").get("Location", ""))

    def test_activarlo_desde_la_pantalla(self):
        cuenta("direccion")
        self.client.login(username="ana", password=CLAVE)
        self.client.post("/seguridad/", {"accion": "empezar", "clave": CLAVE})
        secreto = self.client.session["segundo_paso_nuevo"]
        r = self.client.post("/seguridad/", {
            "accion": "confirmar", "codigo": segundo_paso.codigo(secreto, segundo_paso.paso_actual())})
        self.assertContains(r, "No se vuelven a mostrar")
        self.assertTrue(Usuario.objects.get(username="ana").segundo_activo)
        # La sesión sigue abierta y ya no la mandan a activarlo.
        self.assertNotEqual(self.client.get("/personas/").status_code, 302)

    def test_quien_lo_necesita_no_puede_apagarlo(self):
        usuario = cuenta("direccion")
        con_segundo_paso(usuario)
        self.client.force_login(usuario)
        self.client.post("/seguridad/", {"accion": "quitar", "clave": CLAVE})
        self.assertTrue(Usuario.objects.get(pk=usuario.pk).segundo_activo)

    def test_una_familia_puede_apagarlo(self):
        usuario = cuenta("familia")
        con_segundo_paso(usuario)
        self.client.force_login(usuario)
        self.client.post("/seguridad/", {"accion": "quitar", "clave": CLAVE})
        self.assertFalse(Usuario.objects.get(pk=usuario.pk).segundo_activo)


@HASH
class Apagado(TestCase):
    """Por defecto la verificación en dos pasos no se ofrece ni se exige."""

    def test_direccion_entra_sin_activarla_y_no_hay_pantalla_ni_boton(self):
        cuenta("direccion")
        self.client.login(username="ana", password=CLAVE)
        self.assertEqual(self.client.get("/seguridad/").status_code, 404)
        self.assertNotContains(self.client.get("/"), "Seguridad</a>")

    def test_quien_ya_la_tenia_sigue_protegido_y_puede_administrarla(self):
        usuario = cuenta("familia")
        con_segundo_paso(usuario)
        r = self.client.post("/ingresar/", {"username": "ana", "password": CLAVE})
        self.assertRedirects(r, "/ingresar/codigo/", fetch_redirect_response=False)
