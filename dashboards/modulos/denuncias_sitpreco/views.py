from urllib.parse import urlencode

from django.http import (
    JsonResponse,
    HttpResponseBadRequest,
)

from django.shortcuts import render

from django.views.decorators.cache import never_cache

from django.views.decorators.http import require_GET

from dashboards.decorators import dashboard_requerido
from dashboards.permisos import puede_exportar_dashboard

from auditoria.models import EventoAuditoria

from auditoria.servicios import registrar_evento

from .consultas import (
    obtener_filtros,
    obtener_listado,
    obtener_resumen_territorial,
    obtener_gestiones,
    obtener_indicadores,
    obtener_tiempos,
    obtener_catalogo,
    obtener_ultima_actualizacion,
    buscar_entidades,
)

from .graficos import (
    generar_graficos_estadisticas,
    generar_graficos_seguimiento,
    serializar_graficos,
    generar_graficos_ampliados,
)


# ==========================================
# IDENTIFICADORES DE DASHBOARDS
# ==========================================

CODIGO_ESTADISTICAS = (
    "estadisticas-denuncias-sitpreco"
)

CODIGO_SEGUIMIENTO = (
    "seguimiento-denuncias-sitpreco"
)


# ==========================================
# FILTROS DASHBOARD ESTADISTICO
# ==========================================

FILTROS_ESTADISTICAS = (

    ("departamento", "Departamento"),

    ("municipio", "Municipio"),

    ("competencia", "Competencia"),

    ("presentacion", "Presentación"),

    ("recepcion", "Recepción"),

)


# ==========================================
# FILTROS DASHBOARD SEGUIMIENTO
# ==========================================

FILTROS_SEGUIMIENTO = (

    ("departamento", "Departamento"),

    ("estado", "Estado general"),

    ("estado_admision", "Estado de admisión"),

    ("estado_flujo", "Estado del flujo"),

    ("tipo_proceso", "Tipo de proceso"),

    ("nombre_area", "Área"),

    ("unidad", "Unidad"),

)


# ==========================================
# CONFIGURACION POR DASHBOARD
# ==========================================

def obtener_configuracion(tipo):

    if tipo == "estadisticas":

        return {

            "codigo": CODIGO_ESTADISTICAS,

            "titulo": "Estadísticas de denuncias SITPRECO",

            "descripcion": (
                "Análisis histórico, territorial e "
                "institucional de las denuncias registradas."
            ),

            "plantilla": (
                "dashboards/denuncias_sitpreco/"
                "estadisticas.html"
            ),

            "filtros": FILTROS_ESTADISTICAS,

            "campo_entidad": "entidad_posible_hecho",

            "etiqueta_entidad": "Entidad involucrada",

            "ruta_inicio": (
                "dashboards:denuncias_sitpreco:estadisticas"
            ),

            "ruta_autocompletar": (
                "dashboards:denuncias_sitpreco:"
                "autocompletar_estadisticas"
            ),

        }

    return {

        "codigo": CODIGO_SEGUIMIENTO,

        "titulo": "Seguimiento de denuncias SITPRECO",

        "descripcion": (
            "Análisis de admisión, derivación, recepción, "
            "estados y tiempos de gestión."
        ),

        "plantilla": (
            "dashboards/denuncias_sitpreco/"
            "seguimiento.html"
        ),

        "filtros": FILTROS_SEGUIMIENTO,

        "campo_entidad": "entidad_registradora",

        "etiqueta_entidad": "Entidad registradora",

        "ruta_inicio": (
            "dashboards:denuncias_sitpreco:seguimiento"
        ),

        "ruta_autocompletar": (
            "dashboards:denuncias_sitpreco:"
            "autocompletar_seguimiento"
        ),

    }


# ==========================================
# NORMALIZAR FILTROS POR DASHBOARD
# ==========================================

