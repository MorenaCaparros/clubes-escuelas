from datetime import timedelta

from django import forms
from django.utils import timezone

from comun import archivos
from instituciones.actual import actual_id
from instituciones.models import Membresia

from .models import AvisoDeFalta, Docencia


class AvisoDeFaltaForm(forms.ModelForm):
    class Meta:
        model = AvisoDeFalta
        fields = ["desde", "hasta", "motivo", "adjunto"]
        widgets = {
            "desde": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "hasta": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "adjunto": forms.FileInput(attrs={"accept": archivos.ACEPTA}),
        }

    def __init__(self, *args, persona, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.persona = persona
        self.initial.setdefault("desde", timezone.localdate())
        self.initial.setdefault("hasta", timezone.localdate())

    def clean_adjunto(self):
        adjunto = self.cleaned_data["adjunto"]
        return archivos.revisar(adjunto) if adjunto else adjunto

    def clean(self):
        datos = super().clean()
        desde, hasta, hoy = datos.get("desde"), datos.get("hasta"), timezone.localdate()
        if desde and hasta:
            if hasta < desde:
                self.add_error("hasta", "No puede ser antes del primer día.")
            elif (hasta - desde).days > 60:
                self.add_error("hasta", "Como máximo 60 días. Si es más largo, hablá con la institución.")
            if desde < hoy - timedelta(days=30) or desde > hoy + timedelta(days=90):
                self.add_error("desde", "Se puede avisar desde 30 días atrás hasta 90 adelante.")
        return datos


class DocentesForm(forms.Form):
    docentes = forms.ModelMultipleChoiceField(
        queryset=None, required=False, widget=forms.CheckboxSelectMultiple, label="Quiénes toman lista")

    def __init__(self, *args, actividad, **kwargs):
        super().__init__(*args, **kwargs)
        self.actividad = actividad
        # Membresia no se filtra sola: la institución va a mano.
        self.fields["docentes"].queryset = Membresia.objects.filter(
            institucion_id=actual_id(), rol="docente", activa=True).select_related("usuario")
        self.fields["docentes"].label_from_instance = lambda m: m.usuario.get_username()
        self.initial["docentes"] = list(
            Docencia.objects.filter(actividad=actividad).values_list("membresia_id", flat=True))

    def save(self):
        Docencia.objects.filter(actividad=self.actividad).delete()
        Docencia.objects.bulk_create(
            [Docencia(actividad=self.actividad, membresia=m) for m in self.cleaned_data["docentes"]])
