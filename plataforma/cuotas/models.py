from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

from comun.archivos import ruta_privada
from instituciones.base import DeLaInstitucion


class Actividad(DeLaInstitucion):
    """Lo que cobra cada institución: un curso, un deporte, un taller."""

    nombre = models.CharField(max_length=100)
    descripcion = models.TextField("descripción", blank=True)
    sede = models.ForeignKey("instituciones.Sede", null=True, blank=True, on_delete=models.SET_NULL)
    precio = models.PositiveIntegerField("cuota mensual en pesos", validators=[MaxValueValidator(100_000_000)])
    activa = models.BooleanField("se sigue dictando", default=True)

    class Meta:
        ordering = ["nombre"]
        constraints = [models.UniqueConstraint(fields=["institucion", "nombre"], name="actividad_unica",
                                               violation_error_message="Ya hay una actividad con ese nombre.")]

    def __str__(self):
        return self.nombre


class CambioDePrecio(DeLaInstitucion):
    actividad = models.ForeignKey(Actividad, on_delete=models.CASCADE, related_name="cambios")
    anterior = models.PositiveIntegerField()
    nuevo = models.PositiveIntegerField()
    fecha = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-fecha"]


class Inscripcion(DeLaInstitucion):
    """No se borra al terminar: queda como historial."""

    persona = models.ForeignKey("personas.Persona", on_delete=models.CASCADE, related_name="inscripciones")
    actividad = models.ForeignKey(Actividad, on_delete=models.PROTECT, related_name="inscripciones")
    desde = models.DateField(default=timezone.localdate)
    hasta = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["-desde", "pk"]
        constraints = [models.UniqueConstraint(
            fields=["persona", "actividad"], condition=Q(hasta__isnull=True), name="una_inscripcion_abierta",
            violation_error_message="Ya tiene una inscripción abierta en esa actividad.")]


class Reglas(DeLaInstitucion):
    """Cómo cobra la institución. Una por institución."""

    HERMANOS = [("", "No hacer descuento"), ("otros", "Desde el segundo hermano (el de cuota más alta paga completo)"),
                ("todos", "A todos los hermanos")]
    MORA = [("", "No cobrar recargo"), ("fijo", "Un monto fijo, una sola vez"),
            ("unico", "Un porcentaje, una sola vez"), ("mensual", "Un porcentaje por cada mes de atraso")]
    COMBINAR = [("sumar", "Se suman"), ("mayor", "Vale solo el más grande")]

    dia_vencimiento = models.PositiveSmallIntegerField(
        "día de vencimiento de cada mes", default=10, validators=[MinValueValidator(1), MaxValueValidator(28)])
    hermanos = models.CharField("descuento por hermanos", max_length=10, choices=HERMANOS, blank=True)
    hermanos_porcentaje = models.PositiveSmallIntegerField(
        "porcentaje por hermanos", default=0, validators=[MaxValueValidator(100)])
    anticipado_porcentaje = models.PositiveSmallIntegerField(
        "porcentaje por pago anticipado (0 = no hay)", default=0, validators=[MaxValueValidator(100)])
    anticipado_dia = models.PositiveSmallIntegerField(
        "pagando hasta el día", default=5, validators=[MinValueValidator(1), MaxValueValidator(28)])
    combinar = models.CharField("si corresponden dos descuentos", max_length=10, choices=COMBINAR, default="sumar")
    mora_tipo = models.CharField("recargo por pagar tarde", max_length=10, choices=MORA, blank=True)
    mora_valor = models.PositiveIntegerField(
        "monto o porcentaje del recargo", default=0, validators=[MaxValueValidator(100_000_000)])
    datos_de_pago = models.TextField("dónde transferir (alias, CBU, titular)", blank=True)
    PRORRATEO = [("", "Se cobra el mes entero"),
                 ("dias", "Proporcional a los días que quedan del mes, en el primer mes")]
    prorrateo = models.CharField("si se inscribe a mitad de mes", max_length=10, choices=PRORRATEO, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["institucion"], name="unas_reglas_por_institucion")]


