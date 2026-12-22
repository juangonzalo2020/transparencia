
from uuid import uuid4
from datetime import timedelta
from html.parser import HTMLParser

from django.conf import settings
from django.test import Client, override_settings
from django.db import transaction
from django.utils import timezone
from django.core.signing import Signer
from django.contrib.auth import SESSION_KEY

from axes.models import AccessAttempt
from captcha.models import CaptchaStore

from usuarios.models import Usuario
from auditoria.models import EventoAuditoria


# ==========================================
# CONFIGURACION DE LA PRUEBA
# ==========================================

IP_PRUEBA = '192.0.2.170'

LOGIN_INSTITUCIONAL = '/cuentas/login/'
LOGIN_ADMINISTRATIVO = '/admin/login/'

PASSWORD_PRUEBA = f'Prueba!{uuid4().hex}Aa9'
PASSWORD_INCORRECTO = f'Incorrecto!{uuid4().hex}'

pruebas_superadas = 0


# ==========================================
# LECTURA DEL FORMULARIO HTML
# ==========================================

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
                'value',
                ''
            )


# ==========================================
# FUNCION DE VERIFICACION
# ==========================================

def verificar(condicion, mensaje):

    global pruebas_superadas

    if not condicion:

        raise AssertionError(mensaje)

    pruebas_superadas += 1

    print(f'[OK] {mensaje}')


# ==========================================
# OBTENER FORMULARIO Y CAPTCHA DE PRUEBA
# ==========================================

