import json

from html import escape

import plotly.graph_objects as go

from .consultas import (
    obtener_distribucion,
    obtener_evolucion_anual,
    obtener_evolucion_mensual,
    obtener_comparativo_mensual,
    obtener_resumen_territorial,
    obtener_ranking_entidades,
    obtener_distribucion_tiempos,
    obtener_calidad_datos,
)


# ==========================================
# COLORES INSTITUCIONALES
# ==========================================

DORADO = "#B9A35D"

DORADO_OSCURO = "#8F793C"

AZUL = "#17365D"

VERDE = "#16836B"

ROJO = "#C62828"

GRIS = "#64748B"

GRIS_CLARO = "#CBD5E1"

NARANJA = "#D97706"

NEGRO = "#303030"

BLANCO = "#FFFFFF"


COLORES = [

    DORADO,

    AZUL,

    VERDE,

    GRIS,

    NARANJA,

    ROJO,

    DORADO_OSCURO,

    GRIS_CLARO,

]


COLORES_ESTADOS = {

    "ADMITIDO": VERDE,

    "ADMITIDO EN PARTE": DORADO,

    "RECHAZADO": ROJO,

    "PENDIENTE": NARANJA,

    "FINALIZADO": VERDE,

    "VINCULADO": AZUL,

    "CANCELADO": GRIS,

    "ARCHIVADO": GRIS_CLARO,

    "PARA REMISION A OTRA ENTIDAD": AZUL,

    "SIN DATO": GRIS_CLARO,

    "SI": VERDE,

    "NO": GRIS,

}


# ==========================================
# ESTILO GENERAL
# ==========================================

def aplicar_estilo(figura, titulo, altura=400):

    figura.update_layout(

        title={

            "text": titulo,

            "x": 0.03,

            "font": {

                "size": 17,

                "color": NEGRO,

            },

        },

        paper_bgcolor=BLANCO,

        plot_bgcolor=BLANCO,

        font={

            "family": "Arial, sans-serif",

            "size": 12,

            "color": NEGRO,

        },

        height=altura,

        margin={

            "l": 35,

            "r": 35,

            "t": 65,

            "b": 45,

        },

        hoverlabel={

            "bgcolor": NEGRO,

            "font_color": BLANCO,

        },

    )

    figura.update_xaxes(
        gridcolor="#E5E7EB",
        automargin=True
    )

    figura.update_yaxes(
        gridcolor="#E5E7EB",
        automargin=True
    )

    return figura


# ==========================================
# GRAFICO SIN RESULTADOS
# ==========================================

