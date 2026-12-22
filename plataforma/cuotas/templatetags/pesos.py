from django import template

register = template.Library()


@register.filter
def pesos(monto):
    signo = "−" if monto < 0 else ""
    return f"{signo}${abs(monto):,}".replace(",", ".")


@register.filter
def nombre_estado(estado):
    return "en revisión" if estado == "revision" else estado
