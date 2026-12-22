from math import ceil
from urllib.parse import urlencode

from django.http import JsonResponse
from django.core.exceptions import PermissionDenied

from accesos_denuncias.permisos import (
    obtener_perfil_acceso,
)
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import (
    require_GET,
    require_http_methods,
)

from django.views.decorators.csrf import csrf_protect

from dashboards.decorators import dashboard_requerido

from auditoria.models import EventoAuditoria
from auditoria.servicios import registrar_evento

from .consultas import (

    REGISTROS_POR_PAGINA,

    obtener_filtros,

    obtener_catalogos,

    obtener_indicadores,

    obtener_denuncias,

    contar_denuncias,

    buscar_entidades,

    obtener_municipios,

)

from .consultas_restringidas import (

    obtener_busqueda_restringida,

    obtener_listado_restringido,

)

from .graficos import (

    generar_graficos,

    serializar_graficos,

)


# ==========================================
# CONFIGURACION DEL DASHBOARD
# ==========================================

CODIGO_DASHBOARD = "gestion-denuncias-admin"

TITULO_DASHBOARD = (
    "Gestión Administrativa de Denuncias SITPRECO"
)

MODULO = "dashboards"


# ==========================================
# VALIDAR EXISTENCIA DE FILTROS
# ==========================================

def existen_filtros(filtros):

    return any(

        valor is not None and valor != ""

        for campo, valor in filtros.items()

        if campo not in (
            "errores",
            "_perfil",
        )

    )


# ==========================================
# CONSERVAR FILTROS EN LA PAGINACION
# ==========================================

def construir_querystring(filtros):

    if filtros.get("errores"):

        return ""

    parametros = {}

    for campo, valor in filtros.items():

        if campo in (
            "errores",
            "_perfil",
        ):

            continue

        if valor is None or valor == "":

            continue

        parametros[campo] = str(valor)

    return urlencode(parametros)


# ==========================================
# OBTENER PAGINA
# ==========================================

def obtener_pagina(request):

    try:

        pagina = int(

            request.GET.get("pagina", 1)

        )

        return max(1, pagina)

    except (ValueError, TypeError):

        return 1


# ==========================================
# REGISTRAR AUDITORIA DEL DASHBOARD
# ==========================================

def registrar_consulta(
    request,
    filtros,
    cantidad,
    operacion,
    codigo_http=200
):

    if filtros.get("errores"):

        accion = (
            EventoAuditoria.Accion.CONSULTA_FILTROS
        )

        resultado = (
            EventoAuditoria.Resultado.FALLIDO
        )

        descripcion = (
            "Consulta administrativa con filtros incorrectos"
        )

    elif (

        existen_filtros(filtros)

        or operacion == "CONSULTA_RESTRINGIDA_ADMIN"

    ):

        accion = (
            EventoAuditoria.Accion.CONSULTA_FILTROS
        )

        resultado = (
            EventoAuditoria.Resultado.EXITOSO
        )

        descripcion = (
            "Consulta filtrada de denuncias administrativas"
        )

    else:

        accion = (
            EventoAuditoria.Accion.ACCESO_DASHBOARD
        )

        resultado = (
            EventoAuditoria.Resultado.EXITOSO
        )

        descripcion = (
            "Acceso al dashboard de denuncias administrativas"
        )

    detalles = {

        "dashboard": CODIGO_DASHBOARD,

        "operacion": operacion,

        "cantidad_registros": cantidad,

    }

    gestion = filtros.get("gestion")

    if isinstance(gestion, int):

        detalles["gestion"] = gestion

    registrar_evento(

        accion=accion,

        resultado=resultado,

        request=request,

        modulo=MODULO,

        recurso=CODIGO_DASHBOARD,

        descripcion=descripcion,

        detalles=detalles,

        cantidad_registros=cantidad,

        codigo_http=codigo_http,

        obligatorio=True,

    )


# ==========================================
# CONTEXTO COMUN
# ==========================================

