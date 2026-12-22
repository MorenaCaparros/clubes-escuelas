"""Archivos que sube la gente: se revisa el contenido y se entregan solo por una vista con permisos."""

import uuid
from pathlib import Path

from django import forms
from django.http import FileResponse, Http404

TAMANIO_MAXIMO = 5 * 1024 * 1024
FIRMAS = {".pdf": b"%PDF-", ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff", ".png": b"\x89PNG\r\n\x1a\n"}
ACEPTA = ",".join(FIRMAS)


def revisar(archivo):
    if archivo.size > TAMANIO_MAXIMO:
        raise forms.ValidationError("El archivo pesa más de 5 MB.")
    firma = next((f for ext, f in FIRMAS.items() if archivo.name.lower().endswith(ext)), None)
    # Se mira el contenido: la extensión sola no alcanza.
    inicio = archivo.read(8)
    archivo.seek(0)
    if firma is None or not inicio.startswith(firma):
        raise forms.ValidationError("Subí un PDF, JPG o PNG.")
    return archivo


def ruta_privada(carpeta, institucion_id, nombre):
    # Nombre al azar: el original puede tener datos personales y no se confía en él.
    return f"{carpeta}/{institucion_id}/{uuid.uuid4().hex}{Path(nombre).suffix.lower()}"


def entregar(campo, nombre):
    """Las imágenes se ven; un PDF se descarga, para que no se ejecute nada dentro del sitio."""
    if not campo:
        raise Http404
    extension = Path(campo.name).suffix
    try:
        contenido = campo.open("rb")
    except FileNotFoundError:
        raise Http404
    return FileResponse(contenido, as_attachment=extension == ".pdf", filename=f"{nombre}{extension}")
