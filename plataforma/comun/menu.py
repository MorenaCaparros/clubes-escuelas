"""El menú principal. En el celular se ven pocas secciones y el resto va detrás de «Más»."""

# clave, pantalla, ícono, texto, cuándo se ve, cuándo está activa, se oculta en modo simple
def _seccion(request):
    return getattr(getattr(request, "resolver_match", None), "url_name", None) or ""


ITEMS = [
    ("inicio", "inicio", "inicio", "Inicio", lambda c: True, lambda s: s == "inicio", False),
    ("cuotas", "cuotas", "honorarios", "Cuotas", lambda c: c["ve_cuotas"],
     lambda s: "cuota" in s or s in ("revision", "reglas") or "actividad" in s or "promocion" in s, False),
    ("asistencia", "asistencia", "agenda", "Asistencia", lambda c: c["ve_asistencia"],
     lambda s: s in ("asistencia", "toma") or "falta" in s, False),
    ("turnos", "turnos", "plazos", "Turnos", lambda c: c["ve_turnos"],
     lambda s: "turno" in s or s == "creditos" or "paquete" in s, False),
    ("certificados", "certificados", "modelos", "Certificados", lambda c: c["ve_certificados"],
     lambda s: "certificado" in s or "tipo" in s, False),
    ("entrevistas", "entrevistas", "causas", "Entrevistas", lambda c: c["ve_entrevistas"],
     lambda s: "entrevista" in s or "horario" in s, False),
    ("tareas", "tareas", "tareas", "Tareas", lambda c: c["ve_tareas"], lambda s: s.startswith("tarea"), False),
    ("avisos", "avisos", "consultas", "Avisos", lambda c: c["ve_avisos"],
     lambda s: s in ("avisos", "comunicar", "equipo"), False),
    ("asistente", "asistente", "buscar", "Asistente", lambda c: c["ve_asistente"], lambda s: s == "asistente", False),
    ("personas", "personas", "personas", "Personas", lambda c: "ver_personas" in c["puede"],
     lambda s: "persona" in s, False),
    ("sedes", "sedes", "estudio", "Sedes", lambda c: "configurar" in c["puede"], lambda s: "sede" in s, True),
    ("cuentas", "cuentas", "cuenta", "Cuentas", lambda c: "invitar_personal" in c["puede"], lambda s: "cuenta" in s, True),
    ("configuracion", "configuracion", "administrar", "Ajustes", lambda c: "configurar" in c["puede"],
     lambda s: s == "configuracion", True),
]

# Lo que queda siempre a mano en el celular, según el rol. Lo demás va en «Más».
PRIORIDAD = {
    "familia": ["inicio", "asistencia", "cuotas", "tareas", "turnos"],
    "adolescente": ["inicio", "asistencia", "tareas", "avisos"],
    "docente": ["inicio", "asistencia", "avisos", "asistente"],
    "preceptor": ["inicio", "asistencia", "avisos", "personas"],
    "administracion": ["inicio", "cuotas", "personas", "avisos"],
    "direccion": ["inicio", "cuotas", "asistencia", "avisos"],
}
EN_LA_BARRA = 4


def construir(request, contexto):
    seccion = _seccion(request)
    visibles = [i for i in ITEMS if i[4](contexto)]
    quiere = [c for c in PRIORIDAD.get(request.membresia.rol, []) if any(i[0] == c for i in visibles)]
    quiere += [i[0] for i in visibles if i[0] not in quiere]
    fijas = set(quiere[:EN_LA_BARRA]) if len(visibles) > EN_LA_BARRA + 1 else {i[0] for i in visibles}
    menu = []
    for clave, pantalla, icono, texto, _, activa, solo_completo in visibles:
        if clave == "avisos" and contexto.get("sin_leer"):
            texto = f"Avisos ({contexto['sin_leer']})"
        menu.append({"clave": clave, "pantalla": pantalla, "icono": icono, "texto": texto, "activo": activa(seccion),
                     "solo_completo": solo_completo, "fija": clave in fijas})
    return {"menu": menu, "hay_mas": any(not i["fija"] for i in menu),
            "mas_activo": any(not i["fija"] and i["activo"] for i in menu)}
