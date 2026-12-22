import json
import unicodedata

from functools import lru_cache

from django.conf import settings

import plotly.graph_objects as go

from denuncias_bi.consultas import distribuir_por


# ==========================================================
# CONFIGURACION GEOGRAFICA
# ==========================================================

ARCHIVO_MAPA = (

    settings.BASE_DIR

    / 'datos'

    / 'geografia'

    / 'bolivia_departamentos.geojson'

)


DEPARTAMENTOS = {

    'BENI': 'Beni',

    'CHUQUISACA': 'Chuquisaca',

    'COCHABAMBA': 'Cochabamba',

    'LA PAZ': 'La Paz',

    'ORURO': 'Oruro',

    'PANDO': 'Pando',

    'POTOSI': 'Potosí',

    'SANTA CRUZ': 'Santa Cruz',

    'TARIJA': 'Tarija',

}


# ==========================================================
# NORMALIZAR NOMBRES DE DEPARTAMENTOS
# ==========================================================

def normalizar_departamento(nombre):

    nombre = unicodedata.normalize(

        'NFD',

        str(nombre or '')

    )

    nombre = ''.join(

        caracter

        for caracter in nombre

        if unicodedata.category(caracter) != 'Mn'

    )

    nombre = ' '.join(
        nombre.upper().split()
    )

    if nombre.startswith('DEPARTAMENTO DE '):

        nombre = nombre.removeprefix(
            'DEPARTAMENTO DE '
        )

    if nombre.startswith('DEPARTAMENTO DEL '):

        nombre = nombre.removeprefix(
            'DEPARTAMENTO DEL '
        )

    if nombre == 'EL BENI':

        nombre = 'BENI'

    return nombre


# ==========================================================
# CALCULAR ORIENTACION DE POLIGONOS
# ==========================================================

def calcular_area_firmada(anillo):

    area = 0.0

    for indice in range(len(anillo)):

        siguiente = (
            indice + 1
        ) % len(anillo)

        x1, y1 = anillo[indice][:2]

        x2, y2 = anillo[siguiente][:2]

        area += (

            x1 * y2

            - x2 * y1

        )

    return area / 2.0


# ==========================================================
# CORREGIR ORIENTACION DE ANILLOS
# ==========================================================

def orientar_anillo(anillo, exterior=True):

    if len(anillo) < 4:

        raise ValueError(
            'Anillo geográfico inválido.'
        )

    coordenadas = list(anillo)

    if coordenadas[0] != coordenadas[-1]:

        coordenadas.append(
            coordenadas[0]
        )

    area = calcular_area_firmada(
        coordenadas
    )

    # Los polígonos exteriores deben orientarse
    # en sentido horario para el renderizado D3.

    if exterior and area > 0:

        coordenadas.reverse()

    # Los anillos interiores deben conservar
    # la orientación contraria.

    elif not exterior and area < 0:

        coordenadas.reverse()

    return coordenadas


# ==========================================================
# CORREGIR POLIGONO
# ==========================================================

def corregir_poligono(poligono):

    if not poligono:

        raise ValueError(
            'Polígono geográfico vacío.'
        )

    return [

        orientar_anillo(

            anillo,

            exterior=(indice == 0)

        )

        for indice, anillo in enumerate(poligono)

    ]


# ==========================================================
# CORREGIR GEOMETRIA GEOJSON
# ==========================================================

def corregir_geometria(geometria):

    tipo = geometria.get('type')

    coordenadas = geometria.get(
        'coordinates',
        []
    )

    if tipo == 'Polygon':

        geometria['coordinates'] = (
            corregir_poligono(
                coordenadas
            )
        )

    elif tipo == 'MultiPolygon':

        geometria['coordinates'] = [

            corregir_poligono(poligono)

            for poligono in coordenadas

        ]

    else:

        raise ValueError(
            f'Geometría no soportada: {tipo}'
        )

    return geometria


# ==========================================================
# CARGAR Y CORREGIR MAPA DE BOLIVIA
# ==========================================================

@lru_cache(maxsize=1)
def cargar_mapa_bolivia():

    if not ARCHIVO_MAPA.is_file():

        raise FileNotFoundError(
            'No se encontró el GeoJSON de Bolivia.'
        )

    with ARCHIVO_MAPA.open(
        encoding='utf-8-sig'
    ) as archivo:

        geojson = json.load(archivo)

    if geojson.get('type') != 'FeatureCollection':

        raise ValueError(
            'Archivo GeoJSON inválido.'
        )

    nombres = []

    for feature in geojson['features']:

        nombre = normalizar_departamento(

            feature['properties']['shapeName']

        )

        nombres.append(nombre)

        feature['geometry'] = corregir_geometria(

            feature['geometry']

        )

    if (

        len(nombres) != 9

        or set(nombres) != set(DEPARTAMENTOS)

    ):

        raise ValueError(

            'El mapa debe contener los nueve '

            'departamentos de Bolivia.'

        )

    return geojson


