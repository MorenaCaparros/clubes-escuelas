"""Configuración. Lo sensible sale de variables de entorno o del archivo .env (fuera de git)."""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

_env = BASE_DIR / ".env"
if _env.exists():
    for linea in _env.read_text().splitlines():
        if "=" in linea and not linea.startswith("#"):
            clave, valor = linea.split("=", 1)
            valor = valor.strip()
            if len(valor) > 1 and valor[0] == valor[-1] and valor[0] in "'\"":
                valor = valor[1:-1]  # comillas: para valores con caracteres especiales
            os.environ.setdefault(clave.strip(), valor)

DEBUG = os.environ.get("PLAT_DEBUG") == "1"
SECRET_KEY = os.environ.get("PLAT_SECRET_KEY")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("Definí PLAT_SECRET_KEY (o PLAT_DEBUG=1 para desarrollo).")
    SECRET_KEY = "solo-para-desarrollo-local"

ALLOWED_HOSTS = os.environ.get("PLAT_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
# Render informa solo el dominio que le asigna.
_render = os.environ.get("RENDER_EXTERNAL_HOSTNAME")
if _render:
    ALLOWED_HOSTS.append(_render)

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "cuentas",
    "instituciones",
    "personas",
    "cuotas",
    "asistencia",
    "tareas",
    "notificaciones",
    "turnos",
    "certificados",
    "entrevistas",
    "asistente",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "comun.seguridad.Cabeceras",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "instituciones.middleware.InstitucionActual",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "comun.contexto.institucion",
    ]},
}]

if os.environ.get("PLAT_DB_NAME"):
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ["PLAT_DB_NAME"],
        "USER": os.environ.get("PLAT_DB_USER", "postgres"),
        "PASSWORD": os.environ.get("PLAT_DB_PASSWORD", ""),
        "HOST": os.environ.get("PLAT_DB_HOST", "127.0.0.1"),
        "PORT": os.environ.get("PLAT_DB_PORT", "5432"),
        # Supabase exige SSL y su pooler no admite sentencias preparadas.
        "OPTIONS": ({"sslmode": "require", "prepare_threshold": None}
                    if os.environ.get("PLAT_DB_SSL") == "1" else {}),
        "DISABLE_SERVER_SIDE_CURSORS": os.environ.get("PLAT_DB_SSL") == "1",
        # Reusar la conexión: abrir una nueva en cada pedido es lo más lento con una base remota.
        "CONN_MAX_AGE": int(os.environ.get("PLAT_DB_CONN_MAX_AGE", "300")),
        "CONN_HEALTH_CHECKS": True,
    }}
else:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}

AUTH_USER_MODEL = "cuentas.Usuario"
AUTHENTICATION_BACKENDS = ["cuentas.frenos.IngresoConFreno"]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
     "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LOGIN_URL = "ingresar"
LOGIN_REDIRECT_URL = "inicio"
LOGOUT_REDIRECT_URL = "ingresar"

LANGUAGE_CODE = "es-ar"
TIME_ZONE = "America/Argentina/Buenos_Aires"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "estaticos"
# Archivos subidos: no hay URL pública, se entregan por una vista que revisa permisos.
MEDIA_ROOT = BASE_DIR / "privado"
DATA_UPLOAD_MAX_MEMORY_SIZE = FILE_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

if not DEBUG:
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 365 * 24 * 3600
    # Detrás del proxy del hosting, que es quien termina el HTTPS.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    CSRF_TRUSTED_ORIGINS = [o for o in os.environ.get("PLAT_ORIGENES", "").split(",") if o]
    if _render:
        CSRF_TRUSTED_ORIGINS.append(f"https://{_render}")

# El nombre que se ve al instalar la app en el celular.
NOMBRE_APP = os.environ.get("PLAT_NOMBRE", "Patio")
NOMBRE_CORTO = os.environ.get("PLAT_NOMBRE_CORTO", "Patio")

# Transcripción de entrevistas en este servidor (ver requirements-transcripcion.txt).
WHISPER_MODELO = os.environ.get("PLAT_WHISPER_MODELO", "small")
TRANSCRIBIR_AL_SUBIR = True
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

# Avisos al celular. Las claves se crean con: python manage.py claves_avisos
VAPID_PUBLICA = os.environ.get("PLAT_VAPID_PUBLICA", "")
VAPID_PRIVADA = os.environ.get("PLAT_VAPID_PRIVADA", "")
VAPID_CONTACTO = os.environ.get("PLAT_VAPID_CONTACTO", "mailto:soporte@example.com")

# La verificación en dos pasos está construida pero apagada hasta que sea cómoda de usar: no se ofrece ni se exige.
# Para encenderla: PLAT_SEGUNDO_PASO=1. Quien ya la tenga activada sigue con su código al ingresar.
SEGUNDO_PASO_DISPONIBLE = os.environ.get("PLAT_SEGUNDO_PASO", "0") == "1"
# Con ella encendida, dirección y administración tienen que activarla para seguir.
DOBLE_FACTOR_OBLIGATORIO = os.environ.get("PLAT_DOBLE_FACTOR_OBLIGATORIO", "1") == "1"

# Comprobantes y certificados: tras el plazo de cada institución dejan de verse, pero se
# conservan archivados hasta cumplir este tiempo (ver `manage.py depurar`).
DIAS_ARCHIVO = 365

# Asistente con inteligencia artificial (opcional, lo enciende cada institución). Usa OpenRouter.
OPENROUTER_CLAVE = os.environ.get("PLAT_OPENROUTER_CLAVE", "")
OPENROUTER_MODELO = os.environ.get("PLAT_OPENROUTER_MODELO", "openai/gpt-4o-mini")
ASISTENTE_IA_POR_DIA = int(os.environ.get("PLAT_ASISTENTE_IA_POR_DIA", "30"))

# Clave para que un cron externo dispare las tareas diarias (recordatorios y depuración). Vacía: apagado.
TAREAS_CLAVE = os.environ.get("PLAT_TAREAS_CLAVE", "")
