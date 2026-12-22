import json

from urllib.parse import urlencode

from django.core.paginator import Paginator
from django.shortcuts import render, get_object_or_404
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from auditoria.models import EventoAuditoria
from auditoria.servicios import registrar_evento

from .models import AlertaSeguridad

from .decorators import monitoreo_requerido

from .consultas import (
    obtener_filtros,
    consultar_alertas,
    obtener_catalogos,
    obtener_estado_reglas,
    obtener_estado_motor,
    consultar_evidencias,
    consultar_actuaciones,
    consultar_notificaciones,
)

from .indicadores import calcular_indicadores

from .graficos import (
    generar_graficos_monitoreo,
    serializar_graficos_monitoreo,
)


# ==========================================
# CONFIGURACION DEL PANEL
# ==========================================

REGISTROS_POR_PAGINA = 50

EVIDENCIAS_POR_PAGINA = 25

ACTUACIONES_POR_PAGINA = 25

NOTIFICACIONES_POR_PAGINA = 25


CAMPOS_FILTROS = (
    'fecha_desde',
    'fecha_hasta',
    'criticidad',
    'estado',
    'regla',
    'usuario',
    'direccion_ip',
    'responsable',
    'codigo',
)


# ==========================================
# CONSERVAR FILTROS EN LA URL
# ==========================================

def construir_consulta_url(filtros):

    if filtros.get('errores'):

        return ''

    parametros = {}

    for campo in CAMPOS_FILTROS:

        valor = filtros.get(campo)

        if campo in (
            'fecha_desde',
            'fecha_hasta',
        ):

            parametros[campo] = (
                valor.isoformat()
                if valor is not None
                else ''
            )

            continue

        if valor is None or valor == '':

            continue

        parametros[campo] = str(valor)

    return urlencode(parametros)


# ==========================================
# CONSERVAR PAGINACION DEL DETALLE
# ==========================================

def construir_paginacion_detalle(
    pagina_evidencias,
    pagina_actuaciones,
    pagina_notificaciones,
):

    return {

        'evidencias': urlencode({
            'pagina_actuaciones': (
                pagina_actuaciones.number
            ),
            'pagina_notificaciones': (
                pagina_notificaciones.number
            ),
        }),

        'actuaciones': urlencode({
            'pagina_evidencias': (
                pagina_evidencias.number
            ),
            'pagina_notificaciones': (
                pagina_notificaciones.number
            ),
        }),

        'notificaciones': urlencode({
            'pagina_evidencias': (
                pagina_evidencias.number
            ),
            'pagina_actuaciones': (
                pagina_actuaciones.number
            ),
        }),

    }


# ==========================================
# PANEL PRINCIPAL DE MONITOREO
# ==========================================

@never_cache
@monitoreo_requerido
@require_GET
def inicio(request):

    # --------------------------------------
    # VALIDACION DE FILTROS
    # --------------------------------------

    filtros = obtener_filtros(
        request.GET
    )

    queryset = consultar_alertas(
        filtros
    )

    # --------------------------------------
    # INDICADORES ESTADISTICOS
    # --------------------------------------

    indicadores = calcular_indicadores(
        queryset
    )

    # --------------------------------------
    # GRAFICOS ESTADISTICOS
    # --------------------------------------

    figuras = generar_graficos_monitoreo(
        queryset
    )

    graficos = serializar_graficos_monitoreo(
        figuras
    )

    # --------------------------------------
    # CATALOGOS DE FILTROS
    # --------------------------------------

    catalogos = obtener_catalogos()

    # --------------------------------------
    # ESTADO GLOBAL DE REGLAS Y MOTOR
    # --------------------------------------

    estado_reglas = obtener_estado_reglas()

    estado_motor = obtener_estado_motor()

    # --------------------------------------
    # PAGINACION DE ALERTAS
    # --------------------------------------

    paginador = Paginator(

        queryset,

        REGISTROS_POR_PAGINA,

    )

    pagina = paginador.get_page(

        request.GET.get(
            'pagina',
            1
        )

    )

    total_registros = paginador.count

    consulta_url = construir_consulta_url(
        filtros
    )

    # --------------------------------------
    # CONTEXTO DEL PANEL
    # --------------------------------------

    contexto = {

        'filtros': filtros,

        'indicadores': indicadores,

        'graficos': graficos,

        'catalogos': catalogos,

        'estado_reglas': estado_reglas,

        'estado_motor': estado_motor,

        'pagina': pagina,

        'registros': pagina.object_list,

        'total_registros': total_registros,

        'consulta_url': consulta_url,

        'sin_resultados': (
            total_registros == 0
        ),

    }

    respuesta = render(

        request,

        'monitoreo/inicio.html',

        contexto,

    )

    # --------------------------------------
    # AUDITORIA DEL ACCESO AL PANEL
    # --------------------------------------

    if not filtros['errores']:

        tiene_filtros = any(

            campo in request.GET

            for campo in CAMPOS_FILTROS

        )

        accion = (

            EventoAuditoria.Accion.CONSULTA_FILTROS

            if tiene_filtros

            else EventoAuditoria.Accion.ACCESO_DASHBOARD

        )

        registrar_evento(

            accion=accion,

            resultado=(
                EventoAuditoria.Resultado.EXITOSO
            ),

            request=request,

            modulo='monitoreo',

            recurso='panel_monitoreo',

            descripcion=(
                'Consulta del panel centralizado '
                'de monitoreo de seguridad.'
            ),

            detalles={

                'dashboard': 'panel-monitoreo',

                'cantidad_registros': (
                    total_registros
                ),

            },

            cantidad_registros=total_registros,

            codigo_http=respuesta.status_code,

        )

    return respuesta


