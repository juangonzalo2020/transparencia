from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from auditoria.models import EventoAuditoria
from auditoria.servicios import registrar_evento


def puede_acceder_monitoreo(usuario):
    """
    Verifica si el usuario tiene autorización para
    acceder al módulo de monitoreo de seguridad.
    """

    return bool(
        usuario.is_authenticated
        and usuario.is_active
        and usuario.is_staff
        and usuario.is_superuser
        and not usuario.debe_cambiar_password
    )


def monitoreo_requerido(vista):
    """
    Protege las vistas del módulo de monitoreo
    y registra los accesos no autorizados.
    """

    @login_required
    @wraps(vista)
    def wrapper(request, *args, **kwargs):

        usuario = request.user

        if not puede_acceder_monitoreo(usuario):

            if getattr(
                usuario,
                'debe_cambiar_password',
                False
            ):

                motivo = 'CAMBIO_PASSWORD_PENDIENTE'

            else:

                motivo = 'SIN_PERMISO_MONITOREO'

            registrar_evento(
                accion=EventoAuditoria.Accion.ACCESO_DENEGADO,
                resultado=EventoAuditoria.Resultado.DENEGADO,
                request=request,
                modulo='monitoreo',
                recurso='panel_monitoreo',
                descripcion=(
                    'Intento de acceso no autorizado '
                    'al panel de monitoreo de seguridad.'
                ),
                detalles={
                    'motivo': motivo,
                },
                codigo_http=403,
            )

            raise PermissionDenied(
                'No tiene permisos para acceder '
                'al panel de monitoreo de seguridad.'
            )

        return vista(request, *args, **kwargs)

    return wrapper