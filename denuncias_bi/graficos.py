import json

from html import escape

import plotly.graph_objects as go

from denuncias_bi.consultas import (
    consultar_registros,
    calcular_indicadores,
    calcular_indicadores_variables,
    calcular_indicadores_derivacion,
    obtener_historico_anual,
    obtener_historico_mensual,
)

from denuncias_bi.mapas import (
    generar_mapa_departamental,
)


# ==========================================================
# PALETA INSTITUCIONAL
# ==========================================================

AZUL = '#303030'

AZUL_OSCURO = '#242424'

AZUL_CLARO = '#80692F'

VERDE = '#16836B'

DORADO = '#BCA45E'

ROJO = '#B91C1C'

GRIS = '#666666'

TEXTO = '#303030'

BLANCO = '#FFFFFF'

BORDE = '#E0E0E0'


COLORES = [
    '#BCA45E',
    '#303030',
    '#80692F',
    '#666666',
    '#E5D8B0',
    '#16836B',
    '#B91C1C',
    '#242424',
]


# ==========================================================
# TITULOS DE VARIABLES
# ==========================================================

TITULOS_VARIABLES = {

    'departamento':
        'Distribución por departamento',

    'municipio':
        'Distribución por municipio',

    'recepcion':
        'Modalidad de recepción',

    'presentacion':
        'Forma de presentación',

    'entidad_posible_hecho':
        'Entidades del posible hecho',

    'posible_acto_corrupcion':
        'Posibles actos de corrupción',

    'estado_denuncia':
        'Estado de denuncia',

    'estado_admision':
        'Estado de admisión',

    'entidad_registradora':
        'Entidades registradoras',

    'unidad':
        'Unidades registradoras',

    'tipo_proceso':
        'Tipos de proceso',

    'unidad_destinataria':
        'Unidades destinatarias',

}


# ==========================================================
# COLORES POR ESTADO
# ==========================================================

COLORES_ESTADOS = {

    'PENDIENTE': DORADO,

    'FINALIZADO': VERDE,

    'VINCULADO': AZUL_CLARO,

    'CANCELADO': ROJO,

    'ARCHIVADO': GRIS,

    'ADMITIDO': VERDE,

    'ADMITIDO EN PARTE': AZUL_CLARO,

    'RECHAZADO': ROJO,

    'PARA REMISION A OTRA ENTIDAD': DORADO,

    'SIN DATO': GRIS,

}


# ==========================================================
# CONFIGURACION GENERAL DE FIGURAS
# ==========================================================

def configurar_figura(
    figura,
    titulo,
    altura=400
):

    figura.update_layout(

        title={

            'text': titulo,

            'x': 0.02,

            'xanchor': 'left',

            'font': {

                'size': 17,

                'color': AZUL,

            },

        },

        template='plotly_white',

        font={

            'family': 'Montserrat, Arial, sans-serif',

            'size': 12,

            'color': TEXTO,

        },

        paper_bgcolor=BLANCO,

        plot_bgcolor=BLANCO,

        height=altura,

        margin={

            'l': 30,

            'r': 30,

            't': 65,

            'b': 45,

        },

        hoverlabel={

            'bgcolor': BLANCO,

            'font_size': 12,

            'font_color': TEXTO,

        },

        separators=',.',

        autosize=True,

    )

    return figura


# ==========================================================
# FORMATO NUMERICO
# ==========================================================

def formatear_numero(valor):

    return f'{valor:,}'.replace(',', '.')


# ==========================================================
# ACORTAR ETIQUETAS EXTENSAS
# ==========================================================

def acortar_texto(texto, longitud=48):

    texto = str(texto)

    if len(texto) <= longitud:

        return escape(texto)

    return escape(
        texto[:longitud - 3]
    ) + '...'


# ==========================================================
# GRAFICO SIN INFORMACION
# ==========================================================

def grafico_vacio(titulo):

    figura = go.Figure()

    figura.add_annotation(

        text=(
            'No existen registros para '
            'los filtros seleccionados.'
        ),

        x=0.5,

        y=0.5,

        xref='paper',

        yref='paper',

        showarrow=False,

        font={

            'size': 14,

            'color': GRIS,

        },

    )

    figura.update_xaxes(
        visible=False
    )

    figura.update_yaxes(
        visible=False
    )

    return configurar_figura(

        figura,

        titulo

    )


# ==========================================================
# GRAFICO DE BARRAS HORIZONTALES
# ==========================================================

