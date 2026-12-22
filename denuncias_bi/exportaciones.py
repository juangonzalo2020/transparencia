import csv
import logging

from io import BytesIO, StringIO

from django.http import (
    HttpResponse,
    HttpResponseBadRequest,
)

from django.utils import timezone

from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from openpyxl import Workbook

from openpyxl.styles import (
    Font,
    PatternFill,
    Alignment,
    Border,
    Side,
)

from dashboards.decorators import dashboard_requerido

from auditoria.models import EventoAuditoria

from auditoria.servicios import (
    registrar_evento,
    ErrorAuditoriaObligatoria,
)

from denuncias_bi.consultas import (
    obtener_filtros,
    consultar_registros,
    calcular_indicadores,
    calcular_indicadores_variables,
    calcular_indicadores_derivacion,
    obtener_historico_anual,
    obtener_historico_mensual,
)


logger = logging.getLogger(__name__)


# ==========================================================
# CONFIGURACION INSTITUCIONAL
# ==========================================================

CODIGO_DASHBOARD = 'seguimiento-denuncias'

GRIS_OSCURO = '303030'

GRIS_MEDIO = '666666'

DORADO = 'BCA45E'

DORADO_OSCURO = '80692F'

DORADO_CLARO = 'F3EEDD'

BLANCO = 'FFFFFF'

BORDE = 'E0E0E0'

VERDE = '16836B'

ROJO = 'B91C1C'


TITULO_REPORTE = (

    'Seguimiento de denuncias y '

    'posibles hechos de corrupción'

)


# ==========================================================
# NOMBRES DE LAS HOJAS ESTADISTICAS
# ==========================================================

HOJAS_VARIABLES = {

    'departamento': 'Departamentos',

    'municipio': 'Municipios',

    'recepcion': 'Recepción',

    'presentacion': 'Presentación',

    'entidad_posible_hecho': 'Entidades',

    'posible_acto_corrupcion': 'Posibles actos',

    'estado_denuncia': 'Estados',

    'estado_admision': 'Admisión',

    'entidad_registradora': 'Entidad registradora',

    'unidad': 'Unidad registradora',

    'tipo_proceso': 'Tipos de proceso',

    'unidad_destinataria': 'Unidad destinataria',

}


INDICADORES_RESUMEN = {

    'pendientes': 'Registros pendientes',

    'finalizados': 'Registros finalizados',

    'vinculados': 'Registros vinculados',

    'cancelados': 'Registros cancelados',

    'archivados': 'Registros archivados',

    'con_competencia': 'Con competencia',

    'sin_competencia': 'Sin competencia',

    'admitidos': 'Admitidos',

    'admitidos_parcialmente': 'Admitidos en parte',

    'rechazados': 'Rechazados',

    'para_remision': 'Para remisión',

    'sin_estado_admision': 'Sin estado de admisión',

}


# ==========================================================
# PROTECCION CONTRA FORMULAS MALICIOSAS
# ==========================================================

def texto_seguro(valor):

    if valor is None:

        return ''

    if isinstance(valor, (int, float)):

        return valor

    texto = str(valor)

    if (

        texto.lstrip().startswith(
            ('=', '+', '-', '@')
        )

        or texto.startswith(
            ('\t', '\r', '\n')
        )

    ):

        return "'" + texto

    return texto


# ==========================================================
# CONSTRUIR REPORTE ESTADISTICO
# ==========================================================

