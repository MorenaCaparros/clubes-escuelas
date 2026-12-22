"""Avisos dentro de la app y al celular (envío adaptado de Foja, notificaciones/envio.py).

Al celular solo va el nombre de la institución y el título genérico: así no queda ningún
nombre de menor en la pantalla bloqueada ni en los servidores de avisos.
"""

import json
import logging
import threading
from urllib.parse import urlsplit

from django.conf import settings
from django.db import connection, transaction

from instituciones.actual import actual_id
from instituciones.models import Institucion, Membresia

from .models import Aviso, Suscripcion

registro = logging.getLogger(__name__)

# Servicios de avisos de los navegadores. A otra dirección no se le manda nada.
SERVICIOS = (
    "fcm.googleapis.com", "android.googleapis.com", "updates.push.services.mozilla.com",
    "push.apple.com", "notify.windows.com",
)
VIGENCIA = 12 * 3600
MAXIMO_EQUIPOS = 10


def servicio_valido(endpoint):
    partes = urlsplit(endpoint or "")
    anfitrion = (partes.hostname or "").lower()
    return partes.scheme == "https" and any(anfitrion == s or anfitrion.endswith("." + s) for s in SERVICIOS)


def configurado():
    return bool(settings.VAPID_PUBLICA and settings.VAPID_PRIVADA)


def avisar(usuarios, titulo, texto, url="", clave=""):
    """Deja el aviso a cada cuenta y lo empuja a sus equipos. Si el módulo está apagado, nada."""
    institucion = Institucion.objects.get(pk=actual_id())
    if "avisos" not in institucion.modulos:
        return 0
    # Solo cuentas que hoy pertenecen a la institución.
    destinatarios = set(Membresia.objects.filter(
        institucion=institucion, activa=True, usuario_id__in=[u for u in usuarios if u],
    ).values_list("usuario_id", flat=True))
    if clave:
        destinatarios -= set(Aviso.objects.filter(clave=clave).values_list("usuario_id", flat=True))
    if not destinatarios:
        return 0
    Aviso.objects.bulk_create([Aviso(usuario_id=u, titulo=titulo, texto=texto, url=url, clave=clave)
                               for u in destinatarios], ignore_conflicts=True)
    if configurado():
        datos = {"titulo": institucion.nombre, "cuerpo": titulo,
                 "url": f"/avisos/?institucion={institucion.pk}", "etiqueta": clave or None}
        # Recién cuando lo anterior quedó guardado, y sin hacer esperar a quien está usando la app.
        transaction.on_commit(lambda: threading.Thread(target=_empujar_a, args=(destinatarios, datos)).start())
    return len(destinatarios)


def _empujar_a(usuarios, datos):
    try:
        for suscripcion in Suscripcion.objects.filter(usuario_id__in=usuarios):
            empujar(suscripcion, datos)
    finally:
        connection.close()


def empujar(suscripcion, datos):
    """Manda a un equipo. Si el equipo ya no existe, lo borra. True si llegó."""
    from pywebpush import WebPushException, webpush

    if not servicio_valido(suscripcion.endpoint):
        suscripcion.delete()
        return False
    try:
        webpush(
            subscription_info={"endpoint": suscripcion.endpoint,
                               "keys": {"p256dh": suscripcion.p256dh, "auth": suscripcion.auth}},
            data=json.dumps(datos, ensure_ascii=False),
            vapid_private_key=settings.VAPID_PRIVADA,
            vapid_claims={"sub": settings.VAPID_CONTACTO},
            ttl=VIGENCIA,
            timeout=10,
        )
    except WebPushException as error:
        estado = getattr(error.response, "status_code", None)
        if estado in (404, 410):
            suscripcion.delete()
        else:
            registro.warning("Aviso no enviado (%s)", estado)
        return False
    except Exception:
        registro.exception("Aviso no enviado")
        return False
    return True
