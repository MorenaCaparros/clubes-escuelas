from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

from comun.archivos import ruta_privada
from instituciones.base import DeLaInstitucion


class ReglasEntrevistas(DeLaInstitucion):
    grabacion = models.BooleanField("se pueden grabar, con permiso de la familia y de quien entrevista",
                                    default=False)
    familia_ve_transcripcion = models.BooleanField("la familia ve la transcripción", default=True)
    dias_audio = models.PositiveSmallIntegerField(
        "días que se guarda el audio después de grabar (0 = se borra al transcribir)", default=30,
        validators=[MaxValueValidator(365)])
    horas_cancelacion = models.PositiveSmallIntegerField(
        "la familia puede cancelar hasta estas horas antes", default=2, validators=[MaxValueValidator(168)])

    class Meta:
        constraints = [models.UniqueConstraint(fields=["institucion"], name="unas_reglas_de_entrevistas")]


class Horario(DeLaInstitucion):
    """Un rato libre que publica alguien del personal."""

    membresia = models.ForeignKey("instituciones.Membresia", on_delete=models.CASCADE, related_name="+")
    con_quien = models.CharField("cómo te ven las familias (nombre y función)", max_length=100)
    inicio = models.DateTimeField("día y hora")
    minutos = models.PositiveSmallIntegerField("duración en minutos", default=30,
                                               validators=[MinValueValidator(10), MaxValueValidator(180)])
    lugar = models.CharField("lugar o enlace de la videollamada", max_length=200, blank=True)
    cancelado = models.BooleanField(default=False)

    class Meta:
        ordering = ["inicio", "pk"]
        constraints = [models.UniqueConstraint(fields=["membresia", "inicio"], name="horario_unico")]


def _ruta(entrevista, nombre):
    return ruta_privada("grabaciones", entrevista.institucion_id, nombre)


class Entrevista(DeLaInstitucion):
    ESTADOS = [("reservada", "Reservada"), ("cancelada", "Cancelada")]
    TRANSCRIPCION = [("", "Sin grabación"), ("pendiente", "En espera"), ("procesando", "Transcribiendo"),
                     ("lista", "Transcripta"), ("error", "No se pudo transcribir")]

    horario = models.ForeignKey(Horario, on_delete=models.PROTECT, related_name="entrevistas")
    persona = models.ForeignKey("personas.Persona", on_delete=models.CASCADE, related_name="entrevistas")
    familia = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    # La pidió el personal: la ven y la responden las cuentas que tienen a cargo a la persona.
    citada = models.BooleanField(default=False)
    motivo = models.CharField("de qué querés hablar (opcional)", max_length=300, blank=True)
    estado = models.CharField(max_length=10, choices=ESTADOS, default="reservada")
    permiso_familia = models.DateTimeField(null=True, blank=True)
    permiso_profesional = models.DateTimeField(null=True, blank=True)
    audio = models.FileField(upload_to=_ruta, blank=True)
    grabada = models.DateTimeField(null=True, blank=True)
    transcripcion = models.TextField(blank=True)
    estado_transcripcion = models.CharField(max_length=10, choices=TRANSCRIPCION, blank=True)
    creada = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["horario__inicio", "pk"]
        constraints = [models.UniqueConstraint(fields=["horario"], condition=Q(estado="reservada"),
                                               name="una_entrevista_por_horario")]

    def con_permiso(self):
        return bool(self.permiso_familia and self.permiso_profesional)
