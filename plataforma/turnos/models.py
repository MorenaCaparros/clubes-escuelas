from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

from comun.archivos import ruta_privada
from instituciones.base import DeLaInstitucion


class ReglasTurnos(DeLaInstitucion):
    ESPERA = [("", "No hay lista de espera"), ("automatica", "Entra solo el primero de la lista"),
              ("avisar", "Se avisa a quienes esperan y entra quien reserve primero")]
    SIN_USAR = [("vencen", "Vencen a fin de mes"), ("gracia", "Vencen unos días después de fin de mes"),
                ("acumulan", "Se acumulan hasta un tope")]
    CUANDO = [("al_pagar", "Cuando la cuota está pagada"), ("al_generar", "Apenas se genera la cuota")]

    horas_reserva = models.PositiveSmallIntegerField(
        "se puede reservar hasta cuántas horas antes", default=1, validators=[MaxValueValidator(168)])
    horas_cancelacion = models.PositiveSmallIntegerField(
        "se puede cancelar sin perder el crédito hasta cuántas horas antes", default=2,
        validators=[MaxValueValidator(168)])
    espera = models.CharField("si el turno está lleno", max_length=12, choices=ESPERA, default="avisar", blank=True)
    falta_pierde = models.BooleanField("quien falta sin cancelar pierde el crédito", default=True)
    adolescentes_reservan = models.BooleanField("los adolescentes con usuario pueden reservar", default=False)
    incluidos_cuando = models.CharField("créditos incluidos en la cuota: se entregan", max_length=12,
                                        choices=CUANDO, default="al_pagar")
    sin_usar = models.CharField("créditos incluidos sin usar", max_length=10, choices=SIN_USAR, default="vencen")
    dias_gracia = models.PositiveSmallIntegerField(
        "días extra después de fin de mes", default=7, validators=[MaxValueValidator(90)])
    tope = models.PositiveSmallIntegerField("tope al acumular", default=8, validators=[MinValueValidator(1)])

    class Meta:
        constraints = [models.UniqueConstraint(fields=["institucion"], name="unas_reglas_de_turnos")]


class Turno(DeLaInstitucion):
    actividad = models.ForeignKey("cuotas.Actividad", on_delete=models.PROTECT, related_name="turnos")
    inicio = models.DateTimeField("día y hora")
    minutos = models.PositiveSmallIntegerField("duración en minutos", default=60,
                                               validators=[MinValueValidator(5), MaxValueValidator(600)])
    cupo = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(500)])
    creditos = models.PositiveSmallIntegerField("créditos que cuesta", default=1,
                                                validators=[MaxValueValidator(50)])
    cancelado = models.BooleanField(default=False, editable=False)

    class Meta:
        ordering = ["inicio", "pk"]
        constraints = [models.UniqueConstraint(fields=["actividad", "inicio"], name="turno_unico")]

    def __str__(self):
        return f"{self.actividad}, {timezone.localtime(self.inicio):%d/%m %H:%M}"


class Reserva(DeLaInstitucion):
    ESTADOS = [("reservada", "Reservado"), ("espera", "En lista de espera"), ("cancelada", "Cancelado")]
    ASISTENCIA = [("", "Sin marcar"), ("vino", "Vino"), ("falto", "Faltó")]

    turno = models.ForeignKey(Turno, on_delete=models.CASCADE, related_name="reservas")
    persona = models.ForeignKey("personas.Persona", on_delete=models.CASCADE, related_name="reservas")
    estado = models.CharField(max_length=10, choices=ESTADOS)
    asistencia = models.CharField(max_length=5, choices=ASISTENCIA, blank=True)
    cobrada = models.BooleanField(default=False)  # si hoy tiene los créditos descontados
    creada = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["creada", "pk"]
        constraints = [models.UniqueConstraint(
            fields=["turno", "persona"], condition=~Q(estado="cancelada"), name="una_reserva_por_turno")]


class Paquete(DeLaInstitucion):
    nombre = models.CharField(max_length=80)
    creditos = models.PositiveSmallIntegerField("cantidad de créditos", validators=[MinValueValidator(1)])
    precio = models.PositiveIntegerField("precio en pesos", validators=[MaxValueValidator(100_000_000)])
    dias = models.PositiveSmallIntegerField("días para usarlos (0 = no vencen)", default=30)
    activo = models.BooleanField("se sigue vendiendo", default=True)

    class Meta:
        ordering = ["creditos", "pk"]

    def __str__(self):
        return f"{self.nombre}: {self.creditos} créditos"


class Lote(DeLaInstitucion):
    """Créditos que entraron juntos y vencen juntos."""

    persona = models.ForeignKey("personas.Persona", on_delete=models.CASCADE, related_name="lotes")
    cantidad = models.PositiveSmallIntegerField()
    restante = models.PositiveSmallIntegerField()
    vence = models.DateField(null=True, blank=True)
    origen = models.CharField(max_length=120)
    clave = models.CharField(max_length=60)  # lo mismo no se acredita dos veces
    creado = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = [models.F("vence").asc(nulls_last=True), "creado", "pk"]
        constraints = [models.UniqueConstraint(fields=["institucion", "clave"], name="lote_una_vez")]


class Uso(DeLaInstitucion):
    reserva = models.ForeignKey(Reserva, on_delete=models.CASCADE, related_name="usos")
    lote = models.ForeignKey(Lote, on_delete=models.CASCADE, related_name="+")
    cantidad = models.PositiveSmallIntegerField()


class Incluidos(DeLaInstitucion):
    """Créditos por mes que vienen con la cuota de una actividad."""

    actividad = models.OneToOneField("cuotas.Actividad", on_delete=models.CASCADE, related_name="incluidos")
    cantidad = models.PositiveSmallIntegerField("créditos por mes (0 = ninguno)", default=0,
                                                validators=[MaxValueValidator(100)])


def _ruta(compra, nombre):
    return ruta_privada("compras", compra.institucion_id, nombre)


class Compra(DeLaInstitucion):
    ESTADOS = [("revision", "En revisión"), ("aprobada", "Aprobada"), ("rechazada", "Rechazada")]

    persona = models.ForeignKey("personas.Persona", on_delete=models.CASCADE, related_name="compras")
    # Copia de lo comprado: cambiar el paquete después no la toca.
    nombre = models.CharField(max_length=80)
    creditos = models.PositiveSmallIntegerField()
    importe = models.PositiveIntegerField()
    dias = models.PositiveSmallIntegerField(default=0)
    estado = models.CharField(max_length=10, choices=ESTADOS, default="revision")
    archivo = models.FileField(upload_to=_ruta, blank=True)
    huella = models.CharField(max_length=64, blank=True)
    cargado_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    cargado = models.DateTimeField(default=timezone.now)
    archivado = models.BooleanField(default=False)  # ver `depurar`
    motivo = models.CharField(max_length=200, blank=True)
    revisado_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                     on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["cargado", "pk"]

    def repetido(self):
        from cuotas.models import Pago

        if not self.huella:
            return False
        return (Compra.objects.filter(huella=self.huella).exclude(pk=self.pk).exists()
                or Pago.objects.filter(huella=self.huella).exists())
