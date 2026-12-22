from django.urls import path

from . import views

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("institucion/<int:pk>/elegir/", views.elegir, name="elegir"),
    path("modulo/<slug:clave>/", views.modulo, name="modulo"),
    path("configuracion/", views.configuracion, name="configuracion"),
    path("sedes/", views.sedes, name="sedes"),
    path("sedes/nueva/", views.sede_editar, name="sede_nueva"),
    path("sedes/<int:pk>/", views.sede_editar, name="sede_editar"),
    path("cuentas/", views.cuentas, name="cuentas"),
    path("cuentas/<int:pk>/baja/", views.cuenta_baja, name="cuenta_baja"),
    path("invitar/", views.invitar, name="invitar"),
    path("invitacion/<str:codigo>/", views.aceptar, name="invitacion"),
]
