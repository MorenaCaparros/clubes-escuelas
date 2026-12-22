"""Créditos y reservas. Siempre dentro de la institución activa."""

import calendar
import hashlib
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.db.models import Q, Sum
from django.utils import timezone

from instituciones.actual import actual_id
from instituciones.models import Institucion
from notificaciones.destinatarios import familia_de
from notificaciones.envio import avisar

from .models import Compra, Incluidos, Lote, Reserva, ReglasTurnos, Turno, Uso


class NoSePuede(Exception):
    pass


def reglas_actuales():
    return ReglasTurnos.objects.first() or ReglasTurnos()


def vigentes(persona, fecha=None):
    fecha = fecha or timezone.localdate()
    return Lote.objects.filter(Q(vence__isnull=True) | Q(vence__gte=fecha), persona=persona, restante__gt=0)


def saldo(persona, fecha=None):
    return vigentes(persona, fecha).aggregate(total=Sum("restante"))["total"] or 0


def acreditar(persona, cantidad, vence, origen, clave):
    if cantidad > 0 and not Lote.objects.filter(clave=clave).exists():
        Lote.objects.create(persona=persona, cantidad=cantidad, restante=cantidad, vence=vence,
                            origen=origen, clave=clave)


def por_cuota(cuota, momento):
    """Entrega los créditos incluidos en una cuota. `momento`: al_generar o al_pagar."""
    if "turnos" not in Institucion.objects.get(pk=actual_id()).modulos:
        return
    reglas = reglas_actuales()
    incluidos = Incluidos.objects.filter(actividad_id=cuota.inscripcion.actividad_id).first()
    if reglas.incluidos_cuando != momento or not incluidos or not incluidos.cantidad:
        return
    persona = cuota.inscripcion.persona
    fin = cuota.periodo.replace(day=calendar.monthrange(cuota.periodo.year, cuota.periodo.month)[1])
    cantidad, vence = incluidos.cantidad, fin
    if reglas.sin_usar == "gracia":
        vence = fin + timedelta(days=reglas.dias_gracia)
    elif reglas.sin_usar == "acumulan":
        # El tope vale solo para lo incluido: a lo comprado no se le recorta nada.
        incluidos_sin_usar = vigentes(persona).filter(clave__startswith="cuota-").aggregate(
            total=Sum("restante"))["total"] or 0
        cantidad, vence = min(cantidad, max(0, reglas.tope - incluidos_sin_usar)), None
    acreditar(persona, cantidad, vence, f"Incluidos en {cuota.inscripcion.actividad} {cuota.periodo:%m/%Y}",
              f"cuota-{cuota.pk}")


def quitar_de_cuota(cuota_id):
    """Una cuota anulada se lleva los créditos que no se hayan usado."""
    # También el total: si no, cancelar una reserva podría devolverle créditos a un lote anulado.
    Lote.objects.filter(clave=f"cuota-{cuota_id}").update(restante=0, cantidad=0)


# --- Reservas -------------------------------------------------------------------------

def _descontar(reserva):
    turno = reserva.turno
    falta = turno.creditos
    # Solo sirven los que siguen vigentes el día del turno; primero los que vencen antes.
    lotes = list(vigentes(reserva.persona, timezone.localdate(turno.inicio)).select_for_update())
    if sum(l.restante for l in lotes) < falta:
        raise NoSePuede(f"No alcanzan los créditos: este turno cuesta {falta}.")
    for lote in lotes:
        usa = min(lote.restante, falta)
        if usa:
            lote.restante -= usa
            lote.save(update_fields=["restante"])
            Uso.objects.create(reserva=reserva, lote=lote, cantidad=usa)
            falta -= usa
    reserva.cobrada = True
    reserva.save(update_fields=["cobrada"])


