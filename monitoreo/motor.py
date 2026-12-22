import logging

from datetime import timedelta

from django.db import connection, transaction
from django.utils import timezone

from auditoria.models import EventoAuditoria

from monitoreo.models import (
    ReglaDeteccion,
    ControlMonitoreo,
)

from monitoreo.constantes import (
    CODIGO_MOTOR,
    TAMANO_LOTE_EVENTOS,
    SOLAPAMIENTO_MINUTOS,
    VENTANA_MAXIMA_MINUTOS,
    CLAVE_BLOQUEO_POSTGRESQL,
)

from monitoreo.detectores import (
    DETECTORES,
    evaluar_regla,
)

from monitoreo.servicios import (
    procesar_deteccion,
    RESULTADO_CREADA,
    RESULTADO_ACTUALIZADA,
    RESULTADO_DUPLICADA,
    RESULTADO_OMITIDA,
)

from monitoreo.utilidades import (
    obtener_error_seguro,
    validar_ventana_minutos,
    validar_umbral,
)


logger = logging.getLogger(__name__)


# ==========================================
# LIMITES DEL PROCESAMIENTO
# ==========================================

MAXIMO_EVENTOS_EJECUCION = 50000

PERIODO_INICIAL_MINUTOS = 60


# ==========================================
# BLOQUEO POSTGRESQL
# ==========================================

def obtener_bloqueo():

    if connection.vendor != 'postgresql':

        raise RuntimeError(
            'El motor requiere PostgreSQL.'
        )

    with connection.cursor() as cursor:

        cursor.execute(
            'SELECT pg_try_advisory_lock(%s)',
            [CLAVE_BLOQUEO_POSTGRESQL]
        )

        return bool(cursor.fetchone()[0])


def liberar_bloqueo():

    with connection.cursor() as cursor:

        cursor.execute(
            'SELECT pg_advisory_unlock(%s)',
            [CLAVE_BLOQUEO_POSTGRESQL]
        )

        return bool(cursor.fetchone()[0])


# ==========================================
# ESTADISTICAS DE EJECUCION
# ==========================================

def crear_resultado():

    return {

        'estado': 'PENDIENTE',

        'reglas_activas': 0,

        'reglas_procesadas': 0,

        'eventos_consultados': 0,

        'eventos_procesados': 0,

        'detecciones': 0,

        'alertas_creadas': 0,

        'alertas_actualizadas': 0,

        'detecciones_duplicadas': 0,

        'detecciones_omitidas': 0,

        'errores': 0,

        'detalle_errores': [],

        'duracion_segundos': 0,

    }


# ==========================================
# CONTROL DE EJECUCION
# ==========================================

@transaction.atomic
def iniciar_control():

    control, _ = (
        ControlMonitoreo.objects
        .select_for_update()
        .get_or_create(codigo=CODIGO_MOTOR)
    )

    control.en_ejecucion = True

    control.fecha_inicio_ejecucion = (
        timezone.now()
    )

    control.ultima_ejecucion = (
        control.fecha_inicio_ejecucion
    )

    control.ultimo_error = ''

    control.save(

        update_fields=[

            'en_ejecucion',

            'fecha_inicio_ejecucion',

            'ultima_ejecucion',

            'ultimo_error',

            'fecha_actualizacion',

        ]

    )

    return control


# ==========================================
# OBTENER REGLAS ACTIVAS
# ==========================================

def obtener_reglas_activas():

    return list(

        ReglaDeteccion.objects.filter(

            activa=True

        ).order_by('codigo')

    )


# ==========================================
# VALIDAR REGLAS
# ==========================================

def validar_regla(regla):

    validar_umbral(regla.umbral)

    validar_ventana_minutos(
        regla.ventana_minutos
    )

    if not isinstance(
        regla.configuracion,
        dict
    ):

        raise ValueError(
            'Configuracion de regla invalida.'
        )

    if regla.tipo not in DETECTORES:

        raise NotImplementedError(
            'Detector no disponible.'
        )


