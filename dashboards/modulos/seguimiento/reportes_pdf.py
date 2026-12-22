from io import BytesIO
from xml.sax.saxutils import escape

from django.contrib.staticfiles import finders
from django.utils import timezone

from reportlab.lib import colors
from reportlab.lib import utils
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm

from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    LongTable,
    TableStyle,
    Image,
    PageBreak,
    KeepTogether,
)

from .graficos import (
    calcular_indicadores,
    grafico_avance_general,
    ETAPAS,
)


# ==========================================
# IDENTIDAD VISUAL INSTITUCIONAL
# ==========================================

GRIS_OSCURO = colors.HexColor('#303030')
GRIS_MEDIO = colors.HexColor('#666666')
GRIS_CLARO = colors.HexColor('#F4F4F4')
GRIS_BORDE = colors.HexColor('#DDDDDD')

DORADO = colors.HexColor('#BCA45E')
DORADO_OSCURO = colors.HexColor('#80692F')

VERDE = colors.HexColor('#16836B')
ROJO = colors.HexColor('#B91C1C')

VERDE_CLARO = colors.HexColor('#E8F5EF')
ROJO_CLARO = colors.HexColor('#FDECEC')

BLANCO = colors.white

ANCHO_PAGINA, ALTO_PAGINA = A4

MARGEN = 16 * mm

ANCHO_UTIL = ANCHO_PAGINA - (MARGEN * 2)


# ==========================================
# FORMATOS
# ==========================================

def numero(valor):

    return f'{int(valor):,}'.replace(',', '.')


def porcentaje(valor):

    return f'{float(valor):.2f}'.replace('.', ',') + '%'


def texto(valor):

    if valor is None:
        return ''

    return escape(str(valor))


# ==========================================
# ESTILOS DEL DOCUMENTO
# ==========================================

def obtener_estilos():

    return {

        'titulo': ParagraphStyle(
            name='TituloReporte',
            fontName='Helvetica-Bold',
            fontSize=17,
            leading=21,
            textColor=GRIS_OSCURO,
            alignment=TA_CENTER,
            spaceAfter=8,
        ),

        'subtitulo': ParagraphStyle(
            name='SubtituloReporte',
            fontName='Helvetica-Bold',
            fontSize=12,
            leading=15,
            textColor=DORADO_OSCURO,
            alignment=TA_CENTER,
            spaceAfter=10,
        ),

        'seccion': ParagraphStyle(
            name='SeccionReporte',
            fontName='Helvetica-Bold',
            fontSize=12,
            leading=16,
            textColor=GRIS_OSCURO,
            spaceBefore=10,
            spaceAfter=8,
        ),

        'normal': ParagraphStyle(
            name='TextoReporte',
            fontName='Helvetica',
            fontSize=9,
            leading=13,
            textColor=GRIS_OSCURO,
            alignment=TA_LEFT,
        ),

        'nota': ParagraphStyle(
            name='NotaReporte',
            fontName='Helvetica',
            fontSize=8,
            leading=11,
            textColor=GRIS_MEDIO,
        ),

        'tabla': ParagraphStyle(
            name='TextoTabla',
            fontName='Helvetica',
            fontSize=7,
            leading=9,
            textColor=GRIS_OSCURO,
        ),

        'tabla_centro': ParagraphStyle(
            name='TextoTablaCentro',
            fontName='Helvetica',
            fontSize=7,
            leading=9,
            textColor=GRIS_OSCURO,
            alignment=TA_CENTER,
        ),

        'tabla_encabezado': ParagraphStyle(
            name='EncabezadoTabla',
            fontName='Helvetica-Bold',
            fontSize=7,
            leading=9,
            textColor=BLANCO,
            alignment=TA_CENTER,
        ),

        'kpi_titulo': ParagraphStyle(
            name='TituloKPI',
            fontName='Helvetica-Bold',
            fontSize=8,
            leading=10,
            textColor=GRIS_MEDIO,
            alignment=TA_CENTER,
        ),

        'kpi_valor': ParagraphStyle(
            name='ValorKPI',
            fontName='Helvetica-Bold',
            fontSize=23,
            leading=28,
            textColor=GRIS_OSCURO,
            alignment=TA_CENTER,
        ),

    }


# ==========================================
# ENCABEZADO Y PIE DE PAGINA
# ==========================================

