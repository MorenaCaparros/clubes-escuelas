"""Dos instituciones con datos inventados, para probar. Las claves quedan en acceso-local.txt."""

import os
import secrets
from datetime import date, timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from asistencia.models import Docencia
from certificados.servicios import tipos_iniciales
from cuentas.models import Usuario
from cuotas.models import Actividad, Inscripcion, Reglas
from cuotas.servicios import generar
from entrevistas.models import Horario, ReglasEntrevistas
from instituciones.actual import activar, actual_id
from instituciones.models import Institucion, Membresia, Sede
from instituciones.modulos import con_dependencias
from personas.models import Persona, Vinculo
from turnos.models import Paquete, ReglasTurnos, Turno
from turnos.servicios import vender_en_secretaria


EJEMPLOS = {
    "Colegio de ejemplo": [("Jornada simple", "Turno mañana, de 8 a 12.", 90000),
                           ("Taller de robótica", "Martes de 14 a 16.", 18000)],
    "Club de ejemplo": [("Natación inicial", "Dos veces por semana en la pileta cubierta.", 32000),
                        ("Fútbol infantil", "Lunes y miércoles. Incluye pechera.", 25000)],
}


def cargar_cuotas():
    """Actividades, un segundo hijo, reglas y las cuotas del mes. No hace nada si ya hay actividades."""
    inst = Institucion.objects.get(pk=actual_id())
    tutor = Persona.objects.filter(apellido="De Ejemplo", nombre="Tutor").first()
    primero = Persona.objects.filter(apellido="De Ejemplo", nombre="Menor").first()
    if Actividad.objects.exists() or not tutor or not primero:
        return
    segundo = Persona.objects.create(nombre="Otro menor", apellido="De Ejemplo", sede=primero.sede,
                                     nacimiento=date(date.today().year - 7, 5, 1))
    Vinculo.objects.create(tutor=tutor, a_cargo=segundo, relacion="Madre, padre o tutor")
    if not Reglas.objects.exists():
        Reglas.objects.create(hermanos="otros", hermanos_porcentaje=20, anticipado_porcentaje=5,
                              mora_tipo="unico", mora_valor=10,
                              datos_de_pago="Alias: EJEMPLO.NO.TRANSFERIR (dato inventado)")
    for persona, (nombre, descripcion, precio) in zip((primero, segundo), EJEMPLOS[inst.nombre]):
        actividad = Actividad.objects.create(nombre=nombre, descripcion=descripcion, precio=precio)
        Inscripcion.objects.create(persona=persona, actividad=actividad, desde=date.today().replace(day=1))
    generar(date.today())


def cargar_equipo(inst):
    """Preceptor y docente de ejemplo (misma clave que dirección) y módulos nuevos prendidos."""
    inst.refresh_from_db()
    inst.modulos = con_dependencias([*inst.modulos, "asistencia", "avisos", "asistente"])
    inst.save(update_fields=["modulos"])
    clave = Usuario.objects.get(username="direccion").password  # ya cifrada
    for rol in ("preceptor", "docente"):
        usuario, _ = Usuario.objects.get_or_create(username=rol, defaults={"password": clave})
        membresia, _ = Membresia.objects.get_or_create(institucion=inst, usuario=usuario, defaults={"rol": rol})
    actividad = Actividad.objects.first()
    if actividad and membresia.rol == "docente":
        Docencia.objects.get_or_create(actividad=actividad, membresia=membresia)


def cargar_turnos(inst):
    """Paquetes, turnos de las próximas semanas y créditos para probar."""
    inst.refresh_from_db()
    inst.modulos = con_dependencias([*inst.modulos, "turnos"])
    inst.save(update_fields=["modulos"])
    if Paquete.objects.exists():
        return
    ReglasTurnos.objects.get_or_create()
    paquete = Paquete.objects.create(nombre="Pack de 4", creditos=4, precio=12000, dias=45)
    actividad = Actividad.objects.first()
    if not actividad:
        return
    manana = timezone.localtime().replace(hour=17, minute=0, second=0, microsecond=0) + timedelta(days=1)
    for dias in (0, 2, 7, 9):
        Turno.objects.create(actividad=actividad, inicio=manana + timedelta(days=dias), cupo=8)
    persona = Persona.objects.filter(es_integrante=True).first()
    if persona:
        vender_en_secretaria(persona, paquete, Usuario.objects.get(username="direccion"))


