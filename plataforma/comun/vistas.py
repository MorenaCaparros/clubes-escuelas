"""Piezas que comparten las pantallas."""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect, render

from instituciones.permisos import permisos_de


def requiere(*permisos):
    """Exige sesión, institución activa y permisos del rol en esa institución."""

    def decorar(vista):
        @wraps(vista)
        def envuelta(request, *args, **kwargs):
            membresia = getattr(request, "membresia", None)
            if membresia is None or not set(permisos) <= permisos_de(membresia.rol):
                raise PermissionDenied
            return vista(request, *args, **kwargs)

        return login_required(envuelta)

    return decorar


def formulario(request, form, titulo, destino, boton="Guardar"):
    """Alta o edición: guarda si es válido y vuelve a `destino`."""
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect(destino)
    return render(request, "formulario.html", {"form": form, "titulo": titulo, "boton": boton})


def con_modulo(*claves):
    """Con los módulos apagados, la pantalla no existe. Alcanza con que uno esté prendido."""

    def decorar(vista):
        @wraps(vista)
        def envuelta(request, *args, **kwargs):
            if request.institucion is None or not set(claves) & set(request.institucion.modulos):
                raise Http404
            return vista(request, *args, **kwargs)

        return login_required(envuelta)

    return decorar