def grafico_vacio(titulo):

    figura = go.Figure()

    figura.add_annotation(

        text="No existen registros para los filtros seleccionados.",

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

    figura.update_xaxes(
        visible=False
    )

    figura.update_yaxes(
        visible=False
    )

    return aplicar_estilo(
        figura,
        titulo
    )


# ==========================================
# OBTENER COLOR DE CATEGORIA
# ==========================================

def obtener_color(categoria, indice):

    categoria = str(categoria).upper()

    return COLORES_ESTADOS.get(

        categoria,

        COLORES[indice % len(COLORES)]

    )


# ==========================================
# ACORTAR ETIQUETAS EXTENSAS
# ==========================================

def acortar(texto, limite=55):

    texto = str(texto)

    if len(texto) > limite:

        texto = texto[:limite - 3] + "..."

    return escape(texto)


# ==========================================
# GRAFICO DE BARRAS HORIZONTALES
# ==========================================

def grafico_barras_horizontales(
    datos,
    titulo,
    altura=430
):

    if not datos:

        return grafico_vacio(titulo)

    categorias = [

        str(fila["categoria"])

        for fila in datos

    ]

    cantidades = [

        int(fila["cantidad"])

        for fila in datos

    ]

    colores = [

        obtener_color(categoria, indice)

        for indice, categoria in enumerate(
            categorias
        )

    ]

    etiquetas = [

        acortar(categoria)

        for categoria in categorias

    ]

    figura = go.Figure(

        go.Bar(

            x=cantidades,

            y=etiquetas,

            orientation="h",

            marker_color=colores,

            text=[

                f"{cantidad:,}".replace(",", ".")

                for cantidad in cantidades

            ],

            textposition="outside",

            customdata=[

                escape(categoria)

                for categoria in categorias

            ],

            hovertemplate=(

                "%{customdata}"

                "<br>Denuncias: %{x:,d}"

                "<extra></extra>"

            ),

            cliponaxis=False,

        )

    )

    aplicar_estilo(
        figura,
        titulo,
        altura
    )

    figura.update_yaxes(

        autorange="reversed",

        showgrid=False,

    )

    figura.update_xaxes(

        title="Cantidad de denuncias",

        range=[

            0,

            max(1, max(cantidades) * 1.20)

        ],

        tickformat=",d",

    )

    return figura


# ==========================================
# GRAFICO CIRCULAR
# ==========================================

def grafico_circular(datos, titulo):

    if not datos:

        return grafico_vacio(titulo)

    categorias = [

        str(fila["categoria"])

        for fila in datos

    ]

    cantidades = [

        int(fila["cantidad"])

        for fila in datos

    ]

    colores = [

        obtener_color(categoria, indice)

        for indice, categoria in enumerate(
            categorias
        )

    ]

    figura = go.Figure(

        go.Pie(

            labels=[

                escape(categoria)

                for categoria in categorias

            ],

            values=cantidades,

            hole=0.52,

            sort=False,

            marker={

                "colors": colores,

                "line": {

                    "color": BLANCO,

                    "width": 2,

                },

            },

            textinfo="percent",

            textposition="inside",

            hovertemplate=(

                "%{label}"

                "<br>Cantidad: %{value:,d}"

                "<br>Porcentaje: %{percent}"

                "<extra></extra>"

            ),

        )

    )

    aplicar_estilo(

        figura,

        titulo,

        450

    )

    figura.update_layout(

        legend={

            "orientation": "h",

            "y": -0.10,

            "x": 0.5,

            "xanchor": "center",

        },

        separators=",.",

        annotations=[{

            "text": (

                f"<b>{sum(cantidades):,}</b>"

                .replace(",", ".")

                + "<br>Total"

            ),

            "x": 0.5,

            "y": 0.5,

            "showarrow": False,

            "font": {

                "size": 18,

                "color": NEGRO,

            },

        }],

    )

    return figura


# ==========================================
# EVOLUCION ANUAL
# ==========================================

def grafico_evolucion_anual(filtros=None):

    datos = obtener_evolucion_anual(
        filtros
    )

    titulo = "Denuncias por gestión"

    if not datos:

        return grafico_vacio(titulo)

    gestiones = [

        str(fila["gestion"])

        if fila["gestion"] is not None

        else "Sin fecha"

        for fila in datos

    ]

    cantidades = [

        int(fila["cantidad"])

        for fila in datos

    ]

    figura = go.Figure(

        go.Bar(

            x=gestiones,

            y=cantidades,

            marker_color=DORADO,

            text=cantidades,

            texttemplate="%{text:,d}",

            textposition="outside",

            cliponaxis=False,

            hovertemplate=(

                "Gestión: %{x}"

                "<br>Denuncias: %{y:,d}"

                "<extra></extra>"

            ),

        )

    )

    aplicar_estilo(
        figura,
        titulo
    )

    figura.update_xaxes(

        type="category",

        title="Gestión",

    )

    figura.update_yaxes(

        title="Cantidad de denuncias",

        range=[

            0,

            max(cantidades) * 1.18

        ],

        tickformat=",d",

    )

    figura.update_layout(
        separators=",."
    )

    return figura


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

    figura = go.Figure(

        go.Bar(

            x=[

                fila["periodo"]

                for fila in datos

            ],

            y=[

                int(fila["cantidad"])

                for fila in datos

            ],

            marker_color=DORADO,

            hovertemplate=(

                "Periodo: %{x}"

                "<br>Denuncias: %{y:,d}"

                "<extra></extra>"

            ),

        )

    )

    aplicar_estilo(
        figura,
        titulo,
        400
    )

    figura.update_xaxes(

        type="category",

        tickangle=-45,

        title="Periodo",

    )

    figura.update_yaxes(

        title="Cantidad de denuncias",

        rangemode="tozero",

        tickformat=",d",

    )

    figura.update_layout(
        separators=",."
    )

    return figura


# ==========================================
# DASHBOARD 1
# ESTADISTICAS DE DENUNCIAS
# ==========================================

def generar_graficos_estadisticas(filtros=None):

    return {

        "evolucion_anual":

            grafico_evolucion_anual(
                filtros
            ),

        "evolucion_mensual":

            grafico_evolucion_mensual(
                filtros
            ),

        "departamentos":

            grafico_barras_horizontales(

                obtener_distribucion(
                    "departamento",
                    filtros
                ),

                "Denuncias por departamento"

            ),

        "entidades":

            grafico_barras_horizontales(

                obtener_distribucion(
                    "entidad_posible_hecho",
                    filtros,
                    limite=15
                ),

                "15 entidades o categorías más frecuentes",

                altura=600

            ),

        "actos_corrupcion":

            grafico_barras_horizontales(

                obtener_distribucion(
                    "posible_acto_corrupcion",
                    filtros,
                    limite=12
                ),

                "Principales posibles actos de corrupción",

                altura=500

            ),

        "competencia":

            grafico_circular(

                obtener_distribucion(
                    "competencia",
                    filtros
                ),

                "Competencia institucional"

            ),

        "presentacion":

            grafico_circular(

                obtener_distribucion(
                    "presentacion",
                    filtros
                ),

                "Modalidad de presentación"

            ),

        "recepcion":

            grafico_circular(

                obtener_distribucion(
                    "recepcion",
                    filtros
                ),

                "Modalidad de recepción"

            ),

    }


# ==========================================
# DASHBOARD 2
# SEGUIMIENTO DE DENUNCIAS
# ==========================================

def generar_graficos_seguimiento(filtros=None):

    return {

        "estado":

            grafico_barras_horizontales(

                obtener_distribucion(
                    "estado",
                    filtros
                ),

                "Estado general de denuncias",

                altura=480

            ),

        "estado_admision":

            grafico_circular(

                obtener_distribucion(
                    "estado_admision",
                    filtros
                ),

                "Estado de admisión"

            ),

        "estado_flujo":

            grafico_circular(

                obtener_distribucion(
                    "estado_flujo",
                    filtros
                ),

                "Estado del flujo de atención"

            ),

        "tipo_proceso":

            grafico_barras_horizontales(

                obtener_distribucion(
                    "tipo_proceso",
                    filtros
                ),

                "Distribución por tipo de proceso"

            ),

        "entidades_registradoras":

            grafico_barras_horizontales(

                obtener_distribucion(
                    "entidad_registradora",
                    filtros,
                    limite=15
                ),

                "15 entidades registradoras o categorías más frecuentes",

                altura=600

            ),

        "areas":

            grafico_barras_horizontales(

                obtener_distribucion(
                    "nombre_area",
                    filtros,
                    limite=12
                ),

                "Principales áreas responsables",

                altura=500

            ),

        "unidades":

            grafico_barras_horizontales(

                obtener_distribucion(
                    "unidad",
                    filtros,
                    limite=12
                ),

                "Principales unidades",

                altura=500

            ),

    }


# ==========================================
# SERIALIZAR GRAFICOS
# ==========================================

def serializar_graficos(figuras):

    return {

        nombre: json.loads(
            figura.to_json()
        )

        for nombre, figura in figuras.items()

    }


# ==========================================
# COMPARATIVO MENSUAL
# ==========================================

MESES = (
    "Ene", "Feb", "Mar", "Abr", "May", "Jun",
    "Jul", "Ago", "Sep", "Oct", "Nov", "Dic",
)


def grafico_comparativo_mensual(filtros=None):
    titulo = "Comparativo mensual por gestión"
    filas = obtener_comparativo_mensual(filtros)
    if not filas:
        return grafico_vacio(titulo)

    series = {}
    for fila in filas:
        gestion = str(fila["gestion"])
        mes = int(fila["mes"])
        if 1 <= mes <= 12:
            series.setdefault(gestion, {})[mes] = int(fila["cantidad"])

    figura = go.Figure()
    for indice, (gestion, meses) in enumerate(sorted(series.items())):
        figura.add_trace(go.Scatter(
            x=list(MESES),
            # No se trazan valores inexistentes como si fueran cero.
            y=[meses.get(mes) for mes in range(1, 13)],
            mode="lines+markers",
            connectgaps=False,
            name=gestion,
            line={"width": 3, "color": COLORES[indice % len(COLORES)]},
            customdata=[gestion] * 12,
            hovertemplate=(
                "Gestión: %{customdata}<br>Mes: %{x}"
                "<br>Denuncias: %{y:,d}<extra></extra>"
            ),
        ))

    aplicar_estilo(figura, titulo, 430)
    figura.update_layout(
        separators=",.",
        legend={"orientation": "h", "y": -0.20},
        hovermode="x unified",
        margin={"l": 45, "r": 30, "t": 65, "b": 80},
    )
    figura.update_xaxes(categoryorder="array", categoryarray=list(MESES))
    figura.update_yaxes(title="Denuncias registradas", rangemode="tozero", tickformat=",d")
    return figura


# ==========================================
# RANKING INSTITUCIONAL CON INDICADORES
# ==========================================

def grafico_ranking_institucional(filtros=None, campo="entidad_posible_hecho", limite=15):
    if campo not in ("entidad_posible_hecho", "entidad_registradora"):
        raise ValueError("Campo de entidad no permitido.")

    titulo = (
        "Entidades involucradas con más denuncias"
        if campo == "entidad_posible_hecho"
        else "Entidades registradoras con más denuncias"
    )

    filas = obtener_ranking_entidades(filtros, campo=campo, limite=limite)
    if not filas:
        return grafico_vacio(titulo)

    nombres = [escape(str(f["entidad"])) for f in filas]
    etiquetas = [acortar(f["entidad"], 48) for f in filas]
    cantidades = [int(f["cantidad"]) for f in filas]

    datos_hover = [
        [escape(str(f["entidad"])), int(f["admitidas"]), int(f["rechazadas"]),
         int(f["pendientes"]), int(f["finalizadas"]), float(f["porcentaje_finalizadas"])]
        for f in filas
    ]

    figura = go.Figure(go.Bar(
        x=cantidades,
        y=nombres,
        orientation="h",
        marker_color=AZUL,
        text=cantidades,
        texttemplate="%{text:,d}",
        textposition="outside",
        cliponaxis=False,
        customdata=datos_hover,
        hovertemplate=(
            "%{customdata[0]}<br>Total: %{x:,d}"
            "<br>Admitidas: %{customdata[1]:,d}"
            "<br>Rechazadas: %{customdata[2]:,d}"
            "<br>Pendientes (flujo): %{customdata[3]:,d}"
            "<br>Finalizadas (flujo): %{customdata[4]:,d}"
            "<br>% finalizadas: %{customdata[5]:.2f}%<extra></extra>"
        ),
    ))
    aplicar_estilo(figura, titulo, max(390, len(filas) * 29 + 110))
    figura.update_layout(separators=",.", showlegend=False)
    figura.update_yaxes(
        tickmode="array", tickvals=nombres, ticktext=etiquetas,
        autorange="reversed", showgrid=False,
    )
    figura.update_xaxes(title="Denuncias", range=[0, max(1, max(cantidades) * 1.2)])
    return figura


# ==========================================
# DISTRIBUCION MUNICIPAL
# ==========================================

def grafico_municipios(filtros=None, limite=15):
    filas = obtener_resumen_territorial(filtros, por_municipio=True)
    filas = [
        f for f in filas
        if f["municipio"] != "Sin dato"
    ][:max(1, min(30, int(limite)))]

    datos = [
        {"categoria": f'{f["municipio"]} — {f["departamento"]}', "cantidad": f["cantidad"]}
        for f in filas
    ]
    return grafico_barras_horizontales(
        datos,
        "Municipios con más denuncias",
        altura=max(420, len(datos) * 30 + 100),
    )


# ==========================================
# RANGOS DE TIEMPOS
# ==========================================

def grafico_tiempos_tramitacion(filtros=None, etapa="derivacion"):
    titulos = {
        "derivacion": "Días calendario entre registro y derivación",
        "recepcion": "Días calendario entre derivación y recepción",
    }
    if etapa not in titulos:
        raise ValueError("Etapa no permitida.")

    titulo = titulos[etapa]
    filas = obtener_distribucion_tiempos(filtros, etapa=etapa)
    cantidades = [int(f["cantidad"]) for f in filas]
    if not sum(cantidades):
        return grafico_vacio(titulo)

    nombres = [f["categoria"] for f in filas]
    colores = [
        ROJO if n == "Fecha inconsistente"
        else GRIS_CLARO if n == "Sin fechas completas"
        else DORADO if n == "Más de 90 días"
        else AZUL
        for n in nombres
    ]
    figura = go.Figure(go.Bar(
        x=cantidades, y=nombres, orientation="h",
        marker_color=colores,
        text=cantidades, texttemplate="%{text:,d}", textposition="outside",
        cliponaxis=False,
        hovertemplate="%{y}<br>Denuncias: %{x:,d}<extra></extra>",
    ))
    aplicar_estilo(figura, titulo, 420)
    figura.update_layout(separators=",.", showlegend=False)
    figura.update_yaxes(autorange="reversed", showgrid=False)
    figura.update_xaxes(title="Denuncias", range=[0, max(1, max(cantidades) * 1.2)])
    return figura


# ==========================================
# COBERTURA DE LOS CAMPOS
# ==========================================

ETIQUETAS_COBERTURA = {
    "departamento": "Departamento",
    "municipio": "Municipio",
    "entidad_posible_hecho": "Entidad involucrada",
    "entidad_registradora": "Entidad registradora",
    "estado_admision": "Estado de admisión",
    "estado_flujo": "Estado del flujo",
    "tipo_proceso": "Tipo de proceso",
    "posible_acto_corrupcion": "Posible acto de corrupción",
    "fecha_registro": "Fecha de registro",
    "fecha_derivacion": "Fecha de derivación",
    "fecha_recepcion": "Fecha de recepción",
}


def grafico_cobertura_informacion(filtros=None):
    titulo = "Cobertura de información registrada"
    resumen = obtener_calidad_datos(filtros)
    if not resumen["total"]:
        return grafico_vacio(titulo)

    filas = resumen["campos"]
    etiquetas = [ETIQUETAS_COBERTURA.get(f["campo"], f["campo"]) for f in filas]
    con_dato = [float(f["porcentaje_con_dato"]) for f in filas]
    sin_dato = [round(100 - p, 2) for p in con_dato]

    figura = go.Figure([
        go.Bar(
            x=con_dato, y=etiquetas, orientation="h",
            name="Con dato", marker_color=VERDE,
            customdata=[int(f["con_dato"]) for f in filas],
            hovertemplate="%{y}<br>Con dato: %{customdata:,d} (%{x:.2f}%)<extra></extra>",
        ),
        go.Bar(
            x=sin_dato, y=etiquetas, orientation="h",
            name="Sin dato", marker_color=GRIS_CLARO,
            customdata=[int(f["sin_dato"]) for f in filas],
            hovertemplate="%{y}<br>Sin dato: %{customdata:,d} (%{x:.2f}%)<extra></extra>",
        ),
    ])
    aplicar_estilo(figura, titulo, 480)
    figura.update_layout(
        barmode="stack", separators=",.",
        legend={"orientation": "h", "y": -0.14},
        margin={"l": 35, "r": 25, "t": 65, "b": 70},
    )
    figura.update_yaxes(autorange="reversed", showgrid=False)
    figura.update_xaxes(range=[0, 100], ticksuffix="%", title="Porcentaje del total")
    return figura


# ==========================================
# GRAFICOS AMPLIADOS POR DASHBOARD
# ==========================================

def generar_graficos_ampliados(tipo="estadisticas", filtros=None):
    # Separa las nuevas figuras de las antiguas para preservar
    # las plantillas y rutas existentes durante la transición.
    if tipo == "estadisticas":
        return {
            "comparativo_mensual": grafico_comparativo_mensual(filtros),
            "municipios": grafico_municipios(filtros),
            "ranking_involucradas": grafico_ranking_institucional(filtros),
            "cobertura": grafico_cobertura_informacion(filtros),
        }

    if tipo == "seguimiento":
        return {
            "ranking_registradoras": grafico_ranking_institucional(
                filtros, campo="entidad_registradora"
            ),
            "tiempos_derivacion": grafico_tiempos_tramitacion(
                filtros, etapa="derivacion"
            ),
            "tiempos_recepcion": grafico_tiempos_tramitacion(
                filtros, etapa="recepcion"
            ),
        }

    raise ValueError("Dashboard no permitido.")
