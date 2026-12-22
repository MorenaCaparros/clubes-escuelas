"""Operaciones sobre las cuotas. Siempre dentro de la institución activa."""

import calendar
import hashlib
from datetime import date

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from notificaciones.destinatarios import familia_de
from notificaciones.envio import avisar
from personas.models import Persona, Vinculo
from turnos import servicios as creditos

from . import reglas as calculo
from .models import Cuota, Inscripcion, Pago, Promocion, Reglas


class NoSePuede(Exception):
    pass


def reglas_actuales():
    return Reglas.objects.first() or Reglas()


def personas_que_paga(request):
    """Aquellas cuyas cuotas ve esta cuenta. Los adolescentes no ven pagos."""
    if request.membresia.rol == "adolescente":
        return Persona.objects.none()
    a_cargo = Vinculo.objects.filter(tutor__usuario=request.user, puede_pagar=True).values("a_cargo_id")
    return Persona.objects.filter(Q(usuario=request.user) | Q(pk__in=a_cargo))


def cuotas_con_datos():
    return Cuota.objects.select_related("inscripcion__persona", "inscripcion__actividad").prefetch_related("pagos")


@transaction.atomic
def generar(periodo):
    """Crea las cuotas que faltan de un mes. Se puede repetir: no duplica."""
    periodo = periodo.replace(day=1)
    fin = periodo.replace(day=calendar.monthrange(periodo.year, periodo.month)[1])
    reglas = reglas_actuales()
    vigentes = list(Inscripcion.objects.select_related("actividad").filter(
        Q(hasta__isnull=True) | Q(hasta__gte=periodo),
        desde__lte=fin, actividad__activa=True, actividad__precio__gt=0, persona__activa=True))
    totales = {}
    for i in vigentes:
        totales[i.persona_id] = totales.get(i.persona_id, 0) + i.actividad.precio
    con_descuento = calculo.hermanos_con_descuento(
        Vinculo.objects.values_list("tutor_id", "a_cargo_id"), totales, reglas.hermanos)
    ya = set(Cuota.objects.filter(periodo=periodo).values_list("inscripcion_id", flat=True))
    automaticas = list(Promocion.objects.filter(activa=True, codigo="", desde__lte=fin, hasta__gte=periodo))
    nuevas = []
    for i in vigentes:
        if i.pk in ya:
            continue
        base = i.actividad.precio
        if reglas.prorrateo == "dias" and i.desde > periodo:
            base = calculo.proporcional(base, i.desde, fin)
        promo = _mejor(automaticas, i.actividad_id)
        nuevas.append(Cuota(
            inscripcion=i, periodo=periodo, base=base,
            descuento_hermanos=calculo.porcentaje(base, reglas.hermanos_porcentaje)
            if i.persona_id in con_descuento else 0,
            promocion=promo.nombre if promo else "",
            descuento_promocion=calculo.porcentaje(base, promo.porcentaje) if promo else 0,
            vence=periodo.replace(day=reglas.dia_vencimiento),
            anticipado_porcentaje=reglas.anticipado_porcentaje,
            anticipado_hasta=periodo.replace(day=reglas.anticipado_dia) if reglas.anticipado_porcentaje else None,
            combinar=reglas.combinar, mora_tipo=reglas.mora_tipo, mora_valor=reglas.mora_valor,
        ))
    Cuota.objects.bulk_create(nuevas, ignore_conflicts=True)
    for cuota in Cuota.objects.select_related("inscripcion__persona", "inscripcion__actividad").filter(
            periodo=periodo, anulada=False):
        creditos.por_cuota(cuota, "al_generar")
    return len(nuevas)


def _mejor(promociones, actividad_id):
    """La de mayor porcentaje entre las que valen para esa actividad."""
    validas = [p for p in promociones if p.actividad_id in (None, actividad_id)]
    return max(validas, key=lambda p: p.porcentaje, default=None)


