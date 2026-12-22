from django.urls import path

from . import views
from . import exportaciones


app_name = "funcionarios"


urlpatterns = [

    path(
        "publicos/",
        views.funcionarios_publicos,
        name="publicos"
    ),

    path(
        "financieros/",
        views.funcionarios_financieros,
        name="financieros"
    ),

    path(
        "publicos/autocompletar/",
        views.autocompletar_publicos,
        name="autocompletar_publicos"
    ),

    path(
        "financieros/autocompletar/",
        views.autocompletar_financieros,
        name="autocompletar_financieros"
    ),

    path(
        "publicos/exportar/",
        exportaciones.exportar_publicos,
        name="exportar_publicos"
    ),

    path(
        "financieros/exportar/",
        exportaciones.exportar_financieros,
        name="exportar_financieros"
    ),

]