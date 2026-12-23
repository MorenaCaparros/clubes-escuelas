"""Qué puede hacer cada rol. El rol es de la membresía, no de la cuenta."""

ROLES = [
    ("direccion", "Dirección"),
    ("administracion", "Administración"),
    ("preceptor", "Preceptor"),
    ("docente", "Docente o profe"),
    ("familia", "Familia o socio adulto"),
    ("adolescente", "Adolescente"),
]
ROLES_DEL_PERSONAL = {"direccion", "administracion", "preceptor", "docente"}

_PERMISOS = {
    "direccion": {"ver_personas", "editar_personas", "invitar", "invitar_personal", "configurar",
                  "gestionar_cuotas",
                  "tomar_asistencia", "asistencia_de_todas", "comunicar", "gestionar_turnos",
                  "gestionar_certificados", "dar_entrevistas", "ver_entrevistas", "cargar_tareas"},
    "administracion": {"ver_personas", "editar_personas", "invitar", "gestionar_cuotas", "comunicar", "gestionar_turnos",
                       "gestionar_certificados", "dar_entrevistas", "cargar_tareas"},
    "preceptor": {"ver_personas", "tomar_asistencia", "asistencia_de_todas", "comunicar", "dar_entrevistas",
                  "cargar_tareas"},
    # Cada docente pasa lista en sus actividades; no ve fichas ni certificados.
    "docente": {"tomar_asistencia", "dar_entrevistas", "cargar_tareas"},
    "familia": set(),
    "adolescente": set(),
}


def permisos_de(rol):
    return _PERMISOS.get(rol, set())
