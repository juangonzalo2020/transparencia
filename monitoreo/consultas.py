from datetime import date, datetime, time, timedelta
from ipaddress import ip_address
from uuid import UUID

from django.db.models import Q, Count
from django.utils import timezone

from .models import (
    AlertaSeguridad,
    AlertaEvento,
    ActuacionAlerta,
    ReglaDeteccion,
    ControlMonitoreo,
    Criticidad,
    EstadoAlerta,
)

from .constantes import CODIGO_MOTOR


# ==========================================
# CONFIGURACION GENERAL
# ==========================================

DIAS_CONSULTA_PREDETERMINADA = 30

ESTADOS_ABIERTOS = (
    EstadoAlerta.NUEVA,
    EstadoAlerta.EN_REVISION,
    EstadoAlerta.EN_ATENCION,
)

ESTADOS_CERRADOS = (
    EstadoAlerta.RESUELTA,
    EstadoAlerta.DESCARTADA,
)


# ==========================================
# VALIDACION DE PARAMETROS
# ==========================================

def obtener_filtros(parametros):

    hoy = timezone.localdate()

    filtros = {
        'fecha_desde': hoy - timedelta(
            days=DIAS_CONSULTA_PREDETERMINADA - 1
        ),
        'fecha_hasta': hoy,
        'criticidad': '',
        'estado': '',
        'regla': '',
        'usuario': '',
        'direccion_ip': '',
        'responsable': '',
        'codigo': '',
        'errores': [],
    }

    errores = filtros['errores']

    # --------------------------------------
    # Fechas
    # --------------------------------------

    for campo in ('fecha_desde', 'fecha_hasta'):

        if campo not in parametros:
            continue

        valor = str(
            parametros.get(campo, '')
        ).strip()

        if not valor:

            filtros[campo] = None
            continue

        try:

            fecha = date.fromisoformat(valor)

            if fecha >= date.max:
                raise ValueError

            filtros[campo] = fecha

        except (ValueError, OverflowError):

            errores.append(
                f'El campo {campo} contiene '
                'una fecha no válida.'
            )

    if (
        filtros['fecha_desde']
        and filtros['fecha_hasta']
        and filtros['fecha_desde']
        > filtros['fecha_hasta']
    ):

        errores.append(
            'La fecha inicial no puede ser '
            'posterior a la fecha final.'
        )

    # --------------------------------------
    # Criticidad
    # --------------------------------------

    criticidad = str(
        parametros.get('criticidad', '')
    ).strip().upper()

    if criticidad:

        if criticidad in Criticidad.values:

            filtros['criticidad'] = criticidad

        else:

            errores.append(
                'La criticidad seleccionada '
                'no es válida.'
            )

    # --------------------------------------
    # Estado
    # --------------------------------------

    estado = str(
        parametros.get('estado', '')
    ).strip().upper()

    if estado:

        if estado in EstadoAlerta.values:

            filtros['estado'] = estado

        else:

            errores.append(
                'El estado seleccionado '
                'no es válido.'
            )

    # --------------------------------------
    # Regla de deteccion
    # --------------------------------------

    regla = str(
        parametros.get('regla', '')
    ).strip()

    if regla:

        if (
            len(regla) <= 100
            and ReglaDeteccion.objects.filter(
                codigo=regla
            ).exists()
        ):

            filtros['regla'] = regla

        else:

            errores.append(
                'La regla de detección '
                'seleccionada no es válida.'
            )

    # --------------------------------------
    # Usuario y responsable
    # --------------------------------------

    for campo in ('usuario', 'responsable'):

        valor = str(
            parametros.get(campo, '')
        ).strip()

        if len(valor) > 150 or '\x00' in valor:

            errores.append(
                f'El campo {campo} contiene '
                'un valor no válido.'
            )

        else:

            filtros[campo] = valor

    # --------------------------------------
    # Direccion IP
    # --------------------------------------

    direccion_ip = str(
        parametros.get('direccion_ip', '')
    ).strip()

    if direccion_ip:

        try:

            if len(direccion_ip) > 45 or '%' in direccion_ip:
                raise ValueError

            direccion = ip_address(direccion_ip)

            if getattr(
                direccion,
                'ipv4_mapped',
                None
            ):

                direccion = direccion.ipv4_mapped

            filtros['direccion_ip'] = str(direccion)

        except ValueError:

            errores.append(
                'La dirección IP ingresada '
                'no es válida.'
            )

    # --------------------------------------
    # Codigo de alerta
    # --------------------------------------

    codigo = str(
        parametros.get('codigo', '')
    ).strip()

    if codigo:

        try:

            if len(codigo) > 36:
                raise ValueError

            filtros['codigo'] = str(UUID(codigo))

        except ValueError:

            errores.append(
                'El código de alerta ingresado '
                'no es un UUID válido.'
            )

    return filtros


