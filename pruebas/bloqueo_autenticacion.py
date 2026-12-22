
from uuid import uuid4
from html.parser import HTMLParser

from django.test import Client, override_settings
from django.db import transaction
from django.core.signing import Signer
from django.contrib.auth import SESSION_KEY

from axes.models import AccessAttempt
from captcha.models import CaptchaStore

from usuarios.models import Usuario
from auditoria.models import EventoAuditoria


IP_PRUEBA = '192.0.2.160'
IP_ALTERNATIVA = '192.0.2.161'

LOGIN_INSTITUCIONAL = '/cuentas/login/'
LOGIN_ADMINISTRATIVO = '/admin/login/'

PASSWORD_PRUEBA = f'Prueba!{uuid4().hex}Aa9'
PASSWORD_INCORRECTO = f'Incorrecto!{uuid4().hex}'

pruebas_superadas = 0


class FormularioParser(HTMLParser):

    def __init__(self):
        super().__init__()
        self.campos = {}

    def handle_starttag(self, tag, attrs):

        if tag != 'input':
            return

        atributos = dict(attrs)
        nombre = atributos.get('name')

        if nombre:
            self.campos[nombre] = atributos.get(
                'value', ''
            )


def verificar(condicion, mensaje):

    global pruebas_superadas

    if not condicion:
        raise AssertionError(mensaje)

    pruebas_superadas += 1

    print(f'[OK] {mensaje}')


def obtener_formulario(cliente, ruta, ip):

    respuesta = cliente.get(
        ruta,
        REMOTE_ADDR=ip
    )

    if respuesta.status_code != 200:
        raise AssertionError(
            f'GET {ruta}: HTTP {respuesta.status_code}'
        )

    parser = FormularioParser()

    parser.feed(
        respuesta.content.decode('utf-8')
    )

    token = parser.campos.get('captcha_0')

    csrf = parser.campos.get(
        'csrfmiddlewaretoken'
    )

    if not token or not csrf:
        raise AssertionError(
            'No se encontraron CAPTCHA y CSRF.'
        )

    sesion = cliente.session.session_key

    firmante = Signer(
        salt=f'plataforma.bi.captcha.v2.{sesion}'
    )

    clave = firmante.unsign(token)

    captcha = CaptchaStore.objects.get(
        hashkey=clave
    )

    return {
        'captcha_0': token,
        'captcha_1': captcha.response,
        'csrfmiddlewaretoken': csrf,
    }


def intentar_login(
    cliente,
    ruta,
    usuario,
    password,
    ip,
    modo='correcto'
):

    datos = obtener_formulario(
        cliente,
        ruta,
        ip
    )

    datos.update({
        'username': usuario,
        'password': password,
    })

    if modo == 'omitido':
        datos['captcha_1'] = ''

    elif modo == 'incorrecto':
        datos['captcha_1'] = '000000000'

    respuesta = cliente.post(
        ruta,
        datos,
        REMOTE_ADDR=ip
    )

    print(
        f'    {ruta} | '
        f'CAPTCHA: {modo} | '
        f'HTTP: {respuesta.status_code}'
    )

    return respuesta


def cantidad_fallos(usuario, ip):

    registros = AccessAttempt.objects.filter(
        username=usuario,
        ip_address=ip
    )

    return sum(
        registros.values_list(
            'failures_since_start',
            flat=True
        )
    )


def autenticado(cliente):

    return SESSION_KEY in cliente.session


