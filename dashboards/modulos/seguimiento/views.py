
import json

from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from dashboards.decorators import dashboard_requerido
from dashboards.permisos import puede_exportar_dashboard

from auditoria.models import EventoAuditoria
from auditoria.servicios import registrar_evento

from .consultas import (
    obtener_datos_seguimiento,
    obtener_gestiones,
    obtener_tipos_entidad,
    buscar_entidades,
    normalizar_texto,
)

from .graficos import (
    ETAPAS,
    calcular_indicadores,
    grafico_cumplimiento,
    grafico_porcentajes,
    grafico_distribucion,
    grafico_historico,
    grafico_por_tipo,
    grafico_avance_general,
)


# ==========================================
# APLICACION DE FILTROS
# ==========================================

def aplicar_filtros(request):

    df = obtener_datos_seguimiento()

    gestiones = obtener_gestiones()
    tipos = obtener_tipos_entidad()

    gestion_default = (
        gestiones[0] if gestiones else None
    )

    try:

        gestion = int(
            request.GET.get(
                'gestion',
                gestion_default
            )
        )

    except (ValueError, TypeError):

        gestion = gestion_default

    if gestion not in gestiones:

        gestion = gestion_default

    tipo = request.GET.get('tipo', '')

    busqueda = request.GET.get(
        'busqueda', ''
    ).strip()[:200]

    etapa = request.GET.get('etapa', '')
    estado = request.GET.get('estado', '')

    # ======================================
    # IDENTIFICADOR DE ENTIDAD SELECCIONADA
    # ======================================

    entidad_id = None

    entidad_id_texto = request.GET.get(
        'entidad_id', ''
    ).strip()

    if entidad_id_texto:

        try:

            entidad_id = int(entidad_id_texto)

            if not 0 < entidad_id <= 2147483647:

                entidad_id = None

        except (ValueError, TypeError):

            entidad_id = None

    # ======================================
    # VALIDACION DE FILTROS
    # ======================================

    if tipo not in tipos:

        tipo = ''

    if etapa not in ETAPAS:

        etapa = ''

    if estado not in ('cumplido', 'pendiente'):

        estado = ''

    if not etapa:

        estado = ''

    df_historico = df.copy()

    # ======================================
    # FILTRO POR TIPO DE ENTIDAD
    # ======================================

    if tipo:

        df_historico = df_historico[
            df_historico['tipo'] == tipo
        ]

    # ======================================
    # FILTRO EXACTO POR ENTIDAD
    # ======================================

    if entidad_id is not None:

        df_historico = df_historico[
            df_historico['entidad_id'] == entidad_id
        ].copy()

        if not df_historico.empty:

            entidad = df_historico.iloc[0]

            busqueda = (
                f"{entidad['codigo_entidad']} - "
                f"{entidad['nombre_entidad']}"
            )

    # ======================================
    # BUSQUEDA POR TEXTO
    # ======================================

    elif busqueda:

        termino = normalizar_texto(busqueda)

        palabras = termino.split()

        nombres = (
            df_historico['nombre_entidad']
            .astype(str)
            .map(normalizar_texto)
        )

        codigos = (
            df_historico['codigo_entidad']
            .astype(str)
            .map(normalizar_texto)
        )

        textos = codigos + ' ' + nombres

        coincidencias = textos.map(
            lambda texto: all(
                palabra in texto
                for palabra in palabras
            )
        ).astype(bool)

        df_historico = df_historico[
            coincidencias
        ].copy()

    # ======================================
    # FILTRO POR GESTION
    # ======================================

    df_gestion = df_historico[
        df_historico['gestion'] == gestion
    ].copy()

    df_filtrado = df_gestion.copy()

    # ======================================
    # FILTRO POR ETAPA Y ESTADO
    # ======================================

    if etapa and estado:

        valor = estado == 'cumplido'

        df_filtrado = df_filtrado[
            df_filtrado[etapa] == valor
        ]

    # ======================================
    # FILTROS APLICADOS
    # ======================================

    filtros = {

        'gestion': gestion,

        'tipo': tipo,

        'busqueda': busqueda,

        'entidad_id': entidad_id,

        'etapa': etapa,

        'estado': estado,

    }

    return (
        df_filtrado,
        df_historico,
        gestiones,
        tipos,
        filtros,
    )


# ==========================================
# AUTOCOMPLETADOR DE ENTIDADES
# ==========================================

