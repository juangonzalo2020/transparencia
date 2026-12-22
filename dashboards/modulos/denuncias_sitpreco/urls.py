from django.urls import path

from . import views, exportaciones


app_name = "denuncias_sitpreco"


urlpatterns = [

    path(

        "estadisticas/",

        views.estadisticas,

        name="estadisticas"

    ),

    path(

        "seguimiento/",

        views.seguimiento,

        name="seguimiento"

    ),

    path(

        "estadisticas/autocompletar/",

        views.autocompletar_estadisticas,

        name="autocompletar_estadisticas"

    ),

    path(

        "seguimiento/autocompletar/",

        views.autocompletar_seguimiento,

        name="autocompletar_seguimiento"

    ),

    path("estadisticas/exportar/", exportaciones.exportar_estadisticas,
         name="exportar_estadisticas"),
    path("seguimiento/exportar/", exportaciones.exportar_seguimiento,
         name="exportar_seguimiento"),
]
