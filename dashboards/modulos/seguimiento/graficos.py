
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go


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

AZUL = GRIS_OSCURO

COLORES = [
    DORADO,
    GRIS_OSCURO,
    DORADO_OSCURO,
    GRIS_MEDIO,
]

FUENTE = 'Montserrat, Arial, sans-serif'


# ==========================================
# ETAPAS DE SEGUIMIENTO
# ==========================================

ETAPAS = {
    'informe_inicial': 'Informe inicial',
    'acto_inicial': 'Acto inicial',
    'informe_final': 'Informe final',
    'acto_final': 'Acto final',
}


# ==========================================
# CALCULO DE INDICADORES
# ==========================================

def calcular_indicadores(df):

    total = len(df)

    indicadores = {
        'total_entidades': total,
        'etapas': [],
        'total_etapas': total * len(ETAPAS),
        'total_cumplidos': 0,
        'total_pendientes': 0,
        'avance_general': 0,
        'entidades_cumplimiento_total': 0,
        'entidades_pendientes': 0,
        'porcentaje_cumplimiento_total': 0,
    }

    for campo, nombre in ETAPAS.items():

        cumplidos = int(df[campo].sum())

        pendientes = total - cumplidos

        porcentaje = (
            round(cumplidos / total * 100, 2)
            if total else 0
        )

        porcentaje_pendiente = (
            round(pendientes / total * 100, 2)
            if total else 0
        )

        indicadores['etapas'].append({

            'campo': campo,

            'nombre': nombre,

            'cumplidos': cumplidos,

            'pendientes': pendientes,

            'porcentaje': porcentaje,

            'porcentaje_pendiente': porcentaje_pendiente,

        })

        indicadores['total_cumplidos'] += cumplidos

        indicadores['total_pendientes'] += pendientes

    # Avance general de las cuatro etapas.

    if indicadores['total_etapas']:

        indicadores['avance_general'] = round(

            indicadores['total_cumplidos']
            / indicadores['total_etapas']
            * 100,

            2
        )

    # Entidades que completaron las cuatro etapas.

    if total:

        cumplimiento_total = int(

            df[list(ETAPAS.keys())]
            .eq(True)
            .all(axis=1)
            .sum()

        )

        indicadores[
            'entidades_cumplimiento_total'
        ] = cumplimiento_total

        indicadores[
            'entidades_pendientes'
        ] = total - cumplimiento_total

        indicadores[
            'porcentaje_cumplimiento_total'
        ] = round(

            cumplimiento_total / total * 100,

            2
        )

    return indicadores


# ==========================================
# CONFIGURACION GENERAL DE GRAFICOS
# ==========================================

def configurar_grafico(fig, altura=400):

    fig.update_layout(

        template='plotly_white',

        height=altura,

        autosize=True,

        font=dict(
            family=FUENTE,
            color=GRIS_OSCURO,
            size=12,
        ),

        paper_bgcolor=BLANCO,

        plot_bgcolor=BLANCO,

        margin=dict(
            l=45,
            r=35,
            t=70,
            b=55,
        ),

        title_font=dict(
            size=17,
            color=GRIS_OSCURO,
        ),

        title_x=0.02,

        legend=dict(
            orientation='h',
            y=-0.22,
            x=0,
        ),

        hoverlabel=dict(
            bgcolor=BLANCO,
            bordercolor=DORADO,
            font=dict(
                family=FUENTE,
                color=GRIS_OSCURO,
                size=12,
            ),
        ),

    )

    fig.update_xaxes(
        gridcolor=GRIS_CLARO,
        automargin=True,
    )

    fig.update_yaxes(
        gridcolor=GRIS_CLARO,
        automargin=True,
    )

    return fig


# ==========================================
# VELOCIMETRO DE AVANCE GENERAL
# ==========================================

