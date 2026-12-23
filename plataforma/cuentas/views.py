import time

import segno
from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.signals import user_login_failed
from django.contrib.auth.views import LoginView
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.safestring import mark_safe
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters

from comun.vistas import formulario

from . import frenos, segundo_paso
from .models import Usuario

PENDIENTE = "segundo_paso"
NUEVO = "segundo_paso_nuevo"
VENCE_EN = 5 * 60  # segundos para escribir el código después de la clave
FRENADO = f"Demasiados intentos fallidos. Esperá {frenos.MINUTOS} minutos y probá de nuevo."


class Ingreso(AuthenticationForm):
    error_messages = {
        "invalid_login": "El usuario o la clave no coinciden. Después de varios intentos "
                         "hay que esperar 15 minutos.",
        "inactive": "Esta cuenta está desactivada.",
    }


class Ingresar(LoginView):
    template_name = "cuentas/ingresar.html"
    authentication_form = Ingreso

    def form_valid(self, form):
        usuario = form.get_user()
        if not usuario.segundo_activo:
            return super().form_valid(form)
        # La clave estuvo bien: falta el código. Todavía no hay sesión iniciada.
        self.request.session[PENDIENTE] = {
            "usuario": usuario.pk, "marca": usuario.get_session_auth_hash(),
            "vence": time.time() + VENCE_EN, "destino": self.get_success_url(),
        }
        return redirect("segundo_paso")


def _pendiente(request):
    datos = request.session.get(PENDIENTE)
    if not datos or datos["vence"] < time.time():
        return None, None
    usuario = Usuario.objects.filter(pk=datos["usuario"], is_active=True).first()
    # Si entretanto cambió la clave, hay que empezar de nuevo.
    if not usuario or not constant_time_compare(datos["marca"], usuario.get_session_auth_hash()):
        return None, None
    return usuario, datos


def _fallo(request, usuario):
    # Cuenta para el mismo freno que las claves equivocadas.
    user_login_failed.send(
        sender=__name__, credentials={"username": usuario.username}, request=request,
    )


@never_cache
@sensitive_post_parameters()
def codigo(request):
    usuario, datos = _pendiente(request)
    if not usuario:
        request.session.pop(PENDIENTE, None)
        messages.error(request, "Pasó mucho tiempo. Ingresá de nuevo.")
        return redirect("ingresar")
    error = ""
    if request.method == "POST":
        if frenos.frenado(request, usuario.username):
            error = FRENADO
        else:
            usado = segundo_paso.usar(usuario.pk, request.POST.get("codigo", ""))
            if usado:
                del request.session[PENDIENTE]
                login(request, usuario, backend="cuentas.frenos.IngresoConFreno")
                if usado == "recuperacion":
                    quedan = len(Usuario.objects.get(pk=usuario.pk).segundo_recuperacion)
                    messages.warning(
                        request, f"Usaste un código de recuperación. Te quedan {quedan}.",
                    )
                destino = datos["destino"]
                if not url_has_allowed_host_and_scheme(
                    destino, allowed_hosts={request.get_host()},
                    require_https=request.is_secure(),
                ):
                    destino = settings.LOGIN_REDIRECT_URL
                return redirect(destino)
            _fallo(request, usuario)
            error = (
                FRENADO if frenos.frenado(request, usuario.username)
                else "Ese código no sirve. Probá con el siguiente."
            )
    return render(request, "cuentas/codigo.html", {"error": error, "hora": timezone.now()})


class ClaveForm(forms.Form):
    clave = forms.CharField(
        label="Tu clave", strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )

    def __init__(self, *args, request, **kwargs):
        super().__init__(*args, **kwargs)
        self.request = request

    def clean_clave(self):
        clave, usuario = self.cleaned_data["clave"], self.request.user
        if frenos.frenado(self.request, usuario.username):
            raise forms.ValidationError(FRENADO)
        if not usuario.check_password(clave):
            _fallo(self.request, usuario)
            raise forms.ValidationError("La clave no es correcta.")
        return clave


def _qr(texto):
    """El código como dibujo dentro de la página: no se guarda en ningún lado."""
    return mark_safe(segno.make(texto, error="m").svg_inline(  # noqa: S308
        scale=5, border=4, dark="#000", light="#fff", title="Código QR para la aplicación",
    ))


@login_required
@never_cache
@sensitive_post_parameters()
def seguridad(request):
    usuario = request.user
    if not (settings.SEGUNDO_PASO_DISPONIBLE or usuario.segundo_activo):
        raise Http404  # apagada: como si no existiera (quien ya la activó puede seguir administrándola)
    obligatorio = frenos.exige_segundo_paso(usuario)
    form = ClaveForm(request=request)
    contexto = {}
    accion = request.POST.get("accion")
    nuevo = request.session.get(NUEVO)
    if accion in ("empezar", "quitar"):
        form = ClaveForm(request.POST, request=request)
        if form.is_valid():
            if accion == "empezar" and not usuario.segundo_activo:
                nuevo = request.session[NUEVO] = segundo_paso.nuevo_secreto()
            elif accion == "quitar" and usuario.segundo_activo and not obligatorio:
                segundo_paso.quitar(usuario)
                update_session_auth_hash(request, usuario)
                messages.success(request, "Verificación en dos pasos desactivada.")
                return redirect("seguridad")
    elif accion == "confirmar" and nuevo and not usuario.segundo_activo:
        paso = segundo_paso.verificar(nuevo, request.POST.get("codigo", ""))
        if paso is None:
            contexto["error"] = (
                "Ese código no coincide. Revisá la hora del teléfono y de esta computadora."
            )
        else:
            contexto["codigos"] = segundo_paso.activar(usuario, nuevo, paso)
            update_session_auth_hash(request, usuario)  # las otras sesiones se cierran
            del request.session[NUEVO]
            nuevo = None
    elif accion == "cancelar":
        request.session.pop(NUEVO, None)
        return redirect("seguridad")
    if nuevo and not usuario.segundo_activo:
        direccion = segundo_paso.direccion(nuevo, usuario.username)
        contexto.update(
            secreto=segundo_paso.agrupado(nuevo), direccion=direccion, qr=_qr(direccion),
        )
    return render(request, "cuentas/seguridad.html", {
        "form": form, "obligatorio": obligatorio, "quedan": len(usuario.segundo_recuperacion),
        "activo": usuario.segundo_activo, **contexto,
    })


class PreferenciasForm(forms.ModelForm):
    class Meta:
        model = Usuario
        fields = ["texto_grande", "alto_contraste", "modo_simple", "lectura_voz"]


@login_required
def preferencias(request):
    cuenta = Usuario.objects.get(pk=request.user.pk)
    return formulario(request, PreferenciasForm(request.POST or None, instance=cuenta),
                      "Cómo querés ver la app", "preferencias")
