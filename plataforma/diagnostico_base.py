"""Muestra en el log a qué base intenta conectarse (sin la clave) y si el servidor responde."""
import os
import socket

host = os.environ.get("PLAT_DB_HOST", "")
puerto = int(os.environ.get("PLAT_DB_PORT", "5432") or 5432)
usuario = os.environ.get("PLAT_DB_USER", "")
print(f"[base] host={host!r} puerto={puerto} usuario={usuario[:16]!r}… clave={'sí' if os.environ.get('PLAT_DB_PASSWORD') else 'VACÍA'}", flush=True)
try:
    with socket.create_connection((host, puerto), timeout=8):
        print("[base] el servidor de la base responde", flush=True)
except OSError as error:
    print(f"[base] NO se llega al servidor: {error}", flush=True)