def grafico_avance_general(df):

    indicadores = calcular_indicadores(df)

    avance = indicadores['avance_general']

    fig = go.Figure(

        go.Indicator(

            mode='gauge+number',

            value=avance,

            number=dict(
                suffix='%',
                valueformat='.2f',
                font=dict(
                    size=42,
                    color=GRIS_OSCURO,
                    family=FUENTE,
                ),
            ),

            gauge=dict(

                shape='angular',

                axis=dict(
                    range=[0, 100],
                    tickvals=[0, 25, 50, 75, 100],
                    ticksuffix='%',
                    tickfont=dict(
                        size=11,
                        color=GRIS_MEDIO,
                    ),
                ),

                bar=dict(
                    color=DORADO,
                    thickness=0.40,
                ),

                bgcolor=BLANCO,

                borderwidth=0,

                steps=[
                    {
                        'range': [0, 25],
                        'color': '#F1F1F1',
                    },
                    {
                        'range': [25, 50],
                        'color': '#E8E8E8',
                    },
                    {
                        'range': [50, 75],
                        'color': '#EDE5D0',
                    },
                    {
                        'range': [75, 100],
                        'color': DORADO_CLARO,
                    },
                ],

                threshold=dict(

                    line=dict(
                        color=GRIS_OSCURO,
                        width=4,
                    ),

                    thickness=0.85,

                    value=avance,

                ),

            ),

        )

    )

    fig = configurar_grafico(fig, 300)

    fig.update_layout(

        margin=dict(
            l=35,
            r=35,
            t=25,
            b=25,
        ),

    )

    return fig


# ==========================================
# CUMPLIMIENTO POR ETAPA
# ==========================================

def grafico_cumplimiento(df):

    indicadores = calcular_indicadores(df)

    etapas = indicadores['etapas']

    fig = go.Figure()

    fig.add_trace(

        go.Bar(

            name='Cumplidos',

            x=[e['nombre'] for e in etapas],

            y=[e['cumplidos'] for e in etapas],

            marker_color=DORADO,

            text=[e['cumplidos'] for e in etapas],

            textposition='auto',

            hovertemplate=(
                '%{x}<br>'
                'Cumplidos: %{y}'
                '<extra></extra>'
            ),

        )

    )

    fig.add_trace(

        go.Bar(

            name='Pendientes',

            x=[e['nombre'] for e in etapas],

            y=[e['pendientes'] for e in etapas],

            marker_color=GRIS_CLARO,

            text=[e['pendientes'] for e in etapas],

            textposition='auto',

            hovertemplate=(
                '%{x}<br>'
                'Pendientes: %{y}'
                '<extra></extra>'
            ),

        )

    )

    fig.update_layout(

        title='Cumplimiento por etapa',

        barmode='group',

        yaxis_title='Cantidad de entidades',

        bargap=0.25,

    )

    return configurar_grafico(fig, 420)


# ==========================================
# PORCENTAJES DE CUMPLIMIENTO
# ==========================================

def grafico_porcentajes(df):

    indicadores = calcular_indicadores(df)

    etapas = indicadores['etapas']

    nombres = [
        e['nombre']
        for e in etapas
    ]

    porcentajes = [
        e['porcentaje']
        for e in etapas
    ]

    fig = go.Figure()

    fig.add_trace(

        go.Bar(

            y=nombres,

            x=[100] * len(etapas),

            orientation='h',

            marker_color=GRIS_CLARO,

            hoverinfo='skip',

            showlegend=False,

        )

    )

    fig.add_trace(

        go.Bar(

            y=nombres,

            x=porcentajes,

            orientation='h',

            marker_color=DORADO,

            text=[
                f'{p:.2f}%'
                for p in porcentajes
            ],

            textposition='outside',

            cliponaxis=False,

            hovertemplate=(
                '%{y}<br>'
                'Cumplimiento: %{x:.2f}%'
                '<extra></extra>'
            ),

            showlegend=False,

        )

    )

    fig.update_layout(

        title='Porcentaje de cumplimiento',

        barmode='overlay',

        bargap=0.45,

        xaxis=dict(
            range=[0, 115],
            tickvals=[0, 25, 50, 75, 100],
            ticksuffix='%',
        ),

        yaxis=dict(
            autorange='reversed',
        ),

    )

    return configurar_grafico(fig, 420)