def _devolver(reserva):
    if not reserva.cobrada:
        return
    for uso in reserva.usos.select_related("lote"):
        lote = Lote.objects.select_for_update().get(pk=uso.lote_id)
        lote.restante = min(lote.cantidad, lote.restante + uso.cantidad)
        lote.save(update_fields=["restante"])
    reserva.usos.all().delete()
    reserva.cobrada = False
    reserva.save(update_fields=["cobrada"])


def _bloquear(turno_id):
    return Turno.objects.select_for_update().select_related("actividad").get(pk=turno_id)


def lugares(turno):
    return turno.cupo - turno.reservas.filter(estado="reservada").count()


def horas_para(turno):
    return (turno.inicio - timezone.now()).total_seconds() / 3600


@transaction.atomic
def reservar(turno_id, persona):
    """Reserva o, si está lleno, anota en la lista de espera. Devuelve la reserva."""
    turno = _bloquear(turno_id)
    reglas = reglas_actuales()
    if turno.cancelado:
        raise NoSePuede("Ese turno se canceló.")
    if horas_para(turno) < reglas.horas_reserva or horas_para(turno) <= 0:
        raise NoSePuede("Ya cerró la reserva de este turno.")
    actual = turno.reservas.filter(persona=persona).exclude(estado="cancelada").first()
    if actual and actual.estado == "reservada":
        raise NoSePuede(f"{persona.nombre} ya tiene este turno.")
    hay_lugar = lugares(turno) > 0
    if not hay_lugar:
        if actual:
            raise NoSePuede(f"{persona.nombre} ya está en la lista de espera.")
        if not reglas.espera:
            raise NoSePuede("No quedan lugares.")
        return Reserva.objects.create(turno=turno, persona=persona, estado="espera")
    reserva = actual or Reserva.objects.create(turno=turno, persona=persona, estado="espera")
    reserva.turno = turno
    _descontar(reserva)  # si no alcanza, la transacción deshace todo
    reserva.estado = "reservada"
    reserva.save(update_fields=["estado"])
    return reserva


def _avisar_reserva(reserva, titulo, texto, clave):
    avisar(familia_de([reserva.persona]), titulo, texto, url=f"/turnos/{reserva.turno_id}/", clave=clave)


def _ocupar_lugar_libre(turno):
    reglas = reglas_actuales()
    en_espera = list(turno.reservas.filter(estado="espera").select_related("persona"))
    if not en_espera or lugares(turno) <= 0 or horas_para(turno) <= 0:
        return
    # Dentro del plazo de cancelación no se anota a nadie solo: no podría arrepentirse sin perder.
    if reglas.espera == "automatica" and horas_para(turno) >= max(reglas.horas_cancelacion, reglas.horas_reserva):
        for reserva in en_espera:
            if lugares(turno) <= 0:
                break
            reserva.turno = turno
            try:
                with transaction.atomic():
                    _descontar(reserva)
                    reserva.estado = "reservada"
                    reserva.save(update_fields=["estado"])
            except NoSePuede:
                reserva.cobrada = False
                continue  # sin créditos: pasa al siguiente
            _avisar_reserva(reserva, "Entraste desde la lista de espera",
                            f"{reserva.persona.nombre} tiene lugar en {turno}.", f"entro-{reserva.pk}")
    elif reglas.espera and horas_para(turno) >= reglas.horas_reserva:
        for reserva in en_espera:
            _avisar_reserva(reserva, "Se liberó un lugar",
                            f"Hay lugar en {turno}. Es para quien reserve primero.",
                            f"lugar-{reserva.pk}-{timezone.now():%Y%m%d%H%M}")


@transaction.atomic
def cancelar_reserva(reserva_id):
    """Devuelve True si se recuperaron los créditos."""
    reserva = Reserva.objects.get(pk=reserva_id)
    turno = _bloquear(reserva.turno_id)
    reserva.refresh_from_db()
    if reserva.estado == "cancelada" or reserva.asistencia or horas_para(turno) <= 0:
        raise NoSePuede("Esa reserva ya no se puede cancelar.")
    estaba_adentro = reserva.estado == "reservada"
    recupera = not estaba_adentro or horas_para(turno) >= reglas_actuales().horas_cancelacion
    if recupera:
        _devolver(reserva)
    reserva.estado = "cancelada"
    reserva.save(update_fields=["estado"])
    if estaba_adentro:
        _ocupar_lugar_libre(turno)
    return recupera


