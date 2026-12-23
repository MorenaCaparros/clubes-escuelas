import secrets
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.utils import timezone

from .base import DeLaInstitucion
from .modulos import por_defecto
from .permisos import ROLES

DIAS_INVITACION = 7
ACLARACION_CERTIFICADOS = (
    "Certificado emitido por el sistema de la institución, sin firma manuscrita. Es válido con el código "
    "de verificación impreso: la institución puede confirmarlo con ese código.")


def contraste_con_blanco(color):
    canales = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in canales]
    return 1.05 / (0.2126 * r + 0.7152 * g + 0.0722 * b + 0.05)


def color_legible(color):
    # WCAG AA: el texto blanco sobre el color de la institución tiene que leerse.
    if len(color) == 7 and contraste_con_blanco(color) < 4.5:
        raise ValidationError("Ese color es muy claro: el texto blanco no se lee. Elegí uno más oscuro.")


class Institucion(models.Model):
    class Tipo(models.TextChoices):
        ESCUELA = "escuela", "Escuela"
        CLUB = "club", "Club"
        AMBOS = "ambos", "Escuela y club"

    nombre = models.CharField(max_length=150)
    tipo = models.CharField(max_length=10, choices=Tipo.choices)
    color = models.CharField(
        "color principal", max_length=7, default="#1f4f8a",
        validators=[RegexValidator(r"^#[0-9a-fA-F]{6}$", "Usá el formato #1f4f8a."), color_legible],
    )
    palabra_integrante = models.CharField("cómo llaman a cada integrante", max_length=30, default="alumno")
    palabra_integrantes = models.CharField("en plural", max_length=30, default="alumnos")
    modulos = models.JSONField(default=por_defecto, editable=False)
    acceso_adolescentes = models.BooleanField("los adolescentes pueden tener usuario propio", default=False)
    edad_minima = models.PositiveSmallIntegerField("desde qué edad", default=13)
    docentes_comunican = models.BooleanField(
        "los docentes pueden mandar comunicados a las familias de sus actividades", default=False)
    recordar_cuotas = models.BooleanField(
        "avisar a las familias cuando una cuota está por vencer", default=False,
        help_text="Es un aviso automático, una vez por cuota. Si lo apagás, no se mandan más; "
                  "los que ya salieron no se tocan.")
    dias_recordatorio = models.PositiveSmallIntegerField(
        "cuántos días antes del vencimiento", default=3,
        validators=[MinValueValidator(1), MaxValueValidator(15)],
        help_text="Cambiarlo vale para los próximos avisos, no para los ya enviados.")
    dias_pendientes = models.PositiveSmallIntegerField(
        "cuántos días antes mostrar tareas y exámenes en el inicio", default=3,
        validators=[MinValueValidator(1), MaxValueValidator(30)],
        help_text="En la pantalla de tareas se ve todo lo que viene; en el inicio, solo lo que está por llegar.")
    asistente_ia = models.BooleanField(
        "el asistente puede usar inteligencia artificial", default=False,
        help_text="Sin esto, el asistente responde con guías y consultas propias. Con esto, lo que no entienda se "
                  "consulta a un servicio externo (OpenRouter). Nunca se le envían documentos, fotos ni datos de contacto.")
    faltas_permitidas = models.PositiveSmallIntegerField(
        "faltas sin justificar que se permiten por año", null=True, blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(365)],
        help_text="Opcional. Si lo completás, el asistente puede decir cuántas faltas le quedan a cada persona.")
    dias_comprobantes = models.PositiveSmallIntegerField(
        "días que se ven los comprobantes de pago", default=90,
        validators=[MinValueValidator(30), MaxValueValidator(1095)],
        help_text="Pasado ese plazo dejan de verse en la app, pero se conservan archivados hasta cumplir un año.")
    dias_certificados = models.PositiveSmallIntegerField(
        "días que se ven los certificados emitidos", default=90,
        validators=[MinValueValidator(30), MaxValueValidator(1095)],
        help_text="Pasado ese plazo dejan de verse en la app, pero se conservan archivados hasta cumplir un año.")
    aclaracion_certificados = models.TextField(
        "aclaración al pie de los certificados", blank=True, default=ACLARACION_CERTIFICADOS,
        help_text="Aparece debajo del certificado para que quien lo reciba entienda a qué se refiere "
                  "(por ejemplo, que no lleva firma y cómo comprobarlo). Dejala vacía si firman a mano.")

    class Meta:
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class Membresia(models.Model):
    institucion = models.ForeignKey(Institucion, on_delete=models.CASCADE, related_name="membresias")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="membresias")
    rol = models.CharField(max_length=20, choices=ROLES)
    activa = models.BooleanField(default=True)

    class Meta:
        ordering = ["institucion__nombre", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["institucion", "usuario"], name="una_membresia_por_institucion"),
        ]


class Sede(DeLaInstitucion):
    nombre = models.CharField(max_length=100)
    direccion = models.CharField("dirección", max_length=200, blank=True)

    class Meta:
        ordering = ["nombre"]
        constraints = [models.UniqueConstraint(fields=["institucion", "nombre"], name="sede_unica",
                                               violation_error_message="Ya hay una sede con ese nombre.")]

    def __str__(self):
        return self.nombre


def _codigo():
    return secrets.token_urlsafe(32)


def _vence():
    return timezone.now() + timedelta(days=DIAS_INVITACION)


class Invitacion(models.Model):
    """Enlace de un solo uso para crear una cuenta o sumarla a una institución."""

    institucion = models.ForeignKey(Institucion, on_delete=models.CASCADE, related_name="+")
    persona = models.ForeignKey("personas.Persona", null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    rol = models.CharField(max_length=20, choices=ROLES)
    codigo = models.CharField(max_length=64, unique=True, default=_codigo, editable=False)
    vence = models.DateTimeField(default=_vence, editable=False)
    usada = models.DateTimeField(null=True, blank=True, editable=False)

    def vigente(self):
        return self.usada is None and self.vence > timezone.now()
