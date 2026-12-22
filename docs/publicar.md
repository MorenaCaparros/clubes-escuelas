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

## Pasos
1. Crear una base PostgreSQL y un servicio web desde `plataforma/Dockerfile` (el contenedor corre `migrate` al iniciar).
2. Cargar las variables de arriba.
3. Primera vez: `python manage.py datos_demo` (solo datos inventados).
4. Programar una vez por día: `recordar_vencimientos`, `depurar` y `transcribir`.
5. Los archivos subidos viven en `plataforma/privado/`: montar un disco persistente ahí y hacer copias.

## Pendiente de verificar en un celular
Avisos push, micrófono en una entrevista, instalación en iPhone (Compartir > Agregar a inicio).
