
from math import ceil
from urllib.parse import urlencode
from uuid import UUID
from .estado_sincronizacion import obtener_estado_sincronizacion

from django.http import JsonResponse, HttpResponse
from django.shortcuts import render, redirect

from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET, require_http_methods

from dashboards.decorators import dashboard_requerido

from dashboards.permisos import (
    es_administrador,
    obtener_dashboards_autorizados,
    puede_ver_contactos_dashboard,
    puede_exportar_dashboard,
)

from auditoria.models import EventoAuditoria

from auditoria.servicios import (
    registrar_evento,
    ErrorAuditoriaObligatoria,
)

from .consultas import (
    obtener_indicadores,
    obtener_estadisticas_departamentales,
    obtener_niveles_organizacion,
    obtener_estadisticas_organizacion,
    obtener_funcionarios,
    obtener_roles,
    obtener_entidad_seleccionada,
    buscar_entidades,
    buscar_sugerencias,
)


# ==========================================
# CONFIGURACION
# ==========================================

REGISTROS_POR_PAGINA = 25

CONFIGURACION = {
    "publicos": {
        "codigo": "funcionarios-publicos",
        "titulo": "Funcionarios públicos",
        "descripcion": "Consulta de funcionarios por entidad pública.",
    },
    "financieros": {
        "codigo": "funcionarios-financieros",
        "titulo": "Funcionarios financieros",
        "descripcion": "Consulta de usuarios de entidades financieras.",
    },
}


# ==========================================
# FUNCIONES AUXILIARES
# ==========================================

def normalizar_texto(valor, longitud=200):

    return str(valor or "").strip()[:longitud]


def convertir_entidad_id(valor):

    try:
        return str(UUID(str(valor)))

    except (ValueError, TypeError, AttributeError):
        return None


def clave_sesion_usuario(tipo):

    return f"funcionarios_usuario_{tipo}"


def obtener_roles_disponibles(tipo):

    resultado = obtener_roles(tipo)

    roles = []

    for registro in resultado:

        if isinstance(registro, dict):

            nombre = (
                registro.get("rol")
                or registro.get("nombre")
                or registro.get("nombre_rol")
                or registro.get("valor")
            )

        else:
            nombre = registro

        nombre = normalizar_texto(nombre)

        if nombre:
            roles.append(nombre)

    return sorted(set(roles), key=str.casefold)


# ==========================================
# OBTENER FILTROS
# ==========================================

def obtener_filtros(request, tipo):

    origen = (
        request.POST
        if request.method == "POST"
        else request.GET
    )

    filtros = {

        "entidad_id": convertir_entidad_id(
            origen.get("entidad_id")
        ),

        "codigo_entidad": normalizar_texto(
            origen.get("codigo_entidad"), 50
        ),

        "busqueda": normalizar_texto(
            origen.get("busqueda")
        ),

        "usuario": normalizar_texto(
            request.session.get(
                clave_sesion_usuario(tipo), ""
            )
        ),

        "cargo": normalizar_texto(
            origen.get("cargo")
        ),

        "estado": normalizar_texto(
            origen.get("estado"), 50
        ).upper(),

                "rol": normalizar_texto(
            origen.get("rol")
        ),

        "departamento": (
            normalizar_texto(
                origen.get("departamento"), 100
            ).upper()
            if tipo in ("publicos", "financieros")
            else ""
        ),

        "nivel_organizacion": (
            normalizar_texto(
                origen.get("nivel_organizacion"), 100
            ).upper()
            if tipo == "publicos"
            else ""
        ),

    }

    

    if filtros["estado"] not in (
        "ACTIVO",
        "INACTIVO",
    ):
        filtros["estado"] = ""

    return filtros


# ==========================================
# GENERAR PARAMETROS DE PAGINACION
# ==========================================

def generar_querystring(filtros):

    parametros = {}

    for campo, valor in filtros.items():

        if campo != "usuario" and valor:
            parametros[campo] = valor

    if any(filtros.values()):
        parametros["consulta"] = "1"

    return urlencode(parametros)


