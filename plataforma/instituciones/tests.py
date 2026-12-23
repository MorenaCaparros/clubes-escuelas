import tempfile
from datetime import date, timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from django.urls import URLResolver, get_resolver

from asistencia.models import AvisoDeFalta, Docencia, Marca, Toma
from certificados.models import Certificado, Documento, Tipo
from cuentas.models import Usuario
from cuotas.models import Actividad, CambioDePrecio, Cuota, Inscripcion, Pago, Promocion, Reglas
from entrevistas.models import Entrevista, Horario, ReglasEntrevistas
from notificaciones.models import Aviso, Comunicado
from personas.models import Persona, Vinculo
from tareas.models import Pendiente
from turnos.models import Compra, Incluidos, Lote, Paquete, Reserva, ReglasTurnos, Turno, Uso

from .actual import SinInstitucion, activar
from .middleware import CLAVE_SESION
from .models import Institucion, Invitacion, Membresia, Sede
from .modulos import con_dependencias

MARCA = "secretob"
CLAVE = "una-clave-larga-de-prueba"


def armar(nombre, sufijo):
    inst = Institucion.objects.create(
        nombre=nombre, tipo="club", modulos=["cuotas", "comprobantes", "asistencia", "avisos", "turnos",
                                           "certificados", "entrevistas", "tareas"])
    cuentas = {}
    for rol in ("direccion", "administracion", "preceptor", "docente", "familia", "adolescente"):
        cuentas[rol] = Usuario.objects.create_user(f"{rol}-{sufijo}", password=CLAVE)
        Membresia.objects.create(institucion=inst, usuario=cuentas[rol], rol=rol)
    with activar(inst):
        datos = {"sede": Sede.objects.create(nombre=f"Sede {sufijo}")}
        datos["tutor"] = Persona.objects.create(nombre=f"Tutor {sufijo}", apellido=sufijo,
                                                usuario=cuentas["familia"])
        datos["menor"] = Persona.objects.create(nombre=f"Menor {sufijo}", apellido=sufijo,
                                                usuario=cuentas["adolescente"],
                                                nacimiento=date(date.today().year - 15, 1, 1))
        datos["otro"] = Persona.objects.create(nombre=f"Otro {sufijo}", apellido=sufijo)
        datos["vinculo"] = Vinculo.objects.create(tutor=datos["tutor"], a_cargo=datos["menor"],
                                                  relacion="tutor")
        datos["actividad"] = Actividad.objects.create(nombre=f"Actividad {sufijo}", precio=1000)
        datos["inscripcion"] = Inscripcion.objects.create(persona=datos["menor"], actividad=datos["actividad"])
        datos["cuota"] = Cuota.objects.create(inscripcion=datos["inscripcion"], base=1000,
                                              periodo=date.today().replace(day=1),
                                              vence=date.today() + timedelta(days=5))
        datos["pago"] = Pago.objects.create(
            cuota=datos["cuota"], importe=1000, fecha=date.today(),
            archivo=SimpleUploadedFile("a.pdf", f"%PDF-{sufijo}".encode()))
        Reglas.objects.create(datos_de_pago=f"alias {sufijo}")
        datos["promocion"] = Promocion.objects.create(nombre=f"Promo {sufijo}", porcentaje=10, codigo=f"COD{sufijo}".upper())
        docente = Membresia.objects.get(institucion=inst, rol="docente")
        Docencia.objects.create(actividad=datos["actividad"], membresia=docente)
        toma = Toma.objects.create(actividad=datos["actividad"], fecha=date.today() - timedelta(days=1),
                                   momento=f"Momento {sufijo}")
        Marca.objects.create(toma=toma, persona=datos["menor"], estado="ausente")
        datos["falta"] = AvisoDeFalta.objects.create(
            persona=datos["menor"], desde=date.today(), hasta=date.today(), motivo=f"Motivo {sufijo}",
            adjunto=SimpleUploadedFile("c.pdf", f"%PDF-{sufijo}".encode()))
        Aviso.objects.create(usuario=cuentas["familia"], titulo="t", texto=f"Aviso {sufijo}")
        Comunicado.objects.create(titulo=f"Comunicado {sufijo}", texto="x")
        datos["turno"] = Turno.objects.create(actividad=datos["actividad"], cupo=5,
                                              inicio=timezone.now() + timedelta(days=2))
        datos["reserva"] = Reserva.objects.create(turno=datos["turno"], persona=datos["menor"], estado="espera")
        datos["paquete"] = Paquete.objects.create(nombre=f"Paquete {sufijo}", creditos=4, precio=100)
        datos["compra"] = Compra.objects.create(
            persona=datos["menor"], nombre=f"Paquete {sufijo}", creditos=4, importe=100,
            archivo=SimpleUploadedFile("p.pdf", f"%PDF-{sufijo}".encode()))
        Incluidos.objects.create(actividad=datos["actividad"], cantidad=2)
        ReglasTurnos.objects.create()
        datos["tipo"] = Tipo.objects.create(nombre=f"Tipo {sufijo}", clase="otro", texto=f"Texto {sufijo}")
        datos["certificado"] = Certificado.objects.create(tipo=datos["tipo"], persona=datos["menor"],
                                                          para=f"Para {sufijo}")
        datos["documento"] = Documento.objects.create(
            persona=datos["menor"], titulo=f"Titulo {sufijo}",
            archivo=SimpleUploadedFile("t.pdf", f"%PDF-{sufijo}".encode()))
        ReglasEntrevistas.objects.create(grabacion=True)
        direccion = Membresia.objects.get(institucion=inst, rol="direccion")
        datos["pendiente"] = Pendiente.objects.create(actividad=datos["actividad"], titulo=f"Examen {sufijo}", fecha=date.today())
        datos["horario"] = Horario.objects.create(membresia=direccion, con_quien=f"Con {sufijo}",
                                                  inicio=timezone.now() + timedelta(days=3))
        datos["entrevista"] = Entrevista.objects.create(
            horario=datos["horario"], persona=datos["menor"], familia=cuentas["familia"],
            motivo=f"Tema {sufijo}", transcripcion=f"Texto {sufijo}", estado_transcripcion="lista",
            audio=SimpleUploadedFile("e.webm", f"audio {sufijo}".encode()))
    return inst, cuentas, datos