def obtener_perfil_autorizado(request):

    try:

        return obtener_perfil_acceso(
            request.user
        )

    except PermissionDenied:

        registrar_evento(

            accion=EventoAuditoria.Accion.ACCESO_DENEGADO,

            resultado=EventoAuditoria.Resultado.DENEGADO,

            request=request,

            modulo=MODULO,

            recurso=CODIGO_DASHBOARD,

            descripcion=(
                "Acceso denegado por configuracion "
                "de alcance de denuncias."
            ),

            detalles={

                "dashboard": CODIGO_DASHBOARD,

                "operacion": "VALIDACION_ALCANCE",

            },

            codigo_http=403,

        )

        raise


def obtener_contexto_base(request, datos=None):

    perfil = obtener_perfil_autorizado(
        request
    )

    if datos is None:

        datos = request.GET

    filtros = obtener_filtros(
        datos
    )

    filtros["_perfil"] = perfil

    catalogos = obtener_catalogos(
        filtros
    )

    return {

        "titulo": TITULO_DASHBOARD,

        "codigo_dashboard": CODIGO_DASHBOARD,

        "alcance_nacional": perfil.acceso_nacional,

        "cantidad_entidades_autorizadas": len(
            perfil.entidades
        ),

        "puede_ver_detalle": perfil.puede_ver_detalle,

        "puede_ver_participantes": perfil.puede_ver_participantes,

        "puede_ver_documentos": perfil.puede_ver_documentos,

        "puede_ver_contactos": perfil.puede_ver_contactos,

        "puede_ver_responsables": perfil.puede_ver_responsables,

        "filtros": filtros,

        "catalogos": catalogos,

        "hay_filtros": existen_filtros(filtros),

        "errores": filtros.get("errores", []),

        "querystring": construir_querystring(
            filtros
        ),

        # La exportacion se habilitara posteriormente.

        "puede_exportar": False,

    }


# ==========================================
# DASHBOARD PRINCIPAL
# ==========================================

@never_cache
@dashboard_requerido(CODIGO_DASHBOARD)
@require_GET
def inicio(request):

    contexto = obtener_contexto_base(request)

    filtros = contexto["filtros"]

    indicadores = obtener_indicadores(
        filtros
    )

    figuras = generar_graficos(
        filtros
    )

    graficos = serializar_graficos(
        figuras
    )

    contexto.update({

        "indicadores": indicadores,

        "graficos": graficos,

        "pestana_activa": "inicio",

        "total_registros":
            indicadores["total_denuncias"],

    })

    codigo_http = (

        400 if filtros["errores"] else 200

    )

    respuesta = render(

        request,

        "dashboards/denuncias_admin/inicio.html",

        contexto,

        status=codigo_http,

    )

    registrar_consulta(

        request=request,

        filtros=filtros,

        cantidad=indicadores["total_denuncias"],

        operacion="RESUMEN_DENUNCIAS_ADMIN",

        codigo_http=respuesta.status_code,

    )

    return respuesta


# ==========================================
# LISTADO Y CONSULTA DE DENUNCIAS
# ==========================================

