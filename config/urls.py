from django.contrib import admin
from django.urls import path, include
from django.views.generic import RedirectView

from captcha import views as captcha_views

from usuarios.forms import AdminLoginCaptchaForm

from usuarios.captcha_seguro import (
    renovar_captcha_seguro,
)


# ==========================================
# CONFIGURACION ADMINISTRATIVA
# ==========================================

admin.site.site_header = (
    'Administración de la Plataforma BI'
)

admin.site.site_title = (
    'Plataforma BI Institucional'
)

admin.site.index_title = (
    'Administración del sistema'
)


# ==========================================
# CAPTCHA ADMINISTRATIVO
# ==========================================

admin.site.login_form = AdminLoginCaptchaForm

admin.site.login_template = 'admin/login.html'


# ==========================================
# CONTROL DE PERMISOS ADMINISTRATIVOS
# ==========================================

def permiso_administrativo(request):

    usuario = request.user

    return (

        usuario.is_authenticated

        and usuario.is_active

        and usuario.is_staff

        and not usuario.debe_cambiar_password

    )


admin.site.has_permission = permiso_administrativo


# ==========================================
# RUTAS DEL SISTEMA
# ==========================================

urlpatterns = [

    # ADMINISTRACION DEL SISTEMA

    path(
        'admin/',
        admin.site.urls
    ),

    # AUTENTICACION Y USUARIOS

    path(
        'cuentas/',
        include('usuarios.urls')
    ),

    # RENOVACION SEGURA DEL CAPTCHA

    path(
        'captcha/refresh/',
        renovar_captcha_seguro,
        name='captcha-refresh'
    ),

    # IMAGEN CAPTCHA DE ALTA RESOLUCION

    path(
        'captcha/image/<str:key>@2/',
        captcha_views.captcha_image,
        kwargs={'scale': 2},
        name='captcha-image-2x'
    ),

    # IMAGEN CAPTCHA

    path(
        'captcha/image/<str:key>/',
        captcha_views.captcha_image,
        kwargs={'scale': 1},
        name='captcha-image'
    ),

    # AUDIO CAPTCHA

    path(
        'captcha/audio/<str:key>.wav',
        captcha_views.captcha_audio,
        name='captcha-audio'
    ),

    # PANEL PRINCIPAL

    path(
        'panel/',
        include('panel.urls')
    ),

    # DASHBOARDS

    path(
        'dashboards/',
        include('dashboards.urls')
    ),

    # PANEL CENTRALIZADO DE AUDITORIA

    path(
        'auditoria/',
        include('auditoria.urls')
    ),

    # PANEL CENTRALIZADO DE MONITOREO

    path(
        'monitoreo/',
        include('monitoreo.urls')
    ),
    # SINCRONIZACION SITPRECO

    path(
        'sincronizacion/',
        include('sincronizacion.urls')
    ),

    # REDIRECCION PRINCIPAL

    path(
        '',
        RedirectView.as_view(
            pattern_name='panel:inicio',
            permanent=False
        )
    ),

]