def construir_reporte(filtros):

    queryset = consultar_registros(
        filtros
    )

    indicadores = calcular_indicadores(
        queryset
    )

    variables = calcular_indicadores_variables(
        queryset
    )

    derivacion = calcular_indicadores_derivacion(
        queryset
    )

    total = indicadores['total']

    secciones = {}

    # RESUMEN EJECUTIVO

    resumen = [

        [

            'Total de registros',

            total,

            100.0 if total else 0.0,

        ],

    ]

    for campo, etiqueta in INDICADORES_RESUMEN.items():

        resumen.append([

            etiqueta,

            indicadores[campo],

            indicadores[f'porcentaje_{campo}'],

        ])

    resumen.append([

        'Entidades distintas informadas',

        indicadores['entidades_involucradas'],

        None,

    ])

    secciones['Resumen'] = resumen

    # DISTRIBUCIONES COMPLETAS

    for campo, nombre_hoja in HOJAS_VARIABLES.items():

        informacion = variables[campo]

        secciones[nombre_hoja] = [

            [

                fila['nombre'],

                fila['total'],

                fila['porcentaje'],

            ]

            for fila in informacion['distribucion']

        ]

    # COMPETENCIA

    secciones['Competencia'] = [

        [

            'Con competencia',

            indicadores['con_competencia'],

            indicadores['porcentaje_con_competencia'],

        ],

        [

            'Sin competencia',

            indicadores['sin_competencia'],

            indicadores['porcentaje_sin_competencia'],

        ],

    ]

    # DERIVACION Y RECEPCION

    campos_derivacion = {

        'con_derivacion':
            'Con fecha de derivación',

        'sin_derivacion':
            'Sin fecha de derivación',

        'con_recepcion':
            'Con fecha de recepción',

        'sin_recepcion':
            'Sin fecha de recepción',

        'fechas_inconsistentes':
            'Fechas inconsistentes',

        'tiempos_validos':
            'Tiempos de recepción válidos',

    }

    filas_derivacion = [

        [

            etiqueta,

            derivacion[campo],

            derivacion[f'porcentaje_{campo}'],

        ]

        for campo, etiqueta in campos_derivacion.items()

    ]

    filas_derivacion.extend([

        [

            'Promedio de recepción en horas',

            derivacion['promedio_horas_recepcion'],

            None,

        ],

        [

            'Promedio de recepción en días',

            derivacion['promedio_dias_recepcion'],

            None,

        ],

    ])

    secciones['Derivación'] = filas_derivacion

    # HISTORICO ANUAL FILTRADO

    secciones['Histórico anual'] = [

        [

            str(fila['gestion']),

            fila['total'],

            round(
                fila['total'] * 100 / total,
                2
            ) if total else 0,

        ]

        for fila in obtener_historico_anual(
            queryset
        )

    ]

    # HISTORICO MENSUAL FILTRADO

    secciones['Histórico mensual'] = [

        [

            fila['mes'],

            fila['total'],

            round(
                fila['total'] * 100 / total,
                2
            ) if total else 0,

        ]

        for fila in obtener_historico_mensual(
            queryset
        )

    ]

    # CALIDAD DE DATOS

    secciones['Calidad de datos'] = [

        [

            f'{HOJAS_VARIABLES[campo]} - Sin información',

            informacion['sin_dato'],

            informacion['porcentaje_sin_dato'],

        ]

        for campo, informacion in variables.items()

    ]

    # FILTROS UTILIZADOS

        # FILTROS UTILIZADOS

    filtros_aplicados = {

        campo: (

            '; '.join(
                str(opcion)
                for opcion in valor
            )

            if isinstance(valor, (list, tuple))

            else str(valor)

        )

        for campo, valor in filtros.items()

        if campo != 'errores'

        and valor

    }

    return {

        'total': total,

        'indicadores': indicadores,

        'derivacion': derivacion,

        'filtros': filtros_aplicados,

        'secciones': secciones,

        'fecha_generacion': timezone.localtime(),

    }


# ==========================================================
# ENCABEZADO EXCEL
# ==========================================================

def configurar_hoja(hoja, titulo, total):

    hoja.sheet_view.showGridLines = False

    hoja.merge_cells('A1:C1')

    hoja['A1'] = texto_seguro(titulo)

    hoja['A1'].font = Font(

        name='Montserrat',

        size=15,

        bold=True,

        color=BLANCO,

    )

    hoja['A1'].fill = PatternFill(

        'solid',

        fgColor=GRIS_OSCURO

    )

    hoja['A1'].alignment = Alignment(

        horizontal='center',

        vertical='center',

        wrap_text=True,

    )

    hoja.row_dimensions[1].height = 34

    hoja.merge_cells('A2:C2')

    hoja['A2'] = (

        f'Plataforma BI Institucional | '

        f'Registros analizados: {total}'

    )

    hoja['A2'].font = Font(

        name='Montserrat',

        color=DORADO_OSCURO,

        bold=True,

        size=11,

    )

    hoja['A2'].alignment = Alignment(

        horizontal='center',

        vertical='center',

        wrap_text=True,

    )

    hoja.row_dimensions[2].height = 30

    hoja.column_dimensions['A'].width = 85

    hoja.column_dimensions['B'].width = 28

    hoja.column_dimensions['C'].width = 24

    hoja.freeze_panes = 'A5'


# ==========================================================
# ESTILOS DE TABLAS EXCEL
# ==========================================================

