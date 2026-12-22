from datetime import date, timedelta

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from comun import archivos
from comun.vistas import con_modulo, formulario, requiere
from instituciones.modulos import SIN_PAGOS
from personas.models import Persona
from turnos.models import Compra

from . import reglas as calculo
from . import servicios
from .forms import (ActividadForm, CodigoForm, ComprobanteForm, InscripcionForm, PagoEnSecretariaForm,
                    PromocionForm, ReglasForm)
from .models import Actividad, CambioDePrecio, Inscripcion, Pago, Promocion


def _gestiona(request):
    return "gestionar_cuotas" in request.permisos


def _cuota_propia(request, pk):
    """La cuota si es del personal que cobra o de quien la paga; si no, no existe."""
    if request.membresia.rol in SIN_PAGOS:
        raise PermissionDenied
    base = servicios.cuotas_con_datos()
    if not _gestiona(request):
        base = base.filter(inscripcion__persona__in=servicios.personas_que_paga(request))
    return get_object_or_404(base, pk=pk)


def _filas(cuotas):
    hoy = timezone.localdate()
    filas = []
    for c in cuotas:
        estado = c.estado(hoy)
        vivo = c.pago("aprobado") or c.pago("revision")
        filas.append({"cuota": c, "estado": estado,
                      "importe": vivo.importe if vivo else calculo.importe(c, hoy)})
    return filas


@con_modulo("cuotas", "asistencia", "turnos")
@requiere("gestionar_cuotas")
def actividades(request):
    return render(request, "cuotas/actividades.html", {"actividades": Actividad.objects.select_related("sede")})


@con_modulo("cuotas", "asistencia", "turnos")
@requiere("gestionar_cuotas")
def actividad_editar(request, pk=None):
    actividad = get_object_or_404(Actividad, pk=pk) if pk else None
    return formulario(request, ActividadForm(request.POST or None, instance=actividad,
                                    cobra="cuotas" in request.institucion.modulos),
                      "Editar actividad" if actividad else "Nueva actividad", "actividades")


@con_modulo("cuotas", "asistencia", "turnos")
@requiere("editar_personas")
def inscribir(request, pk):
    persona = get_object_or_404(Persona, pk=pk)
    form = InscripcionForm(request.POST or None, persona=persona)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("persona", pk=persona.pk)
    return render(request, "formulario.html",
                  {"form": form, "titulo": f"Inscribir a {persona.nombre}", "boton": "Inscribir"})


@require_POST
@con_modulo("cuotas", "asistencia", "turnos")
@requiere("editar_personas")
def inscripcion_baja(request, pk):
    inscripcion = get_object_or_404(Inscripcion, pk=pk, hasta__isnull=True)
    inscripcion.hasta = max(timezone.localdate(), inscripcion.desde)
    inscripcion.save(update_fields=["hasta"])
    return redirect("persona", pk=inscripcion.persona_id)


@con_modulo("cuotas")
def cuotas(request):
    if _gestiona(request):
        return _panel(request)
    if request.membresia.rol in SIN_PAGOS:
        raise PermissionDenied
    mias = servicios.personas_que_paga(request)
    filas = _filas(servicios.cuotas_con_datos().filter(inscripcion__persona__in=mias, anulada=False))
    cambios = CambioDePrecio.objects.select_related("actividad").filter(
        fecha__gte=timezone.now() - timedelta(days=30),
        actividad__in=Inscripcion.objects.filter(persona__in=mias, hasta__isnull=True).values("actividad_id"))
    return render(request, "cuotas/mis_cuotas.html", {"filas": filas, "cambios": cambios})


def _panel(request):
    meses = servicios.meses_para_generar()
    elegido = next((m for m in meses if m.isoformat() == request.GET.get("mes")), meses[1])  # el actual
    filas = _filas(servicios.cuotas_con_datos().filter(periodo=elegido))
    cuenta = {e: sum(f["estado"] == e for f in filas) for e in ("pagada", "revision", "vencida", "pendiente")}
    return render(request, "cuotas/panel.html",
                  {"filas": filas, "meses": meses, "elegido": elegido, "cuenta": cuenta})


@require_POST
@con_modulo("cuotas")
@requiere("gestionar_cuotas")
def generar(request):
    mes = request.POST.get("mes", "")
    elegido = next((m for m in servicios.meses_para_generar() if m.isoformat() == mes), None)
    if elegido is None:
        messages.error(request, "Elegí un mes de la lista.")
        return redirect("cuotas")
    cantidad = servicios.generar(elegido)
    messages.success(request, f"Cuotas nuevas: {cantidad}. Las que ya estaban no se tocaron.")
    return redirect(f"/cuotas/?mes={elegido.isoformat()}")


@con_modulo("cuotas")
@requiere("configurar")
def reglas(request):
    form = ReglasForm(request.POST or None, instance=servicios.reglas_actuales())
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Guardado. Vale para las cuotas que se generen desde ahora.")
        return redirect("reglas")
    return render(request, "formulario.html", {"form": form, "titulo": "Cómo se cobra", "boton": "Guardar"})


