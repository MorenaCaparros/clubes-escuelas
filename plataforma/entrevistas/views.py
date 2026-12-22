from datetime import timedelta
from pathlib import Path

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from comun import archivos, seguridad
from comun.vistas import con_modulo, formulario, requiere
from personas.models import Persona, personas_visibles

from . import servicios, transcripcion
from .forms import AudioForm, HorarioForm, ReglasForm
from .models import Entrevista, Horario


def _da(request):
    return "dar_entrevistas" in request.permisos


def _ve_todas(request):
    return "ver_entrevistas" in request.permisos


def _entrevistas(request):
    """Cada una la ven quien la da, quien la pidió y dirección. Nadie más."""
    base = Entrevista.objects.select_related("horario__membresia", "persona")
    if _ve_todas(request):
        return base
    if _da(request):
        return base.filter(horario__membresia=request.membresia)
    if request.membresia.rol != "familia":
        raise PermissionDenied
    visibles = personas_visibles(request)
    return base.filter(Q(familia=request.user) | Q(citada=True), persona__in=visibles)


def _lado(request, entrevista):
    if entrevista.horario.membresia_id == request.membresia.pk:
        return "profesional"
    if request.membresia.rol == "familia" and (entrevista.familia_id == request.user.pk or entrevista.citada):
        return "familia"
    return None


@con_modulo("entrevistas")
def inicio(request):
    servicios.purgar_audios()
    ahora = timezone.now()
    entrevistas = _entrevistas(request).filter(estado="reservada")
    contexto = {
        "proximas": entrevistas.filter(horario__inicio__gte=ahora - timedelta(hours=12)),
        "anteriores": entrevistas.filter(horario__inicio__lt=ahora - timedelta(hours=12))
        .order_by("-horario__inicio")[:20],
        "da": _da(request),
    }
    libres = Horario.objects.filter(cancelado=False, inicio__gt=ahora).exclude(
        entrevistas__estado="reservada")
    if _da(request):
        contexto["libres"] = libres if _ve_todas(request) else libres.filter(membresia=request.membresia)
    else:
        contexto["libres"] = libres.filter(membresia__activa=True)[:60]
    return render(request, "entrevistas/inicio.html", contexto)


@con_modulo("entrevistas")
@requiere("dar_entrevistas")
def horario_nuevo(request):
    return formulario(request, HorarioForm(request.POST or None, membresia=request.membresia),
                      "Publicar horarios para entrevistas", "entrevistas", "Publicar")


@require_POST
@con_modulo("entrevistas")
@requiere("dar_entrevistas")
def horario_quitar(request, pk):
    base = Horario.objects.all()
    if not _ve_todas(request):
        base = base.filter(membresia=request.membresia)
    horario = get_object_or_404(base, pk=pk)
    try:
        servicios.cancelar_horario(horario.pk)
        messages.success(request, "Horario quitado.")
    except servicios.NoSePuede as error:
        messages.error(request, str(error))
    return redirect("entrevistas")


def _a_quien_citar(request):
    """Dirección, administración y preceptor, a cualquiera; un docente, a quienes cursan con él."""
    if "ver_personas" in request.permisos:
        return Persona.objects.filter(es_integrante=True, activa=True)
    return Persona.objects.filter(
        es_integrante=True, activa=True, inscripciones__hasta__isnull=True,
        inscripciones__actividad__docencias__membresia=request.membresia).distinct()


@con_modulo("entrevistas")
@requiere("dar_entrevistas")
def citar(request, pk):
    base = Horario.objects.filter(cancelado=False, inicio__gt=timezone.now()).exclude(
        entrevistas__estado="reservada")
    if not _ve_todas(request):
        base = base.filter(membresia=request.membresia)
    horario = get_object_or_404(base, pk=pk)
    personas = _a_quien_citar(request)
    if request.method == "POST":
        elegida = request.POST.get("persona", "")
        persona = get_object_or_404(personas, pk=elegida if elegida.isdigit() else 0)
        try:
            entrevista = servicios.citar(horario.pk, persona, request.POST.get("motivo", ""))
            messages.success(request, "Entrevista agendada. Se le avisó a la familia.")
            return redirect("entrevista", pk=entrevista.pk)
        except servicios.NoSePuede as error:
            messages.error(request, str(error))
            return redirect("entrevistas")
    return render(request, "entrevistas/citar.html", {"horario": horario, "personas": personas})


@con_modulo("entrevistas")
def pedir(request, pk):
    if request.membresia.rol != "familia":
        raise PermissionDenied
    horario = get_object_or_404(Horario, pk=pk, cancelado=False, inicio__gt=timezone.now())
    personas = personas_visibles(request).filter(es_integrante=True)
    if request.method == "POST":
        elegida = request.POST.get("persona", "")
        persona = get_object_or_404(personas, pk=elegida if elegida.isdigit() else 0)
        try:
            entrevista = servicios.reservar(horario.pk, persona, request.user, request.POST.get("motivo", ""))
            messages.success(request, "Entrevista reservada.")
            return redirect("entrevista", pk=entrevista.pk)
        except servicios.NoSePuede as error:
            messages.error(request, str(error))
            return redirect("entrevistas")
    return render(request, "entrevistas/pedir.html", {"horario": horario, "personas": personas})


