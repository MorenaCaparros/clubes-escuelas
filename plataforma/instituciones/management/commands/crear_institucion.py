"""Da de alta una institución real. No maneja contraseñas: devuelve un enlace de un solo uso para que la
dirección cree su propia cuenta."""

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from certificados.servicios import tipos_iniciales
from instituciones.actual import activar
from instituciones.models import Institucion, Invitacion
from instituciones.modulos import MODULOS, con_dependencias

PALABRAS = {"escuela": ("alumno", "alumnos"), "club": ("deportista", "deportistas"),
            "ambos": ("integrante", "integrantes")}
MODULOS_INICIALES = "cuotas,comprobantes,asistencia,avisos,asistente"


class Command(BaseCommand):
    help = "Crea una institución y un enlace para que su dirección cree la cuenta. Ej.: crear_institucion 'Club Atlético' --tipo club"

    def add_arguments(self, parser):
        parser.add_argument("nombre")
        parser.add_argument("--tipo", choices=list(PALABRAS), default="club")
        parser.add_argument("--color", default="#0e4f75", help="Color principal, formato #0e4f75.")
        parser.add_argument("--integrante", help="Cómo llaman a cada integrante (singular).")
        parser.add_argument("--integrantes", help="En plural.")
        parser.add_argument("--modulos", default=MODULOS_INICIALES,
                            help=f"Separados por coma. Disponibles: {', '.join(MODULOS)}.")
        parser.add_argument("--sitio", default="", help="Dirección del sitio, para mostrar el enlace completo.")

    @transaction.atomic
    def handle(self, *args, **o):
        nombre = o["nombre"].strip()
        if Institucion.objects.filter(nombre__iexact=nombre).exists():
            raise CommandError("Ya hay una institución con ese nombre.")
        elegidos = [m.strip() for m in o["modulos"].split(",") if m.strip()]
        desconocidos = [m for m in elegidos if m not in MODULOS]
        if desconocidos:
            raise CommandError(f"Módulos que no existen: {', '.join(desconocidos)}.")
        singular, plural = PALABRAS[o["tipo"]]
        inst = Institucion(nombre=nombre, tipo=o["tipo"], color=o["color"],
                           palabra_integrante=o["integrante"] or singular,
                           palabra_integrantes=o["integrantes"] or plural,
                           modulos=con_dependencias(elegidos))
        try:
            inst.full_clean()
        except ValidationError as error:
            raise CommandError("; ".join(m for lista in error.message_dict.values() for m in lista))
        inst.save()
        with activar(inst):
            tipos_iniciales()
        invitacion = Invitacion.objects.create(institucion=inst, rol="direccion")
        enlace = f"{o['sitio'].rstrip('/')}/invitacion/{invitacion.codigo}/"
        self.stdout.write(f"Creé «{inst.nombre}» con los módulos: {', '.join(inst.modulos)}.")
        self.stdout.write(f"Enlace para que la dirección cree su cuenta (un solo uso, vence en unos días):\n{enlace}")
        self.stdout.write("Al ingresar por primera vez, la dirección tiene que activar la verificación en dos pasos.")
