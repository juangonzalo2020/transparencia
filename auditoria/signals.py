from django.contrib.auth.signals import (
    user_logged_in,
    user_logged_out,
    user_login_failed,
)

from django.dispatch import receiver

from axes.signals import user_locked_out

from usuarios.auditoria_seguridad import (
    registrar_bloqueo_fuerza_bruta,
    obtener_recurso_autenticacion,
    normalizar_nombre_usuario,
)

from .models import EventoAuditoria
from .servicios import registrar_evento


# ==========================================
# INICIO DE SESION EXITOSO
# ==========================================

@receiver(
    user_logged_in,
    dispatch_uid='auditoria_login_exitoso',
)
def registrar_login_exitoso(
    sender,
    request,
    user,
    **kwargs,
):

    registrar_evento(
        accion=EventoAuditoria.Accion.LOGIN_EXITOSO,
        resultado=EventoAuditoria.Resultado.EXITOSO,
        request=request,
        usuario=user,
        modulo='usuarios',
        recurso=obtener_recurso_autenticacion(request),
        descripcion='Inicio de sesión exitoso.',
    )


# ==========================================
# INICIO DE SESION FALLIDO
# ==========================================

@receiver(
    user_login_failed,
    dispatch_uid='auditoria_login_fallido',
)
def registrar_login_fallido(
    sender,
    credentials,
    request,
    **kwargs,
):

    nombre_usuario = normalizar_nombre_usuario(
        credentials.get('username', '')
    )

    registrar_evento(
        accion=EventoAuditoria.Accion.LOGIN_FALLIDO,
        resultado=EventoAuditoria.Resultado.FALLIDO,
        request=request,
        nombre_usuario=nombre_usuario,
        modulo='usuarios',
        recurso=obtener_recurso_autenticacion(request),
        descripcion='Intento de autenticación fallido.',
    )


# ==========================================
# BLOQUEO DE SEGURIDAD DJANGO AXES
# ==========================================

@receiver(
    user_locked_out,
    dispatch_uid='auditoria_bloqueo_fuerza_bruta',
)
def registrar_bloqueo_axes(
    sender,
    request=None,
    username=None,
    ip_address=None,
    **kwargs,
):

    if request is None:

        return

    registrar_bloqueo_fuerza_bruta(
        request=request,
        nombre_usuario=username,
    )


# ==========================================
# CIERRE DE SESION
# ==========================================

@receiver(
    user_logged_out,
    dispatch_uid='auditoria_logout',
)
def registrar_logout(
    sender,
    request,
    user,
    **kwargs,
):

    if user is None:

        return

    registrar_evento(
        accion=EventoAuditoria.Accion.LOGOUT,
        resultado=EventoAuditoria.Resultado.EXITOSO,
        request=request,
        usuario=user,
        modulo='usuarios',
        recurso='autenticacion',
        descripcion='Cierre de sesión del usuario.',
    )