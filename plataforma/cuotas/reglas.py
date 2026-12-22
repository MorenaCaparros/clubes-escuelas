"""Cuánto se paga. Sin base de datos, para poder probarlo solo. Montos en pesos enteros."""


def porcentaje(monto, tanto):
    return (monto * tanto + 50) // 100  # medio peso redondea para arriba


def detalle(cuota, fecha):
    """Renglones (concepto, monto) de lo que se paga si se paga en `fecha`."""
    renglones = [("Cuota", cuota.base)]
    descuentos = []
    if cuota.descuento_hermanos:
        descuentos.append(("Descuento por hermanos", cuota.descuento_hermanos))
    if cuota.descuento_promocion:
        descuentos.append((f"Promoción {cuota.promocion}".strip(), cuota.descuento_promocion))
    if cuota.anticipado_porcentaje and cuota.anticipado_hasta and fecha <= cuota.anticipado_hasta:
        descuentos.append(("Descuento por pago anticipado", porcentaje(cuota.base, cuota.anticipado_porcentaje)))
    if descuentos and cuota.combinar == "mayor":
        descuentos = [max(descuentos, key=lambda d: d[1])]
    resto = cuota.base
    for concepto, monto in descuentos:
        monto = min(monto, resto)  # nunca queda en negativo
        resto -= monto
        renglones.append((concepto, -monto))
    if fecha > cuota.vence and cuota.mora_tipo:
        if cuota.mora_tipo == "fijo":
            recargo = cuota.mora_valor
        else:
            recargo = porcentaje(resto, cuota.mora_valor)
            if cuota.mora_tipo == "mensual":
                recargo *= ((fecha - cuota.vence).days + 29) // 30  # cada 30 días empezados
        if recargo:
            renglones.append(("Recargo por pago fuera de término", recargo))
    return renglones


def importe(cuota, fecha):
    return sum(monto for _, monto in detalle(cuota, fecha))


def hermanos_con_descuento(vinculos, totales, alcance):
    """Quiénes reciben el descuento.

    `vinculos`: pares (tutor, a_cargo). `totales`: {persona: suma de sus cuotas del mes}.
    Son hermanos quienes comparten al menos un tutor, directa o indirectamente.
    """
    if not alcance:
        return set()
    padre = {}

    def raiz(x):
        padre.setdefault(x, x)
        while padre[x] != x:
            padre[x] = padre[padre[x]]
            x = padre[x]
        return x

    primero_de = {}
    for tutor, a_cargo in vinculos:
        if a_cargo in totales:
            padre[raiz(a_cargo)] = raiz(primero_de.setdefault(tutor, a_cargo))
    grupos = {}
    for persona in totales:
        grupos.setdefault(raiz(persona), []).append(persona)
    elegidos = set()
    for grupo in grupos.values():
        if len(grupo) < 2:
            continue
        grupo.sort(key=lambda p: (-totales[p], p))
        elegidos.update(grupo if alcance == "todos" else grupo[1:])
    return elegidos


def proporcional(precio, desde, ultimo_dia):
    """Lo que corresponde cobrar si empieza `desde` y el mes termina en `ultimo_dia` (inclusive)."""
    dias_del_mes = ultimo_dia.day
    dias = ultimo_dia.day - desde.day + 1
    return max(1, (precio * dias + dias_del_mes // 2) // dias_del_mes)
