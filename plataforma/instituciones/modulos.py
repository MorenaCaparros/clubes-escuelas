"""Módulos que cada institución prende o apaga. `listo` indica si ya está construido."""

MODULOS = {
    "cuotas": {"nombre": "Cuotas y promociones", "requiere": [], "listo": True, "url": "cuotas"},
    "comprobantes": {"nombre": "Pago con comprobante", "requiere": ["cuotas"], "listo": True, "url": "cuotas"},
    "asistencia": {"nombre": "Asistencia", "requiere": [], "listo": True, "url": "asistencia"},
    "avisos": {"nombre": "Avisos", "requiere": [], "listo": True, "url": "avisos"},
    "turnos": {"nombre": "Turnos con créditos", "requiere": [], "listo": True, "url": "turnos"},
    "certificados": {"nombre": "Certificados", "requiere": [], "listo": True, "url": "certificados"},
    "entrevistas": {"nombre": "Entrevistas", "requiere": [], "listo": True, "url": "entrevistas"},
    "tareas": {"nombre": "Tareas y exámenes", "requiere": [], "listo": True, "url": "tareas"},
    "asistente": {"nombre": "Asistente", "requiere": [], "listo": True, "url": "asistente"},
}


# Lo que tiene que ver con plata no se muestra a docentes ni adolescentes.
DE_PAGOS = {"cuotas", "comprobantes"}
SIN_PAGOS = {"docente", "preceptor", "adolescente"}


def por_defecto():
    return ["cuotas", "comprobantes", "asistencia"]


def con_dependencias(elegidos):
    """Los elegidos más lo que necesitan, en el orden del catálogo."""
    activos = set()

    def sumar(clave):
        activos.add(clave)
        for otro in MODULOS[clave]["requiere"]:
            sumar(otro)

    for clave in elegidos:
        sumar(clave)
    return [clave for clave in MODULOS if clave in activos]
