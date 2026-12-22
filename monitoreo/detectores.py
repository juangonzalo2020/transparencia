from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timedelta, time
from zoneinfo import ZoneInfo

from auditoria.models import EventoAuditoria

from monitoreo.models import ReglaDeteccion

from monitoreo.constantes import (
    ACCIONES_EXPORTACION,
    ACCIONES_PRIVILEGIOS,
    RESULTADO_EXITOSO,
    RESULTADO_FALLIDO,
    RESULTADO_DENEGADO,
    MOTIVO_FUERZA_BRUTA,
    MOTIVOS_ACCESO_EXCLUIDOS,
)

from monitoreo.utilidades import (
    limpiar_texto,
    normalizar_usuario,
    normalizar_ip,
    generar_clave_agrupacion,
    generar_huella_alerta,
    obtener_motivo_evento,
    obtener_estados_evento,
    validar_umbral,
    validar_ventana_minutos,
)


# ==========================================
# RESULTADO DE UNA DETECCION
# ==========================================

@dataclass(frozen=True)
class Deteccion:

    regla_id: int
    codigo_regla: str
    criticidad: str
    titulo: str
    descripcion: str

    clave_agrupacion: str
    huella: str

    evento_disparador_id: int
    eventos_ids: tuple

    usuario_id: int | None
    nombre_usuario: str
    direccion_ip: str | None

    cantidad_eventos: int
    cantidad_registros: int | None

    fecha_primer_evento: datetime
    fecha_ultimo_evento: datetime


# ==========================================
# CONFIGURACION DE REGLAS
# ==========================================

def obtener_configuracion(regla):

    if not isinstance(regla.configuracion, dict):

        raise ValueError(
            'Configuración de regla inválida.'
        )

    return regla.configuracion


# ==========================================
# AGRUPACION DE EVENTOS
# ==========================================

def agrupar_usuario_ip(evento):

    return {
        'nombre_usuario': normalizar_usuario(
            evento.nombre_usuario
        ),
        'direccion_ip': normalizar_ip(
            evento.direccion_ip
        ),
    }

def agrupar_acceso_denegado(evento):

    motivo = obtener_motivo_evento(evento)

    if motivo == 'LIMITE_SOLICITUDES':

        return {

            'tipo_agrupacion': 'limite_solicitudes',

            'direccion_ip': normalizar_ip(
                evento.direccion_ip
            ),

            'modulo': limpiar_texto(
                evento.modulo,
                100
            ),

            'recurso': limpiar_texto(
                evento.recurso,
                200
            ),

        }

    return agrupar_usuario_ip(evento)
def agrupar_usuario(evento):

    if evento.usuario_id:

        return {
            'usuario_id': evento.usuario_id,
        }

    return agrupar_usuario_ip(evento)


def agrupar_modulo_recurso(evento):

    return {
        'modulo': limpiar_texto(
            evento.modulo,
            100
        ),
        'recurso': limpiar_texto(
            evento.recurso,
            200
        ),
    }


def agrupar_usuario_afectado(evento):

    detalles = evento.detalles

    if not isinstance(detalles, dict):
        detalles = {}

    usuario_id = detalles.get('usuario_id')

    if type(usuario_id) is int and usuario_id > 0:

        return {
            'usuario_afectado_id': usuario_id,
        }

    return agrupar_usuario(evento)


# ==========================================
# CONSTRUIR RESULTADO DE DETECCION
# ==========================================

