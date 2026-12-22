"""Fija la institución del pedido (adaptado de Foja, estudios/middleware.py)."""

from django.shortcuts import redirect, render

from cuentas import frenos

from . import actual
from .models import Membresia
from .permisos import permisos_de

CLAVE_SESION = "institucion_id"
# Pantallas que se pueden abrir sin pertenecer a ninguna institución.
LIBRES = ("/ingresar/", "/salir/", "/preferencias/", "/seguridad/", "/invitacion/", "/static/", "/sw.js",
          "/manifest.webmanifest", "/avisos/equipo/quitar/")


class InstitucionActual:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.membresia = request.institucion = None
        request.membresias = []
        request.permisos = set()
        if request.user.is_authenticated:
            if (not request.user.segundo_activo and not request.path.startswith(LIBRES)
                    and frenos.exige_segundo_paso(request.user)):
                return redirect("seguridad")
            request.membresias = list(
                Membresia.objects.filter(usuario=request.user, activa=True).select_related("institucion")
            )
            elegida = request.session.get(CLAVE_SESION)
            membresia = next((m for m in request.membresias if m.institucion_id == elegida),
                             request.membresias[0] if request.membresias else None)
            if membresia:
                request.membresia, request.institucion = membresia, membresia.institucion
                request.permisos = set(permisos_de(membresia.rol))
                if membresia.rol == "docente" and membresia.institucion.docentes_comunican:
                    request.permisos.add("comunicar_grupo")
            elif not request.path.startswith(LIBRES):
                return render(request, "instituciones/sin_institucion.html", status=403)
        with actual.activar(request.institucion):
            return self.get_response(request)
