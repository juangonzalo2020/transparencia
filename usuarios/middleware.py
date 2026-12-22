import logging

from django.core.cache import cache
from django.http import HttpResponse
from django.utils.html import format_html

from .models import ControlSolicitud

from .seguridad import (
    controlar_solicitud,
    respuesta_limite_solicitudes,
)

from .auditoria_seguridad import (
    registrar_limite_solicitudes,
    registrar_error_control_solicitudes,
)


logger = logging.getLogger(__name__)


# ==========================================
# CONFIGURACION DE AUDITORIA
# ==========================================

INTERVALO_AUDITORIA_ERROR = 60


# ==========================================
# MIDDLEWARE DE SEGURIDAD INSTITUCIONAL
# ==========================================

class SeguridadSolicitudesMiddleware:

    RUTAS_PROTEGIDAS = {

        '/captcha/refresh/': (
            ControlSolicitud.Recurso.CAPTCHA_REFRESH
        ),

        '/cuentas/login/': (
            ControlSolicitud.Recurso.LOGIN_INSTITUCIONAL
        ),

        '/admin/login/': (
            ControlSolicitud.Recurso.LOGIN_ADMINISTRATIVO
        ),

    }

    def __init__(self, get_response):

        self.get_response = get_response

    def __call__(self, request):

        ruta = request.path_info

        recurso = self.RUTAS_PROTEGIDAS.get(ruta)

        # Las rutas no protegidas continúan normalmente.

        if recurso is None:

            return self.get_response(request)

        # ==================================
        # CONTROLAR CANTIDAD DE SOLICITUDES
        # ==================================

        resultado = controlar_solicitud(
            request,
            recurso,
        )

        if resultado['permitido']:

            return self.get_response(request)

        # ==================================
        # AUDITORIA DE SEGURIDAD
        # ==================================

        self.auditar_bloqueo(
            request,
            recurso,
            resultado,
        )

        # ==================================
        # RESPUESTA JSON PARA CAPTCHA
        # ==================================

        if recurso == ControlSolicitud.Recurso.CAPTCHA_REFRESH:

            return respuesta_limite_solicitudes(
                resultado
            )

        # ==================================
        # RESPUESTA HTML DE AUTENTICACION
        # ==================================

        return self.respuesta_bloqueo(
            resultado,
            ruta,
        )

    # ======================================
    # AUDITORIA DE SOLICITUDES RECHAZADAS
    # ======================================

    def auditar_bloqueo(
        self,
        request,
        recurso,
        resultado,
    ):

        try:

            # ==============================
            # LIMITE DE SOLICITUDES HTTP 429
            # ==============================

            if resultado['disponible']:

                if resultado.get(
                    'primer_bloqueo',
                    False,
                ):

                    registrar_limite_solicitudes(
                        request=request,
                        recurso=recurso,
                    )

                return

            # ==============================
            # INDISPONIBILIDAD HTTP 503
            # ==============================

            clave_cache = (
                f'plataforma_bi:seguridad:'
                f'error_control:{recurso}'
            )

            registrar_error = cache.add(
                clave_cache,
                True,
                timeout=INTERVALO_AUDITORIA_ERROR,
            )

            if registrar_error:

                registrar_error_control_solicitudes(
                    request=request,
                    recurso=recurso,
                )

        except Exception as error:

            # Un fallo de auditoria no debe permitir
            # el acceso ni impedir la respuesta
            # de seguridad correspondiente.

            logger.error(
                'No fue posible auditar el bloqueo '
                'de solicitudes. Tipo de error: %s',
                type(error).__name__,
            )

    # ======================================
    # PAGINA INSTITUCIONAL DE BLOQUEO
    # ======================================

    def respuesta_bloqueo(self, resultado, ruta):

        espera = resultado['reintentar_en']

        if resultado['disponible']:

            codigo_http = 429

            titulo = 'Límite de solicitudes alcanzado'

            mensaje = (
                'Por motivos de seguridad, se ha superado '
                'el número máximo de solicitudes permitidas.'
            )

        else:

            codigo_http = 503

            titulo = 'Servicio temporalmente no disponible'

            mensaje = (
                'El servicio de seguridad no se encuentra '
                'disponible en este momento.'
            )

        contenido = format_html(
            """
            <!DOCTYPE html>
            <html lang="es">
            <head>
                <meta charset="UTF-8">

                <meta name="viewport"
                      content="width=device-width,
                               initial-scale=1.0">

                <title>Seguridad | Plataforma BI</title>

                <style>

                    body {{
                        font-family: Arial, sans-serif;
                        background: #F2F4F7;
                        margin: 0;
                        padding: 25px;
                    }}

                    .contenedor {{
                        max-width: 550px;
                        margin: 70px auto;
                        padding: 35px;
                        background: white;
                        border-radius: 12px;
                        border-top: 6px solid #BCA45E;
                        box-shadow: 0 4px 20px #0001;
                        text-align: center;
                    }}

                    h1 {{
                        color: #303030;
                        font-size: 26px;
                    }}

                    h2 {{
                        color: #B91C1C;
                        font-size: 21px;
                    }}

                    p {{
                        color: #666666;
                        line-height: 1.7;
                    }}

                    .espera {{
                        background: #F7F5EF;
                        border: 1px solid #BCA45E;
                        border-radius: 8px;
                        padding: 18px;
                        margin: 25px 0;
                        color: #80692F;
                        font-weight: bold;
                    }}

                    .boton {{
                        display: inline-block;
                        padding: 13px 25px;
                        color: white;
                        background: #303030;
                        border-radius: 6px;
                        text-decoration: none;
                    }}

                    .boton:hover {{
                        background: #80692F;
                    }}

                    .pie {{
                        margin-top: 30px;
                        font-size: 12px;
                    }}

                </style>

            </head>

            <body>

                <main class="contenedor">

                    <h1>Plataforma BI</h1>

                    <p>
                        Sistema Institucional de
                        Inteligencia de Negocios
                    </p>

                    <h2>{}</h2>

                    <p>{}</p>

                    <div class="espera">

                        Intente nuevamente en
                        {} segundos.

                    </div>

                    <a class="boton" href="{}">

                        Volver al inicio de sesión

                    </a>

                    <p class="pie">

                        Acceso exclusivo para
                        personal autorizado.

                    </p>

                </main>

            </body>

            </html>
            """,

            titulo,
            mensaje,
            espera,
            ruta,

        )

        respuesta = HttpResponse(
            contenido,
            status=codigo_http,
        )

        respuesta['Retry-After'] = str(espera)

        respuesta['Cache-Control'] = 'no-store'

        respuesta['X-Content-Type-Options'] = 'nosniff'

        return respuesta