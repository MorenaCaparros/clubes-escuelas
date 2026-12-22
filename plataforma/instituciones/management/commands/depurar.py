"""Archiva y borra comprobantes y certificados viejos. Programarlo una vez por día.

Cada institución elige cuántos días se ven (por defecto 90). Pasado ese plazo dejan de verse
en la app pero se conservan archivados; recién cuando cumplen un año (DIAS_ARCHIVO, o el plazo
de la institución si es más largo) se borran los archivos. El registro de cada pago (importe,
fecha, quién lo aprobó) no se borra nunca.
"""

from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from certificados.models import Certificado
from cuotas.models import Pago
from instituciones.actual import activar
from instituciones.models import Institucion
from turnos.models import Compra


def _depurar_archivos(modelo, dias, ahora, resueltos):
    """Archiva lo resuelto que ya pasó el plazo y borra el archivo de lo archivado hace un año."""
    archivados = modelo.objects.filter(archivado=False, cargado__lt=ahora - timedelta(days=dias)
                                       ).exclude(archivo="").filter(**resueltos).update(archivado=True)
    limite = ahora - timedelta(days=max(dias, settings.DIAS_ARCHIVO))
    borrados = 0
    for objeto in modelo.objects.filter(archivado=True, cargado__lt=limite).exclude(archivo=""):
        objeto.archivo.delete(save=False)
        objeto.archivo = ""
        objeto.save(update_fields=["archivo"])
        borrados += 1
    return archivados, borrados


class Command(BaseCommand):
    help = "Archiva y borra comprobantes y certificados viejos, según el plazo de cada institución."

    def handle(self, *args, **opciones):
        ahora = timezone.now()
        total = [0, 0, 0, 0]
        for institucion in Institucion.objects.all():
            with activar(institucion):
                a, b = _depurar_archivos(Pago, institucion.dias_comprobantes, ahora,
                                         {"estado__in": ["aprobado", "rechazado"]})
                c, d = _depurar_archivos(Compra, institucion.dias_comprobantes, ahora,
                                         {"estado__in": ["aprobada", "rechazada"]})
                total[0] += a + c
                total[1] += b + d
                dias = institucion.dias_certificados
                resueltos = Certificado.objects.exclude(estado="pedido")
                total[2] += resueltos.filter(archivado=False, resuelto__lt=ahora - timedelta(days=dias)
                                             ).update(archivado=True)
                limite = ahora - timedelta(days=max(dias, settings.DIAS_ARCHIVO))
                total[3] += resueltos.filter(archivado=True, resuelto__lt=limite).delete()[0]
        self.stdout.write(
            f"Comprobantes archivados: {total[0]}; archivos borrados: {total[1]}. "
            f"Certificados archivados: {total[2]}; borrados: {total[3]}.")
