import re

from datetime import date, time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.core.exceptions import ValidationError

from monitoreo.models import (
    ReglaDeteccion,
    Criticidad,
)

from monitoreo.constantes import (
    VENTANA_MAXIMA_MINUTOS,
    MOTIVO_FUERZA_BRUTA,
    MOTIVOS_ACCESO_EXCLUIDOS,
)

from monitoreo.detectores import DETECTORES


# ==========================================
# LIMITES ADMINISTRATIVOS
# ==========================================

MAXIMO_UMBRAL_EVENTOS = 10000

MAXIMO_UMBRAL_REGISTROS = 2147483647

MAXIMO_INTERVALO_REPETICION = 1440

MAXIMO_FERIADOS = 366

FORMATOS_PERMITIDOS = (
    'PDF',
    'EXCEL',
    'CSV',
)

ZONA_HORARIA_INSTITUCIONAL = 'America/La_Paz'


# ==========================================
# CONTROLES TEMPORALES DE ACTIVACION
# ==========================================

NOTIFICACIONES_HABILITADAS = False

HORARIO_INSTITUCIONAL_APROBADO = True


# ==========================================
# TIPOS DE REGLAS
# ==========================================

Tipo = ReglaDeteccion.Tipo


# ==========================================
# PARAMETROS JSON AUTORIZADOS
# ==========================================

PARAMETROS_PERMITIDOS = {

    Tipo.LOGIN_FALLIDO: {
        'agrupar_por',
    },

    Tipo.FUERZA_BRUTA: {
        'motivo',
    },

    Tipo.ACCESO_DENEGADO: {
        'agrupar_por',
        'motivos_excluidos',
    },

    Tipo.EXPORTACION_REITERADA: {
        'formatos',
        'agrupar_por',
    },

    Tipo.EXPORTACION_MASIVA: {
        'formatos',
        'campo',
    },

    Tipo.ELEVACION_PRIVILEGIOS: {
        'campo',
        'valor_nuevo',
    },

    Tipo.FALLO_AUDITORIA: {
        'requiere_fuente_independiente',
    },

    Tipo.FUERA_HORARIO: {
        'hora_inicio',
        'hora_fin',
        'dias_laborales',
        'zona_horaria',
        'feriados',
    },

    Tipo.ERROR_SISTEMA: {
        'agrupar_por',
    },

}


# ==========================================
# VALIDAR ENTEROS
# ==========================================

def validar_entero(
    valor,
    minimo,
    maximo,
    nombre,
):

    if type(valor) is not int:

        raise ValidationError(
            f'{nombre} debe ser un número entero.'
        )

    if not minimo <= valor <= maximo:

        raise ValidationError(
            f'{nombre} debe estar entre '
            f'{minimo} y {maximo}.'
        )

    return valor


# ==========================================
# VALIDAR UMBRAL
# ==========================================

def validar_umbral_regla(tipo, umbral):

    maximo = MAXIMO_UMBRAL_EVENTOS

    if tipo == Tipo.EXPORTACION_MASIVA:

        maximo = MAXIMO_UMBRAL_REGISTROS

    validar_entero(
        umbral,
        1,
        maximo,
        'El umbral',
    )

    # Los eventos individuales de mayor
    # relevancia deben detectarse inmediatamente.

    if tipo in (
        Tipo.FUERZA_BRUTA,
        Tipo.ELEVACION_PRIVILEGIOS,
        Tipo.FALLO_AUDITORIA,
    ) and umbral != 1:

        raise ValidationError(
            'Este tipo de regla requiere '
            'un umbral igual a 1.'
        )

    return umbral


# ==========================================
# VALIDAR VENTANA TEMPORAL
# ==========================================

def validar_ventana_regla(ventana):

    return validar_entero(
        ventana,
        1,
        VENTANA_MAXIMA_MINUTOS,
        'La ventana temporal',
    )


# ==========================================
# VALIDAR INTERVALO DE REPETICION
# ==========================================

def validar_intervalo_repeticion(intervalo):

    return validar_entero(
        intervalo,
        1,
        MAXIMO_INTERVALO_REPETICION,
        'El intervalo de repetición',
    )


