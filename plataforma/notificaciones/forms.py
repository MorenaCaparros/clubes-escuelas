from django import forms

from cuotas.models import Actividad

from .models import Comunicado


class ComunicadoForm(forms.ModelForm):
    class Meta:
        model = Comunicado
        fields = ["titulo", "texto", "actividad"]
        widgets = {"texto": forms.Textarea(attrs={"rows": 5})}

    def __init__(self, *args, membresia=None, **kwargs):
        super().__init__(*args, **kwargs)
        actividades = Actividad.objects.filter(activa=True)
        if membresia is not None:
            # Un docente le escribe solo a las familias de las actividades que dicta.
            actividades = actividades.filter(docencias__membresia=membresia)
            self.fields["actividad"].required = True
            self.fields["actividad"].empty_label = "Elegí una actividad"
        else:
            self.fields["actividad"].empty_label = "Todas las familias"
        self.fields["actividad"].queryset = actividades