def escribir_tabla_excel(
    hoja,
    encabezados,
    filas
):

    for indice, encabezado in enumerate(

        encabezados,

        start=1

    ):

        celda = hoja.cell(

            row=4,

            column=indice,

            value=encabezado

        )

        celda.fill = PatternFill(

            'solid',

            fgColor=DORADO_OSCURO

        )

        celda.font = Font(

            name='Montserrat',

            bold=True,

            color=BLANCO,

            size=11,

        )

        celda.alignment = Alignment(

            horizontal='center',

            vertical='center',

            wrap_text=True,

        )

    hoja.row_dimensions[4].height = 28

    borde_inferior = Side(

        style='thin',

        color=BORDE

    )

    cantidad = 0

    for numero, fila in enumerate(

        filas,

        start=5

    ):

        cantidad += 1

        for columna, valor in enumerate(

            fila,

            start=1

        ):

            celda = hoja.cell(

                row=numero,

                column=columna,

                value=texto_seguro(valor)

            )

            celda.font = Font(

                name='Montserrat',

                size=10,

                color=GRIS_OSCURO,

            )

            celda.alignment = Alignment(

                horizontal=(

                    'right'

                    if isinstance(valor, (int, float))

                    else 'left'

                ),

                vertical='center',

                wrap_text=True,

            )

            celda.border = Border(

                bottom=borde_inferior

            )

            if numero % 2 == 0:

                celda.fill = PatternFill(

                    'solid',

                    fgColor=DORADO_CLARO

                )

            if isinstance(valor, int):

                celda.number_format = '#,##0'

            elif isinstance(valor, float):

                celda.number_format = '#,##0.00'

        hoja.row_dimensions[numero].height = 32

    if cantidad:

        hoja.auto_filter.ref = (

            f'A4:C{cantidad + 4}'

        )


# ==========================================================
# GENERAR ARCHIVO EXCEL
# ==========================================================

def generar_excel(reporte):

    libro = Workbook()

    libro.remove(libro.active)

    cantidad_filas = 0

    for nombre, filas in reporte['secciones'].items():

        hoja = libro.create_sheet(
            title=nombre
        )

        configurar_hoja(

            hoja,

            nombre.upper(),

            reporte['total']

        )

        encabezados = [

            'Indicador o categoría',

            'Valor',

            'Porcentaje (%)',

        ]

        escribir_tabla_excel(

            hoja,

            encabezados,

            filas

        )

        cantidad_filas += len(filas)

    # HOJA DE FILTROS Y METADATOS

    hoja = libro.create_sheet(
        title='Filtros'
    )

    configurar_hoja(

        hoja,

        'FILTROS Y DATOS DEL REPORTE',

        reporte['total']

    )

    filas = [

        [

            'Fecha de generación',

            reporte['fecha_generacion'].strftime(
                '%d/%m/%Y %H:%M:%S'
            ),

            '',

        ],

        [

            'Dashboard',

            TITULO_REPORTE,

            '',

        ],

        [

            'Tipo de reporte',

            'Estadístico agregado',

            '',

        ],

    ]

    if reporte['filtros']:

        for campo, valor in reporte['filtros'].items():

            filas.append([

                campo.replace('_', ' ').capitalize(),

                valor,

                '',

            ])

    else:

        filas.append([

            'Filtros aplicados',

            'Ninguno',

            '',

        ])

    escribir_tabla_excel(

        hoja,

        ['Parámetro', 'Valor', 'Observación'],

        filas

    )

    hoja.column_dimensions['B'].width = 65

    libro.active = 0

    archivo = BytesIO()

    libro.save(archivo)

    contenido = archivo.getvalue()

    archivo.close()

    libro.close()

    return contenido, cantidad_filas


# ==========================================================
# GENERAR ARCHIVO CSV
# ==========================================================

def generar_csv(reporte):

    archivo = StringIO(
        newline=''
    )

    escritor = csv.writer(

        archivo,

        delimiter=';',

        quoting=csv.QUOTE_ALL

    )

    escritor.writerow([

        'Sección',

        'Indicador o categoría',

        'Valor',

        'Porcentaje (%)',

    ])

    cantidad_filas = 0

    for seccion, filas in reporte['secciones'].items():

        for fila in filas:

            escritor.writerow([

                texto_seguro(seccion),

                *[
                    texto_seguro(valor)

                    for valor in fila
                ],

            ])

            cantidad_filas += 1

    for campo, valor in reporte['filtros'].items():

        escritor.writerow([

            'Filtros',

            texto_seguro(campo),

            texto_seguro(valor),

            '',

        ])

    contenido = archivo.getvalue().encode(
        'utf-8-sig'
    )

    archivo.close()

    return contenido, cantidad_filas


# ==========================================================
# REGISTRAR AUDITORIA OBLIGATORIA
# ==========================================================

