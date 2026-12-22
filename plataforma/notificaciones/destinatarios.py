"""A quién se le avisa."""

from django.db.models import Q

from instituciones.actual import actual_id
from instituciones.models import Membresia
from personas.models import Persona, Vinculo


def familia_de(personas, solo_pagan=False):
    """Cuentas de quienes están a cargo y de la propia persona (los adolescentes no ven pagos)."""
    vinculos = Vinculo.objects.filter(a_cargo__in=personas)
    if solo_pagan:
        vinculos = vinculos.filter(puede_pagar=True)
    cuentas = set(vinculos.values_list("tutor__usuario_id", flat=True))
    propias = set(Persona.objects.filter(pk__in=[getattr(p, "pk", p) for p in personas])
                  .values_list("usuario_id", flat=True))
    if solo_pagan:
        propias -= set(_con_rol("adolescente"))
    return (cuentas | propias) - {None}


def _con_rol(*roles):
    return Membresia.objects.filter(institucion_id=actual_id(), activa=True, rol__in=roles
                                    ).values_list("usuario_id", flat=True)


def equipo_de_asistencia():
    return set(_con_rol("direccion", "preceptor"))


def todas_las_familias(actividad=None):
    if actividad is None:
        return set(_con_rol("familia", "adolescente"))
    inscriptos = Persona.objects.filter(
        Q(inscripciones__actividad=actividad, inscripciones__hasta__isnull=True)).values_list("pk", flat=True)
    return familia_de(list(inscriptos))
