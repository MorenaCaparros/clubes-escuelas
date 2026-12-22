"""Pedido y emisión de certificados. Siempre dentro de la institución activa."""

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import formats, timezone

from asistencia.models import Marca
from cuotas.models import Cuota
from instituciones.actual import actual_id
from instituciones.models import Institucion, Membresia
from notificaciones.destinatarios import familia_de
from notificaciones.envio import avisar

from .models import Certificado, Tipo

LIBRE_DEUDA = ("{institucion} certifica que, al {fecha}, {nombre}{documento} no registra cuotas vencidas "
               "pendientes de pago.")

INICIALES = [
    ("Alumno regular o socio activo", "inscripto", True,
     "{institucion} certifica que {nombre}{documento} se encuentra inscripto y concurre a: {actividades}.\n\n"
     "Se extiende el {fecha}."),
    ("Asistencia", "asistencia", True,
     "{institucion} certifica que {nombre}{documento} registra un {asistencia} de asistencia en lo que va "
     "del año.\n\nSe extiende el {fecha}."),
    ("Libre deuda", "libre_deuda", True, LIBRE_DEUDA),
    ("Constancia de egreso", "egreso", False,
     "{institucion} deja constancia de que {nombre}{documento} egresó el {egreso}.\n\n"
     "Se extiende el {fecha}. Esta constancia no reemplaza al título ni al analítico."),
]


class NoSePuede(Exception):
    pass


def tipos_iniciales():
    """Los de arranque, solo si la institución no tiene ninguno. Cada una los cambia."""
    if not Tipo.objects.exists():
        Tipo.objects.bulk_create(
            [Tipo(nombre=n, clase=c, sale_solo=s, texto=t) for n, c, s, t in INICIALES], ignore_conflicts=True)


def _institucion():
    return Institucion.objects.get(pk=actual_id())


def _actividades(persona):
    hoy = timezone.localdate()
    return [i.actividad.nombre for i in persona.inscripciones.select_related("actividad")
            .filter(Q(hasta__isnull=True) | Q(hasta__gte=hoy), desde__lte=hoy)]


def porcentaje_de_asistencia(persona):
    """Días del año en que vino, sobre los días en que se pasó lista. None si no hay listas."""
    marcas = Marca.objects.filter(persona=persona, toma__fecha__year=timezone.localdate().year)
    dias = set(marcas.values_list("toma__fecha", flat=True))
    if not dias:
        return None
    vino = set(marcas.exclude(estado="ausente").values_list("toma__fecha", flat=True))
    return round(100 * len(vino) / len(dias))


def debe(persona):
    vencidas = Cuota.objects.prefetch_related("pagos").filter(
        inscripcion__persona=persona, anulada=False, vence__lt=timezone.localdate())
    return any(c.estado() != "pagada" for c in vencidas)


def por_que_no(tipo, persona):
    """El motivo por el que no corresponde emitirlo, o None."""
    if not tipo.activo:
        return "Ese certificado ya no se ofrece."
    if tipo.clase == "inscripto" and not (persona.activa and _actividades(persona)):
        return "No tiene una inscripción vigente."
    if tipo.clase == "asistencia":
        if "asistencia" not in _institucion().modulos or porcentaje_de_asistencia(persona) is None:
            return "Todavía no hay asistencia cargada este año."
    if tipo.clase == "egreso" and (persona.egreso is None or persona.egreso > timezone.localdate()):
        return "No figura como egresado."
    if tipo.clase == "libre_deuda":
        if "cuotas" not in _institucion().modulos:
            return "La institución no lleva las cuotas en la app."
        if debe(persona):
            return "Hay cuotas vencidas sin pagar o con el comprobante sin aprobar."
    return None


def _fecha(dia):
    return formats.date_format(dia, r"j \d\e F \d\e Y") if dia else ""


def armar_texto(tipo, persona):
    asistencia = porcentaje_de_asistencia(persona) if tipo.clase == "asistencia" else None
    datos = {
        "institucion": _institucion().nombre,
        "nombre": f"{persona.nombre} {persona.apellido}",
        "documento": f", documento {persona.documento}," if persona.documento else "",
        "actividades": ", ".join(_actividades(persona)),
        "asistencia": "" if asistencia is None else f"{asistencia} %",
        "egreso": _fecha(persona.egreso),
        "fecha": _fecha(timezone.localdate()),
    }
    texto = LIBRE_DEUDA if tipo.clase == "libre_deuda" else tipo.texto
    # Reemplazo simple, no str.format: el texto lo escribe una persona.
    for clave, valor in datos.items():
        texto = texto.replace("{" + clave + "}", valor)
    return texto


def _emitir(certificado, usuario=None):
    certificado.estado = "emitido"
    certificado.texto = armar_texto(certificado.tipo, certificado.persona)
    certificado.aprobado_por, certificado.resuelto = usuario, timezone.now()
    certificado.save(update_fields=["estado", "texto", "aprobado_por", "resuelto"])


def _quienes_aprueban():
    return set(Membresia.objects.filter(institucion_id=actual_id(), activa=True,
                                        rol__in=["direccion", "administracion"]).values_list("usuario_id", flat=True))


@transaction.atomic
def pedir(tipo, persona, usuario, para=""):
    motivo = por_que_no(tipo, persona)
    if motivo:
        raise NoSePuede(motivo)
    try:
        with transaction.atomic():
            certificado = Certificado.objects.create(tipo=tipo, persona=persona, pedido_por=usuario,
                                                     para=para.strip()[:120])
    except IntegrityError:
        raise NoSePuede("Ese certificado ya está pedido y en revisión.")
    if tipo.sale_solo:
        _emitir(certificado)
    else:
        avisar(_quienes_aprueban(), "Hay un certificado para revisar", f"{tipo} para {persona.nombre}.",
               url="/certificados/", clave=f"certificado-{certificado.pk}")
    return certificado


@transaction.atomic
def resolver(pk, aprobar, usuario, motivo=""):
    certificado = Certificado.objects.select_for_update().get(pk=pk)
    if certificado.estado != "pedido":
        raise NoSePuede("Ese pedido ya se resolvió.")
    if aprobar:
        impedimento = por_que_no(certificado.tipo, certificado.persona)
        if impedimento:
            raise NoSePuede(impedimento)
        _emitir(certificado, usuario)
    else:
        if not motivo.strip():
            raise NoSePuede("Escribí el motivo del rechazo.")
        certificado.estado, certificado.motivo = "rechazado", motivo.strip()[:200]
        certificado.aprobado_por, certificado.resuelto = usuario, timezone.now()
        certificado.save(update_fields=["estado", "motivo", "aprobado_por", "resuelto"])
    persona = certificado.persona
    cuentas = familia_de([persona], solo_pagan=certificado.tipo.clase == "libre_deuda")
    avisar(cuentas | ({certificado.pedido_por_id} - {None}),
           "Tu certificado está listo" if aprobar else "No se pudo emitir un certificado",
           f"{certificado.tipo} para {persona.nombre}." + ("" if aprobar else f" Motivo: {certificado.motivo}"),
           url=f"/certificados/{certificado.pk}/", clave=f"certificado-listo-{certificado.pk}")
