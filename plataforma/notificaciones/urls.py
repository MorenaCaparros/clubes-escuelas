from django.urls import path

from . import views

urlpatterns = [
    path("sw.js", views.trabajador, name="trabajador"),
    path("manifest.webmanifest", views.manifiesto, name="manifiesto"),
    path("avisos/", views.avisos, name="avisos"),
    path("avisos/comunicar/", views.comunicar, name="comunicar"),
    path("avisos/equipo/", views.equipo, name="equipo"),
    path("avisos/equipo/suscribir/", views.suscribir, name="suscribir"),
    path("avisos/equipo/quitar/", views.quitar, name="quitar"),
    path("avisos/equipo/probar/", views.probar, name="probar"),
]
