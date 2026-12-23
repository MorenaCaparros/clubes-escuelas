from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from comun.vistas import formulario, requiere
from cuotas import reglas as calculo
from cuotas.servicios import cuotas_con_datos, personas_que_paga
from personas.models import Persona, personas_visibles
from tareas.servicios import de_la_familia

from .actual import activar
from .forms import ConfiguracionForm, CuentaForm, SedeForm
from .middleware import CLAVE_SESION
from .models import Institucion, Invitacion, Membresia, Sede
from .modulos import MODULOS


@login_required
def inicio(request):
    contexto = {"mios": personas_visibles(request)}
    if request.membresia.rol in ("direccion", "administracion"):
        contexto["totales"] = {
            "integrantes": Persona.objects.filter(es_integrante=True, activa=True).count(),
            "cuentas": Membresia.objects.filter(institucion=request.institucion, activa=True).count(),
            "sedes": Sede.objects.count(),
        }
    elif request.membresia.rol in ("familia", "adolescente"):
        return _inicio_de_familia(request, contexto)
    return render(request, "instituciones/inicio.html", contexto)


# (módulo, texto del botón, pantalla, ícono). Los primeros son lo que más se mira; el resto va en «Otras cosas».
ACCESOS = [("asistencia", "Asistencia", "asistencia", "agenda"),
           ("cuotas", "Qué tengo que pagar", "cuotas", "honorarios"),
           ("turnos", "Turnos disponibles", "turnos", "plazos"),
           ("tareas", "Tareas y exámenes", "tareas", "tareas")]
OTROS = [("avisos", "Avisos", "avisos", "consultas"), ("entrevistas", "Entrevistas", "entrevistas", "causas"),
         ("certificados", "Certificados", "certificados", "modelos"), ("asistente", "Asistente", "asistente", "buscar")]


def _inicio_de_familia(request, contexto):
    """Pensado para quien no usa mucha tecnología: botones grandes, lo que viene y después los chicos."""
    hoy = timezone.localdate()
    modulos, rol = request.institucion.modulos, request.membresia.rol

    def visibles(lista):
        return [(t, p, i) for m, t, p, i in lista if m in modulos and not (m == "cuotas" and rol == "adolescente")]

    contexto["accesos"], contexto["otros"] = visibles(ACCESOS), visibles(OTROS)
    contexto["chicos"] = list(contexto["mios"].filter(es_integrante=True)) or list(contexto["mios"])
    if "tareas" in modulos:
        contexto["proximos"] = de_la_familia(list(contexto["mios"].filter(es_integrante=True)), hoy,
                                             request.institucion.dias_pendientes)
    if "cuotas" in modulos and rol == "familia":
        suyas = cuotas_con_datos().filter(inscripcion__persona__in=personas_que_paga(request), anulada=False)
        contexto["para_pagar"] = [(c, calculo.importe(c, hoy), c.estado(hoy)) for c in reversed(list(suyas))
                                  if c.estado(hoy) in ("pendiente", "vencida")]
    return render(request, "instituciones/inicio_familia.html", contexto)


@require_POST
@login_required
def elegir(request, pk):
    if not any(m.institucion_id == pk for m in request.membresias):
        raise Http404
    request.session[CLAVE_SESION] = pk
    return redirect("inicio")


@login_required
def modulo(request, clave):
    if request.institucion is None or clave not in request.institucion.modulos:
        raise Http404  # apagado: como si no existiera
    if MODULOS[clave]["listo"]:
        return redirect(MODULOS[clave]["url"])
    return render(request, "instituciones/modulo.html", {"modulo": MODULOS[clave]})


@requiere("configurar")
def configuracion(request):
    # Una copia aparte: si el formulario falla, la pantalla sigue mostrando lo guardado.
    inst = Institucion.objects.get(pk=request.institucion.pk)
    return formulario(request, ConfiguracionForm(request.POST or None, instance=inst),
                      "Configuración", "configuracion")


@requiere("configurar")
def sedes(request):
    return render(request, "instituciones/sedes.html", {"sedes": Sede.objects.all()})


@requiere("configurar")
def sede_editar(request, pk=None):
    sede = get_object_or_404(Sede, pk=pk) if pk else None
    return formulario(request, SedeForm(request.POST or None, instance=sede),
                      "Editar sede" if sede else "Nueva sede", "sedes")