class Cuota(DeLaInstitucion):
    """Guarda precio y reglas del momento en que se generó: cambiarlos después no la toca."""

    inscripcion = models.ForeignKey(Inscripcion, on_delete=models.PROTECT, related_name="cuotas")
    periodo = models.DateField()  # primer día del mes
    base = models.PositiveIntegerField()
    descuento_hermanos = models.PositiveIntegerField(default=0)
    vence = models.DateField()
    anticipado_porcentaje = models.PositiveSmallIntegerField(default=0)
    anticipado_hasta = models.DateField(null=True, blank=True)
    combinar = models.CharField(max_length=10, default="sumar")
    mora_tipo = models.CharField(max_length=10, blank=True)
    mora_valor = models.PositiveIntegerField(default=0)
    anulada = models.BooleanField(default=False)
    promocion = models.CharField(max_length=80, blank=True)
    descuento_promocion = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-periodo", "inscripcion__persona__apellido", "pk"]
        constraints = [models.UniqueConstraint(fields=["inscripcion", "periodo"], name="una_cuota_por_mes")]

    def pago(self, estado):
        # Sobre .all() para aprovechar prefetch_related.
        return next((p for p in self.pagos.all() if p.estado == estado), None)

    def estado(self, hoy=None):
        if self.anulada:
            return "anulada"
        if self.pago("aprobado"):
            return "pagada"
        if self.pago("revision"):
            return "revision"
        return "vencida" if (hoy or timezone.localdate()) > self.vence else "pendiente"


def _ruta_privada(pago, nombre):
    return ruta_privada("comprobantes", pago.institucion_id, nombre)


class Pago(DeLaInstitucion):
    """Un comprobante que mandó la familia, o un pago anotado en secretaría."""

    ESTADOS = [("revision", "En revisión"), ("aprobado", "Aprobado"), ("rechazado", "Rechazado")]

    cuota = models.ForeignKey(Cuota, on_delete=models.CASCADE, related_name="pagos")
    estado = models.CharField(max_length=10, choices=ESTADOS, default="revision")
    importe = models.PositiveIntegerField()
    fecha = models.DateField()  # la que fija descuentos y recargo
    archivo = models.FileField(upload_to=_ruta_privada, blank=True)
    huella = models.CharField(max_length=64, blank=True)
    # Pasado el plazo de la institución deja de verse; el archivo se borra al año (ver `depurar`).
    archivado = models.BooleanField(default=False)
    cargado_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    cargado = models.DateTimeField(default=timezone.now)
    revisado_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                     on_delete=models.SET_NULL, related_name="+")
    revisado = models.DateTimeField(null=True, blank=True)
    motivo = models.CharField("motivo del rechazo", max_length=200, blank=True)

    class Meta:
        ordering = ["cargado", "pk"]
        constraints = [models.UniqueConstraint(
            fields=["cuota"], condition=Q(estado__in=["revision", "aprobado"]), name="un_pago_vivo_por_cuota")]

    def repetido(self):
        """El mismo archivo ya se usó en otro pago de esta institución."""
        return bool(self.huella) and Pago.objects.filter(huella=self.huella).exclude(pk=self.pk).exists()


class Promocion(DeLaInstitucion):
    """Un descuento que decide la institución: automático por fechas, o con un código que usa la familia."""

    nombre = models.CharField(max_length=80)
    porcentaje = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(100)])
    codigo = models.CharField(
        "código (vacío = se aplica sola)", max_length=30, blank=True,
        help_text="Con código, la familia lo escribe en la cuota. Sin código, se aplica sola a las cuotas "
                  "de los meses entre las dos fechas.")
    desde = models.DateField("vale desde", null=True, blank=True)
    hasta = models.DateField("vale hasta", null=True, blank=True)
    actividad = models.ForeignKey(Actividad, null=True, blank=True, on_delete=models.CASCADE, related_name="+",
                                  verbose_name="solo para la actividad")
    activa = models.BooleanField(default=True)

    class Meta:
        ordering = ["-activa", "nombre"]
        constraints = [models.UniqueConstraint(
            fields=["institucion", "codigo"], condition=~Q(codigo=""), name="codigo_de_promocion_unico",
            violation_error_message="Ya hay una promoción con ese código.")]

    def __str__(self):
        return self.nombre