def auditar_exportacion(
    request,
    accion,
    cantidad_filas
):

    evento = registrar_evento(

        accion=accion,

        resultado=EventoAuditoria.Resultado.EXITOSO,

        request=request,

        modulo='dashboards',

        recurso=CODIGO_DASHBOARD,

        descripcion=(

            'Exportación de reporte estadístico '

            'agregado de denuncias.'

        ),

        detalles={

            'dashboard': CODIGO_DASHBOARD,

            'cantidad_registros': cantidad_filas,

        },

        cantidad_registros=cantidad_filas,

        codigo_http=200,

        obligatorio=True,

    )

    if evento is None:

        raise ErrorAuditoriaObligatoria(

            'No se pudo registrar la exportación.'

        )


# ==========================================================
# RESPUESTA DE DESCARGA
# ==========================================================

def construir_respuesta(
    contenido,
    extension,
    tipo_contenido
):

    fecha = timezone.localtime().strftime(

        '%Y%m%d_%H%M%S'

    )

    nombre = (

        f'reporte_denuncias_{fecha}.{extension}'

    )

    respuesta = HttpResponse(

        contenido,

        content_type=tipo_contenido

    )

    respuesta['Content-Disposition'] = (

        f'attachment; filename="{nombre}"'

    )

    respuesta['X-Content-Type-Options'] = 'nosniff'

    return respuesta


# ==========================================================
# EXPORTAR EXCEL
# ==========================================================

@never_cache
@dashboard_requerido(
    CODIGO_DASHBOARD,
    exportar=True
)
@require_GET
def exportar_excel(request):

    filtros = obtener_filtros(
        request.GET
    )

    if filtros['errores']:

        return HttpResponseBadRequest(

            'Los filtros de exportación no son válidos.'

        )

    reporte = construir_reporte(
        filtros
    )

    contenido, cantidad = generar_excel(
        reporte
    )

    try:

        auditar_exportacion(

            request,

            EventoAuditoria.Accion.EXPORTACION_EXCEL,

            cantidad

        )

    except ErrorAuditoriaObligatoria:

        logger.error(
            'Exportación Excel cancelada por fallo de auditoría.'
        )

        return HttpResponse(

            'No fue posible registrar la auditoría '

            'de la exportación.',

            status=503

        )

    return construir_respuesta(

        contenido,

        'xlsx',

        'application/vnd.openxmlformats-officedocument.'

        'spreadsheetml.sheet'

    )


# ==========================================================
# EXPORTAR CSV
# ==========================================================

@never_cache
@dashboard_requerido(
    CODIGO_DASHBOARD,
    exportar=True
)
@require_GET
def exportar_csv(request):

    filtros = obtener_filtros(
        request.GET
    )

    if filtros['errores']:

        return HttpResponseBadRequest(

            'Los filtros de exportación no son válidos.'

        )

    reporte = construir_reporte(
        filtros
    )

    contenido, cantidad = generar_csv(
        reporte
    )

    try:

        auditar_exportacion(

            request,

            EventoAuditoria.Accion.EXPORTACION_CSV,

            cantidad

        )

    except ErrorAuditoriaObligatoria:

        logger.error(
            'Exportación CSV cancelada por fallo de auditoría.'
        )

        return HttpResponse(

            'No fue posible registrar la auditoría '

            'de la exportación.',

            status=503

        )

    return construir_respuesta(

        contenido,

        'csv',

        'text/csv; charset=utf-8'

    )

# ==========================================================
# EXPORTAR PDF
# ==========================================================

@never_cache
@dashboard_requerido(
    CODIGO_DASHBOARD,
    exportar=True
)
@require_GET
def exportar_pdf(request):

    from denuncias_bi.reportes_pdf import (
        generar_reporte_pdf
    )

    filtros = obtener_filtros(
        request.GET
    )

    if filtros['errores']:

        return HttpResponseBadRequest(

            'Los filtros de exportación no son válidos.'

        )

    reporte = construir_reporte(
        filtros
    )

    contenido, cantidad = generar_reporte_pdf(
        reporte
    )

    try:

        auditar_exportacion(

            request,

            EventoAuditoria.Accion.EXPORTACION_PDF,

            cantidad

        )

    except ErrorAuditoriaObligatoria:

        logger.error(

            'Exportación PDF cancelada por fallo de auditoría.'

        )

        return HttpResponse(

            'No fue posible registrar la auditoría '

            'de la exportación.',

            status=503

        )

    return construir_respuesta(

        contenido,

        'pdf',

        'application/pdf'

    )