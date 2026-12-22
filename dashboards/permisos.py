
from .models import Dashboard, PermisoDashboard


def es_administrador(usuario):
    return (
        usuario.is_authenticated
        and usuario.is_active
        and (
            usuario.is_superuser
            or usuario.rol == 'ADMINISTRADOR'
        )
    )


def obtener_dashboards_autorizados(usuario):

    if not usuario.is_authenticated or not usuario.is_active:
        return Dashboard.objects.none()

    dashboards = Dashboard.objects.filter(activo=True)

    if es_administrador(usuario):
        return dashboards

    return dashboards.filter(
        permisos_usuarios__usuario=usuario,
        permisos_usuarios__activo=True,
        permisos_usuarios__puede_visualizar=True,
    ).distinct()


def puede_visualizar_dashboard(usuario, dashboard):

    if not usuario.is_authenticated or not usuario.is_active:
        return False

    if not dashboard.activo:
        return False

    if es_administrador(usuario):
        return True

    return PermisoDashboard.objects.filter(
        usuario=usuario,
        dashboard=dashboard,
        activo=True,
        puede_visualizar=True,
    ).exists()


def puede_exportar_dashboard(usuario, dashboard):

    if not puede_visualizar_dashboard(usuario, dashboard):
        return False

    if es_administrador(usuario):
        return True

    return PermisoDashboard.objects.filter(
        usuario=usuario,
        dashboard=dashboard,
        activo=True,
        puede_visualizar=True,
        puede_exportar=True,
    ).exists()



# ==========================================
# PERMISO DE VISUALIZACION DE CONTACTOS
# ==========================================

def puede_ver_contactos_dashboard(
    usuario,
    dashboard
):

    if dashboard is None:

        return False

    if not puede_visualizar_dashboard(
        usuario,
        dashboard
    ):

        return False

    if es_administrador(usuario):

        return True

    return PermisoDashboard.objects.filter(

        usuario=usuario,

        dashboard=dashboard,

        activo=True,

        puede_visualizar=True,

        puede_ver_contactos=True,

    ).exists()
