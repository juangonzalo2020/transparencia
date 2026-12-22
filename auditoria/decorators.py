
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from auditoria.models import EventoAuditoria
from auditoria.servicios import registrar_evento


def puede_acceder_auditoria(usuario):

    return bool(
        usuario.is_authenticated
        and usuario.is_active
        and usuario.is_staff
        and usuario.is_superuser
        and not usuario.debe_cambiar_password
    )


def auditoria_requerida(vista):

    @login_required
    @wraps(vista)
    def wrapper(request, *args, **kwargs):

        usuario = request.user

        if not puede_acceder_auditoria(usuario):

            if getattr(
                usuario,
                'debe_cambiar_password',
                False
            ):

                motivo = 'CAMBIO_PASSWORD_PENDIENTE'

            else:

                motivo = 'SIN_PERMISO_AUDITORIA'

            registrar_evento(
                accion=EventoAuditoria.Accion.ACCESO_DENEGADO,
                resultado=EventoAuditoria.Resultado.DENEGADO,
                request=request,
                modulo='auditoria',
                recurso='panel_auditoria',
                descripcion=(
                    'Intento de acceso no autorizado '
                    'al panel de auditoria.'
                ),
                detalles={
                    'motivo': motivo,
                },
                codigo_http=403,
            )

            raise PermissionDenied(
                'No tiene permisos para acceder '
                'al panel de auditoria.'
            )

        return vista(request, *args, **kwargs)

    return wrapper
