# Plataforma para escuelas y clubes

- `plataforma/`: la aplicación real (Django y PostgreSQL).
- `app/`: demo estática inicial, queda como referencia visual (`npm start`, `npm test`).
- `propuesta.html`: investigación y propuestas de marca.
- `docs/`: diseño, PWA y estado.

## Levantar la aplicación
Requiere Python 3.12 y Docker abierto.

    cd plataforma
    python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt   # primera vez
    docker compose up -d --wait
    .venv/bin/python manage.py migrate
    .venv/bin/python manage.py datos_demo      # primera vez; claves en acceso-local.txt
    .venv/bin/python manage.py runserver

Avisos al celular: `.venv/bin/python manage.py claves_avisos` (una vez) y reiniciar.
Recordatorio de cuotas por vencer (una vez por día): `.venv/bin/python manage.py recordar_vencimientos`.

Archivar y borrar comprobantes y certificados viejos (una vez por día): `.venv/bin/python manage.py depurar`.

Transcripción de entrevistas (opcional): `.venv/bin/pip install -r requirements-transcripcion.txt`.
La primera vez descarga el modelo (unos 460 MB); el audio no sale de la máquina.
`.venv/bin/python manage.py transcribir` reintenta lo pendiente y borra audios vencidos.

Abrir http://127.0.0.1:8000. Pruebas: `.venv/bin/python manage.py test`.

La primera vez hay que crear `plataforma/.env` (no se sube a git):
`PLAT_DEBUG=1`, `PLAT_DB_NAME=plataforma`, `PLAT_DB_PASSWORD=...`, `PLAT_DB_PORT=5433`.

Para publicar con HTTPS ver `docs/publicar.md`. Solo datos inventados.