def encabezado_pie(canvas, documento):

    canvas.saveState()

    ancho, alto = documento.pagesize

    # ==========================================
    # FONDO CLARO DEL ENCABEZADO
    # ==========================================

    canvas.setFillColor(
        colors.HexColor('#F7F5EF')
    )

    canvas.rect(
        0,
        alto - 25 * mm,
        ancho,
        25 * mm,
        fill=1,
        stroke=0,
    )

    # ==========================================
    # LOGOTIPO INSTITUCIONAL
    # ==========================================

    logo = finders.find('img/logo.png')

    if logo:

        imagen = utils.ImageReader(logo)

        canvas.drawImage(
            imagen,
            12 * mm,
            alto - 21 * mm,
            width=19 * mm,
            height=17 * mm,
            preserveAspectRatio=True,
            anchor='c',
            mask='auto',
        )

    # ==========================================
    # TITULO INSTITUCIONAL
    # ==========================================

    canvas.setFillColor(GRIS_OSCURO)

    canvas.setFont('Helvetica-Bold', 10)

    canvas.drawCentredString(
        ancho / 2 + 10 * mm,
        alto - 10 * mm,
        'PRESIDENCIA DEL ESTADO PLURINACIONAL DE BOLIVIA',
    )

    # ==========================================
    # SUBTITULO INSTITUCIONAL
    # ==========================================

    canvas.setFillColor(GRIS_MEDIO)

    canvas.setFont('Helvetica', 8)

    canvas.drawCentredString(
        ancho / 2 + 10 * mm,
        alto - 16 * mm,
        'Plataforma Institucional de Inteligencia de Negocios',
    )

    # ==========================================
    # LINEA DORADA INSTITUCIONAL
    # ==========================================

    canvas.setFillColor(DORADO)

    canvas.rect(
        0,
        alto - 26 * mm,
        ancho,
        1 * mm,
        fill=1,
        stroke=0,
    )

    # ==========================================
    # PIE DE PAGINA
    # ==========================================

    canvas.setStrokeColor(DORADO)

    canvas.setLineWidth(0.8)

    canvas.line(
        MARGEN,
        17 * mm,
        ancho - MARGEN,
        17 * mm,
    )

    canvas.setFillColor(GRIS_MEDIO)

    canvas.setFont('Helvetica', 7)

    canvas.drawString(
        MARGEN,
        12 * mm,
        'Plataforma BI | Seguimiento Institucional',
    )

    canvas.drawRightString(
        ancho - MARGEN,
        12 * mm,
        f'Página {documento.page}',
    )

    canvas.restoreState()


# ==========================================
# INFORMACION Y FILTROS
# ==========================================

def tabla_informacion(filtros, usuario, estilos):

    fecha = timezone.localtime().strftime(
        '%d/%m/%Y %H:%M:%S'
    )

    informacion = [

        ['Gestión', filtros.get('gestion', '')],

        ['Fecha de generación', fecha],

        ['Generado por', usuario],

        [
            'Tipo de entidad',
            filtros.get('tipo') or 'Todas'
        ],

        [
            'Entidad / búsqueda',
            filtros.get('busqueda') or 'Todas'
        ],

        [
            'Etapa',
            ETAPAS.get(
                filtros.get('etapa'),
                'Todas'
            )
        ],

        [
            'Estado',
            (
                filtros.get('estado') or 'Todos'
            ).capitalize()
        ],

    ]

    filas = []

    for etiqueta, valor in informacion:

        filas.append([

            Paragraph(
                f'<b>{texto(etiqueta)}</b>',
                estilos['normal']
            ),

            Paragraph(
                texto(valor),
                estilos['normal']
            ),

        ])

    tabla = Table(
        filas,
        colWidths=[
            ANCHO_UTIL * 0.32,
            ANCHO_UTIL * 0.68,
        ],
    )

    tabla.setStyle(TableStyle([

        ('BACKGROUND', (0, 0), (0, -1), GRIS_CLARO),

        ('VALIGN', (0, 0), (-1, -1), 'TOP'),

        ('GRID', (0, 0), (-1, -1), 0.35, GRIS_BORDE),

        ('TOPPADDING', (0, 0), (-1, -1), 5),

        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),

    ]))

    return tabla


# ==========================================
# TARJETAS DE INDICADORES
# ==========================================

def tarjeta_indicador(
    titulo,
    valor,
    color,
    estilos,
):

    contenido = [

        Paragraph(
            texto(titulo),
            estilos['kpi_titulo']
        ),

        Spacer(1, 5),

        Paragraph(
            f'<font color="{color}">'
            f'{texto(valor)}</font>',
            estilos['kpi_valor']
        ),

    ]

    return contenido


