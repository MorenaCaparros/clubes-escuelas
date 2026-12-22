"""Pasar lista y avisar. Siempre dentro de la institución activa."""

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from cuotas.models import Actividad, Inscripcion
from notificaciones.destinatarios import equipo_de_asistencia, familia_de
from notificaciones.envio import avisar

from .models import AvisoDeFalta, Docencia, Marca, Toma

PRESENTES = ("presente", "tarde")


def actividades_para(request):
    """Todas para dirección y preceptoría; las asignadas para un docente."""
    activas = Actividad.objects.filter(activa=True)
    if "asistencia_de_todas" in request.permisos:
        return activas
    return activas.filter(pk__in=Docencia.objects.filter(membresia=request.membresia).values("actividad_id"))


def inscriptos(actividad, fecha):
    return [i.persona for i in Inscripcion.objects.select_related("persona").filter(
        Q(hasta__isnull=True) | Q(hasta__gte=fecha), actividad=actividad, desde__lte=fecha, persona__activa=True,
    ).order_by("persona__apellido", "persona__nombre")]


def se_fueron(fecha, personas=None):
    """Quienes estuvieron ese día y en la última lista figuran ausentes."""
    marcas = Marca.objects.filter(toma__fecha=fecha).select_related("persona", "toma__actividad")
    if personas is not None:
        marcas = marcas.filter(persona__in=personas)
    estuvo, ultima = set(), {}
    for marca in marcas.order_by("toma__creada", "toma__pk"):
        if marca.estado in PRESENTES:
            estuvo.add(marca.persona_id)
        ultima[marca.persona_id] = marca
    return [m for p, m in ultima.items() if m.estado == "ausente" and p in estuvo]


def avisadas(fecha, personas):
    return set(AvisoDeFalta.objects.filter(persona__in=personas, desde__lte=fecha, hasta__gte=fecha
                                           ).values_list("persona_id", flat=True))


@transaction.atomic
def pasar_lista(actividad, fecha, momento, estados, usuario):
    """`estados`: {persona: estado}. Volver a guardar la misma lista la corrige."""
    toma, _ = Toma.objects.get_or_create(actividad=actividad, fecha=fecha, momento=momento,
                                         defaults={"tomada_por": usuario})
    anteriores = dict(toma.marcas.values_list("persona_id", "estado"))
    for persona, estado in estados.items():
        Marca.objects.update_or_create(toma=toma, persona=persona, defaults={"estado": estado})
    if fecha != timezone.localdate():
        return toma  # cargar días pasados no manda avisos
    cambiaron = [p for p, e in estados.items() if anteriores.get(p.pk) != e]
    idos = {m.persona_id: m for m in se_fueron(fecha, cambiaron)}
    con_aviso = avisadas(fecha, cambiaron)
    for persona in cambiaron:
        estado = estados[persona]
        marca = f"{persona.pk}-{fecha:%Y%m%d}"
        if persona.pk in idos:
            # La lista donde figura ausente, que no siempre es la que se acaba de guardar.
            ausente = idos[persona.pk].toma
            texto = (f"{persona.nombre} estaba hoy y en «{ausente.momento}» de {ausente.actividad} "
                     "figura ausente.")
            avisar(familia_de([persona]), "Revisá la asistencia de hoy", texto,
                   url="/asistencia/", clave=f"salida-{marca}-{ausente.pk}")
            avisar(equipo_de_asistencia(), "Alguien que estaba ya no está", texto,
                   url="/asistencia/", clave=f"salida-{marca}-{ausente.pk}")
        elif estado == "ausente" and persona.pk not in con_aviso:
            avisar(familia_de([persona]), "Se registró una falta",
                   f"{persona.nombre} figura ausente hoy en {actividad}.", url="/asistencia/", clave=f"falta-{marca}")
        elif anteriores.get(persona.pk) == "ausente" and estado in PRESENTES:
            avisar(familia_de([persona]), "Se corrigió la asistencia",
                   f"{persona.nombre} figura {'presente' if estado == 'presente' else 'con llegada tarde'} "
                   f"en {actividad}.", url="/asistencia/", clave=f"correccion-{marca}-{toma.pk}")
    return toma


def resolver_falta(falta, aceptar, respuesta):
    falta.estado = "aceptado" if aceptar else "rechazado"
    falta.respuesta = respuesta.strip()[:200]
    falta.save(update_fields=["estado", "respuesta"])
    avisar(familia_de([falta.persona]), "Revisaron tu aviso de falta",
           f"{falta.persona.nombre}, desde el {falta.desde:%d/%m}: {falta.get_estado_display().lower()}."
           + (f" {falta.respuesta}" if falta.respuesta else ""),
           url="/asistencia/", clave=f"falta-resuelta-{falta.pk}-{falta.estado}")


def historial(persona, limite=30):
    """Faltas y llegadas tarde, con el estado de la justificación de cada día."""
    marcas = list(Marca.objects.filter(persona=persona).exclude(estado="presente")
                  .select_related("toma__actividad").order_by("-toma__fecha", "-toma__creada")[:limite])
    avisos = list(AvisoDeFalta.objects.filter(persona=persona))
    for marca in marcas:
        cubre = [a for a in avisos if a.desde <= marca.toma.fecha <= a.hasta]
        mejor = next((a for e in ("aceptado", "enviado", "rechazado") for a in cubre if a.estado == e), None)
        marca.justificacion = mejor.get_estado_display() if mejor else "Sin aviso"
    return marcas