@never_cache
@dashboard_requerido(CODIGO_DASHBOARD)
@csrf_protect
@require_http_methods(["GET", "POST"])
def consulta(request):

    # ======================================
    # OBTENER DATOS DE CONSULTA
    # ======================================

    datos = (

        request.POST

        if request.method == "POST"

        else request.GET

    )

    contexto = obtener_contexto_base(

        request,

        datos=datos

    )

    filtros = contexto["filtros"]

    perfil = filtros["_perfil"]


    # ======================================
    # VALIDAR BUSQUEDA RESTRINGIDA
    # ======================================

    try:

        busqueda = obtener_busqueda_restringida(

            datos if request.method == "POST" else {},

            perfil

        )

    except PermissionDenied:

        registrar_evento(

            accion=EventoAuditoria.Accion.ACCESO_DENEGADO,

            resultado=EventoAuditoria.Resultado.DENEGADO,

            request=request,

            modulo=MODULO,

            recurso=CODIGO_DASHBOARD,

            descripcion=(

                "Intento de consulta de informacion "

                "restringida sin permiso."

            ),

            detalles={

                "dashboard": CODIGO_DASHBOARD,

                "operacion": "CONSULTA_RESTRINGIDA_DENEGADA",

            },

            codigo_http=403,

            obligatorio=True,

        )

        raise


    # RECHAZAR BUSQUEDAS PRIVADAS MEDIANTE GET

    if request.method == "GET" and (

        request.GET.get("participante")

        or request.GET.get("denominacion")

    ):

        busqueda["errores"].append(

            "Las busquedas restringidas deben realizarse "

            "desde el formulario autorizado."

        )


    filtros["errores"].extend(

        busqueda["errores"]

    )

    errores = filtros["errores"]


    # ======================================
    # VERIFICAR FILTROS
    # ======================================

    hay_busqueda_restringida = bool(

        busqueda["denominacion"]

        or busqueda["participante"]

    )

    hay_filtros = (

        existen_filtros(filtros)

        or hay_busqueda_restringida

    )


    # ======================================
    # PAGINACION
    # ======================================

    try:

        pagina = max(

            1,

            int(datos.get("pagina", 1))

        )

    except (ValueError, TypeError):

        pagina = 1


    registros = []

    total_registros = 0

    total_paginas = 0

    registro_desde = 0

    registro_hasta = 0

    pagina_anterior = None

    pagina_siguiente = None

    paginas_visibles = []


    # ======================================
    # EJECUTAR CONSULTA AUTORIZADA
    # ======================================

    if hay_filtros and not errores:

        registros, total_registros, pagina = (

            obtener_listado_restringido(

                filtros=filtros,

                busqueda=busqueda,

                pagina=pagina,

            )

        )

        total_paginas = ceil(

            total_registros / REGISTROS_POR_PAGINA

        )


        if total_registros and registros:

            registro_desde = (

                (pagina - 1)

                * REGISTROS_POR_PAGINA

            ) + 1

            registro_hasta = min(

                registro_desde + len(registros) - 1,

                total_registros

            )


            if pagina > 1:

                pagina_anterior = pagina - 1


            if pagina < total_paginas:

                pagina_siguiente = pagina + 1


            paginas_visibles = list(

                range(

                    max(1, pagina - 2),

                    min(

                        total_paginas,

                        pagina + 2

                    ) + 1

                )

            )

        else:

            pagina = 1

    else:

        pagina = 1


    # ======================================
    # CONTEXTO DE LA PLANTILLA
    # ======================================

    contexto.update({

        "pestana_activa": "consulta",

        "registros": registros,

        "pagina": pagina,

        "total_paginas": total_paginas,

        "total_registros": total_registros,

        "registro_desde": registro_desde,

        "registro_hasta": registro_hasta,

        "pagina_anterior": pagina_anterior,

        "pagina_siguiente": pagina_siguiente,

        "paginas_visibles": paginas_visibles,

        "hay_filtros": hay_filtros,

        "busqueda_privada": busqueda,

        "errores": errores,

        "querystring": (

            construir_querystring(filtros)

            if not errores

            else ""

        ),

        "sin_resultados": (

            hay_filtros

            and not errores

            and total_registros == 0

        ),

    })


    codigo_http = 400 if errores else 200


    respuesta = render(

        request,

        "dashboards/denuncias_admin/consulta.html",

        contexto,

        status=codigo_http,

    )


    # ======================================
    # REGISTRAR AUDITORIA
    # ======================================

    registrar_consulta(

        request=request,

        filtros=filtros,

        cantidad=len(registros),

        operacion=(

            "CONSULTA_RESTRINGIDA_ADMIN"

            if hay_busqueda_restringida

            else "CONSULTA_DENUNCIAS_ADMIN"

        ),

        codigo_http=respuesta.status_code,

    )

    return respuesta