def tabla_indicadores(indicadores, estilos):

    tarjetas = [[

        tarjeta_indicador(
            'TOTAL DE ENTIDADES',
            numero(indicadores['total_entidades']),
            '#303030',
            estilos,
        ),

        tarjeta_indicador(
            'ETAPAS CUMPLIDAS',
            numero(indicadores['total_cumplidos']),
            '#16836B',
            estilos,
        ),

        tarjeta_indicador(
            'ETAPAS PENDIENTES',
            numero(indicadores['total_pendientes']),
            '#B91C1C',
            estilos,
        ),

        tarjeta_indicador(
            'CUMPLIMIENTO TOTAL',
            numero(
                indicadores['entidades_cumplimiento_total']
            ),
            '#80692F',
            estilos,
        ),

    ]]

    tabla = Table(
        tarjetas,
        colWidths=[ANCHO_UTIL / 4] * 4,
    )

    tabla.setStyle(TableStyle([

        ('BACKGROUND', (0, 0), (-1, -1), GRIS_CLARO),

        ('BOX', (0, 0), (-1, -1), 0.5, GRIS_BORDE),

        ('INNERGRID', (0, 0), (-1, -1), 0.5, GRIS_BORDE),

        ('LINEABOVE', (0, 0), (-1, 0), 2, DORADO),

        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),

        ('TOPPADDING', (0, 0), (-1, -1), 10),

        ('BOTTOMPADDING', (0, 0), (-1, -1), 10),

    ]))

    return tabla


# ==========================================
# CONVERTIR GRAFICOS PLOTLY A IMAGEN
# ==========================================

def imagen_grafico(
    figura,
    ancho=ANCHO_UTIL,
    alto_maximo=100 * mm,
    ancho_px=1000,
    alto_px=500,
):

    contenido = figura.to_image(
        format='png',
        width=ancho_px,
        height=alto_px,
        scale=2,
    )

    memoria = BytesIO(contenido)

    proporcion = ancho_px / alto_px

    alto = min(
        ancho / proporcion,
        alto_maximo,
    )

    ancho_final = alto * proporcion

    imagen = Image(
        memoria,
        width=ancho_final,
        height=alto,
    )

    imagen.hAlign = 'CENTER'

    return imagen


# ==========================================
# TABLA DE CUMPLIMIENTO POR ETAPAS
# ==========================================

def tabla_etapas(indicadores, estilos):

    encabezados = [

        'Etapa',
        'Evaluados',
        'Cumplidos',
        'Pendientes',
        'Cumplimiento',

    ]

    filas = [[

        Paragraph(
            titulo,
            estilos['tabla_encabezado']
        )

        for titulo in encabezados

    ]]

    for etapa in indicadores['etapas']:

        filas.append([

            Paragraph(
                texto(etapa['nombre']),
                estilos['normal']
            ),

            numero(
                indicadores['total_entidades']
            ),

            numero(etapa['cumplidos']),

            numero(etapa['pendientes']),

            porcentaje(etapa['porcentaje']),

        ])

    tabla = Table(
        filas,
        colWidths=[
            ANCHO_UTIL * 0.30,
            ANCHO_UTIL * 0.16,
            ANCHO_UTIL * 0.16,
            ANCHO_UTIL * 0.17,
            ANCHO_UTIL * 0.21,
        ],
        repeatRows=1,
    )

    tabla.setStyle(TableStyle([

        ('BACKGROUND', (0, 0), (-1, 0), GRIS_OSCURO),

        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),

        ('FONTSIZE', (0, 1), (-1, -1), 9),

        ('ALIGN', (1, 1), (-1, -1), 'CENTER'),

        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),

        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [
            BLANCO,
            GRIS_CLARO,
        ]),

        ('TEXTCOLOR', (2, 1), (2, -1), VERDE),

        ('TEXTCOLOR', (3, 1), (3, -1), ROJO),

        ('FONTNAME', (4, 1), (4, -1), 'Helvetica-Bold'),

        ('GRID', (0, 0), (-1, -1), 0.35, GRIS_BORDE),

        ('TOPPADDING', (0, 0), (-1, -1), 6),

        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),

    ]))

    return tabla


# ==========================================
# RESUMEN EJECUTIVO
# ==========================================

