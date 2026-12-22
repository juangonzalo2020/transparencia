
import csv
import json
import logging
import re

from io import BytesIO

from django.http import HttpResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

from auditoria.models import EventoAuditoria

from auditoria.decorators import auditoria_requerida

from auditoria.servicios import (
    registrar_evento,
    ErrorAuditoriaObligatoria,
)

from auditoria.consultas import (
    obtener_filtros,
    consultar_eventos,
    calcular_indicadores,
    obtener_eventos_por_accion,
    obtener_eventos_por_resultado,
    obtener_eventos_por_modulo,
    obtener_exportaciones_por_formato,
)

from auditoria.graficos import (
    generar_graficos_auditoria,
)

from auditoria.reportes_pdf import (
    generar_reporte_pdf_auditoria,
    INDICADORES_REPORTE,
    FILTROS_REPORTE,
)


logger = logging.getLogger(__name__)


# ==========================================
# CONFIGURACION DE EXPORTACIONES
# ==========================================

LIMITES_EXPORTACION = {

    'PDF': 5000,

    'EXCEL': 50000,

    'CSV': 50000,

}


ACCIONES_EXPORTACION = {

    'PDF': EventoAuditoria.Accion.EXPORTACION_PDF,

    'EXCEL': EventoAuditoria.Accion.EXPORTACION_EXCEL,

    'CSV': EventoAuditoria.Accion.EXPORTACION_CSV,

}


GRIS_OSCURO = '303030'
DORADO = 'BCA45E'
DORADO_OSCURO = '80692F'
BLANCO = 'FFFFFF'
MARFIL = 'F7F5EF'

VERDE = '16836B'
ROJO = 'B91C1C'


ENCABEZADOS = [

    'ID',

    'Fecha y hora',

    'ID de usuario',

    'Nombre de usuario',

    'Nombre completo',

    'Rol',

    'Acción',

    'Resultado',

    'Módulo',

    'Recurso',

    'Descripción',

    'Cantidad de registros',

    'Dirección IP',

    'Agente de usuario',

    'Método HTTP',

    'Ruta',

    'Código HTTP',

    'Detalles adicionales',

]


CARACTERES_INVALIDOS = re.compile(
    r'[\x00-\x08\x0b\x0c\x0e-\x1f]'
)


# ==========================================
# PROTECCION CONTRA INYECCION DE FORMULAS
# ==========================================

def texto_seguro(valor):

    if valor is None:

        return ''

    texto = CARACTERES_INVALIDOS.sub(
        '',
        str(valor)
    )

    if (

        texto.lstrip().startswith(

            ('=', '+', '-', '@', '＝', '＋', '－', '＠')

        )

        or texto.startswith(

            ('\t', '\r', '\n')

        )

    ):

        texto = "'" + texto

    return texto


# ==========================================
# FECHAS Y NOMBRES DE ARCHIVOS
# ==========================================

def fecha_formateada(fecha):

    return timezone.localtime(
        fecha
    ).strftime('%d/%m/%Y %H:%M:%S')


def nombre_archivo(extension):

    fecha = timezone.localtime().strftime(
        '%Y%m%d_%H%M%S'
    )

    return f'Auditoria_Plataforma_BI_{fecha}.{extension}'


# ==========================================
# OBTENER FILAS DEL HISTORIAL
# ==========================================

def obtener_filas(eventos):

    for evento in eventos:

        detalles = json.dumps(

            evento.detalles,

            ensure_ascii=False,

            sort_keys=True,

            default=str,

        )

        yield [

            evento.pk,

            fecha_formateada(
                evento.fecha_evento
            ),

            evento.usuario_id
            if evento.usuario_id is not None
            else '',

            texto_seguro(
                evento.nombre_usuario
            ),

            texto_seguro(
                evento.nombre_completo
            ),

            texto_seguro(
                evento.rol_usuario
            ),

            texto_seguro(
                evento.get_accion_display()
            ),

            texto_seguro(
                evento.get_resultado_display()
            ),

            texto_seguro(
                evento.modulo
            ),

            texto_seguro(
                evento.recurso
            ),

            texto_seguro(
                evento.descripcion
            ),

            evento.cantidad_registros
            if evento.cantidad_registros is not None
            else '',

            texto_seguro(
                evento.direccion_ip
            ),

            texto_seguro(
                evento.agente_usuario
            ),

            texto_seguro(
                evento.metodo_http
            ),

            texto_seguro(
                evento.ruta
            ),

            evento.codigo_http
            if evento.codigo_http is not None
            else '',

            texto_seguro(detalles),

        ]


# ==========================================
# ESTILOS EXCEL
# ==========================================

