from django.urls import path

from . import views

app_name = "novedades"

urlpatterns = [
    path("", views.lista, name="lista"),
    path("<slug:slug>/", views.detalle, name="detalle"),
    path("<slug:slug>/descargar/", views.descargar, name="descargar"),
    path("<slug:slug>/miniatura.png", views.miniatura, name="miniatura"),
    path("<slug:slug>/compartir/<str:red>/", views.compartir, name="compartir"),
]
