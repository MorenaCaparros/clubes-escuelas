"""Saca de un texto lo que nunca tiene que salir del servidor: documentos, correos y teléfonos."""

import re

_CORREO = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_NUMEROS_LARGOS = re.compile(r"(?<!\w)\+?\d(?:[\s.\-()]?\d){8,}(?!\w)")  # teléfonos, CBU, tarjetas
_DOCUMENTO = re.compile(r"(?<!\w)\d{1,2}[.\s]?\d{3}[.\s]?\d{3}(?!\w)")  # DNI: 12.345.678 o 12345678


def limpiar(texto):
    texto = _CORREO.sub("[correo]", texto)
    texto = _NUMEROS_LARGOS.sub("[número]", texto)
    return _DOCUMENTO.sub("[documento]", texto)
