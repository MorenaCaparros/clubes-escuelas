from django.urls import path

from . import views

urlpatterns = [
    path("tareas/", views.lista, name="tareas"),
    path("tareas/nueva/", views.nueva, name="tarea_nueva"),
    path("tareas/<int:pk>/quitar/", views.borrar, name="tarea_quitar"),
]
