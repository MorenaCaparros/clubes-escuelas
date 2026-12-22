from datetime import timedelta

from django import forms
from django.utils import timezone

from .models import Horario, ReglasEntrevistas

AUDIO_MAXIMO = 60 * 1024 * 1024


def _es_audio(inicio):
    # Se mira el contenido: webm, ogg, mp4/m4a, wav y mp3.
    return (inicio.startswith((b"\x1a\x45\xdf\xa3", b"OggS", b"RIFF", b"ID3", b"\xff\xfb", b"\xff\xf3"))
            or inicio[4:8] == b"ftyp")


class HorarioForm(forms.ModelForm):
    semanas = forms.IntegerField(label="repetir cada semana, cuántas veces en total", initial=1,
                                 min_value=1, max_value=26)

    class Meta:
        model = Horario
        fields = ["inicio", "minutos", "con_quien", "lugar"]
        widgets = {"inicio": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")}

    def __init__(self, *args, membresia, **kwargs):
        super().__init__(*args, **kwargs)
        self.membresia = membresia
        ultimo = Horario.objects.filter(membresia=membresia).order_by("-pk").first()
        if ultimo:
            self.fields["con_quien"].initial, self.fields["lugar"].initial = ultimo.con_quien, ultimo.lugar

    def clean_inicio(self):
        inicio = self.cleaned_data["inicio"]
        if inicio <= timezone.now():
            raise forms.ValidationError("Tiene que ser en el futuro.")
        return inicio

    def save(self, commit=True):
        datos = self.cleaned_data
        primero = timezone.localtime(datos["inicio"])
        for semana in range(datos["semanas"]):
            Horario.objects.update_or_create(
                membresia=self.membresia, inicio=primero + timedelta(weeks=semana),
                defaults={**{k: datos[k] for k in ("minutos", "con_quien", "lugar")}, "cancelado": False})


class ReglasForm(forms.ModelForm):
    class Meta:
        model = ReglasEntrevistas
        fields = ["grabacion", "familia_ve_transcripcion", "dias_audio", "horas_cancelacion"]


class AudioForm(forms.Form):
    audio = forms.FileField(label="Audio de la entrevista", widget=forms.FileInput(attrs={"accept": "audio/*"}))

    def clean_audio(self):
        archivo = self.cleaned_data["audio"]
        if archivo.size > AUDIO_MAXIMO:
            raise forms.ValidationError("El audio pesa más de 60 MB.")
        inicio = archivo.read(12)
        archivo.seek(0)
        if not _es_audio(inicio) or "." not in archivo.name:
            raise forms.ValidationError("Subí un archivo de audio (m4a, mp3, wav, ogg o webm).")
        return archivo
