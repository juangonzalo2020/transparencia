from django.urls import path

from . import views


app_name = "denuncias_admin"


urlpatterns = [

    # PAGINA PREDETERMINADA

    path(
        "",
        views.consulta,
        name="principal"
    ),

    # CONSULTA DE DENUNCIAS

    path(
        "consulta/",
        views.consulta,
        name="consulta"
    ),

    # RESUMEN ESTADISTICO

    path(
        "estadisticas/",
        views.inicio,
        name="inicio"
    ),

    # AUTOCOMPLETAR ENTIDADES

    path(
        "autocompletar-entidades/",
        views.autocompletar_entidades,
        name="autocompletar_entidades"
    ),

    # AUTOCOMPLETAR PARTICIPANTES

    path(
        "autocompletar-participantes/",
        views.autocompletar_participantes,
        name="autocompletar_participantes"
    ),

    # MUNICIPIOS

    path(
        "municipios/",
        views.catalogo_municipios,
        name="municipios"
    ),

    # DETALLE DE DENUNCIA

    path(
        "detalle/<uuid:denuncia_id>/",
        views.detalle_denuncia,
        name="detalle"
    ),

]