from django.urls import path

from . import views

urlpatterns = [
    path("actividades/", views.actividades, name="actividades"),
    path("actividades/nueva/", views.actividad_editar, name="actividad_nueva"),
    path("actividades/<int:pk>/", views.actividad_editar, name="actividad_editar"),
    path("personas/<int:pk>/inscribir/", views.inscribir, name="inscribir"),
    path("inscripciones/<int:pk>/baja/", views.inscripcion_baja, name="inscripcion_baja"),
    path("cuotas/", views.cuotas, name="cuotas"),
    path("cuotas/generar/", views.generar, name="generar"),
    path("cuotas/reglas/", views.reglas, name="reglas"),
    path("cuotas/promociones/", views.promociones, name="promociones"),
    path("cuotas/promociones/nueva/", views.promocion_editar, name="promocion_nueva"),
    path("cuotas/promociones/<int:pk>/", views.promocion_editar, name="promocion_editar"),
    path("cuotas/<int:pk>/", views.cuota, name="cuota"),
    path("cuotas/<int:pk>/codigo/", views.cuota_codigo, name="cuota_codigo"),
    path("cuotas/<int:pk>/comprobante/", views.cuota_comprobante, name="cuota_comprobante"),
    path("cuotas/<int:pk>/pago/", views.cuota_pago, name="cuota_pago"),
    path("cuotas/<int:pk>/anular/", views.cuota_anular, name="cuota_anular"),
    path("comprobantes/", views.revision, name="revision"),
    path("comprobantes/<int:pk>/", views.pago_resolver, name="pago_resolver"),
    path("comprobantes/<int:pk>/archivo/", views.pago_archivo, name="pago_archivo"),
]
