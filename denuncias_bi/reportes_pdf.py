from io import BytesIO

from functools import lru_cache

from xml.sax.saxutils import escape

from django.conf import settings

from reportlab.lib import colors

from reportlab.lib.pagesizes import A4

from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT

from reportlab.lib.styles import ParagraphStyle

from reportlab.lib.utils import ImageReader

from reportlab.pdfbase import pdfmetrics

from reportlab.pdfbase.ttfonts import TTFont

from reportlab.platypus import (

    SimpleDocTemplate,

    Paragraph,

    Spacer,

    Table,

    TableStyle,

    KeepTogether,

)


# ==========================================================
# COLORES INSTITUCIONALES
# ==========================================================

GRIS_OSCURO = colors.HexColor('#303030')

GRIS_MEDIO = colors.HexColor('#666666')

DORADO = colors.HexColor('#BCA45E')

DORADO_OSCURO = colors.HexColor('#80692F')

DORADO_CLARO = colors.HexColor('#F3EEDD')

BORDE = colors.HexColor('#E0E0E0')

BLANCO = colors.white


# ==========================================================
# ARCHIVOS INSTITUCIONALES
# ==========================================================

LOGO = (

    settings.BASE_DIR

    / 'static'

    / 'img'

    / 'logo.png'

)


DIRECTORIO_FUENTES = (

    settings.BASE_DIR

    / 'static'

    / 'fonts'

)


# ==========================================================
# REGISTRAR FUENTES
# ==========================================================

@lru_cache(maxsize=1)
def obtener_fuentes():

    regular = (

        DIRECTORIO_FUENTES

        / 'Montserrat-Regular.ttf'

    )

    negrita = (

        DIRECTORIO_FUENTES

        / 'Montserrat-Bold.ttf'

    )

    if regular.is_file() and negrita.is_file():

        try:

            pdfmetrics.registerFont(

                TTFont(
                    'MontserratBI',
                    str(regular)
                )

            )

            pdfmetrics.registerFont(

                TTFont(
                    'MontserratBI-Bold',
                    str(negrita)
                )

            )

            return (

                'MontserratBI',

                'MontserratBI-Bold',

            )

        except Exception:

            pass

    return (

        'Helvetica',

        'Helvetica-Bold',

    )


# ==========================================================
# FORMATEAR VALORES
# ==========================================================

def formatear_valor(valor):

    if valor is None:

        return 'No disponible'

    if isinstance(valor, int):

        return f'{valor:,}'.replace(',', '.')

    if isinstance(valor, float):

        texto = f'{valor:,.2f}'

        return (

            texto

            .replace(',', '|')

            .replace('.', ',')

            .replace('|', '.')

        )

    return str(valor)


# ==========================================================
# ESTILOS DE PARRAFO
# ==========================================================

def obtener_estilos():

    fuente, fuente_negrita = obtener_fuentes()

    return {

        'titulo': ParagraphStyle(

            'TituloBI',

            fontName=fuente_negrita,

            fontSize=18,

            leading=23,

            textColor=GRIS_OSCURO,

            alignment=TA_CENTER,

            spaceAfter=12,

        ),

        'subtitulo': ParagraphStyle(

            'SubtituloBI',

            fontName=fuente,

            fontSize=10,

            leading=15,

            textColor=GRIS_MEDIO,

            alignment=TA_CENTER,

        ),

        'seccion': ParagraphStyle(

            'SeccionBI',

            fontName=fuente_negrita,

            fontSize=12,

            leading=17,

            textColor=GRIS_OSCURO,

            spaceBefore=14,

            spaceAfter=8,

        ),

        'normal': ParagraphStyle(

            'NormalBI',

            fontName=fuente,

            fontSize=9,

            leading=13,

            textColor=GRIS_OSCURO,

            alignment=TA_LEFT,

            splitLongWords=True,

        ),

        'numero': ParagraphStyle(

            'NumeroBI',

            fontName=fuente,

            fontSize=9,

            leading=12,

            textColor=GRIS_OSCURO,

            alignment=TA_RIGHT,

        ),

        'encabezado': ParagraphStyle(

            'EncabezadoBI',

            fontName=fuente_negrita,

            fontSize=9,

            leading=12,

            textColor=BLANCO,

            alignment=TA_CENTER,

        ),

        'nota': ParagraphStyle(

            'NotaBI',

            fontName=fuente,

            fontSize=8,

            leading=12,

            textColor=GRIS_MEDIO,

            spaceAfter=7,

        ),

    }