def resumen_ejecutivo(indicadores):

    total = indicadores['total_entidades']

    if not total:

        return (
            'No se encontraron entidades que coincidan '
            'con los filtros seleccionados.'
        )

    return (

        f'El seguimiento institucional comprende '
        f'<b>{numero(total)} entidades públicas</b>, '

        f'con un total de '
        f'<b>{numero(indicadores["total_etapas"])} '
        f'etapas evaluadas</b>. '

        f'Se registran '
        f'<b>{numero(indicadores["total_cumplidos"])} '
        f'etapas cumplidas</b> y '

        f'<b>{numero(indicadores["total_pendientes"])} '
        f'etapas pendientes</b>, '

        f'alcanzando un avance general del '
        f'<b>{porcentaje(indicadores["avance_general"])}</b>. '

        f'Asimismo, '

        f'{numero(indicadores["entidades_cumplimiento_total"])} '
        f'entidades han completado las cuatro etapas '
        f'del seguimiento institucional.'

    )


# ==========================================
# DETALLE DE ENTIDADES
# ==========================================

def tabla_detalle(df, estilos):

    encabezados = [

        'Código',
        'Entidad',
        'Tipo',
        'Gestión',
        'Informe inicial',
        'Acto inicial',
        'Informe final',
        'Acto final',

    ]

    filas = [[

        Paragraph(
            titulo,
            estilos['tabla_encabezado']
        )

        for titulo in encabezados

    ]]

    estados = []

    for registro in df.to_dict('records'):

        valores = [

            registro['codigo_entidad'],

            registro['nombre_entidad'],

            registro['tipo'],

            registro['gestion'],

        ]

        fila = []

        for indice, valor in enumerate(valores):

            estilo = (
                estilos['tabla']
                if indice == 1
                else estilos['tabla_centro']
            )

            fila.append(
                Paragraph(
                    texto(valor),
                    estilo
                )
            )

        estados_fila = []

        for campo in ETAPAS:

            cumplido = bool(registro[campo])

            estados_fila.append(cumplido)

            fila.append(
                'Sí' if cumplido else 'No'
            )

        filas.append(fila)

        estados.append(estados_fila)

    tabla = LongTable(
        filas,
        colWidths=[

            ANCHO_UTIL * 0.10,

            ANCHO_UTIL * 0.30,

            ANCHO_UTIL * 0.12,

            ANCHO_UTIL * 0.08,

            ANCHO_UTIL * 0.10,

            ANCHO_UTIL * 0.10,

            ANCHO_UTIL * 0.10,

            ANCHO_UTIL * 0.10,

        ],
        repeatRows=1,
        splitByRow=1,
    )

    comandos = [

        ('BACKGROUND', (0, 0), (-1, 0), GRIS_OSCURO),

        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),

        ('FONTSIZE', (0, 1), (-1, -1), 7),

        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),

        ('ALIGN', (4, 1), (-1, -1), 'CENTER'),

        ('GRID', (0, 0), (-1, -1), 0.3, GRIS_BORDE),

        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [
            BLANCO,
            GRIS_CLARO,
        ]),

        ('TOPPADDING', (0, 0), (-1, -1), 5),

        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),

    ]

    for numero_fila, estados_fila in enumerate(
        estados,
        start=1
    ):

        for columna, cumplido in enumerate(
            estados_fila,
            start=4
        ):

            fondo = (
                VERDE_CLARO
                if cumplido
                else ROJO_CLARO
            )

            color = (
                VERDE
                if cumplido
                else ROJO
            )

            comandos.extend([

                (
                    'BACKGROUND',
                    (columna, numero_fila),
                    (columna, numero_fila),
                    fondo,
                ),

                (
                    'TEXTCOLOR',
                    (columna, numero_fila),
                    (columna, numero_fila),
                    color,
                ),

                (
                    'FONTNAME',
                    (columna, numero_fila),
                    (columna, numero_fila),
                    'Helvetica-Bold',
                ),

            ])

    tabla.setStyle(
        TableStyle(comandos)
    )

    return tabla


# ==========================================
# GENERADOR PRINCIPAL DEL PDF
# ==========================================

