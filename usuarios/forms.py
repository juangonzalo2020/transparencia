from django import forms

from django.contrib.auth.forms import (
    AuthenticationForm,
)

from django.contrib.admin.forms import (
    AdminAuthenticationForm,
)

from django.core.exceptions import ValidationError

from axes.handlers.proxy import AxesProxyHandler

from auditoria.models import EventoAuditoria
from auditoria.servicios import registrar_evento

from .captcha_seguro import CaptchaSeguroField

from .auditoria_seguridad import (
    registrar_bloqueo_fuerza_bruta,
    normalizar_nombre_usuario,
)


# ==========================================
# FORMULARIO DE AUTENTICACION INSTITUCIONAL
# ==========================================

class LoginCaptchaForm(AuthenticationForm):

    username = forms.CharField(
        label='Usuario',
        max_length=150,
        widget=forms.TextInput(
            attrs={
                'placeholder': 'Ingrese su usuario',
                'autocomplete': 'username',
                'autofocus': True,
                'class': 'form-control',
            }
        ),
    )

    password = forms.CharField(
        label='Contraseña',
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                'placeholder': 'Ingrese su contraseña',
                'autocomplete': 'current-password',
                'class': 'form-control',
            }
        ),
    )

    captcha = CaptchaSeguroField(
        label='Código de seguridad',
        required=True,
        error_messages={
            'invalid': (
                'El código de seguridad es incorrecto '
                'o ha expirado. Intente nuevamente.'
            ),
            'required': (
                'Debe ingresar el código de seguridad.'
            ),
        },
    )

    error_messages = {
        'invalid_login': (
            'Usuario o contraseña incorrectos.'
        ),
        'inactive': (
            'No se pudo iniciar sesión.'
        ),
    }

    # ======================================
    # VINCULAR CAPTCHA A LA SOLICITUD HTTP
    # ======================================

    def __init__(self, request=None, *args, **kwargs):

        super().__init__(
            request,
            *args,
            **kwargs,
        )

        self.fields['captcha'].vincular_request(
            request
        )

    # ======================================
    # VALIDACION ANTES DE AUTENTICAR
    # ======================================

    def clean(self):

        if 'captcha' in self.errors:

            return self.cleaned_data

        return super().clean()


# ==========================================
# FORMULARIO DE AUTENTICACION ADMINISTRATIVA
# ==========================================

class AdminLoginCaptchaForm(AdminAuthenticationForm):

    captcha = CaptchaSeguroField(
        label='Código de seguridad',
        required=True,
        error_messages={
            'invalid': (
                'El código de seguridad es incorrecto '
                'o ha expirado. Intente nuevamente.'
            ),
            'required': (
                'Debe ingresar el código de seguridad.'
            ),
        },
    )

    # ======================================
    # VINCULAR CAPTCHA A LA SOLICITUD HTTP
    # ======================================

    def __init__(self, request=None, *args, **kwargs):

        super().__init__(
            request,
            *args,
            **kwargs,
        )

        self.fields['captcha'].vincular_request(
            request
        )

    # ======================================
    # CONTROL DE INTENTOS DE AUTENTICACION
    # ======================================

    def clean(self):

        usuario = normalizar_nombre_usuario(
            self.cleaned_data.get('username', '')
        )

        credenciales = {
            'username': usuario,
        }

        # ==================================
        # VERIFICAR BLOQUEO TEMPORAL AXES
        # ==================================

        if not AxesProxyHandler.is_allowed(
            self.request,
            credenciales,
        ):

            self.request.axes_locked_out = True

            registrar_bloqueo_fuerza_bruta(
                request=self.request,
                nombre_usuario=usuario,
            )

            raise ValidationError(
                'Acceso temporalmente bloqueado. '
                'Intente nuevamente más tarde.',
                code='acceso_bloqueado',
            )

        # ==================================
        # VERIFICAR ERRORES DEL CAPTCHA
        # ==================================

        if 'captcha' in self.errors:

            errores = self.errors.as_data().get(
                'captcha',
                [],
            )

            motivo = 'CAPTCHA_INVALIDO_O_EXPIRADO'

            if any(
                error.code == 'required'
                for error in errores
            ):

                motivo = 'CAPTCHA_OMITIDO'

            # Registrar intento fallido en Django Axes.

            AxesProxyHandler.user_login_failed(
                sender=self.__class__,
                credentials=credenciales,
                request=self.request,
            )

            bloqueado = (
                getattr(
                    self.request,
                    'axes_locked_out',
                    False,
                )
                or not AxesProxyHandler.is_allowed(
                    self.request,
                    credenciales,
                )
            )

            # Registrar intento fallido en auditoria.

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
                recurso='administracion',
                descripcion=(
                    'Intento de acceso administrativo '
                    'rechazado por validación CAPTCHA.'
                ),
                detalles={
                    'motivo': motivo,
                },
                codigo_http=429 if bloqueado else 200,
            )

            # ==================================
            # REGISTRAR BLOQUEO INMEDIATO
            # ==================================

            if bloqueado:

                self.request.axes_locked_out = True

                registrar_bloqueo_fuerza_bruta(
                    request=self.request,
                    nombre_usuario=usuario,
                )

                raise ValidationError(
                    'Acceso temporalmente bloqueado. '
                    'Intente nuevamente más tarde.',
                    code='acceso_bloqueado',
                )

            return self.cleaned_data

        # ==================================
        # AUTENTICACION DE CREDENCIALES
        # ==================================

        try:

            return super().clean()

        except ValidationError:

            if getattr(
                self.request,
                'axes_locked_out',
                False,
            ):

                registrar_bloqueo_fuerza_bruta(
                    request=self.request,
                    nombre_usuario=usuario,
                )

            raise

    # ======================================
    # CONTROL DE ACCESO ADMINISTRATIVO
    # ======================================

    def confirm_login_allowed(self, user):

        super().confirm_login_allowed(user)

        # Impedir acceso administrativo cuando
        # existe un cambio de contraseña pendiente.

        if user.debe_cambiar_password:

            registrar_evento(
                accion=(
                    EventoAuditoria.Accion.ACCESO_DENEGADO
                ),
                resultado=(
                    EventoAuditoria.Resultado.DENEGADO
                ),
                request=self.request,
                usuario=user,
                modulo='usuarios',
                recurso='administracion',
                descripcion=(
                    'Acceso administrativo rechazado '
                    'por cambio de contraseña pendiente.'
                ),
                detalles={
                    'motivo': 'CAMBIO_PASSWORD_PENDIENTE',
                },
            )

            raise ValidationError(
                'Debe actualizar su contraseña desde '
                'el inicio de sesión institucional '
                'antes de acceder a la administración.',
                code='cambio_password_pendiente',
            )