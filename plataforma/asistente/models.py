from django.conf import settings
from django.db import models
from django.utils import timezone

from instituciones.base import DeLaInstitucion


class UsoAsistente(DeLaInstitucion):
    """Solo cuenta cuántas veces se usó por día. No se guarda ninguna pregunta ni respuesta."""

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    dia = models.DateField(default=timezone.localdate)
    con_ia = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["institucion", "usuario", "dia"], name="uso_asistente_diario")]