# ==========================================
# AUTOCOMPLETAR ENTIDADES
# ==========================================

@never_cache
@dashboard_requerido(CODIGO_DASHBOARD)
@require_GET
def autocompletar_entidades(request):

    obtener_perfil_autorizado(
        request
    )

    termino = request.GET.get(

        "q",

        ""

    ).strip()[:200]

    if len(termino) < 2:

        return JsonResponse({

            "resultados": [],

            "total": 0,

        })

    entidades = buscar_entidades(

        termino,

        limite=20

    )

    resultados = []

    for entidad in entidades:

        resultados.append({

            "id": str(entidad["id"]),

            "codigo": entidad["codigo"],

            "nombre": entidad["nombre"],

            "sigla": entidad["sigla"],

            "tipo": entidad["tipo_entidad"],

        })

    return JsonResponse(

        {

            "resultados": resultados,

            "total": len(resultados),

        },

        json_dumps_params={

            "ensure_ascii": False

        }

    )


# ==========================================
# MUNICIPIOS POR DEPARTAMENTO
# ==========================================

@never_cache
@dashboard_requerido(CODIGO_DASHBOARD)
@require_GET
def catalogo_municipios(request):

    obtener_perfil_autorizado(
        request
    )

    departamento = request.GET.get(

        "departamento",

        ""

    ).strip()

    if not departamento:

        return JsonResponse({

            "resultados": [],

            "total": 0,

        })

    try:

        municipios = obtener_municipios(

            departamento

        )

    except (ValueError, TypeError):

        return JsonResponse(

            {

                "resultados": [],

                "mensaje": "Departamento incorrecto.",

            },

            status=400

        )

    resultados = [

        {

            "id": str(municipio["id"]),

            "nombre": municipio["nombre"],

        }

        for municipio in municipios

    ]

    return JsonResponse(

        {

            "resultados": resultados,

            "total": len(resultados),

        },

        json_dumps_params={

            "ensure_ascii": False

        }

    )

# ==========================================
# AUTOCOMPLETAR PARTICIPANTES
# ==========================================

@never_cache
@dashboard_requerido(CODIGO_DASHBOARD)
@csrf_protect
@require_http_methods(["POST"])
def autocompletar_participantes(request):

    from .consultas_restringidas import (

        buscar_participantes

    )


    perfil = obtener_perfil_autorizado(

        request

    )


    # ======================================
    # VERIFICAR PERMISOS
    # ======================================

    if not (

        perfil.puede_ver_detalle

        and perfil.puede_ver_participantes

    ):

        registrar_evento(

            accion=EventoAuditoria.Accion.ACCESO_DENEGADO,

            resultado=EventoAuditoria.Resultado.DENEGADO,

            request=request,

            modulo=MODULO,

            recurso=CODIGO_DASHBOARD,

            descripcion=(

                "Autocompletado de participantes "

                "sin permiso autorizado."

            ),

            detalles={

                "dashboard": CODIGO_DASHBOARD,

                "operacion": "AUTOCOMPLETAR_PARTICIPANTES",

            },

            codigo_http=403,

            obligatorio=True,

        )


        return JsonResponse(

            {

                "resultados": [],

                "mensaje": "Acceso no autorizado.",

            },

            status=403

        )


    # ======================================
    # OBTENER TEXTO DE BUSQUEDA
    # ======================================

    termino = request.POST.get(

        "q",

        ""

    ).strip()[:200]


    if len(termino) < 3:

        return JsonResponse({

            "resultados": [],

            "total": 0,

        })


    # ======================================
    # CONSERVAR FILTROS ACTUALES
    # ======================================

    filtros = obtener_filtros(

        request.POST

    )

    filtros["_perfil"] = perfil


    if filtros.get("errores"):

        return JsonResponse(

            {

                "resultados": [],

                "total": 0,

                "mensaje": "Filtros incorrectos.",

            },

            status=400

        )


    # ======================================
    # CONSULTAR PARTICIPANTES
    # ======================================

    resultados = buscar_participantes(

        termino=termino,

        filtros=filtros,

        limite=15,

    )


    # ======================================
    # REGISTRAR AUDITORIA
    # ======================================

    registrar_evento(

        accion=EventoAuditoria.Accion.CONSULTA_FILTROS,

        resultado=EventoAuditoria.Resultado.EXITOSO,

        request=request,

        modulo=MODULO,

        recurso=CODIGO_DASHBOARD,

        descripcion=(

            "Busqueda de sugerencias de participantes."

        ),

        detalles={

            "dashboard": CODIGO_DASHBOARD,

            "operacion": "AUTOCOMPLETAR_PARTICIPANTES",

            "cantidad_registros": len(resultados),

        },

        cantidad_registros=len(resultados),

        codigo_http=200,

        obligatorio=True,

    )


    return JsonResponse(

        {

            "resultados": resultados,

            "total": len(resultados),

        },

        json_dumps_params={

            "ensure_ascii": False,

        }

    )
