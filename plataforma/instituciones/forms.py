from django import forms
from django.contrib.auth.forms import UserCreationForm

from cuentas.models import Usuario

from .models import Institucion, Sede
from .modulos import MODULOS, con_dependencias


class ConfiguracionForm(forms.ModelForm):
    elegidos = forms.MultipleChoiceField(
        label="Módulos", required=False, widget=forms.CheckboxSelectMultiple,
        choices=[(c, m["nombre"] + ("" if m["listo"] else " (en construcción)")) for c, m in MODULOS.items()],
    )

    class Meta:
        model = Institucion
        fields = ["nombre", "tipo", "color", "palabra_integrante", "palabra_integrantes",
                  "acceso_adolescentes", "edad_minima", "docentes_comunican", "recordar_cuotas",
                  "dias_recordatorio", "dias_pendientes", "faltas_permitidas", "asistente_ia", "dias_comprobantes",
                  "dias_certificados", "aclaracion_certificados"]
        widgets = {"color": forms.TextInput(attrs={"type": "color"}),
                   "aclaracion_certificados": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["elegidos"].initial = self.instance.modulos

    def clean_edad_minima(self):
        edad = self.cleaned_data["edad_minima"]
        if not 13 <= edad <= 17:
            raise forms.ValidationError("Tiene que estar entre 13 y 17.")
        return edad

    def save(self, commit=True):
        self.instance.modulos = con_dependencias(self.cleaned_data["elegidos"])
        return super().save(commit)


class SedeForm(forms.ModelForm):
    class Meta:
        model = Sede
        fields = ["nombre", "direccion"]


class CuentaForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = Usuario
