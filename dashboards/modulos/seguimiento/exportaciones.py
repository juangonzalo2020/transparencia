
import csv

from functools import wraps
from io import BytesIO

from django.http import HttpResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache

from openpyxl import Workbook
from openpyxl.styles import (
    Font,
    PatternFill,
    Alignment,
    Border,
    Side,
)
from openpyxl.utils import get_column_letter

from dashboards.decorators import dashboard_requerido

from auditoria.models import EventoAuditoria
import logging

from django.views.decorators.http import require_GET

from auditoria.servicios import (
    registrar_evento,
    ErrorAuditoriaObligatoria,
)

logger = logging.getLogger(__name__)

from .views import aplicar_filtros

from .graficos import (
    calcular_indicadores,
    grafico_cumplimiento,
    grafico_porcentajes,
    grafico_distribucion,
    grafico_por_tipo,
    grafico_historico,
    ETAPAS,
)

from .reportes_pdf import generar_reporte_pdf


# ==========================================
# COLORES INSTITUCIONALES
# ==========================================

AZUL = '17365D'
VERDE = '16836B'
BLANCO = 'FFFFFF'
DORADO = 'C5A059'
GRIS = 'F4F6F9'


ENCABEZADOS = [
    'Código entidad',
    'Entidad',
    'Tipo',
    'Gestión',
    'Informe inicial',
    'Acto inicial',
    'Informe final',
    'Acto final',
]


# ==========================================
# PROTECCION CONTRA FORMULAS MALICIOSAS
# ==========================================

def texto_seguro(valor):

    if valor is None:
        return ''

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


# ==========================================
# OBTENER FILAS DEL REPORTE
# ==========================================

def obtener_filas(df):

    for registro in df.to_dict('records'):

        yield [
            texto_seguro(
                registro['codigo_entidad']
            ),
            texto_seguro(
                registro['nombre_entidad']
            ),
            texto_seguro(
                registro['tipo']
            ),
            int(registro['gestion']),
            'Sí' if registro['informe_inicial'] else 'No',
            'Sí' if registro['acto_inicial'] else 'No',
            'Sí' if registro['informe_final'] else 'No',
            'Sí' if registro['acto_final'] else 'No',
        ]


# ==========================================
# ESTILOS DE ENCABEZADOS EXCEL
# ==========================================

def estilo_encabezado(hoja, fila):

    for celda in hoja[fila]:

        celda.fill = PatternFill(
            'solid',
            fgColor=AZUL
        )

        celda.font = Font(
            color=BLANCO,
            bold=True,
            size=11
        )

        celda.alignment = Alignment(
            horizontal='center',
            vertical='center',
            wrap_text=True
        )

    hoja.row_dimensions[fila].height = 30


# ==========================================
# AJUSTAR COLUMNAS EXCEL
# ==========================================

def ajustar_columnas(hoja):

    for columna in hoja.columns:

        longitud = 0

        letra = get_column_letter(
            columna[0].column
        )

        for celda in columna:

            if celda.value is not None:

                longitud = max(
                    longitud,
                    len(str(celda.value))
                )

        hoja.column_dimensions[letra].width = min(
            max(longitud + 4, 15),
            75
        )


# ==========================================
# GENERAR NOMBRE DEL ARCHIVO
# ==========================================

def nombre_archivo(gestion, extension):

    fecha = timezone.localtime().strftime(
        '%Y%m%d_%H%M%S'
    )

    return (
        f'Seguimiento_Institucional_'
        f'{gestion}_{fecha}.{extension}'
    )


# ==========================================
# AUDITORIA DE EXPORTACIONES FALLIDAS
# ==========================================

