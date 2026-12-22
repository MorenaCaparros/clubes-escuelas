"""Genera las claves de los avisos al celular y las agrega al .env (una sola vez)."""

import base64

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from django.conf import settings
from django.core.management.base import BaseCommand


def _b64(datos):
    return base64.urlsafe_b64encode(datos).rstrip(b"=").decode()


class Command(BaseCommand):
    help = "Crea las claves VAPID en .env si no existen. No las muestra."

    def handle(self, *args, **options):
        archivo = settings.BASE_DIR / ".env"
        actual = archivo.read_text() if archivo.exists() else ""
        if "PLAT_VAPID_PRIVADA=" in actual:
            self.stdout.write("Ya había claves. No toqué nada.")
            return
        clave = ec.generate_private_key(ec.SECP256R1())
        privada = _b64(clave.private_numbers().private_value.to_bytes(32, "big"))
        publica = _b64(clave.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))
        archivo.write_text(actual.rstrip("\n") + f"\nPLAT_VAPID_PUBLICA={publica}\nPLAT_VAPID_PRIVADA={privada}\n")
        self.stdout.write("Claves guardadas en .env. Reiniciá el servidor.")
