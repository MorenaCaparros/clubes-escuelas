"""La institución con la que se está trabajando (adaptado de Foja, estudios/actual.py).

Todo lo de una institución se lee y se guarda dentro de `activar(institucion)`.
Fuera de eso las consultas fallan en lugar de devolver datos de todas.
"""

from contextlib import contextmanager
from contextvars import ContextVar

_actual = ContextVar("institucion_actual", default=None)


class SinInstitucion(Exception):
    """Se intentó leer o guardar datos de una institución sin decir cuál."""


def actual_id():
    valor = _actual.get()
    if valor is None:
        raise SinInstitucion("No hay una institución activa.")
    return valor


@contextmanager
def activar(institucion):
    marca = _actual.set(getattr(institucion, "pk", institucion))
    try:
        yield
    finally:
        _actual.reset(marca)
