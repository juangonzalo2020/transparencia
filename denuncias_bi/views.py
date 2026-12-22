from urllib.parse import urlencode

from django.db.models import Max
from django.shortcuts import render
from django.templatetags.static import static
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from dashboards.permisos import puede_exportar_dashboard
from dashboards.decorators import dashboard_requerido

from auditoria.models import EventoAuditoria
from auditoria.servicios import registrar_evento

from denuncias_bi.models import (
    RegistroDenuncia,
    ImportacionDenuncia,
)

from denuncias_bi.consultas import (
    CAMPOS_FILTROS,
    CAMPOS_MULTIPLES,
    como_lista,
    obtener_filtros,
    obtener_catalogos,
    consultar_registros,
    calcular_indicadores,
    calcular_indicadores_variables,
    calcular_indicadores_derivacion,
)

from denuncias_bi.graficos import (
    generar_graficos_denuncias,
    serializar_graficos_denuncias,
)


# ==========================================
# CONFIGURACION DEL DASHBOARD
# ==========================================

CODIGO_DASHBOARD = 'seguimiento-denuncias'

ETIQUETAS_FILTROS = {
    'gestion': 'Gestión',
    'departamento': 'Departamento',
    'municipio': 'Municipio',
    'recepcion': 'Modalidad de recepción',
    'presentacion': 'Forma de presentación',
    'entidad_posible_hecho': 'Entidad del posible hecho',
    'posible_acto_corrupcion': 'Posible acto de corrupción',
    'competencia': 'Competencia',
    'estado_denuncia': 'Estado de denuncia',
    'estado_admision': 'Estado de admisión',
    'entidad_registradora': 'Entidad registradora',
    'unidad': 'Unidad registradora',
    'tipo_proceso': 'Tipo de proceso',
    'unidad_destinataria': 'Unidad destinataria',
}

ORDEN_FILTROS = (
    'gestion',
    'departamento',
    'municipio',
    'entidad_posible_hecho',
    'posible_acto_corrupcion',
    'recepcion',
    'presentacion',
    'competencia',
    'estado_denuncia',
    'estado_admision',
    'entidad_registradora',
    'unidad',
    'tipo_proceso',
    'unidad_destinataria',
)


# ==========================================
# PREPARAR FILTROS PARA LA INTERFAZ
# ==========================================

def preparar_filtros_interfaz(filtros, catalogos):

    resultado = []

    for campo in ORDEN_FILTROS:

        multiple = campo in CAMPOS_MULTIPLES

        seleccionados = [
            str(valor)
            for valor in como_lista(filtros.get(campo))
        ]

        if campo == 'gestion':
            opciones = [
                {'valor': str(gestion), 'etiqueta': str(gestion)}
                for gestion in catalogos['gestiones']
            ]

        elif campo == 'competencia':
            opciones = [
                {'valor': 'SI', 'etiqueta': 'Sí'},
                {'valor': 'NO', 'etiqueta': 'No'},
            ]

        else:
            opciones = [
                {'valor': str(valor), 'etiqueta': str(valor)}
                for valor in catalogos.get(campo, [])
            ]

        conjunto_seleccionados = set(seleccionados)

        for opcion in opciones:
            opcion['seleccionada'] = (
                opcion['valor'] in conjunto_seleccionados
            )

        resultado.append({
            'nombre': campo,
            'etiqueta': ETIQUETAS_FILTROS[campo],
            'multiple': multiple,
            'seleccionado': (
                seleccionados[0] if seleccionados else ''
            ),
            'seleccionados': seleccionados,
            'opciones': opciones,
        })

    return resultado


# ==========================================
# CONSERVAR FILTROS EN LA URL
# ==========================================

def construir_consulta_url(filtros):

    if filtros.get('errores'):
        return ''

    parametros = {}

    for campo in ('gestion', 'competencia', *CAMPOS_FILTROS):

        valor = filtros.get(campo)

        if not valor:
            continue

        if campo in CAMPOS_MULTIPLES:
            parametros[campo] = [
                str(opcion) for opcion in como_lista(valor)
            ]
        else:
            parametros[campo] = str(valor)

    return urlencode(parametros, doseq=True)


# ==========================================
# FECHAS DE ACTUALIZACION DEL DASHBOARD
# ==========================================

def obtener_fechas_actualizacion():

    ultima_actualizacion = RegistroDenuncia.objects.aggregate(
        fecha=Max('fecha_actualizacion')
    )['fecha']

    ultima_importacion = ImportacionDenuncia.objects.filter(
        estado=ImportacionDenuncia.Estado.APLICADA
    ).aggregate(
        fecha=Max('fecha_finalizacion')
    )['fecha']

    return {
        'ultima_actualizacion_datos': ultima_actualizacion,
        'ultima_importacion_exitosa': ultima_importacion,
    }


# ==========================================
# DASHBOARD PRINCIPAL
# ==========================================

@never_cache
@dashboard_requerido(CODIGO_DASHBOARD)
@require_GET
def inicio(request):

    filtros = obtener_filtros(request.GET)

    queryset = consultar_registros(filtros)

    indicadores = calcular_indicadores(queryset)
    variables = calcular_indicadores_variables(queryset)
    derivacion = calcular_indicadores_derivacion(queryset)

    figuras = generar_graficos_denuncias(
        filtros=filtros,
        queryset=queryset,
        indicadores=indicadores,
        variables=variables,
        derivacion=derivacion,
        geojson_url=static(
            'geografia/bolivia_departamentos_corregido_v1.json'
        ),
    )
    graficos = serializar_graficos_denuncias(figuras)

    catalogos = obtener_catalogos()

    filtros_interfaz = preparar_filtros_interfaz(
        filtros,
        catalogos,
    )

    filtros_activos = sum(
        1 for campo in ORDEN_FILTROS if filtros.get(campo)
    )

    fechas_actualizacion = obtener_fechas_actualizacion()

    contexto = {
        **fechas_actualizacion,
        'puede_exportar': puede_exportar_dashboard(
            request.user,
            request.dashboard_actual,
        ),
        'dashboard': request.dashboard_actual,
        'filtros': filtros,
        'filtros_interfaz': filtros_interfaz,
        'filtros_activos': filtros_activos,
        'catalogos': catalogos,
        'indicadores': indicadores,
        'variables': variables,
        'derivacion': derivacion,
        'graficos': graficos,
        'consulta_url': construir_consulta_url(filtros),
        'sin_resultados': indicadores['total'] == 0,
        'total_graficos': len(graficos),
    }

    respuesta = render(
        request,
        'dashboards/denuncias/inicio.html',
        contexto,
    )

    # REGISTRAR AUDITORIA DE CONSULTA

    if not filtros['errores']:

        accion = (
            EventoAuditoria.Accion.CONSULTA_FILTROS
            if filtros_activos
            else EventoAuditoria.Accion.ACCESO_DASHBOARD
        )

        registrar_evento(
            accion=accion,
            resultado=EventoAuditoria.Resultado.EXITOSO,
            request=request,
            modulo='dashboards',
            recurso=CODIGO_DASHBOARD,
            descripcion=(
                'Consulta del dashboard de seguimiento '
                'de denuncias y posibles hechos de corrupción.'
            ),
            detalles={
                'dashboard': CODIGO_DASHBOARD,
                'cantidad_registros': indicadores['total'],
            },
            cantidad_registros=indicadores['total'],
            codigo_http=respuesta.status_code,
        )

    return respuesta
