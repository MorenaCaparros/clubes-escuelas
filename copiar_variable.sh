#!/bin/sh
# Copia al portapapeles el valor de una variable del .env de la raíz, sin mostrarlo.
# Ej.: ./copiar_variable.sh PLAT_VAPID_PUBLICA   (después pegar con Cmd+V en Render)
set -e
cd "$(dirname "$0")"
valor=$(grep "^$1=" .env | tail -1 | cut -d= -f2- | sed "s/^'//;s/'$//")
[ -n "$valor" ] || { echo "La variable $1 no existe o está vacía en .env"; exit 1; }
printf '%s' "$valor" | pbcopy
echo "Copiada $1 (${#valor} caracteres). Pegala con Cmd+V."
