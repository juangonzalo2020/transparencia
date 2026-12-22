import logging

from datetime import timedelta

from django.db import transaction
from django.db.models import Min, Max, Sum

from auditoria.models import EventoAuditoria

from monitoreo.models import (
    ReglaDeteccion,
    AlertaSeguridad,
    AlertaEvento,
    ActuacionAlerta,
    EstadoAlerta,
)

from monitoreo.constantes import (
    ESTADOS_ALERTAS_ABIERTAS,
    ESTADOS_ALERTAS_CERRADAS,
)

from monitoreo.utilidades import (
    limpiar_texto,
    normalizar_ip,
    obtener_detalles_evento,
    normalizar_id,
)


logger = logging.getLogger(__name__)


# ==========================================
# RESULTADOS DEL PROCESAMIENTO
# ==========================================

RESULTADO_CREADA = 'CREADA'

RESULTADO_ACTUALIZADA = 'ACTUALIZADA'

RESULTADO_DUPLICADA = 'DUPLICADA'

RESULTADO_OMITIDA = 'OMITIDA'


# ==========================================
# VALIDAR EVIDENCIAS
# ==========================================

def obtener_eventos_validos(deteccion):

    identificadores = set()

    for valor in deteccion.eventos_ids:

        identificador = normalizar_id(valor)

        if identificador is None:

            raise ValueError(
                'Identificador de evidencia inválido.'
            )

        identificadores.add(identificador)

    if not identificadores:

        raise ValueError(
            'La detección no contiene evidencias.'
        )

    if (
        deteccion.evento_disparador_id
        not in identificadores
    ):

        raise ValueError(
            'El evento disparador no está incluido.'
        )

    eventos = list(

        EventoAuditoria.objects.filter(
            pk__in=identificadores
        ).order_by(
            'fecha_evento',
            'pk'
        )

    )

    if len(eventos) != len(identificadores):

        raise ValueError(
            'No se encontraron todas las evidencias.'
        )

    return eventos


# ==========================================
# IDENTIFICAR USUARIO AFECTADO
# ==========================================

def obtener_usuario_afectado(regla, evento):

    from django.contrib.auth import get_user_model

    Usuario = get_user_model()

    usuario_id = evento.usuario_id

    nombre_usuario = evento.nombre_usuario

    if regla.tipo == (
        ReglaDeteccion.Tipo.ELEVACION_PRIVILEGIOS
    ):

        detalles = obtener_detalles_evento(evento)

        usuario_id = normalizar_id(
            detalles.get('usuario_id')
        )

        nombre_usuario = limpiar_texto(
            detalles.get('usuario_afectado'),
            150
        )

    if usuario_id:

        usuario = Usuario.objects.filter(
            pk=usuario_id
        ).first()

        if usuario is not None:

            return (
                usuario.pk,
                limpiar_texto(
                    usuario.username,
                    150
                )
            )

    return (
        None,
        limpiar_texto(nombre_usuario, 150)
    )


# ==========================================
# REGISTRAR ACTUACIONES AUTOMATICAS
# ==========================================

def registrar_actuacion_automatica(
    alerta,
    tipo,
    descripcion,
    detalles=None,
    estado_anterior='',
    estado_nuevo=''
):

    return ActuacionAlerta.objects.create(

        alerta=alerta,

        funcionario=None,

        tipo=tipo,

        descripcion=limpiar_texto(
            descripcion,
            2000
        ),

        estado_anterior=estado_anterior,

        estado_nuevo=estado_nuevo,

        detalles=detalles or {},

    )


# ==========================================
# VINCULAR NUEVAS EVIDENCIAS
# ==========================================

def vincular_evidencias(alerta, eventos):

    identificadores = [
        evento.pk
        for evento in eventos
    ]

    existentes = set(

        AlertaEvento.objects.filter(

            alerta=alerta,

            evento_id__in=identificadores

        ).values_list(
            'evento_id',
            flat=True
        )

    )

    nuevas = [

        AlertaEvento(

            alerta=alerta,

            evento_id=evento.pk

        )

        for evento in eventos

        if evento.pk not in existentes

    ]

    if nuevas:

        AlertaEvento.objects.bulk_create(
            nuevas,
            batch_size=1000
        )

    return len(nuevas)


