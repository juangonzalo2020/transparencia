import json
from textwrap import wrap

import plotly.graph_objects as go

from .consultas import (
    obtener_distribucion,
    obtener_evolucion_mensual,
    obtener_ranking_entidades,
)


# ==========================================
# COLORES INSTITUCIONALES
# ==========================================

DORADO = "#B5A05A"
DORADO_OSCURO = "#8C783D"

NEGRO = "#303030"
GRIS = "#64748B"
GRIS_CLARO = "#E5E7EB"

AZUL = "#17365D"
VERDE = "#16836B"
ROJO = "#C62828"
NARANJA = "#D97706"
BLANCO = "#FFFFFF"

COLORES = [

    DORADO,
    AZUL,
    VERDE,
    ROJO,
    GRIS,
    NARANJA,
    "#7C3AED",
    "#0891B2",
    "#64748B",
    "#A16207",

]


COLORES_ESTADOS = {

    "ABIERTO": AZUL,
    "CERRADO": VERDE,
    "ADMITIDO": VERDE,
    "RECHAZADO": ROJO,
    "PENDIENTE": NARANJA,
    "FINALIZADO": VERDE,
    "CANCELADO": GRIS,
    "ARCHIVADO": GRIS,
    "EN INVESTIGACION": AZUL,
    "EN INVESTIGACIÓN": AZUL,
    "ADMITIDO EN PARTE": DORADO,
    "PARA REMISION A OTRA ENTIDAD": DORADO_OSCURO,
    "SIN INFORMACION": GRIS_CLARO,

}


# ==========================================
# CONFIGURACION GENERAL
# ==========================================

def configurar_grafico(
    figura,
    titulo,
    altura=360
):

    figura.update_layout(

        title={

            "text": titulo,

            "x": 0.02,

            "xanchor": "left",

            "font": {

                "size": 15,

                "color": NEGRO,

                "family": "Montserrat, Arial, sans-serif",

            },

        },

        font={

            "family": "Montserrat, Arial, sans-serif",

            "size": 11,

            "color": NEGRO,

        },

        paper_bgcolor=BLANCO,

        plot_bgcolor=BLANCO,

        height=altura,

        autosize=True,

        separators=",.",

        margin={

            "l": 55,

            "r": 30,

            "t": 65,

            "b": 45,

        },

        legend={

            "orientation": "h",

            "yanchor": "top",

            "y": -0.12,

            "xanchor": "center",

            "x": 0.5,

        },

        hoverlabel={

            "bgcolor": BLANCO,

            "font_size": 12,

            "font_family": "Montserrat, Arial, sans-serif",

        },

    )

    return figura


# ==========================================
# GRAFICO SIN INFORMACION
# ==========================================

def grafico_vacio(titulo):

    figura = go.Figure()

    figura.add_annotation(

        text="Sin información para los filtros seleccionados",

        x=0.5,

        y=0.5,

        xref="paper",

        yref="paper",

        showarrow=False,

        font={

            "size": 13,

            "color": GRIS,

        },

    )

    figura.update_xaxes(visible=False)

    figura.update_yaxes(visible=False)

    return configurar_grafico(
        figura,
        titulo
    )


# ==========================================
# COLOR SEGUN ESTADO
# ==========================================

def obtener_color_estado(nombre, posicion):

    nombre = str(nombre or "").strip().upper()

    return COLORES_ESTADOS.get(

        nombre,

        COLORES[posicion % len(COLORES)]

    )


# ==========================================
# GRAFICO DE BARRAS VERTICALES
# ==========================================

def grafico_barras(
    datos,
    titulo,
    color=DORADO
):

    if not datos:

        return grafico_vacio(titulo)

    nombres = [
        str(fila["nombre"])
        for fila in datos
    ]

    cantidades = [
        int(fila["cantidad"])
        for fila in datos
    ]

    figura = go.Figure()

    figura.add_trace(

        go.Bar(

            x=nombres,

            y=cantidades,

            marker_color=color,

            text=[

                f"{cantidad:,}".replace(",", ".")

                for cantidad in cantidades

            ],

            textposition="outside",

            cliponaxis=False,

            hovertemplate=(

                "%{x}"

                "<br>Denuncias: %{y:,}"

                "<extra></extra>"

            ),

        )

    )

    figura.update_layout(

        showlegend=False,

        bargap=0.30,

    )

    figura.update_xaxes(

        type="category",

        showgrid=False,

        automargin=True,

    )

    figura.update_yaxes(

        title="Cantidad de denuncias",

        rangemode="tozero",

        gridcolor=GRIS_CLARO,

        tickformat=",d",

    )

    return configurar_grafico(

        figura,

        titulo,

        altura=380

    )