@transaction.atomic
def cancelar_turno(turno_id):
    """Lo cancela la institución: se devuelve todo."""
    turno = _bloquear(turno_id)
    if turno.cancelado:
        return
    turno.cancelado = True
    turno.save(update_fields=["cancelado"])
    for reserva in turno.reservas.exclude(estado="cancelada").select_related("persona"):
        reserva.turno = turno
        _devolver(reserva)
        reserva.estado = "cancelada"
        reserva.save(update_fields=["estado"])
        _avisar_reserva(reserva, "Se canceló un turno",
                        f"Se canceló {turno}. Los créditos de {reserva.persona.nombre} volvieron.",
                        f"cancelado-{reserva.pk}")


@transaction.atomic
def marcar(reserva_id, asistencia):
    reserva = Reserva.objects.get(pk=reserva_id)
    turno = _bloquear(reserva.turno_id)
    reserva.refresh_from_db()
    reserva.turno = turno
    if reserva.estado != "reservada" or horas_para(turno) > 1:
        raise NoSePuede("Se marca desde una hora antes del turno, a quienes reservaron.")
    pierde = asistencia == "vino" or reglas_actuales().falta_pierde
    if pierde and not reserva.cobrada:
        _descontar(reserva)  # se había marcado mal como falta
    elif not pierde:
        _devolver(reserva)
    reserva.asistencia = asistencia
    reserva.save(update_fields=["asistencia"])


# --- Compras --------------------------------------------------------------------------

def _nueva(persona, paquete, **extra):
    return Compra.objects.create(persona=persona, nombre=paquete.nombre, creditos=paquete.creditos,
                                 importe=paquete.precio, dias=paquete.dias, **extra)


def _entregar(compra):
    vence = timezone.localdate() + timedelta(days=compra.dias) if compra.dias else None
    acreditar(compra.persona, compra.creditos, vence, compra.nombre, f"compra-{compra.pk}")


@transaction.atomic
def comprar_con_comprobante(persona, paquete, archivo, usuario):
    if Compra.objects.filter(persona=persona, estado="revision").exists():
        raise NoSePuede("Ya hay una compra en revisión para esta persona.")
    huella = hashlib.sha256()
    for parte in archivo.chunks():
        huella.update(parte)
    return _nueva(persona, paquete, archivo=archivo, huella=huella.hexdigest(), cargado_por=usuario)


@transaction.atomic
def vender_en_secretaria(persona, paquete, usuario):
    compra = _nueva(persona, paquete, estado="aprobada", cargado_por=usuario, revisado_por=usuario)
    _entregar(compra)
    return compra


@transaction.atomic
def resolver_compra(compra_id, aprobar, usuario, motivo=""):
    compra = Compra.objects.select_for_update().get(pk=compra_id)
    if compra.estado != "revision":
        raise NoSePuede("Esa compra ya se revisó.")
    if not aprobar and not motivo.strip():
        raise NoSePuede("Escribí el motivo del rechazo.")
    compra.estado = "aprobada" if aprobar else "rechazada"
    compra.motivo = "" if aprobar else motivo.strip()[:200]
    compra.revisado_por = usuario
    compra.save(update_fields=["estado", "motivo", "revisado_por"])
    if aprobar:
        _entregar(compra)
    avisar(familia_de([compra.persona], solo_pagan=True),
           "Comprobante aprobado" if aprobar else "Comprobante rechazado",
           f"{compra.nombre} de {compra.persona.nombre}." + ("" if aprobar else f" Motivo: {compra.motivo}"),
           url="/creditos/", clave=f"compra-{compra.pk}")