# ==========================================
# VALIDAR CRITICIDAD
# ==========================================

def validar_criticidad(criticidad):

    if criticidad not in Criticidad.values:

        raise ValidationError(
            'El nivel de criticidad no es válido.'
        )

    return criticidad


# ==========================================
# VALIDAR AGRUPACION
# ==========================================

def validar_agrupacion(
    configuracion,
    agrupacion_esperada,
):

    agrupacion = configuracion.get(
        'agrupar_por',
        agrupacion_esperada,
    )

    if agrupacion != agrupacion_esperada:

        raise ValidationError(
            'La agrupación no es compatible '
            'con el detector implementado.'
        )


# ==========================================
# VALIDAR FORMATOS DE EXPORTACION
# ==========================================

def validar_formatos(configuracion):

    formatos = configuracion.get(
        'formatos',
        list(FORMATOS_PERMITIDOS),
    )

    if not isinstance(formatos, list):

        raise ValidationError(
            'Los formatos deben definirse '
            'mediante una lista.'
        )

    if not formatos:

        raise ValidationError(
            'Debe seleccionar al menos '
            'un formato de exportación.'
        )

    if any(
        not isinstance(formato, str)
        or formato not in FORMATOS_PERMITIDOS
        for formato in formatos
    ):

        raise ValidationError(
            'Los formatos permitidos son '
            'PDF, EXCEL y CSV.'
        )

    if len(formatos) != len(set(formatos)):

        raise ValidationError(
            'No se permiten formatos duplicados.'
        )


# ==========================================
# VALIDAR MOTIVOS EXCLUIDOS
# ==========================================

def validar_motivos_excluidos(configuracion):

    motivos = configuracion.get(
        'motivos_excluidos',
        list(MOTIVOS_ACCESO_EXCLUIDOS),
    )

    if not isinstance(motivos, list):

        raise ValidationError(
            'Los motivos excluidos deben '
            'definirse mediante una lista.'
        )

    if any(
        not isinstance(motivo, str)
        or motivo not in MOTIVOS_ACCESO_EXCLUIDOS
        for motivo in motivos
    ):

        raise ValidationError(
            'Se identificaron motivos de '
            'exclusión no autorizados.'
        )

    if len(motivos) != len(set(motivos)):

        raise ValidationError(
            'No se permiten motivos duplicados.'
        )

    if set(motivos) != set(MOTIVOS_ACCESO_EXCLUIDOS):

        raise ValidationError(
            'Deben conservarse las exclusiones '
            'de seguridad predeterminadas.'
        )


# ==========================================
# VALIDAR HORA
# ==========================================

def validar_hora(valor, nombre):

    if (
        not isinstance(valor, str)
        or not re.fullmatch(
            r'[0-9]{2}:[0-9]{2}',
            valor,
        )
    ):

        raise ValidationError(
            f'{nombre} debe utilizar '
            'el formato HH:MM.'
        )

    try:

        return time.fromisoformat(valor)

    except ValueError:

        raise ValidationError(
            f'{nombre} no es válida.'
        ) from None


# ==========================================
# VALIDAR DIAS LABORALES
# ==========================================

def validar_dias_laborales(dias):

    if not isinstance(dias, list) or not dias:

        raise ValidationError(
            'Debe configurar al menos '
            'un día laboral.'
        )

    if any(
        type(dia) is not int
        or not 0 <= dia <= 6
        for dia in dias
    ):

        raise ValidationError(
            'Los días laborales deben '
            'estar entre 0 y 6.'
        )

    if len(dias) != len(set(dias)):

        raise ValidationError(
            'No se permiten días laborales '
            'duplicados.'
        )


# ==========================================
# VALIDAR FERIADOS
# ==========================================

