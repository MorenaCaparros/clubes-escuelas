from datetime import timedelta

from django import forms
from django.utils import timezone

from comun import archivos
from cuotas.models import Actividad

from .models import Incluidos, Paquete, ReglasTurnos, Turno


class TurnoForm(forms.ModelForm):
    semanas = forms.IntegerField(label="repetir cada semana, cuántas veces en total", initial=1,
                                 min_value=1, max_value=26)

    class Meta:
        model = Turno
        fields = ["actividad", "inicio", "minutos", "cupo", "creditos"]
        widgets = {"inicio": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["actividad"].queryset = Actividad.objects.filter(activa=True)

    def clean_inicio(self):
        inicio = self.cleaned_data["inicio"]
        if inicio <= timezone.now():
            raise forms.ValidationError("Tiene que ser en el futuro.")
        return inicio

    def save(self, commit=True):
        datos = self.cleaned_data
        # Se suma en hora local para que la clase quede a la misma hora cada semana.
        primero = timezone.localtime(datos["inicio"])
        for semana in range(datos["semanas"]):
            Turno.objects.get_or_create(
                actividad=datos["actividad"], inicio=primero + timedelta(weeks=semana),
                defaults={k: datos[k] for k in ("minutos", "cupo", "creditos")})


class ReglasTurnosForm(forms.ModelForm):
    class Meta:
        model = ReglasTurnos
        fields = ["horas_reserva", "horas_cancelacion", "espera", "falta_pierde", "adolescentes_reservan",
                  "incluidos_cuando", "sin_usar", "dias_gracia", "tope"]


class PaqueteForm(forms.ModelForm):
    class Meta:
        model = Paquete
        fields = ["nombre", "creditos", "precio", "dias", "activo"]


class IncluidosForm(forms.ModelForm):
    class Meta:
        model = Incluidos
        fields = ["cantidad"]


class PaqueteElegido(forms.Form):
    paquete = forms.ModelChoiceField(queryset=Paquete.objects.none(), empty_label=None)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["paquete"].queryset = Paquete.objects.filter(activo=True)


class CompraForm(PaqueteElegido):
    archivo = forms.FileField(label="Foto o PDF del comprobante",
                              widget=forms.FileInput(attrs={"accept": archivos.ACEPTA}))

    def clean_archivo(self):
        return archivos.revisar(self.cleaned_data["archivo"])