def obtener_pagina(request):

    try:

        pagina = int(
            request.GET.get("pagina", 1)
        )

        return max(1, pagina)

    except (ValueError, TypeError):

        return 1


# ==========================================
# PERMISOS DE DASHBOARDS
# ==========================================

def obtener_accesos(request):

    dashboards = obtener_dashboards_autorizados(
        request.user
    )

    codigos = set(
        dashboards.values_list("codigo", flat=True)
    )

    return {

        "acceso_publicos": (
            "funcionarios-publicos" in codigos
        ),

        "acceso_financieros": (
            "funcionarios-financieros" in codigos
        ),

    }


# ==========================================
# DASHBOARD PRINCIPAL
# ==========================================

def mostrar_dashboard(request, tipo):

    configuracion = CONFIGURACION[tipo]

    clave_usuario = clave_sesion_usuario(tipo)

    # ======================================
    # PROCESAMIENTO DE FILTROS
    # ======================================

    if request.method == "POST":

        if request.POST.get("limpiar"):

            request.session.pop(
                clave_usuario,
                None
            )

            return redirect(request.path)

        usuario = normalizar_texto(
            request.POST.get("usuario")
        )

        if usuario:

            request.session[clave_usuario] = usuario

        else:

            request.session.pop(
                clave_usuario,
                None
            )

        filtros = obtener_filtros(
            request,
            tipo
        )

        querystring = generar_querystring(
            filtros
        )

        # Al modificar los filtros siempre
        # se regresa a la primera página.

        destino = request.path

        if querystring:
            destino += "?" + querystring

        return redirect(destino)

    # ======================================
    # INGRESO INICIAL AL DASHBOARD
    # ======================================

    if request.GET.get("consulta") != "1":

        request.session.pop(
            clave_usuario,
            None
        )

    filtros = obtener_filtros(
        request,
        tipo
    )

    roles_disponibles = obtener_roles_disponibles(
        tipo
    )

    if filtros["rol"] not in roles_disponibles:
        filtros["rol"] = ""

    # ======================================
    # ENTIDAD SELECCIONADA
    # ======================================

    entidad_seleccionada = None

    if filtros["entidad_id"]:

        entidad_seleccionada = obtener_entidad_seleccionada(
            entidad_id=filtros["entidad_id"],
            tipo=tipo
        )

        if isinstance(entidad_seleccionada, list):

            entidad_seleccionada = (
                entidad_seleccionada[0]
                if entidad_seleccionada
                else None
            )

        if not entidad_seleccionada:

            filtros["entidad_id"] = None

    # ======================================
    # VERIFICAR EXISTENCIA DE FILTROS
    # ======================================

    hay_filtros = any(
        bool(valor)
        for valor in filtros.values()
    )

    # ======================================
    # INDICADORES
    # ======================================

    indicadores = obtener_indicadores(
        tipo,
        **filtros
    )

    dashboard_contactos = obtener_dashboards_autorizados(
        request.user
    ).filter(
        codigo=configuracion["codigo"]
    ).first()

    puede_ver_contactos = puede_ver_contactos_dashboard(
        request.user,
        dashboard_contactos
    )

    # ======================================
    # VALORES INICIALES
    # NO SE CONSULTA EL LISTADO COMPLETO
    # ======================================

    funcionarios = []

    pagina = 1

    total_paginas = 1

    total_registros = 0

    paginas = []

    pagina_anterior = None

    pagina_siguiente = None

    registro_desde = 0

    registro_hasta = 0

    # ======================================
    # CONSULTAR SOLO CUANDO EXISTEN FILTROS
    # ======================================

    if hay_filtros:

        total_registros = int(
            indicadores.get(
                "total_funcionarios",
                0
            ) or 0
        )

        total_paginas = max(
            1,
            ceil(
                total_registros
                / REGISTROS_POR_PAGINA
            )
        )

        pagina = min(
            obtener_pagina(request),
            total_paginas
        )

        if total_registros > 0:

            funcionarios = obtener_funcionarios(
                tipo=tipo,
                pagina=pagina,
                limite=REGISTROS_POR_PAGINA,
                incluir_contactos=puede_ver_contactos,
                **filtros
            )

            registro_desde = (
                (pagina - 1)
                * REGISTROS_POR_PAGINA
            ) + 1

            registro_hasta = min(
                pagina * REGISTROS_POR_PAGINA,
                total_registros
            )

        paginas = range(
            max(1, pagina - 3),
            min(total_paginas, pagina + 3) + 1
        )

        if pagina > 1:
            pagina_anterior = pagina - 1

        if pagina < total_paginas:
            pagina_siguiente = pagina + 1

    # ======================================
    # CONTEXTO DE LA PLANTILLA
    # ======================================

    from .consultas import obtener_departamentos

    departamentos = obtener_departamentos(tipo)

    estadisticas_departamentales = (
        obtener_estadisticas_departamentales(
            tipo=tipo,
            **filtros
        )
        if tipo in ("publicos", "financieros")
        else {}
    )

    niveles_organizacion = obtener_niveles_organizacion(tipo)

    estadisticas_organizacion = (
        obtener_estadisticas_organizacion(
            tipo=tipo,
            **filtros
        )
        if tipo == "publicos"
        else {}
    )

    contexto = {
        "niveles_organizacion": niveles_organizacion,
        "estadisticas_organizacion": estadisticas_organizacion,
        "estadisticas_departamentales": estadisticas_departamentales,

        "departamentos": departamentos,

        "tipo": tipo,

        "titulo": configuracion["titulo"],

        "descripcion": configuracion["descripcion"],

        "filtros": filtros,

        "hay_filtros": hay_filtros,

        "indicadores": indicadores,

        "funcionarios": funcionarios,

        "roles": roles_disponibles,

        "estados": [
            "ACTIVO",
            "INACTIVO",
        ],

        "entidad_seleccionada": entidad_seleccionada,

        "puede_ver_contactos": puede_ver_contactos,

        "pagina": pagina,

        "paginas": paginas,

        "total_paginas": total_paginas,

        "total_registros": total_registros,

        "pagina_anterior": pagina_anterior,

        "pagina_siguiente": pagina_siguiente,

        "registro_desde": registro_desde,

        "registro_hasta": registro_hasta,

        "querystring": generar_querystring(
            filtros
        ),

    }

    contexto.update(
        obtener_accesos(request)
    )
    contexto["estado_sincronizacion"] = (
        obtener_estado_sincronizacion(tipo)
    )

    dashboard = obtener_dashboards_autorizados(
        request.user
    ).filter(
        codigo=configuracion["codigo"]
    ).first()

    contexto["puede_exportar"] = (
        dashboard is not None
        and puede_exportar_dashboard(
            request.user,
            dashboard
        )
    )
    

    # ======================================
    # AUDITORIA
    # ======================================

    if hay_filtros:

        accion = EventoAuditoria.Accion.CONSULTA_FILTROS

        descripcion = "Consulta de funcionarios"

        if filtros["usuario"]:

            operacion = (
                "CONSULTA_CONTACTOS_POR_USUARIO"
                if puede_ver_contactos
                else "CONSULTA_POR_USUARIO"
            )

        else:

            operacion = (
                "CONSULTA_FUNCIONARIOS_CONTACTOS"
                if puede_ver_contactos
                else "CONSULTA_FUNCIONARIOS"
            )

    else:

        accion = EventoAuditoria.Accion.ACCESO_DASHBOARD

        descripcion = "Acceso inicial al dashboard"

        operacion = "ACCESO_INICIAL_FUNCIONARIOS"

    try:

        registrar_evento(

            accion=accion,

            resultado=EventoAuditoria.Resultado.EXITOSO,

            request=request,

            modulo="dashboards",

            recurso=configuracion["codigo"],

            descripcion=descripcion,

            detalles={

                "dashboard": configuracion["codigo"],

                "tipo": tipo,

                "entidad_id": filtros["entidad_id"],

                "estado": filtros["estado"],

                "operacion": operacion,

                "cantidad_registros": len(funcionarios),

            },

            cantidad_registros=len(funcionarios),

            codigo_http=200,

            obligatorio=True,

        )

    except ErrorAuditoriaObligatoria:

        return HttpResponse(
            "No fue posible registrar la auditoría de la consulta.",
            status=503
        )

    return render(

        request,

        "dashboards/funcionarios/inicio.html",

        contexto

    )


