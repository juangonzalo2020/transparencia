
import json

from urllib.parse import urlencode

from django.core.paginator import Paginator
from django.shortcuts import render, get_object_or_404
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from auditoria.models import EventoAuditoria

from auditoria.decorators import auditoria_requerida

from auditoria.consultas import (
    obtener_filtros,
    consultar_eventos,
    calcular_indicadores,
    obtener_catalogos,
)

from auditoria.graficos import (
    generar_graficos_auditoria,
    serializar_graficos_auditoria,
)

from auditoria.servicios import registrar_evento


# ==========================================
# CONFIGURACION DEL PANEL
# ==========================================

REGISTROS_POR_PAGINA = 50

CAMPOS_FILTROS = (
    'fecha_desde',
    'fecha_hasta',
    'usuario',
    'accion',
    'resultado',
    'modulo',
    'rol',
    'direccion_ip',
    'codigo_reporte',
)


# ==========================================
# NORMALIZAR FILTROS PARA URL
# ==========================================

def construir_consulta_url(filtros):

    if filtros['errores']:
        return ''

    parametros = {}

    for campo in CAMPOS_FILTROS:

        valor = filtros.get(campo)

        if valor is None or valor == '':
            continue

        if campo in ('fecha_desde', 'fecha_hasta'):

            valor = valor.isoformat()

        parametros[campo] = str(valor)

    return urlencode(parametros)


# ==========================================
# PANEL PRINCIPAL DE AUDITORIA
# ==========================================

@never_cache
@auditoria_requerida
@require_GET
def inicio(request):

    filtros = obtener_filtros(request.GET)

    queryset = consultar_eventos(filtros)

    indicadores = calcular_indicadores(queryset)

    figuras = generar_graficos_auditoria(queryset)

    graficos = serializar_graficos_auditoria(figuras)

    catalogos = obtener_catalogos()

    # PAGINACION DEL HISTORIAL

    paginador = Paginator(
        queryset,
        REGISTROS_POR_PAGINA
    )

    pagina = paginador.get_page(
        request.GET.get('pagina', 1)
    )

    # CONSERVAR FILTROS VALIDADOS

    consulta_url = construir_consulta_url(filtros)

    # CONTEXTO DE LA INTERFAZ

    contexto = {

        'filtros': filtros,

        'indicadores': indicadores,

        'graficos': graficos,

        'catalogos': catalogos,

        'pagina': pagina,

        'registros': pagina.object_list,

        'total_registros': paginador.count,

        'consulta_url': consulta_url,

        'sin_resultados': paginador.count == 0,

        'puede_exportar': not filtros['errores'],

    }

    respuesta = render(

        request,

        'auditoria/inicio.html',

        contexto

    )

    # REGISTRAR EL ACCESO AL PANEL

    if not filtros['errores']:

        tiene_filtros = any(

            request.GET.get(campo)

            for campo in CAMPOS_FILTROS

        )

        accion = (

            EventoAuditoria.Accion.CONSULTA_FILTROS

            if tiene_filtros

            else EventoAuditoria.Accion.ACCESO_DASHBOARD

        )

        registrar_evento(

            accion=accion,

            resultado=EventoAuditoria.Resultado.EXITOSO,

            request=request,

            modulo='auditoria',

            recurso='panel_auditoria',

            descripcion=(
                'Consulta del panel centralizado '
                'de auditoría.'
            ),

            detalles={

                'dashboard': 'panel-auditoria',

                'cantidad_registros': paginador.count,

            },

            cantidad_registros=paginador.count,

            codigo_http=respuesta.status_code,

        )

    return respuesta


# ==========================================
# DETALLE INDIVIDUAL DE EVENTOS
# ==========================================

@never_cache
@auditoria_requerida
@require_GET
def detalle(request, evento_id):

    evento = get_object_or_404(

        EventoAuditoria,

        pk=evento_id

    )

    detalles_formateados = json.dumps(

        evento.detalles,

        ensure_ascii=False,

        indent=4,

        sort_keys=True,

        default=str,

    )

    contexto = {

        'evento': evento,

        'detalles_formateados': detalles_formateados,

    }

    respuesta = render(

        request,

        'auditoria/detalle.html',

        contexto

    )

    registrar_evento(

        accion=EventoAuditoria.Accion.ACCESO_DASHBOARD,

        resultado=EventoAuditoria.Resultado.EXITOSO,

        request=request,

        modulo='auditoria',

        recurso=f'evento_auditoria:{evento.pk}',

        descripcion=(
            'Consulta individual de un registro '
            'de auditoría.'
        ),

        cantidad_registros=1,

        codigo_http=respuesta.status_code,

    )

    return respuesta
