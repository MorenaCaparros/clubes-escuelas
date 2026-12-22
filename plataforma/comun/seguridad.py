"""Cabeceras de seguridad (adaptado de Foja, comun/seguridad.py)."""

POLITICA = "; ".join((
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data:",
    "object-src 'none'",
    "base-uri 'self'",
    "frame-ancestors 'none'",
    "form-action 'self'",
))
PERMISOS = ", ".join(f"{f}=()" for f in ("camera", "microphone", "geolocation", "payment", "usb"))


class Cabeceras:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        respuesta = self.get_response(request)
        respuesta.headers.setdefault("Content-Security-Policy", POLITICA)
        respuesta.headers.setdefault("Permissions-Policy", PERMISOS)
        respuesta.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        usuario = getattr(request, "user", None)
        if usuario is not None and usuario.is_authenticated:
            # Datos de menores: que el navegador no guarde copia.
            respuesta.headers.setdefault("Cache-Control", "no-store, private")
        equipo = getattr(request, "cookie_equipo", None)
        if equipo:
            from cuentas import frenos

            frenos.poner_cookie(respuesta, equipo)
        return respuesta
