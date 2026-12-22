
from django.urls import path

from . import views
from . import exportaciones


app_name = 'auditoria'


urlpatterns = [

    # PANEL CENTRALIZADO

    path(

        '',

        views.inicio,

        name='inicio'

    ),

    # DETALLE INDIVIDUAL

    path(

        'evento/<int:evento_id>/',

        views.detalle,

        name='detalle'

    ),

    # EXPORTACION PDF

    path(

        'exportar/pdf/',

        exportaciones.exportar_pdf,

        name='exportar_pdf'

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

]