def aplicar_filtros(request, configuracion):

    campos = [

        campo

        for campo, etiqueta in configuracion["filtros"]

    ]

    campos.extend([

        "gestion",
        "fecha_desde",
        "fecha_hasta",
        "codigo",

        configuracion["campo_entidad"],

    ])

    parametros = {

        campo: (request.POST if request.method == "POST" else request.GET).get(campo, "")

        for campo in campos

    }

    return obtener_filtros(
        parametros
    )


# ==========================================
# PREPARAR CATALOGOS
# ==========================================

def preparar_catalogos(configuracion, filtros):

    catalogos = []

    for campo, etiqueta in configuracion["filtros"]:

        opciones = obtener_catalogo(
            campo,
            filtros
        )

        seleccionado = filtros.get(
            campo,
            ""
        )

        valores = {

            opcion["valor"]

            for opcion in opciones

        }

        if seleccionado and seleccionado not in valores:

            opciones.append({

                "valor": seleccionado,

                "cantidad": 0,

            })

        for opcion in opciones:

            valor = opcion["valor"]

            opcion["etiqueta"] = (

                "Sin dato"

                if valor == "__SIN_DATO__"

                else valor

            )

            opcion["seleccionado"] = (

                valor == seleccionado

            )

        catalogos.append({

            "campo": campo,

            "etiqueta": etiqueta,

            "opciones": opciones,

        })

    return catalogos


# ==========================================
# FORMATEAR INDICADORES
# ==========================================

def formato_entero(valor):

    return f"{int(valor):,}".replace(",", ".")


def formato_decimal(valor):

    if valor is None:

        return "—"

    return f"{valor:.2f}".replace(".", ",")


# ==========================================
# TARJETAS ESTADISTICAS
# ==========================================

def preparar_kpis_estadisticas(indicadores):

    return [

        {

            "titulo": "Total de denuncias",

            "valor": formato_entero(
                indicadores["total_denuncias"]
            ),

            "color": "dorado",

        },

        {

            "titulo": "Entidades involucradas",

            "valor": formato_entero(
                indicadores["total_entidades"]
            ),

            "color": "dorado",

        },

        {

            "titulo": "Departamentos registrados",

            "valor": formato_entero(
                indicadores["total_departamentos"]
            ),

            "color": "azul",

        },

        {

            "titulo": "Municipios registrados",

            "valor": formato_entero(
                indicadores["total_municipios"]
            ),

            "color": "azul",

        },

        {

            "titulo": "Con competencia",

            "valor": formato_entero(
                indicadores["competencia_si"]
            ),

            "detalle": (

                formato_decimal(
                    indicadores["porcentaje_competencia"]
                )

                + "%"

            ),

            "color": "verde",

        },

        {

            "titulo": "Sin competencia",

            "valor": formato_entero(
                indicadores["competencia_no"]
            ),

            "color": "gris",

        },

    ]


# ==========================================
# TARJETAS DE SEGUIMIENTO
# ==========================================

