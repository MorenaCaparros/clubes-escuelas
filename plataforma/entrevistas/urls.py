from django.urls import path

from . import views

urlpatterns = [
    path("entrevistas/", views.inicio, name="entrevistas"),
    path("entrevistas/reglas/", views.reglas, name="entrevistas_reglas"),
    path("entrevistas/horarios/nuevo/", views.horario_nuevo, name="horario_nuevo"),
    path("entrevistas/horarios/<int:pk>/quitar/", views.horario_quitar, name="horario_quitar"),
    path("entrevistas/horarios/<int:pk>/citar/", views.citar, name="entrevista_citar"),
    path("entrevistas/horarios/<int:pk>/pedir/", views.pedir, name="entrevista_pedir"),
    path("entrevistas/<int:pk>/", views.entrevista, name="entrevista"),
    path("entrevistas/<int:pk>/cancelar/", views.cancelar, name="entrevista_cancelar"),
    path("entrevistas/<int:pk>/permiso/", views.permiso, name="entrevista_permiso"),
    path("entrevistas/<int:pk>/grabacion/", views.grabacion, name="entrevista_grabacion"),
    path("entrevistas/<int:pk>/grabacion/borrar/", views.grabacion_borrar, name="grabacion_borrar"),
    path("entrevistas/<int:pk>/audio/", views.audio, name="entrevista_audio"),
    path("entrevistas/<int:pk>/texto/", views.texto, name="entrevista_texto"),
]
