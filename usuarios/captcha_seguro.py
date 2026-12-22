
import re
import logging

from django.core.exceptions import ValidationError
from django.core.signing import Signer, BadSignature
from django.db import transaction, DatabaseError
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.urls import reverse
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.cache import never_cache

from captcha.models import CaptchaStore
from captcha.fields import CaptchaField, CaptchaTextInput


logger = logging.getLogger(__name__)


# ==========================================
# CONFIGURACION DE SEGURIDAD
# ==========================================

CLAVE_SESION = 'captcha_seguro_activo'

PATRON_CLAVE = re.compile(r'^[a-fA-F0-9]{40}$')


# ==========================================
# IDENTIFICACION DE LA SESION
# ==========================================

def obtener_sesion(request, crear=False):

    if request is None:
        return None

    # Cargar la sesion desde PostgreSQL.

    activo = request.session.get(
        CLAVE_SESION,
        False
    )

    if crear:

        if not activo:

            request.session[CLAVE_SESION] = True

        if not request.session.session_key:

            request.session.save()

    elif not activo:

        return None

    return request.session.session_key


# ==========================================
# FIRMA CRIPTOGRAFICA
# ==========================================

def obtener_firmante(request, crear=False):

    sesion = obtener_sesion(
        request,
        crear=crear
    )

    if not sesion:
        return None

    return Signer(
        salt=f'plataforma.bi.captcha.v2.{sesion}'
    )


def firmar_clave(request, clave):

    firmante = obtener_firmante(
        request,
        crear=True
    )

    return firmante.sign(clave)


def obtener_clave_original(request, token):

    if not isinstance(token, str):
        return None

    if not token or len(token) > 200:
        return None

    firmante = obtener_firmante(request)

    if firmante is None:
        return None

    try:

        clave = firmante.unsign(token)

    except BadSignature:

        return None

    if not PATRON_CLAVE.fullmatch(clave):
        return None

    return clave


# ==========================================
# GENERACION SEGURA DEL CAPTCHA
# ==========================================

def generar_captcha_seguro(request):

    firmante = obtener_firmante(
        request,
        crear=True
    )

    clave = CaptchaStore.generate_key()

    return firmante.sign(clave)


# ==========================================
# INVALIDACION DEL CAPTCHA
# ==========================================

def invalidar_captcha(request, token):

    clave = obtener_clave_original(
        request,
        token
    )

    if clave is None:
        return False

    with transaction.atomic():

        captcha = (
            CaptchaStore.objects
            .select_for_update()
            .filter(hashkey=clave)
            .first()
        )

        if captcha is None:
            return False

        captcha.delete()

    return True


# ==========================================
# VALIDACION Y CONSUMO TRANSACCIONAL
# ==========================================

def validar_captcha_seguro(
    request,
    token,
    respuesta
):

    clave = obtener_clave_original(
        request,
        token
    )

    if clave is None:
        return False

    respuesta = str(
        respuesta or ''
    ).strip().lower()

    valido = False

    with transaction.atomic():

        captcha = (
            CaptchaStore.objects
            .select_for_update()
            .filter(hashkey=clave)
            .first()
        )

        if captcha is None:
            return False

        vigente = (
            captcha.expiration > timezone.now()
        )

        if vigente:

            valido = constant_time_compare(
                captcha.response,
                respuesta
            )

        # Consumir incluso cuando la respuesta
        # es incorrecta o el codigo ha expirado.

        captcha.delete()

    return valido


# ==========================================
# RENOVACION ATOMICA
# ==========================================

def reemplazar_captcha_seguro(
    request,
    token_anterior
):

    clave_anterior = obtener_clave_original(
        request,
        token_anterior
    )

    if clave_anterior is None:
        return None

    firmante = obtener_firmante(request)

    if firmante is None:
        return None

    with transaction.atomic():

        captcha_anterior = (
            CaptchaStore.objects
            .select_for_update()
            .filter(hashkey=clave_anterior)
            .first()
        )

        if captcha_anterior is None:
            return None

        # Eliminar el codigo anterior.

        captcha_anterior.delete()

        # Generar el nuevo codigo dentro
        # de la misma transaccion.

        nueva_clave = CaptchaStore.generate_key()

        nuevo_token = firmante.sign(
            nueva_clave
        )

        datos = {

            'key': nuevo_token,

            'image_url': reverse(
                'captcha-image',
                kwargs={'key': nueva_clave}
            ),

            'audio_url': None,

        }

    return datos


# ==========================================
# WIDGET CAPTCHA PERSONALIZADO
# ==========================================

class CaptchaSeguroWidget(CaptchaTextInput):

    request = None

    def fetch_captcha_store(
        self,
        name,
        value,
        attrs=None,
        generator=None
    ):

        if self.request is None:

            raise RuntimeError(
                'El widget CAPTCHA requiere '
                'una solicitud HTTP.'
            )

        token = generar_captcha_seguro(
            self.request
        )

        clave = obtener_clave_original(
            self.request,
            token
        )

        # El formulario recibe la clave firmada.

        self._value = [
            token,
            ''
        ]

        # La imagen utiliza la clave original.

        self._key = clave

        self.id_ = self.build_attrs(
            attrs or {}
        ).get('id', None)


# ==========================================
# CAMPO CAPTCHA PERSONALIZADO
# ==========================================

class CaptchaSeguroField(CaptchaField):

    request = None

    def __init__(self, *args, **kwargs):

        kwargs['widget'] = CaptchaSeguroWidget()

        super().__init__(*args, **kwargs)

    def vincular_request(self, request):

        self.request = request

        self.widget.request = request

    def clean(self, value):

        if self.request is None:

            raise ValidationError(
                'No se pudo validar el código '
                'de seguridad.',
                code='invalid'
            )

        if not isinstance(value, (list, tuple)):

            value = ['', '']

        if len(value) != 2:

            value = ['', '']

        token = value[0]

        respuesta = value[1]

        valido = validar_captcha_seguro(
            self.request,
            token,
            respuesta
        )

        if not respuesta or not str(respuesta).strip():

            raise ValidationError(

                self.error_messages.get(
                    'required',
                    'Debe ingresar el código de seguridad.'
                ),

                code='required'

            )

        if not valido:

            raise ValidationError(

                self.error_messages.get(
                    'invalid',
                    'El código de seguridad es incorrecto '
                    'o ha expirado.'
                ),

                code='invalid'

            )

        return ''


# ==========================================
# RENOVACION SEGURA MEDIANTE POST
# ==========================================

@never_cache
@require_POST
@csrf_protect
def renovar_captcha_seguro(request):

    token_anterior = request.POST.get(
        'clave_anterior',
        ''
    )

    try:

        datos = reemplazar_captcha_seguro(
            request,
            token_anterior
        )

        if datos is None:

            respuesta = JsonResponse(

                {
                    'error': True,
                    'mensaje': (
                        'El código anterior ya no es válido. '
                        'Recargue la página.'
                    ),
                },

                status=409,

            )

        else:

            respuesta = JsonResponse(datos)

    except DatabaseError:

        logger.exception(
            'Error durante la renovación CAPTCHA.'
        )

        respuesta = JsonResponse(

            {
                'error': True,
                'mensaje': (
                    'No se pudo generar un nuevo '
                    'código de seguridad.'
                ),
            },

            status=503,

        )

    respuesta['Cache-Control'] = 'no-store'

    respuesta['X-Content-Type-Options'] = 'nosniff'

    return respuesta