def preparar_kpis_seguimiento(
    indicadores,
    tiempos
):

    return [

        {

            "titulo": "Total de denuncias",

            "valor": formato_entero(
                indicadores["total_denuncias"]
            ),

            "color": "dorado",

        },

        {

            "titulo": "Flujo pendiente",

            "valor": formato_entero(
                indicadores["flujo_pendiente"]
            ),

            "detalle": (

                formato_decimal(
                    indicadores["porcentaje_pendientes"]
                )

                + "%"

            ),

            "color": "naranja",

        },

        {

            "titulo": "Flujo finalizado",

            "valor": formato_entero(
                indicadores["flujo_finalizado"]
            ),

            "detalle": (

                formato_decimal(
                    indicadores["porcentaje_finalizadas"]
                )

                + "%"

            ),

            "color": "verde",

        },

        {

            "titulo": "Admitidas",

            "valor": formato_entero(
                indicadores["admitidas"]
            ),

            "color": "verde",

        },

        {

            "titulo": "Rechazadas",

            "valor": formato_entero(
                indicadores["rechazadas"]
            ),

            "color": "rojo",

        },

        {

            "titulo": "Admitidas en parte",

            "valor": formato_entero(
                indicadores["admitidas_en_parte"]
            ),

            "color": "dorado",

        },

        {

            "titulo": "Promedio de derivación (días)",

            "valor": formato_decimal(
                tiempos["promedio_dias_derivacion"]
            ),

            "detalle": (

                formato_entero(
                    tiempos["casos_derivacion_validos"]
                )

                + " casos válidos"

            ),

            "color": "azul",

        },

        {

            "titulo": "Promedio de recepción (días)",

            "valor": formato_decimal(
                tiempos["promedio_dias_recepcion"]
            ),

            "detalle": (

                formato_entero(
                    tiempos["casos_recepcion_validos"]
                )

                + " casos válidos"

            ),

            "color": "azul",

        },

    ]


# ==========================================
# REGISTRAR AUDITORIA
# ==========================================

def registrar_consulta(
    request,
    configuracion,
    filtros,
    total
):

    accion = (

        EventoAuditoria.Accion.CONSULTA_FILTROS

        if filtros

        else EventoAuditoria.Accion.ACCESO_DASHBOARD

    )

    detalles = {

        "dashboard": configuracion["codigo"],

        "cantidad_registros": total,

        "operacion": "CONSULTA_DENUNCIAS_SITPRECO",

    }

    if filtros.get("gestion"):

        detalles["gestion"] = filtros["gestion"]

    registrar_evento(

        accion=accion,

        request=request,

        resultado=EventoAuditoria.Resultado.EXITOSO,

        modulo="dashboards",

        recurso=configuracion["codigo"],

        descripcion=configuracion["titulo"],

        detalles=detalles,

        cantidad_registros=total,

        codigo_http=200,

    )


# ==========================================
# CONSTRUIR DASHBOARD
# ==========================================

