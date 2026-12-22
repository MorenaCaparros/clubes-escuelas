"""Avisa las cuotas que vencen en los próximos días. Pensado para correr una vez por día."""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from cuotas.servicios import cuotas_con_datos
from instituciones.actual import activar
from instituciones.models import Institucion
from notificaciones.destinatarios import familia_de
from notificaciones.envio import avisar

DIAS = 3


def recordar(hoy=None):
    hoy = hoy or timezone.localdate()
    enviados = 0
    for institucion in Institucion.objects.all():
        if not {"cuotas", "avisos"} <= set(institucion.modulos):
            continue
        with activar(institucion):
            for cuota in cuotas_con_datos().filter(vence__range=(hoy, hoy + timedelta(days=DIAS)), anulada=False):
                if cuota.estado(hoy) != "pendiente":
                    continue
                persona = cuota.inscripcion.persona
                enviados += avisar(
                    familia_de([persona], solo_pagan=True), "Una cuota está por vencer",
                    f"{cuota.inscripcion.actividad} de {persona.nombre} vence el {cuota.vence:%d/%m}.",
                    url=f"/cuotas/{cuota.pk}/", clave=f"vence-{cuota.pk}")
    return enviados


class Command(BaseCommand):
    help = "Avisa las cuotas que vencen en los próximos días. No repite avisos."

    def handle(self, *args, **options):
        self.stdout.write(f"Avisos nuevos: {recordar()}")
