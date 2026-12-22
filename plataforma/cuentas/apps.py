from django.apps import AppConfig


class Cuentas(AppConfig):
    name = "cuentas"

    def ready(self):
        from . import frenos

        frenos.conectar()
