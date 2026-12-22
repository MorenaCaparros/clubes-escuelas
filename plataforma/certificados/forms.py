from django import forms

from comun import archivos

from .models import Documento, Tipo
from .servicios import LIBRE_DEUDA


class TipoForm(forms.ModelForm):
    class Meta:
        model = Tipo
        fields = ["nombre", "clase", "texto", "sale_solo", "activo"]

    def clean(self):
        datos = super().clean()
        if datos.get("clase") == "libre_deuda":
            datos["texto"] = LIBRE_DEUDA
        elif not datos.get("texto", "").strip():
            self.add_error("texto", "Escribí el texto del certificado.")
        return datos


class PedidoForm(forms.Form):
    tipo = forms.ModelChoiceField(queryset=Tipo.objects.none(), label="Qué certificado", empty_label=None)
    para = forms.CharField(label="Para presentar en (opcional)", required=False, max_length=120)

    def __init__(self, *args, ve_pagos, **kwargs):
        super().__init__(*args, **kwargs)
        tipos = Tipo.objects.filter(activo=True)
        self.fields["tipo"].queryset = tipos if ve_pagos else tipos.exclude(clase="libre_deuda")


class DocumentoForm(forms.ModelForm):
    class Meta:
        model = Documento
        fields = ["titulo", "archivo"]
        widgets = {"archivo": forms.FileInput(attrs={"accept": archivos.ACEPTA})}

    def clean_archivo(self):
        return archivos.revisar(self.cleaned_data["archivo"])