@transaction.atomic
def aplicar_codigo(cuota_id, codigo):
    """La familia (o secretaría) escribe un código en una cuota que todavía se puede pagar."""
    cuota = _libre(cuota_id)
    codigo = codigo.strip().upper()
    hoy = timezone.localdate()
    promo = Promocion.objects.filter(activa=True, codigo=codigo).first() if codigo else None
    if promo is None or (promo.desde and hoy < promo.desde) or (promo.hasta and hoy > promo.hasta):
        raise NoSePuede("Ese código no existe o ya no vale.")
    if promo.actividad_id not in (None, cuota.inscripcion.actividad_id):
        raise NoSePuede(f"Ese código vale solo para {promo.actividad}.")
    descuento = calculo.porcentaje(cuota.base, promo.porcentaje)
    if descuento <= cuota.descuento_promocion:
        raise NoSePuede("Esta cuota ya tiene una promoción igual o mejor.")
    cuota.promocion, cuota.descuento_promocion = promo.nombre, descuento
    cuota.save(update_fields=["promocion", "descuento_promocion"])
    return promo


def _libre(cuota_id):
    """La cuota, bloqueada, si todavía admite un pago."""
    cuota = Cuota.objects.select_for_update().get(pk=cuota_id)
    estado = cuota.estado()
    if estado == "pagada":
        raise NoSePuede("Esta cuota ya está pagada.")
    if estado == "revision":
        raise NoSePuede("Ya hay un comprobante en revisión.")
    if estado == "anulada":
        raise NoSePuede("Esta cuota está anulada.")
    return cuota


@transaction.atomic
def enviar_comprobante(cuota_id, archivo, usuario):
    cuota = _libre(cuota_id)
    huella = hashlib.sha256()
    for parte in archivo.chunks():
        huella.update(parte)
    hoy = timezone.localdate()
    return Pago.objects.create(cuota=cuota, importe=calculo.importe(cuota, hoy), fecha=hoy,
                               archivo=archivo, huella=huella.hexdigest(), cargado_por=usuario)


@transaction.atomic
def anotar_pago(cuota_id, fecha, usuario):
    cuota = _libre(cuota_id)
    if fecha > timezone.localdate():
        raise NoSePuede("La fecha del pago no puede ser futura.")
    pago = Pago.objects.create(cuota=cuota, importe=calculo.importe(cuota, fecha), fecha=fecha, estado="aprobado",
                               cargado_por=usuario, revisado_por=usuario, revisado=timezone.now())
    creditos.por_cuota(cuota, "al_pagar")
    return pago


@transaction.atomic
def resolver(pago_id, aprobar, usuario, motivo=""):
    pago = Pago.objects.select_for_update().get(pk=pago_id)
    if pago.estado != "revision":
        raise NoSePuede("Ese comprobante ya se revisó.")
    if not aprobar and not motivo.strip():
        raise NoSePuede("Escribí el motivo del rechazo.")
    pago.estado = "aprobado" if aprobar else "rechazado"
    pago.motivo = "" if aprobar else motivo.strip()[:200]
    pago.revisado_por, pago.revisado = usuario, timezone.now()
    pago.save(update_fields=["estado", "motivo", "revisado_por", "revisado"])
    cuota = pago.cuota
    if aprobar:
        creditos.por_cuota(cuota, "al_pagar")
    persona = cuota.inscripcion.persona
    detalle = f"{cuota.inscripcion.actividad} de {persona.nombre}, {cuota.periodo:%m/%Y}."
    avisar(familia_de([persona], solo_pagan=True) | ({pago.cargado_por_id} - {None}),
           "Comprobante aprobado" if aprobar else "Comprobante rechazado",
           detalle if aprobar else f"{detalle} Motivo: {pago.motivo}",
           url=f"/cuotas/{cuota.pk}/", clave=f"pago-{pago.pk}")


@transaction.atomic
def anular(cuota_id):
    cuota = _libre(cuota_id)
    cuota.anulada = True
    cuota.save(update_fields=["anulada"])
    creditos.quitar_de_cuota(cuota.pk)


def meses_para_generar(hoy=None):
    """El mes pasado, este y los dos que siguen: evita errores de tipeo."""
    hoy = hoy or timezone.localdate()
    base = hoy.year * 12 + hoy.month - 1
    return [date((base + d) // 12, (base + d) % 12 + 1, 1) for d in (-1, 0, 1, 2)]
