#!/bin/sh
# Corre un comando de manage.py contra la base de Supabase (la de Render), desde tu compu.
# Usa las variables SUPABASE_* del archivo .env de la raíz del repo (que no se sube a git).
# Ej.: ./contra_supabase.sh crear_institucion "Club Atlético" --tipo club --sitio https://clubes-escuelas.onrender.com
set -e
cd "$(dirname "$0")"
set -a
. ../.env
set +a
export PLAT_DB_NAME=postgres PLAT_DB_HOST="$SUPABASE_HOST" PLAT_DB_USER="$SUPABASE_USER" \
       PLAT_DB_PASSWORD="$SUPABASE_PASSWORD" PLAT_DB_PORT=5432 PLAT_DB_SSL=1 \
       PLAT_DEBUG=0 PLAT_SECRET_KEY=solo-para-comandos-locales
exec .venv/bin/python manage.py "$@"
