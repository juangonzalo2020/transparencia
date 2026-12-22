from django.db.models import (
    Q,
    Count,
    Avg,
    F,
    ExpressionWrapper,
    DurationField,
)

from .models import (
    Criticidad,
    EstadoAlerta,
)

from .consultas import (
    ESTADOS_ABIERTOS,
    ESTADOS_CERRADOS,
)


# ==========================================
# CALCULO DE PORCENTAJES
# ==========================================

def calcular_porcentaje(cantidad, total):

    if not total:

        return 0.0

    return round(
        (cantidad / total) * 100,
        2
    )


# ==========================================
# INDICADORES GENERALES DE SEGURIDAD
# ==========================================

def calcular_indicadores(queryset):

    indicadores = queryset.aggregate(

        # ----------------------------------
        # Total de alertas
        # ----------------------------------

        total_alertas=Count('id'),

        # ----------------------------------
        # Alertas abiertas y cerradas
        # ----------------------------------

        alertas_abiertas=Count(
            'id',
            filter=Q(
                estado__in=ESTADOS_ABIERTOS
            )
        ),

        alertas_cerradas=Count(
            'id',
            filter=Q(
                estado__in=ESTADOS_CERRADOS
            )
        ),

        # ----------------------------------
        # Estados individuales
        # ----------------------------------

        alertas_nuevas=Count(
            'id',
            filter=Q(
                estado=EstadoAlerta.NUEVA
            )
        ),

        alertas_en_revision=Count(
            'id',
            filter=Q(
                estado=EstadoAlerta.EN_REVISION
            )
        ),

        alertas_en_atencion=Count(
            'id',
            filter=Q(
                estado=EstadoAlerta.EN_ATENCION
            )
        ),

        alertas_resueltas=Count(
            'id',
            filter=Q(
                estado=EstadoAlerta.RESUELTA
            )
        ),

        alertas_descartadas=Count(
            'id',
            filter=Q(
                estado=EstadoAlerta.DESCARTADA
            )
        ),

        # ----------------------------------
        # Clasificacion por criticidad
        # ----------------------------------

        alertas_criticas=Count(
            'id',
            filter=Q(
                criticidad=Criticidad.CRITICA
            )
        ),

        alertas_altas=Count(
            'id',
            filter=Q(
                criticidad=Criticidad.ALTA
            )
        ),

        alertas_medias=Count(
            'id',
            filter=Q(
                criticidad=Criticidad.MEDIA
            )
        ),

        alertas_bajas=Count(
            'id',
            filter=Q(
                criticidad=Criticidad.BAJA
            )
        ),

        # ----------------------------------
        # Alertas prioritarias abiertas
        # ----------------------------------

        alertas_criticas_abiertas=Count(
            'id',
            filter=Q(
                criticidad=Criticidad.CRITICA,
                estado__in=ESTADOS_ABIERTOS,
            )
        ),

        alertas_altas_abiertas=Count(
            'id',
            filter=Q(
                criticidad=Criticidad.ALTA,
                estado__in=ESTADOS_ABIERTOS,
            )
        ),

        # ----------------------------------
        # Asignacion de responsables
        # ----------------------------------

        alertas_sin_asignar=Count(
            'id',
            filter=Q(
                responsable__isnull=True,
                estado__in=ESTADOS_ABIERTOS,
            )
        ),

        alertas_asignadas=Count(
            'id',
            filter=Q(
                responsable__isnull=False,
                estado__in=ESTADOS_ABIERTOS,
            )
        ),

        # ----------------------------------
        # Usuarios y direcciones IP
        # ----------------------------------

        usuarios_afectados=Count(
            'usuario_afectado_id',
            distinct=True,
        ),

        direcciones_ip=Count(
            'direccion_ip',
            distinct=True,
        ),

        alertas_sin_usuario_identificado=Count(
            'id',
            filter=Q(
                usuario_afectado__isnull=True
            )
        ),

        # ----------------------------------
        # Reglas que generaron alertas
        # ----------------------------------

        reglas_con_alertas=Count(
            'regla_id',
            distinct=True,
        ),

        # ----------------------------------
        # Tiempo promedio de resolucion
        # ----------------------------------

        tiempo_promedio_resolucion=Avg(
            ExpressionWrapper(
                F('fecha_cierre')
                - F('fecha_deteccion'),
                output_field=DurationField(),
            ),
            filter=Q(
                estado=EstadoAlerta.RESUELTA,
                fecha_cierre__isnull=False,
                fecha_cierre__gte=F(
                    'fecha_deteccion'
                ),
            )
        ),

    )

    total = indicadores['total_alertas']

    # ======================================
    # INDICADORES DERIVADOS
    # ======================================

    indicadores['alertas_prioritarias'] = (
        indicadores['alertas_criticas_abiertas']
        + indicadores['alertas_altas_abiertas']
    )

    indicadores['porcentaje_resolucion'] = (
        calcular_porcentaje(
            indicadores['alertas_resueltas'],
            total,
        )
    )

    indicadores['porcentaje_cierre'] = (
        calcular_porcentaje(
            indicadores['alertas_cerradas'],
            total,
        )
    )

    indicadores['porcentaje_abiertas'] = (
        calcular_porcentaje(
            indicadores['alertas_abiertas'],
            total,
        )
    )

    indicadores['porcentaje_descartadas'] = (
        calcular_porcentaje(
            indicadores['alertas_descartadas'],
            total,
        )
    )

    indicadores['porcentaje_asignacion'] = (
        calcular_porcentaje(
            indicadores['alertas_asignadas'],
            indicadores['alertas_abiertas'],
        )
    )

    indicadores['porcentaje_criticas'] = (
        calcular_porcentaje(
            indicadores['alertas_criticas'],
            total,
        )
    )

    indicadores['porcentaje_altas'] = (
        calcular_porcentaje(
            indicadores['alertas_altas'],
            total,
        )
    )

    indicadores['porcentaje_medias'] = (
        calcular_porcentaje(
            indicadores['alertas_medias'],
            total,
        )
    )

    indicadores['porcentaje_bajas'] = (
        calcular_porcentaje(
            indicadores['alertas_bajas'],
            total,
        )
    )

    # ======================================
    # TIEMPO PROMEDIO EN HORAS
    # ======================================

    tiempo_promedio = indicadores.pop(
        'tiempo_promedio_resolucion'
    )

    if tiempo_promedio is not None:

        indicadores[
            'tiempo_promedio_resolucion_horas'
        ] = round(
            tiempo_promedio.total_seconds()
            / 3600,
            2
        )

    else:

        indicadores[
            'tiempo_promedio_resolucion_horas'
        ] = None

    return indicadores