def validar_feriados(feriados):

    if not isinstance(feriados, list):

        raise ValidationError(
            'Los feriados deben definirse '
            'mediante una lista.'
        )

    if len(feriados) > MAXIMO_FERIADOS:

        raise ValidationError(
            'Se excedió la cantidad máxima '
            'de feriados configurables.'
        )

    for feriado in feriados:

        if (
            not isinstance(feriado, str)
            or not re.fullmatch(
                r'[0-9]{4}-[0-9]{2}-[0-9]{2}',
                feriado,
            )
        ):

            raise ValidationError(
                'Los feriados deben utilizar '
                'el formato YYYY-MM-DD.'
            )

        try:

            date.fromisoformat(feriado)

        except ValueError:

            raise ValidationError(
                'Se identificó una fecha '
                'de feriado inválida.'
            ) from None

    if len(feriados) != len(set(feriados)):

        raise ValidationError(
            'No se permiten feriados duplicados.'
        )


# ==========================================
# VALIDAR HORARIO INSTITUCIONAL
# ==========================================

def validar_horario(configuracion):

    zona = configuracion.get(
        'zona_horaria',
        ZONA_HORARIA_INSTITUCIONAL,
    )

    if zona != ZONA_HORARIA_INSTITUCIONAL:

        raise ValidationError(
            'La zona horaria debe ser '
            'America/La_Paz.'
        )

    try:

        ZoneInfo(zona)

    except ZoneInfoNotFoundError:

        raise ValidationError(
            'La zona horaria institucional '
            'no está disponible en el servidor.'
        ) from None

    inicio = validar_hora(
        configuracion.get(
            'hora_inicio',
            '08:00',
        ),
        'La hora inicial',
    )

    fin = validar_hora(
        configuracion.get(
            'hora_fin',
            '18:00',
        ),
        'La hora final',
    )

    if inicio >= fin:

        raise ValidationError(
            'La hora inicial debe ser '
            'anterior a la hora final.'
        )

    validar_dias_laborales(
        configuracion.get(
            'dias_laborales',
            [0, 1, 2, 3, 4],
        )
    )

    validar_feriados(
        configuracion.get(
            'feriados',
            [],
        )
    )


# ==========================================
# VALIDAR CONFIGURACION JSON
# ==========================================

def validar_configuracion_regla(
    tipo,
    configuracion,
):

    if tipo not in PARAMETROS_PERMITIDOS:

        raise ValidationError(
            'El tipo de regla no es válido.'
        )

    if not isinstance(configuracion, dict):

        raise ValidationError(
            'La configuración debe ser '
            'un objeto JSON.'
        )

    permitidos = PARAMETROS_PERMITIDOS[tipo]

    if set(configuracion) - permitidos:

        raise ValidationError(
            'La configuración contiene '
            'parámetros no autorizados.'
        )

    # ======================================
    # INTENTOS FALLIDOS
    # ======================================

    if tipo == Tipo.LOGIN_FALLIDO:

        validar_agrupacion(
            configuracion,
            [
                'nombre_usuario',
                'direccion_ip',
            ],
        )

    # ======================================
    # FUERZA BRUTA
    # ======================================

    elif tipo == Tipo.FUERZA_BRUTA:

        motivo = configuracion.get(
            'motivo',
            MOTIVO_FUERZA_BRUTA,
        )

        if motivo != MOTIVO_FUERZA_BRUTA:

            raise ValidationError(
                'El motivo de fuerza bruta '
                'no puede modificarse.'
            )

    # ======================================
    # ACCESOS DENEGADOS
    # ======================================

    elif tipo == Tipo.ACCESO_DENEGADO:

        validar_agrupacion(
            configuracion,
            [
                'nombre_usuario',
                'direccion_ip',
            ],
        )

        validar_motivos_excluidos(
            configuracion
        )

    # ======================================
    # EXPORTACIONES REITERADAS
    # ======================================

    elif tipo == Tipo.EXPORTACION_REITERADA:

        validar_formatos(
            configuracion
        )

        validar_agrupacion(
            configuracion,
            ['usuario_id'],
        )

    # ======================================
    # EXPORTACIONES MASIVAS
    # ======================================

    elif tipo == Tipo.EXPORTACION_MASIVA:

        validar_formatos(
            configuracion
        )

        campo = configuracion.get(
            'campo',
            'cantidad_registros',
        )

        if campo != 'cantidad_registros':

            raise ValidationError(
                'El campo de exportación masiva '
                'no puede modificarse.'
            )

    # ======================================
    # ELEVACION DE PRIVILEGIOS
    # ======================================

    elif tipo == Tipo.ELEVACION_PRIVILEGIOS:

        campo = configuracion.get(
            'campo',
            'is_superuser',
        )

        valor_nuevo = configuracion.get(
            'valor_nuevo',
            True,
        )

        if (
            campo != 'is_superuser'
            or valor_nuevo is not True
        ):

            raise ValidationError(
                'La configuración de elevación '
                'de privilegios no es compatible '
                'con el detector implementado.'
            )

    # ======================================
    # FALLO DE AUDITORIA
    # ======================================

    elif tipo == Tipo.FALLO_AUDITORIA:

        requiere_fuente = configuracion.get(
            'requiere_fuente_independiente',
            True,
        )

        if requiere_fuente is not True:

            raise ValidationError(
                'La detección de fallos de auditoría '
                'requiere una fuente independiente.'
            )

    # ======================================
    # FUERA DE HORARIO
    # ======================================

    elif tipo == Tipo.FUERA_HORARIO:

        validar_horario(
            configuracion
        )

    # ======================================
    # ERRORES DEL SISTEMA
    # ======================================

    elif tipo == Tipo.ERROR_SISTEMA:

        validar_agrupacion(
            configuracion,
            [
                'modulo',
                'recurso',
            ],
        )

    return configuracion


