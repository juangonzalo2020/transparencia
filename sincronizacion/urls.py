from django.urls import path

from . import views


app_name = "sincronizacion"


urlpatterns = [

    path(
        "",
        views.inicio,
        name="inicio"
    ),

    path(
        "iniciar/",
        views.iniciar,
        name="iniciar"
    ),

    path(
        "estado/<uuid:codigo>/",
        views.estado,
        name="estado"
    ),

]