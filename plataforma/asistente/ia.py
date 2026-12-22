"""Inteligencia artificial opcional, a través de OpenRouter.

La IA no ve la base de datos. Solo puede pedir lo que ya pueden pedir las consultas de `consultas`,
con los permisos de quien pregunta, y lo que escribe la persona se limpia antes de salir (`sensibles`).
No se guarda ninguna pregunta ni respuesta: solo se cuenta cuántas veces se usó por día.
"""

import json
import logging
import urllib.error
import urllib.request

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import F

from . import consultas, guias
from .models import UsoAsistente
from .sensibles import limpiar

registro = logging.getLogger(__name__)

URL = "https://openrouter.ai/api/v1/chat/completions"
RONDAS = 4

SISTEMA = (
    "Sos el asistente de {app} para «{institucion}». Hablás en español rioplatense, claro, breve y amable, "
    "para personas que usan poco la tecnología. Solo respondés sobre cómo usar la app y sobre los datos que te "
    "devuelven tus herramientas: si no tenés el dato, decilo y no lo inventes. Para explicar cómo hacer algo, "
    "usá `guias_disponibles` y no inventes pasos ni botones. No des consejos médicos ni legales. No pidas ni "
    "repitas documentos de identidad, direcciones ni teléfonos. Quien te escribe tiene el rol «{rol}»."
)

HERRAMIENTAS = [
    {"type": "function", "function": {
        "name": "personas_que_puedo_consultar",
        "description": "Lista las personas (id y nombre) de las que quien pregunta puede ver datos.",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "faltas",
        "description": "Ausencias, justificadas y llegadas tarde de este año de una persona.",
        "parameters": {"type": "object", "properties": {"persona_id": {"type": "integer"}},
                       "required": ["persona_id"]}}},
    {"type": "function", "function": {
        "name": "cuotas_pendientes",
        "description": "Cuotas sin pagar de una persona, con importe y vencimiento.",
        "parameters": {"type": "object", "properties": {"persona_id": {"type": "integer"}},
                       "required": ["persona_id"]}}},
    {"type": "function", "function": {
        "name": "quienes_vienen_hoy",
        "description": "Por actividad, quiénes están inscriptos hoy y quiénes avisaron que no vienen.",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "guias_disponibles",
        "description": "Guías paso a paso que existen en la app para quien pregunta, con sus pasos.",
        "parameters": {"type": "object", "properties": {}}}},
]


def disponible(ctx):
    return bool(ctx.institucion.asistente_ia and settings.OPENROUTER_CLAVE)


def _usadas_hoy(ctx):
    uso = UsoAsistente.objects.filter(usuario=ctx.request.user, dia=ctx.hoy).first()
    return uso.con_ia if uso else 0


def _contar(ctx):
    try:
        with transaction.atomic():
            UsoAsistente.objects.get_or_create(usuario=ctx.request.user, dia=ctx.hoy)
    except IntegrityError:
        pass
    UsoAsistente.objects.filter(usuario=ctx.request.user, dia=ctx.hoy).update(con_ia=F("con_ia") + 1)


def _permitidas(ctx):
    return (consultas.personas_de_asistencia(ctx) | consultas.personas_de_cuotas(ctx)).distinct()


def _ejecutar(ctx, nombre, argumentos):
    """Corre una herramienta. Todo id se valida contra lo que esta persona puede consultar."""
    try:
        if nombre == "personas_que_puedo_consultar":
            return [{"id": p.pk, "nombre": consultas.nombre(p)} for p in _permitidas(ctx)[:50]]
        if nombre == "quienes_vienen_hoy":
            return consultas.vienen_hoy(ctx) or "No tiene actividades asignadas o no puede ver la asistencia."
        if nombre == "guias_disponibles":
            return [{"titulo": g["titulo"], "pasos": g["pasos"]} for g in guias.para(ctx)]
        if nombre in ("faltas", "cuotas_pendientes"):
            persona_id = int(argumentos.get("persona_id"))
            if nombre == "faltas":
                persona = consultas.personas_de_asistencia(ctx).filter(pk=persona_id).first()
                return consultas.faltas(ctx, persona) if persona else "No podés consultar a esa persona."
            persona = consultas.personas_de_cuotas(ctx).filter(pk=persona_id).first()
            return consultas.cuotas(ctx, persona) if persona else "No podés consultar a esa persona."
    except (TypeError, ValueError):
        return "Pedido inválido."
    return "Herramienta desconocida."


def _llamar(cuerpo):
    """El único lugar que sale a internet. Aparte para poder probarlo sin red."""
    pedido = urllib.request.Request(
        URL, data=json.dumps(cuerpo).encode(), method="POST",
        headers={"Authorization": f"Bearer {settings.OPENROUTER_CLAVE}", "Content-Type": "application/json",
                 "X-Title": settings.NOMBRE_APP})
    with urllib.request.urlopen(pedido, timeout=25) as respuesta:
        return json.load(respuesta)


def _serializable(valor):
    return json.dumps(valor, ensure_ascii=False, default=str)


def responder(ctx, pregunta):
    def _r(texto, origen="ia"):
        return {"texto": texto, "origen": origen, "pasos": [], "enlaces": []}

    if _usadas_hoy(ctx) >= settings.ASISTENTE_IA_POR_DIA:
        return _r("Hoy ya usaste el máximo de consultas con inteligencia artificial. Mañana podés seguir.", "nada")
    mensajes = [
        {"role": "system", "content": SISTEMA.format(app=settings.NOMBRE_APP, institucion=ctx.institucion.nombre,
                                                       rol=ctx.rol)},
        {"role": "user", "content": limpiar(pregunta)},
    ]
    _contar(ctx)
    try:
        for _ in range(RONDAS):
            datos = _llamar({
                "model": settings.OPENROUTER_MODELO, "messages": mensajes, "tools": HERRAMIENTAS,
                "max_tokens": 500, "temperature": 0.2,
                # Solo proveedores que declaran no guardar ni entrenar con lo que reciben.
                "provider": {"data_collection": "deny"},
            })
            mensaje = datos["choices"][0]["message"]
            llamadas = mensaje.get("tool_calls") or []
            if not llamadas:
                texto = (mensaje.get("content") or "").strip()
                return _r(texto) if texto else _r("No pude armar una respuesta. Probá con otras palabras.", "nada")
            mensajes.append({"role": "assistant", "content": mensaje.get("content"), "tool_calls": llamadas})
            for llamada in llamadas:
                try:
                    argumentos = json.loads(llamada["function"].get("arguments") or "{}")
                except ValueError:
                    argumentos = {}
                mensajes.append({"role": "tool", "tool_call_id": llamada["id"],
                                 "content": _serializable(_ejecutar(ctx, llamada["function"]["name"], argumentos))})
        return _r("No pude completar la consulta. Probá con una pregunta más simple.", "nada")
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError, IndexError, OSError) as error:
        registro.warning("Falló la consulta de IA: %s", type(error).__name__)
        return _r("En este momento no puedo consultar al asistente inteligente. Probá de nuevo en un rato.", "nada")
