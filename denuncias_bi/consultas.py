from collections import Counter

from django.db.models import Count, Q
from django.db.models.functions import ExtractYear, TruncMonth

from denuncias_bi.models import RegistroDenuncia
from denuncias_bi.actos_corrupcion import (
    obtener_catalogo_actos,
    obtener_mapa_actos,
    normalizar_acto,
    separar_actos,
    filtrar_por_acto,
)


# CAMPOS AUTORIZADOS PARA FILTROS

CAMPOS_FILTROS = (
    'departamento',
    'municipio',
    'recepcion',
    'presentacion',
    'entidad_posible_hecho',
    'posible_acto_corrupcion',
    'estado_denuncia',
    'estado_admision',
    'entidad_registradora',
    'unidad',
    'tipo_proceso',
    'unidad_destinataria',
)

CAMPOS_MULTIPLES = (
    'gestion',
    'departamento',
    'municipio',
    'posible_acto_corrupcion',
    'recepcion',
    'presentacion',
    'estado_denuncia',
    'estado_admision',
    'tipo_proceso',
)

MAXIMO_OPCIONES_FILTRO = 500


# GESTIONES DISPONIBLES

def obtener_gestiones():
    return list(
        RegistroDenuncia.objects
        .annotate(gestion=ExtractYear('fecha_registro'))
        .values_list('gestion', flat=True)
        .order_by('-gestion')
        .distinct()
    )


# CATALOGOS DE FILTROS

def obtener_catalogos():
    catalogos = {'gestiones': obtener_gestiones()}

    for campo in CAMPOS_FILTROS:
        if campo == 'posible_acto_corrupcion':
            catalogos[campo] = obtener_catalogo_actos()
            continue

        catalogos[campo] = list(
            RegistroDenuncia.objects
            .exclude(**{campo: ''})
            .values_list(campo, flat=True)
            .order_by(campo)
            .distinct()
        )

    return catalogos


# NORMALIZAR VALORES DE FILTROS

def como_lista(valor):
    if valor is None or valor == '':
        return []

    if isinstance(valor, (list, tuple)):
        return list(valor)

    return [valor]


def leer_valores_filtro(parametros, campo, longitud, errores):
    if hasattr(parametros, 'getlist'):
        valores = parametros.getlist(campo)
    else:
        valores = como_lista(parametros.get(campo))

    if len(valores) > MAXIMO_OPCIONES_FILTRO:
        errores.append(f'Demasiadas opciones: {campo}.')
        return []

    resultado = []

    for valor_original in valores:
        if valor_original is None:
            continue

        valor = str(valor_original).strip()

        if '\x00' in valor or len(valor) > longitud:
            errores.append(f'Filtro inválido: {campo}.')
            return []

        if valor and valor not in resultado:
            resultado.append(valor)

    if campo not in CAMPOS_MULTIPLES and len(resultado) > 1:
        errores.append(f'El filtro {campo} admite una sola opción.')
        return []

    return resultado


# VALIDACION DE FILTROS

def obtener_filtros(parametros):
    filtros = {
        'gestion': [],
        'competencia': '',
        'errores': [],
    }
    errores = filtros['errores']

    gestiones = leer_valores_filtro(
        parametros, 'gestion', 4, errores
    )

    if gestiones:
        permitidas = set(obtener_gestiones())

        for valor in gestiones:
            if (
                valor.isascii()
                and valor.isdigit()
                and len(valor) == 4
                and int(valor) in permitidas
            ):
                filtros['gestion'].append(int(valor))
            else:
                errores.append('Gestión inválida.')
                filtros['gestion'] = []
                break

    competencia = leer_valores_filtro(
        parametros, 'competencia', 2, errores
    )

    if competencia:
        valor = competencia[0].upper()
        if valor in ('SI', 'NO'):
            filtros['competencia'] = valor
        else:
            errores.append('Competencia inválida.')

    for campo in CAMPOS_FILTROS:
        longitud = (
            RegistroDenuncia._meta.get_field(campo).max_length
            or 1000
        )
        valores = leer_valores_filtro(
            parametros, campo, longitud, errores
        )

        if campo in CAMPOS_MULTIPLES:
            filtros[campo] = valores
        else:
            filtros[campo] = valores[0] if valores else ''

    return filtros