def auditar_exportacion(accion, formato):

    def decorador(vista):

        @wraps(vista)
        def wrapper(request, *args, **kwargs):

            try:

                return vista(
                    request,
                    *args,
                    **kwargs
                )

            except ErrorAuditoriaObligatoria:

                logger.error(
                    'Exportacion de seguimiento bloqueada: '
                    'registro obligatorio no disponible.'
                )

                respuesta = HttpResponse(
                    'No fue posible registrar la auditoria '
                    'de la exportacion. '
                    'El archivo no sera entregado.',
                    status=503,
                    content_type='text/plain; charset=utf-8',
                )

                respuesta['Cache-Control'] = (
                    'no-store, no-cache, '
                    'must-revalidate, private'
                )

                respuesta['X-Content-Type-Options'] = (
                    'nosniff'
                )

                return respuesta

            except Exception as error:

                logger.error(
                    'Error al generar reporte de '
                    'seguimiento institucional: %s',
                    type(error).__name__,
                )

                registrar_evento(

                    accion=accion,

                    resultado=(
                        EventoAuditoria.Resultado.FALLIDO
                    ),

                    request=request,

                    modulo='dashboards',

                    recurso='seguimiento-institucional',

                    descripcion=(
                        'Error al generar el reporte.'
                    ),

                    detalles={

                        'dashboard':
                            'seguimiento-institucional',

                        'formato': formato,

                        'motivo':
                            'ERROR_GENERACION_REPORTE',

                    },

                    codigo_http=500,

                )

                respuesta = HttpResponse(
                    'No fue posible generar el reporte '
                    'solicitado. Comuniquese con el '
                    'administrador del sistema.',
                    status=500,
                    content_type='text/plain; charset=utf-8',
                )

                respuesta['Cache-Control'] = (
                    'no-store, no-cache, '
                    'must-revalidate, private'
                )

                respuesta['X-Content-Type-Options'] = (
                    'nosniff'
                )

                return respuesta

        return wrapper

    return decorador

# ==========================================
# AUDITORIA DE EXPORTACIONES EXITOSAS
# ==========================================

def registrar_exportacion(
    request,
    accion,
    formato,
    filtros,
    df,
    respuesta,
):

    cantidad = len(df)

    respuesta['X-Content-Type-Options'] = (
        'nosniff'
    )

    respuesta['Cache-Control'] = (
        'no-store, no-cache, '
        'must-revalidate, private'
    )

    registrar_evento(

        accion=accion,

        resultado=(
            EventoAuditoria.Resultado.EXITOSO
        ),

        request=request,

        modulo='dashboards',

        recurso='seguimiento-institucional',

        descripcion=(
            f'Reporte {formato} generado correctamente.'
        ),

        detalles={

            'dashboard':
                'seguimiento-institucional',

            'formato': formato,

            'motivo': 'REPORTE_GENERADO',

            'gestion': (
                int(filtros['gestion'])
                if filtros['gestion'] is not None
                else None
            ),

            'tipo': filtros['tipo'],

            'entidad_id': (
                int(filtros['entidad_id'])
                if filtros['entidad_id'] is not None
                else None
            ),

            'etapa': filtros['etapa'],

            'estado': filtros['estado'],

            'cantidad_registros': cantidad,

        },

        cantidad_registros=cantidad,

        codigo_http=respuesta.status_code,

        obligatorio=True,

    )

    return respuesta

# ==========================================
# EXPORTACION EXCEL
# ==========================================