# ==========================================
# GRAFICO DE BARRAS HORIZONTALES
# ==========================================

def grafico_horizontal(
    datos,
    titulo,
    color=DORADO
):

    if not datos:

        return grafico_vacio(titulo)

    datos = sorted(

        datos,

        key=lambda fila: (
            -int(fila["cantidad"]),
            str(fila["nombre"])
        )

    )

    nombres = [

        str(fila["nombre"])

        for fila in datos

    ]

    cantidades = [

        int(fila["cantidad"])

        for fila in datos

    ]

    etiquetas = []

    for fila in datos:

        nombre = str(fila["nombre"])

        codigo = fila.get("codigo")

        if codigo is not None:

            nombre = f"{codigo} - {nombre}"

        etiquetas.append(

            "<br>".join(

                wrap(
                    nombre,
                    width=38
                )

            )

        )

    posiciones = list(range(len(datos)))

    figura = go.Figure()

    figura.add_trace(

        go.Bar(

            x=cantidades,

            y=posiciones,

            orientation="h",

            marker_color=color,

            text=[

                f"{cantidad:,}".replace(",", ".")

                for cantidad in cantidades

            ],

            customdata=nombres,

            textposition="outside",

            cliponaxis=False,

            hovertemplate=(

                "%{customdata}"

                "<br>Denuncias: %{x:,}"

                "<extra></extra>"

            ),

        )

    )

    figura.update_layout(

        showlegend=False,

        bargap=0.35,

    )

    figura.update_xaxes(

        gridcolor=GRIS_CLARO,

        rangemode="tozero",

        title="Cantidad de denuncias",

        tickformat=",d",

    )

    figura.update_yaxes(

        autorange="reversed",

        tickmode="array",

        tickvals=posiciones,

        ticktext=etiquetas,

        automargin=True,

        showgrid=False,

    )

    altura = max(

        380,

        100 + sum(

            max(38, 18 * len(etiqueta.split("<br>")) + 15)

            for etiqueta in etiquetas

        )

    )

    figura = configurar_grafico(

        figura,

        titulo,

        altura=altura

    )

    figura.update_layout(

        margin={

            "l": 260,

            "r": 75,

            "t": 65,

            "b": 50,

        }

    )

    return figura


# ==========================================
# GRAFICO DE DONA
# ==========================================

def grafico_dona(
    datos,
    titulo
):

    if not datos:

        return grafico_vacio(titulo)

    nombres = [

        str(fila["nombre"])

        for fila in datos

    ]

    cantidades = [

        int(fila["cantidad"])

        for fila in datos

    ]

    total = sum(cantidades)

    if total == 0:

        return grafico_vacio(titulo)

    colores = [

        obtener_color_estado(nombre, posicion)

        for posicion, nombre in enumerate(nombres)

    ]

    figura = go.Figure()

    figura.add_trace(

        go.Pie(

            labels=nombres,

            values=cantidades,

            hole=0.62,

            sort=False,

            marker={

                "colors": colores,

                "line": {

                    "color": BLANCO,

                    "width": 2,

                },

            },

            textinfo="percent",

            textposition="auto",

            hovertemplate=(

                "%{label}"

                "<br>Denuncias: %{value:,}"

                "<br>Porcentaje: %{percent:.2%}"

                "<extra></extra>"

            ),

        )

    )

    figura.add_annotation(

        text=(

            f"<b>{total:,}</b>"

        ).replace(",", "."),

        x=0.5,

        y=0.5,

        showarrow=False,

        font={

            "size": 25,

            "color": NEGRO,

        },

    )

    return configurar_grafico(

        figura,

        titulo,

        altura=440

    )


# ==========================================
# DENUNCIAS POR GESTION
# ==========================================

def grafico_gestiones(filtros=None):

    datos = obtener_distribucion(

        "gestion",

        filtros

    )

    datos = sorted(

        datos,

        key=lambda fila: str(fila["nombre"])

    )

    return grafico_barras(

        datos,

        "Denuncias por gestión",

        DORADO

    )


# ==========================================
# EVOLUCION MENSUAL
# ==========================================

