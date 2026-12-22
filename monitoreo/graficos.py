import json

import plotly.graph_objects as go

from django.db.models import Count
from django.db.models.functions import TruncDate
from django.utils import timezone

from .indicadores import (
    obtener_distribucion_criticidad,
    obtener_distribucion_estados,
    obtener_distribucion_reglas,
    obtener_usuarios_con_alertas,
    obtener_ips_con_alertas,
)


# ==========================================
# IDENTIDAD VISUAL INSTITUCIONAL
# ==========================================

DORADO = '#BCA45E'
DORADO_OSCURO = '#80692F'
DORADO_CLARO = '#E5D8B0'

GRIS_OSCURO = '#303030'
GRIS_MEDIO = '#666666'
GRIS_CLARO = '#E5E5E5'

BLANCO = '#FFFFFF'
VERDE = '#16836B'
ROJO = '#B91C1C'
NARANJA = '#D97706'

FUENTE = 'Montserrat, Arial, sans-serif'


# ==========================================
# COLORES DE CRITICIDAD
# ==========================================

COLORES_CRITICIDAD = {
    'CRITICA': ROJO,
    'ALTA': NARANJA,
    'MEDIA': DORADO,
    'BAJA': VERDE,
}


# ==========================================
# COLORES DE ESTADOS
# ==========================================

COLORES_ESTADO = {
    'NUEVA': DORADO,
    'EN_REVISION': DORADO_OSCURO,
    'EN_ATENCION': NARANJA,
    'RESUELTA': VERDE,
    'DESCARTADA': GRIS_MEDIO,
}


# ==========================================
# ESTILO GENERAL
# ==========================================

def aplicar_estilo(
    figura,
    titulo,
    altura=350,
):

    figura.update_layout(

        title={
            'text': titulo,
            'x': 0.03,
            'xanchor': 'left',
            'font': {
                'size': 16,
                'color': GRIS_OSCURO,
            },
        },

        font={
            'family': FUENTE,
            'size': 12,
            'color': GRIS_OSCURO,
        },

        paper_bgcolor=BLANCO,
        plot_bgcolor=BLANCO,

        height=altura,
        autosize=True,

        margin={
            'l': 45,
            'r': 30,
            't': 65,
            'b': 50,
        },

        legend={
            'orientation': 'h',
            'x': 0.5,
            'xanchor': 'center',
            'y': -0.15,
        },

        hoverlabel={
            'bgcolor': BLANCO,
            'font_family': FUENTE,
            'font_color': GRIS_OSCURO,
        },

        separators=',.',

    )

    figura.update_xaxes(
        gridcolor=GRIS_CLARO,
        zeroline=False,
        automargin=True,
    )

    figura.update_yaxes(
        gridcolor=GRIS_CLARO,
        zeroline=False,
        automargin=True,
    )

    return figura


# ==========================================
# GRAFICO SIN INFORMACION
# ==========================================

def grafico_sin_datos(titulo):

    figura = go.Figure()

    figura.add_annotation(
        text='No existen alertas para los filtros aplicados.',
        x=0.5,
        y=0.5,
        xref='paper',
        yref='paper',
        showarrow=False,
        font={
            'size': 13,
            'color': GRIS_MEDIO,
        },
    )

    figura.update_xaxes(
        visible=False
    )

    figura.update_yaxes(
        visible=False
    )

    return aplicar_estilo(
        figura,
        titulo,
    )


# ==========================================
# DISTRIBUCION POR CRITICIDAD
# ==========================================

def grafico_criticidad(queryset):

    titulo = 'Distribución por criticidad'

    datos = obtener_distribucion_criticidad(
        queryset
    )

    total = sum(
        item['cantidad']
        for item in datos
    )

    if not total:

        return grafico_sin_datos(titulo)

    figura = go.Figure(

        data=[
            go.Pie(

                labels=[
                    item['nombre']
                    for item in datos
                ],

                values=[
                    item['cantidad']
                    for item in datos
                ],

                hole=0.65,

                sort=False,

                marker={
                    'colors': [
                        COLORES_CRITICIDAD[
                            item['codigo']
                        ]
                        for item in datos
                    ],
                    'line': {
                        'color': BLANCO,
                        'width': 2,
                    },
                },

                textinfo='percent',

                hovertemplate=(
                    '%{label}<br>'
                    'Alertas: %{value}<br>'
                    'Porcentaje: %{percent}'
                    '<extra></extra>'
                ),

            )
        ]

    )

    figura.add_annotation(
        text=f'<b>{total}</b><br>Alertas',
        x=0.5,
        y=0.5,
        showarrow=False,
        font={
            'size': 17,
            'color': GRIS_OSCURO,
        },
    )

    return aplicar_estilo(
        figura,
        titulo,
        altura=370,
    )


# ==========================================
# DISTRIBUCION POR ESTADO
# ==========================================

def grafico_estados(queryset):

    titulo = 'Distribución por estado'

    datos = obtener_distribucion_estados(
        queryset
    )

    if not any(
        item['cantidad']
        for item in datos
    ):

        return grafico_sin_datos(titulo)

    figura = go.Figure(

        data=[
            go.Bar(

                x=[
                    item['nombre']
                    for item in datos
                ],

                y=[
                    item['cantidad']
                    for item in datos
                ],

                marker_color=[
                    COLORES_ESTADO[
                        item['codigo']
                    ]
                    for item in datos
                ],

                text=[
                    item['cantidad']
                    for item in datos
                ],

                textposition='outside',
                cliponaxis=False,

                hovertemplate=(
                    '%{x}<br>'
                    'Alertas: %{y}'
                    '<extra></extra>'
                ),

            )
        ]

    )

    aplicar_estilo(
        figura,
        titulo,
        altura=370,
    )

    figura.update_layout(
        showlegend=False
    )

    figura.update_yaxes(
        title_text='Cantidad de alertas',
        rangemode='tozero',
        tickformat='d',
    )

    return figura