# ==========================================
# RECALCULAR INDICADORES DE ALERTA
# ==========================================

def actualizar_indicadores_alerta(alerta):

    evidencias = EventoAuditoria.objects.filter(

        vinculos_monitoreo__alerta_id=alerta.pk

    )

    indicadores = evidencias.aggregate(

        fecha_primera=Min('fecha_evento'),

        fecha_ultima=Max('fecha_evento'),

        total_registros=Sum('cantidad_registros'),

    )

    alerta.cantidad_eventos = evidencias.count()

    alerta.fecha_primer_evento = (
        indicadores['fecha_primera']
    )

    alerta.fecha_ultimo_evento = (
        indicadores['fecha_ultima']
    )

    if alerta.regla.tipo in (

        ReglaDeteccion.Tipo.EXPORTACION_REITERADA,

        ReglaDeteccion.Tipo.EXPORTACION_MASIVA,

    ):

        alerta.cantidad_registros = (
            indicadores['total_registros']
        )

    else:

        alerta.cantidad_registros = None

    alerta.save(

        update_fields=[

            'cantidad_eventos',

            'cantidad_registros',

            'fecha_primer_evento',

            'fecha_ultimo_evento',

            'fecha_actualizacion',

        ]

    )


# ==========================================
# PROCESAR UNA DETECCION
# ==========================================

