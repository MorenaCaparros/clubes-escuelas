"""Tareas diarias disparadas desde afuera (Render gratis no programa tareas).

Un servicio de cron (GitHub Actions, cron-job.org) hace un POST una vez por día con la clave en la cabecera
`Authorization: Bearer <clave>`. Sin `PLAT_TAREAS_CLAVE` configurada, la ruta no existe.
"""

import hmac
import logging
from io import StringIO

from django.conf import settings
from django.core.management import call_command
from django.http import Http404, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from notificaciones.management.commands.recordar_vencimientos import recordar

registro = logging.getLogger(__name__)


def _autorizado(request):
    clave = settings.TAREAS_CLAVE
    enviada = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    return bool(clave) and bool(enviada) and hmac.compare_digest(enviada.encode(), clave.encode())


@csrf_exempt
@require_POST
def diarias(request):
    if not settings.TAREAS_CLAVE:
        raise Http404
    if not _autorizado(request):
        registro.warning("Tareas diarias: clave incorrecta")
        return JsonResponse({"error": "no autorizado"}, status=403)
    avisos = recordar()
    call_command("depurar", stdout=StringIO())
    return JsonResponse({"avisos_de_cuotas": avisos, "depuracion": "hecha"})
