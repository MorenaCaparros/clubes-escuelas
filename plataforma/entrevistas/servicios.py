"""Reservas, permisos de grabación y archivos. Siempre dentro de la institución activa."""

from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import formats, timezone

from notificaciones.destinatarios import familia_de
from notificaciones.envio import avisar

from . import transcripcion
from .models import Entrevista, Horario, ReglasEntrevistas


class NoSePuede(Exception):
    pass


def reglas_actuales():
    return ReglasEntrevistas.objects.first() or ReglasEntrevistas()


def _cuando(horario):
    return formats.date_format(timezone.localtime(horario.inicio), "d/m H:i")


def _url(entrevista):
    return f"/entrevistas/{entrevista.pk}/"


@transaction.atomic
def reservar(horario_id, persona, usuario, motivo=""):
    horario = Horario.objects.select_for_update().get(pk=horario_id)
    if horario.cancelado or horario.inicio <= timezone.now():
        raise NoSePuede("Ese horario ya no está disponible.")
    try:
        with transaction.atomic():
            entrevista = Entrevista.objects.create(horario=horario, persona=persona, familia=usuario,
                                                   motivo=motivo.strip()[:300])
    except IntegrityError:
        raise NoSePuede("Alguien reservó ese horario recién.")
    avisar([horario.membresia.usuario_id], "Te pidieron una entrevista",
           f"Por {persona.nombre}, el {_cuando(horario)}.", url=_url(entrevista), clave=f"entrevista-{entrevista.pk}")
    return entrevista


def cuentas_de_la_familia(entrevista):
    """Quien reservó; si la citó el personal, todas las cuentas a cargo de la persona."""
    if entrevista.familia_id:
        return {entrevista.familia_id}
    return familia_de([entrevista.persona])


@transaction.atomic
def citar(horario_id, persona, motivo=""):
    """El personal cita a una familia en uno de sus horarios libres."""
    horario = Horario.objects.select_for_update().get(pk=horario_id)
    if horario.cancelado or horario.inicio <= timezone.now():
        raise NoSePuede("Ese horario ya no está disponible.")
    if not familia_de([persona]):
        raise NoSePuede("Esa persona no tiene ninguna cuenta de familia a quien avisarle.")
    try:
        with transaction.atomic():
            entrevista = Entrevista.objects.create(horario=horario, persona=persona, citada=True,
                                                   motivo=motivo.strip()[:300])
    except IntegrityError:
        raise NoSePuede("Ese horario ya está reservado.")
    avisar(cuentas_de_la_familia(entrevista), "Te citaron a una entrevista",
           f"Por {persona.nombre}, el {_cuando(horario)}. Podés cancelarla si no podés ir.",
           url=_url(entrevista), clave=f"entrevista-{entrevista.pk}")
    return entrevista


def borrar_grabacion(entrevista):
    """Saca el audio y la transcripción. Se usa al retirar un permiso o cancelar."""
    if entrevista.audio:
        entrevista.audio.delete(save=False)
    entrevista.audio, entrevista.grabada = "", None
    entrevista.transcripcion, entrevista.estado_transcripcion = "", ""
    entrevista.save(update_fields=["audio", "grabada", "transcripcion", "estado_transcripcion"])


def _viva(pk):
    entrevista = Entrevista.objects.select_for_update().get(pk=pk)
    if entrevista.estado != "reservada":
        raise NoSePuede("Esa entrevista está cancelada.")
    return entrevista


@transaction.atomic
def cancelar(pk, por_la_familia):
    entrevista = _viva(pk)
    horario = entrevista.horario
    if por_la_familia:
        limite = horario.inicio - timedelta(hours=reglas_actuales().horas_cancelacion)
        if timezone.now() > limite:
            raise NoSePuede("Ya pasó el plazo para cancelar. Avisá a la institución.")
    elif entrevista.audio or entrevista.transcripcion:
        raise NoSePuede("Esa entrevista ya tiene una grabación: no se cancela.")
    entrevista.estado = "cancelada"
    entrevista.save(update_fields=["estado"])
    borrar_grabacion(entrevista)
    if not por_la_familia:
        horario.cancelado = True
        horario.save(update_fields=["cancelado"])
    destino = {horario.membresia.usuario_id} if por_la_familia else cuentas_de_la_familia(entrevista)
    avisar(destino, "Se canceló una entrevista", f"La del {_cuando(horario)}.",
           url=_url(entrevista), clave=f"entrevista-baja-{entrevista.pk}")


@transaction.atomic
def cancelar_horario(pk):
    horario = Horario.objects.select_for_update().get(pk=pk)
    reservada = horario.entrevistas.filter(estado="reservada").first()
    if reservada:
        cancelar(reservada.pk, por_la_familia=False)
    horario.cancelado = True
    horario.save(update_fields=["cancelado"])


@transaction.atomic
def permiso(pk, lado, acepta):
    """`lado` es "familia" o "profesional". Retirarlo borra lo grabado."""
    entrevista = _viva(pk)
    if acepta and not reglas_actuales().grabacion:
        raise NoSePuede("La institución no habilitó grabar entrevistas.")
    campo = f"permiso_{lado}"
    setattr(entrevista, campo, (getattr(entrevista, campo) or timezone.now()) if acepta else None)
    entrevista.save(update_fields=[campo])
    if not acepta:
        borrar_grabacion(entrevista)
    elif lado == "profesional" and not entrevista.permiso_familia:
        avisar(cuentas_de_la_familia(entrevista), "Te piden permiso para grabar una entrevista",
               f"La del {_cuando(entrevista.horario)}. Podés decir que no.",
               url=_url(entrevista), clave=f"permiso-{entrevista.pk}")


def puede_grabar(entrevista):
    return (entrevista.estado == "reservada" and entrevista.con_permiso() and reglas_actuales().grabacion
            and timezone.localdate(entrevista.horario.inicio) <= timezone.localdate())


@transaction.atomic
def guardar_audio(pk, archivo):
    entrevista = _viva(pk)
    # Se vuelve a mirar acá: el permiso se pudo retirar mientras se grababa.
    if not puede_grabar(entrevista):
        raise NoSePuede("No se puede guardar: faltan permisos o todavía no es el día.")
    if entrevista.audio:
        raise NoSePuede("Ya hay una grabación. Borrala antes de subir otra.")
    entrevista.audio = archivo
    entrevista.grabada, entrevista.estado_transcripcion = timezone.now(), "pendiente"
    entrevista.save(update_fields=["audio", "grabada", "estado_transcripcion"])
    transcripcion.encolar(entrevista)


def purgar_audios():
    """Borra el audio ya transcripto cuyo plazo venció. La transcripción queda."""
    limite = timezone.now() - timedelta(days=reglas_actuales().dias_audio)
    for entrevista in Entrevista.objects.filter(estado_transcripcion="lista", grabada__lte=limite).exclude(audio=""):
        entrevista.audio.delete(save=False)
        entrevista.save(update_fields=["audio"])
