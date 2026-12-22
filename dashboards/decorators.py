from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404

from auditoria.models import EventoAuditoria
from auditoria.servicios import registrar_evento

from .models import Dashboard
from .permisos import (
    puede_visualizar_dashboard,
    puede_exportar_dashboard,
)


# ==========================================
# REGISTRAR ACCESOS DENEGADOS
# ==========================================

def registrar_acceso_denegado(
    request,
    codigo,
    motivo,
    exportar=False,
    codigo_http=403,
):

    registrar_evento(
        accion=EventoAuditoria.Accion.ACCESO_DENEGADO,
        resultado=EventoAuditoria.Resultado.DENEGADO,
        request=request,
        modulo='dashboards',
        recurso=codigo,
        descripcion='Intento de acceso no autorizado.',
        detalles={
            'dashboard': codigo,
            'motivo': motivo,
        },
        codigo_http=codigo_http,
    )


# ==========================================
# DECORADOR DE SEGURIDAD
# ==========================================

def dashboard_requerido(codigo, exportar=False):

    def decorador(vista):

        @login_required
        @wraps(vista)
        def wrapper(request, *args, **kwargs):

            # VERIFICAR DASHBOARD ACTIVO

            try:

                dashboard = get_object_or_404(
                    Dashboard,
                    codigo=codigo,
                    activo=True,
                )

            except Http404:

                registrar_acceso_denegado(
                    request=request,
                    codigo=codigo,
                    motivo='DASHBOARD_NO_DISPONIBLE',
                    exportar=exportar,
                    codigo_http=404,
                )

                raise

            # VERIFICAR CAMBIO DE CONTRASENA

            if request.user.debe_cambiar_password:

                registrar_acceso_denegado(
                    request=request,
                    codigo=codigo,
                    motivo='CAMBIO_PASSWORD_PENDIENTE',
                    exportar=exportar,
                )

                raise PermissionDenied(
                    'Debe cambiar su contraseña.'
                )

            # VERIFICAR PERMISOS

            if exportar:

                autorizado = puede_exportar_dashboard(
                    request.user,
                    dashboard,
                )

            else:

                autorizado = puede_visualizar_dashboard(
                    request.user,
                    dashboard,
                )

            # REGISTRAR ACCESO DENEGADO

            if not autorizado:

                motivo = (
                    'SIN_PERMISO_EXPORTACION'
                    if exportar
                    else 'SIN_PERMISO_VISUALIZACION'
                )

                registrar_acceso_denegado(
                    request=request,
                    codigo=codigo,
                    motivo=motivo,
                    exportar=exportar,
                )

                raise PermissionDenied(
                    'No tiene autorización para acceder '
                    'a este dashboard.'
                )

            # ACCESO AUTORIZADO

            request.dashboard_actual = dashboard

            return vista(request, *args, **kwargs)

        return wrapper

    return decorador