from django.urls import path

from . import views

urlpatterns = [
    path("", views.lista, name="personas"),
    path("nueva/", views.editar, name="persona_nueva"),
    path("<int:pk>/", views.detalle, name="persona"),
    path("<int:pk>/editar/", views.editar, name="persona_editar"),
    path("<int:pk>/tutores/", views.vincular, name="vincular"),
    path("vinculo/<int:pk>/quitar/", views.desvincular, name="desvincular"),
]