def grafico_barras(
    datos,
    titulo,
    limite=None,
    usar_colores_estados=False
):

    if not datos:

        return grafico_vacio(titulo)

    datos = list(datos)

    if limite is not None and len(datos) > limite:

        datos = datos[:limite]

        titulo = f'{titulo} - Top {limite}'

    datos = list(reversed(datos))

    nombres = [

        escape(str(fila['nombre']))

        for fila in datos

    ]

    cantidades = [

        fila['total']

        for fila in datos

    ]

    posiciones = list(
        range(len(datos))
    )

    if usar_colores_estados:

        colores = [

            COLORES_ESTADOS.get(

                str(fila['nombre']).upper(),

                AZUL

            )

            for fila in datos

        ]

    else:

        colores = [

            GRIS

            if fila['nombre'] == 'SIN DATO'

            else AZUL

            for fila in datos

        ]

    altura = max(

        350,

        len(datos) * 30 + 110

    )

    figura = go.Figure(

        go.Bar(

            x=cantidades,

            y=posiciones,

            orientation='h',

            marker_color=colores,

            text=[

                formatear_numero(valor)

                for valor in cantidades

            ],

            textposition='auto',

            customdata=nombres,

            hovertemplate=(

                '<b>%{customdata}</b><br>'

                'Registros: %{x:,.0f}'

                '<extra></extra>'

            ),

        )

    )

    figura.update_yaxes(

        tickmode='array',

        tickvals=posiciones,

        ticktext=[

            acortar_texto(fila['nombre'])

            for fila in datos

        ],

        automargin=True,

    )

    figura.update_xaxes(

        title='Cantidad de registros',

        rangemode='tozero',

        gridcolor=BORDE,

    )

    return configurar_figura(

        figura,

        titulo,

        altura

    )
# ==========================================
# GRAFICO DE POSIBLES ACTOS DE CORRUPCION
# ==========================================

def grafico_actos_corrupcion(datos, titulo):

    datos = list(datos or [])

    if not datos:

        return grafico_vacio(titulo)

    figura = grafico_barras(
        datos,
        titulo
    )

    datos_ordenados = list(
        reversed(datos)
    )

    etiquetas = []

    informacion = []

    cantidades = []

    colores = []

    for fila in datos_ordenados:

        cantidad = fila['total']

        porcentaje = float(
            fila.get('porcentaje', 0)
        )

        porcentaje_texto = (
            f'{porcentaje:.2f}'
            .replace('.', ',')
        )

        cantidades.append(cantidad)

        etiquetas.append(

            f'{formatear_numero(cantidad)} '
            f'({porcentaje_texto}%)'

        )

        informacion.append([

            escape(str(fila['nombre'])),

            porcentaje_texto,

            formatear_numero(cantidad),

        ])

        colores.append(

            GRIS

            if fila['nombre'] == 'SIN DATO'

            else DORADO

        )

    figura.update_traces(

        marker_color=colores,

        text=etiquetas,

        textposition='outside',

        textfont=dict(
            color='#303030',
            size=11
        ),

        cliponaxis=False,

        customdata=informacion,

        hovertemplate=(

            '<b>%{customdata[0]}</b><br>'

            'Denuncias: %{customdata[2]}<br>'

            'Porcentaje: %{customdata[1]}%'

            '<extra></extra>'

        ),

    )

    figura.update_xaxes(

        title='Cantidad de denuncias',

        range=[

            0,

            max(1, max(cantidades) * 1.30)

        ],

        gridcolor=BORDE,

    )

    return figura

# ==========================================================
# GRAFICO CIRCULAR
# ==========================================================

def grafico_circular(
    datos,
    titulo,
    colores=None
):

    datos = list(datos)

    if colores is None:

        colores = [

            GRIS

            if fila['nombre'] == 'SIN DATO'

            else COLORES[indice % len(COLORES)]

            for indice, fila in enumerate(datos)

        ]

    datos_validos = [

        (fila, color)

        for fila, color in zip(datos, colores)

        if fila['total'] > 0

    ]

    if not datos_validos:

        return grafico_vacio(titulo)

    figura = go.Figure(

        go.Pie(

            labels=[

                escape(str(fila['nombre']))

                for fila, _ in datos_validos

            ],

            values=[

                fila['total']

                for fila, _ in datos_validos

            ],

            hole=0.48,

            marker={

                'colors': [

                    color

                    for _, color in datos_validos

                ],

                'line': {

                    'color': BLANCO,

                    'width': 2,

                },

            },

            textinfo='percent',

            hovertemplate=(

                '<b>%{label}</b><br>'

                'Registros: %{value:,.0f}<br>'

                'Porcentaje: %{percent}'

                '<extra></extra>'

            ),

            sort=False,

        )

    )

    figura.update_layout(

        legend={

            'orientation': 'h',

            'y': -0.15,

            'x': 0.5,

            'xanchor': 'center',

        },

    )

    return configurar_figura(

        figura,

        titulo,

        400

    )