# ==========================================
# FUNCIONARIOS PUBLICOS
# ==========================================

@never_cache
@sensitive_post_parameters("usuario")
@require_http_methods(["GET", "POST"])
@csrf_protect
@dashboard_requerido("funcionarios-publicos")
def funcionarios_publicos(request):

    return mostrar_dashboard(
        request,
        "publicos"
    )


# ==========================================
# FUNCIONARIOS FINANCIEROS
# ==========================================

@never_cache
@sensitive_post_parameters("usuario")
@require_http_methods(["GET", "POST"])
@csrf_protect
@dashboard_requerido("funcionarios-financieros")
def funcionarios_financieros(request):

    return mostrar_dashboard(
        request,
        "financieros"
    )


# ==========================================
# AUTOCOMPLETADO GENERAL
# ==========================================

def autocompletar(request, tipo):

    campo = normalizar_texto(
        request.GET.get("campo"),
        30
    )

    termino = normalizar_texto(
        request.GET.get("q")
    )

    campos_permitidos = {

        "entidad": 2,

        "codigo": 1,

        "nombre": 3,

        "cargo": 3,

    }

    if campo not in campos_permitidos:

        return JsonResponse({
            "resultados": [],
            "total": 0,
        })

    if len(termino) < campos_permitidos[campo]:

        return JsonResponse({
            "resultados": [],
            "total": 0,
        })

    # ======================================
    # AUTOCOMPLETAR ENTIDAD O CODIGO
    # ======================================

    if campo in ("entidad", "codigo"):

        filtros_autocompletar = obtener_filtros(request, tipo)

        registros = buscar_entidades(

            termino=termino,

            tipo=tipo,

            limite=20,

            campo=campo,

            departamento=filtros_autocompletar["departamento"],
            nivel_organizacion=filtros_autocompletar["nivel_organizacion"],

        )

        resultados = []

        for registro in registros:

            resultados.append({

                "id": str(
                    registro.get("id_entidad")
                    or registro.get("id")
                    or ""
                ),

                "codigo": registro.get(
                    "codigo_entidad"
                ) or registro.get(
                    "codigo"
                ) or "",

                "nombre": registro.get(
                    "nombre_entidad"
                ) or registro.get(
                    "nombre"
                ) or "",

            })

    # ======================================
    # AUTOCOMPLETAR NOMBRE Y CARGO
    # ======================================

    else:

        filtros = obtener_filtros(
            request,
            tipo
        )

        if campo == "nombre":
            filtros["busqueda"] = ""

        elif campo == "cargo":
            filtros["cargo"] = ""

        registros = buscar_sugerencias(

            termino=termino,

            campo=campo,

            tipo=tipo,

            limite=15,

            **filtros

        )

        resultados = []

        for registro in registros:

            if isinstance(registro, dict):

                valor = (
                    registro.get("valor")
                    or registro.get("nombre_completo")
                    or registro.get("cargo")
                    or ""
                )

            else:

                valor = str(registro)

            if valor:

                resultados.append({
                    "valor": valor
                })

    return JsonResponse({

        "resultados": resultados,

        "total": len(resultados),

    }, json_dumps_params={
        "ensure_ascii": False
    })


# ==========================================
# AUTOCOMPLETADO PUBLICOS
# ==========================================

@never_cache
@require_GET
@dashboard_requerido("funcionarios-publicos")
def autocompletar_publicos(request):

    return autocompletar(
        request,
        "publicos"
    )


# ==========================================
# AUTOCOMPLETADO FINANCIEROS
# ==========================================

@never_cache
@require_GET
@dashboard_requerido("funcionarios-financieros")
def autocompletar_financieros(request):

    return autocompletar(
        request,
        "financieros"
    )