# ==========================================
# DISTRIBUCION POR CRITICIDAD
# ==========================================

def obtener_distribucion_criticidad(queryset):

    registros = queryset.order_by().values(
        'criticidad'
    ).annotate(
        cantidad=Count('id')
    )

    cantidades = {
        registro['criticidad']: registro['cantidad']
        for registro in registros
    }

    total = sum(cantidades.values())

    return [
        {
            'codigo': codigo,
            'nombre': nombre,
            'cantidad': cantidades.get(codigo, 0),
            'porcentaje': calcular_porcentaje(
                cantidades.get(codigo, 0),
                total,
            ),
        }
        for codigo, nombre in Criticidad.choices
    ]


# ==========================================
# DISTRIBUCION POR ESTADO
# ==========================================

def obtener_distribucion_estados(queryset):

    registros = queryset.order_by().values(
        'estado'
    ).annotate(
        cantidad=Count('id')
    )

    cantidades = {
        registro['estado']: registro['cantidad']
        for registro in registros
    }

    total = sum(cantidades.values())

    return [
        {
            'codigo': codigo,
            'nombre': nombre,
            'cantidad': cantidades.get(codigo, 0),
            'porcentaje': calcular_porcentaje(
                cantidades.get(codigo, 0),
                total,
            ),
        }
        for codigo, nombre in EstadoAlerta.choices
    ]


# ==========================================
# DISTRIBUCION POR REGLA DE DETECCION
# ==========================================

def obtener_distribucion_reglas(queryset):

    return list(
        queryset.order_by().values(
            'regla__codigo',
            'regla__nombre',
        ).annotate(
            cantidad=Count('id')
        ).order_by(
            '-cantidad',
            'regla__nombre',
        )
    )


# ==========================================
# USUARIOS CON MAYOR CANTIDAD DE ALERTAS
# ==========================================

def obtener_usuarios_con_alertas(
    queryset,
    limite=10,
):

    return list(
        queryset.filter(
            usuario_afectado__isnull=False
        ).order_by().values(
            'usuario_afectado_id',
            'usuario_afectado__username',
        ).annotate(
            cantidad=Count('id')
        ).order_by(
            '-cantidad',
            'usuario_afectado__username',
        )[:limite]
    )


# ==========================================
# DIRECCIONES IP CON MAYOR CANTIDAD DE ALERTAS
# ==========================================

def obtener_ips_con_alertas(
    queryset,
    limite=10,
):

    return list(
        queryset.filter(
            direccion_ip__isnull=False
        ).order_by().values(
            'direccion_ip'
        ).annotate(
            cantidad=Count('id')
        ).order_by(
            '-cantidad',
            'direccion_ip',
        )[:limite]
    )