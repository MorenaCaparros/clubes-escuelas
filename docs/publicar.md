# Publicar con HTTPS

La app ya está lista para correr detrás de un proxy HTTPS (gunicorn + whitenoise, `Dockerfile` en `plataforma/`).
Con HTTPS se pueden probar los avisos al celular, el micrófono de las entrevistas y la instalación en pantalla de inicio.

## Variables de entorno
| Variable | Para qué |
|---|---|
| `PLAT_SECRET_KEY` | Clave larga y aleatoria (obligatoria). |
| `PLAT_ALLOWED_HOSTS` | Dominio(s), separados por coma. |
| `PLAT_ORIGENES` | Origen(es) con esquema, p. ej. `https://mi-dominio.com` (formularios). |
| `PLAT_DB_NAME`, `PLAT_DB_USER`, `PLAT_DB_PASSWORD`, `PLAT_DB_HOST`, `PLAT_DB_PORT` | PostgreSQL. Sin `PLAT_DB_NAME` usa SQLite (solo pruebas). |
| `PLAT_VAPID_PUBLICA`, `PLAT_VAPID_PRIVADA`, `PLAT_VAPID_CONTACTO` | Avisos al celular (`manage.py claves_avisos`). El contacto, un `mailto:` real. |
| `PLAT_DOBLE_FACTOR_OBLIGATORIO` | `1` por defecto. |

| `PLAT_TAREAS_CLAVE` | Clave para que un cron externo dispare las tareas diarias. Vacía: apagado. |
| `PLAT_OPENROUTER_CLAVE` | Clave de openrouter.ai, solo si alguna institución usa la IA del asistente. |

## Pasos
1. Crear una base PostgreSQL y un servicio web desde `plataforma/Dockerfile` (el contenedor corre `migrate` al iniciar).
2. Cargar las variables de arriba.
3. Cuentas: en Render gratis no hay Shell, así que los comandos se corren desde tu compu contra Supabase con
   `plataforma/contra_supabase.sh` (usa las variables SUPABASE_* del `.env` de la raíz):
   - Una institución real: `./contra_supabase.sh crear_institucion "Club Atlético" --tipo club --sitio https://TU-SITIO`.
     Devuelve un enlace de un solo uso para que la dirección cree su cuenta (nadie maneja su clave).
   - Datos inventados para probar: `PLAT_PERMITIR_DEMO=1 ./contra_supabase.sh datos_demo --archivo acceso-supabase.txt`.
4. Tareas diarias: el flujo `.github/workflows/tareas-diarias.yml` llama a `/tareas/diarias/` a las 8 (hora de
   Argentina) y corre los recordatorios de cuotas y la depuración. Necesita la variable `PLAT_TAREAS_CLAVE` en Render
   y dos secretos en GitHub (`TAREAS_CLAVE`, con el mismo valor, y `SITIO_URL`). `transcribir` queda aparte: necesita Whisper.
5. Los archivos subidos viven en `plataforma/privado/`: montar un disco persistente ahí y hacer copias.

## Pendiente de verificar en un celular
Avisos push, micrófono en una entrevista, instalación en iPhone (Compartir > Agregar a inicio).


## Mover todo a la misma región (más rápido)

Cada pantalla hace varias consultas a la base. Si el servidor y la base están lejos, cada una tarda ~170 ms.
Render no tiene São Paulo; lo más cerca es **Virginia**, así que la base va en **us-east-1**.

1. Supabase: proyecto nuevo, región **East US (N. Virginia)**. Copiar el *Session pooler* (puerto 5432).
2. Render: servicio nuevo desde el mismo repositorio, región **Virginia** (el `render.yaml` ya la indica).
3. Cargar las variables (`PLAT_DB_HOST`, `PLAT_DB_USER`, `PLAT_DB_PASSWORD`, VAPID, tareas, etc.).
4. Cuando abra, cargar los datos: `./contra_supabase.sh datos_demo` (con `PLAT_PERMITIR_DEMO=1`) o `crear_institucion`.
5. Actualizar en GitHub los secretos `SITIO_URL` (dirección nueva) y repetir `TAREAS_CLAVE` si cambió.
6. Los avisos al celular y la instalación hay que volver a hacerlos: la dirección es otra.