def obtener_formulario(cliente, ruta):

    respuesta = cliente.get(
        ruta,
        REMOTE_ADDR=IP_PRUEBA,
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


# ==========================================
# EJECUTAR INTENTO DE AUTENTICACION
# ==========================================

def intentar_login(
    cliente,
    ruta,
    usuario,
    password,
):

    datos = obtener_formulario(
        cliente,
        ruta,
    )

    datos.update({
        'username': usuario,
        'password': password,
    })

    respuesta = cliente.post(
        ruta,
        datos,
        REMOTE_ADDR=IP_PRUEBA,
    )

    print(
        f'    {ruta} | '
        f'HTTP {respuesta.status_code}'
    )

    return respuesta


# ==========================================
# CONSULTAR INTENTOS DJANGO AXES
# ==========================================

def obtener_intentos(usuario):

    return AccessAttempt.objects.filter(
        username=usuario,
        ip_address=IP_PRUEBA,
    )


def cantidad_fallos(usuario):

    return sum(
        obtener_intentos(usuario).values_list(
            'failures_since_start',
            flat=True,
        )
    )


def autenticado(cliente):

    return SESSION_KEY in cliente.session


# ==========================================
# SIMULAR ANTIGUEDAD DEL BLOQUEO
# ==========================================

def simular_antiguedad(usuario, minutos):

    fecha_simulada = (
        timezone.now()
        - timedelta(minutes=minutos)
    )

    cantidad = obtener_intentos(usuario).update(
        attempt_time=fecha_simulada
    )

    if cantidad == 0:

        raise AssertionError(
            'No existen intentos para simular.'
        )

    print(
        f'    Antiguedad simulada: '
        f'{minutos} minutos.'
    )

    return fecha_simulada


# ==========================================
# GENERAR BLOQUEO DE CINCO INTENTOS
# ==========================================

def generar_bloqueo(cliente, usuario):

    for numero in range(1, 6):

        respuesta = intentar_login(
            cliente,
            LOGIN_INSTITUCIONAL,
            usuario,
            PASSWORD_INCORRECTO,
        )

        verificar(
            not autenticado(cliente),
            f'Intento {numero}: acceso rechazado.'
        )

        verificar(
            cantidad_fallos(usuario) == numero,
            f'Intento {numero}: contador correcto.'
        )

        esperado = 429 if numero == 5 else 200

        verificar(
            respuesta.status_code == esperado,
            f'Intento {numero}: HTTP {esperado}.'
        )


# ==========================================
# PRUEBA PRINCIPAL
# ==========================================

def ejecutar_pruebas():

    identificador = uuid4().hex[:12]

    nombre_usuario = (
        f'prueba_desbloqueo_{identificador}'
    )

    nombre_admin = (
        f'prueba_admin_{identificador}'
    )

    nombres_prueba = [
        nombre_usuario,
        nombre_admin,
    ]

    print('=' * 65)
    print('PRUEBA DE DESBLOQUEO AUTOMATICO')
    print('PLATAFORMA BI INSTITUCIONAL')
    print('=' * 65)

    verificar(
        settings.AXES_FAILURE_LIMIT == 5,
        'Limite de cinco intentos configurado.'
    )

    verificar(
        settings.AXES_COOLOFF_TIME
        == timedelta(minutes=15),
        'Tiempo de bloqueo de 15 minutos.'
    )

    verificar(
        not settings.AXES_USE_ATTEMPT_EXPIRATION,
        'Expiracion basada en fecha del intento.'
    )

    verificar(
        not settings.AXES_RESET_COOL_OFF_ON_FAILURE_DURING_LOCKOUT,
        'Reinicio durante bloqueo deshabilitado.'
    )

    verificar(
        settings.AXES_RESET_ON_SUCCESS,
        'Reinicio por autenticacion exitosa habilitado.'
    )

    total_usuarios = Usuario.objects.count()

    total_auditoria = (
        EventoAuditoria.objects.count()
    )

    with override_settings(
        ALLOWED_HOSTS=['testserver', 'localhost']
    ):

        with transaction.atomic():

            try:

                # ==========================
                # CREAR USUARIOS TEMPORALES
                # ==========================

                usuario = Usuario.objects.create_user(
                    username=nombre_usuario,
                    password=PASSWORD_PRUEBA,
                    rol=Usuario.Rol.OPERADOR,
                    is_active=True,
                    debe_cambiar_password=False,
                )

                administrador = (
                    Usuario.objects.create_user(
                        username=nombre_admin,
                        password=PASSWORD_PRUEBA,
                        rol=Usuario.Rol.ADMINISTRADOR,
                        is_active=True,
                        is_staff=True,
                        debe_cambiar_password=False,
                    )
                )

                cliente = Client(
                    enforce_csrf_checks=True
                )

                # ==========================
                # GENERAR BLOQUEO
                # ==========================

                print('\n1. GENERAR BLOQUEO')

                generar_bloqueo(
                    cliente,
                    usuario.username,
                )

                verificar(
                    cantidad_fallos(
                        usuario.username
                    ) == 5,
                    'Bloqueo generado correctamente.'
                )

                # ==========================
                # SIMULAR 14 MINUTOS
                # ==========================

                print('\n2. BLOQUEO A LOS 14 MINUTOS')

                fecha_original = simular_antiguedad(
                    usuario.username,
                    14,
                )

                respuesta = intentar_login(
                    cliente,
                    LOGIN_INSTITUCIONAL,
                    usuario.username,
                    PASSWORD_PRUEBA,
                )

                verificar(
                    respuesta.status_code == 429,
                    'Bloqueo activo a los 14 minutos.'
                )

                verificar(
                    not autenticado(cliente),
                    'Credenciales correctas rechazadas.'
                )

                # ==========================
                # VERIFICAR BLOQUEO FIJO
                # ==========================

                print('\n3. VERIFICAR BLOQUEO FIJO')

                respuesta = intentar_login(
                    cliente,
                    LOGIN_INSTITUCIONAL,
                    usuario.username,
                    PASSWORD_INCORRECTO,
                )

                verificar(
                    respuesta.status_code == 429,
                    'Nuevo intento durante bloqueo rechazado.'
                )

                fechas = list(
                    obtener_intentos(
                        usuario.username
                    ).values_list(
                        'attempt_time',
                        flat=True,
                    )
                )

                verificar(
                    bool(fechas)
                    and all(
                        fecha == fecha_original
                        for fecha in fechas
                    ),
                    'El tiempo de bloqueo no se reinicia.'
                )

                verificar(
                    cantidad_fallos(
                        usuario.username
                    ) == 5,
                    'El contador permanece en cinco.'
                )

                # ==========================
                # SIMULAR 16 MINUTOS
                # ==========================

                print('\n4. DESBLOQUEO A LOS 16 MINUTOS')

                simular_antiguedad(
                    usuario.username,
                    16,
                )

                respuesta = intentar_login(
                    cliente,
                    LOGIN_INSTITUCIONAL,
                    usuario.username,
                    PASSWORD_PRUEBA,
                )

                verificar(
                    respuesta.status_code == 302,
                    'Acceso permitido despues de expirar.'
                )

                verificar(
                    autenticado(cliente),
                    'Usuario autenticado correctamente.'
                )

                verificar(
                    cantidad_fallos(
                        usuario.username
                    ) == 0,
                    'Contador de intentos reiniciado.'
                )

                # ==========================
                # NUEVO INTENTO FALLIDO
                # ==========================

                print('\n5. NUEVO CICLO DE AUTENTICACION')

                cliente_nuevo = Client(
                    enforce_csrf_checks=True
                )

                respuesta = intentar_login(
                    cliente_nuevo,
                    LOGIN_INSTITUCIONAL,
                    usuario.username,
                    PASSWORD_INCORRECTO,
                )

                verificar(
                    respuesta.status_code == 200,
                    'Nuevo fallo sin bloqueo inmediato.'
                )

                verificar(
                    not autenticado(cliente_nuevo),
                    'Password incorrecto rechazado.'
                )

                verificar(
                    cantidad_fallos(
                        usuario.username
                    ) == 1,
                    'Nuevo contador iniciado en uno.'
                )

                # ==========================
                # REINICIO POR LOGIN EXITOSO
                # ==========================

                print('\n6. REINICIO POR LOGIN EXITOSO')

                respuesta = intentar_login(
                    cliente_nuevo,
                    LOGIN_INSTITUCIONAL,
                    usuario.username,
                    PASSWORD_PRUEBA,
                )

                verificar(
                    respuesta.status_code == 302
                    and autenticado(cliente_nuevo),
                    'Login correcto despues de un fallo.'
                )

                verificar(
                    cantidad_fallos(
                        usuario.username
                    ) == 0,
                    'Login exitoso elimina fallos acumulados.'
                )

                # ==========================
                # DESBLOQUEO ADMINISTRATIVO
                # ==========================

                print('\n7. DESBLOQUEO ADMINISTRATIVO')

                cliente_admin = Client(
                    enforce_csrf_checks=True
                )

                generar_bloqueo(
                    cliente_admin,
                    administrador.username,
                )

                simular_antiguedad(
                    administrador.username,
                    14,
                )

                respuesta = intentar_login(
                    cliente_admin,
                    LOGIN_ADMINISTRATIVO,
                    administrador.username,
                    PASSWORD_PRUEBA,
                )

                verificar(
                    respuesta.status_code == 429,
                    'Administracion bloqueada a los 14 minutos.'
                )

                verificar(
                    not autenticado(cliente_admin),
                    'Acceso administrativo rechazado.'
                )

                simular_antiguedad(
                    administrador.username,
                    16,
                )

                respuesta = intentar_login(
                    cliente_admin,
                    LOGIN_ADMINISTRATIVO,
                    administrador.username,
                    PASSWORD_PRUEBA,
                )

                verificar(
                    respuesta.status_code == 302,
                    'Administracion habilitada despues de expirar.'
                )

                verificar(
                    autenticado(cliente_admin),
                    'Administrador autenticado correctamente.'
                )

                verificar(
                    cantidad_fallos(
                        administrador.username
                    ) == 0,
                    'Contador administrativo reiniciado.'
                )

                # ==========================
                # VERIFICAR AUDITORIA
                # ==========================

                print('\n8. VERIFICACION DE AUDITORIA')

                eventos = EventoAuditoria.objects.filter(
                    nombre_usuario__in=nombres_prueba
                )

                verificar(
                    eventos.filter(
                        accion=(
                            EventoAuditoria.Accion.LOGIN_FALLIDO
                        )
                    ).count() >= 11,
                    'Intentos fallidos conservados en auditoria.'
                )

                verificar(
                    eventos.filter(
                        accion=(
                            EventoAuditoria.Accion.ACCESO_DENEGADO
                        ),
                        detalles__motivo='BLOQUEO_FUERZA_BRUTA',
                    ).exists(),
                    'Bloqueos registrados en auditoria.'
                )

                verificar(
                    eventos.filter(
                        accion=(
                            EventoAuditoria.Accion.LOGIN_EXITOSO
                        )
                    ).count() >= 3,
                    'Accesos exitosos registrados en auditoria.'
                )

            finally:

                print('\n9. REVERSION DE DATOS TEMPORALES')

                transaction.set_rollback(True)

    # ======================================
    # VERIFICAR CONSERVACION DE DATOS
    # ======================================

    verificar(
        not Usuario.objects.filter(
            username__in=nombres_prueba
        ).exists(),
        'Usuarios temporales revertidos.'
    )

    verificar(
        not AccessAttempt.objects.filter(
            username__in=nombres_prueba
        ).exists(),
        'Intentos temporales revertidos.'
    )

    verificar(
        not EventoAuditoria.objects.filter(
            nombre_usuario__in=nombres_prueba
        ).exists(),
        'Eventos temporales revertidos.'
    )

    verificar(
        Usuario.objects.count() == total_usuarios,
        'Cantidad original de usuarios conservada.'
    )

    verificar(
        EventoAuditoria.objects.count() == total_auditoria,
        'Cantidad original de eventos conservada.'
    )

    print('\n' + '=' * 65)

    print(
        f'PRUEBAS SUPERADAS: {pruebas_superadas}'
    )

    print('RESULTADO: SATISFACTORIO')

    print('=' * 65)


ejecutar_pruebas()