def construir_deteccion(
    regla,
    eventos,
    componentes,
    descripcion,
    cantidad_registros=None
):

    eventos = sorted(
        eventos,
        key=lambda evento: (
            evento.fecha_evento,
            evento.pk,
        )
    )

    if not eventos:

        raise ValueError(
            'La detección requiere eventos.'
        )

    primero = eventos[0]

    ultimo = eventos[-1]

    clave = generar_clave_agrupacion(
        regla.codigo,
        **componentes
    )

    huella = generar_huella_alerta(
        regla.codigo,
        clave,
        ultimo.pk
    )

    return Deteccion(

        regla_id=regla.pk,

        codigo_regla=regla.codigo,

        criticidad=regla.criticidad,

        titulo=limpiar_texto(
            regla.nombre,
            250
        ),

        descripcion=limpiar_texto(
            descripcion,
            2000
        ),

        clave_agrupacion=clave,

        huella=huella,

        evento_disparador_id=ultimo.pk,

        eventos_ids=tuple(
            evento.pk
            for evento in eventos
        ),

        usuario_id=ultimo.usuario_id,

        nombre_usuario=limpiar_texto(
            ultimo.nombre_usuario,
            150
        ),

        direccion_ip=normalizar_ip(
            ultimo.direccion_ip
        ),

        cantidad_eventos=len(eventos),

        cantidad_registros=cantidad_registros,

        fecha_primer_evento=primero.fecha_evento,

        fecha_ultimo_evento=ultimo.fecha_evento,

    )


# ==========================================
# DETECTOR GENERICO POR VENTANA TEMPORAL
# ==========================================

def detectar_por_frecuencia(
    regla,
    eventos,
    condicion,
    agrupador,
    descripcion
):

    umbral = validar_umbral(
        regla.umbral
    )

    ventana = timedelta(
        minutes=validar_ventana_minutos(
            regla.ventana_minutos
        )
    )

    grupos = defaultdict(deque)

    eventos_ordenados = sorted(
        eventos,
        key=lambda evento: (
            evento.fecha_evento,
            evento.pk,
        )
    )

    for evento in eventos_ordenados:

        if not condicion(evento):
            continue

        componentes = agrupador(evento)

        clave = generar_clave_agrupacion(
            regla.codigo,
            **componentes
        )

        grupo = grupos[clave]

        limite = evento.fecha_evento - ventana

        while (
            grupo
            and grupo[0].fecha_evento < limite
        ):

            grupo.popleft()

        grupo.append(evento)

        if len(grupo) >= umbral:

            yield construir_deteccion(

                regla=regla,

                eventos=list(grupo),

                componentes=componentes,

                descripcion=(
                    f'{descripcion} '
                    f'Se identificaron {len(grupo)} '
                    f'eventos en una ventana de '
                    f'{regla.ventana_minutos} minutos.'
                ),

            )


# ==========================================
# 1. INTENTOS FALLIDOS
# ==========================================

def detectar_login_fallido(regla, eventos):

    def condicion(evento):

        return (

            evento.accion
            == EventoAuditoria.Accion.LOGIN_FALLIDO

            and evento.resultado
            == RESULTADO_FALLIDO

        )

    yield from detectar_por_frecuencia(

        regla=regla,

        eventos=eventos,

        condicion=condicion,

        agrupador=agrupar_usuario_ip,

        descripcion=(
            'Intentos reiterados de autenticación '
            'fallida asociados a un usuario y dirección IP.'
        ),

    )


# ==========================================
# 2. BLOQUEO POR FUERZA BRUTA
# ==========================================

def detectar_fuerza_bruta(regla, eventos):

    configuracion = obtener_configuracion(regla)

    motivo = configuracion.get(
        'motivo',
        MOTIVO_FUERZA_BRUTA
    )

    def condicion(evento):

        return (

            evento.accion
            == EventoAuditoria.Accion.ACCESO_DENEGADO

            and evento.resultado
            == RESULTADO_DENEGADO

            and obtener_motivo_evento(evento)
            == motivo

        )

    yield from detectar_por_frecuencia(

        regla=regla,

        eventos=eventos,

        condicion=condicion,

        agrupador=agrupar_usuario_ip,

        descripcion=(
            'Se identificó un bloqueo de autenticación '
            'por los mecanismos de protección '
            'contra fuerza bruta.'
        ),

    )


# ==========================================
# 3. ACCESOS NO AUTORIZADOS
# ==========================================

