import secrets

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from comun.archivos import ruta_privada
from instituciones.base import DeLaInstitucion


class Tipo(DeLaInstitucion):
    """Un certificado que ofrece la institución. La clase fija qué se exige para emitirlo.

    Ninguna clase mira deudas salvo "libre deuda", que tiene el texto fijo: así no se puede
    retener otro certificado a quien debe.
    """

    CLASES = [
        ("inscripto", "Exige estar inscripto (alumno regular, socio)"),
        ("asistencia", "Incluye el porcentaje de asistencia"),
        ("libre_deuda", "Libre deuda"),
        ("egreso", "Para quienes ya egresaron"),
        ("otro", "Sin requisitos"),
    ]

    nombre = models.CharField(max_length=80)
    clase = models.CharField("qué se exige", max_length=12, choices=CLASES)
    texto = models.TextField(
        "texto del certificado", blank=True,
        help_text="Se reemplazan {nombre}, {documento}, {institucion}, {actividades}, {asistencia}, "
                  "{egreso} y {fecha}. En el libre deuda el texto es fijo.")
    sale_solo = models.BooleanField(
        "sale solo, sin que nadie lo apruebe", default=False,
        help_text="Sin marcar, una persona de dirección o administración lo revisa antes.")
    activo = models.BooleanField("se puede pedir", default=True)

    class Meta:
        ordering = ["nombre"]
        constraints = [models.UniqueConstraint(fields=["institucion", "nombre"], name="tipo_unico",
                                               violation_error_message="Ya hay un certificado con ese nombre.")]

    def __str__(self):
        return self.nombre


def _codigo():
    return secrets.token_hex(4).upper()


class Certificado(DeLaInstitucion):
    ESTADOS = [("pedido", "En revisión"), ("emitido", "Listo"), ("rechazado", "Rechazado")]

    tipo = models.ForeignKey(Tipo, on_delete=models.PROTECT, related_name="+")
    persona = models.ForeignKey("personas.Persona", on_delete=models.CASCADE, related_name="certificados")
    estado = models.CharField(max_length=10, choices=ESTADOS, default="pedido")
    para = models.CharField("para presentar en (opcional)", max_length=120, blank=True)
    texto = models.TextField(blank=True)  # como quedó al emitirlo
    codigo = models.CharField(max_length=8, default=_codigo)
    motivo = models.CharField(max_length=200, blank=True)
    pedido_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    pedido = models.DateTimeField(default=timezone.now)
    aprobado_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                     on_delete=models.SET_NULL, related_name="+")
    resuelto = models.DateTimeField(null=True, blank=True)
    # Pasado el plazo de la institución deja de verse; se borra al año (ver `depurar`).
    archivado = models.BooleanField(default=False)

    class Meta:
        ordering = ["-pedido", "-pk"]
        constraints = [models.UniqueConstraint(fields=["tipo", "persona"], condition=Q(estado="pedido"),
                                               name="un_pedido_abierto")]


def _ruta(documento, nombre):
    return ruta_privada("documentos", documento.institucion_id, nombre)


class Documento(DeLaInstitucion):
    """Copia de algo ya firmado (título, analítico) para tenerlo a mano, también después de egresar."""

    persona = models.ForeignKey("personas.Persona", on_delete=models.CASCADE, related_name="documentos")
    titulo = models.CharField("qué es", max_length=100)
    archivo = models.FileField("PDF o foto", upload_to=_ruta)
    cargado_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, editable=False,
                                    on_delete=models.SET_NULL, related_name="+")
    cargado = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["-cargado", "-pk"]