# ==========================================
# DETALLE INDIVIDUAL DE ALERTA
# ==========================================

@never_cache
@monitoreo_requerido
@require_GET
def detalle(request, codigo):

    # --------------------------------------
    # RECUPERAR ALERTA
    # --------------------------------------

    alerta = get_object_or_404(

        AlertaSeguridad.objects.select_related(

            'regla',

            'usuario_afectado',

            'responsable',

        ),

        codigo=codigo,

    )

    # --------------------------------------
    # CONSULTAR EVIDENCIAS
    # --------------------------------------

    evidencias = consultar_evidencias(
        alerta
    )

    paginador_evidencias = Paginator(

        evidencias,

        EVIDENCIAS_POR_PAGINA,

    )

    pagina_evidencias = (
        paginador_evidencias.get_page(

            request.GET.get(
                'pagina_evidencias',
                1
            )

        )
    )

    # --------------------------------------
    # CONSULTAR ACTUACIONES
    # --------------------------------------

    actuaciones = consultar_actuaciones(
        alerta
    )

    paginador_actuaciones = Paginator(

        actuaciones,

        ACTUACIONES_POR_PAGINA,

    )

    pagina_actuaciones = (
        paginador_actuaciones.get_page(

            request.GET.get(
                'pagina_actuaciones',
                1
            )

        )
    )

    # --------------------------------------
    # CONSULTAR NOTIFICACIONES
    # --------------------------------------

    notificaciones = consultar_notificaciones(
        alerta
    )

    paginador_notificaciones = Paginator(

        notificaciones,

        NOTIFICACIONES_POR_PAGINA,

    )

    pagina_notificaciones = (
        paginador_notificaciones.get_page(

            request.GET.get(
                'pagina_notificaciones',
                1
            )

        )
    )

    # --------------------------------------
    # CONSERVAR PAGINACIONES INDEPENDIENTES
    # --------------------------------------

    paginacion_url = (
        construir_paginacion_detalle(

            pagina_evidencias,

            pagina_actuaciones,

            pagina_notificaciones,

        )
    )

    # --------------------------------------
    # FORMATEAR DETALLES DE LA ALERTA
    # --------------------------------------

    detalles_formateados = json.dumps(

        alerta.detalles,

        ensure_ascii=False,

        indent=4,

        sort_keys=True,

        default=str,

    )

    # --------------------------------------
    # CONTEXTO DEL DETALLE
    # --------------------------------------

    contexto = {

        'alerta': alerta,

        'detalles_formateados': (
            detalles_formateados
        ),

        'pagina_evidencias': (
            pagina_evidencias
        ),

        'evidencias': (
            pagina_evidencias.object_list
        ),

        'total_evidencias': (
            paginador_evidencias.count
        ),

        'pagina_actuaciones': (
            pagina_actuaciones
        ),

        'actuaciones': (
            pagina_actuaciones.object_list
        ),

        'total_actuaciones': (
            paginador_actuaciones.count
        ),

        'pagina_notificaciones': (
            pagina_notificaciones
        ),

        'notificaciones': (
            pagina_notificaciones.object_list
        ),

        'total_notificaciones': (
            paginador_notificaciones.count
        ),

        'paginacion_url': paginacion_url,

    }

    respuesta = render(

        request,

        'monitoreo/detalle.html',

        contexto,

    )

    # --------------------------------------
    # AUDITORIA DE CONSULTA INDIVIDUAL
    # --------------------------------------

    registrar_evento(

        accion=(
            EventoAuditoria.Accion.ACCESO_DASHBOARD
        ),

        resultado=(
            EventoAuditoria.Resultado.EXITOSO
        ),

        request=request,

        modulo='monitoreo',

        recurso=f'alerta_seguridad:{alerta.codigo}',

        descripcion=(
            'Consulta individual de una '
            'alerta de seguridad.'
        ),

        detalles={

            'dashboard': 'panel-monitoreo',

            'alerta_id': alerta.pk,

            'codigo_alerta': str(
                alerta.codigo
            ),

            'regla_id': alerta.regla_id,

            'codigo_regla': alerta.regla.codigo,

            'criticidad': alerta.criticidad,

            'cantidad_evidencias': (
                paginador_evidencias.count
            ),

        },

        cantidad_registros=1,

        codigo_http=respuesta.status_code,

    )

    return respuesta