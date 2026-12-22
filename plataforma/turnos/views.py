from datetime import timedelta

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from asistencia.models import Docencia
from comun import archivos
from comun.vistas import con_modulo, formulario, requiere
from cuotas.models import Actividad
from cuotas.servicios import personas_que_paga, reglas_actuales as reglas_de_cobro
from instituciones.modulos import SIN_PAGOS
from personas.models import Persona, personas_visibles

from . import servicios
from .forms import CompraForm, IncluidosForm, PaqueteElegido, PaqueteForm, ReglasTurnosForm, TurnoForm
from .models import Compra, Incluidos, Paquete, Reserva, Turno


def _es_personal(request):
    return "gestionar_turnos" in request.permisos or "tomar_asistencia" in request.permisos


def _turnos_del_personal(request):
    """Todos para quien gestiona o es preceptor; para un docente, los de sus actividades."""
    base = Turno.objects.select_related("actividad")
    if "gestionar_turnos" in request.permisos or "asistencia_de_todas" in request.permisos:
        return base
    return base.filter(actividad__in=Docencia.objects.filter(membresia=request.membresia).values("actividad_id"))


def _reservan(request):
    """Las personas para las que esta cuenta puede reservar."""
    if request.membresia.rol == "adolescente" and not servicios.reglas_actuales().adolescentes_reservan:
        return Persona.objects.none()
    return personas_visibles(request).filter(es_integrante=True, activa=True)


def _con_lugares(turnos):
    return turnos.annotate(ocupados=Count("reservas", filter=Q(reservas__estado="reservada")))


@con_modulo("turnos")
def inicio(request):
    desde = timezone.now() - timedelta(hours=12)
    if _es_personal(request):
        turnos = _con_lugares(_turnos_del_personal(request).filter(inicio__gte=desde))[:100]
        return render(request, "turnos/panel.html", {"turnos": turnos})
    personas = list(_reservan(request))
    ahora = timezone.now()
    return render(request, "turnos/mios.html", {
        "turnos": _con_lugares(Turno.objects.select_related("actividad").filter(
            inicio__gt=ahora, inicio__lte=ahora + timedelta(days=21), cancelado=False))[:100],
        "reservas": Reserva.objects.filter(persona__in=personas, turno__inicio__gte=desde)
        .exclude(estado="cancelada").select_related("turno__actividad", "persona").order_by("turno__inicio"),
        "saldos": [(p, servicios.saldo(p)) for p in personas],
    })


@con_modulo("turnos")
@requiere("gestionar_turnos")
def nuevo(request):
    return formulario(request, TurnoForm(request.POST or None), "Nuevo turno", "turnos", "Crear")


@con_modulo("turnos")
@requiere("configurar")
def reglas(request):
    return formulario(request, ReglasTurnosForm(request.POST or None, instance=servicios.reglas_actuales()),
                      "Reglas de turnos y créditos", "turnos")


@con_modulo("turnos")
def turno(request, pk):
    if _es_personal(request):
        turno = get_object_or_404(_turnos_del_personal(request), pk=pk)
        return render(request, "turnos/lista.html", {
            "turno": turno, "empezando": servicios.horas_para(turno) <= 1,
            "reservas": turno.reservas.exclude(estado="cancelada").select_related("persona"),
        })
    turno = get_object_or_404(Turno.objects.select_related("actividad"), pk=pk)
    reglas = servicios.reglas_actuales()
    filas = []
    for persona in _reservan(request):
        reserva = turno.reservas.filter(persona=persona).exclude(estado="cancelada").first()
        filas.append((persona, reserva, servicios.saldo(persona, timezone.localdate(turno.inicio))))
    return render(request, "turnos/detalle.html", {
        "turno": turno, "filas": filas, "libres": max(0, servicios.lugares(turno)), "reglas": reglas,
        "pierde_si_cancela": servicios.horas_para(turno) < reglas.horas_cancelacion,
        "abierto": not turno.cancelado and servicios.horas_para(turno) >= reglas.horas_reserva
        and servicios.horas_para(turno) > 0,
    })


@require_POST
@con_modulo("turnos")
def reservar(request, pk):
    turno = get_object_or_404(Turno, pk=pk)
    elegida = request.POST.get("persona", "")
    persona = get_object_or_404(_reservan(request), pk=elegida if elegida.isdigit() else 0)
    try:
        reserva = servicios.reservar(turno.pk, persona)
        messages.success(request, "Turno reservado." if reserva.estado == "reservada"
                         else "No quedaban lugares: quedó en la lista de espera.")
    except servicios.NoSePuede as error:
        messages.error(request, str(error))
    return redirect("turno", pk=turno.pk)


@require_POST
@con_modulo("turnos")
def reserva_cancelar(request, pk):
    base = Reserva.objects.all()
    if "gestionar_turnos" not in request.permisos:
        base = base.filter(persona__in=_reservan(request))
    reserva = get_object_or_404(base, pk=pk)
    try:
        recupera = servicios.cancelar_reserva(reserva.pk)
        messages.success(request, "Cancelado. Los créditos volvieron." if recupera
                         else "Cancelado. Como fue fuera de plazo, los créditos no vuelven.")
    except servicios.NoSePuede as error:
        messages.error(request, str(error))
    return redirect("turno", pk=reserva.turno_id)


