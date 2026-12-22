from django.contrib.auth.models import AbstractUser
from django.db import models


class Usuario(AbstractUser):
    """Una cuenta. El rol depende de la institución: ver instituciones.Membresia."""

    # Accesibilidad: viaja con la cuenta, en cualquier equipo.
    texto_grande = models.BooleanField("letra más grande", default=False)
    alto_contraste = models.BooleanField("alto contraste", default=False)
    modo_simple = models.BooleanField("modo simple: menos botones y más grandes", default=False)
    lectura_voz = models.BooleanField("botón para escuchar la pantalla", default=False)

    # Verificación en dos pasos (ver segundo_paso.py).
    segundo_activo = models.BooleanField("verificación en dos pasos", default=False, editable=False)
    segundo_secreto = models.CharField(max_length=64, blank=True, editable=False)
    segundo_ultimo_paso = models.BigIntegerField(default=0, editable=False)
    segundo_recuperacion = models.JSONField(default=list, blank=True, editable=False)

    def get_session_auth_hash(self):
        # Al encender o apagar el segundo paso se cierran las otras sesiones.
        from django.utils.crypto import salted_hmac
        base = super().get_session_auth_hash()
        return salted_hmac("cuentas.segundo", f"{base}|{int(self.segundo_activo)}").hexdigest()


class IntentoFallido(models.Model):
    usuario = models.CharField(max_length=150)
    equipo = models.CharField(max_length=45)
    cuando = models.DateTimeField(auto_now_add=True, db_index=True)