# ==========================================================
# EVOLUCION HISTORICA ANUAL
# ==========================================================

def grafico_historico_anual(datos):

    titulo = 'Evolución anual de registros'

    if not datos:

        return grafico_vacio(titulo)

    figura = go.Figure(

        go.Bar(

            x=[

                str(fila['gestion'])

                for fila in datos

            ],

            y=[

                fila['total']

                for fila in datos

            ],

            marker_color=AZUL,

            text=[

                formatear_numero(fila['total'])

                for fila in datos

            ],

            textposition='auto',

            hovertemplate=(

                'Gestión: %{x}<br>'

                'Registros: %{y:,.0f}'

                '<extra></extra>'

            ),

        )

    )

    figura.update_xaxes(

        type='category',

        title='Gestión',

    )

    figura.update_yaxes(

        title='Cantidad de registros',

        rangemode='tozero',

        gridcolor=BORDE,

    )

    return configurar_figura(

        figura,

        titulo

    )


# ==========================================================
# EVOLUCION HISTORICA MENSUAL
# ==========================================================

def grafico_historico_mensual(datos):

    titulo = 'Evolución mensual de registros'

    if not datos:

        return grafico_vacio(titulo)

    figura = go.Figure(

        go.Scatter(

            x=[

                fila['mes'] + '-01'

                for fila in datos

            ],

            y=[

                fila['total']

                for fila in datos

            ],

            mode='lines+markers',

            line={

                'color': AZUL,

                'width': 3,

            },

            marker={

                'color': DORADO,

                'size': 6,

            },

            fill='tozeroy',

            fillcolor='rgba(188,164,94,0.15)',

            hovertemplate=(

                'Periodo: %{x|%m/%Y}<br>'

                'Registros: %{y:,.0f}'

                '<extra></extra>'

            ),

        )

    )

    figura.update_xaxes(

        type='date',

        tickformat='%m/%Y',

        title='Periodo mensual',

    )

    figura.update_yaxes(

        title='Cantidad de registros',

        rangemode='tozero',

        gridcolor=BORDE,

    )

    return configurar_figura(

        figura,

        titulo

    )


# ==========================================================
# DISTRIBUCION POR COMPETENCIA
# ==========================================================

def grafico_competencia(indicadores):

    datos = [

        {

            'nombre': 'Con competencia',

            'total': indicadores['con_competencia'],

        },

        {

            'nombre': 'Sin competencia',

            'total': indicadores['sin_competencia'],

        },

    ]

    return grafico_circular(

        datos,

        'Distribución por competencia',

        colores=[VERDE, DORADO]

    )


# ==========================================================
# DERIVACION Y RECEPCION
# ==========================================================

def grafico_derivacion(datos):

    titulo = 'Derivación y recepción registrada'

    if not datos['total']:

        return grafico_vacio(titulo)

    figura = go.Figure()

    figura.add_trace(

        go.Bar(

            name='Con fecha registrada',

            x=[

                'Derivación',

                'Recepción',

            ],

            y=[

                datos['con_derivacion'],

                datos['con_recepcion'],

            ],

            marker_color=VERDE,

            text=[

                formatear_numero(
                    datos['con_derivacion']
                ),

                formatear_numero(
                    datos['con_recepcion']
                ),

            ],

            textposition='auto',

            hovertemplate=(

                '%{x}<br>'

                'Registros: %{y:,.0f}'

                '<extra></extra>'

            ),

        )

    )

    figura.add_trace(

        go.Bar(

            name='Sin fecha registrada',

            x=[

                'Derivación',

                'Recepción',

            ],

            y=[

                datos['sin_derivacion'],

                datos['sin_recepcion'],

            ],

            marker_color=DORADO,

            text=[

                formatear_numero(
                    datos['sin_derivacion']
                ),

                formatear_numero(
                    datos['sin_recepcion']
                ),

            ],

            textposition='auto',

            hovertemplate=(

                '%{x}<br>'

                'Registros: %{y:,.0f}'

                '<extra></extra>'

            ),

        )

    )

    figura.update_layout(

        barmode='group',

        legend={

            'orientation': 'h',

            'y': -0.15,

        },

    )

    figura.update_yaxes(

        title='Cantidad de registros',

        rangemode='tozero',

        gridcolor=BORDE,

    )

    return configurar_figura(

        figura,

        titulo

    )


# ==========================================================
# CALIDAD DE DATOS
# ==========================================================