# ==========================================================
# ENCABEZADO Y PIE DE PAGINA
# ==========================================================

def dibujar_encabezado(
    canvas,
    documento
):

    fuente, fuente_negrita = obtener_fuentes()

    ancho, alto = A4

    canvas.saveState()

    canvas.setTitle(
        'Reporte institucional de denuncias'
    )

    canvas.setAuthor(
        'Plataforma BI Institucional'
    )

    posicion_texto = 42

    if LOGO.is_file():

        try:

            imagen = ImageReader(
                str(LOGO)
            )

            ancho_img, alto_img = imagen.getSize()

            escala = min(

                45 / ancho_img,

                45 / alto_img

            )

            canvas.drawImage(

                imagen,

                36,

                alto - 66,

                width=ancho_img * escala,

                height=alto_img * escala,

                preserveAspectRatio=True,

                mask='auto',

            )

            posicion_texto = 92

        except Exception:

            pass

    canvas.setFillColor(
        GRIS_OSCURO
    )

    canvas.setFont(
        fuente_negrita,
        9
    )

    canvas.drawString(

        posicion_texto,

        alto - 34,

        'PRESIDENCIA DEL ESTADO PLURINACIONAL DE BOLIVIA'

    )

    canvas.setFont(
        fuente,
        8
    )

    canvas.drawString(

        posicion_texto,

        alto - 48,

        'Plataforma Institucional de Inteligencia de Negocios'

    )

    canvas.setStrokeColor(
        DORADO
    )

    canvas.setLineWidth(2)

    canvas.line(

        36,

        alto - 76,

        ancho - 36,

        alto - 76

    )

    # PIE DE PAGINA

    canvas.setLineWidth(0.8)

    canvas.line(

        36,

        38,

        ancho - 36,

        38

    )

    canvas.setFont(
        fuente,
        8
    )

    canvas.setFillColor(
        GRIS_MEDIO
    )

    canvas.drawString(

        36,

        24,

        'Documento de uso institucional - Plataforma BI'

    )

    canvas.drawRightString(

        ancho - 36,

        24,

        f'Página {documento.page}'

    )

    canvas.restoreState()


# ==========================================================
# CREAR TABLAS ESTADISTICAS
# ==========================================================

def construir_tabla(filas, estilos):

    contenido = [

        [

            Paragraph(

                'Indicador o categoría',

                estilos['encabezado']

            ),

            Paragraph(

                'Valor',

                estilos['encabezado']

            ),

            Paragraph(

                'Porcentaje',

                estilos['encabezado']

            ),

        ]

    ]

    for nombre, valor, porcentaje in filas:

        texto_porcentaje = (

            formatear_valor(porcentaje) + '%'

            if porcentaje is not None

            else '—'

        )

        contenido.append([

            Paragraph(

                escape(str(nombre)),

                estilos['normal']

            ),

            Paragraph(

                escape(formatear_valor(valor)),

                estilos['numero']

            ),

            Paragraph(

                escape(texto_porcentaje),

                estilos['numero']

            ),

        ])

    tabla = Table(

        contenido,

        colWidths=[

            330,

            103,

            90,

        ],

        repeatRows=1,

        hAlign='CENTER',

    )

    tabla.setStyle(

        TableStyle([

            (

                'BACKGROUND',

                (0, 0),

                (-1, 0),

                GRIS_OSCURO

            ),

            (

                'ROWBACKGROUNDS',

                (0, 1),

                (-1, -1),

                [BLANCO, DORADO_CLARO]

            ),

            (

                'GRID',

                (0, 0),

                (-1, -1),

                0.3,

                BORDE

            ),

            (

                'VALIGN',

                (0, 0),

                (-1, -1),

                'MIDDLE'

            ),

            (

                'TOPPADDING',

                (0, 0),

                (-1, -1),

                7

            ),

            (

                'BOTTOMPADDING',

                (0, 0),

                (-1, -1),

                7

            ),

        ])

    )

    return tabla