# ==========================================
# VALIDAR ACTIVACION
# ==========================================

def validar_activacion_regla(
    tipo,
    activa,
    notificar,
):

    errores = {}

    if type(activa) is not bool:

        errores['activa'] = (
            'El estado de activación '
            'debe ser booleano.'
        )

    elif activa:

        if tipo not in DETECTORES:

            errores['activa'] = (
                'No se puede activar una regla '
                'sin un detector implementado.'
            )

        elif (
            tipo == Tipo.FUERA_HORARIO
            and not HORARIO_INSTITUCIONAL_APROBADO
        ):

            errores['activa'] = (
                'El horario institucional '
                'todavía no ha sido aprobado.'
            )

    if type(notificar) is not bool:

        errores['notificar'] = (
            'El estado de notificación '
            'debe ser booleano.'
        )

    elif notificar:

        if not NOTIFICACIONES_HABILITADAS:

            errores['notificar'] = (
                'El servicio de notificaciones '
                'todavía no está habilitado.'
            )

        elif not activa:

            errores['notificar'] = (
                'No se pueden habilitar '
                'notificaciones de una regla inactiva.'
            )

    if errores:

        raise ValidationError(errores)


# ==========================================
# VALIDACION CENTRALIZADA DE REGLAS
# ==========================================

def validar_regla(regla):

    errores = {}

    if regla.tipo not in Tipo.values:

        errores['tipo'] = (
            'El tipo de regla no es válido.'
        )

    validaciones = (

        (
            'criticidad',
            lambda: validar_criticidad(
                regla.criticidad
            ),
        ),

        (
            'umbral',
            lambda: validar_umbral_regla(
                regla.tipo,
                regla.umbral,
            ),
        ),

        (
            'ventana_minutos',
            lambda: validar_ventana_regla(
                regla.ventana_minutos
            ),
        ),

        (
            'intervalo_repeticion_minutos',
            lambda: validar_intervalo_repeticion(
                regla.intervalo_repeticion_minutos
            ),
        ),

        (
            'configuracion',
            lambda: validar_configuracion_regla(
                regla.tipo,
                regla.configuracion,
            ),
        ),

    )

    for campo, funcion in validaciones:

        try:

            funcion()

        except ValidationError as error:

            errores[campo] = error.messages

    try:

        validar_activacion_regla(
            regla.tipo,
            regla.activa,
            regla.notificar,
        )

    except ValidationError as error:

        errores.update(
            error.message_dict
        )

    if errores:

        raise ValidationError(errores)

    return regla