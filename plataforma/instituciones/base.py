"""Modelo base de todo lo que pertenece a una institución (adaptado de Foja)."""

from django.db import models

from .actual import _actual, actual_id


class InstitucionActiva(models.Expression):
    """El número de la institución activa, leído al ejecutar la consulta y no al armarla."""

    output_field = models.BigIntegerField()

    def as_sql(self, compiler, connection):
        return "%s", [actual_id()]


class PorInstitucionQuerySet(models.QuerySet):
    def bulk_create(self, objetos, *args, **kwargs):
        activa = actual_id()
        for objeto in objetos:
            objeto._fijar_institucion(activa)
        return super().bulk_create(objetos, *args, **kwargs)


class PorInstitucion(models.Manager.from_queryset(PorInstitucionQuerySet)):
    def get_queryset(self):
        return super().get_queryset().filter(institucion_id=InstitucionActiva())


class DeLaInstitucion(models.Model):
    institucion = models.ForeignKey(
        "instituciones.Institucion", on_delete=models.CASCADE, editable=False, related_name="+",
    )

    objects = PorInstitucion()  # solo lo de la institución activa
    todos = models.Manager()  # sin filtro: solo para tareas que lo hacen a sabiendas

    class Meta:
        abstract = True

    def _fijar_institucion(self, activa):
        if self.institucion_id is None:
            self.institucion_id = activa
        elif self.institucion_id != activa:
            raise ValueError("Se intentó guardar algo de otra institución.")

    def validate_constraints(self, exclude=None):
        # La institución no está en los formularios, pero "único por institución" se valida igual.
        if self.institucion_id is None and _actual.get() is not None:
            self.institucion_id = _actual.get()
        if exclude:
            exclude = set(exclude) - {"institucion"}
        super().validate_constraints(exclude=exclude)

    def save(self, *args, **kwargs):
        activa = _actual.get()
        if activa is not None:
            self._fijar_institucion(activa)
        elif self.institucion_id is None:
            actual_id()
        super().save(*args, **kwargs)