def generar_reporte_pdf(
    df,
    filtros,
    usuario,
    figuras=None,
    incluir_detalle=True,
):

    memoria = BytesIO()

    estilos = obtener_estilos()

    indicadores = calcular_indicadores(df)

    documento = SimpleDocTemplate(

        memoria,

        pagesize=A4,

        rightMargin=MARGEN,

        leftMargin=MARGEN,

        topMargin=33 * mm,

        bottomMargin=23 * mm,

        title='Reporte de Seguimiento Institucional',

        author='Plataforma Institucional BI',

        subject='Seguimiento de entidades públicas',

    )

    contenido = []

    # ======================================
    # PRIMERA SECCION: RESUMEN
    # ======================================

    contenido.append(
        Paragraph(
            'REPORTE EJECUTIVO DE<br/>'
            'SEGUIMIENTO INSTITUCIONAL',
            estilos['titulo'],
        )
    )

    contenido.append(
        Paragraph(
            f'GESTIÓN {texto(filtros.get("gestion", ""))}',
            estilos['subtitulo'],
        )
    )

    contenido.append(
        tabla_informacion(
            filtros,
            usuario,
            estilos,
        )
    )

    contenido.append(
        Spacer(1, 12)
    )

    contenido.append(
        tabla_indicadores(
            indicadores,
            estilos,
        )
    )

    contenido.append(
        Spacer(1, 8)
    )

    contenido.append(
        Paragraph(
            '1. Resumen ejecutivo',
            estilos['seccion'],
        )
    )

    contenido.append(
        Paragraph(
            resumen_ejecutivo(indicadores),
            estilos['normal'],
        )
    )

    # ======================================
    # VELOCIMETRO
    # ======================================

    if not df.empty:

        figura_avance = grafico_avance_general(df)

        contenido.append(

            KeepTogether([

                Paragraph(
                    '2. Avance general',
                    estilos['seccion'],
                ),

                imagen_grafico(
                    figura_avance,
                    ancho=130 * mm,
                    alto_maximo=65 * mm,
                    ancho_px=800,
                    alto_px=400,
                ),

                Paragraph(
                    'El avance general representa las '
                    'etapas completadas respecto al total '
                    'de etapas evaluadas, con igual '
                    'ponderación.',
                    estilos['nota'],
                ),

            ])

        )

        # ==================================
        # CUMPLIMIENTO POR ETAPAS
        # ==================================

        contenido.append(

            KeepTogether([

                Paragraph(
                    '3. Cumplimiento por etapas',
                    estilos['seccion'],
                ),

                tabla_etapas(
                    indicadores,
                    estilos,
                ),

            ])

        )

    # ======================================
    # GRAFICOS ESTADISTICOS
    # ======================================

    if figuras and not df.empty:

        titulos = {

            'cumplimiento':
                'Cumplimiento por etapas',

            'porcentajes':
                'Porcentajes de cumplimiento',

            'distribucion':
                'Distribución de entidades',

            'por_tipo':
                'Cumplimiento por tipo de entidad',

            'historico':
                'Evolución histórica',

        }

        graficos_disponibles = [

            (clave, titulo)

            for clave, titulo in titulos.items()

            if figuras.get(clave) is not None

        ]

        if graficos_disponibles:

            contenido.append(PageBreak())

            contenido.append(
                Paragraph(
                    '4. Análisis estadístico',
                    estilos['seccion'],
                )
            )

            for clave, titulo in graficos_disponibles:

                elementos = [

                    Paragraph(
                        titulo,
                        estilos['seccion'],
                    ),

                ]

                if clave == 'historico':

                    elementos.append(
                        Paragraph(
                            'La evolución histórica considera '
                            'todas las gestiones y los filtros '
                            'de tipo y entidad. No aplica los '
                            'filtros de etapa y estado.',
                            estilos['nota'],
                        )
                    )

                elementos.extend([

                    imagen_grafico(
                        figuras[clave],
                        alto_maximo=95 * mm,
                    ),

                    Spacer(1, 8),

                ])

                contenido.append(
                    KeepTogether(elementos)
                )

    # ======================================
    # DETALLE DE ENTIDADES
    # ======================================

    if incluir_detalle and not df.empty:

        contenido.append(PageBreak())

        contenido.append(
            Paragraph(
                '5. Detalle de entidades públicas',
                estilos['seccion'],
            )
        )

        contenido.append(
            Paragraph(
                f'Total de registros: {numero(len(df))}',
                estilos['normal'],
            )
        )

        contenido.append(
            Spacer(1, 8)
        )

        contenido.append(
            tabla_detalle(
                df,
                estilos,
            )
        )

    # ======================================
    # CONSTRUIR DOCUMENTO
    # ======================================

    documento.build(

        contenido,

        onFirstPage=encabezado_pie,

        onLaterPages=encabezado_pie,

    )

    memoria.seek(0)

    return memoria