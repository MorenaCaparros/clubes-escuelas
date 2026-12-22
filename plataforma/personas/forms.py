from django import forms

from .models import Persona, Vinculo


class PersonaForm(forms.ModelForm):
    class Meta:
        model = Persona
        fields = ["nombre", "apellido", "nacimiento", "documento", "es_integrante", "sede", "activa", "egreso"]
        widgets = {campo: forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")
                   for campo in ("nacimiento", "egreso")}


class VinculoForm(forms.ModelForm):
    class Meta:
        model = Vinculo
        fields = ["tutor", "relacion", "puede_pagar", "puede_retirar"]

    def __init__(self, *args, a_cargo, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.a_cargo = a_cargo
        self.fields["tutor"].queryset = Persona.objects.exclude(pk=a_cargo.pk)

    def clean_tutor(self):
        tutor = self.cleaned_data["tutor"]
        edad = tutor.edad()
        if edad is not None and edad < 18:
            raise forms.ValidationError("Un tutor tiene que ser mayor de edad.")
        if Vinculo.objects.filter(tutor=tutor, a_cargo=self.instance.a_cargo).exists():
            raise forms.ValidationError("Ese vínculo ya está cargado.")
        return tutor
