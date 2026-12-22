from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from comun.vistas import formulario, requiere

from .forms import PersonaForm, VinculoForm
from .models import Persona, Vinculo, personas_visibles


@requiere("ver_personas")
def lista(request):
    buscado = request.GET.get("q", "").strip()
    personas = Persona.objects.select_related("sede")
    if buscado:
        personas = personas.filter(Q(nombre__icontains=buscado) | Q(apellido__icontains=buscado))
    return render(request, "personas/lista.html", {"personas": personas, "q": buscado})


@login_required
def detalle(request, pk):
    # El personal con permiso ve a cualquiera de su institución; el resto, solo lo suyo.
    gestiona = "ver_personas" in request.permisos
    base = Persona.objects.all() if gestiona else personas_visibles(request)
    persona = get_object_or_404(base, pk=pk)
    return render(request, "personas/detalle.html", {
        "persona": persona,
        "inscripciones": persona.inscripciones.select_related("actividad"),
        "tutores": persona.tutores.select_related("tutor") if gestiona else [],
    })


@requiere("editar_personas")
def editar(request, pk=None):
    persona = get_object_or_404(Persona, pk=pk) if pk else None
    return formulario(request, PersonaForm(request.POST or None, instance=persona),
                      "Editar persona" if persona else "Nueva persona", "personas")


@requiere("editar_personas")
def vincular(request, pk):
    persona = get_object_or_404(Persona, pk=pk)
    form = VinculoForm(request.POST or None, a_cargo=persona)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("persona", pk=persona.pk)
    return render(request, "formulario.html",
                  {"form": form, "titulo": f"Agregar tutor de {persona}", "boton": "Agregar"})


@require_POST
@requiere("editar_personas")
def desvincular(request, pk):
    vinculo = get_object_or_404(Vinculo, pk=pk)
    a_cargo = vinculo.a_cargo_id
    vinculo.delete()
    return redirect("persona", pk=a_cargo)
