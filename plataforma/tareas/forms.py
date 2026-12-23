from django import forms
from django.utils import timezone

from .models import Pendiente
from .servicios import actividades_para


class PendienteForm(forms.ModelForm):
    class Meta:
        model = Pendiente
        fields = ["actividad", "tipo", "titulo", "fecha", "detalle"]
        widgets = {"fecha": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
                   "detalle": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, request, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["actividad"].queryset = actividades_para(request)
        self.fields["actividad"].label = "Para quiénes (curso o actividad)"

    def clean_fecha(self):
        fecha = self.cleaned_data["fecha"]
        if fecha < timezone.localdate():
            raise forms.ValidationError("Esa fecha ya pasó.")
        return fecha