def rutas():
    def recorrer(patrones, prefijo):
        for p in patrones:
            if isinstance(p, URLResolver):
                yield from recorrer(p.url_patterns, prefijo + str(p.pattern))
            else:
                yield prefijo + str(p.pattern), p.name

    return list(recorrer(get_resolver().url_patterns, ""))


class Base(TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        ajuste = override_settings(MEDIA_ROOT=carpeta.name,
                                   PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
                                   TRANSCRIBIR_AL_SUBIR=False, DOBLE_FACTOR_OBLIGATORIO=False)
        ajuste.enable()
        self.addCleanup(ajuste.disable)
        self.a, self.cuentas_a, self.datos_a = armar("Institucion A", "propia")
        self.b, self.cuentas_b, self.datos_b = armar("Institucion " + MARCA, MARCA)

    def entrar(self, rol):
        self.client.force_login(self.cuentas_a[rol])


class Aislamiento(Base):
    def test_sin_institucion_activa_no_se_puede_leer(self):
        with self.assertRaises(SinInstitucion):
            list(Persona.objects.all())

    def test_no_se_guarda_en_otra_institucion(self):
        with activar(self.a), self.assertRaises(ValueError):
            self.datos_b["sede"].save()

    def foto(self):
        return [list(m.todos.filter(institucion=self.b).values()) for m in (
            Sede, Persona, Vinculo, Actividad, CambioDePrecio, Inscripcion, Cuota, Pago, Reglas, Promocion,
            Docencia, Toma, Marca, AvisoDeFalta, Aviso, Comunicado,
            Turno, Reserva, Paquete, Compra, Lote, Uso, Incluidos, ReglasTurnos,
            Pendiente, Tipo, Certificado, Documento, Horario, Entrevista, ReglasEntrevistas)] + [
            list(Membresia.objects.filter(institucion=self.b).values()),
            list(Institucion.objects.filter(pk=self.b.pk).values()),
            Invitacion.objects.filter(institucion=self.b).count(),
        ]

    def parametros(self, inst, d):
        return {
            "certificado": d["certificado"].pk, "certificado_resolver": d["certificado"].pk,
            "certificado_pedir": d["menor"].pk, "tipo_editar": d["tipo"].pk, "documento_nuevo": d["menor"].pk,
            "documento_archivo": d["documento"].pk, "documento_borrar": d["documento"].pk,
            "tarea_quitar": d["pendiente"].pk, "horario_quitar": d["horario"].pk, "entrevista_pedir": d["horario"].pk,
            "entrevista": d["entrevista"].pk, "entrevista_cancelar": d["entrevista"].pk,
            "entrevista_permiso": d["entrevista"].pk, "entrevista_grabacion": d["entrevista"].pk,
            "grabacion_borrar": d["entrevista"].pk, "entrevista_audio": d["entrevista"].pk,
            "entrevista_texto": d["entrevista"].pk,
            "toma": d["actividad"].pk, "avisar_falta": d["menor"].pk, "falta_resolver": d["falta"].pk,
            "falta_adjunto": d["falta"].pk, "docentes": d["actividad"].pk,
            "turno": d["turno"].pk, "reservar": d["turno"].pk, "turno_cancelar": d["turno"].pk,
            "reserva_cancelar": d["reserva"].pk, "reserva_marcar": d["reserva"].pk,
            "incluidos": d["actividad"].pk, "paquete_editar": d["paquete"].pk, "comprar": d["menor"].pk,
            "vender": d["menor"].pk, "compra_resolver": d["compra"].pk, "compra_archivo": d["compra"].pk,
            "elegir": inst.pk, "modulo": "cuotas", "sede_editar": d["sede"].pk,
            "cuenta_baja": Membresia.objects.filter(institucion=inst).first().pk,
            "invitacion": "codigo-inventado", "persona": d["menor"].pk,
            "persona_editar": d["menor"].pk, "vincular": d["menor"].pk,
            "desvincular": d["vinculo"].pk, "actividad_editar": d["actividad"].pk,
            "inscribir": d["menor"].pk, "inscripcion_baja": d["inscripcion"].pk,
            "cuota": d["cuota"].pk, "cuota_comprobante": d["cuota"].pk,
            "cuota_pago": d["cuota"].pk, "cuota_anular": d["cuota"].pk,
            "pago_resolver": d["pago"].pk, "pago_archivo": d["pago"].pk,
            "promocion_editar": d["promocion"].pk, "cuota_codigo": d["cuota"].pk,
            "entrevista_citar": d["horario"].pk,
        }

    def test_las_pantallas_propias_no_ofrecen_nada_de_otra(self):
        # Listas desplegables y demás: se abren las pantallas de A con sus propios números.
        propios = self.parametros(self.a, self.datos_a)
        for rol in self.cuentas_a:
            for ruta, nombre in rutas():
                if "<" not in ruta or nombre in ("elegir", "invitacion", "cuenta_baja"):
                    continue
                inicio, resto = ruta.split("<", 1)
                self.entrar(rol)
                respuesta = self.client.get(f"/{inicio}{propios[nombre]}{resto.split('>', 1)[1]}")
                if not respuesta.streaming:
                    self.assertNotIn(MARCA, respuesta.content.decode(), f"{rol} {nombre}")

    def test_ninguna_ruta_muestra_ni_cambia_nada_de_otra(self):
        de_b = self.parametros(self.b, self.datos_b)
        antes = self.foto()
        envio = {"persona": self.datos_b["otro"].pk, "rol": "familia", "tutor": self.datos_b["tutor"].pk,
                 "nombre": "x", "apellido": "x", "relacion": "x", "tipo": "club",
                 "actividad": self.datos_b["actividad"].pk, "desde": date.today().isoformat(), "precio": 5,
                 "mes": date.today().replace(day=1).isoformat(), "decision": "aprobar",
                 "fecha": date.today().isoformat(), "dia_vencimiento": 10, "anticipado_dia": 5,
                 "anticipado_porcentaje": 0, "hermanos_porcentaje": 0, "mora_valor": 0, "combinar": "sumar",
                 "paquete": self.datos_b["paquete"].pk, "asistencia": "vino", "cantidad": 1, "cupo": 1,
                 "transcripcion": "x", "motivo": "x"}
        for rol in self.cuentas_a:
            for ruta, nombre in rutas():
                if nombre == "salir":
                    continue
                con_parametro = "<" in ruta and nombre not in ("modulo", "invitacion")
                if "<" in ruta:
                    # Una ruta nueva con parámetros tiene que sumarse a `de_b`.
                    self.assertIn(nombre, de_b, f"Falta probar la ruta {ruta}")
                    inicio, resto = ruta.split("<", 1)
                    ruta = f"{inicio}{de_b[nombre]}{resto.split('>', 1)[1]}"
                for metodo in ("get", "post"):
                    self.entrar(rol)
                    respuesta = getattr(self.client, metodo)("/" + ruta, envio if metodo == "post" else None)
                    detalle = f"{rol} {metodo} /{ruta}"
                    self.assertLess(respuesta.status_code, 500, detalle)
                    self.assertNotIn(MARCA, respuesta.content.decode(), detalle)
                    if con_parametro:
                        self.assertIn(respuesta.status_code, (302, 403, 404, 405), detalle)
        self.assertEqual(antes, self.foto())

    def test_elegir_otra_institucion_a_mano_no_sirve(self):
        self.entrar("direccion")
        sesion = self.client.session
        sesion[CLAVE_SESION] = self.b.pk
        sesion.save()
        self.assertNotIn(MARCA, self.client.get("/personas/").content.decode())


class Permisos(Base):
    def ver(self, persona):
        return self.client.get(f"/personas/{self.datos_a[persona].pk}/").status_code

    def test_la_familia_ve_solo_lo_suyo(self):
        self.entrar("familia")
        self.assertEqual((self.ver("tutor"), self.ver("menor"), self.ver("otro")), (200, 200, 404))
        self.assertEqual(self.client.get("/personas/").status_code, 403)

    def test_el_adolescente_ve_solo_su_ficha(self):
        self.entrar("adolescente")
        self.assertEqual((self.ver("menor"), self.ver("tutor")), (200, 404))

    def test_el_docente_todavia_no_ve_fichas(self):
        self.entrar("docente")
        self.assertEqual(self.ver("otro"), 404)

    def test_administracion_no_puede_crear_direccion(self):
        self.entrar("administracion")
        self.assertEqual(self.client.post("/invitar/", {"rol": "direccion"}).status_code, 400)
        self.assertFalse(Invitacion.objects.exists())

    def test_una_cuenta_dada_de_baja_no_entra(self):
        Membresia.objects.filter(usuario=self.cuentas_a["familia"]).update(activa=False)
        self.entrar("familia")
        self.assertEqual(self.client.get("/").status_code, 403)


class Invitaciones(Base):
    def invitar(self, rol, persona=None):
        self.entrar("direccion")
        datos = {"rol": rol}
        if persona:
            datos["persona"] = self.datos_a[persona].pk
        respuesta = self.client.post("/invitar/", datos)
        self.client.logout()
        return respuesta

    def test_crea_la_cuenta_y_sirve_una_sola_vez(self):
        self.invitar("familia", "otro")
        url = f"/invitacion/{Invitacion.objects.get().codigo}/"
        datos = {"username": "nueva", "password1": CLAVE, "password2": CLAVE}
        self.assertEqual(self.client.post(url, datos).status_code, 302)
        usuario = Usuario.objects.get(username="nueva")
        self.assertEqual(Persona.todos.get(pk=self.datos_a["otro"].pk).usuario, usuario)
        self.client.logout()
        self.assertEqual(self.client.post(url, {**datos, "username": "otra"}).status_code, 410)

    def test_adolescentes_solo_si_la_institucion_lo_permite(self):
        Persona.todos.filter(pk=self.datos_a["menor"].pk).update(usuario=None)
        self.assertEqual(self.invitar("adolescente", "menor").status_code, 400)
        Institucion.objects.filter(pk=self.a.pk).update(acceso_adolescentes=True)
        self.assertEqual(self.invitar("adolescente", "menor").status_code, 200)

    def test_a_un_menor_no_se_lo_invita_como_adulto(self):
        Persona.todos.filter(pk=self.datos_a["menor"].pk).update(usuario=None)
        self.assertEqual(self.invitar("familia", "menor").status_code, 400)


class Configuracion(Base):
    def guardar(self, **cambios):
        self.entrar("direccion")
        datos = {"nombre": "Institucion A", "tipo": "club", "color": "#14603f", "edad_minima": 13,
                 "palabra_integrante": "socio", "palabra_integrantes": "socios", "elegidos": [],
                 "dias_comprobantes": 90, "dias_certificados": 90, "dias_recordatorio": 3, "dias_pendientes": 3}
        return self.client.post("/configuracion/", {**datos, **cambios})

    def test_apagar_un_modulo_lo_saca_del_menu_y_lo_cierra(self):
        self.guardar(elegidos=["comprobantes"])
        self.a.refresh_from_db()
        self.assertEqual(self.a.modulos, ["cuotas", "comprobantes"])
        self.assertContains(self.client.get("/"), "/modulo/cuotas/")
        self.guardar(elegidos=[])
        self.assertNotContains(self.client.get("/"), "/modulo/cuotas/")
        self.assertEqual(self.client.get("/modulo/cuotas/").status_code, 404)

    def test_no_acepta_un_color_ilegible(self):
        self.assertContains(self.guardar(color="#ffee00"), "muy claro")

    def test_dependencias(self):
        self.assertEqual(con_dependencias(["comprobantes"]), ["cuotas", "comprobantes"])


class Ingreso(Base):
    def test_se_frena_despues_de_varios_errores(self):
        usuario = self.cuentas_a["familia"].username
        for _ in range(5):
            self.client.post("/ingresar/", {"username": usuario, "password": "mal"})
        self.client.post("/ingresar/", {"username": usuario, "password": CLAVE})
        self.assertNotIn("_auth_user_id", self.client.session)