# ==========================================
# DETALLE INDIVIDUAL DE DENUNCIA
# ==========================================

@never_cache
@dashboard_requerido(CODIGO_DASHBOARD)
@csrf_protect
@require_http_methods(["POST"])
def detalle_denuncia(request, denuncia_id):

    from django.http import Http404

    from .consultas_restringidas import (

        obtener_ficha_denuncia

    )


    perfil = obtener_perfil_autorizado(

        request

    )


    try:

        ficha = obtener_ficha_denuncia(

            denuncia_id,

            perfil

        )

    except PermissionDenied:

        registrar_evento(

            accion=EventoAuditoria.Accion.ACCESO_DENEGADO,

            resultado=EventoAuditoria.Resultado.DENEGADO,

            request=request,

            modulo=MODULO,

            recurso=CODIGO_DASHBOARD,

            descripcion=(

                f"Acceso denegado a detalle | {denuncia_id}"

            ),

            detalles={

                "dashboard": CODIGO_DASHBOARD,

                "operacion": "DETALLE_DENUNCIA_DENEGADO",

            },

            codigo_http=403,

            obligatorio=True,

        )

        raise


    if ficha is None:

        registrar_evento(

            accion=EventoAuditoria.Accion.ACCESO_DENEGADO,

            resultado=EventoAuditoria.Resultado.DENEGADO,

            request=request,

            modulo=MODULO,

            recurso=CODIGO_DASHBOARD,

            descripcion=(

                f"Detalle no disponible | {denuncia_id}"

            ),

            detalles={

                "dashboard": CODIGO_DASHBOARD,

                "operacion": "DETALLE_NO_DISPONIBLE",

            },

            codigo_http=404,

            obligatorio=True,

        )

        raise Http404(

            "Denuncia no disponible."

        )


    contexto = {

        "ficha": ficha,

        "puede_ver_participantes":

            perfil.puede_ver_participantes,

        "puede_ver_documentos":

            perfil.puede_ver_documentos,

        "puede_ver_contactos":

            perfil.puede_ver_contactos,

        "puede_ver_responsables":

            perfil.puede_ver_responsables,

    }


    respuesta = render(

        request,

        "dashboards/denuncias_admin/detalle_modal.html",

        contexto

    )


    respuesta["X-Detalle-Denuncia"] = "1"


    registrar_evento(

        accion=EventoAuditoria.Accion.CONSULTA_FILTROS,

        resultado=EventoAuditoria.Resultado.EXITOSO,

        request=request,

        modulo=MODULO,

        recurso=CODIGO_DASHBOARD,

        descripcion=(

            f"Consulta de ficha detallada | {denuncia_id}"

        ),

        detalles={

            "dashboard": CODIGO_DASHBOARD,

            "operacion": "DETALLE_DENUNCIA_ADMIN",

            "cantidad_registros": 1,

        },

        cantidad_registros=1,

        codigo_http=200,

        obligatorio=True,

    )


    return respuesta