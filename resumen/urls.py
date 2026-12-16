from django.urls import path

from . import views

app_name = "resumen"

urlpatterns = [
    path("", views.lista, name="lista"),
    path("hoy/", views.hoy, name="hoy"),
    path("api/publicar/", views.publicar, name="publicar"),
    path("api/indicadores/", views.api_indicadores, name="api_indicadores"),
    path("<str:fecha>/", views.detalle, name="detalle"),
]
