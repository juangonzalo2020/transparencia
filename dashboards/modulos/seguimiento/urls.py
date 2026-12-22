from django.urls import path

from . import views
from . import exportaciones


app_name = 'seguimiento'


urlpatterns = [

    # Dashboard principal.
    path(
        '',
        views.inicio,
        name='inicio'
    ),

    # Autocompletador de entidades.
    path(
        'autocompletar-entidades/',
        views.autocompletar_entidades,
        name='autocompletar_entidades'
    ),

    # Exportacion Excel.
    path(
        'exportar/excel/',
        exportaciones.exportar_excel,
        name='exportar_excel'
    ),

    # Exportacion CSV.
    path(
        'exportar/csv/',
        exportaciones.exportar_csv,
        name='exportar_csv'
    ),

    # Exportacion PDF institucional.
    path(
        'exportar/pdf/',
        exportaciones.exportar_pdf,
        name='exportar_pdf'
    ),

]