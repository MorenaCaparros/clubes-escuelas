from django.urls import path

from . import views

urlpatterns = [
    path("turnos/", views.inicio, name="turnos"),
    path("turnos/nuevo/", views.nuevo, name="turno_nuevo"),
    path("turnos/reglas/", views.reglas, name="turnos_reglas"),
    path("turnos/<int:pk>/", views.turno, name="turno"),
    path("turnos/<int:pk>/reservar/", views.reservar, name="reservar"),
    path("turnos/<int:pk>/cancelar/", views.turno_cancelar, name="turno_cancelar"),
    path("reservas/<int:pk>/cancelar/", views.reserva_cancelar, name="reserva_cancelar"),
    path("reservas/<int:pk>/marcar/", views.reserva_marcar, name="reserva_marcar"),
    path("actividades/<int:pk>/creditos/", views.incluidos, name="incluidos"),
    path("creditos/", views.creditos, name="creditos"),
    path("creditos/paquetes/nuevo/", views.paquete_editar, name="paquete_nuevo"),
    path("creditos/paquetes/<int:pk>/", views.paquete_editar, name="paquete_editar"),
    path("creditos/comprar/<int:pk>/", views.comprar, name="comprar"),
    path("creditos/vender/<int:pk>/", views.vender, name="vender"),
    path("creditos/compras/<int:pk>/", views.compra_resolver, name="compra_resolver"),
    path("creditos/compras/<int:pk>/archivo/", views.compra_archivo, name="compra_archivo"),
]
