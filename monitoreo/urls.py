from django.urls import path

from . import views


app_name = 'monitoreo'


urlpatterns = [

    # ======================================
    # PANEL CENTRALIZADO DE MONITOREO
    # ======================================

    path(

        '',

        views.inicio,

        name='inicio',

    ),

    # ======================================
    # DETALLE INDIVIDUAL DE ALERTA
    # ======================================

    path(

        'alerta/<uuid:codigo>/',

        views.detalle,

        name='detalle',

    ),

]