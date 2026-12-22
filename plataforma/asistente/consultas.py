"""Lo que el asistente puede consultar. Cada consulta respeta lo que ese rol ya ve en las pantallas.

Nunca devuelve documento, foto, datos de contacto ni el motivo de una falta (puede traer datos de salud).
"""

from datetime import date

from django.utils import timezone

from asistencia import servicios as asis
from asistencia.models import AvisoDeFalta, Marca
from cuotas import reglas as calculo
from cuotas import servicios as cuotas_servicios
from cuotas.models import Inscripcion
from instituciones.modulos import SIN_PAGOS
from personas.models import Persona, personas_visibles

HASTA_NOMBRES = 12


class Contexto:
    def __init__(self, request):
        self.request = request
        self.rol = request.membresia.rol
        self.permisos = request.permisos
        self.institucion = request.institucion
        self.hoy = timezone.localdate()

    def tiene(self, modulo):
        return modulo in self.institucion.modulos

    @property
    def es_personal(self):
        return self.rol not in ("familia", "adolescente")


def nombre(persona):
    return f"{persona.nombre} {persona.apellido}"


def personas_de_asistencia(ctx):
    """De quiénes puede consultar faltas y asistencia."""
    if not ctx.tiene("asistencia"):
        return Persona.objects.none()
    if ctx.rol in ("familia", "adolescente"):
        return personas_visibles(ctx.request).filter(es_integrante=True)
    if "tomar_asistencia" not in ctx.permisos:
        return Persona.objects.none()
    activas = Persona.objects.filter(es_integrante=True, activa=True)
    if "asistencia_de_todas" in ctx.permisos:
        return activas
    vigentes = Inscripcion.objects.filter(actividad__in=asis.actividades_para(ctx.request), hasta__isnull=True)
    return activas.filter(pk__in=vigentes.values("persona_id"))


def personas_de_cuotas(ctx):
    """De quiénes puede consultar cuotas. Docentes, preceptores y adolescentes no ven pagos."""
    if not ctx.tiene("cuotas") or ctx.rol in SIN_PAGOS:
        return Persona.objects.none()
    if "gestionar_cuotas" in ctx.permisos:
        return Persona.objects.filter(es_integrante=True, activa=True)
    return cuotas_servicios.personas_que_paga(ctx.request).filter(es_integrante=True)


def faltas(ctx, persona):
    """Ausencias y llegadas tarde de este año. Un día cuenta una vez, y no cuenta si después estuvo."""
    marcas = Marca.objects.filter(persona=persona, toma__fecha__gte=date(ctx.hoy.year, 1, 1))
    if ctx.es_personal and "asistencia_de_todas" not in ctx.permisos:
        marcas = marcas.filter(toma__actividad__in=asis.actividades_para(ctx.request))
    estuvo = set(marcas.filter(estado__in=asis.PRESENTES).values_list("toma__fecha", flat=True))
    ausentes = set(marcas.filter(estado="ausente").values_list("toma__fecha", flat=True)) - estuvo
    tardes = set(marcas.filter(estado="tarde").values_list("toma__fecha", flat=True))
    aceptadas = list(AvisoDeFalta.objects.filter(persona=persona, estado="aceptado").values_list("desde", "hasta"))
    justificadas = sum(1 for dia in ausentes if any(d <= dia <= h for d, h in aceptadas))
    permitidas = ctx.institucion.faltas_permitidas
    sin_justificar = len(ausentes) - justificadas
    return {"persona": nombre(persona), "ausencias": len(ausentes), "justificadas": justificadas,
            "sin_justificar": sin_justificar, "tardes": len(tardes), "permitidas": permitidas,
            "quedan": None if permitidas is None else max(0, permitidas - sin_justificar)}


def cuotas(ctx, persona):
    """Cuotas sin pagar (o en revisión) de una persona."""
    filas = []
    for c in cuotas_servicios.cuotas_con_datos().filter(inscripcion__persona=persona, anulada=False).order_by("vence"):
        estado = c.estado(ctx.hoy)
        if estado in ("pagada", "anulada"):
            continue
        filas.append({"pk": c.pk, "actividad": c.inscripcion.actividad.nombre, "periodo": c.periodo,
                      "vence": c.vence, "estado": estado,
                      "importe": None if estado == "revision" else calculo.importe(c, ctx.hoy)})
    return {"persona": nombre(persona), "cuotas": filas,
            "total": sum(f["importe"] or 0 for f in filas)}


def vienen_hoy(ctx, actividades=None):
    """Quiénes están inscriptos hoy en las actividades que el rol puede ver, y quiénes avisaron que no vienen."""
    if not ctx.tiene("asistencia") or "tomar_asistencia" not in ctx.permisos:
        return None
    resultado = []
    for actividad in (actividades if actividades is not None else asis.actividades_para(ctx.request)):
        inscriptos = asis.inscriptos(actividad, ctx.hoy)
        avisaron = asis.avisadas(ctx.hoy, inscriptos)
        resultado.append({"pk": actividad.pk, "actividad": actividad.nombre,
                          "vienen": [nombre(p) for p in inscriptos if p.pk not in avisaron],
                          "avisaron": [nombre(p) for p in inscriptos if p.pk in avisaron]})
    return resultado


def actividades_de(persona):
    return list(Inscripcion.objects.filter(persona=persona, hasta__isnull=True)
                .values_list("actividad__nombre", flat=True))


def dinero(n):
    return "$" + f"{n:,}".replace(",", ".")


def lista_corta(nombres):
    if len(nombres) <= HASTA_NOMBRES:
        return ", ".join(nombres)
    return ", ".join(nombres[:HASTA_NOMBRES]) + f" y {len(nombres) - HASTA_NOMBRES} más"