# ==========================================
# CALCULAR PERIODO DE PROCESAMIENTO
# ==========================================

def calcular_periodo(
    control,
    reglas,
    fecha_fin,
    desde=None
):

    if desde is not None:

        if timezone.is_naive(desde):

            raise ValueError(
                'La fecha inicial requiere zona horaria.'
            )

        fecha_inicio = desde

    elif control.ultimo_procesamiento_exitoso:

        fecha_inicio = (

            control.ultimo_procesamiento_exitoso

            - timedelta(
                minutes=SOLAPAMIENTO_MINUTOS
            )

        )

    else:

        fecha_inicio = (

            fecha_fin

            - timedelta(
                minutes=PERIODO_INICIAL_MINUTOS
            )

        )

    if fecha_inicio > fecha_fin:

        raise ValueError(
            'Periodo de procesamiento invalido.'
        )

    ventana_maxima = max(

        (
            validar_ventana_minutos(
                regla.ventana_minutos
            )

            for regla in reglas

        ),

        default=1

    )

    fecha_contexto = (

        fecha_inicio

        - timedelta(
            minutes=ventana_maxima
        )

    )

    return fecha_inicio, fecha_contexto


# ==========================================
# CONSULTAR EVENTOS DE AUDITORIA
# ==========================================

def obtener_eventos(
    fecha_contexto,
    fecha_fin
):

    queryset = (

        EventoAuditoria.objects.filter(

            fecha_evento__gte=fecha_contexto,

            fecha_evento__lte=fecha_fin,

        ).order_by(

            'fecha_evento',

            'pk',

        )

    )

    eventos = []

    for evento in queryset.iterator(

        chunk_size=TAMANO_LOTE_EVENTOS

    ):

        eventos.append(evento)

        if len(eventos) > (
            MAXIMO_EVENTOS_EJECUCION
        ):

            raise RuntimeError(
                'Limite de eventos por ejecucion superado.'
            )

    return eventos


# ==========================================
# REGISTRAR RESULTADO DE DETECCION
# ==========================================

def contabilizar_deteccion(
    resultado,
    estado
):

    resultado['detecciones'] += 1

    if estado == RESULTADO_CREADA:

        resultado['alertas_creadas'] += 1

    elif estado == RESULTADO_ACTUALIZADA:

        resultado['alertas_actualizadas'] += 1

    elif estado == RESULTADO_DUPLICADA:

        resultado['detecciones_duplicadas'] += 1

    elif estado == RESULTADO_OMITIDA:

        resultado['detecciones_omitidas'] += 1

    else:

        raise ValueError(
            'Resultado de deteccion desconocido.'
        )


# ==========================================
# PROCESAR UNA REGLA
# ==========================================

def procesar_regla(
    regla,
    eventos,
    fecha_inicio,
    resultado
):

    validar_regla(regla)

    for deteccion in evaluar_regla(
        regla,
        eventos
    ):

        # Los eventos anteriores al periodo
        # sirven como contexto temporal.

        if deteccion.fecha_ultimo_evento < (
            fecha_inicio
        ):

            continue

        estado, alerta_id = (
            procesar_deteccion(deteccion)
        )

        contabilizar_deteccion(
            resultado,
            estado
        )

    resultado['reglas_procesadas'] += 1


# ==========================================
# REGISTRAR ERRORES SEGUROS
# ==========================================

def registrar_error(
    resultado,
    error,
    codigo_regla=None
):

    error_seguro = obtener_error_seguro(
        error
    )

    resultado['errores'] += 1

    resultado['detalle_errores'].append({

        'regla': codigo_regla,

        'error': error_seguro,

    })

    logger.error(

        'Error de monitoreo. Regla=%s Tipo=%s',

        codigo_regla or CODIGO_MOTOR,

        error_seguro,

    )


# ==========================================
# FINALIZAR CONTROL DE EJECUCION
# ==========================================

