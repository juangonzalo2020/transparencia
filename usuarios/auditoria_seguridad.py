import logging

from auditoria.models import EventoAuditoria
from auditoria.servicios import registrar_evento


logger = logging.getLogger(__name__)


# ==========================================
# IDENTIFICAR RECURSO DE AUTENTICACION
# ==========================================

def obtener_recurso_autenticacion(request):

    ruta = getattr(
        request,
        'path_info',
        '',
    )

    if ruta == '/admin/login/':

        return 'administracion'

    return 'autenticacion'


# ==========================================
# NORMALIZAR NOMBRE DE USUARIO
# ==========================================

def normalizar_nombre_usuario(valor):

    if not isinstance(valor, str):

        return ''

    return (
        valor
        .replace('\r', '')
        .replace('\n', '')
        .replace('\x00', '')
        .strip()[:150]
    )


# ==========================================
# REGISTRAR BLOQUEO POR FUERZA BRUTA
# ==========================================

def registrar_bloqueo_fuerza_bruta(
    request,
    nombre_usuario='',
):

    if request is None:

        return None

    # Evitar registros duplicados dentro
    # de una misma solicitud HTTP.

    if getattr(
        request,
        '_auditoria_bloqueo_axes_registrada',
        False,
    ):

        return None

    evento = registrar_evento(

        accion=(
            EventoAuditoria.Accion.ACCESO_DENEGADO
        ),

        resultado=(
            EventoAuditoria.Resultado.DENEGADO
        ),

        request=request,

        nombre_usuario=normalizar_nombre_usuario(
            nombre_usuario
        ),

        modulo='usuarios',

        recurso=obtener_recurso_autenticacion(
            request
        ),

        descripcion=(
            'Autenticación bloqueada temporalmente '
            'por superar el límite de intentos fallidos.'
        ),

        detalles={

            'motivo': 'BLOQUEO_FUERZA_BRUTA',

        },

        codigo_http=429,

    )

    if evento is not None:

        request._auditoria_bloqueo_axes_registrada = True

    return evento


# ==========================================
# REGISTRAR LIMITE DE SOLICITUDES
# ==========================================

def registrar_limite_solicitudes(
    request,
    recurso,
):

    if request is None:

        return None

    return registrar_evento(

        accion=(
            EventoAuditoria.Accion.ACCESO_DENEGADO
        ),

        resultado=(
            EventoAuditoria.Resultado.DENEGADO
        ),

        request=request,

        modulo='usuarios',

        recurso=str(recurso)[:200],

        descripcion=(
            'Solicitud rechazada por superar '
            'el límite de solicitudes permitido.'
        ),

        detalles={

            'motivo': 'LIMITE_SOLICITUDES',

        },

        codigo_http=429,

    )


# ==========================================
# REGISTRAR INDISPONIBILIDAD DEL CONTROL
# ==========================================

def registrar_error_control_solicitudes(
    request,
    recurso,
):

    if request is None:

        return None

    # Registro adicional en el sistema de logs.
    # No incluir credenciales ni datos del formulario.

    logger.error(

        'Control de solicitudes no disponible. '
        'Recurso: %s',

        str(recurso)[:100],

    )

    return registrar_evento(

        accion=(
            EventoAuditoria.Accion.ERROR_SISTEMA
        ),

        resultado=(
            EventoAuditoria.Resultado.FALLIDO
        ),

        request=request,

        modulo='usuarios',

        recurso=str(recurso)[:200],

        descripcion=(
            'El mecanismo de control de solicitudes '
            'no se encuentra disponible.'
        ),

        detalles={

            'motivo': (
                'CONTROL_SOLICITUDES_NO_DISPONIBLE'
            ),

        },

        codigo_http=503,

    )