def estilo_encabezado(hoja, fila=1):

    for celda in hoja[fila]:

        celda.fill = PatternFill(

            fill_type='solid',

            fgColor=GRIS_OSCURO,

        )

        celda.font = Font(

            name='Calibri',

            color=BLANCO,

            bold=True,

            size=11,

        )

        celda.alignment = Alignment(

            horizontal='center',

            vertical='center',

            wrap_text=True,

        )

    hoja.row_dimensions[fila].height = 30


def ajustar_columnas(hoja):

    for columna in hoja.columns:

        longitud = max(

            (

                len(str(celda.value))

                for celda in columna

                if celda.value is not None

            ),

            default=10,

        )

        letra = get_column_letter(
            columna[0].column
        )

        hoja.column_dimensions[letra].width = min(

            max(longitud + 4, 15),

            65,

        )


def configurar_hoja(hoja):

    hoja.sheet_view.showGridLines = False

    hoja.freeze_panes = 'A2'


def agregar_fila_excel(hoja, valores):

    fila = []

    for valor in valores:

        if isinstance(valor, str):

            if len(valor) > 32767:

                raise ValueError(
                    'Un campo supera el límite de Excel.'
                )

        fila.append(valor)

    hoja.append(fila)


# ==========================================
# GENERAR REPORTE EXCEL
# ==========================================

def generar_excel(
    eventos,
    filtros,
    indicadores,
    queryset,
    usuario
):

    libro = Workbook()

    # ======================================
    # HOJA 1: RESUMEN
    # ======================================

    resumen = libro.active

    resumen.title = 'Resumen'

    resumen.merge_cells('A1:D1')

    resumen['A1'] = (
        'PRESIDENCIA DEL ESTADO '
        'PLURINACIONAL DE BOLIVIA'
    )

    resumen['A1'].font = Font(

        bold=True,

        size=16,

        color=BLANCO,

    )

    resumen['A1'].fill = PatternFill(

        fill_type='solid',

        fgColor=GRIS_OSCURO,

    )

    resumen['A1'].alignment = Alignment(

        horizontal='center',

        vertical='center',

    )

    resumen.row_dimensions[1].height = 35

    resumen.merge_cells('A2:D2')

    resumen['A2'] = (
        'REPORTE DE AUDITORÍA Y TRAZABILIDAD'
    )

    resumen['A2'].font = Font(

        bold=True,

        size=14,

        color=DORADO_OSCURO,

    )

    resumen['A2'].alignment = Alignment(

        horizontal='center',

        vertical='center',

    )

    resumen.row_dimensions[2].height = 28

    resumen.append([])

    resumen.append([

        'Generado por',

        texto_seguro(usuario),

    ])

    resumen.append([

        'Fecha de generación',

        fecha_formateada(timezone.now()),

    ])

    resumen.append([

        'Clasificación',

        'Uso institucional restringido',

    ])

    resumen.append([])

    resumen.append([

        'Indicador',

        'Cantidad',

    ])

    estilo_encabezado(resumen, 8)

    for campo, nombre in INDICADORES_REPORTE:

        resumen.append([

            nombre,

            indicadores.get(campo, 0),

        ])

    resumen.append([])

    resumen.append([

        'Resultado',

        'Cantidad',

        'Porcentaje',

    ])

    estilo_encabezado(
        resumen,
        resumen.max_row
    )

    resultados = (

        (
            'Exitosos',
            'eventos_exitosos',
            'porcentaje_exitosos'
        ),

        (
            'Fallidos',
            'eventos_fallidos',
            'porcentaje_fallidos'
        ),

        (
            'Denegados',
            'eventos_denegados',
            'porcentaje_denegados'
        ),

    )

    for nombre, campo, porcentaje in resultados:

        resumen.append([

            nombre,

            indicadores.get(campo, 0),

            indicadores.get(porcentaje, 0) / 100,

        ])

        resumen.cell(

            row=resumen.max_row,

            column=3,

        ).number_format = '0.00%'

    resumen.column_dimensions['A'].width = 44

    resumen.column_dimensions['B'].width = 28

    resumen.column_dimensions['C'].width = 22

    resumen.column_dimensions['D'].width = 22

    resumen.sheet_view.showGridLines = False

    # ======================================
    # HOJA 2: HISTORIAL DE AUDITORIA
    # ======================================

    historial = libro.create_sheet(
        'Historial de auditoría'
    )

    historial.append(ENCABEZADOS)

    estilo_encabezado(historial)

    for fila in obtener_filas(eventos):

        agregar_fila_excel(
            historial,
            fila
        )

    for fila in historial.iter_rows(min_row=2):

        celda_resultado = fila[7]

        resultado = str(
            celda_resultado.value or ''
        ).casefold()

        if resultado == 'exitoso':

            celda_resultado.font = Font(

                color=VERDE,

                bold=True,

            )

        elif resultado == 'fallido':

            celda_resultado.font = Font(

                color=ROJO,

                bold=True,

            )

        elif resultado == 'denegado':

            celda_resultado.font = Font(

                color=DORADO_OSCURO,

                bold=True,

            )

    configurar_hoja(historial)

    historial.freeze_panes = 'C2'

    historial.auto_filter.ref = historial.dimensions

    anchos = [

        12, 24, 15, 25, 35, 20,

        38, 18, 22, 35, 65, 22,

        28, 65, 18, 55, 18, 65,

    ]

    for indice, ancho in enumerate(
        anchos,
        start=1
    ):

        historial.column_dimensions[

            get_column_letter(indice)

        ].width = ancho

    # ======================================
    # HOJA 3: FILTROS APLICADOS
    # ======================================

    hoja_filtros = libro.create_sheet(
        'Filtros aplicados'
    )

    hoja_filtros.append([

        'Filtro',

        'Valor aplicado',

    ])

    estilo_encabezado(hoja_filtros)

    for campo, nombre in FILTROS_REPORTE:

        valor = filtros.get(campo)

        if campo in (
            'fecha_desde',
            'fecha_hasta'
        ) and valor:

            valor = valor.strftime('%d/%m/%Y')

        hoja_filtros.append([

            nombre,

            texto_seguro(valor or 'Todos'),

        ])

    hoja_filtros.append([

        'Total de registros',

        len(eventos),

    ])

    ajustar_columnas(hoja_filtros)

    configurar_hoja(hoja_filtros)

    # ======================================
    # HOJA 4: DISTRIBUCION ESTADISTICA
    # ======================================

    estadisticas = libro.create_sheet(
        'Distribución estadística'
    )

    estadisticas.append([

        'Categoría',

        'Descripción',

        'Cantidad',

    ])

    estilo_encabezado(estadisticas)

    for registro in obtener_eventos_por_accion(queryset):

        estadisticas.append([

            'Acción',

            texto_seguro(registro['nombre']),

            registro['total'],

        ])

    for registro in obtener_eventos_por_resultado(queryset):

        estadisticas.append([

            'Resultado',

            texto_seguro(registro['nombre']),

            registro['total'],

        ])

    for registro in obtener_eventos_por_modulo(queryset):

        estadisticas.append([

            'Módulo',

            texto_seguro(
                registro['modulo'] or 'Sin módulo'
            ),

            registro['total'],

        ])

    for registro in obtener_exportaciones_por_formato(queryset):

        estadisticas.append([

            'Exportación',

            texto_seguro(registro['formato']),

            registro['total'],

        ])

    ajustar_columnas(estadisticas)

    configurar_hoja(estadisticas)

    estadisticas.auto_filter.ref = (
        estadisticas.dimensions
    )

    # ======================================
    # GENERAR ARCHIVO EN MEMORIA
    # ======================================

    memoria = BytesIO()

    libro.save(memoria)

    libro.close()

    memoria.seek(0)

    return memoria.getvalue()


