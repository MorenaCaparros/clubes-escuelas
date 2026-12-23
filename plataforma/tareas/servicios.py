from datetime import timedelta

from django.db.models import Q

from asistencia.models import Docencia
from cuotas.models import Actividad, Inscripcion

from .models import Pendiente

PUEDEN_EN_TODAS = {"direccion", "administracion", "preceptor"}


def actividades_para(request):
    """Dirección, administración y preceptoría cargan en cualquiera; cada docente, en las suyas."""
    activas = Actividad.objects.filter(activa=True)
    if request.membresia.rol in PUEDEN_EN_TODAS:
        return activas
    return activas.filter(pk__in=Docencia.objects.filter(membresia=request.membresia).values("actividad_id"))


def de_la_familia(personas, hoy, dentro_de=None):
    """Lo que viene, por persona: [(persona, [pendientes])]. `dentro_de`: solo lo de esos próximos días."""
    inscripciones = Inscripcion.objects.filter(
        Q(hasta__isnull=True) | Q(hasta__gte=hoy), persona__in=personas, desde__lte=hoy,
    ).values_list("persona_id", "actividad_id")
    por_actividad = {}
    for persona_id, actividad_id in inscripciones:
        por_actividad.setdefault(actividad_id, set()).add(persona_id)
    cosas = Pendiente.objects.select_related("actividad").filter(fecha__gte=hoy, actividad_id__in=por_actividad)
    if dentro_de is not None:
        cosas = cosas.filter(fecha__lte=hoy + timedelta(days=dentro_de))
    por_persona = {}
    for cosa in cosas:
        for persona_id in por_actividad[cosa.actividad_id]:
            por_persona.setdefault(persona_id, []).append(cosa)
    return [(p, por_persona[p.pk]) for p in personas if p.pk in por_persona]
