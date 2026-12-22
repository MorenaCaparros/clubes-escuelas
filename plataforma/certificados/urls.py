from django.urls import path

from . import views

urlpatterns = [
    path("certificados/", views.inicio, name="certificados"),
    path("certificados/<int:pk>/", views.ver, name="certificado"),
    path("certificados/<int:pk>/resolver/", views.resolver, name="certificado_resolver"),
    path("certificados/pedir/<int:pk>/", views.pedir, name="certificado_pedir"),
    path("certificados/tipos/", views.tipos, name="tipos"),
    path("certificados/tipos/nuevo/", views.tipo_editar, name="tipo_nuevo"),
    path("certificados/tipos/<int:pk>/", views.tipo_editar, name="tipo_editar"),
    path("documentos/nuevo/<int:pk>/", views.documento_nuevo, name="documento_nuevo"),
    path("documentos/<int:pk>/", views.documento_archivo, name="documento_archivo"),
    path("documentos/<int:pk>/borrar/", views.documento_borrar, name="documento_borrar"),
]
