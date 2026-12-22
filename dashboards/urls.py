from django.urls import path, include


app_name = "dashboards"


urlpatterns = [

    # DASHBOARD DE SEGUIMIENTO INSTITUCIONAL

    path(
        "seguimiento-institucional/",
        include(
            "dashboards.modulos.seguimiento.urls"
        )
    ),

    # DASHBOARD DE SEGUIMIENTO DE DENUNCIAS

    path(
        "seguimiento-denuncias/",
        include(
            "denuncias_bi.urls"
        )
    ),

    # DASHBOARD DE FUNCIONARIOS

    path(
        "funcionarios/",
        include(
            "dashboards.modulos.funcionarios.urls"
        )
    ),
    # DASHBOARDS DE DENUNCIAS SITPRECO

    path(
        "denuncias-sitpreco/",
        include(
            "dashboards.modulos.denuncias_sitpreco.urls"
        )
    ),
    # DASHBOARD DE GESTION ADMINISTRATIVA
    # DE DENUNCIAS SITPRECO

    path(

        "gestion-denuncias-admin/",

        include(

            "dashboards.modulos.denuncias_admin.urls"

        )

    ),

]