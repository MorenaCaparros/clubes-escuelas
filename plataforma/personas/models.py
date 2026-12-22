from datetime import date

from django.conf import settings
from django.db import models
from django.db.models import Q

from instituciones.base import DeLaInstitucion


class Persona(DeLaInstitucion):
    nombre = models.CharField(max_length=80)
    apellido = models.CharField(max_length=80)
    nacimiento = models.DateField("fecha de nacimiento", null=True, blank=True)
    documento = models.CharField(max_length=20, blank=True)
    es_integrante = models.BooleanField("es alumno, socio o deportista", default=True)
    sede = models.ForeignKey("instituciones.Sede", null=True, blank=True, on_delete=models.SET_NULL)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, editable=False,
                                on_delete=models.SET_NULL, related_name="+")
    activa = models.BooleanField(default=True)
    egreso = models.DateField("fecha de egreso", null=True, blank=True,
                              help_text="Vacío si sigue. Las actividades se dan de baja aparte.")

    class Meta:
        ordering = ["apellido", "nombre"]
        constraints = [
            models.UniqueConstraint(fields=["institucion", "documento"], condition=~Q(documento=""),
                                    name="documento_unico",
                                    violation_error_message="Ya hay una persona con ese documento."),
            models.UniqueConstraint(fields=["institucion", "usuario"], condition=Q(usuario__isnull=False),
                                    name="una_persona_por_cuenta"),
        ]

    def __str__(self):
        return f"{self.apellido}, {self.nombre}"

    def edad(self, hoy=None):
        if self.nacimiento is None:
            return None
        hoy = hoy or date.today()
        return hoy.year - self.nacimiento.year - ((hoy.month, hoy.day) < (self.nacimiento.month, self.nacimiento.day))


class Vinculo(DeLaInstitucion):
    """Quién está a cargo de quién. Permite tutores separados, cada uno con sus permisos."""

    tutor = models.ForeignKey(Persona, on_delete=models.CASCADE, related_name="a_cargo")
    a_cargo = models.ForeignKey(Persona, on_delete=models.CASCADE, related_name="tutores")
    relacion = models.CharField("relación", max_length=40)
    puede_pagar = models.BooleanField("ve y paga las cuotas", default=True)
    puede_retirar = models.BooleanField("puede retirarlo", default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tutor", "a_cargo"], name="vinculo_unico",
                                    violation_error_message="Ese vínculo ya está cargado."),
            models.CheckConstraint(condition=~Q(tutor=models.F("a_cargo")), name="vinculo_con_otra_persona",
                                   violation_error_message="No puede estar a cargo de sí mismo."),
        ]


def personas_visibles(request):
    """Para familias y adolescentes: su ficha y, si es adulto, las de quienes tiene a cargo."""
    if request.membresia.rol == "adolescente":
        return Persona.objects.filter(usuario=request.user)
    a_cargo = Vinculo.objects.filter(tutor__usuario=request.user).values("a_cargo_id")
    return Persona.objects.filter(Q(usuario=request.user) | Q(pk__in=a_cargo))