# CONSULTAR REGISTROS FILTRADOS

def consultar_registros(filtros, incluir_gestion=True):
    queryset = RegistroDenuncia.objects.all()

    if filtros.get('errores'):
        return queryset.none()

    gestiones = como_lista(filtros.get('gestion'))

    if incluir_gestion and gestiones:
        queryset = queryset.filter(
            fecha_registro__year__in=gestiones
        )

    competencia = filtros.get('competencia')

    if competencia == 'SI':
        queryset = queryset.filter(competencia=True)
    elif competencia == 'NO':
        queryset = queryset.filter(competencia=False)

    for campo in CAMPOS_FILTROS:
        valor = filtros.get(campo)

        if not valor:
            continue

        if campo == 'posible_acto_corrupcion':
            mapa = obtener_mapa_actos()
            valores_reales = set()

            for acto in como_lista(valor):
                valores_reales.update(
                    mapa.get(normalizar_acto(acto), set())
                )

            if not valores_reales:
                return queryset.none()

            queryset = queryset.filter(
                posible_acto_corrupcion__in=sorted(valores_reales)
            )

        elif campo in CAMPOS_MULTIPLES:
            queryset = queryset.filter(
                **{f'{campo}__in': como_lista(valor)}
            )

        else:
            queryset = queryset.filter(**{campo: valor})

    return queryset


# CALCULAR PORCENTAJES

def porcentaje(cantidad, total):
    if total == 0:
        return 0.0

    return round(cantidad * 100 / total, 2)


# INDICADORES ESTADISTICOS

def calcular_indicadores(queryset):
    indicadores = queryset.aggregate(
        total=Count('pk'),
        pendientes=Count('pk', filter=Q(estado_denuncia='PENDIENTE')),
        finalizados=Count('pk', filter=Q(estado_denuncia='FINALIZADO')),
        vinculados=Count('pk', filter=Q(estado_denuncia='VINCULADO')),
        cancelados=Count('pk', filter=Q(estado_denuncia='CANCELADO')),
        archivados=Count('pk', filter=Q(estado_denuncia='ARCHIVADO')),
        con_competencia=Count('pk', filter=Q(competencia=True)),
        sin_competencia=Count('pk', filter=Q(competencia=False)),
        admitidos=Count('pk', filter=Q(estado_admision='ADMITIDO')),
        admitidos_parcialmente=Count(
            'pk', filter=Q(estado_admision='ADMITIDO EN PARTE')
        ),
        rechazados=Count('pk', filter=Q(estado_admision='RECHAZADO')),
        para_remision=Count(
            'pk', filter=Q(estado_admision='PARA REMISION A OTRA ENTIDAD')
        ),
        sin_estado_admision=Count('pk', filter=Q(estado_admision='')),
        entidades_involucradas=Count(
            'entidad_posible_hecho',
            distinct=True,
            filter=~Q(entidad_posible_hecho='')
        ),
    )
    total = indicadores['total']
    campos_porcentajes = (
        'pendientes',
        'finalizados',
        'vinculados',
        'cancelados',
        'archivados',
        'con_competencia',
        'sin_competencia',
        'admitidos',
        'admitidos_parcialmente',
        'rechazados',
        'para_remision',
        'sin_estado_admision',
    )

    for campo in campos_porcentajes:
        indicadores[f'porcentaje_{campo}'] = porcentaje(
            indicadores[campo], total
        )

    return indicadores


# INDICADORES DE ACTOS DE CORRUPCION

