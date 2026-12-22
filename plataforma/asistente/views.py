from django.http import JsonResponse
from django.shortcuts import render

from comun import seguridad
from comun.vistas import con_modulo

from . import ia, motor
from .consultas import Contexto


@con_modulo("asistente")
def chat(request):
    ctx = Contexto(request)
    pregunta = respuesta = None
    if request.method == "POST":
        pregunta = request.POST.get("texto", "").strip()[:300]
        respuesta = motor.responder(ctx, pregunta)
        if "application/json" in request.headers.get("Accept", ""):
            return JsonResponse(respuesta)
    pagina = render(request, "asistente/chat.html", {
        "pregunta": pregunta, "respuesta": respuesta, "sugerencias": motor.sugerencias(ctx),
        "con_ia": ia.disponible(ctx)})
    # El dictado usa el micrófono; solo en esta pantalla.
    pagina.headers["Permissions-Policy"] = seguridad.PERMISOS.replace("microphone=()", "microphone=(self)")
    return pagina