@never_cache
@dashboard_requerido(
    'seguimiento-institucional',
    exportar=True
)
@require_GET
@auditar_exportacion(
    EventoAuditoria.Accion.EXPORTACION_EXCEL,
    'EXCEL'
)
def exportar_excel(request):

    (
        df,
        df_historico,
        gestiones,
        tipos,
        filtros,
    ) = aplicar_filtros(request)

    indicadores = calcular_indicadores(df)

    libro = Workbook()

    # ======================================
    # HOJA 1: RESUMEN
    # ======================================

    resumen = libro.active

    resumen.title = 'Resumen'

    resumen.merge_cells('A1:E1')

    resumen['A1'] = (
        'PRESIDENCIA DEL ESTADO '
        'PLURINACIONAL DE BOLIVIA'
    )

    resumen['A1'].font = Font(
        bold=True,
        size=16,
        color=BLANCO
    )

    resumen['A1'].fill = PatternFill(
        'solid',
        fgColor=AZUL
    )

    resumen['A1'].alignment = Alignment(
        horizontal='center',
        vertical='center'
    )

    resumen.row_dimensions[1].height = 35

    resumen.merge_cells('A2:E2')

    resumen['A2'] = (
        'REPORTE DE SEGUIMIENTO INSTITUCIONAL'
    )

    resumen['A2'].font = Font(
        bold=True,
        size=13,
        color=AZUL
    )

    resumen['A2'].alignment = Alignment(
        horizontal='center'
    )

    resumen.append([])

    resumen.append([
        'Gestión',
        filtros['gestion']
    ])

    resumen.append([
        'Total de entidades',
        indicadores['total_entidades']
    ])

    resumen.append([
        'Fecha de generación',
        timezone.localtime().strftime(
            '%d/%m/%Y %H:%M:%S'
        )
    ])

    resumen.append([
        'Generado por',
        texto_seguro(request.user.username)
    ])

    resumen.append([])

    resumen.append([
        'Etapa',
        'Total',
        'Cumplidos',
        'Pendientes',
        'Cumplimiento',
    ])

    estilo_encabezado(resumen, 9)

    for etapa in indicadores['etapas']:

        resumen.append([
            etapa['nombre'],
            indicadores['total_entidades'],
            etapa['cumplidos'],
            etapa['pendientes'],
            etapa['porcentaje'] / 100,
        ])

        resumen.cell(
            row=resumen.max_row,
            column=5
        ).number_format = '0.00%'

    resumen.column_dimensions['A'].width = 35

    for letra in ['B', 'C', 'D', 'E']:

        resumen.column_dimensions[
            letra
        ].width = 24

    resumen.sheet_view.showGridLines = False

    # ======================================
    # HOJA 2: SEGUIMIENTO
    # ======================================

    seguimiento = libro.create_sheet(
        'Seguimiento'
    )

    seguimiento.append(ENCABEZADOS)

    estilo_encabezado(seguimiento, 1)

    for fila in obtener_filas(df):

        seguimiento.append(fila)

    borde = Border(
        bottom=Side(
            style='thin',
            color='DCE3EB'
        )
    )

    for fila in seguimiento.iter_rows(
        min_row=2
    ):

        for celda in fila:

            celda.border = borde

            celda.alignment = Alignment(
                vertical='center'
            )

            if celda.row % 2 == 0:

                celda.fill = PatternFill(
                    'solid',
                    fgColor=GRIS
                )

            if celda.column >= 5:

                celda.alignment = Alignment(
                    horizontal='center'
                )

                if celda.value == 'Sí':

                    celda.fill = PatternFill(
                        'solid',
                        fgColor='DCFCE7'
                    )

                    celda.font = Font(
                        color='166534',
                        bold=True
                    )

                else:

                    celda.fill = PatternFill(
                        'solid',
                        fgColor='FEE2E2'
                    )

                    celda.font = Font(
                        color='991B1B',
                        bold=True
                    )

    seguimiento.freeze_panes = 'C2'

    seguimiento.auto_filter.ref = (
        seguimiento.dimensions
    )

    seguimiento.sheet_view.showGridLines = False

    ajustar_columnas(seguimiento)

    # ======================================
    # HOJA 3: FILTROS APLICADOS
    # ======================================

    hoja_filtros = libro.create_sheet(
        'Filtros aplicados'
    )

    hoja_filtros.append([
        'Filtro',
        'Valor seleccionado'
    ])

    estilo_encabezado(hoja_filtros, 1)

    hoja_filtros.append([
        'Gestión',
        filtros['gestion']
    ])

    hoja_filtros.append([
        'Tipo de entidad',
        texto_seguro(
            filtros['tipo'] or 'Todas'
        )
    ])

    hoja_filtros.append([
        'Búsqueda',
        texto_seguro(
            filtros['busqueda'] or 'Sin búsqueda'
        )
    ])

    hoja_filtros.append([
        'Etapa',
        ETAPAS.get(
            filtros['etapa'],
            'Todas'
        )
    ])

    hoja_filtros.append([
        'Estado',
        filtros['estado'].capitalize()
        or 'Todos'
    ])

    hoja_filtros.append([
        'Total de registros',
        len(df)
    ])

    ajustar_columnas(hoja_filtros)

    hoja_filtros.sheet_view.showGridLines = False

    # ======================================
    # GENERAR ARCHIVO EN MEMORIA
    # ======================================

    memoria = BytesIO()

    libro.save(memoria)

    respuesta = HttpResponse(

        memoria.getvalue(),

        content_type=(
            'application/vnd.openxmlformats-'
            'officedocument.spreadsheetml.sheet'
        )

    )

    archivo = nombre_archivo(
        filtros['gestion'],
        'xlsx'
    )

    respuesta['Content-Disposition'] = (
        f'attachment; filename="{archivo}"'
    )

    # ======================================
    # REGISTRAR AUDITORIA EXCEL
    # ======================================

    return registrar_exportacion(

        request,

        EventoAuditoria.Accion.EXPORTACION_EXCEL,

        'EXCEL',

        filtros,

        df,

        respuesta,

    )


