from django.conf import settings
from django.db import models
from django.utils import timezone

from instituciones.base import DeLaInstitucion


class Pendiente(DeLaInstitucion):
    """Una tarea o un examen de una actividad (curso, materia, taller). Lo ven quienes están inscriptos."""

    TIPOS = [("tarea", "Tarea"), ("examen", "Examen")]

    actividad = models.ForeignKey("cuotas.Actividad", on_delete=models.CASCADE, related_name="pendientes")
    tipo = models.CharField(max_length=10, choices=TIPOS, default="tarea")
    titulo = models.CharField("qué es", max_length=120)
    fecha = models.DateField("para cuándo")
    detalle = models.TextField("más detalles (opcional)", blank=True, max_length=1000)
    cargado_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, editable=False,
                                    on_delete=models.SET_NULL, related_name="+")
    creado = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["fecha", "pk"]

    def __str__(self):
        return f"{self.get_tipo_display()}: {self.titulo}"