# ==========================================
# CONSULTA PRINCIPAL DE ALERTAS
# ==========================================

def consultar_alertas(filtros):

    queryset = AlertaSeguridad.objects.select_related(
        'regla',
        'usuario_afectado',
        'responsable',
    )

    if filtros.get('errores'):

        return queryset.none()

    zona_horaria = timezone.get_current_timezone()

    # --------------------------------------
    # Periodo de deteccion
    # --------------------------------------

    if filtros.get('fecha_desde'):

        fecha_inicio = timezone.make_aware(
            datetime.combine(
                filtros['fecha_desde'],
                time.min
            ),
            zona_horaria
        )

        queryset = queryset.filter(
            fecha_deteccion__gte=fecha_inicio
        )

    if filtros.get('fecha_hasta'):

        fecha_fin = timezone.make_aware(
            datetime.combine(
                filtros['fecha_hasta']
                + timedelta(days=1),
                time.min
            ),
            zona_horaria
        )

        queryset = queryset.filter(
            fecha_deteccion__lt=fecha_fin
        )

    # --------------------------------------
    # Criticidad y estado
    # --------------------------------------

    if filtros.get('criticidad'):

        queryset = queryset.filter(
            criticidad=filtros['criticidad']
        )

    if filtros.get('estado'):

        queryset = queryset.filter(
            estado=filtros['estado']
        )

    # --------------------------------------
    # Regla de deteccion
    # --------------------------------------

    if filtros.get('regla'):

        queryset = queryset.filter(
            regla__codigo=filtros['regla']
        )

    # --------------------------------------
    # Usuario afectado
    # --------------------------------------

    if filtros.get('usuario'):

        usuario = filtros['usuario']

        queryset = queryset.filter(
            Q(nombre_usuario__icontains=usuario)
            |
            Q(
                usuario_afectado__username__icontains=usuario
            )
            |
            Q(
                usuario_afectado__first_name__icontains=usuario
            )
            |
            Q(
                usuario_afectado__last_name__icontains=usuario
            )
        )

    # --------------------------------------
    # Direccion IP
    # --------------------------------------

    if filtros.get('direccion_ip'):

        queryset = queryset.filter(
            direccion_ip=filtros['direccion_ip']
        )

    # --------------------------------------
    # Responsable asignado
    # --------------------------------------

    if filtros.get('responsable'):

        responsable = filtros['responsable']

        queryset = queryset.filter(
            Q(
                responsable__username__icontains=responsable
            )
            |
            Q(
                responsable__first_name__icontains=responsable
            )
            |
            Q(
                responsable__last_name__icontains=responsable
            )
        )

    # --------------------------------------
    # Codigo de alerta
    # --------------------------------------

    if filtros.get('codigo'):

        queryset = queryset.filter(
            codigo=filtros['codigo']
        )

    return queryset.order_by(
        '-fecha_deteccion',
        '-id'
    )


# ==========================================
# CATALOGOS PARA FILTROS
# ==========================================

def obtener_catalogos():

    reglas = list(
        ReglaDeteccion.objects.order_by(
            'nombre'
        ).values(
            'codigo',
            'nombre',
            'activa',
        )
    )

    return {
        'criticidades': list(
            Criticidad.choices
        ),
        'estados': list(
            EstadoAlerta.choices
        ),
        'reglas': reglas,
    }