@never_cache
@dashboard_requerido('seguimiento-institucional')
@require_GET
def autocompletar_entidades(request):

    termino = request.GET.get(
        'q', ''
    ).strip()[:200]

    tipo = request.GET.get(
        'tipo', ''
    ).strip()

    gestion_texto = request.GET.get(
        'gestion', ''
    ).strip()

    # ======================================
    # VALIDAR TERMINO DE BUSQUEDA
    # ======================================

    if len(normalizar_texto(termino)) < 2:

        return JsonResponse({
            'resultados': [],
            'total': 0,
        })

    gestiones = obtener_gestiones()
    tipos = obtener_tipos_entidad()

    # ======================================
    # VALIDAR TIPO DE ENTIDAD
    # ======================================

    if tipo and tipo not in tipos:

        return JsonResponse({
            'resultados': [],
            'total': 0,
        })

    # ======================================
    # VALIDAR GESTION SELECCIONADA
    # ======================================

    gestion = (
        gestiones[0] if gestiones else None
    )

    if gestion_texto:

        try:

            gestion = int(gestion_texto)

        except (ValueError, TypeError):

            return JsonResponse({
                'resultados': [],
                'total': 0,
            })

    if gestion not in gestiones:

        return JsonResponse({
            'resultados': [],
            'total': 0,
        })

    # ======================================
    # OBTENER COINCIDENCIAS
    # ======================================

    resultados = buscar_entidades(
        termino=termino,
        tipo=tipo,
        gestion=gestion,
        limite=20
    )

    return JsonResponse(
        {
            'resultados': resultados,
            'total': len(resultados),
        },
        json_dumps_params={
            'ensure_ascii': False
        }
    )


# ==========================================
# DASHBOARD PRINCIPAL
# ==========================================

@never_cache
@dashboard_requerido('seguimiento-institucional')
def inicio(request):

    # ======================================
    # OBTENER DATOS Y FILTROS
    # ======================================

    (
        df,
        df_historico,
        gestiones,
        tipos,
        filtros,
    ) = aplicar_filtros(request)

    # ======================================
    # INDICADORES GENERALES
    # ======================================

    indicadores = calcular_indicadores(df)

    # ======================================
    # GENERACION DE GRAFICOS
    # ======================================

    graficos = {}

    if not df.empty:

        figuras = {

            'avance_general':
                grafico_avance_general(df),

            'cumplimiento':
                grafico_cumplimiento(df),

            'porcentajes':
                grafico_porcentajes(df),

            'distribucion':
                grafico_distribucion(df),

            'por_tipo':
                grafico_por_tipo(df),

        }

        for nombre, figura in figuras.items():

            graficos[nombre] = json.loads(
                figura.to_json()
            )

    # ======================================
    # GRAFICO HISTORICO
    # ======================================

    if not df_historico.empty:

        graficos['historico'] = json.loads(
            grafico_historico(
                df_historico
            ).to_json()
        )

    # ======================================
    # CONTEXTO DE LA PLANTILLA
    # ======================================

    contexto = {

        'dashboard': request.dashboard_actual,

        'gestiones': gestiones,

        'tipos': tipos,

        'etapas': ETAPAS.items(),

        'filtros': filtros,

        'indicadores': indicadores,

        'graficos': graficos,

        'registros': df.to_dict('records'),

        'total_registros': len(df),

        'sin_resultados': df.empty,

        'puede_exportar': puede_exportar_dashboard(
            request.user,
            request.dashboard_actual
        ),

    }

    # ======================================
    # GENERAR RESPUESTA DEL DASHBOARD
    # ======================================

    respuesta = render(
        request,
        'dashboards/seguimiento/inicio.html',
        contexto
    )

    # ======================================
    # AUDITORIA DE ACCESOS Y CONSULTAS
    # ======================================

    campos_filtros = (
        'gestion',
        'tipo',
        'busqueda',
        'entidad_id',
        'etapa',
        'estado',
    )

    tiene_filtros = any(
        request.GET.get(campo, '').strip()
        for campo in campos_filtros
    )

    # ======================================
    # DETERMINAR TIPO DE EVENTO
    # ======================================

    if tiene_filtros:

        accion = (
            EventoAuditoria.Accion.CONSULTA_FILTROS
        )

        descripcion = (
            'Consulta del dashboard de seguimiento '
            'institucional mediante filtros.'
        )

    else:

        accion = (
            EventoAuditoria.Accion.ACCESO_DASHBOARD
        )

        descripcion = (
            'Acceso al dashboard de seguimiento '
            'institucional.'
        )

    # ======================================
    # DETALLES AUTORIZADOS DE AUDITORIA
    # ======================================

    # No se registra el texto libre de busqueda
    # ni parametros sensibles de la solicitud.

    detalles_auditoria = {

        'dashboard': 'seguimiento-institucional',

        'gestion': (
            int(filtros['gestion'])
            if filtros['gestion'] is not None
            else None
        ),

        'tipo': filtros['tipo'],

        'entidad_id': (
            int(filtros['entidad_id'])
            if filtros['entidad_id'] is not None
            else None
        ),

        'etapa': filtros['etapa'],

        'estado': filtros['estado'],

        'cantidad_registros': len(df),

    }

    # ======================================
    # REGISTRAR EVENTO DE AUDITORIA
    # ======================================

    registrar_evento(

        accion=accion,

        resultado=EventoAuditoria.Resultado.EXITOSO,

        request=request,

        modulo='dashboards',

        recurso='seguimiento-institucional',

        descripcion=descripcion,

        detalles=detalles_auditoria,

        cantidad_registros=len(df),

        codigo_http=respuesta.status_code,

    )

    # ======================================
    # RETORNAR RESPUESTA
    # ======================================

    return respuesta