def resumir_actos_corrupcion(queryset):
    conteos = Counter()
    total = 0
    con_dato = 0
    sin_dato = 0
    acto_unico = 0
    actos_multiples = 0
    total_actos = 0

    datos = (
        queryset
        .order_by()
        .values('posible_acto_corrupcion')
        .annotate(total=Count('pk'))
    )

    for fila in datos:
        cantidad = fila['total']
        total += cantidad
        actos = separar_actos(fila['posible_acto_corrupcion'])

        if not actos:
            sin_dato += cantidad
            continue

        con_dato += cantidad

        if len(actos) == 1:
            acto_unico += cantidad
        else:
            actos_multiples += cantidad

        total_actos += len(actos) * cantidad

        for acto in actos:
            conteos[acto] += cantidad

    distribucion = [
        {
            'nombre': nombre,
            'total': cantidad,
            'porcentaje': porcentaje(cantidad, total),
        }
        for nombre, cantidad in sorted(
            conteos.items(),
            key=lambda elemento: (-elemento[1], elemento[0]),
        )
    ]

    if sin_dato:
        distribucion.append({
            'nombre': 'SIN DATO',
            'total': sin_dato,
            'porcentaje': porcentaje(sin_dato, total),
        })

    return {
        'total': total,
        'con_dato': con_dato,
        'sin_dato': sin_dato,
        'valores_distintos': len(conteos),
        'acto_unico': acto_unico,
        'actos_multiples': actos_multiples,
        'total_actos': total_actos,
        'porcentaje_con_dato': porcentaje(con_dato, total),
        'porcentaje_sin_dato': porcentaje(sin_dato, total),
        'porcentaje_acto_unico': porcentaje(acto_unico, total),
        'porcentaje_actos_multiples': porcentaje(actos_multiples, total),
        'promedio_actos_por_denuncia': (
            round(total_actos / con_dato, 2) if con_dato else 0
        ),
        'distribucion': distribucion,
    }


# DISTRIBUCIONES Y ESTADISTICAS

def distribuir_por(
    queryset,
    campo,
    limite=None
):
    if campo not in CAMPOS_FILTROS:
        raise ValueError(
            'Campo de agrupación no autorizado.'
        )
    # TRATAMIENTO DE SELECCION MULTIPLE
    if campo == 'posible_acto_corrupcion':
        resumen = resumir_actos_corrupcion(
            queryset
        )
        datos = resumen['distribucion']
        if limite is not None:
            datos = datos[:limite]
        return datos
    # TRATAMIENTO DE SELECCION SIMPLE
    datos = (
        queryset
        .values(campo)
        .annotate(total=Count('pk'))
        .order_by('-total', campo)
    )
    if limite is not None:
        datos = datos[:limite]
    return [
        {
            'nombre': fila[campo] or 'SIN DATO',
            'total': fila['total'],
        }
        for fila in datos
    ]
# ==========================================
# EVOLUCION ANUAL
# ==========================================
def obtener_historico_anual(queryset):
    datos = (
        queryset
        .annotate(
            gestion=ExtractYear('fecha_registro')
        )
        .values('gestion')
        .annotate(total=Count('pk'))
        .order_by('gestion')
    )
    return list(datos)
# ==========================================
# EVOLUCION MENSUAL
# ==========================================
def obtener_historico_mensual(queryset):
    datos = (
        queryset
        .annotate(
            mes=TruncMonth('fecha_registro')
        )
        .values('mes')
        .annotate(total=Count('pk'))
        .order_by('mes')
    )
    return [
        {
            'mes': fila['mes'].strftime('%Y-%m'),
            'total': fila['total'],
        }
        for fila in datos
    ]
# ==========================================
# DATOS PARA GRAFICOS
# ==========================================
def obtener_distribuciones(filtros):
    queryset = consultar_registros(filtros)
    historico = consultar_registros(
        filtros,
        incluir_gestion=False
    )
    return {
        'departamentos': distribuir_por(
            queryset,
            'departamento'
        ),
        'municipios': distribuir_por(
            queryset,
            'municipio',
            limite=15
        ),
        'estados': distribuir_por(
            queryset,
            'estado_denuncia'
        ),
        'admisiones': distribuir_por(
            queryset,
            'estado_admision'
        ),
        'entidades': distribuir_por(
            queryset,
            'entidad_posible_hecho',
            limite=15
        ),
        'actos_corrupcion': distribuir_por(
            queryset,
            'posible_acto_corrupcion',
        ),
        'recepciones': distribuir_por(
            queryset,
            'recepcion'
        ),
        'presentaciones': distribuir_por(
            queryset,
            'presentacion'
        ),
        'tipos_proceso': distribuir_por(
            queryset,
            'tipo_proceso'
        ),
        'historico_anual': obtener_historico_anual(
            historico
        ),
        'historico_mensual': obtener_historico_mensual(
            queryset
        ),
    }