def _detalle(request, cuota, comprobante=None, secretaria=None):
    hoy = timezone.localdate()
    estado = cuota.estado(hoy)
    vivo = cuota.pago("aprobado") or cuota.pago("revision")
    fecha = vivo.fecha if vivo else hoy
    return render(request, "cuotas/detalle.html", {
        "cuota": cuota, "estado": estado, "gestiona": _gestiona(request),
        "renglones": calculo.detalle(cuota, fecha), "total": vivo.importe if vivo else calculo.importe(cuota, fecha),
        "abierta": estado in ("pendiente", "vencida"),
        "comprobantes": "comprobantes" in request.institucion.modulos,
        "datos_de_pago": servicios.reglas_actuales().datos_de_pago,
        "comprobante": comprobante or ComprobanteForm(), "secretaria": secretaria or PagoEnSecretariaForm(),
        "codigo": CodigoForm(),
    })


@con_modulo("cuotas")
def cuota(request, pk):
    return _detalle(request, _cuota_propia(request, pk))


@require_POST
@con_modulo("comprobantes")
def cuota_comprobante(request, pk):
    cuota = _cuota_propia(request, pk)
    form = ComprobanteForm(request.POST, request.FILES)
    if not form.is_valid():
        return _detalle(request, cuota, comprobante=form)
    try:
        servicios.enviar_comprobante(cuota.pk, form.cleaned_data["archivo"], request.user)
        messages.success(request, "Recibimos el comprobante. Queda en revisión.")
    except servicios.NoSePuede as error:
        messages.error(request, str(error))
    return redirect("cuota", pk=cuota.pk)


@require_POST
@con_modulo("cuotas")
def cuota_codigo(request, pk):
    cuota = _cuota_propia(request, pk)
    form = CodigoForm(request.POST)
    if form.is_valid():
        try:
            promo = servicios.aplicar_codigo(cuota.pk, form.cleaned_data["codigo"])
            messages.success(request, f"Se aplicó la promoción {promo}.")
        except servicios.NoSePuede as error:
            messages.error(request, str(error))
    return redirect("cuota", pk=cuota.pk)


@con_modulo("cuotas")
@requiere("gestionar_cuotas")
def promociones(request):
    return render(request, "cuotas/promociones.html", {"promociones": Promocion.objects.select_related("actividad")})


@con_modulo("cuotas")
@requiere("gestionar_cuotas")
def promocion_editar(request, pk=None):
    promocion = get_object_or_404(Promocion, pk=pk) if pk else None
    return formulario(request, PromocionForm(request.POST or None, instance=promocion),
                      "Editar promoción" if promocion else "Nueva promoción", "promociones")


@require_POST
@con_modulo("cuotas")
@requiere("gestionar_cuotas")
def cuota_pago(request, pk):
    cuota = _cuota_propia(request, pk)
    form = PagoEnSecretariaForm(request.POST)
    if not form.is_valid():
        return _detalle(request, cuota, secretaria=form)
    try:
        servicios.anotar_pago(cuota.pk, form.cleaned_data["fecha"], request.user)
        messages.success(request, "Pago anotado.")
    except servicios.NoSePuede as error:
        messages.error(request, str(error))
    return redirect("cuota", pk=cuota.pk)


@require_POST
@con_modulo("cuotas")
@requiere("gestionar_cuotas")
def cuota_anular(request, pk):
    cuota = _cuota_propia(request, pk)
    try:
        servicios.anular(cuota.pk)
        messages.success(request, "Cuota anulada.")
    except servicios.NoSePuede as error:
        messages.error(request, str(error))
    return redirect("cuota", pk=cuota.pk)


@con_modulo("comprobantes")
@requiere("gestionar_cuotas")
def revision(request):
    pendientes = Pago.objects.filter(estado="revision").select_related(
        "cuota__inscripcion__persona", "cuota__inscripcion__actividad")
    compras = Compra.objects.filter(estado="revision").count() if "turnos" in request.institucion.modulos else 0
    return render(request, "cuotas/revision.html", {"pagos": pendientes, "compras": compras})


@require_POST
@con_modulo("comprobantes")
@requiere("gestionar_cuotas")
def pago_resolver(request, pk):
    pago = get_object_or_404(Pago, pk=pk)
    decision = request.POST.get("decision")
    if decision not in ("aprobar", "rechazar"):
        messages.error(request, "Elegí aprobar o rechazar.")
        return redirect("revision")
    try:
        servicios.resolver(pago.pk, decision == "aprobar", request.user, request.POST.get("motivo", ""))
        messages.success(request, "Listo.")
    except servicios.NoSePuede as error:
        messages.error(request, str(error))
    return redirect("revision")


@con_modulo("comprobantes")
def pago_archivo(request, pk):
    """El único camino a un archivo subido: primero se miran los permisos."""
    pago = get_object_or_404(Pago, pk=pk, archivado=False)
    _cuota_propia(request, pago.cuota_id)
    return archivos.entregar(pago.archivo, f"comprobante-{pago.pk}")
