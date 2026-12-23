"""Entiende la pregunta y responde sin inteligencia artificial: consultas, guías y preguntas frecuentes.

Si nada alcanza y la institución habilitó la IA, recién ahí se le pregunta a `ia`.
"""

import re
import unicodedata

from django.urls import reverse

from . import consultas, guias, ia

DATOS = {"cuant", "quien", "cuand", "debo", "deuda", "adeud", "saldo", "tiene", "tengo", "venci", "vence"}  # piden un dato
FALTAS = {"falta", "inasi", "ausen", "tarde", "llega", "falto"}
CUOTAS = {"cuota", "debo", "deuda", "adeud", "venci", "vence", "pendi", "saldo", "mora", "pagar"}
ACTIVIDADES = {"activ", "cursa", "inscr", "taller"}
PARTICULAS = {"de", "del", "la", "el", "los", "las", "y", "e", "a", "en", "tiene", "tienen", "cuantas", "cuantos"}


def normalizar(texto):
    sin_tildes = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in sin_tildes if unicodedata.category(c) != "Mn")


def palabras(texto):
    return re.findall(r"[a-z0-9]+", normalizar(texto))


def raiz(palabra):
    return palabra[:5]


def enlace(texto, url_name, *args):
    return {"texto": texto, "url": reverse(url_name, args=args)}


def respuesta(texto, origen, pasos=None, enlaces=None):
    return {"texto": texto, "origen": origen, "pasos": pasos or [], "enlaces": enlaces or []}


# --- personas -------------------------------------------------------------------------------

def _tokens_de(persona):
    return {t for t in palabras(consultas.nombre(persona)) if len(t) >= 3 and t not in PARTICULAS}


def nombradas(pregunta, personas):
    """Las personas cuyo nombre aparece en la pregunta. Solo entre las que puede consultar quien pregunta."""
    dichas = set(palabras(pregunta))
    puntaje = [(len(_tokens_de(p) & dichas), p) for p in personas]
    mejor = max((n for n, _ in puntaje), default=0)
    return [p for n, p in puntaje if n and n == mejor]


def _a_quien(personas):
    nombres = [consultas.nombre(p) for p in personas[:6]]
    if not nombres:
        return respuesta("¿De quién? Escribí su nombre y apellido.", "consulta")
    return respuesta("¿De quién? Escribí el nombre. Podés consultar a: " + ", ".join(nombres) + ".", "consulta")


# --- consultas ------------------------------------------------------------------------------

def _plural(n, uno, varios):
    return f"{n} {uno if n == 1 else varios}"


def _texto_faltas(f):
    lineas = [f"{f['persona']}, en lo que va del año:",
              f"• Ausencias: {f['ausencias']} ({_plural(f['justificadas'], 'justificada', 'justificadas')})",
              f"• Llegadas tarde: {f['tardes']}"]
    if f["permitidas"] is not None:
        if f["quedan"]:
            lineas.append(f"• Se permiten {f['permitidas']} sin justificar: quedan {f['quedan']}.")
        else:
            lineas.append(f"• Se permiten {f['permitidas']} sin justificar y ya se llegó al límite.")
    return "\n".join(lineas)


def _quienes(ctx, pregunta, personas):
    elegidas = nombradas(pregunta, personas)
    if elegidas:
        return elegidas
    todas = list(personas[:6])
    # Quien tiene pocas personas a cargo recibe todas; el personal tiene que decir de quién.
    return todas if not ctx.es_personal and len(todas) <= 5 else None


def consulta_faltas(ctx, pregunta):
    personas = consultas.personas_de_asistencia(ctx)
    if not personas.exists():
        return None
    elegidas = _quienes(ctx, pregunta, personas)
    if elegidas is None or not elegidas:
        return _a_quien([] if ctx.es_personal else list(personas[:6]))
    return respuesta("\n\n".join(_texto_faltas(consultas.faltas(ctx, p)) for p in elegidas[:5]), "consulta",
                     enlaces=[enlace("Ver la asistencia", "asistencia")])


def _linea_cuota(c):
    estado = {"vencida": f"venció el {c['vence']:%d/%m}", "pendiente": f"vence el {c['vence']:%d/%m}",
              "revision": "comprobante en revisión"}[c["estado"]]
    importe = consultas.dinero(c["importe"]) if c["importe"] is not None else "en revisión"
    return f"• {c['actividad']}, {c['periodo']:%B}: {importe} ({estado})"