# ==========================================
# INDICADORES DE TODAS LAS VARIABLES
# ==========================================
# ==========================================
# INDICADORES POR VARIABLES
# ==========================================
def calcular_indicadores_variables(queryset):
    total = queryset.count()
    resultado = {}
    for campo in CAMPOS_FILTROS:
        # VARIABLE DE SELECCION MULTIPLE
        if campo == 'posible_acto_corrupcion':
            resultado[campo] = (
                resumir_actos_corrupcion(
                    queryset
                )
            )
            continue
        # VARIABLES DE SELECCION SIMPLE
        con_dato = queryset.exclude(
            **{campo: ''}
        ).count()
        valores_distintos = (
            queryset
            .exclude(**{campo: ''})
            .values(campo)
            .distinct()
            .order_by()
            .count()
        )
        sin_dato = total - con_dato
        distribucion = distribuir_por(
            queryset,
            campo
        )
        for fila in distribucion:
            fila['porcentaje'] = porcentaje(
                fila['total'],
                total
            )
        resultado[campo] = {
            'total': total,
            'con_dato': con_dato,
            'sin_dato': sin_dato,
            'valores_distintos': valores_distintos,
            'porcentaje_con_dato': porcentaje(
                con_dato,
                total
            ),
            'porcentaje_sin_dato': porcentaje(
                sin_dato,
                total
            ),
            'distribucion': distribucion,
        }
    return resultado
# ==========================================
# INDICADORES DE DERIVACION Y RECEPCION
# ==========================================
def calcular_indicadores_derivacion(queryset):
    from django.db.models import Avg, F, Min, Max
    datos = queryset.aggregate(
        total=Count('pk'),
        primera_fecha_registro=Min(
            'fecha_registro'
        ),
        ultima_fecha_registro=Max(
            'fecha_registro'
        ),
        con_derivacion=Count(
            'pk',
            filter=Q(
                fecha_derivacion__isnull=False
            )
        ),
        sin_derivacion=Count(
            'pk',
            filter=Q(
                fecha_derivacion__isnull=True
            )
        ),
        con_recepcion=Count(
            'pk',
            filter=Q(
                fecha_recepcion__isnull=False
            )
        ),
        sin_recepcion=Count(
            'pk',
            filter=Q(
                fecha_recepcion__isnull=True
            )
        ),
        fechas_inconsistentes=Count(
            'pk',
            filter=Q(
                fecha_recepcion__lt=F(
                    'fecha_derivacion'
                )
            )
        ),
        tiempos_validos=Count(
            'pk',
            filter=Q(
                fecha_derivacion__isnull=False,
                fecha_recepcion__isnull=False,
                fecha_recepcion__gte=F(
                    'fecha_derivacion'
                )
            )
        ),
    )
    tiempos = queryset.filter(
        fecha_derivacion__isnull=False,
        fecha_recepcion__isnull=False,
        fecha_recepcion__gte=F(
            'fecha_derivacion'
        )
    )
    promedio = tiempos.aggregate(
        promedio=Avg(
            F('fecha_recepcion')
            - F('fecha_derivacion')
        )
    )['promedio']
    datos['promedio_horas_recepcion'] = (
        round(
            promedio.total_seconds() / 3600,
            2
        )
        if promedio is not None
        else None
    )
    datos['promedio_dias_recepcion'] = (
        round(
            promedio.total_seconds() / 86400,
            2
        )
        if promedio is not None
        else None
    )
    for campo in (
        'con_derivacion',
        'sin_derivacion',
        'con_recepcion',
        'sin_recepcion',
        'fechas_inconsistentes',
        'tiempos_validos',
    ):
        datos[f'porcentaje_{campo}'] = porcentaje(
            datos[campo],
            datos['total']
        )
    return datos