# ==========================================
# EVOLUCION TEMPORAL
# ==========================================

def grafico_evolucion(queryset):

    titulo = 'Evolución temporal de alertas'

    registros = list(

        queryset.order_by().annotate(

            fecha=TruncDate(
                'fecha_deteccion',
                tzinfo=timezone.get_current_timezone(),
            )

        ).values(
            'fecha'
        ).annotate(
            cantidad=Count('id')
        ).order_by(
            'fecha'
        )

    )

    if not registros:

        return grafico_sin_datos(titulo)

    figura = go.Figure()

    figura.add_trace(

        go.Scatter(

            x=[
                item['fecha'].isoformat()
                for item in registros
            ],

            y=[
                item['cantidad']
                for item in registros
            ],

            mode='lines+markers',

            name='Alertas',

            line={
                'color': DORADO_OSCURO,
                'width': 3,
            },

            marker={
                'color': DORADO,
                'size': 8,
            },

            fill='tozeroy',

            fillcolor=(
                'rgba(188,164,94,0.18)'
            ),

            hovertemplate=(
                'Fecha: %{x|%d/%m/%Y}<br>'
                'Alertas: %{y}'
                '<extra></extra>'
            ),

        )

    )

    aplicar_estilo(
        figura,
        titulo,
        altura=370,
    )

    figura.update_layout(
        showlegend=False,
    )

    figura.update_xaxes(
        type='date',
        tickformat='%d/%m/%Y',
        title_text='Fecha de detección',
    )

    figura.update_yaxes(
        title_text='Cantidad de alertas',
        rangemode='tozero',
        tickformat='d',
    )

    return figura


# ==========================================
# BARRAS HORIZONTALES GENERALES
# ==========================================

def grafico_barras_horizontal(
    titulo,
    etiquetas,
    cantidades,
    color=DORADO,
):

    if not etiquetas or not any(cantidades):

        return grafico_sin_datos(titulo)

    figura = go.Figure(

        data=[
            go.Bar(

                x=cantidades,
                y=etiquetas,

                orientation='h',

                marker_color=color,

                text=cantidades,
                textposition='outside',
                cliponaxis=False,

                hovertemplate=(
                    '%{y}<br>'
                    'Alertas: %{x}'
                    '<extra></extra>'
                ),

            )
        ]

    )

    aplicar_estilo(
        figura,
        titulo,
        altura=max(
            350,
            120 + len(etiquetas) * 35,
        ),
    )

    figura.update_layout(
        showlegend=False,
    )

    figura.update_yaxes(
        autorange='reversed',
        type='category',
    )

    figura.update_xaxes(
        title_text='Cantidad de alertas',
        rangemode='tozero',
        tickformat='d',
        range=[
            0,
            max(cantidades) * 1.20,
        ],
    )

    return figura


# ==========================================
# ALERTAS POR REGLA DE DETECCION
# ==========================================

def grafico_reglas(queryset):

    datos = obtener_distribucion_reglas(
        queryset
    )

    return grafico_barras_horizontal(

        titulo='Alertas por regla de detección',

        etiquetas=[
            item['regla__nombre']
            for item in datos
        ],

        cantidades=[
            item['cantidad']
            for item in datos
        ],

        color=DORADO_OSCURO,

    )


# ==========================================
# USUARIOS CON MAYOR CANTIDAD DE ALERTAS
# ==========================================

def grafico_usuarios(queryset):

    datos = obtener_usuarios_con_alertas(
        queryset,
        limite=10,
    )

    return grafico_barras_horizontal(

        titulo='Usuarios con mayor cantidad de alertas',

        etiquetas=[
            item['usuario_afectado__username']
            for item in datos
        ],

        cantidades=[
            item['cantidad']
            for item in datos
        ],

        color=DORADO,

    )


# ==========================================
# DIRECCIONES IP CON MAYOR CANTIDAD
# ==========================================

def grafico_direcciones_ip(queryset):

    datos = obtener_ips_con_alertas(
        queryset,
        limite=10,
    )

    return grafico_barras_horizontal(

        titulo='Direcciones IP con mayor cantidad de alertas',

        etiquetas=[
            str(item['direccion_ip'])
            for item in datos
        ],

        cantidades=[
            item['cantidad']
            for item in datos
        ],

        color=DORADO_OSCURO,

    )


# ==========================================
# GENERACION CENTRALIZADA DE GRAFICOS
# ==========================================

def generar_graficos_monitoreo(queryset):

    return {

        'criticidad': grafico_criticidad(
            queryset
        ),

        'estados': grafico_estados(
            queryset
        ),

        'evolucion': grafico_evolucion(
            queryset
        ),

        'reglas': grafico_reglas(
            queryset
        ),

        'usuarios': grafico_usuarios(
            queryset
        ),

        'direcciones_ip': grafico_direcciones_ip(
            queryset
        ),

    }


# ==========================================
# SERIALIZACION PARA DJANGO Y JAVASCRIPT
# ==========================================

def serializar_graficos_monitoreo(figuras):

    return {

        nombre: json.loads(
            figura.to_json()
        )

        for nombre, figura in figuras.items()

    }