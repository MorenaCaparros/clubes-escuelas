from django import forms
from django.utils import timezone

from comun import archivos
from instituciones.models import Sede
from notificaciones.destinatarios import familia_de
from notificaciones.envio import avisar

from .models import Actividad, CambioDePrecio, Cuota, Inscripcion, Promocion, Reglas


class ActividadForm(forms.ModelForm):
    confirmo = forms.BooleanField(label="Entendido, cambiar el precio", required=False)

    class Meta:
        model = Actividad
        fields = ["nombre", "descripcion", "sede", "precio", "activa"]
        widgets = {"descripcion": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, cobra=True, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["sede"].queryset = Sede.objects.all()
        self.precio_anterior = self.instance.precio if self.instance.pk else None
        if not cobra:
            # Sin el módulo de cuotas no se pide precio: se conserva el que hubiera.
            del self.fields["precio"], self.fields["confirmo"]
        elif self.precio_anterior is None:
            del self.fields["confirmo"]
        else:
            self.fields["precio"].help_text = (
                "Si lo cambiás, las cuotas ya generadas conservan su valor. "
                "El nuevo vale para las que se generen desde ahora.")

    def clean(self):
        datos = super().clean()
        precio = datos.get("precio")
        if "confirmo" in self.fields and precio is not None and precio != self.precio_anterior \
                and not datos.get("confirmo"):
            generadas = Cuota.objects.filter(inscripcion__actividad=self.instance, anulada=False).count()
            inscriptos = self.instance.inscripciones.filter(hasta__isnull=True).count()
            self.add_error("confirmo", (
                f"Vas a cambiar el precio de ${self.precio_anterior} a ${precio}. "
                f"Cuotas ya generadas que no cambian: {generadas}. "
                f"Inscripciones abiertas, cuyas familias van a ver el aviso: {inscriptos}. "
                "Marcá la casilla y guardá de nuevo."))
        return datos

    def save(self, commit=True):
        if self.instance.precio is None:
            self.instance.precio = 0
        actividad = super().save(commit)
        if self.precio_anterior is not None and actividad.precio != self.precio_anterior:
            cambio = CambioDePrecio.objects.create(
                actividad=actividad, anterior=self.precio_anterior, nuevo=actividad.precio)
            inscriptos = list(actividad.inscripciones.filter(hasta__isnull=True).values_list("persona_id", flat=True))
            avisar(familia_de(inscriptos, solo_pagan=True), "Cambió un precio",
                   f"{actividad}: de ${cambio.anterior} a ${cambio.nuevo} por mes. Las cuotas ya generadas no cambian.",
                   url="/cuotas/", clave=f"precio-{cambio.pk}")
        return actividad


class InscripcionForm(forms.ModelForm):
    class Meta:
        model = Inscripcion
        fields = ["actividad", "desde"]
        widgets = {"desde": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *args, persona, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.persona = persona
        self.fields["actividad"].queryset = Actividad.objects.filter(activa=True)

    def clean_actividad(self):
        actividad = self.cleaned_data["actividad"]
        if self.instance.persona.inscripciones.filter(actividad=actividad, hasta__isnull=True).exists():
            raise forms.ValidationError("Ya tiene una inscripción abierta en esa actividad.")
        return actividad


class ReglasForm(forms.ModelForm):
    class Meta:
        model = Reglas
        fields = ["dia_vencimiento", "hermanos", "hermanos_porcentaje", "anticipado_porcentaje",
                  "anticipado_dia", "combinar", "mora_tipo", "mora_valor", "prorrateo", "datos_de_pago"]
        widgets = {"datos_de_pago": forms.Textarea(attrs={"rows": 3})}

    def clean(self):
        datos = super().clean()
        if datos.get("hermanos") and not datos.get("hermanos_porcentaje"):
            self.add_error("hermanos_porcentaje", "Poné de cuánto es el descuento.")
        if datos.get("anticipado_porcentaje") and \
                (datos.get("anticipado_dia") or 0) > (datos.get("dia_vencimiento") or 28):
            self.add_error("anticipado_dia", "No puede ser después del vencimiento.")
        tipo, valor = datos.get("mora_tipo"), datos.get("mora_valor")
        if tipo and not valor:
            self.add_error("mora_valor", "Poné de cuánto es el recargo.")
        if tipo in ("unico", "mensual") and (valor or 0) > 100:
            self.add_error("mora_valor", "Un porcentaje no puede pasar de 100.")
        return datos


class ComprobanteForm(forms.Form):
    archivo = forms.FileField(label="Foto o PDF del comprobante (hasta 5 MB)",
                              widget=forms.FileInput(attrs={"accept": archivos.ACEPTA}))

    def clean_archivo(self):
        return archivos.revisar(self.cleaned_data["archivo"])


class PagoEnSecretariaForm(forms.Form):
    fecha = forms.DateField(label="Fecha en que pagó", initial=timezone.localdate,
                            widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))


class PromocionForm(forms.ModelForm):
    class Meta:
        model = Promocion
        fields = ["nombre", "porcentaje", "codigo", "desde", "hasta", "actividad", "activa"]
        widgets = {"desde": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
                   "hasta": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["actividad"].queryset = Actividad.objects.all()
        self.fields["actividad"].empty_label = "Todas las actividades"

    def clean_codigo(self):
        return "".join(self.cleaned_data["codigo"].split()).upper()

    def clean(self):
        datos = super().clean()
        desde, hasta = datos.get("desde"), datos.get("hasta")
        if desde and hasta and hasta < desde:
            self.add_error("hasta", "No puede ser antes que el inicio.")
        if not datos.get("codigo") and not (desde and hasta):
            self.add_error("hasta", "Sin código, poné desde y hasta cuándo se aplica sola.")
        return datos


class CodigoForm(forms.Form):
    codigo = forms.CharField(label="Código de promoción", max_length=30)
