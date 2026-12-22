from datetime import date, timedelta

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from comun import archivos
from comun.vistas import con_modulo, requiere
from cuotas.models import Actividad
from notificaciones.destinatarios import equipo_de_asistencia
from notificaciones.envio import avisar
from personas.models import Persona, personas_visibles

from . import servicios
from .forms import AvisoDeFaltaForm, DocentesForm
from .models import AvisoDeFalta, Marca, Toma

DIAS_ATRAS = {"docente": 7, "preceptor": 30, "direccion": 30}


@con_modulo("asistencia")
def inicio(request):
    hoy = timezone.localdate()
    if "tomar_asistencia" in request.permisos:
        tomas = {}
        for toma in Toma.objects.filter(fecha=hoy):
            tomas.setdefault(toma.actividad_id, []).append(toma.momento)
        gestiona = "asistencia_de_todas" in request.permisos
        return render(request, "asistencia/panel.html", {
            "filas": [(a, tomas.get(a.pk, [])) for a in servicios.actividades_para(request)],
            "idos": servicios.se_fueron(hoy) if gestiona else [],
            "para_revisar": AvisoDeFalta.objects.filter(estado="enviado").count() if gestiona else 0,
        })
    if request.membresia.rol not in ("familia", "adolescente"):
        raise PermissionDenied
    personas = personas_visibles(request).filter(es_integrante=True)
    return render(request, "asistencia/mia.html", {
        "personas": [(p, servicios.historial(p), p.faltas.all()[:5]) for p in personas],
        "idos": {m.persona_id for m in servicios.se_fueron(hoy, personas)},
        "puede_avisar": request.membresia.rol == "familia",
    })


def _fecha(texto, rol):
    hoy = timezone.localdate()
    try:
        fecha = date.fromisoformat(texto)
    except ValueError:
        return hoy
    return fecha if hoy - timedelta(days=DIAS_ATRAS[rol]) <= fecha <= hoy else hoy


@con_modulo("asistencia")
@requiere("tomar_asistencia")
def toma(request, pk):
    actividad = get_object_or_404(servicios.actividades_para(request), pk=pk)
    datos = request.POST if request.method == "POST" else request.GET
    fecha = _fecha(datos.get("fecha", ""), request.membresia.rol)
    momento = " ".join(datos.get("momento", "").split())[:40] or "Entrada"
    personas = servicios.inscriptos(actividad, fecha)
    validos = dict(Marca.ESTADOS)
    if request.method == "POST":
        estados = {p: request.POST.get(f"p{p.pk}") for p in personas}
        if not personas or any(e not in validos for e in estados.values()):
            messages.error(request, "Faltan marcar personas.")
        else:
            servicios.pasar_lista(actividad, fecha, momento, estados, request.user)
            messages.success(request, f"Lista guardada: {actividad}, {momento}.")
            return redirect("asistencia")
    del_dia = Toma.objects.filter(actividad=actividad, fecha=fecha)
    actual = dict(Marca.objects.filter(toma__in=del_dia, toma__momento=momento).values_list("persona_id", "estado"))
    antes = set(Marca.objects.filter(toma__fecha=fecha, estado__in=servicios.PRESENTES, persona__in=personas)
                .exclude(toma__actividad=actividad, toma__momento=momento).values_list("persona_id", flat=True))
    avisadas = servicios.avisadas(fecha, personas)
    return render(request, "asistencia/toma.html", {
        "actividad": actividad, "fecha": fecha, "momento": momento, "estados": Marca.ESTADOS,
        "momentos": [t.momento for t in del_dia],
        "filas": [(p, actual.get(p.pk, "presente"), p.pk in avisadas, p.pk in antes) for p in personas],
    })


@con_modulo("asistencia")
@requiere("editar_personas")
def docentes(request, pk):
    actividad = get_object_or_404(Actividad, pk=pk)
    form = DocentesForm(request.POST or None, actividad=actividad)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Guardado.")
        return redirect("actividades")
    return render(request, "formulario.html",
                  {"form": form, "titulo": f"Docentes de {actividad}", "boton": "Guardar"})


@con_modulo("asistencia")
def avisar_falta(request, pk):
    if request.membresia.rol != "familia":
        raise PermissionDenied
    persona = get_object_or_404(personas_visibles(request).filter(es_integrante=True), pk=pk)
    form = AvisoDeFaltaForm(request.POST or None, request.FILES or None, persona=persona)
    if request.method == "POST" and form.is_valid():
        form.instance.cargado_por = request.user
        falta = form.save()
        avisar(equipo_de_asistencia(), "Hay un aviso de falta",
               f"{persona.nombre} {persona.apellido}, desde el {falta.desde:%d/%m}.",
               url="/asistencia/faltas/", clave=f"falta-nueva-{falta.pk}")
        messages.success(request, "Aviso enviado.")
        return redirect("asistencia")
    return render(request, "asistencia/avisar.html", {"form": form, "persona": persona})


@con_modulo("asistencia")
@requiere("asistencia_de_todas")
def faltas(request):
    return render(request, "asistencia/faltas.html", {
        "faltas": AvisoDeFalta.objects.filter(estado="enviado").select_related("persona").order_by("desde")})


@require_POST
@con_modulo("asistencia")
@requiere("asistencia_de_todas")
def falta_resolver(request, pk):
    falta = get_object_or_404(AvisoDeFalta.objects.select_related("persona"), pk=pk, estado="enviado")
    decision = request.POST.get("decision")
    if decision in ("aceptar", "rechazar"):
        servicios.resolver_falta(falta, decision == "aceptar", request.POST.get("respuesta", ""))
        messages.success(request, "Listo.")
    return redirect("faltas")


@con_modulo("asistencia")
def falta_adjunto(request, pk):
    """Solo preceptoría, dirección y la propia familia. Los docentes no ven certificados."""
    base = AvisoDeFalta.objects.all()
    if "asistencia_de_todas" not in request.permisos:
        if request.membresia.rol != "familia":
            raise PermissionDenied
        base = base.filter(persona__in=personas_visibles(request))
    return archivos.entregar(get_object_or_404(base, pk=pk).adjunto, f"justificativo-{pk}")