# ==========================================================
# GENERAR REPORTE PDF
# ==========================================================

def generar_reporte_pdf(reporte):

    archivo = BytesIO()

    estilos = obtener_estilos()

    documento = SimpleDocTemplate(

        archivo,

        pagesize=A4,

        rightMargin=36,

        leftMargin=36,

        topMargin=95,

        bottomMargin=54,

    )

    elementos = []

    cantidad_filas = 0

    # TITULO

    elementos.append(

        Paragraph(

            'REPORTE EJECUTIVO DE DENUNCIAS',

            estilos['titulo']

        )

    )

    elementos.append(

        Paragraph(

            'Seguimiento de denuncias y '

            'posibles hechos de corrupción',

            estilos['subtitulo']

        )

    )

    elementos.append(
        Spacer(1, 12)
    )

    fecha = reporte[
        'fecha_generacion'
    ].strftime(

        '%d/%m/%Y %H:%M:%S'

    )

    elementos.append(

        Paragraph(

            'Fecha de generación: ' + escape(fecha),

            estilos['normal']

        )

    )

    elementos.append(

        Paragraph(

            'Total de registros analizados: '

            + formatear_valor(reporte['total']),

            estilos['normal']

        )

    )

    # FILTROS UTILIZADOS

    elementos.append(

        Paragraph(

            'Filtros aplicados',

            estilos['seccion']

        )

    )

    if reporte['filtros']:

        for campo, valor in reporte['filtros'].items():

            etiqueta = (

                campo.replace('_', ' ').capitalize()

            )

            elementos.append(

                Paragraph(

                    escape(etiqueta)

                    + ': '

                    + escape(str(valor)),

                    estilos['normal']

                )

            )

    else:

        elementos.append(

            Paragraph(

                'Sin filtros. Información general disponible.',

                estilos['normal']

            )

        )

    # GENERAR SECCIONES ESTADISTICAS

    secciones_completas = {

        'Resumen',

        'Competencia',

        'Derivación',

        'Histórico anual',

        'Histórico mensual',

        'Calidad de datos',

    }

    for nombre, filas in reporte['secciones'].items():

        if not filas:

            continue

        filas_pdf = list(filas)

        titulo = nombre

        if (

            nombre not in secciones_completas

            and len(filas_pdf) > 15

        ):

            filas_pdf = filas_pdf[:15]

            titulo = f'{nombre} - Top 15'

        encabezado = Paragraph(

            escape(titulo),

            estilos['seccion']

        )

        encabezado.keepWithNext = True

        elementos.append(encabezado)

        elementos.append(

            construir_tabla(

                filas_pdf,

                estilos

            )

        )

        cantidad_filas += len(filas_pdf)

        if len(filas_pdf) < len(filas):

            elementos.append(

                Paragraph(

                    'El detalle completo está disponible '

                    'en los reportes Excel y CSV.',

                    estilos['nota']

                )

            )

        elementos.append(
            Spacer(1, 8)
        )

    # OBSERVACIONES FINALES

    elementos.append(

        Paragraph(

            'Consideraciones del reporte',

            estilos['seccion']

        )

    )

    observaciones = [

        'La información corresponde a registros '

        'de denuncias y posibles hechos de corrupción. '

        'No constituye una determinación de responsabilidad.',

        'Los porcentajes se calculan sobre el total '

        'de registros que cumplen los filtros seleccionados.',

        'Los campos sin información se presentan '

        'separadamente y no implican necesariamente '

        'incumplimiento.',

        'Los tiempos promedio consideran únicamente '

        'fechas cronológicamente válidas.',

    ]

    for observacion in observaciones:

        elementos.append(

            Paragraph(

                escape(observacion),

                estilos['nota']

            )

        )

    # CONSTRUIR DOCUMENTO

    documento.build(

        elementos,

        onFirstPage=dibujar_encabezado,

        onLaterPages=dibujar_encabezado,

    )

    contenido = archivo.getvalue()

    archivo.close()

    return contenido, cantidad_filas