def mostrar_dashboard(request, tipo):

    from dashboards.permisos import (
        obtener_dashboards_autorizados,
    )

    codigos_autorizados = set(

        obtener_dashboards_autorizados(
            request.user
        ).values_list(
            "codigo",
            flat=True
        )

    )

    configuracion = obtener_configuracion(
        tipo
    )

    try:

        filtros = aplicar_filtros(
            request,
            configuracion
        )

    except ValueError:

        return HttpResponseBadRequest(
            "Filtros incorrectos."
        )

    indicadores = obtener_indicadores(
        filtros
    )

    tiempos = None
    listado = None
    territorial = []
    figuras = {}

    secciones = [
        ("resumen", "Resumen ejecutivo"),
        ("territorial", "Análisis territorial")
        if tipo == "estadisticas"
        else ("procesos", "Seguimiento de procesos"),
        ("consulta", "Consulta de denuncias"),
    ]
    seccion = request.GET.get("seccion", "resumen")
    if seccion not in {clave for clave, _ in secciones}:
        return HttpResponseBadRequest("Sección incorrecta.")

    if tipo == "estadisticas":
        kpis = preparar_kpis_estadisticas(indicadores)
    else:
        tiempos = obtener_tiempos(filtros)
        kpis = preparar_kpis_seguimiento(indicadores, tiempos)

    if seccion == "consulta":

        if filtros:

            try:

                listado = obtener_listado(
                    filtros,
                    pagina=request.GET.get("pagina", 1),
                    limite=25
                )

            except ValueError:

                return HttpResponseBadRequest(
                    "Página incorrecta."
                )

    else:
        if tipo == "estadisticas":
            figuras = generar_graficos_estadisticas(filtros)
        else:
            figuras = generar_graficos_seguimiento(filtros)

        figuras.update(generar_graficos_ampliados(tipo, filtros))

        claves_detalle = (
            ("departamentos", "municipios", "ranking_involucradas")
            if tipo == "estadisticas"
            else ("tipo_proceso", "areas", "unidades",
                  "ranking_registradoras", "tiempos_derivacion", "tiempos_recepcion")
        )
        figuras = {
            clave: figura for clave, figura in figuras.items()
            if (clave in claves_detalle) == (seccion != "resumen")
        }

        if seccion == "territorial":
            territorial = obtener_resumen_territorial(filtros)

    graficos = serializar_graficos(figuras)

    contexto = {


        "tipo_dashboard": tipo,

        "puede_ver_seguimiento_sitpreco": (
            CODIGO_SEGUIMIENTO in codigos_autorizados
        ),

        "puede_ver_estadisticas_sitpreco": (
            CODIGO_ESTADISTICAS in codigos_autorizados
        ),
        "seccion": seccion,
        "secciones": secciones,
        "querystring": urlencode(filtros),
        "listado": listado,
        "puede_exportar": puede_exportar_dashboard(request.user, request.dashboard_actual),
        "ruta_exportacion": (
            "dashboards:denuncias_sitpreco:exportar_estadisticas"
            if tipo == "estadisticas" else
            "dashboards:denuncias_sitpreco:exportar_seguimiento"
        ),
        "territorial": territorial,

        "configuracion": configuracion,

        "titulo": configuracion["titulo"],

        "descripcion": configuracion["descripcion"],

        "gestiones": obtener_gestiones(),

        "filtros": filtros,

        "catalogos": preparar_catalogos(
            configuracion,
            filtros
        ),

        "entidad_seleccionada": filtros.get(

            configuracion["campo_entidad"],

            ""

        ),

        "indicadores": indicadores,

        "tiempos": tiempos,

        "kpis": kpis,

        "graficos": graficos,

        "ultima_actualizacion": (
            obtener_ultima_actualizacion()
        ),

    }

    respuesta = render(

        request,

        configuracion["plantilla"],

        contexto

    )

    registrar_consulta(

        request,

        configuracion,

        filtros,

        indicadores["total_denuncias"]

    )

    return respuesta


# ==========================================
# DASHBOARD DE ESTADISTICAS
# ==========================================

@never_cache
@dashboard_requerido(CODIGO_ESTADISTICAS)
@require_GET
def estadisticas(request):

    return mostrar_dashboard(
        request,
        "estadisticas"
    )


# ==========================================
# DASHBOARD DE SEGUIMIENTO
# ==========================================

@never_cache
@dashboard_requerido(CODIGO_SEGUIMIENTO)
@require_GET
def seguimiento(request):

    return mostrar_dashboard(
        request,
        "seguimiento"
    )


# ==========================================
# AUTOCOMPLETAR ENTIDADES
# ==========================================

def autocompletar(request, tipo):

    configuracion = obtener_configuracion(
        tipo
    )

    termino = request.GET.get(

        "q",

        ""

    ).strip()[:100]

    if len(termino) < 2:

        return JsonResponse({

            "resultados": [],

            "total": 0,

        })

    try:

        filtros = aplicar_filtros(

            request,

            configuracion

        )

    except ValueError:

        return JsonResponse({

            "resultados": [],

            "total": 0,

        }, status=400)

    resultados = buscar_entidades(

        termino=termino,

        campo=configuracion["campo_entidad"],

        filtros=filtros

    )

    return JsonResponse({

        "resultados": resultados,

        "total": len(resultados),

    })


@never_cache
@dashboard_requerido(CODIGO_ESTADISTICAS)
@require_GET
def autocompletar_estadisticas(request):

    return autocompletar(
        request,
        "estadisticas"
    )


@never_cache
@dashboard_requerido(CODIGO_SEGUIMIENTO)
@require_GET
def autocompletar_seguimiento(request):

    return autocompletar(
        request,
        "seguimiento"
    )