@transaction.atomic
def finalizar_control(
    resultado,
    fecha_fin,
    eventos,
    avanzar_control=True
):

    control = (

        ControlMonitoreo.objects

        .select_for_update()

        .get(codigo=CODIGO_MOTOR)

    )

    control.en_ejecucion = False

    control.eventos_procesados += (
        resultado['eventos_procesados']
    )

    control.alertas_generadas += (
        resultado['alertas_creadas']
    )

    control.errores += resultado['errores']

    if resultado['errores'] == 0:

        control.ultimo_error = ''

        if avanzar_control:

            control.ultimo_procesamiento_exitoso = (
                fecha_fin
            )

            if eventos:

                ultimo = eventos[-1]

                control.ultimo_evento_id = max(

                    control.ultimo_evento_id,

                    max(
                        evento.pk
                        for evento in eventos
                    ),

                )

                if (

                    control.ultima_fecha_evento
                    is None

                    or ultimo.fecha_evento
                    > control.ultima_fecha_evento

                ):

                    control.ultima_fecha_evento = (
                        ultimo.fecha_evento
                    )

    else:

        control.ultimo_error = (

            resultado['detalle_errores'][-1]['error']

        )[:250]

    control.save()


# ==========================================
# MOTOR PRINCIPAL
# ==========================================

def ejecutar_motor(desde=None):

    inicio = timezone.now()

    resultado = crear_resultado()

    bloqueo = False

    control_iniciado = False

    eventos = []

    try:

        bloqueo = obtener_bloqueo()

        if not bloqueo:

            resultado['estado'] = (
                'EJECUCION_EN_CURSO'
            )

            return resultado

        control = iniciar_control()

        control_iniciado = True

        reglas = obtener_reglas_activas()

        resultado['reglas_activas'] = len(
            reglas
        )

        if not reglas:

            resultado['estado'] = (
                'SIN_REGLAS_ACTIVAS'
            )

            return resultado

        fecha_fin = timezone.now()

        fecha_inicio, fecha_contexto = (
            calcular_periodo(

                control=control,

                reglas=reglas,

                fecha_fin=fecha_fin,

                desde=desde,

            )
        )

        eventos = obtener_eventos(

            fecha_contexto,

            fecha_fin,

        )

        resultado['eventos_consultados'] = len(
            eventos
        )

        resultado['eventos_procesados'] = sum(

            1

            for evento in eventos

            if evento.fecha_evento >= fecha_inicio

        )

        for regla in reglas:

            try:

                procesar_regla(

                    regla=regla,

                    eventos=eventos,

                    fecha_inicio=fecha_inicio,

                    resultado=resultado,

                )

            except Exception as error:

                registrar_error(

                    resultado,

                    error,

                    codigo_regla=regla.codigo,

                )

        if resultado['errores']:

            resultado['estado'] = (
                'COMPLETADO_CON_ERRORES'
            )

        else:

            resultado['estado'] = 'EXITOSO'

    except Exception as error:

        registrar_error(

            resultado,

            error,

        )

        resultado['estado'] = 'FALLIDO'

    finally:

        try:

            if control_iniciado:

                finalizar_control(

                    resultado=resultado,

                    fecha_fin=locals().get(
                        'fecha_fin',
                        inicio
                    ),

                    eventos=eventos,

                    avanzar_control=(

                        desde is None

                        and resultado['estado']
                        == 'EXITOSO'

                    ),

                )

        except Exception as error:

            registrar_error(
                resultado,
                error
            )

            resultado['estado'] = 'FALLIDO'

        finally:

            if bloqueo:

                try:

                    if not liberar_bloqueo():

                        raise RuntimeError(
                            'Bloqueo no liberado.'
                        )

                except Exception as error:

                    registrar_error(
                        resultado,
                        error
                    )

                    resultado['estado'] = (
                        'FALLIDO'
                    )

                    connection.close()

            resultado['duracion_segundos'] = round(

                (
                    timezone.now() - inicio
                ).total_seconds(),

                3

            )

    return resultado