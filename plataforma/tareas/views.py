from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from comun.vistas import con_modulo, requiere
from personas.models import personas_visibles

from . import servicios
from .forms import PendienteForm
from .models import Pendiente


@con_modulo("tareas")
def lista(request):
    hoy = timezone.localdate()
    if "cargar_tareas" in request.permisos:
        propias = servicios.actividades_para(request)
        cosas = Pendiente.objects.select_related("actividad").filter(actividad__in=propias, fecha__gte=hoy)
        return render(request, "tareas/gestion.html", {"cosas": cosas})
    if request.membresia.rol not in ("familia", "adolescente"):
        raise PermissionDenied
    personas = personas_visibles(request).filter(es_integrante=True)
    return render(request, "tareas/familia.html", {
        "por_persona": servicios.de_la_familia(list(personas), hoy),
        "dias": request.institucion.dias_pendientes, "hoy": hoy,
    })


@con_modulo("tareas")
@requiere("cargar_tareas")
def nueva(request):
    form = PendienteForm(request.POST or None, request=request)
    if request.method == "POST" and form.is_valid():
        form.instance.cargado_por = request.user
        cosa = form.save()
        messages.success(request, f"Cargado: {cosa.titulo}.")
        return redirect("tareas")
    return render(request, "formulario.html", {"form": form, "titulo": "Cargar una tarea o un examen", "boton": "Cargar"})


@require_POST
@con_modulo("tareas")
@requiere("cargar_tareas")
def borrar(request, pk):
    cosa = get_object_or_404(Pendiente.objects.filter(actividad__in=servicios.actividades_para(request)), pk=pk)
    cosa.delete()
    messages.success(request, "Quitado.")
    return redirect("tareas")
