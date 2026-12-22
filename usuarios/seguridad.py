import logging
import math

from datetime import timedelta
from ipaddress import ip_address

from django.db import transaction, DatabaseError
from django.http import JsonResponse
from django.utils import timezone

from .models import ControlSolicitud


logger = logging.getLogger(__name__)


# ==========================================
# POLITICAS DE SEGURIDAD
# ==========================================

LIMITES_SOLICITUDES = {

    ControlSolicitud.Recurso.CAPTCHA_REFRESH: {
        'limite': 10,
        'segundos': 60,
    },

    ControlSolicitud.Recurso.LOGIN_INSTITUCIONAL: {
        'limite': 30,
        'segundos': 60,
    },

    ControlSolicitud.Recurso.LOGIN_ADMINISTRATIVO: {
        'limite': 30,
        'segundos': 60,
    },

}


# ==========================================
# OBTENER DIRECCION IP
# ==========================================

def obtener_ip(request):

    direccion = request.META.get(
        'REMOTE_ADDR',
        '',
    )

    try:

        ip = ip_address(direccion)

        if getattr(ip, 'ipv4_mapped', None):

            ip = ip.ipv4_mapped

        return str(ip)

    except (ValueError, TypeError):

        return None


# ==========================================
# CONTROL TRANSACCIONAL DE SOLICITUDES
# ==========================================

def controlar_solicitud(request, recurso):

    if recurso not in LIMITES_SOLICITUDES:

        raise ValueError(
            'Recurso de seguridad no configurado.'
        )

    configuracion = LIMITES_SOLICITUDES[recurso]

    limite = configuracion['limite']

    segundos = configuracion['segundos']

    direccion_ip = obtener_ip(request)

    if direccion_ip is None:

        return {

            'permitido': False,

            'disponible': False,

            'limite': limite,

            'restantes': 0,

            'reintentar_en': segundos,

            'primer_bloqueo': False,

        }

    try:

        with transaction.atomic():

            control, _ = (
                ControlSolicitud.objects
                .select_for_update()
                .get_or_create(

                    direccion_ip=direccion_ip,

                    recurso=recurso,

                    defaults={
                        'ventana_inicio': timezone.now(),
                        'cantidad': 0,
                    },

                )
            )

            ahora = timezone.now()

            vencimiento = (
                control.ventana_inicio
                + timedelta(seconds=segundos)
            )

            # ==================================
            # REINICIAR INTERVALO VENCIDO
            # ==================================

            if ahora >= vencimiento:

                control.ventana_inicio = ahora

                control.cantidad = 0

                vencimiento = (
                    ahora
                    + timedelta(seconds=segundos)
                )

            # ==================================
            # VERIFICAR LIMITE DE SOLICITUDES
            # ==================================

            if control.cantidad >= limite:

                espera = max(
                    1,
                    math.ceil(
                        (vencimiento - ahora)
                        .total_seconds()
                    ),
                )

                # Identificar el primer bloqueo
                # dentro de la ventana vigente.

                primer_bloqueo = (
                    control.cantidad == limite
                )

                if primer_bloqueo:

                    # El valor limite + 1 indica
                    # que ya se produjo un bloqueo.

                    control.cantidad = limite + 1

                    control.save(
                        update_fields=[
                            'cantidad',
                            'fecha_actualizacion',
                        ]
                    )

                return {

                    'permitido': False,

                    'disponible': True,

                    'limite': limite,

                    'restantes': 0,

                    'reintentar_en': espera,

                    'primer_bloqueo': primer_bloqueo,

                }

            # ==================================
            # INCREMENTAR CONTADOR
            # ==================================

            control.cantidad += 1

            control.save(

                update_fields=[
                    'ventana_inicio',
                    'cantidad',
                    'fecha_actualizacion',
                ]

            )

            return {

                'permitido': True,

                'disponible': True,

                'limite': limite,

                'restantes': max(
                    0,
                    limite - control.cantidad,
                ),

                'reintentar_en': 0,

                'primer_bloqueo': False,

            }

    except DatabaseError as error:

        logger.error(

            'Error en el control de solicitudes. '
            'Tipo de error: %s',

            type(error).__name__,

        )

        # Rechazar solicitudes cuando el mecanismo
        # de seguridad no se encuentra disponible.

        return {

            'permitido': False,

            'disponible': False,

            'limite': limite,

            'restantes': 0,

            'reintentar_en': segundos,

            'primer_bloqueo': False,

        }


# ==========================================
# RESPUESTA DE SEGURIDAD
# ==========================================

def respuesta_limite_solicitudes(resultado):

    espera = resultado['reintentar_en']

    disponible = resultado['disponible']

    if disponible:

        codigo_http = 429

        mensaje = (
            'Se ha superado el límite de solicitudes. '
            f'Intente nuevamente en {espera} segundos.'
        )

    else:

        codigo_http = 503

        mensaje = (
            'El servicio de seguridad no está '
            'disponible temporalmente.'
        )

    respuesta = JsonResponse(

        {
            'error': True,
            'mensaje': mensaje,
            'reintentar_en': espera,
        },

        status=codigo_http,

        json_dumps_params={
            'ensure_ascii': False,
        },

    )

    respuesta['Retry-After'] = str(espera)

    respuesta['Cache-Control'] = 'no-store'

    respuesta['X-Content-Type-Options'] = 'nosniff'

    return respuesta