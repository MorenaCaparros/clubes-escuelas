"""Pasa el audio a texto en este mismo servidor, con Whisper. El audio no sale a ningún servicio."""

import importlib.util
import logging
import threading

from django.conf import settings
from django.db import connection, transaction

from instituciones.actual import activar, actual_id
from notificaciones.envio import avisar

from .models import Entrevista

registro = logging.getLogger(__name__)
_turno = threading.Lock()  # de a una: el modelo ocupa bastante memoria
_modelo = None


def disponible():
    return importlib.util.find_spec("faster_whisper") is not None


def texto_de(ruta):
    global _modelo
    from faster_whisper import WhisperModel

    if _modelo is None:
        _modelo = WhisperModel(settings.WHISPER_MODELO, device="cpu", compute_type="int8")
    tramos, _ = _modelo.transcribe(ruta, language="es", vad_filter=True)
    renglones = [f"[{int(t.start) // 60:02d}:{int(t.start) % 60:02d}] {t.text.strip()}" for t in tramos]
    return "\n".join(renglones) or "(No se escuchó nada que se pueda transcribir.)"


def encolar(entrevista):
    if settings.TRANSCRIBIR_AL_SUBIR and disponible():
        institucion, pk = actual_id(), entrevista.pk

        def trabajo():
            try:
                procesar(institucion, pk)
            finally:
                connection.close()

        transaction.on_commit(lambda: threading.Thread(target=trabajo, daemon=True).start())


def procesar(institucion_id, pk, reintentar=False):
    """Transcribe una grabación en espera. True si quedó lista."""
    estados = ["pendiente", "procesando", "error"] if reintentar else ["pendiente"]
    with activar(institucion_id), _turno:
        if not Entrevista.objects.filter(pk=pk, estado_transcripcion__in=estados).exclude(audio="").update(
                estado_transcripcion="procesando"):
            return False
        entrevista = Entrevista.objects.get(pk=pk)
        nombre = entrevista.audio.name
        # Solo se escribe si el audio sigue siendo el mismo: si retiraron el permiso, se descarta.
        vigente = Entrevista.objects.filter(pk=pk, audio=nombre, estado_transcripcion="procesando")
        try:
            texto = texto_de(entrevista.audio.path)
        except Exception:
            registro.exception("No se pudo transcribir la entrevista %s", pk)
            vigente.update(estado_transcripcion="error")
            return False
        if not vigente.update(transcripcion=texto, estado_transcripcion="lista"):
            return False
        avisar([entrevista.horario.membresia.usuario_id], "La transcripción está lista",
               "Revisala y corregí lo que haga falta.", url=f"/entrevistas/{pk}/", clave=f"texto-{pk}")
        return True
