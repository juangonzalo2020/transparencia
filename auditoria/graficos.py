
import json

import plotly.graph_objects as go

from auditoria.consultas import (
    obtener_actividad_diaria,
    obtener_eventos_por_accion,
    obtener_eventos_por_resultado,
    obtener_eventos_por_modulo,
    obtener_exportaciones_por_formato,
    obtener_usuarios_mayor_actividad,
)


# ==========================================
# COLORES INSTITUCIONALES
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

FUENTE = 'Montserrat, Arial, sans-serif'


COLORES_RESULTADO = {
    'EXITOSO': VERDE,
    'FALLIDO': ROJO,
    'DENEGADO': DORADO_OSCURO,
}


# ==========================================
# CONFIGURACION GENERAL
# ==========================================

def configurar_figura(
    figura,
    titulo,
    altura=350
):

    figura.update_layout(

        title={
            'text': titulo,
            'x': 0.02,
            'xanchor': 'left',
            'font': {
                'size': 17,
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
            'l': 30,
            'r': 25,
            't': 65,
            'b': 50,
        },

        legend={
            'orientation': 'h',
            'yanchor': 'top',
            'y': -0.15,
            'xanchor': 'center',
            'x': 0.5,
        },

        hoverlabel={
            'bgcolor': GRIS_OSCURO,
            'font_color': BLANCO,
            'font_family': FUENTE,
        },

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

        text='No existen eventos para los filtros seleccionados.',

        x=0.5,

        y=0.5,

        xref='paper',

        yref='paper',

        showarrow=False,

        font={
            'size': 14,
            'color': GRIS_MEDIO,
        },

    )

    figura.update_xaxes(visible=False)
    figura.update_yaxes(visible=False)

    return configurar_figura(
        figura,
        titulo
    )


# ==========================================
# ACTIVIDAD DIARIA
# ==========================================

def grafico_actividad_diaria(registros):

    titulo = 'Evolución diaria de eventos'

    if not registros:
        return grafico_sin_datos(titulo)

    fechas = [
        registro['fecha']
        for registro in registros
    ]

    figura = go.Figure()

    series = (

        ('total', 'Total de eventos', GRIS_OSCURO),

        ('exitosos', 'Exitosos', VERDE),

        ('fallidos', 'Fallidos', ROJO),

        ('denegados', 'Denegados', DORADO_OSCURO),

    )

    for campo, nombre, color in series:

        figura.add_trace(

            go.Scatter(

                x=fechas,

                y=[
                    registro[campo]
                    for registro in registros
                ],

                name=nombre,

                mode='lines+markers',

                line={
                    'color': color,
                    'width': 2.5,
                },

                marker={
                    'size': 6,
                },

                hovertemplate=(
                    '%{x|%d/%m/%Y}'
                    '<br>Eventos: %{y}'
                    '<extra>%{fullData.name}</extra>'
                ),

            )

        )

    configurar_figura(
        figura,
        titulo,
        altura=390
    )

    figura.update_layout(
        hovermode='x unified'
    )

    figura.update_xaxes(
        tickformat='%d/%m/%Y',
        type='date',
    )

    figura.update_yaxes(
        rangemode='tozero',
        tickformat=',d',
        dtick=1 if max(
            registro['total']
            for registro in registros
        ) <= 10 else None,
    )

    return figura


# ==========================================
# DISTRIBUCION POR RESULTADO
# ==========================================

def grafico_resultados(registros):

    titulo = 'Distribución por resultado'

    total = sum(
        registro['total']
        for registro in registros
    )

    if not total:
        return grafico_sin_datos(titulo)

    figura = go.Figure(

        go.Pie(

            labels=[
                registro['nombre']
                for registro in registros
            ],

            values=[
                registro['total']
                for registro in registros
            ],

            hole=0.68,

            sort=False,

            marker={
                'colors': [
                    COLORES_RESULTADO.get(
                        registro['resultado'],
                        GRIS_MEDIO
                    )
                    for registro in registros
                ],
                'line': {
                    'color': BLANCO,
                    'width': 2,
                },
            },

            textinfo='percent',

            textposition='inside',

            hovertemplate=(
                '%{label}'
                '<br>Eventos: %{value}'
                '<br>Porcentaje: %{percent}'
                '<extra></extra>'
            ),

        )

    )

    figura.add_annotation(

        text=f'<b>{total}</b><br>Eventos',

        x=0.5,

        y=0.5,

        showarrow=False,

        font={
            'size': 20,
            'color': GRIS_OSCURO,
        },

    )

    return configurar_figura(
        figura,
        titulo,
        altura=370
    )


# ==========================================
# EVENTOS POR ACCION
# ==========================================

def grafico_acciones(registros):

    titulo = 'Eventos por tipo de acción'

    if not registros:
        return grafico_sin_datos(titulo)

    registros = registros[:15]

    nombres = [
        registro['nombre']
        for registro in registros
    ]

    cantidades = [
        registro['total']
        for registro in registros
    ]

    figura = go.Figure(

        go.Bar(

            x=cantidades,

            y=nombres,

            orientation='h',

            marker_color=DORADO,

            text=cantidades,

            textposition='outside',

            cliponaxis=False,

            hovertemplate=(
                '%{y}'
                '<br>Eventos: %{x}'
                '<extra></extra>'
            ),

        )

    )

    configurar_figura(

        figura,

        titulo,

        altura=max(
            350,
            len(registros) * 32 + 100
        ),

    )

    figura.update_layout(
        showlegend=False
    )

    figura.update_yaxes(
        autorange='reversed',
        showgrid=False,
    )

    figura.update_xaxes(
        rangemode='tozero',
        tickformat=',d',
    )

    return figura


# ==========================================
# EVENTOS POR MODULO
# ==========================================

def grafico_modulos(registros):

    titulo = 'Eventos por módulo'

    if not registros:
        return grafico_sin_datos(titulo)

    nombres = [
        registro['modulo'] or 'Sin módulo'
        for registro in registros
    ]

    cantidades = [
        registro['total']
        for registro in registros
    ]

    figura = go.Figure(

        go.Bar(

            x=nombres,

            y=cantidades,

            marker_color=GRIS_OSCURO,

            text=cantidades,

            textposition='outside',

            cliponaxis=False,

            hovertemplate=(
                '%{x}'
                '<br>Eventos: %{y}'
                '<extra></extra>'
            ),

        )

    )

    configurar_figura(
        figura,
        titulo
    )

    figura.update_layout(
        showlegend=False
    )

    figura.update_yaxes(
        rangemode='tozero',
        tickformat=',d',
    )

    return figura


# ==========================================
# EXPORTACIONES POR FORMATO
# ==========================================

def grafico_exportaciones(registros):

    titulo = 'Exportaciones por formato'

    formatos = [
        registro['formato']
        for registro in registros
    ]

    cantidades = [
        registro['total']
        for registro in registros
    ]

    figura = go.Figure(

        go.Bar(

            x=formatos,

            y=cantidades,

            marker_color=[
                DORADO_OSCURO,
                VERDE,
                GRIS_MEDIO,
            ],

            text=cantidades,

            textposition='outside',

            cliponaxis=False,

            hovertemplate=(
                '%{x}'
                '<br>Exportaciones: %{y}'
                '<extra></extra>'
            ),

        )

    )

    configurar_figura(
        figura,
        titulo
    )

    figura.update_layout(
        showlegend=False
    )

    figura.update_yaxes(
        rangemode='tozero',
        tickformat=',d',
    )

    return figura


# ==========================================
# USUARIOS CON MAYOR ACTIVIDAD
# ==========================================

def grafico_usuarios(registros):

    titulo = 'Usuarios con mayor actividad'

    if not registros:
        return grafico_sin_datos(titulo)

    nombres = [
        registro['usuario__username']
        or f"Usuario {registro['usuario_id']}"
        for registro in registros
    ]

    cantidades = [
        registro['total']
        for registro in registros
    ]

    figura = go.Figure(

        go.Bar(

            x=cantidades,

            y=nombres,

            orientation='h',

            marker_color=DORADO_OSCURO,

            text=cantidades,

            textposition='outside',

            cliponaxis=False,

            hovertemplate=(
                '%{y}'
                '<br>Eventos: %{x}'
                '<extra></extra>'
            ),

        )

    )

    configurar_figura(
        figura,
        titulo,
        altura=max(
            350,
            len(registros) * 32 + 100
        ),
    )

    figura.update_layout(
        showlegend=False
    )

    figura.update_yaxes(
        autorange='reversed',
        showgrid=False,
    )

    figura.update_xaxes(
        rangemode='tozero',
        tickformat=',d',
    )

    return figura


# ==========================================
# GENERACION CENTRALIZADA
# ==========================================

def generar_graficos_auditoria(queryset):

    figuras = {

        'actividad_diaria': grafico_actividad_diaria(
            obtener_actividad_diaria(queryset)
        ),

        'resultados': grafico_resultados(
            obtener_eventos_por_resultado(queryset)
        ),

        'acciones': grafico_acciones(
            obtener_eventos_por_accion(queryset)
        ),

        'modulos': grafico_modulos(
            obtener_eventos_por_modulo(queryset)
        ),

        'exportaciones': grafico_exportaciones(
            obtener_exportaciones_por_formato(queryset)
        ),

        'usuarios': grafico_usuarios(
            obtener_usuarios_mayor_actividad(queryset)
        ),

    }

    return figuras


# ==========================================
# SERIALIZACION PARA DJANGO
# ==========================================

def serializar_graficos_auditoria(figuras):

    return {

        nombre: json.loads(
            figura.to_json()
        )

        for nombre, figura in figuras.items()

    }