@con_modulo("entrevistas")
def entrevista(request, pk):
    entrevista = get_object_or_404(_entrevistas(request), pk=pk)
    lado = _lado(request, entrevista)
    reglas = servicios.reglas_actuales()
    respuesta = render(request, "entrevistas/detalle.html", {
        "e": entrevista, "lado": lado, "reglas": reglas,
        "mi_permiso": getattr(entrevista, f"permiso_{lado}") if lado else None,
        "ve_texto": lado != "familia" or reglas.familia_ve_transcripcion,
        "puede_grabar": lado == "profesional" and not entrevista.audio and servicios.puede_grabar(entrevista),
        "transcribe": transcripcion.disponible(),
    })
    if lado == "profesional":
        # El micrófono se habilita solo en esta pantalla y para quien da la entrevista.
        respuesta.headers["Permissions-Policy"] = seguridad.PERMISOS.replace("microphone=()", "microphone=(self)")
    return respuesta


def _propia(request, pk, lados=("profesional", "familia")):
    entrevista = get_object_or_404(_entrevistas(request), pk=pk)
    lado = _lado(request, entrevista)
    if lado not in lados:
        raise PermissionDenied
    return entrevista, lado


@require_POST
@con_modulo("entrevistas")
def cancelar(request, pk):
    entrevista = get_object_or_404(_entrevistas(request), pk=pk)
    lado = _lado(request, entrevista)
    if lado is None and not _ve_todas(request):
        raise PermissionDenied
    try:
        servicios.cancelar(entrevista.pk, por_la_familia=lado == "familia")
        messages.success(request, "Entrevista cancelada.")
    except servicios.NoSePuede as error:
        messages.error(request, str(error))
        return redirect("entrevista", pk=entrevista.pk)
    return redirect("entrevistas")


@require_POST
@con_modulo("entrevistas")
def permiso(request, pk):
    entrevista, lado = _propia(request, pk)
    decision = request.POST.get("decision")
    if decision in ("acepto", "retiro"):
        try:
            servicios.permiso(entrevista.pk, lado, decision == "acepto")
        except servicios.NoSePuede as error:
            messages.error(request, str(error))
    return redirect("entrevista", pk=entrevista.pk)


@require_POST
@con_modulo("entrevistas")
def grabacion(request, pk):
    entrevista, _ = _propia(request, pk, ("profesional",))
    form = AudioForm(request.POST, request.FILES)
    error = None
    if not form.is_valid():
        error = " ".join(form.errors.get("audio", ["No llegó el audio."]))
    else:
        try:
            servicios.guardar_audio(entrevista.pk, form.cleaned_data["audio"])
        except servicios.NoSePuede as fallo:
            error = str(fallo)
    # El grabador necesita saber si llegó: si no, conserva la grabación para reintentar.
    if request.headers.get("X-Grabador"):
        return HttpResponse(error, status=400, content_type="text/plain; charset=utf-8") if error \
            else HttpResponse(status=204)
    if error:
        messages.error(request, error)
    else:
        messages.success(request, "Grabación guardada.")
    return redirect("entrevista", pk=entrevista.pk)


@con_modulo("entrevistas")
def audio(request, pk):
    # El audio, solo quien da la entrevista y dirección.
    entrevista = get_object_or_404(_entrevistas(request), pk=pk)
    if not (_ve_todas(request) or _lado(request, entrevista) == "profesional"):
        raise Http404
    return archivos.entregar(entrevista.audio, f"entrevista-{pk}")


@require_POST
@con_modulo("entrevistas")
def grabacion_borrar(request, pk):
    entrevista, _ = _propia(request, pk, ("profesional",))
    servicios.borrar_grabacion(entrevista)
    messages.success(request, "Se borraron el audio y la transcripción.")
    return redirect("entrevista", pk=entrevista.pk)


@require_POST
@con_modulo("entrevistas")
def texto(request, pk):
    entrevista, _ = _propia(request, pk, ("profesional",))
    nuevo = request.POST.get("transcripcion", "").strip()
    if entrevista.estado_transcripcion == "lista" and nuevo:
        entrevista.transcripcion = nuevo[:200_000]
        entrevista.save(update_fields=["transcripcion"])
        messages.success(request, "Transcripción corregida.")
    return redirect("entrevista", pk=entrevista.pk)


@con_modulo("entrevistas")
@requiere("configurar")
def reglas(request):
    return formulario(request, ReglasForm(request.POST or None, instance=servicios.reglas_actuales()),
                      "Reglas de entrevistas", "entrevistas")