def grafico_calidad_datos(variables):

    titulo = 'Completitud de información'

    if not variables or not any(

        datos['total']

        for datos in variables.values()

    ):

        return grafico_vacio(titulo)

    campos = list(variables.keys())

    nombres = [

        TITULOS_VARIABLES.get(

            campo,

            campo

        )

        for campo in campos

    ]

    completos = [

        variables[campo]['porcentaje_con_dato']

        for campo in campos

    ]

    faltantes = [

        variables[campo]['porcentaje_sin_dato']

        for campo in campos

    ]

    figura = go.Figure()

    figura.add_trace(

        go.Bar(

            name='Con información',

            y=nombres,

            x=completos,

            orientation='h',

            marker_color=VERDE,

            hovertemplate=(

                '%{y}<br>'

                'Con información: %{x:.2f}%'

                '<extra></extra>'

            ),

        )

    )

    figura.add_trace(

        go.Bar(

            name='Sin información',

            y=nombres,

            x=faltantes,

            orientation='h',

            marker_color=DORADO,

            hovertemplate=(

                '%{y}<br>'

                'Sin información: %{x:.2f}%'

                '<extra></extra>'

            ),

        )

    )

    figura.update_layout(

        barmode='stack',

        legend={

            'orientation': 'h',

            'y': -0.15,

        },

    )

    figura.update_xaxes(

        range=[0, 100],

        ticksuffix='%',

        gridcolor=BORDE,

    )

    figura.update_yaxes(

        automargin=True,

    )

    return configurar_figura(

        figura,

        titulo,

        520

    )


# ==========================================================
# GENERAR TODOS LOS GRAFICOS DEL DASHBOARD
# ==========================================================

def generar_graficos_denuncias(
    filtros,
    queryset=None,
    indicadores=None,
    variables=None,
    derivacion=None,
    geojson_url=None,
):

    # REUTILIZAR CONSULTA E INDICADORES SI YA FUERON CALCULADOS

    if queryset is None:
        queryset = consultar_registros(filtros)

    # HISTORICO SIN FILTRO DE GESTION

    queryset_historico = consultar_registros(
        filtros,
        incluir_gestion=False
    )

    if indicadores is None:
        indicadores = calcular_indicadores(queryset)

    if variables is None:
        variables = calcular_indicadores_variables(queryset)

    if derivacion is None:
        derivacion = calcular_indicadores_derivacion(queryset)

    # GRAFICOS PRINCIPALES

    figuras = {

        'historico_anual': grafico_historico_anual(

            obtener_historico_anual(
                queryset_historico
            )

        ),

        'historico_mensual': grafico_historico_mensual(

            obtener_historico_mensual(
                queryset
            )

        ),

        'competencia': grafico_competencia(
            indicadores
        ),

        'derivacion': grafico_derivacion(
            derivacion
        ),

        'calidad_datos': grafico_calidad_datos(
            variables
        ),

    }

    # VARIABLES CON GRAFICOS CIRCULARES

    campos_circulares = (

        'recepcion',

        'presentacion',

    )

    # VARIABLES CON RANKING

    campos_ranking = (

        'municipio',

        'entidad_posible_hecho',

        'posible_acto_corrupcion',

        'entidad_registradora',

        'unidad',

        'unidad_destinataria',

    )

    # VARIABLES CON COLORES POR ESTADO

    campos_estados = (

        'estado_denuncia',

        'estado_admision',

    )

    # GENERAR GRAFICOS POR VARIABLE

    for campo, informacion in variables.items():

        datos = informacion['distribucion']

        titulo = TITULOS_VARIABLES.get(

            campo,

            campo

        )

        # GRAFICO DE SELECCION MULTIPLE

        if campo == 'posible_acto_corrupcion':

            figuras[campo] = grafico_actos_corrupcion(
                datos,
                titulo
            )

            continue

        if campo in campos_circulares:

            figura = grafico_circular(

                datos,

                titulo

            )

        else:

            limite = (

                15

                if campo in campos_ranking

                else None

            )

            figura = grafico_barras(

                datos,

                titulo,

                limite=limite,

                usar_colores_estados=(

                    campo in campos_estados

                ),

            )

        figuras[campo] = figura

    # MAPA DE LOS NUEVE DEPARTAMENTOS

    figuras['mapa_bolivia'] = (
        generar_mapa_departamental(
            queryset=queryset,
            geojson_url=geojson_url,
        )
    )

    return figuras


# ==========================================================
# SERIALIZAR GRAFICOS PARA JAVASCRIPT
# ==========================================================

def serializar_graficos_denuncias(figuras):

    return {

        nombre: json.loads(
            figura.to_json()
        )

        for nombre, figura in figuras.items()

    }
