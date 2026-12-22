"""Transcribe lo que quedó pendiente y borra los audios vencidos. Para correr cada tanto."""

from django.core.management.base import BaseCommand

from entrevistas import servicios, transcripcion
from entrevistas.models import Entrevista
from instituciones.actual import activar
from instituciones.models import Institucion


class Command(BaseCommand):
    help = "Transcribe grabaciones pendientes y borra los audios cuyo plazo venció."

    def handle(self, *args, **options):
        if not transcripcion.disponible():
            self.stderr.write("Falta instalar: pip install -r requirements-transcripcion.txt")
        listas = 0
        for institucion in Institucion.objects.all():
            with activar(institucion):
                pendientes = list(Entrevista.objects.exclude(audio="").filter(
                    estado_transcripcion__in=["pendiente", "procesando", "error"]).values_list("pk", flat=True))
                if transcripcion.disponible():
                    listas += sum(transcripcion.procesar(institucion.pk, pk, reintentar=True) for pk in pendientes)
                servicios.purgar_audios()
        self.stdout.write(f"Transcriptas: {listas}")
