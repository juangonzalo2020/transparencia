from django.urls import path

from . import views
from . import exportaciones


app_name = 'denuncias'


urlpatterns = [

    # DASHBOARD PRINCIPAL

    path(

        '',

        views.inicio,

        name='inicio'

    ),

    # EXPORTACION EXCEL

    path(

        'exportar/excel/',

        exportaciones.exportar_excel,

        name='exportar_excel'

    ),

    # EXPORTACION CSV

    path(

        'exportar/csv/',

        exportaciones.exportar_csv,

        name='exportar_csv'

    ),

    # EXPORTACION PDF

    path(

        'exportar/pdf/',

        exportaciones.exportar_pdf,

        name='exportar_pdf'

    ),

]