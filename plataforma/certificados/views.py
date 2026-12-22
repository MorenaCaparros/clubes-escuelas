from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from comun import archivos
from comun.vistas import con_modulo, formulario, requiere
from cuotas.servicios import personas_que_paga
from personas.models import Persona, personas_visibles

from . import servicios
from .forms import DocumentoForm, PedidoForm, TipoForm
from .models import Certificado, Documento, Tipo

FAMILIAS = ("familia", "adolescente")


def _gestiona(request):
    return "gestionar_certificados" in request.permisos


def _personas(request):
    """De quiénes puede pedir y ver cosas esta cuenta."""
    if _gestiona(request):
        return Persona.objects.all()
    if request.membresia.rol not in FAMILIAS:
        raise PermissionDenied
    return personas_visibles(request)


def _ve_pagos(request, persona):
    """El libre deuda habla de plata: solo para quien paga o gestiona."""
    return _gestiona(request) or personas_que_paga(request).filter(pk=persona.pk).exists()


def _certificados(request):
    base = Certificado.objects.filter(archivado=False).select_related("tipo", "persona", "aprobado_por")
    if _gestiona(request):
        return base
    propios = base.filter(persona__in=_personas(request))
    return propios.exclude(tipo__clase="libre_deuda") | propios.filter(
        tipo__clase="libre_deuda", persona__in=personas_que_paga(request))


@con_modulo("certificados")
def inicio(request):
    servicios.tipos_iniciales()
    if _gestiona(request):
        todos = _certificados(request)
        return render(request, "certificados/panel.html", {
            "pendientes": todos.filter(estado="pedido"), "ultimos": todos.exclude(estado="pedido")[:30]})
    mios = _certificados(request)
    return render(request, "certificados/mios.html", {"personas": [
        (p, mios.filter(persona=p)[:10], p.documentos.all())
        for p in _personas(request).filter(es_integrante=True)]})


@con_modulo("certificados")
def pedir(request, pk):
    persona = get_object_or_404(_personas(request), pk=pk)
    servicios.tipos_iniciales()
    form = PedidoForm(request.POST or None, ve_pagos=_ve_pagos(request, persona))
    if request.method == "POST" and form.is_valid():
        try:
            certificado = servicios.pedir(form.cleaned_data["tipo"], persona, request.user,
                                          form.cleaned_data["para"])
        except servicios.NoSePuede as error:
            form.add_error(None, str(error))
        else:
            if certificado.estado == "emitido":
                return redirect("certificado", pk=certificado.pk)
            messages.success(request, "Pedido enviado. Te avisamos cuando lo revisen.")
            return redirect("certificados")
    return render(request, "certificados/pedir.html", {"form": form, "persona": persona})


@con_modulo("certificados")
def ver(request, pk):
    certificado = get_object_or_404(_certificados(request), pk=pk)
    return render(request, "certificados/ver.html", {"c": certificado, "gestiona": _gestiona(request)})


@require_POST
@con_modulo("certificados")
@requiere("gestionar_certificados")
def resolver(request, pk):
    certificado = get_object_or_404(Certificado, pk=pk)
    decision = request.POST.get("decision")
    if decision in ("aprobar", "rechazar"):
        try:
            servicios.resolver(certificado.pk, decision == "aprobar", request.user, request.POST.get("motivo", ""))
            messages.success(request, "Listo.")
        except servicios.NoSePuede as error:
            messages.error(request, str(error))
    return redirect("certificados")


@con_modulo("certificados")
@requiere("gestionar_certificados")
def tipos(request):
    servicios.tipos_iniciales()
    return render(request, "certificados/tipos.html", {"tipos": Tipo.objects.all()})


@con_modulo("certificados")
@requiere("gestionar_certificados")
def tipo_editar(request, pk=None):
    tipo = get_object_or_404(Tipo, pk=pk) if pk else None
    return formulario(request, TipoForm(request.POST or None, instance=tipo),
                      "Editar certificado" if tipo else "Nuevo certificado", "tipos")


@con_modulo("certificados")
@requiere("gestionar_certificados")
def documento_nuevo(request, pk):
    persona = get_object_or_404(Persona, pk=pk)
    form = DocumentoForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        form.instance.persona, form.instance.cargado_por = persona, request.user
        form.save()
        return redirect("persona", pk=persona.pk)
    return render(request, "formulario.html", {
        "form": form, "titulo": f"Agregar documento de {persona.nombre}", "boton": "Subir", "con_archivo": True})


@con_modulo("certificados")
def documento_archivo(request, pk):
    documento = get_object_or_404(Documento.objects.filter(persona__in=_personas(request)), pk=pk)
    return archivos.entregar(documento.archivo, f"documento-{pk}")


@require_POST
@con_modulo("certificados")
@requiere("gestionar_certificados")
def documento_borrar(request, pk):
    documento = get_object_or_404(Documento, pk=pk)
    documento.archivo.delete(save=False)
    persona = documento.persona_id
    documento.delete()
    return redirect("persona", pk=persona)
