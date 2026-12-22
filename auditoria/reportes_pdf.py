
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from django.conf import settings
from django.utils import timezone

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.enums import TA_CENTER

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


# ==========================================
# COLORES INSTITUCIONALES
# ==========================================

DORADO = colors.HexColor('#BCA45E')
DORADO_OSCURO = colors.HexColor('#80692F')

GRIS_OSCURO = colors.HexColor('#303030')
GRIS_MEDIO = colors.HexColor('#666666')
GRIS_CLARO = colors.HexColor('#E5E5E5')

MARFIL = colors.HexColor('#F7F5EF')

VERDE = colors.HexColor('#16836B')
ROJO = colors.HexColor('#B91C1C')

BLANCO = colors.white


# ==========================================
# INDICADORES DEL REPORTE
# ==========================================

INDICADORES_REPORTE = (

    ('total_eventos', 'Total de eventos'),

    ('accesos_exitosos', 'Inicios de sesión exitosos'),

    ('accesos_fallidos', 'Inicios de sesión fallidos'),

    ('accesos_denegados', 'Accesos denegados'),

    ('exportaciones', 'Exportaciones exitosas'),

    ('usuarios_activos', 'Usuarios con actividad'),

    ('operaciones_administrativas', 'Operaciones administrativas'),

    ('cambios_password', 'Cambios de contraseña exitosos'),

)


# ==========================================
# FILTROS DEL REPORTE
# ==========================================

FILTROS_REPORTE = (

    ('fecha_desde', 'Fecha desde'),

    ('fecha_hasta', 'Fecha hasta'),

    ('usuario', 'Usuario'),

    ('accion', 'Acción'),

    ('resultado', 'Resultado'),

    ('modulo', 'Módulo'),

    ('rol', 'Rol'),

    ('direccion_ip', 'Dirección IP'),

)


# ==========================================
# PROTECCION DE CONTENIDO PDF
# ==========================================

def texto_pdf(valor):

    if valor is None:

        return '—'

    texto = str(valor)

    texto = ''.join(

        caracter

        for caracter in texto

        if caracter in '\n\r\t'
        or ord(caracter) >= 32

    )

    return escape(texto).replace('\n', '<br/>')


def numero(valor):

    return f'{int(valor):,}'.replace(',', '.')


# ==========================================
# ESTILOS
# ==========================================

def obtener_estilos():

    estilos = getSampleStyleSheet()

    return {

        'titulo': ParagraphStyle(

            'TituloAuditoria',

            parent=estilos['Title'],

            fontName='Helvetica-Bold',

            fontSize=19,

            leading=24,

            textColor=GRIS_OSCURO,

            alignment=TA_CENTER,

            spaceAfter=14,

        ),

        'seccion': ParagraphStyle(

            'SeccionAuditoria',

            parent=estilos['Heading2'],

            fontName='Helvetica-Bold',

            fontSize=13,

            leading=17,

            textColor=DORADO_OSCURO,

            spaceBefore=12,

            spaceAfter=10,

        ),

        'normal': ParagraphStyle(

            'NormalAuditoria',

            parent=estilos['Normal'],

            fontName='Helvetica',

            fontSize=9,

            leading=13,

            textColor=GRIS_OSCURO,

        ),

        'celda': ParagraphStyle(

            'CeldaAuditoria',

            parent=estilos['Normal'],

            fontName='Helvetica',

            fontSize=7.5,

            leading=10,

            textColor=GRIS_OSCURO,

            splitLongWords=True,

        ),

        'encabezado': ParagraphStyle(

            'EncabezadoAuditoria',

            parent=estilos['Normal'],

            fontName='Helvetica-Bold',

            fontSize=8,

            leading=11,

            textColor=BLANCO,

        ),

        'kpi_nombre': ParagraphStyle(

            'KPINombreAuditoria',

            parent=estilos['Normal'],

            fontName='Helvetica',

            fontSize=9,

            leading=12,

            alignment=TA_CENTER,

            textColor=GRIS_MEDIO,

        ),

        'kpi_valor': ParagraphStyle(

            'KPIValorAuditoria',

            parent=estilos['Normal'],

            fontName='Helvetica-Bold',

            fontSize=23,

            leading=28,

            alignment=TA_CENTER,

            textColor=DORADO_OSCURO,

        ),

        'nota': ParagraphStyle(

            'NotaAuditoria',

            parent=estilos['Normal'],

            fontName='Helvetica-Oblique',

            fontSize=8,

            leading=11,

            textColor=GRIS_MEDIO,

        ),

    }