# ==========================================
# DISTRIBUCION POR TIPO DE ENTIDAD
# ==========================================

def grafico_distribucion(df):

    distribucion = (

        df.groupby('tipo')['entidad_id']

        .nunique()

        .reset_index(name='cantidad')

    )

    fig = px.pie(

        distribucion,

        names='tipo',

        values='cantidad',

        hole=0.62,

        title='Distribución por tipo de entidad',

        color_discrete_sequence=[

            DORADO,

            GRIS_OSCURO,

            DORADO_OSCURO,

            '#999999',

            DORADO_CLARO,

            '#C5C5C5',

        ],

    )

    fig.update_traces(

        textposition='inside',

        textinfo='percent',

        marker=dict(

            line=dict(
                color=BLANCO,
                width=2,
            ),

        ),

        hovertemplate=(
            '%{label}<br>'
            'Entidades: %{value}<br>'
            'Participación: %{percent}'
            '<extra></extra>'
        ),

    )

    fig.add_annotation(

        text=(
            f"<b>{df['entidad_id'].nunique()}</b>"
            '<br>Entidades'
        ),

        x=0.5,

        y=0.5,

        showarrow=False,

        font=dict(
            family=FUENTE,
            size=19,
            color=GRIS_OSCURO,
        ),

    )

    return configurar_grafico(fig, 450)


# ==========================================
# EVOLUCION HISTORICA
# ==========================================

def grafico_historico(df):

    historico = (

        df.groupby('gestion')[
            list(ETAPAS.keys())
        ]

        .mean()

        .mul(100)

        .reset_index()

        .sort_values('gestion')

    )

    fig = go.Figure()

    estilos_linea = [
        'solid',
        'dash',
        'dot',
        'dashdot',
    ]

    for i, (campo, nombre) in enumerate(
        ETAPAS.items()
    ):

        fig.add_trace(

            go.Scatter(

                x=historico['gestion'],

                y=historico[campo].round(2),

                name=nombre,

                mode='lines+markers',

                line=dict(

                    color=COLORES[i],

                    width=3,

                    dash=estilos_linea[i],

                ),

                marker=dict(
                    size=9,
                ),

                hovertemplate=(
                    'Gestión: %{x}<br>'
                    'Cumplimiento: %{y:.2f}%'
                ),

            )

        )

    fig.update_layout(

        title='Evolución histórica del cumplimiento',

        xaxis=dict(
            title='Gestión',
            dtick=1,
        ),

        yaxis=dict(
            title='Cumplimiento',
            ticksuffix='%',
            range=[0, 105],
        ),

        hovermode='x unified',

    )

    return configurar_grafico(fig, 470)


# ==========================================
# CUMPLIMIENTO POR TIPO DE ENTIDAD
# ==========================================

def grafico_por_tipo(df):

    resumen = (

        df.groupby('tipo')[
            list(ETAPAS.keys())
        ]

        .mean()

        .mul(100)

        .reset_index()

    )

    fig = go.Figure()

    for i, (campo, nombre) in enumerate(
        ETAPAS.items()
    ):

        fig.add_trace(

            go.Bar(

                x=resumen['tipo'],

                y=resumen[campo].round(2),

                name=nombre,

                marker_color=COLORES[i],

                hovertemplate=(
                    '%{x}<br>'
                    'Cumplimiento: %{y:.2f}%'
                ),

            )

        )

    fig.update_layout(

        title='Cumplimiento por tipo de entidad',

        barmode='group',

        yaxis=dict(
            ticksuffix='%',
            range=[0, 105],
        ),

        xaxis=dict(
            tickangle=-20,
        ),

        bargap=0.25,

    )

    return configurar_grafico(fig, 470)
