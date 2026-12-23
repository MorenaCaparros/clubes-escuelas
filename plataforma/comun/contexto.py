from django.conf import settings

from instituciones.modulos import DE_PAGOS, MODULOS, SIN_PAGOS
from notificaciones.models import Aviso

from .menu import construir


def institucion(request):
    inst = getattr(request, "institucion", None)
    if inst is None:
        return {"nombre_app": settings.NOMBRE_APP,
                "segundo_paso_visible": settings.SEGUNDO_PASO_DISPONIBLE or getattr(request.user, "segundo_activo", False)}
    ve_pagos = request.membresia.rol not in SIN_PAGOS
    datos = {
        "nombre_app": settings.NOMBRE_APP,
        "segundo_paso_visible": settings.SEGUNDO_PASO_DISPONIBLE or request.user.segundo_activo,
        "institucion": inst,
        "ve_asistencia": "asistencia" in inst.modulos and request.membresia.rol != "administracion",
        "ve_turnos": "turnos" in inst.modulos,
        "ve_certificados": "certificados" in inst.modulos and request.membresia.rol not in ("preceptor", "docente"),
        "ve_entrevistas": "entrevistas" in inst.modulos and request.membresia.rol != "adolescente",
        "ve_avisos": "avisos" in inst.modulos,
        "ve_asistente": "asistente" in inst.modulos,
        "ve_tareas": "tareas" in inst.modulos and request.membresia.rol != "administracion",
        "sin_leer": Aviso.objects.filter(usuario=request.user, leido=False).count() if "avisos" in inst.modulos else 0,
        "ve_cuotas": ve_pagos and "cuotas" in inst.modulos,
        "puede": {p: True for p in request.permisos},
        "modulos_activos": [(clave, MODULOS[clave]) for clave in MODULOS
                           if clave in inst.modulos and (ve_pagos or clave not in DE_PAGOS)
                           # Con las cuotas ya hay un botón; los comprobantes se mandan desde ahí.
                           and clave != "comprobantes"
                           and not (clave == "asistencia" and request.membresia.rol == "administracion")
                           and not (clave == "certificados" and request.membresia.rol in ("preceptor", "docente"))
                           and not (clave == "entrevistas" and request.membresia.rol == "adolescente")],
    }
    datos.update(construir(request, datos))
    return datos