def cargar_tramites(inst):
    """Certificados de arranque y horarios de entrevistas."""
    inst.refresh_from_db()
    inst.modulos = con_dependencias([*inst.modulos, "certificados", "entrevistas"])
    inst.save(update_fields=["modulos"])
    tipos_iniciales()
    if Horario.objects.exists():
        return
    ReglasEntrevistas.objects.get_or_create(defaults={"grabacion": True})
    manana = timezone.localtime().replace(hour=10, minute=0, second=0, microsecond=0) + timedelta(days=1)
    for usuario, nombre in (("direccion", "Dirección"), ("docente", "Profe de ejemplo")):
        membresia = Membresia.objects.filter(institucion=inst, usuario__username=usuario).first()
        if membresia:
            for dias in (0, 7):
                Horario.objects.create(membresia=membresia, con_quien=nombre, lugar="Secretaría",
                                       inicio=manana + timedelta(days=dias, hours=usuario == "docente"))


class Command(BaseCommand):
    help = "Carga datos inventados (solo en desarrollo). Completa los de ejemplo sin borrar nada."

    def add_arguments(self, parser):
        parser.add_argument("--archivo", default="acceso-local.txt",
                            help="Dónde dejar las claves (en la carpeta plataforma). Para otra base, usá otro nombre.")

    def escribir_usuarios(self, archivo):
        if archivo.exists():
            archivo.write_text(archivo.read_text().replace(
                "Usuarios: direccion, familia\n", "Usuarios: direccion, familia, preceptor, docente\n"))

    @transaction.atomic
    def handle(self, *args, **options):
        if not (settings.DEBUG or os.environ.get("PLAT_PERMITIR_DEMO") == "1"):
            raise CommandError("Solo con PLAT_DEBUG=1, o con PLAT_PERMITIR_DEMO=1 si de verdad querés datos inventados acá.")
        destino = settings.BASE_DIR / options["archivo"]
        if Institucion.objects.exists():
            for inst in Institucion.objects.filter(nombre__in=EJEMPLOS):
                with activar(inst):
                    cargar_cuotas()
                    cargar_equipo(inst)
                    cargar_turnos(inst)
                    cargar_tramites(inst)
            self.escribir_usuarios(destino)
            self.stdout.write("Completé las instituciones de ejemplo. La clave no cambió.")
            return
        clave = secrets.token_urlsafe(12)
        hoy = date.today()

        def cuenta(nombre):
            return Usuario.objects.create_user(nombre, password=clave)

        direccion, familia = cuenta("direccion"), cuenta("familia")
        for nombre, tipo, color, integrante, plural in (
            ("Colegio de ejemplo", "escuela", "#1f4f8a", "alumno", "alumnos"),
            ("Club de ejemplo", "club", "#14603f", "deportista", "deportistas"),
        ):
            inst = Institucion.objects.create(nombre=nombre, tipo=tipo, color=color,
                                              palabra_integrante=integrante, palabra_integrantes=plural)
            Membresia.objects.create(institucion=inst, usuario=direccion, rol="direccion")
            Membresia.objects.create(institucion=inst, usuario=familia, rol="familia")
            with activar(inst):
                sede = Sede.objects.create(nombre="Sede central")
                tutor = Persona.objects.create(nombre="Tutor", apellido="De Ejemplo", usuario=familia,
                                               es_integrante=False)
                hijo = Persona.objects.create(nombre="Menor", apellido="De Ejemplo", sede=sede,
                                              nacimiento=date(hoy.year - 9, 3, 1))
                Vinculo.objects.create(tutor=tutor, a_cargo=hijo, relacion="Madre, padre o tutor")
                cargar_cuotas()
                cargar_equipo(inst)
                cargar_turnos(inst)
                cargar_tramites(inst)
        destino.write_text(f"Usuarios: direccion, familia, preceptor, docente\nClave: {clave}\n")
        self.stdout.write(f"Listo. Usuarios y clave en {destino.name}")
