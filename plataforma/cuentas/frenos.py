"""Freno a quien prueba claves: después de varios errores hay que esperar.

El tope por cuenta (desde cualquier lado) no frena a los navegadores donde esa persona ya
entró bien: así nadie puede dejarla afuera a propósito equivocándose con su usuario. Es la
"cookie de equipo" que recomienda OWASP (Slow Down Online Guessing Attacks with Device
Cookies). El tope por PC sigue valiendo para todos.
"""

import logging
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.core import signing
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.utils import timezone
from django.utils.crypto import salted_hmac

from .models import IntentoFallido

MINUTOS = 15
ESPERA = timedelta(minutes=MINUTOS)
MAXIMO = 5  # errores con un mismo usuario desde una misma PC
MAXIMO_POR_PC = 20  # errores desde una PC probando distintos usuarios
# Errores con un mismo usuario desde cualquier lado: frena a quien prueba desde muchas IP.
MAXIMO_POR_CUENTA = 30
CONSERVAR = timedelta(days=30)

# Navegadores donde la cuenta ya entró bien. La cookie lleva una huella de cada usuario,
# no el usuario: no deja leer quién entra desde esa PC.
COOKIE_EQUIPO = "equipo_conocido"
DIAS_EQUIPO = 90
CUENTAS_POR_EQUIPO = 5
_SAL = "cuentas.frenos.equipo"

log = logging.getLogger("plataforma.seguridad")


def _equipo(request):
    """La dirección de quien entra. Detrás de un intermediario habrá que leer X-Forwarded-For."""
    return request.META.get("REMOTE_ADDR", "")[:45]


def _nombre(usuario):
    return (usuario or "").strip().casefold()[:150]


def _aplica(request):
    return request is not None  # los comandos no pasan por acá


def _huella(usuario):
    return salted_hmac(_SAL, _nombre(usuario)).hexdigest()[:20]


def _huellas_del_equipo(request):
    valor = request.COOKIES.get(COOKIE_EQUIPO) if request is not None else None
    if not valor:
        return []
    try:
        huellas = signing.loads(valor, salt=_SAL, max_age=DIAS_EQUIPO * 24 * 3600)
    except signing.BadSignature:
        return []
    return [h for h in huellas if isinstance(h, str)] if isinstance(huellas, list) else []


def equipo_conocido(request, usuario):
    return _huella(usuario) in _huellas_del_equipo(request)


def frenado(request, usuario):
    if not _aplica(request):
        return False
    ventana = IntentoFallido.objects.filter(cuando__gt=timezone.now() - ESPERA)
    recientes = ventana.filter(equipo=_equipo(request))
    return (
        recientes.filter(usuario=_nombre(usuario)).count() >= MAXIMO
        or recientes.count() >= MAXIMO_POR_PC
        or (
            not equipo_conocido(request, usuario)
            and ventana.filter(usuario=_nombre(usuario)).count() >= MAXIMO_POR_CUENTA
        )
    )


def desbloquear(usuario=None):
    intentos = IntentoFallido.objects.all()
    if usuario:
        intentos = intentos.filter(usuario=_nombre(usuario))
    return intentos.delete()[0]


def _fallo(sender, credentials, request=None, **kwargs):
    usuario = credentials.get("username")
    # Mientras está frenado no se suma: la espera no se alarga sola.
    if not _aplica(request) or frenado(request, usuario):
        return
    IntentoFallido.objects.filter(
        Q(cuando__lt=timezone.now() - CONSERVAR),
    ).delete()
    IntentoFallido.objects.create(usuario=_nombre(usuario), equipo=_equipo(request))
    if frenado(request, usuario):
        log.warning("Ingreso frenado desde %s", _equipo(request) or "equipo desconocido")


def _ingreso(sender, request, user, **kwargs):
    if _aplica(request):
        IntentoFallido.objects.filter(
            usuario=_nombre(user.get_username()), equipo=_equipo(request),
        ).delete()
        log.info("Ingreso de la cuenta %s desde %s", user.pk, _equipo(request))
        # La cookie la pone comun.seguridad.Cabeceras en la respuesta.
        huella = _huella(user.get_username())
        huellas = [h for h in _huellas_del_equipo(request) if h != huella]
        request.cookie_equipo = signing.dumps(
            [huella, *huellas][:CUENTAS_POR_EQUIPO], salt=_SAL,
        )


def conectar():
    user_login_failed.connect(_fallo, dispatch_uid="freno_fallo")
    user_logged_in.connect(_ingreso, dispatch_uid="freno_ingreso")


def poner_cookie(respuesta, valor):
    respuesta.set_cookie(COOKIE_EQUIPO, valor, max_age=DIAS_EQUIPO * 24 * 3600,
                         secure=settings.SESSION_COOKIE_SECURE, httponly=True, samesite="Lax")


class IngresoConFreno(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        if frenado(request, username):
            raise PermissionDenied  # ni la clave correcta entra hasta que pase la espera
        return super().authenticate(request, username=username, password=password, **kwargs)


def exige_segundo_paso(usuario):
    """Dirección y administración (en cualquier institución) no pueden seguir sin el segundo paso."""
    from instituciones.models import Membresia

    return settings.SEGUNDO_PASO_DISPONIBLE and settings.DOBLE_FACTOR_OBLIGATORIO and Membresia.objects.filter(
        usuario=usuario, activa=True, rol__in=("direccion", "administracion"),
    ).exists()
