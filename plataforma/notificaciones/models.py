from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from instituciones.base import DeLaInstitucion


class Suscripcion(models.Model):
    """Un celular o computadora donde una persona activó los avisos.

    Es de la persona y no de una institución: le llegan los de todas las suyas.
    """

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="suscripciones")
    endpoint = models.URLField(max_length=1000, unique=True)
    p256dh = models.CharField(max_length=200)
    auth = models.CharField(max_length=100)
    equipo = models.CharField(max_length=120, blank=True)
    creada = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-creada"]


class Aviso(DeLaInstitucion):
    """Lo que ve cada persona dentro de la app.

    `titulo` es lo único que viaja al celular: nunca lleva nombres. `texto` solo se ve adentro.
    """

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    titulo = models.CharField(max_length=80)
    texto = models.TextField()
    url = models.CharField(max_length=200, blank=True)
    clave = models.CharField(max_length=80, blank=True)  # para no avisar dos veces lo mismo
    creado = models.DateTimeField(default=timezone.now)
    leido = models.BooleanField(default=False)

    class Meta:
        ordering = ["-creado", "-pk"]
        constraints = [models.UniqueConstraint(
            fields=["institucion", "usuario", "clave"], condition=~Q(clave=""), name="aviso_una_vez")]


class Comunicado(DeLaInstitucion):
    titulo = models.CharField("título", max_length=100)
    texto = models.TextField("mensaje", max_length=2000)
    actividad = models.ForeignKey("cuotas.Actividad", null=True, blank=True, on_delete=models.CASCADE,
                                  verbose_name="solo para", related_name="+")
    autor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, editable=False,
                              on_delete=models.SET_NULL, related_name="+")
    creado = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["-creado"]