# ==========================================
# ENCABEZADO Y PIE DE PAGINA
# ==========================================

def crear_encabezado_pie(usuario, fecha_generacion):

    def encabezado_pie(canvas, documento):

        ancho, alto = documento.pagesize

        canvas.saveState()

        canvas.setFillColor(MARFIL)

        canvas.rect(

            0,

            alto - 27 * mm,

            ancho,

            27 * mm,

            fill=1,

            stroke=0,

        )

        logo = Path(settings.BASE_DIR) / 'static' / 'img' / 'logo.png'

        if logo.is_file():

            canvas.drawImage(

                str(logo),

                16 * mm,

                alto - 23 * mm,

                width=23 * mm,

                height=18 * mm,

                preserveAspectRatio=True,

                mask='auto',

            )

        canvas.setFillColor(GRIS_OSCURO)

        canvas.setFont('Helvetica-Bold', 11)

        canvas.drawCentredString(

            ancho / 2,

            alto - 10 * mm,

            'PRESIDENCIA DEL ESTADO PLURINACIONAL DE BOLIVIA',

        )

        canvas.setFont('Helvetica', 9)

        canvas.drawCentredString(

            ancho / 2,

            alto - 16 * mm,

            'Plataforma Institucional de Inteligencia de Negocios',

        )

        canvas.setStrokeColor(DORADO)

        canvas.setLineWidth(1.5)

        canvas.line(

            16 * mm,

            alto - 26 * mm,

            ancho - 16 * mm,

            alto - 26 * mm,

        )

        # PIE DE PAGINA

        canvas.setStrokeColor(DORADO)

        canvas.setLineWidth(0.8)

        canvas.line(

            16 * mm,

            18 * mm,

            ancho - 16 * mm,

            18 * mm,

        )

        canvas.setFillColor(GRIS_MEDIO)

        canvas.setFont('Helvetica', 8)

        canvas.drawString(

            16 * mm,

            13 * mm,

            'Documento de uso institucional restringido',

        )

        canvas.drawString(

            16 * mm,

            9 * mm,

            f'Generado: {fecha_generacion}',

        )

        canvas.drawRightString(

            ancho - 16 * mm,

            13 * mm,

            f'Página {documento.page}',

        )

        canvas.restoreState()

    return encabezado_pie


# ==========================================
# TABLA DE FILTROS
# ==========================================

def tabla_filtros(filtros, estilos):

    filas = [

        [

            Paragraph('Filtro', estilos['encabezado']),

            Paragraph('Valor aplicado', estilos['encabezado']),

        ]

    ]

    for campo, nombre in FILTROS_REPORTE:

        valor = filtros.get(campo)

        if campo in ('fecha_desde', 'fecha_hasta') and valor:

            valor = valor.strftime('%d/%m/%Y')

        filas.append([

            Paragraph(
                texto_pdf(nombre),
                estilos['normal']
            ),

            Paragraph(
                texto_pdf(valor or 'Todos'),
                estilos['normal']
            ),

        ])

    tabla = Table(

        filas,

        colWidths=[60 * mm, 190 * mm],

        repeatRows=1,

    )

    tabla.setStyle(TableStyle([

        ('BACKGROUND', (0, 0), (-1, 0), GRIS_OSCURO),

        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [BLANCO, MARFIL]),

        ('GRID', (0, 0), (-1, -1), 0.4, GRIS_CLARO),

        ('VALIGN', (0, 0), (-1, -1), 'TOP'),

        ('TOPPADDING', (0, 0), (-1, -1), 6),

        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),

    ]))

    return tabla


# ==========================================
# TARJETAS DE INDICADORES
# ==========================================