def consulta_cuotas(ctx, pregunta):
    personas = consultas.personas_de_cuotas(ctx)
    if not personas.exists():
        return None
    elegidas = _quienes(ctx, pregunta, personas)
    if elegidas is None or not elegidas:
        return _a_quien([] if ctx.es_personal else list(personas[:6]))
    partes = []
    for persona in elegidas[:5]:
        datos = consultas.cuotas(ctx, persona)
        if not datos["cuotas"]:
            partes.append(f"{datos['persona']} no tiene cuotas pendientes.")
            continue
        total = f"\nTotal a pagar hoy: {consultas.dinero(datos['total'])}." if datos["total"] else ""
        partes.append(f"Cuotas de {datos['persona']}:\n" + "\n".join(_linea_cuota(c) for c in datos["cuotas"]) + total)
    return respuesta("\n\n".join(partes), "consulta", enlaces=[enlace("Ver las cuotas", "cuotas")])


def consulta_vienen_hoy(ctx, pregunta):
    todas = consultas.vienen_hoy(ctx)
    if todas is None:
        return None
    dichas = set(palabras(pregunta))
    por_nombre = [a for a in todas if {raiz(t) for t in palabras(a["actividad"]) if len(t) > 3} & {raiz(t) for t in dichas}]
    elegidas = por_nombre or todas
    if not elegidas:
        return respuesta("No tenés actividades asignadas.", "consulta")
    partes = []
    for a in elegidas:
        linea = f"{a['actividad']}: vienen {len(a['vienen'])}"
        if a["vienen"]:
            linea += f" ({consultas.lista_corta(a['vienen'])})"
        if a["avisaron"]:
            linea += f". Avisaron que no vienen: {consultas.lista_corta(a['avisaron'])}"
        partes.append(linea + ".")
    return respuesta("\n".join(partes), "consulta", enlaces=[enlace("Pasar lista", "toma", elegidas[0]["pk"])]
                     if len(elegidas) == 1 else [enlace("Ir a Asistencia", "asistencia")])


def consulta_actividades(ctx, pregunta):
    personas = consultas.personas_de_asistencia(ctx) | consultas.personas_de_cuotas(ctx)
    elegidas = _quienes(ctx, pregunta, personas.distinct())
    if not elegidas:
        return None
    partes = []
    for persona in elegidas[:5]:
        actividades = consultas.actividades_de(persona)
        partes.append(f"{consultas.nombre(persona)} está en: {', '.join(actividades)}." if actividades
                      else f"{consultas.nombre(persona)} no está inscripta en ninguna actividad.")
    return respuesta("\n".join(partes), "consulta")


def consultar(ctx, pregunta):
    """None si la pregunta no es una consulta de datos."""
    dichas = {raiz(p) for p in palabras(pregunta)}
    if "hoy" in palabras(pregunta) and dichas & {"viene", "venir", "asist", "vendr", "estan", "estar"}:
        return consulta_vienen_hoy(ctx, pregunta)
    if dichas & {raiz(w) for w in FALTAS}:
        return consulta_faltas(ctx, pregunta)
    if dichas & {raiz(w) for w in CUOTAS}:
        return consulta_cuotas(ctx, pregunta)
    if dichas & ACTIVIDADES:
        return consulta_actividades(ctx, pregunta)
    return None


# --- guías ----------------------------------------------------------------------------------

def mejor_guia(ctx, pregunta):
    dichas = {raiz(p) for p in palabras(pregunta)}
    mejor, puntaje = None, 0
    for guia in guias.para(ctx):
        n = len(dichas & {raiz(c) for c in guia["claves"].split()})
        if n > puntaje:
            mejor, puntaje = guia, n
    return mejor


def de_guia(guia):
    return respuesta(guia["titulo"] + ":", "guia", pasos=guia["pasos"],
                     enlaces=[enlace(t, u) for t, u in guia["enlaces"]])


# --- preguntas frecuentes -------------------------------------------------------------------