def detectar_acceso_denegado(regla, eventos):

    configuracion = obtener_configuracion(regla)

    motivos_excluidos = configuracion.get(
        'motivos_excluidos',
        MOTIVOS_ACCESO_EXCLUIDOS,
    )

    if not isinstance(
        motivos_excluidos,
        (list, tuple),
    ):

        raise ValueError(
            'Motivos excluidos inválidos.'
        )

    def condicion(evento):

        return (

            evento.accion
            == EventoAuditoria.Accion.ACCESO_DENEGADO

            and evento.resultado
            == RESULTADO_DENEGADO

            and obtener_motivo_evento(evento)
            not in motivos_excluidos

        )

    yield from detectar_por_frecuencia(

        regla=regla,

        eventos=eventos,

        condicion=condicion,

        agrupador=agrupar_acceso_denegado,

        descripcion=(
            'Se identificaron eventos reiterados '
            'de acceso denegado o bloqueos por '
            'límites de solicitudes.'
        ),

    )
# ==========================================
# VALIDAR EXPORTACIONES
# ==========================================

def es_exportacion_exitosa(evento, regla):

    configuracion = obtener_configuracion(regla)

    formatos = configuracion.get(
        'formatos',
        ['PDF', 'EXCEL', 'CSV']
    )

    if not isinstance(formatos, (list, tuple)):

        raise ValueError(
            'Formatos de exportación inválidos.'
        )

    if evento.accion not in ACCIONES_EXPORTACION:

        return False

    if evento.resultado != RESULTADO_EXITOSO:

        return False

    formato = evento.accion.removeprefix(
        'EXPORTACION_'
    )

    return formato in formatos


# ==========================================
# 4. EXPORTACIONES REITERADAS
# ==========================================

def detectar_exportacion_reiterada(
    regla,
    eventos
):

    yield from detectar_por_frecuencia(

        regla=regla,

        eventos=eventos,

        condicion=lambda evento: (
            es_exportacion_exitosa(
                evento,
                regla
            )
        ),

        agrupador=agrupar_usuario,

        descripcion=(
            'Se identificó una frecuencia elevada '
            'de exportaciones realizadas por un usuario.'
        ),

    )


# ==========================================
# 5. EXPORTACION MASIVA
# ==========================================

def detectar_exportacion_masiva(
    regla,
    eventos
):

    umbral = validar_umbral(
        regla.umbral
    )

    for evento in eventos:

        if not es_exportacion_exitosa(
            evento,
            regla
        ):

            continue

        cantidad = evento.cantidad_registros

        if cantidad is None:

            continue

        if cantidad < umbral:

            continue

        yield construir_deteccion(

            regla=regla,

            eventos=[evento],

            componentes=agrupar_usuario(
                evento
            ),

            descripcion=(
                'Se identificó una exportación '
                f'individual de {cantidad} registros. '
                f'Umbral configurado: {umbral}.'
            ),

            cantidad_registros=cantidad,

        )


# ==========================================
# 6. ELEVACION DE PRIVILEGIOS
# ==========================================

def detectar_elevacion_privilegios(
    regla,
    eventos
):

    def condicion(evento):

        if evento.accion not in ACCIONES_PRIVILEGIOS:

            return False

        if evento.resultado != RESULTADO_EXITOSO:

            return False

        anterior, nuevo = obtener_estados_evento(
            evento
        )

        if nuevo.get('is_superuser') is not True:

            return False

        if evento.accion == (
            EventoAuditoria.Accion.CREACION_USUARIO
        ):

            return True

        return anterior.get('is_superuser') is False

    yield from detectar_por_frecuencia(

        regla=regla,

        eventos=eventos,

        condicion=condicion,

        agrupador=agrupar_usuario_afectado,

        descripcion=(
            'Se identificó la asignación '
            'de privilegios de superusuario.'
        ),

    )


# ==========================================
# 7. ACCESO FUERA DE HORARIO
# ==========================================