# ==========================================
# GENERAR REPORTE CSV
# ==========================================

def generar_csv(eventos):

    respuesta = HttpResponse(

        content_type='text/csv; charset=utf-8'

    )

    # BOM UTF-8 PARA EXCEL

    respuesta.write('\ufeff')

    escritor = csv.writer(

        respuesta,

        delimiter=';',

        quoting=csv.QUOTE_ALL,

    )

    escritor.writerow(ENCABEZADOS)

    for fila in obtener_filas(eventos):

        escritor.writerow(fila)

    return respuesta


# ==========================================
# REGISTRAR EXPORTACIONES
# ==========================================

def auditar_exportacion(

    request,

    formato,

    resultado,

    motivo,

    cantidad=None,

    codigo_http=None,

    obligatorio=False,

):

    return registrar_evento(

        accion=ACCIONES_EXPORTACION[formato],

        resultado=resultado,

        request=request,

        modulo='auditoria',

        recurso='panel_auditoria',

        descripcion=(
            f'Exportación de auditoría en formato {formato}.'
        ),

        detalles={

            'dashboard': 'panel-auditoria',

            'formato': formato,

            'motivo': motivo,

            'cantidad_registros': cantidad,

        },

        cantidad_registros=cantidad,

        codigo_http=codigo_http,

        obligatorio=obligatorio,

    )


# ==========================================
# RESPUESTAS DE ERROR
# ==========================================

def respuesta_error(mensaje, estado):

    return HttpResponse(

        mensaje,

        status=estado,

        content_type='text/plain; charset=utf-8',

    )


# ==========================================
# CONTROL CENTRALIZADO DE EXPORTACIONES
# ==========================================