@transaction.atomic
def procesar_deteccion(deteccion):

    # Bloqueo de la regla para serializar
    # las operaciones del mismo detector.

    regla = (

        ReglaDeteccion.objects

        .select_for_update()

        .get(pk=deteccion.regla_id)

    )

    if not regla.activa:

        return RESULTADO_OMITIDA, None

    if regla.codigo != deteccion.codigo_regla:

        raise ValueError(
            'La detección no corresponde a la regla.'
        )

    eventos = obtener_eventos_validos(
        deteccion
    )

    disparador = next(

        evento

        for evento in eventos

        if evento.pk == (
            deteccion.evento_disparador_id
        )

    )

    # Evitar reprocesar eventos disparadores
    # pertenecientes a alertas cerradas.

    alerta_cerrada = (

        AlertaSeguridad.objects.filter(

            regla=regla,

            clave_agrupacion=(
                deteccion.clave_agrupacion
            ),

            estado__in=ESTADOS_ALERTAS_CERRADAS,

            evidencias__evento_id=disparador.pk,

        ).first()

    )

    if alerta_cerrada is not None:

        return (
            RESULTADO_DUPLICADA,
            alerta_cerrada.pk
        )

    # Buscar una alerta abierta para el grupo.

    alerta = (

        AlertaSeguridad.objects

        .select_for_update()

        .filter(

            regla=regla,

            clave_agrupacion=(
                deteccion.clave_agrupacion
            ),

            estado__in=ESTADOS_ALERTAS_ABIERTAS,

        )

        .first()

    )

    # ======================================
    # ACTUALIZAR ALERTA EXISTENTE
    # ======================================

    if alerta is not None:

        # Excluir evidencias ya utilizadas
        # por alertas cerradas del mismo grupo.

        eventos_cerrados = set(

            AlertaEvento.objects.filter(

                alerta__regla=regla,

                alerta__clave_agrupacion=(
                    deteccion.clave_agrupacion
                ),

                alerta__estado__in=(
                    ESTADOS_ALERTAS_CERRADAS
                ),

                evento_id__in=[
                    evento.pk
                    for evento in eventos
                ],

            ).values_list(
                'evento_id',
                flat=True
            )

        )

        eventos_nuevos = [

            evento

            for evento in eventos

            if evento.pk not in eventos_cerrados

        ]

        cantidad_nuevas = vincular_evidencias(
            alerta,
            eventos_nuevos
        )

        if cantidad_nuevas == 0:

            return (
                RESULTADO_DUPLICADA,
                alerta.pk
            )

        actualizar_indicadores_alerta(alerta)

        registrar_actuacion_automatica(

            alerta=alerta,

            tipo=ActuacionAlerta.Tipo.ACTUALIZACION,

            descripcion=(
                'Se incorporaron nuevas evidencias '
                'a la alerta existente.'
            ),

            detalles={

                'nuevas_evidencias': cantidad_nuevas,

                'total_eventos': (
                    alerta.cantidad_eventos
                ),

                'evento_disparador_id': (
                    disparador.pk
                ),

            },

        )

        return (
            RESULTADO_ACTUALIZADA,
            alerta.pk
        )

    # ======================================
    # VALIDAR HUELLA EXISTENTE
    # ======================================

    alerta_existente = (

        AlertaSeguridad.objects.filter(

            huella=deteccion.huella

        ).first()

    )

    if alerta_existente is not None:

        return (
            RESULTADO_DUPLICADA,
            alerta_existente.pk
        )

    # ======================================
    # CONTROL DE REPETICION
    # ======================================

    ultima_cerrada = (

        AlertaSeguridad.objects.filter(

            regla=regla,

            clave_agrupacion=(
                deteccion.clave_agrupacion
            ),

            estado__in=ESTADOS_ALERTAS_CERRADAS,

        ).order_by(
            '-fecha_cierre',
            '-pk'
        ).first()

    )

    if ultima_cerrada is not None:

        intervalo = timedelta(

            minutes=(
                regla.intervalo_repeticion_minutos
            )

        )

        fecha_limite = (
            ultima_cerrada.fecha_cierre
            + intervalo
        )

        if disparador.fecha_evento < fecha_limite:

            return (
                RESULTADO_OMITIDA,
                ultima_cerrada.pk
            )

        # No reutilizar eventos anteriores
        # al cierre del incidente precedente.

        eventos = [

            evento

            for evento in eventos

            if evento.fecha_evento > (
                ultima_cerrada.fecha_cierre
            )

        ]

        if not eventos:

            return RESULTADO_OMITIDA, None

        if regla.tipo != (
            ReglaDeteccion.Tipo.EXPORTACION_MASIVA
        ):

            if len(eventos) < regla.umbral:

                return RESULTADO_OMITIDA, None

    # ======================================
    # CREAR NUEVA ALERTA
    # ======================================

    usuario_id, nombre_usuario = (
        obtener_usuario_afectado(
            regla,
            disparador
        )
    )

    alerta = AlertaSeguridad.objects.create(

        regla=regla,

        titulo=limpiar_texto(
            deteccion.titulo,
            250
        ),

        descripcion=limpiar_texto(
            deteccion.descripcion,
            2000
        ),

        criticidad=regla.criticidad,

        estado=EstadoAlerta.NUEVA,

        usuario_afectado_id=usuario_id,

        nombre_usuario=nombre_usuario,

        direccion_ip=normalizar_ip(
            deteccion.direccion_ip
        ),

        clave_agrupacion=(
            deteccion.clave_agrupacion
        ),

        huella=deteccion.huella,

        cantidad_eventos=len(eventos),

        cantidad_registros=(
            deteccion.cantidad_registros
        ),

        fecha_primer_evento=(
            eventos[0].fecha_evento
        ),

        fecha_ultimo_evento=(
            eventos[-1].fecha_evento
        ),

        detalles={

            'codigo_regla': regla.codigo,

            'tipo_regla': regla.tipo,

            'umbral': regla.umbral,

            'ventana_minutos': (
                regla.ventana_minutos
            ),

            'evento_disparador_id': (
                disparador.pk
            ),

            'actor_usuario_id': (
                disparador.usuario_id
            ),

            'origen': 'MOTOR_MONITOREO',

        },

    )

    cantidad_evidencias = vincular_evidencias(
        alerta,
        eventos
    )

    actualizar_indicadores_alerta(alerta)

    registrar_actuacion_automatica(

        alerta=alerta,

        tipo=ActuacionAlerta.Tipo.DETECCION,

        descripcion=(
            'Alerta generada automáticamente '
            'por el motor de monitoreo.'
        ),

        estado_nuevo=EstadoAlerta.NUEVA,

        detalles={

            'codigo_regla': regla.codigo,

            'cantidad_evidencias': (
                cantidad_evidencias
            ),

            'evento_disparador_id': (
                disparador.pk
            ),

        },

    )

    return RESULTADO_CREADA, alerta.pk