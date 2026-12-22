from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.views import LoginView
from django.shortcuts import render, redirect
from django.urls import reverse_lazy
from django.db import transaction
from django.views.decorators.cache import never_cache

from axes.handlers.proxy import AxesProxyHandler

from auditoria.models import EventoAuditoria
from auditoria.servicios import registrar_evento

from .forms import LoginCaptchaForm

from .auditoria_seguridad import (
    registrar_bloqueo_fuerza_bruta,
    normalizar_nombre_usuario,
)


# ==========================================
# INICIO DE SESION INSTITUCIONAL SEGURO
# ==========================================

class LoginInstitucionalView(LoginView):

    template_name = 'usuarios/login.html'

    authentication_form = LoginCaptchaForm

    redirect_authenticated_user = True

    # ======================================
    # VERIFICAR BLOQUEO ANTES DE AUTENTICAR
    # ======================================

    def post(self, request, *args, **kwargs):

        usuario = normalizar_nombre_usuario(
            request.POST.get('username', '')
        )

        credenciales = {
            'username': usuario,
        }

        if not AxesProxyHandler.is_allowed(
            request,
            credenciales,
        ):

            registrar_bloqueo_fuerza_bruta(
                request=request,
                nombre_usuario=usuario,
            )

            return self.respuesta_bloqueo()

        return super().post(
            request,
            *args,
            **kwargs,
        )

    # ======================================
    # RESPUESTA INSTITUCIONAL DE BLOQUEO
    # ======================================

    def respuesta_bloqueo(self):

        form = self.get_form_class()(
            request=self.request
        )

        respuesta = self.render_to_response(
            self.get_context_data(
                form=form,
                acceso_bloqueado=True,
                mensaje_bloqueo=(
                    'Se ha superado el número máximo '
                    'de intentos de inicio de sesión. '
                    'Intente nuevamente más tarde.'
                ),
            ),
            status=429,
        )

        return respuesta

    # ======================================
    # REDIRECCION DESPUES DEL INGRESO
    # ======================================

    def get_success_url(self):

        if self.request.user.debe_cambiar_password:

            return reverse_lazy(
                'usuarios:cambiar_password'
            )

        return reverse_lazy('panel:inicio')

    # ======================================
    # CONTROL DE INTENTOS FALLIDOS CAPTCHA
    # ======================================

    def form_invalid(self, form):

        usuario = normalizar_nombre_usuario(
            form.cleaned_data.get('username', '')
        )

        credenciales = {
            'username': usuario,
        }

        if 'captcha' in form.errors:

            errores = form.errors.as_data().get(
                'captcha',
                [],
            )

            motivo = 'CAPTCHA_INVALIDO_O_EXPIRADO'

            if any(
                error.code == 'required'
                for error in errores
            ):

                motivo = 'CAPTCHA_OMITIDO'

            # Registrar el intento en Django Axes.

            AxesProxyHandler.user_login_failed(
                sender=self.__class__,
                credentials=credenciales,
                request=self.request,
            )

            bloqueado = not AxesProxyHandler.is_allowed(
                self.request,
                credenciales,
            )

            # Registrar el intento fallido por CAPTCHA.

            registrar_evento(
                accion=(
                    EventoAuditoria.Accion.LOGIN_FALLIDO
                ),
                resultado=(
                    EventoAuditoria.Resultado.FALLIDO
                ),
                request=self.request,
                nombre_usuario=usuario,
                modulo='usuarios',
                recurso='autenticacion',
                descripcion=(
                    'Intento de autenticación rechazado '
                    'por validación CAPTCHA.'
                ),
                detalles={
                    'motivo': motivo,
                },
                codigo_http=429 if bloqueado else 200,
            )

            if bloqueado:

                registrar_bloqueo_fuerza_bruta(
                    request=self.request,
                    nombre_usuario=usuario,
                )

                return self.respuesta_bloqueo()

        # ==================================
        # VERIFICAR BLOQUEO POR CREDENCIALES
        # ==================================

        # Los fallos de usuario y contraseña
        # son registrados mediante las señales
        # de autenticacion de Django.

        if getattr(
            self.request,
            'axes_locked_out',
            False,
        ):

            registrar_bloqueo_fuerza_bruta(
                request=self.request,
                nombre_usuario=usuario,
            )

            return self.respuesta_bloqueo()

        return super().form_invalid(form)


# ==========================================
# CAMBIO DE CONTRASENA CON AUDITORIA
# ==========================================

@never_cache
@login_required
def cambiar_password(request):

    if request.method == 'POST':

        form = PasswordChangeForm(
            request.user,
            request.POST,
        )

        if form.is_valid():

            # Identificar si el cambio era obligatorio.

            cambio_obligatorio = (
                request.user.debe_cambiar_password
            )

            with transaction.atomic():

                usuario = form.save(commit=False)

                usuario.debe_cambiar_password = False

                usuario.save(
                    update_fields=[
                        'password',
                        'debe_cambiar_password',
                    ]
                )

                # ==============================
                # AUDITORIA DE CAMBIO EXITOSO
                # ==============================

                motivo = (
                    'CAMBIO_OBLIGATORIO_COMPLETADO'
                    if cambio_obligatorio
                    else 'CAMBIO_VOLUNTARIO'
                )

                registrar_evento(
                    accion=(
                        EventoAuditoria.Accion.CAMBIO_PASSWORD
                    ),
                    resultado=(
                        EventoAuditoria.Resultado.EXITOSO
                    ),
                    request=request,
                    usuario=usuario,
                    modulo='usuarios',
                    recurso='seguridad_cuenta',
                    descripcion=(
                        'Contraseña actualizada correctamente.'
                    ),
                    detalles={
                        'motivo': motivo,
                        'usuario_id': usuario.pk,
                    },
                    codigo_http=302,
                )

            # Mantener la sesion autenticada.

            update_session_auth_hash(
                request,
                usuario,
            )

            messages.success(
                request,
                'Contraseña actualizada correctamente.'
            )

            return redirect('panel:inicio')

        # ==================================
        # AUDITORIA DE CAMBIO FALLIDO
        # ==================================

        errores = form.errors.as_data()

        motivo = 'VALIDACION_PASSWORD_FALLIDA'

        if any(
            error.code == 'password_incorrect'
            for error in errores.get(
                'old_password',
                [],
            )
        ):

            motivo = 'PASSWORD_ACTUAL_INCORRECTO'

        elif any(
            error.code == 'password_mismatch'
            for error in errores.get(
                'new_password2',
                [],
            )
        ):

            motivo = 'PASSWORD_NO_COINCIDE'

        registrar_evento(
            accion=(
                EventoAuditoria.Accion.CAMBIO_PASSWORD
            ),
            resultado=(
                EventoAuditoria.Resultado.FALLIDO
            ),
            request=request,
            usuario=request.user,
            modulo='usuarios',
            recurso='seguridad_cuenta',
            descripcion=(
                'Intento de cambio de contraseña rechazado.'
            ),
            detalles={
                'motivo': motivo,
                'usuario_id': request.user.pk,
            },
            codigo_http=200,
        )

    else:

        form = PasswordChangeForm(
            request.user
        )

    return render(
        request,
        'usuarios/cambiar_password.html',
        {'form': form},
    )