@require_POST
@con_modulo("turnos")
@requiere("tomar_asistencia")
def reserva_marcar(request, pk):
    reserva = get_object_or_404(Reserva.objects.filter(turno__in=_turnos_del_personal(request)), pk=pk)
    asistencia = request.POST.get("asistencia")
    if asistencia in ("vino", "falto"):
        try:
            servicios.marcar(reserva.pk, asistencia)
        except servicios.NoSePuede as error:
            messages.error(request, str(error))
    return redirect("turno", pk=reserva.turno_id)


@require_POST
@con_modulo("turnos")
@requiere("gestionar_turnos")
def turno_cancelar(request, pk):
    turno = get_object_or_404(Turno, pk=pk)
    servicios.cancelar_turno(turno.pk)
    messages.success(request, "Turno cancelado. Se devolvieron los créditos.")
    return redirect("turnos")


@con_modulo("turnos")
@requiere("gestionar_turnos")
def incluidos(request, pk):
    actividad = get_object_or_404(Actividad, pk=pk)
    instancia = Incluidos.objects.filter(actividad=actividad).first() or Incluidos(actividad=actividad)
    return formulario(request, IncluidosForm(request.POST or None, instance=instancia),
                      f"Créditos incluidos en {actividad}", "actividades")


# --- Créditos -------------------------------------------------------------------------

def _creditos(request, error=None):
    gestiona = "gestionar_cuotas" in request.permisos
    contexto = {"gestiona": gestiona, "con_comprobantes": "comprobantes" in request.institucion.modulos}
    if gestiona:
        contexto["paquetes"] = Paquete.objects.all()
        contexto["pendientes"] = Compra.objects.filter(estado="revision").select_related("persona")
    else:
        if request.membresia.rol in SIN_PAGOS:
            raise PermissionDenied
        personas = personas_que_paga(request).filter(es_integrante=True, activa=True)
        contexto.update({
            "personas": [(p, servicios.saldo(p), servicios.vigentes(p), p.compras.order_by("-cargado")[:5])
                         for p in personas],
            "hay_paquetes": Paquete.objects.filter(activo=True).exists(),
            "form": error or CompraForm(), "datos_de_pago": reglas_de_cobro().datos_de_pago,
        })
    return render(request, "turnos/creditos.html", contexto)


@con_modulo("turnos")
def creditos(request):
    return _creditos(request)


@con_modulo("turnos")
@requiere("gestionar_cuotas")
def paquete_editar(request, pk=None):
    paquete = get_object_or_404(Paquete, pk=pk) if pk else None
    return formulario(request, PaqueteForm(request.POST or None, instance=paquete),
                      "Editar paquete" if paquete else "Nuevo paquete", "creditos")


@require_POST
@con_modulo("turnos")
def comprar(request, pk):
    if request.membresia.rol in SIN_PAGOS or "comprobantes" not in request.institucion.modulos:
        raise PermissionDenied
    persona = get_object_or_404(personas_que_paga(request), pk=pk)
    form = CompraForm(request.POST, request.FILES)
    if not form.is_valid():
        return _creditos(request, error=form)
    try:
        servicios.comprar_con_comprobante(persona, form.cleaned_data["paquete"],
                                          form.cleaned_data["archivo"], request.user)
        messages.success(request, "Recibimos el comprobante. Los créditos se suman cuando lo aprueben.")
    except servicios.NoSePuede as error:
        messages.error(request, str(error))
    return redirect("creditos")


@con_modulo("turnos")
@requiere("gestionar_cuotas")
def vender(request, pk):
    persona = get_object_or_404(Persona, pk=pk)
    form = PaqueteElegido(request.POST or None)
    if request.method == "POST" and form.is_valid():
        servicios.vender_en_secretaria(persona, form.cleaned_data["paquete"], request.user)
        messages.success(request, "Créditos cargados.")
        return redirect("persona", pk=persona.pk)
    return render(request, "formulario.html",
                  {"form": form, "titulo": f"Vender créditos a {persona.nombre}", "boton": "Anotar pago"})


@require_POST
@con_modulo("turnos")
@requiere("gestionar_cuotas")
def compra_resolver(request, pk):
    compra = get_object_or_404(Compra, pk=pk)
    decision = request.POST.get("decision")
    if decision in ("aprobar", "rechazar"):
        try:
            servicios.resolver_compra(compra.pk, decision == "aprobar", request.user,
                                      request.POST.get("motivo", ""))
            messages.success(request, "Listo.")
        except servicios.NoSePuede as error:
            messages.error(request, str(error))
    return redirect("creditos")


@con_modulo("turnos")
def compra_archivo(request, pk):
    base = Compra.objects.filter(archivado=False)
    if "gestionar_cuotas" not in request.permisos:
        if request.membresia.rol in SIN_PAGOS:
            raise PermissionDenied
        base = base.filter(persona__in=personas_que_paga(request))
    return archivos.entregar(get_object_or_404(base, pk=pk).archivo, f"compra-{pk}")
