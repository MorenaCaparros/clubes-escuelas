import json
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from comun.vistas import con_modulo, requiere
from instituciones.middleware import CLAVE_SESION

from . import envio
from .destinatarios import todas_las_familias
from .forms import ComunicadoForm
from .models import Aviso, Suscripcion

TRABAJADOR = Path(settings.BASE_DIR) / "static" / "sw.js"


def trabajador(request):
    """El service worker va en la raíz para poder recibir avisos de todo el sitio."""
    respuesta = HttpResponse(TRABAJADOR.read_text(encoding="utf-8"), content_type="application/javascript")
    respuesta["Cache-Control"] = "no-cache"
    return respuesta


def manifiesto(request):
    iconos = [{"src": f"/static/iconos/icon-{t}.png", "sizes": f"{t}x{t}", "type": "image/png", "purpose": p}
              for p in ("any", "maskable") for t in (192, 512)]
    return JsonResponse({
        "name": settings.NOMBRE_APP, "short_name": settings.NOMBRE_CORTO, "lang": "es-AR",
        "id": "/", "start_url": "/", "scope": "/", "display": "standalone",
        "background_color": "#f2f7f9", "theme_color": "#0b3a57", "icons": iconos,
    }, content_type="application/manifest+json")


@login_required
def avisos(request):
    # Al tocar un aviso en el celular se llega con la institución de la que vino.
    pedida = request.GET.get("institucion", "")
    if pedida.isdigit() and any(m.institucion_id == int(pedida) for m in request.membresias):
        request.session[CLAVE_SESION] = int(pedida)
        return redirect("avisos")
    if request.institucion is None or "avisos" not in request.institucion.modulos:
        return redirect("inicio")
    mios = list(Aviso.objects.filter(usuario=request.user)[:50])
    Aviso.objects.filter(pk__in=[a.pk for a in mios], leido=False).update(leido=True)
    return render(request, "notificaciones/avisos.html", {"avisos": mios})


@con_modulo("avisos")
def comunicar(request):
    if not ({"comunicar", "comunicar_grupo"} & request.permisos):
        raise PermissionDenied
    form = ComunicadoForm(request.POST or None, membresia=None if "comunicar" in request.permisos else request.membresia)
    if request.method == "POST" and form.is_valid():
        form.instance.autor = request.user
        comunicado = form.save()
        cantidad = envio.avisar(
            todas_las_familias(comunicado.actividad), "Nuevo comunicado",
            f"{comunicado.titulo}\n{comunicado.texto}", url="/avisos/", clave=f"comunicado-{comunicado.pk}")
        messages.success(request, f"Comunicado enviado a {cantidad} cuenta(s).")
        return redirect("avisos")
    return render(request, "formulario.html", {"form": form, "titulo": "Nuevo comunicado", "boton": "Enviar"})


@con_modulo("avisos")
def equipo(request):
    return render(request, "notificaciones/equipo.html", {
        "equipos": request.user.suscripciones.all(), "configurado": envio.configurado(),
        "clave_publica": settings.VAPID_PUBLICA,
    })


def _json(request):
    if request.content_type != "application/json":
        return {}
    try:
        datos = json.loads(request.body or b"{}")
    except ValueError:
        return {}
    return datos if isinstance(datos, dict) else {}


@require_POST
@con_modulo("avisos")
def suscribir(request):
    datos = _json(request)
    endpoint = str(datos.get("endpoint", ""))[:1000]
    claves = datos.get("keys") if isinstance(datos.get("keys"), dict) else {}
    if not envio.servicio_valido(endpoint) or not claves.get("p256dh") or not claves.get("auth"):
        return JsonResponse({"error": "Este navegador mandó datos que no se reconocen."}, status=400)
    nueva = not Suscripcion.objects.filter(endpoint=endpoint).exists()
    if nueva and request.user.suscripciones.count() >= envio.MAXIMO_EQUIPOS:
        return JsonResponse({"error": "Ya hay demasiados equipos con avisos. Quitá alguno."}, status=400)
    # Si el equipo era de otra cuenta (cambiaron de usuario en ese celular), pasa a esta.
    Suscripcion.objects.update_or_create(endpoint=endpoint, defaults={
        "usuario": request.user, "p256dh": str(claves["p256dh"])[:200],
        "auth": str(claves["auth"])[:100], "equipo": str(datos.get("equipo", ""))[:120]})
    return JsonResponse({"ok": True})


@require_POST
@login_required
def quitar(request):
    pk = request.POST.get("equipo", "")
    mios = request.user.suscripciones.all()
    if pk.isdigit():
        mios.filter(pk=pk).delete()
        messages.success(request, "Ese equipo ya no recibe avisos.")
        return redirect("equipo")
    mios.filter(endpoint=str(_json(request).get("endpoint", ""))).delete()
    return JsonResponse({"ok": True})


@require_POST
@con_modulo("avisos")
def probar(request):
    llegaron = 0
    if envio.configurado():
        datos = {"titulo": settings.NOMBRE_APP, "cuerpo": "Los avisos funcionan en este equipo.", "url": "/"}
        llegaron = sum(envio.empujar(s, datos) for s in list(request.user.suscripciones.all()))
    if llegaron:
        messages.success(request, f"Aviso de prueba mandado a {llegaron} equipo(s).")
    else:
        messages.error(request, "No llegó a ningún equipo. Activá los avisos en este equipo y probá de nuevo.")
    return redirect("equipo")