def detectar_fuera_horario(regla, eventos):

    configuracion = obtener_configuracion(regla)

    zona = ZoneInfo(
        configuracion.get(
            'zona_horaria',
            'America/La_Paz'
        )
    )

    hora_inicio = time.fromisoformat(
        configuracion.get(
            'hora_inicio',
            '08:00'
        )
    )

    hora_fin = time.fromisoformat(
        configuracion.get(
            'hora_fin',
            '18:00'
        )
    )

    dias_laborales = configuracion.get(
        'dias_laborales',
        [0, 1, 2, 3, 4]
    )

    feriados = configuracion.get(
        'feriados',
        []
    )

    if hora_inicio >= hora_fin:

        raise ValueError(
            'Horario institucional inválido.'
        )

    if (
        not isinstance(dias_laborales, list)
        or not dias_laborales
        or any(
            type(dia) is not int
            or not 0 <= dia <= 6
            for dia in dias_laborales
        )
    ):

        raise ValueError(
            'Días laborales inválidos.'
        )

    if not isinstance(feriados, list):

        raise ValueError(
            'Feriados inválidos.'
        )

    def condicion(evento):

        if evento.accion != (
            EventoAuditoria.Accion.LOGIN_EXITOSO
        ):

            return False

        if evento.resultado != RESULTADO_EXITOSO:

            return False

        fecha_local = evento.fecha_evento.astimezone(
            zona
        )

        if fecha_local.date().isoformat() in feriados:

            return True

        if fecha_local.weekday() not in dias_laborales:

            return True

        hora = fecha_local.time()

        return not (
            hora_inicio <= hora < hora_fin
        )

    yield from detectar_por_frecuencia(

        regla=regla,

        eventos=eventos,

        condicion=condicion,

        agrupador=agrupar_usuario,

        descripcion=(
            'Se identificó un inicio de sesión exitoso '
            'fuera del horario institucional configurado.'
        ),

    )


# ==========================================
# 8. ERRORES REITERADOS DEL SISTEMA
# ==========================================

def detectar_error_sistema(regla, eventos):

    def condicion(evento):

        return (

            evento.accion
            == EventoAuditoria.Accion.ERROR_SISTEMA

            and evento.resultado
            == RESULTADO_FALLIDO

        )

    yield from detectar_por_frecuencia(

        regla=regla,

        eventos=eventos,

        condicion=condicion,

        agrupador=agrupar_modulo_recurso,

        descripcion=(
            'Se identificaron errores reiterados '
            'en un recurso de la plataforma.'
        ),

    )


# ==========================================
# REGISTRO CENTRAL DE DETECTORES
# ==========================================

DETECTORES = {

    ReglaDeteccion.Tipo.LOGIN_FALLIDO:
        detectar_login_fallido,

    ReglaDeteccion.Tipo.FUERZA_BRUTA:
        detectar_fuerza_bruta,

    ReglaDeteccion.Tipo.ACCESO_DENEGADO:
        detectar_acceso_denegado,

    ReglaDeteccion.Tipo.EXPORTACION_REITERADA:
        detectar_exportacion_reiterada,

    ReglaDeteccion.Tipo.EXPORTACION_MASIVA:
        detectar_exportacion_masiva,

    ReglaDeteccion.Tipo.ELEVACION_PRIVILEGIOS:
        detectar_elevacion_privilegios,

    ReglaDeteccion.Tipo.FUERA_HORARIO:
        detectar_fuera_horario,

    ReglaDeteccion.Tipo.ERROR_SISTEMA:
        detectar_error_sistema,

}


# ==========================================
# EVALUACION CENTRAL DE REGLAS
# ==========================================

def evaluar_regla(regla, eventos):

    if not regla.activa:

        return

    validar_umbral(
        regla.umbral
    )

    validar_ventana_minutos(
        regla.ventana_minutos
    )

    detector = DETECTORES.get(
        regla.tipo
    )

    if detector is None:

        raise NotImplementedError(
            f'Detector no implementado: {regla.tipo}'
        )

    yield from detector(
        regla,
        eventos
    )