def tabla_indicadores(indicadores, estilos):

    tarjetas = []

    for campo, nombre in INDICADORES_REPORTE:

        tarjetas.append([

            Paragraph(
                texto_pdf(nombre),
                estilos['kpi_nombre']
            ),

            Spacer(1, 7),

            Paragraph(
                numero(indicadores.get(campo, 0)),
                estilos['kpi_valor']
            ),

        ])

    filas = [

        tarjetas[:4],

        tarjetas[4:8],

    ]

    tabla = Table(

        filas,

        colWidths=[62.5 * mm] * 4,

    )

    tabla.setStyle(TableStyle([

        ('BACKGROUND', (0, 0), (-1, -1), MARFIL),

        ('GRID', (0, 0), (-1, -1), 0.6, GRIS_CLARO),

        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),

        ('TOPPADDING', (0, 0), (-1, -1), 12),

        ('BOTTOMPADDING', (0, 0), (-1, -1), 12),

        ('LINEABOVE', (0, 0), (-1, 0), 2, DORADO),

    ]))

    return tabla


# ==========================================
# DISTRIBUCION DE RESULTADOS
# ==========================================

def tabla_resultados(indicadores, estilos):

    filas = [

        [

            Paragraph('Resultado', estilos['encabezado']),

            Paragraph('Cantidad', estilos['encabezado']),

            Paragraph('Porcentaje', estilos['encabezado']),

        ]

    ]

    resultados = (

        ('Exitosos', 'eventos_exitosos', 'porcentaje_exitosos'),

        ('Fallidos', 'eventos_fallidos', 'porcentaje_fallidos'),

        ('Denegados', 'eventos_denegados', 'porcentaje_denegados'),

    )

    for nombre, campo, porcentaje in resultados:

        filas.append([

            Paragraph(nombre, estilos['normal']),

            Paragraph(

                numero(indicadores.get(campo, 0)),

                estilos['normal'],

            ),

            Paragraph(

                f"{indicadores.get(porcentaje, 0):.2f} %".replace('.', ','),

                estilos['normal'],

            ),

        ])

    tabla = Table(

        filas,

        colWidths=[100 * mm, 75 * mm, 75 * mm],

    )

    tabla.setStyle(TableStyle([

        ('BACKGROUND', (0, 0), (-1, 0), GRIS_OSCURO),

        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [BLANCO, MARFIL]),

        ('GRID', (0, 0), (-1, -1), 0.4, GRIS_CLARO),

        ('TOPPADDING', (0, 0), (-1, -1), 7),

        ('BOTTOMPADDING', (0, 0), (-1, -1), 7),

    ]))

    return tabla


# ==========================================
# CONVERSION DE GRAFICOS PLOTLY
# ==========================================

def imagen_grafico(figura):

    altura = int(figura.layout.height or 350)

    datos = figura.to_image(

        format='png',

        width=1400,

        height=max(altura, 350),

        scale=1.5,

    )

    memoria = BytesIO(datos)

    imagen = Image(memoria)

    proporcion = min(

        (250 * mm) / imagen.imageWidth,

        (115 * mm) / imagen.imageHeight,

    )

    imagen.drawWidth = imagen.imageWidth * proporcion

    imagen.drawHeight = imagen.imageHeight * proporcion

    imagen.hAlign = 'CENTER'

    return imagen


# ==========================================
# HISTORIAL DE EVENTOS
# ==========================================

def tabla_eventos(eventos, estilos):

    encabezados = [

        'ID',

        'Fecha y hora',

        'Usuario',

        'Acción',

        'Resultado',

        'Módulo',

        'Dirección IP',

        'Recurso',

    ]

    filas = [

        [

            Paragraph(
                texto_pdf(nombre),
                estilos['encabezado']
            )

            for nombre in encabezados

        ]

    ]

    for evento in eventos:

        valores = [

            evento.pk,

            timezone.localtime(
                evento.fecha_evento
            ).strftime('%d/%m/%Y %H:%M:%S'),

            evento.nombre_usuario or 'Sin identificar',

            evento.get_accion_display(),

            evento.get_resultado_display(),

            evento.modulo,

            evento.direccion_ip,

            evento.recurso,

        ]

        filas.append([

            Paragraph(

                texto_pdf(valor),

                estilos['celda'],

            )

            for valor in valores

        ])

    tabla = LongTable(

        filas,

        colWidths=[

            14 * mm,

            34 * mm,

            35 * mm,

            45 * mm,

            22 * mm,

            25 * mm,

            35 * mm,

            40 * mm,

        ],

        repeatRows=1,

    )

    tabla.setStyle(TableStyle([

        ('BACKGROUND', (0, 0), (-1, 0), GRIS_OSCURO),

        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [BLANCO, MARFIL]),

        ('GRID', (0, 0), (-1, -1), 0.3, GRIS_CLARO),

        ('VALIGN', (0, 0), (-1, -1), 'TOP'),

        ('TOPPADDING', (0, 0), (-1, -1), 5),

        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),

    ]))

    return tabla