def procesar_exportacion(request, formato):

    resultado = EventoAuditoria.Resultado

    cantidad = None

    try:

        filtros = obtener_filtros(
            request.GET
        )

        if filtros['errores']:

            auditar_exportacion(

                request,

                formato,

                resultado.FALLIDO,

                'FILTROS_INVALIDOS',

                codigo_http=400,

            )

            return respuesta_error(

                'Los filtros seleccionados no son válidos.',

                400,

            )

        queryset = consultar_eventos(filtros)

        limite = LIMITES_EXPORTACION[formato]

        # MATERIALIZAR COMO MAXIMO LIMITE + 1

        eventos = list(
            queryset[:limite + 1]
        )

        if len(eventos) > limite:

            auditar_exportacion(

                request,

                formato,

                resultado.FALLIDO,

                'LIMITE_REGISTROS_EXCEDIDO',

                codigo_http=400,

            )

            return respuesta_error(

                f'La exportación {formato} permite un máximo '
                f'de {limite} registros. Reduzca el periodo '
                'o aplique filtros adicionales.',

                400,

            )

        cantidad = len(eventos)

        # FIJAR EL CONJUNTO DE EVENTOS EXPORTADOS

        identificadores = [

            evento.pk

            for evento in eventos

        ]

        queryset_reporte = EventoAuditoria.objects.filter(

            pk__in=identificadores

        )

        usuario = (

            request.user.get_full_name().strip()

            or request.user.username

        )

        # ==================================
        # PDF
        # ==================================

        if formato == 'PDF':

            indicadores = calcular_indicadores(
                queryset_reporte
            )

            figuras = (

                generar_graficos_auditoria(
                    queryset_reporte
                )

                if eventos

                else {}

            )

            memoria = generar_reporte_pdf_auditoria(

                eventos=eventos,

                filtros=filtros,

                indicadores=indicadores,

                usuario=usuario,

                figuras=figuras,

            )

            respuesta = HttpResponse(

                memoria.getvalue(),

                content_type='application/pdf',

            )

            extension = 'pdf'

        # ==================================
        # EXCEL
        # ==================================

        elif formato == 'EXCEL':

            indicadores = calcular_indicadores(
                queryset_reporte
            )

            datos = generar_excel(

                eventos=eventos,

                filtros=filtros,

                indicadores=indicadores,

                queryset=queryset_reporte,

                usuario=usuario,

            )

            respuesta = HttpResponse(

                datos,

                content_type=(
                    'application/vnd.openxmlformats-'
                    'officedocument.spreadsheetml.sheet'
                ),

            )

            extension = 'xlsx'

        # ==================================
        # CSV
        # ==================================

        elif formato == 'CSV':

            respuesta = generar_csv(eventos)

            extension = 'csv'

        else:

            return respuesta_error(

                'Formato de exportación no disponible.',

                400,

            )

        # ==================================
        # CONFIGURAR DESCARGA
        # ==================================

        archivo = nombre_archivo(extension)

        respuesta['Content-Disposition'] = (

            f'attachment; filename="{archivo}"'

        )

        respuesta['X-Content-Type-Options'] = 'nosniff'

        respuesta['Cache-Control'] = (

            'no-store, no-cache, must-revalidate, private'

        )

        # ==================================
        # AUDITORIA OBLIGATORIA
        # ==================================

        auditar_exportacion(

            request,

            formato,

            resultado.EXITOSO,

            'REPORTE_GENERADO',

            cantidad=cantidad,

            codigo_http=200,

            obligatorio=True,

        )

        return respuesta

    except ErrorAuditoriaObligatoria:

        logger.error(

            'Exportación de auditoría bloqueada: '
            'registro obligatorio no disponible.'

        )

        return respuesta_error(

            'No fue posible registrar la auditoría '
            'de la exportación. El archivo no será entregado.',

            503,

        )

    except Exception as error:

        logger.error(

            'Error al generar reporte de auditoría: %s',

            type(error).__name__,

        )

        auditar_exportacion(

            request,

            formato,

            resultado.FALLIDO,

            'ERROR_GENERACION_REPORTE',

            cantidad=cantidad,

            codigo_http=500,

        )

        return respuesta_error(

            'No fue posible generar el reporte solicitado. '
            'Comuníquese con el administrador del sistema.',

            500,

        )


# ==========================================
# VISTAS DE EXPORTACION
# ==========================================

@never_cache
@auditoria_requerida
@require_GET
def exportar_pdf(request):

    return procesar_exportacion(

        request,

        'PDF',

    )


@never_cache
@auditoria_requerida
@require_GET
def exportar_excel(request):

    return procesar_exportacion(

        request,

        'EXCEL',

    )


@never_cache
@auditoria_requerida
@require_GET
def exportar_csv(request):

    return procesar_exportacion(

        request,

        'CSV',

    )
