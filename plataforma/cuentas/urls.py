from django.contrib.auth.views import LogoutView
from django.urls import path

from . import views

urlpatterns = [
    path("ingresar/", views.Ingresar.as_view(), name="ingresar"),
    path("ingresar/codigo/", views.codigo, name="segundo_paso"),
    path("seguridad/", views.seguridad, name="seguridad"),
    path("salir/", LogoutView.as_view(), name="salir"),
    path("preferencias/", views.preferencias, name="preferencias"),
]
