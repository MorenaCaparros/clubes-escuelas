from django.conf import settings
from django.db import models
from django.utils import timezone

from comun.archivos import ruta_privada
from instituciones.base import DeLaInstitucion


class Docencia(DeLaInstitucion):
    """En qué actividades toma lista cada docente."""

    actividad = models.ForeignKey("cuotas.Actividad", on_delete=models.CASCADE, related_name="docencias")
    membresia = models.ForeignKey("instituciones.Membresia", on_delete=models.CASCADE, related_name="+")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["actividad", "membresia"], name="docencia_unica")]


class Toma(DeLaInstitucion):
    """Una pasada de lista. Puede haber varias por día: entrada, cada hora, salida."""

    actividad = models.ForeignKey("cuotas.Actividad", on_delete=models.PROTECT, related_name="+")
    fecha = models.DateField()
    momento = models.CharField(max_length=40)
    tomada_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    creada = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["fecha", "creada", "pk"]
        constraints = [models.UniqueConstraint(fields=["actividad", "fecha", "momento"], name="toma_unica")]


class Marca(DeLaInstitucion):
    ESTADOS = [("presente", "Presente"), ("tarde", "Llegó tarde"), ("ausente", "Ausente")]

    toma = models.ForeignKey(Toma, on_delete=models.CASCADE, related_name="marcas")
    persona = models.ForeignKey("personas.Persona", on_delete=models.CASCADE, related_name="marcas")
    estado = models.CharField(max_length=10, choices=ESTADOS)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["toma", "persona"], name="marca_unica")]


def _ruta(falta, nombre):
    return ruta_privada("justificativos", falta.institucion_id, nombre)


class AvisoDeFalta(DeLaInstitucion):
    """La familia avisa antes o justifica después. Puede traer datos de salud: acceso restringido."""

    ESTADOS = [("enviado", "Para revisar"), ("aceptado", "Justificada"), ("rechazado", "No justificada")]

    persona = models.ForeignKey("personas.Persona", on_delete=models.CASCADE, related_name="faltas")
    desde = models.DateField()
    hasta = models.DateField()
    motivo = models.CharField(max_length=300)
    adjunto = models.FileField("certificado o nota (opcional)", upload_to=_ruta, blank=True)
    estado = models.CharField(max_length=10, choices=ESTADOS, default="enviado", editable=False)
    respuesta = models.CharField(max_length=200, blank=True, editable=False)
    cargado_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, editable=False,
                                    on_delete=models.SET_NULL, related_name="+")
    cargado = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["-desde", "-pk"]