# ==========================================================
# GENERAR MAPA COROPLETICO DE BOLIVIA
# ==========================================================

def generar_mapa_departamental(
    queryset,
    geojson_url=None,
):

    geojson = cargar_mapa_bolivia()

    total = queryset.count()

    cantidades = {

        departamento: 0

        for departamento in DEPARTAMENTOS

    }

    sin_departamento = 0

    datos = distribuir_por(

        queryset,

        'departamento'

    )

    # DISTRIBUIR REGISTROS POR DEPARTAMENTO

    for fila in datos:

        departamento = normalizar_departamento(
            fila['nombre']
        )

        if departamento in cantidades:

            cantidades[departamento] += fila['total']

        else:

            sin_departamento += fila['total']

    # CONSTRUIR SERIES CARTOGRAFICAS

    ubicaciones = []

    nombres = []

    valores = []

    porcentajes = []

    for feature in geojson['features']:

        nombre_geojson = feature[
            'properties'
        ]['shapeName']

        clave = normalizar_departamento(
            nombre_geojson
        )

        cantidad = cantidades[clave]

        porcentaje = (

            round(
                cantidad * 100 / total,
                2
            )

            if total

            else 0

        )

        ubicaciones.append(
            nombre_geojson
        )

        nombres.append(
            DEPARTAMENTOS[clave]
        )

        valores.append(
            cantidad
        )

        porcentajes.append(
            porcentaje
        )

    # CREAR MAPA DEPARTAMENTAL

    figura = go.Figure(

        go.Choropleth(

            geojson=(
                geojson_url
                if geojson_url is not None
                else geojson
            ),

            locations=ubicaciones,

            featureidkey='properties.shapeName',

            z=valores,

            zmin=0,

            zmax=max(1, max(valores)),

            text=nombres,

            customdata=porcentajes,

            colorscale=[

                [0.00, '#F3EEDD'],

                [0.25, '#E5D8B0'],

                [0.50, '#D2BD83'],

                [0.75, '#BCA45E'],

                [1.00, '#80692F'],

            ],

            marker_line_color='#FFFFFF',

            marker_line_width=1.5,

            colorbar={

                'title': {

                    'text': 'Registros',

                },

                'thickness': 15,

                'len': 0.70,

                'outlinewidth': 0,

            },

            hovertemplate=(

                '<b>%{text}</b><br>'

                'Registros: %{z:,.0f}<br>'

                'Porcentaje: %{customdata:.2f}%'

                '<extra></extra>'

            ),

        )

    )

    # CONFIGURACION GEOGRAFICA

    figura.update_geos(

        fitbounds='locations',

        projection_type='mercator',

        visible=False,

        showframe=False,

        showcoastlines=False,

        showcountries=False,

        showland=False,

        showocean=False,

        bgcolor='#FFFFFF',

    )

    # CONFIGURACION GENERAL

    figura.update_layout(

        title={

            'text': (
                'Distribución departamental de Bolivia'
            ),

            'x': 0.02,

            'font': {

                'size': 18,

                'color': '#303030',

            },

        },

        height=580,

        autosize=True,

        paper_bgcolor='#FFFFFF',

        font={

            'family': 'Montserrat, Arial, sans-serif',

            'color': '#303030',

        },

        margin={

            'l': 15,

            'r': 15,

            't': 65,

            'b': 75,

        },

        separators=',.',

        hoverlabel={

            'bgcolor': '#FFFFFF',

            'font_size': 13,

        },

    )

    # REGISTROS SIN DEPARTAMENTO IDENTIFICADO

    figura.add_annotation(

        text=(

            f'Registros sin departamento reconocido: '

            f'{sin_departamento:,}'

        ).replace(',', '.'),

        x=0,

        y=-0.04,

        xref='paper',

        yref='paper',

        showarrow=False,

        xanchor='left',

        font={

            'size': 12,

            'color': '#666666',

        },

    )

    # FUENTE CARTOGRAFICA

    figura.add_annotation(

        text=(

            'Fuente cartográfica: GeoBolivia / '

            'geoBoundaries (2015)'

        ),

        x=0,

        y=-0.10,

        xref='paper',

        yref='paper',

        showarrow=False,

        xanchor='left',

        font={

            'size': 10,

            'color': '#666666',

        },

    )

    return figura