# ==========================================
# ESTADO GENERAL DE LAS REGLAS
# ==========================================

def obtener_estado_reglas():

    queryset = ReglaDeteccion.objects.all()

    indicadores = queryset.aggregate(

        total_reglas=Count('id'),

        reglas_activas=Count(
            'id',
            filter=Q(activa=True)
        ),

        reglas_inactivas=Count(
            'id',
            filter=Q(activa=False)
        ),

        reglas_con_notificacion=Count(
            'id',
            filter=Q(
                activa=True,
                notificar=True
            )
        ),

    )

    reglas = list(
        queryset.order_by(
            '-activa',
            'nombre'
        ).values(
            'id',
            'codigo',
            'nombre',
            'tipo',
            'criticidad',
            'umbral',
            'ventana_minutos',
            'intervalo_repeticion_minutos',
            'activa',
            'notificar',
            'fecha_actualizacion',
        )
    )

    return {
        **indicadores,
        'reglas': reglas,
    }


# ==========================================
# ESTADO DEL MOTOR DE MONITOREO
# ==========================================

def obtener_estado_motor():

    control = ControlMonitoreo.objects.filter(
        codigo=CODIGO_MOTOR
    ).first()

    if control is None:

        return {
            'disponible': False,
            'estado': 'NO_CONFIGURADO',
            'ultima_ejecucion': None,
            'ultimo_procesamiento_exitoso': None,
            'ultima_fecha_evento': None,
            'fecha_inicio_ejecucion': None,
            'en_ejecucion': False,
            'ultimo_evento_id': 0,
            'eventos_procesados': 0,
            'alertas_generadas': 0,
            'errores': 0,
            'ultimo_error': '',
        }

    if control.en_ejecucion:

        estado = 'EJECUCION_REGISTRADA'

    elif control.ultima_ejecucion is None:

        estado = 'SIN_EJECUCIONES'

    elif control.ultimo_error:

        estado = 'CON_ERRORES'

    elif control.ultimo_procesamiento_exitoso is None:

        estado = 'SIN_PROCESAMIENTO_EXITOSO'

    else:

        estado = 'SIN_ERROR_REGISTRADO'

    return {
        'disponible': True,
        'estado': estado,
        'ultima_ejecucion': (
            control.ultima_ejecucion
        ),
        'ultimo_procesamiento_exitoso': (
            control.ultimo_procesamiento_exitoso
        ),
        'ultima_fecha_evento': (
            control.ultima_fecha_evento
        ),
        'fecha_inicio_ejecucion': (
            control.fecha_inicio_ejecucion
        ),
        'en_ejecucion': control.en_ejecucion,
        'ultimo_evento_id': control.ultimo_evento_id,
        'eventos_procesados': control.eventos_procesados,
        'alertas_generadas': control.alertas_generadas,
        'errores': control.errores,
        'ultimo_error': control.ultimo_error,
    }


# ==========================================
# CONSULTA INDIVIDUAL DE ALERTA
# ==========================================

def consultar_alerta(codigo):

    return AlertaSeguridad.objects.select_related(
        'regla',
        'usuario_afectado',
        'responsable',
    ).get(
        codigo=codigo
    )


# ==========================================
# EVIDENCIAS DE AUDITORIA
# ==========================================

def consultar_evidencias(alerta):

    return AlertaEvento.objects.filter(
        alerta_id=alerta.pk
    ).select_related(
        'evento'
    ).order_by(
        '-evento__fecha_evento',
        '-evento_id',
    )


# ==========================================
# HISTORIAL DE ACTUACIONES
# ==========================================

def consultar_actuaciones(alerta):

    return ActuacionAlerta.objects.filter(
        alerta_id=alerta.pk
    ).select_related(
        'funcionario'
    ).order_by(
        '-fecha_registro',
        '-id',
    )


# ==========================================
# NOTIFICACIONES ASOCIADAS
# ==========================================

def consultar_notificaciones(alerta):

    return alerta.notificaciones.order_by(
        '-fecha_creacion',
        '-id',
    )