def grafico_evolucion_mensual(filtros=None):

    datos = obtener_evolucion_mensual(
        filtros
    )

    titulo = "Evolución mensual de denuncias"

    if not datos:

        return grafico_vacio(titulo)

    periodos = [

        fila["periodo"] + "-01"

        for fila in datos

    ]

    cantidades = [

        int(fila["cantidad"])

        for fila in datos

    ]

    figura = go.Figure()

    figura.add_trace(

        go.Scatter(

            x=periodos,

            y=cantidades,

            mode="lines+markers",

            line={

                "color": DORADO_OSCURO,

                "width": 3,

                "shape": "linear",

            },

            marker={

                "size": 7,

                "color": DORADO,

            },

            fill="tozeroy",

            fillcolor="rgba(181,160,90,0.15)",

            hovertemplate=(

                "%{x|%m/%Y}"

                "<br>Denuncias: %{y:,}"

                "<extra></extra>"

            ),

        )

    )

    figura.update_xaxes(

        type="date",

        tickformat="%m/%Y",

        showgrid=False,

        rangeslider_visible=False,

    )

    figura.update_yaxes(

        title="Cantidad de denuncias",

        rangemode="tozero",

        gridcolor=GRIS_CLARO,

        tickformat=",d",

    )

    figura.update_layout(

        showlegend=False

    )

    return configurar_grafico(

        figura,

        titulo,

        altura=380

    )


# ==========================================
# ESTADO GENERAL
# ==========================================

def grafico_estados(filtros=None):

    return grafico_dona(

        obtener_distribucion(
            "estado",
            filtros
        ),

        "Distribución por estado"

    )


# ==========================================
# ESTADO DE ADMISION
# ==========================================

def grafico_admision(filtros=None):

    return grafico_dona(

        obtener_distribucion(
            "estado_admision",
            filtros
        ),

        "Estado de admisión"

    )


# ==========================================
# ESTADO DE INVESTIGACION
# ==========================================

def grafico_investigacion(filtros=None):

    return grafico_dona(

        obtener_distribucion(
            "estado_investigacion",
            filtros
        ),

        "Estado de investigación"

    )


# ==========================================
# DISTRIBUCION TERRITORIAL
# ==========================================

def grafico_departamentos(filtros=None):

    return grafico_horizontal(

        obtener_distribucion(
            "departamento",
            filtros
        ),

        "Denuncias por departamento del hecho",

        DORADO

    )


# ==========================================
# TIPO DE ENTIDAD
# ==========================================

def grafico_tipos_entidad(filtros=None):

    return grafico_horizontal(

        obtener_distribucion(
            "tipo_entidad",
            filtros
        ),

        "Denuncias por tipo de entidad involucrada",

        AZUL

    )


# ==========================================
# RANKING DE ENTIDADES
# ==========================================

def grafico_entidades_registradoras(filtros=None):

    return grafico_horizontal(

        obtener_ranking_entidades(

            tipo="registradora",

            filtros=filtros,

            limite=15

        ),

        "15 entidades con más denuncias registradas",

        DORADO

    )


def grafico_entidades_involucradas(filtros=None):

    return grafico_horizontal(

        obtener_ranking_entidades(

            tipo="involucrada",

            filtros=filtros,

            limite=15

        ),

        "15 entidades más mencionadas en denuncias",

        AZUL

    )


def grafico_entidades_asignadas(filtros=None):

    return grafico_horizontal(

        obtener_ranking_entidades(

            tipo="asignada",

            filtros=filtros,

            limite=15

        ),

        "15 entidades con más denuncias asignadas",

        VERDE

    )


# ==========================================
# GENERAR TODOS LOS GRAFICOS
# ==========================================

def generar_graficos(filtros=None):

    return {

        "gestiones":
            grafico_gestiones(filtros),

        "evolucion_mensual":
            grafico_evolucion_mensual(filtros),

        "estados":
            grafico_estados(filtros),

        "admision":
            grafico_admision(filtros),

        "investigacion":
            grafico_investigacion(filtros),

        "departamentos":
            grafico_departamentos(filtros),

        "tipos_entidad":
            grafico_tipos_entidad(filtros),

        "entidades_registradoras":
            grafico_entidades_registradoras(filtros),

        "entidades_involucradas":
            grafico_entidades_involucradas(filtros),

        "entidades_asignadas":
            grafico_entidades_asignadas(filtros),

    }


# ==========================================
# SERIALIZAR GRAFICOS PARA DJANGO
# ==========================================

def serializar_graficos(graficos):

    return {

        nombre: json.loads(
            figura.to_json()
        )

        for nombre, figura in graficos.items()

    }