# ==========================================
# EXPORTACION CSV
# ==========================================

@never_cache
@dashboard_requerido(
    'seguimiento-institucional',
    exportar=True
)
@require_GET
@auditar_exportacion(
    EventoAuditoria.Accion.EXPORTACION_CSV,
    'CSV'
)
def exportar_csv(request):

    (
        df,
        df_historico,
        gestiones,
        tipos,
        filtros,
    ) = aplicar_filtros(request)

    respuesta = HttpResponse(
        content_type='text/csv; charset=utf-8'
    )

    archivo = nombre_archivo(
        filtros['gestion'],
        'csv'
    )

    respuesta['Content-Disposition'] = (
        f'attachment; filename="{archivo}"'
    )

    # ======================================
    # BOM UTF-8 PARA COMPATIBILIDAD CON EXCEL
    # ======================================

    respuesta.write('\ufeff')

    escritor = csv.writer(
        respuesta,
        delimiter=';'
    )

    escritor.writerow(ENCABEZADOS)

    for fila in obtener_filas(df):

        escritor.writerow(fila)

    # ======================================
    # REGISTRAR AUDITORIA CSV
    # ======================================

    return registrar_exportacion(

        request,

        EventoAuditoria.Accion.EXPORTACION_CSV,

        'CSV',

        filtros,

        df,

        respuesta,

    )


# ==========================================
# EXPORTACION PDF INSTITUCIONAL
# ==========================================

@never_cache
@dashboard_requerido(
    'seguimiento-institucional',
    exportar=True
)
@require_GET
@auditar_exportacion(
    EventoAuditoria.Accion.EXPORTACION_PDF,
    'PDF'
)
def exportar_pdf(request):

    (
        df,
        df_historico,
        gestiones,
        tipos,
        filtros,
    ) = aplicar_filtros(request)

    figuras = {}

    # ======================================
    # GRAFICOS DE LA GESTION SELECCIONADA
    # ======================================

    if not df.empty:

        figuras = {

            'cumplimiento':
                grafico_cumplimiento(df),

            'porcentajes':
                grafico_porcentajes(df),

            'distribucion':
                grafico_distribucion(df),

            'por_tipo':
                grafico_por_tipo(df),

        }

    # ======================================
    # GRAFICO HISTORICO
    # ======================================

    if not df_historico.empty:

        figuras['historico'] = grafico_historico(
            df_historico
        )

    # ======================================
    # USUARIO GENERADOR DEL REPORTE
    # ======================================

    usuario = (
        request.user.get_full_name().strip()
        or request.user.username
    )

    # ======================================
    # GENERAR DOCUMENTO PDF
    # ======================================

    memoria = generar_reporte_pdf(

        df=df,

        filtros=filtros,

        usuario=usuario,

        figuras=figuras,

        incluir_detalle=True,

    )

    # ======================================
    # RESPUESTA HTTP
    # ======================================

    respuesta = HttpResponse(

        memoria.getvalue(),

        content_type='application/pdf',

    )

    archivo = nombre_archivo(

        filtros['gestion'],

        'pdf',

    )

    respuesta['Content-Disposition'] = (
        f'attachment; filename="{archivo}"'
    )

    respuesta['X-Content-Type-Options'] = 'nosniff'

    # ======================================
    # REGISTRAR AUDITORIA PDF
    # ======================================

    return registrar_exportacion(

        request,

        EventoAuditoria.Accion.EXPORTACION_PDF,

        'PDF',

        filtros,

        df,

        respuesta,

    )