@requiere("invitar_personal")
def cuentas(request):
    miembros = Membresia.objects.filter(institucion=request.institucion).select_related("usuario")
    return render(request, "instituciones/cuentas.html", {"miembros": miembros})


@require_POST
@requiere("invitar_personal")
def cuenta_baja(request, pk):
    membresia = get_object_or_404(Membresia, pk=pk, institucion=request.institucion)
    if membresia.pk != request.membresia.pk:  # nadie se da de baja a sí mismo
        membresia.activa = False
        membresia.save(update_fields=["activa"])
    return redirect("cuentas")


def _puede_invitar(institucion, persona, rol):
    """Devuelve el motivo si no corresponde invitar con ese rol, o None."""
    if persona is not None and persona.usuario_id:
        return "Esa persona ya tiene cuenta."
    if rol == "adolescente":
        edad = persona.edad() if persona else None
        if not institucion.acceso_adolescentes:
            return "La institución no habilitó usuarios para adolescentes."
        if edad is None or not institucion.edad_minima <= edad < 18:
            return f"Hace falta fecha de nacimiento y tener entre {institucion.edad_minima} y 17 años."
    if rol == "familia" and persona is not None and persona.edad() is not None and persona.edad() < 18:
        return "Es menor de edad: invitá a su tutor."
    return None


@require_POST
@requiere("invitar")
def invitar(request):
    rol = request.POST.get("rol", "")
    persona_id = request.POST.get("persona", "")
    persona = get_object_or_404(Persona, pk=persona_id) if persona_id.isdigit() else None
    permitidos = ["familia", "adolescente"]
    if "invitar_personal" in request.permisos:
        permitidos += ["direccion", "administracion", "preceptor", "docente"]
    if rol not in permitidos or (rol in ("familia", "adolescente") and persona is None):
        motivo = "No podés invitar con ese rol."
    else:
        motivo = _puede_invitar(request.institucion, persona, rol)
    if motivo:
        return render(request, "instituciones/invitacion_creada.html", {"error": motivo}, status=400)
    invitacion = Invitacion.objects.create(institucion=request.institucion, persona=persona, rol=rol)
    enlace = request.build_absolute_uri(f"/invitacion/{invitacion.codigo}/")
    return render(request, "instituciones/invitacion_creada.html", {"enlace": enlace})


def aceptar(request, codigo):
    invitacion = get_object_or_404(Invitacion, codigo=codigo)
    if not invitacion.vigente():
        return render(request, "instituciones/invitacion.html", {"vencida": True}, status=410)
    nueva = not request.user.is_authenticated
    form = None
    if nueva:
        form = CuentaForm(request.POST or None)
    error = None
    if request.method == "POST" and (form is None or form.is_valid()):
        with transaction.atomic(), activar(invitacion.institucion_id):
            invitacion = Invitacion.objects.select_for_update().get(pk=invitacion.pk)
            persona = Persona.objects.select_for_update().get(pk=invitacion.persona_id) if invitacion.persona_id else None
            error = (None if invitacion.vigente() else "La invitación ya se usó.") or _puede_invitar(
                invitacion.institucion, persona, invitacion.rol)
            if not error and not nueva and Membresia.objects.filter(
                    institucion=invitacion.institucion, usuario=request.user, activa=True).exists():
                error = "Tu cuenta ya pertenece a esta institución."
            if not error:
                usuario = form.save() if nueva else request.user
                Membresia.objects.update_or_create(
                    institucion=invitacion.institucion, usuario=usuario,
                    defaults={"rol": invitacion.rol, "activa": True})
                if persona:
                    Persona.objects.filter(usuario=usuario).exclude(pk=persona.pk).update(usuario=None)
                    persona.usuario = usuario
                    persona.save(update_fields=["usuario"])
                invitacion.usada = timezone.now()
                invitacion.save(update_fields=["usada"])
        if not error:
            if nueva:
                login(request, usuario, backend="cuentas.frenos.IngresoConFreno")
            request.session[CLAVE_SESION] = invitacion.institucion_id
            return redirect("inicio")
    return render(request, "instituciones/invitacion.html",
                  {"form": form, "invitacion": invitacion, "error": error})
