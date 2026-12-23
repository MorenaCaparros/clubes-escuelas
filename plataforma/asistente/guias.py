"""Guías paso a paso. Los textos de los botones son los de las pantallas reales: si se cambia una
pantalla, hay que cambiar acá. `claves` son las palabras con las que alguien puede pedirla."""

from django.conf import settings

GUIAS = [
    {"id": "comprobante", "titulo": "Mandar el comprobante de un pago", "modulo": "comprobantes", "roles": {"familia"},
     "claves": "comprobante subir subo subi cargar cargo enviar envio mandar mando foto pague pago transferencia recibo",
     "pasos": ["Entrá a «Cuotas».", "Tocá la cuota que pagaste.",
               "En «Mandar el comprobante», elegí la foto o el PDF del pago.",
               "Tocá «Enviar comprobante».",
               "La cuota queda «en revisión» hasta que la institución lo apruebe."],
     "enlaces": [("Ir a Cuotas", "cuotas")]},
    {"id": "codigo", "titulo": "Usar un código de promoción", "modulo": "cuotas", "roles": {"familia"},
     "claves": "codigo promocion descuento cupon promo",
     "pasos": ["Entrá a «Cuotas» y tocá la cuota.", "En «¿Tenés un código de promoción?» escribilo.",
               "Tocá «Aplicar código». El descuento se ve en el detalle de la cuota."],
     "enlaces": [("Ir a Cuotas", "cuotas")]},
    {"id": "avisar_falta", "titulo": "Avisar o justificar una falta", "modulo": "asistencia", "roles": {"familia"},
     "claves": "avisar aviso justificar justifico justificativo falta faltar faltara enfermo enfermedad certificado medico no va ir",
     "pasos": ["Entrá a «Asistencia».", "Buscá a la persona y tocá «Avisar o justificar una falta».",
               "Completá las fechas y el motivo. Si tenés certificado, podés adjuntarlo.", "Tocá «Enviar»."],
     "enlaces": [("Ir a Asistencia", "asistencia")]},
    {"id": "entrevista", "titulo": "Reservar una entrevista", "modulo": "entrevistas", "roles": {"familia"},
     "claves": "entrevista reservar reunion turno hablar docente directora director",
     "pasos": ["Entrá a «Entrevistas».", "Elegí un horario libre y tocá «Reservar».", "Elegí por quién es y, si querés, de qué querés hablar.", "Tocá «Reservar» otra vez para confirmar."],
     "enlaces": [("Ir a Entrevistas", "entrevistas")]},
    {"id": "certificado", "titulo": "Pedir un certificado", "modulo": "certificados", "roles": {"familia"},
     "claves": "certificado constancia alumno regular libre deuda pedir",
     "pasos": ["Entrá a «Certificados».", "Tocá «Pedir certificado para…» con el nombre de la persona.",
               "Elegí el tipo y completá para qué lo necesitás.",
               "Algunos salen solos; otros los aprueba una persona de la institución."],
     "enlaces": [("Ir a Certificados", "certificados")]},
    {"id": "pasar_lista", "titulo": "Pasar lista", "modulo": "asistencia", "permiso": "tomar_asistencia",
     "claves": "lista pasar pasa tomar tomo presente presentes ausentes marcar asistencia",
     "pasos": ["Entrá a «Asistencia».", "Tocá «Pasar lista» en tu actividad.",
               "Marcá a cada persona como presente, llegó tarde o ausente.", "Tocá «Guardar lista»."],
     "enlaces": [("Ir a Asistencia", "asistencia")]},
    {"id": "revisar_faltas", "titulo": "Revisar los avisos de falta", "modulo": "asistencia", "permiso": "asistencia_de_todas",
     "claves": "revisar avisos falta justificar justificacion aceptar rechazar",
     "pasos": ["Entrá a «Asistencia».", "Tocá «Avisos de falta para revisar».",
               "Abrí cada aviso y elegí «Justificar» o «No justificar»."],
     "enlaces": [("Ir a Asistencia", "asistencia")]},
    {"id": "avisos_celular", "titulo": "Recibir los avisos en el celular", "modulo": "avisos", "roles": None,
     "claves": "avisos notificaciones notificacion celular activar recibir alertas push",
     "pasos": ["Si usás iPhone, primero instalá la app: Compartir > «Agregar a inicio», y abrila desde ese ícono.",
               "Entrá a «Avisos» y tocá «Recibirlos en este celular».", "Tocá «Activar avisos» y aceptá el permiso.",
               "Para comprobar, tocá «Mandar un aviso de prueba»."],
     "enlaces": [("Activar avisos", "equipo")]},
    {"id": "comunicado", "titulo": "Mandar un comunicado", "modulo": "avisos", "permiso_o": {"comunicar", "comunicar_grupo"},
     "claves": "comunicado mandar enviar mensaje aviso familias comunicar",
     "pasos": ["Entrá a «Avisos».", "Tocá «Nuevo comunicado».", "Escribí el título y el texto.",
               "Si sos docente, elegí la actividad: llega solo a esas familias.", "Enviá el comunicado."],
     "enlaces": [("Nuevo comunicado", "comunicar")]},
    {"id": "generar_cuotas", "titulo": "Generar las cuotas del mes", "modulo": "cuotas", "permiso": "gestionar_cuotas",
     "claves": "generar genero crear cuotas mes cobrar cobro",
     "pasos": ["Entrá a «Cuotas».", "Elegí el mes arriba.", "Tocá «Generar las cuotas de» y el nombre del mes. Se puede repetir sin duplicar.",
               "Las cuotas ya generadas no cambian si después modificás precios o reglas."],
     "enlaces": [("Ir a Cuotas", "cuotas")]},
    {"id": "revisar_comprobantes", "titulo": "Revisar comprobantes de pago", "modulo": "comprobantes", "permiso": "gestionar_cuotas",
     "claves": "revisar comprobantes aprobar rechazar pago pagos aprobacion",
     "pasos": ["Entrá a «Cuotas» y tocá «Comprobantes para revisar».", "Abrí cada comprobante.",
               "Tocá «Aprobar» o «Rechazar»."],
     "enlaces": [("Comprobantes para revisar", "revision")]},
    {"id": "promocion", "titulo": "Crear una promoción", "modulo": "cuotas", "permiso": "gestionar_cuotas",
     "claves": "promocion promo descuento crear codigo nueva",
     "pasos": ["Entrá a «Cuotas» y tocá «Promociones».", "Tocá «Nueva promoción».",
               "Escribí un nombre, el porcentaje y las fechas. Con código, la familia lo escribe en su cuota; sin código, se aplica sola.",
               "Vale para las cuotas que se generen desde ahora, no para las ya generadas."],
     "enlaces": [("Ir a Promociones", "promociones")]},
    {"id": "invitar", "titulo": "Invitar a alguien del equipo", "modulo": None, "permiso": "invitar",
     "claves": "invitar invitacion enlace acceso usuario cuenta alta equipo docente nuevo nueva",
     "pasos": ["Entrá a «Cuentas».", "En «Invitar a alguien del equipo», elegí el rol.",
               "Tocá «Crear enlace de invitación».", "Mandale el enlace a la persona: con eso crea su usuario."],
     "enlaces": [("Ir a Cuentas", "cuentas")]},
    {"id": "citar", "titulo": "Citar a una familia a una entrevista", "modulo": "entrevistas", "permiso": "dar_entrevistas",
     "claves": "citar citacion convocar entrevista familia reunion",
     "pasos": ["Entrá a «Entrevistas».", "Publicá horarios con «Publicar horarios» si todavía no tenés.",
               "En un horario sin reservar, tocá «Citar a una familia».", "Elegí a quién y escribí el motivo."],
     "enlaces": [("Ir a Entrevistas", "entrevistas")]},
    {"id": "accesibilidad", "titulo": "Ver la app más grande o más simple", "modulo": None, "roles": None,
     "claves": "grande letra texto contraste simple accesibilidad ver leer voz escuchar vista oscuro",
     "pasos": ["Tocá «Cómo ver la app» arriba.",
               "Podés activar «letra más grande», «alto contraste», «modo simple» y el botón para escuchar la pantalla.",
               "Guardá los cambios."],
     "enlaces": [("Cómo ver la app", "preferencias")]},
    {"id": "seguridad", "titulo": "Activar la verificación en dos pasos", "modulo": None, "roles": None,
     "ajuste": "SEGUNDO_PASO_DISPONIBLE",
     "claves": "seguridad dos pasos verificacion codigo autenticador clave contrasena proteger",
     "pasos": ["Tocá «Seguridad» arriba.", "Escaneá el código QR con una app de autenticación.",
               "Escribí el código de 6 números que te muestra la app.",
               "Guardá los códigos de recuperación en un lugar seguro."],
     "enlaces": [("Ir a Seguridad", "seguridad")]},
]


def disponible(guia, ctx):
    if guia.get("ajuste") and not getattr(settings, guia["ajuste"], False):
        return False
    if guia.get("modulo") and not ctx.tiene(guia["modulo"]):
        return False
    if guia.get("roles") and ctx.rol not in guia["roles"]:
        return False
    if guia.get("permiso") and guia["permiso"] not in ctx.permisos:
        return False
    if guia.get("permiso_o") and not guia["permiso_o"] & set(ctx.permisos):
        return False
    return True


def para(ctx):
    return [g for g in GUIAS if disponible(g, ctx)]