# ==========================================
# GENERADOR PRINCIPAL
# ==========================================

def generar_reporte_pdf_auditoria(

    eventos,

    filtros,

    indicadores,

    usuario,

    figuras=None,

):

    memoria = BytesIO()

    fecha_generacion = timezone.localtime().strftime(

        '%d/%m/%Y %H:%M:%S'

    )

    documento = SimpleDocTemplate(

        memoria,

        pagesize=landscape(A4),

        rightMargin=16 * mm,

        leftMargin=16 * mm,

        topMargin=33 * mm,

        bottomMargin=23 * mm,

        title='Reporte de auditoría y trazabilidad',

        author='Presidencia del Estado Plurinacional de Bolivia',

        subject='Auditoría de la Plataforma BI',

    )

    estilos = obtener_estilos()

    contenido = []

    # TITULO

    contenido.append(

        Paragraph(

            'REPORTE DE AUDITORÍA Y TRAZABILIDAD',

            estilos['titulo'],

        )

    )

    contenido.append(

        Paragraph(

            f'<b>Generado por:</b> {texto_pdf(usuario)}',

            estilos['normal'],

        )

    )

    contenido.append(

        Paragraph(

            f'<b>Fecha de generación:</b> {fecha_generacion}',

            estilos['normal'],

        )

    )

    # FILTROS

    contenido.append(

        Paragraph(

            '1. Filtros aplicados',

            estilos['seccion'],

        )

    )

    contenido.append(

        tabla_filtros(filtros, estilos)

    )

    # INDICADORES

    contenido.append(PageBreak())

    contenido.append(

        Paragraph(

            '2. Indicadores de auditoría',

            estilos['seccion'],

        )

    )

    contenido.append(

        tabla_indicadores(indicadores, estilos)

    )

    contenido.append(Spacer(1, 10))

    contenido.append(

        Paragraph(

            '3. Distribución de resultados',

            estilos['seccion'],

        )

    )

    contenido.append(

        tabla_resultados(indicadores, estilos)

    )

    contenido.append(Spacer(1, 10))

    contenido.append(

        Paragraph(

            'Los indicadores corresponden exclusivamente '
            'a los eventos registrados y a los filtros aplicados. '
            'Un evento fallido no implica necesariamente '
            'un incidente de seguridad.',

            estilos['nota'],

        )

    )

    # GRAFICOS

    if figuras and eventos:

        titulos = {

            'actividad_diaria': 'Evolución diaria de eventos',

            'resultados': 'Distribución por resultado',

            'acciones': 'Eventos por tipo de acción',

            'modulos': 'Eventos por módulo',

            'exportaciones': 'Exportaciones por formato',

            'usuarios': 'Usuarios con mayor actividad',

        }

        for clave, titulo in titulos.items():

            figura = figuras.get(clave)

            if figura is None:

                continue

            contenido.append(PageBreak())

            contenido.append(

                Paragraph(

                    f'4. Análisis estadístico: {titulo}',

                    estilos['seccion'],

                )

            )

            contenido.append(

                imagen_grafico(figura)

            )

    # HISTORIAL

    contenido.append(PageBreak())

    contenido.append(

        Paragraph(

            '5. Historial de eventos de auditoría',

            estilos['seccion'],

        )

    )

    contenido.append(

        Paragraph(

            f'Total de registros: {numero(len(eventos))}',

            estilos['normal'],

        )

    )

    contenido.append(Spacer(1, 10))

    if eventos:

        contenido.append(

            tabla_eventos(eventos, estilos)

        )

    else:

        contenido.append(

            Paragraph(

                'No existen eventos para los filtros seleccionados.',

                estilos['normal'],

            )

        )

    # CONSTRUIR DOCUMENTO

    encabezado_pie = crear_encabezado_pie(

        usuario,

        fecha_generacion,

    )

    documento.build(

        contenido,

        onFirstPage=encabezado_pie,

        onLaterPages=encabezado_pie,

    )

    memoria.seek(0)

    return memoria