def ejecutar_pruebas():

    identificador = uuid4().hex[:12]

    nombre_usuario = (
        f'prueba_axes_{identificador}'
    )

    nombre_alternativo = (
        f'prueba_otro_{identificador}'
    )

    total_usuarios = Usuario.objects.count()

    total_auditoria = (
        EventoAuditoria.objects.count()
    )

    print('=' * 65)
    print('PRUEBA INTEGRAL DE BLOQUEO DJANGO AXES')
    print('=' * 65)

    with override_settings(
        ALLOWED_HOSTS=['testserver', 'localhost']
    ):

        with transaction.atomic():

            try:

                usuario = Usuario.objects.create_user(
                    username=nombre_usuario,
                    password=PASSWORD_PRUEBA,
                    rol=Usuario.Rol.ADMINISTRADOR,
                    is_active=True,
                    is_staff=True,
                    debe_cambiar_password=False,
                )

                otro_usuario = (
                    Usuario.objects.create_user(
                        username=nombre_alternativo,
                        password=PASSWORD_PRUEBA,
                        rol=Usuario.Rol.OPERADOR,
                        is_active=True,
                        debe_cambiar_password=False,
                    )
                )

                cliente = Client(
                    enforce_csrf_checks=True
                )

                verificar(
                    cantidad_fallos(
                        usuario.username,
                        IP_PRUEBA
                    ) == 0,
                    'Usuario temporal sin fallos previos.'
                )

                escenarios = [
                    (
                        LOGIN_INSTITUCIONAL,
                        PASSWORD_PRUEBA,
                        'omitido',
                    ),
                    (
                        LOGIN_ADMINISTRATIVO,
                        PASSWORD_PRUEBA,
                        'incorrecto',
                    ),
                    (
                        LOGIN_INSTITUCIONAL,
                        PASSWORD_INCORRECTO,
                        'correcto',
                    ),
                    (
                        LOGIN_ADMINISTRATIVO,
                        PASSWORD_INCORRECTO,
                        'correcto',
                    ),
                    (
                        LOGIN_INSTITUCIONAL,
                        PASSWORD_PRUEBA,
                        'incorrecto',
                    ),
                ]

                print('\n1. INTENTOS FALLIDOS')

                for numero, escenario in enumerate(
                    escenarios,
                    start=1
                ):

                    ruta, password, modo = escenario

                    respuesta = intentar_login(
                        cliente,
                        ruta,
                        usuario.username,
                        password,
                        IP_PRUEBA,
                        modo
                    )

                    verificar(
                        not autenticado(cliente),
                        f'Intento {numero}: acceso rechazado.'
                    )

                    fallos = cantidad_fallos(
                        usuario.username,
                        IP_PRUEBA
                    )

                    verificar(
                        fallos == numero,
                        f'Intento {numero}: contador igual a {numero}.'
                    )

                    esperado = (
                        429 if numero == 5 else 200
                    )

                    verificar(
                        respuesta.status_code == esperado,
                        f'Intento {numero}: HTTP {esperado}.'
                    )

                print('\n2. BLOQUEO INSTITUCIONAL')

                respuesta = intentar_login(
                    cliente,
                    LOGIN_INSTITUCIONAL,
                    usuario.username,
                    PASSWORD_PRUEBA,
                    IP_PRUEBA
                )

                verificar(
                    not autenticado(cliente),
                    'Credenciales correctas rechazadas durante bloqueo.'
                )

                verificar(
                    respuesta.status_code == 429,
                    'Bloqueo institucional devuelve HTTP 429.'
                )

                print('\n3. BLOQUEO ADMINISTRATIVO')

                respuesta = intentar_login(
                    cliente,
                    LOGIN_ADMINISTRATIVO,
                    usuario.username,
                    PASSWORD_PRUEBA,
                    IP_PRUEBA
                )

                verificar(
                    not autenticado(cliente),
                    'No es posible evadir el bloqueo mediante admin.'
                )

                verificar(
                    respuesta.status_code == 429,
                    'Bloqueo administrativo devuelve HTTP 429.'
                )

                print('\n4. AISLAMIENTO POR USUARIO')

                cliente_otro = Client(
                    enforce_csrf_checks=True
                )

                respuesta = intentar_login(
                    cliente_otro,
                    LOGIN_INSTITUCIONAL,
                    otro_usuario.username,
                    PASSWORD_PRUEBA,
                    IP_PRUEBA
                )

                verificar(
                    autenticado(cliente_otro),
                    'Otro usuario puede autenticarse desde la misma IP.'
                )

                verificar(
                    respuesta.status_code == 302,
                    'Autenticacion alternativa redirige correctamente.'
                )

                print('\n5. AISLAMIENTO POR IP')

                cliente_ip = Client(
                    enforce_csrf_checks=True
                )

                respuesta = intentar_login(
                    cliente_ip,
                    LOGIN_INSTITUCIONAL,
                    usuario.username,
                    PASSWORD_PRUEBA,
                    IP_ALTERNATIVA
                )

                verificar(
                    autenticado(cliente_ip),
                    'Mismo usuario autorizado desde otra IP.'
                )

                print('\n6. AUDITORIA')

                eventos = EventoAuditoria.objects.filter(
                    nombre_usuario=usuario.username
                )

                verificar(
                    eventos.filter(
                        accion=EventoAuditoria.Accion.LOGIN_FALLIDO
                    ).count() >= 5,
                    'Intentos fallidos registrados en auditoria.'
                )

                verificar(
                    eventos.filter(
                        accion=EventoAuditoria.Accion.ACCESO_DENEGADO,
                        detalles__motivo='BLOQUEO_FUERZA_BRUTA'
                    ).exists(),
                    'Bloqueo registrado en auditoria.'
                )

                print('\n7. PROTECCION DE DATOS SENSIBLES')

                registros = AccessAttempt.objects.filter(
                    username=usuario.username
                )

                for registro in registros:

                    contenido = (
                        registro.get_data
                        + registro.post_data
                    )

                    verificar(
                        PASSWORD_PRUEBA not in contenido,
                        'Password correcto no almacenado en texto plano.'
                    )

                    verificar(
                        PASSWORD_INCORRECTO not in contenido,
                        'Password incorrecto no almacenado en texto plano.'
                    )

                print('\n8. REVERSION DE CAMBIOS')

            finally:

                transaction.set_rollback(True)

    verificar(
        not Usuario.objects.filter(
            username__in=[
                nombre_usuario,
                nombre_alternativo,
            ]
        ).exists(),
        'Usuarios temporales eliminados mediante rollback.'
    )

    verificar(
        not AccessAttempt.objects.filter(
            username__in=[
                nombre_usuario,
                nombre_alternativo,
            ]
        ).exists(),
        'Intentos temporales revertidos.'
    )

    verificar(
        Usuario.objects.count() == total_usuarios,
        'Cantidad original de usuarios conservada.'
    )

    verificar(
        EventoAuditoria.objects.count() == total_auditoria,
        'Cantidad original de eventos de auditoria conservada.'
    )

    print('\n' + '=' * 65)

    print(
        f'PRUEBAS SUPERADAS: {pruebas_superadas}'
    )

    print('RESULTADO: SATISFACTORIO')

    print('=' * 65)


ejecutar_pruebas()
