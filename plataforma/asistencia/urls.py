from django.urls import path

from . import views

urlpatterns = [
    path("asistencia/", views.inicio, name="asistencia"),
    path("asistencia/actividad/<int:pk>/", views.toma, name="toma"),
    path("asistencia/avisar/<int:pk>/", views.avisar_falta, name="avisar_falta"),
    path("asistencia/faltas/", views.faltas, name="faltas"),
    path("asistencia/faltas/<int:pk>/", views.falta_resolver, name="falta_resolver"),
    path("asistencia/faltas/<int:pk>/adjunto/", views.falta_adjunto, name="falta_adjunto"),
    path("actividades/<int:pk>/docentes/", views.docentes, name="docentes"),
]
