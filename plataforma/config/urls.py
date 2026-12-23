from django.urls import include, path

from comun import tareas

urlpatterns = [
    path("tareas/diarias/", tareas.diarias, name="tareas_diarias"),
    path("", include("instituciones.urls")),
    path("", include("cuentas.urls")),
    path("personas/", include("personas.urls")),
    path("", include("cuotas.urls")),
    path("", include("asistencia.urls")),
    path("", include("tareas.urls")),
    path("", include("notificaciones.urls")),
    path("", include("turnos.urls")),
    path("", include("certificados.urls")),
    path("", include("entrevistas.urls")),
    path("", include("asistente.urls")),
]