def _faq(ctx):
    inst = ctx.institucion
    return [
        ("patio sirve plataforma aplicacion app", f"{inst.nombre} usa esta plataforma para las cuotas, la asistencia, los avisos y los trámites con las familias, todo desde el celular."),
        ("quien ve mis datos privacidad datos privados seguridad informacion", "Cada familia ve solo lo suyo. El personal ve lo que su rol necesita: un docente, solo sus actividades; los pagos solo los ve quien los gestiona. Lo que adjuntás en una falta (por ejemplo un certificado médico) lo ve solo el personal que revisa las faltas."),
        ("cuanto tiempo guardan comprobantes pagos archivo", f"Los comprobantes se ven {inst.dias_comprobantes} días. Después dejan de verse en la app, pero el registro del pago se conserva."),
        ("grabacion audio entrevista guardan borran grabar", "Una entrevista solo se graba si lo permiten la familia y quien entrevista. El audio no lo escucha la familia y se borra a los 30 días; podés pedir que se borre antes."),
        ("olvide perdi contrasena clave recuperar", "Todavía no hay recuperación automática de la clave. Consultá en la secretaría de tu institución."),
        ("instalar app celular pantalla inicio descargar", "En iPhone: abrí la página en Safari, tocá Compartir y «Agregar a inicio». En Android: menú del navegador y «Instalar app». Después se abre como cualquier aplicación."),
    ]


def preguntas_frecuentes(ctx, pregunta):
    dichas = {raiz(p) for p in palabras(pregunta)}
    mejor, puntaje = None, 0
    for claves, texto in _faq(ctx):
        n = len(dichas & {raiz(c) for c in claves.split()})
        if n > puntaje:
            mejor, puntaje = texto, n
    return respuesta(mejor, "faq") if mejor and puntaje >= 2 else None


# --- sugerencias y cierre -------------------------------------------------------------------

def sugerencias(ctx):
    """Botones de ejemplo según el rol y los módulos. No consulta la base: cada pantalla ya hace bastantes."""
    cuotas, asistencia = ctx.tiene("cuotas"), ctx.tiene("asistencia")
    personal_asistencia = asistencia and "tomar_asistencia" in ctx.permisos
    candidatas = [
        ("¿Cuántas faltas tiene?", ctx.rol == "familia" and asistencia),
        ("¿Cuántas faltas tengo?", ctx.rol == "adolescente" and asistencia),
        ("¿Cuánto debo?", ctx.rol == "familia" and cuotas),
        ("¿Cómo subo un comprobante?", ctx.rol == "familia" and ctx.tiene("comprobantes")),
        ("¿Cómo aviso una falta?", ctx.rol == "familia" and asistencia),
        ("¿En qué actividades estoy?", ctx.rol == "adolescente" and (asistencia or cuotas)),
        ("¿Quiénes vienen hoy?", personal_asistencia),
        ("¿Cómo paso lista?", personal_asistencia),
        ("¿Cómo mando un comunicado?", ctx.tiene("avisos") and bool({"comunicar", "comunicar_grupo"} & set(ctx.permisos))),
        ("¿Cómo genero las cuotas?", cuotas and "gestionar_cuotas" in ctx.permisos),
        ("¿Cómo creo una promoción?", cuotas and "gestionar_cuotas" in ctx.permisos),
        ("¿Cómo veo la app más grande?", True),
    ]
    return [texto for texto, ok in candidatas if ok][:4]


def _nombra_a_alguien(ctx, pregunta):
    personas = consultas.personas_de_asistencia(ctx) | consultas.personas_de_cuotas(ctx)
    return bool(nombradas(pregunta, personas.distinct()))


def responder(ctx, pregunta, usar_ia=True):
    pregunta = (pregunta or "").strip()[:300]
    if not pregunta:
        return respuesta("Escribí o dictá tu consulta.", "nada")
    guia = mejor_guia(ctx, pregunta)
    pide_dato = bool({raiz(p) for p in palabras(pregunta)} & DATOS) or _nombra_a_alguien(ctx, pregunta)
    if guia and not pide_dato:
        return de_guia(guia)
    resultado = consultar(ctx, pregunta)
    if resultado is not None:
        return resultado
    if guia:
        return de_guia(guia)
    frecuente = preguntas_frecuentes(ctx, pregunta)
    if frecuente:
        return frecuente
    if usar_ia and ia.disponible(ctx):
        return ia.responder(ctx, pregunta)
    return respuesta("No encontré una respuesta para eso. Probá con una de estas preguntas, o escribila con otras palabras.",
                     "nada")
