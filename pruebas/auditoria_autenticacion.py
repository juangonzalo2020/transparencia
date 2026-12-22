
import json

from uuid import uuid4
from html.parser import HTMLParser

from django.test import Client, override_settings
from django.db import transaction
from django.core.signing import Signer
from django.contrib.auth import SESSION_KEY
from django.urls import reverse

from axes.models import AccessAttempt
from captcha.models import CaptchaStore

from usuarios.models import Usuario
from auditoria.models import EventoAuditoria
from auditoria.servicios import limpiar_detalles


# ==========================================
# CONFIGURACION DE PRUEBAS
# ==========================================

IP_PRUEBA = '192.0.2.180'

IDENTIFICADOR = uuid4().hex[:12]

NOMBRE_USUARIO = (
    f'prueba_auditoria_{IDENTIFICADOR}'
)

PASSWORD_ORIGINAL = f'Original!{uuid4().hex}Aa9'
PASSWORD_NUEVO = f'Nuevo!{uuid4().hex}Aa9'
PASSWORD_FINAL = f'Final!{uuid4().hex}Aa9'
PASSWORD_INCORRECTO = f'Incorrecto!{uuid4().hex}'

CAPTCHA_INCORRECTO = f'Error{uuid4().hex}'

DATOS_SENSIBLES = {
    PASSWORD_ORIGINAL,
    PASSWORD_NUEVO,
    PASSWORD_FINAL,
    PASSWORD_INCORRECTO,
    CAPTCHA_INCORRECTO,
}

PRUEBAS_SUPERADAS = 0

ACCION = EventoAuditoria.Accion
RESULTADO = EventoAuditoria.Resultado


# ==========================================
# PARSER DE FORMULARIOS HTML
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
# VERIFICAR RESULTADOS
# ==========================================

def verificar(condicion, mensaje):

    global PRUEBAS_SUPERADAS

    if not condicion:

        raise AssertionError(mensaje)

    PRUEBAS_SUPERADAS += 1

    print(f'[OK] {mensaje}')


# ==========================================
# CONSULTAR EVENTOS DE AUDITORIA
# ==========================================

def eventos_usuario():

    return EventoAuditoria.objects.filter(
        nombre_usuario=NOMBRE_USUARIO
    )


def verificar_evento(
    accion,
    resultado,
    motivo=None,
    anteriores=0,
):

    consulta = eventos_usuario().filter(
        accion=accion,
        resultado=resultado,
    )

    if motivo is not None:

        consulta = consulta.filter(
            detalles__motivo=motivo
        )

    verificar(
        consulta.count() == anteriores + 1,
        f'Evento {accion} / {resultado} registrado.'
    )

    evento = consulta.order_by(
        '-fecha_evento',
        '-id',
    ).first()

    verificar(
        evento.direccion_ip == IP_PRUEBA,
        'Direccion IP registrada correctamente.'
    )

    verificar(
        evento.metodo_http == 'POST',
        'Metodo HTTP registrado correctamente.'
    )

    verificar(
        evento.modulo == 'usuarios',
        'Modulo de auditoria correcto.'
    )

    return evento


# ==========================================
# OBTENER CAMPOS DE FORMULARIO
# ==========================================

def obtener_campos(cliente, ruta):

    respuesta = cliente.get(
        ruta,
        REMOTE_ADDR=IP_PRUEBA,
    )

    if respuesta.status_code != 200:

        raise AssertionError(
            f'GET {ruta}: HTTP '
            f'{respuesta.status_code}'
        )

    parser = FormularioParser()

    parser.feed(
        respuesta.content.decode('utf-8')
    )

    csrf = parser.campos.get(
        'csrfmiddlewaretoken'
    )

    if not csrf:

        raise AssertionError(
            'Token CSRF no encontrado.'
        )

    DATOS_SENSIBLES.add(csrf)

    return parser.campos


# ==========================================
# OBTENER CAPTCHA TEMPORAL
# ==========================================

def obtener_login(cliente):

    ruta = reverse('usuarios:login')

    campos = obtener_campos(
        cliente,
        ruta,
    )

    token = campos.get('captcha_0')

    if not token:

        raise AssertionError(
            'Token CAPTCHA no encontrado.'
        )

    sesion = cliente.session.session_key

    firmante = Signer(
        salt=f'plataforma.bi.captcha.v2.{sesion}'
    )

    clave = firmante.unsign(token)

    captcha = CaptchaStore.objects.get(
        hashkey=clave
    )

    DATOS_SENSIBLES.update({
        token,
        clave,
        captcha.response,
        sesion,
    })

    return {
        'username': NOMBRE_USUARIO,
        'password': PASSWORD_ORIGINAL,
        'captcha_0': token,
        'captcha_1': captcha.response,
        'csrfmiddlewaretoken': campos[
            'csrfmiddlewaretoken'
        ],
    }


# ==========================================
# EJECUTAR LOGIN
# ==========================================

def iniciar_sesion(
    cliente,
    password=PASSWORD_ORIGINAL,
    modo='correcto',
):

    datos = obtener_login(cliente)

    datos['password'] = password

    if modo == 'omitido':

        datos['captcha_1'] = ''

    elif modo == 'incorrecto':

        datos['captcha_1'] = CAPTCHA_INCORRECTO

    return cliente.post(
        reverse('usuarios:login'),
        datos,
        REMOTE_ADDR=IP_PRUEBA,
    )


def autenticado(cliente):

    return SESSION_KEY in cliente.session


# ==========================================
# CAMBIO DE CONTRASENA
# ==========================================

def cambiar_password(
    cliente,
    anterior,
    nueva,
    confirmacion,
):

    ruta = reverse(
        'usuarios:cambiar_password'
    )

    campos = obtener_campos(
        cliente,
        ruta,
    )

    return cliente.post(
        ruta,
        {
            'old_password': anterior,
            'new_password1': nueva,
            'new_password2': confirmacion,
            'csrfmiddlewaretoken': campos[
                'csrfmiddlewaretoken'
            ],
        },
        REMOTE_ADDR=IP_PRUEBA,
    )


# ==========================================
# CIERRE DE SESION
# ==========================================

def cerrar_sesion(cliente):

    campos = obtener_campos(
        cliente,
        reverse('usuarios:cambiar_password'),
    )

    return cliente.post(
        reverse('usuarios:logout'),
        {
            'csrfmiddlewaretoken': campos[
                'csrfmiddlewaretoken'
            ],
        },
        REMOTE_ADDR=IP_PRUEBA,
    )


# ==========================================
# VERIFICAR DATOS SENSIBLES EN AXES
# ==========================================

def verificar_datos_axes():

    intentos = AccessAttempt.objects.filter(
        username=NOMBRE_USUARIO,
        ip_address=IP_PRUEBA,
    )

    verificar(
        intentos.exists(),
        'Existen registros temporales de Axes.'
    )

    contenido = '\n'.join(
        f'{intento.get_data}\n{intento.post_data}'
        for intento in intentos
    )

    # Los valores sensibles no deben aparecer
    # en los datos GET y POST almacenados.

    for valor in DATOS_SENSIBLES:

        if not valor:
            continue

        if valor in contenido:

            raise AssertionError(
                'Se detecto un valor sensible '
                'en los registros de Axes.'
            )

    verificar(
        True,
        'Valores sensibles probados ausentes en Axes.'
    )

    verificar(
        '********************' in contenido,
        'Enmascaramiento de Axes comprobado.'
    )


# ==========================================
# VERIFICAR DATOS SENSIBLES EN AUDITORIA
# ==========================================

def verificar_datos_auditoria():

    eventos = list(
        eventos_usuario().values()
    )

    verificar(
        bool(eventos),
        'Existen eventos temporales de auditoria.'
    )

    contenido = json.dumps(
        eventos,
        default=str,
        ensure_ascii=False,
    )

    for valor in DATOS_SENSIBLES:

        if not valor:
            continue

        if valor in contenido:

            raise AssertionError(
                'Se detecto un valor sensible '
                'en la auditoria institucional.'
            )

    verificar(
        True,
        'Valores sensibles probados ausentes en auditoria.'
    )

    campos_prohibidos = {
        'password',
        'old_password',
        'new_password1',
        'new_password2',
        'captcha',
        'captcha_0',
        'captcha_1',
        'csrfmiddlewaretoken',
        'sessionid',
        'secret_key',
        'token',
    }

    for evento in eventos:

        detalles = evento.get(
            'detalles',
            {}
        )

        if campos_prohibidos.intersection(
            detalles.keys()
        ):

            raise AssertionError(
                'Campo sensible encontrado '
                'en detalles de auditoria.'
            )

    verificar(
        True,
        'Campos prohibidos ausentes en auditoria.'
    )


# ==========================================
# PRUEBA PRINCIPAL
# ==========================================

def ejecutar_pruebas():

    print('=' * 65)
    print('PRUEBA INTEGRAL DE AUDITORIA')
    print('PLATAFORMA BI INSTITUCIONAL')
    print('=' * 65)

    total_usuarios = Usuario.objects.count()

    total_eventos = (
        EventoAuditoria.objects.count()
    )

    with override_settings(
        ALLOWED_HOSTS=['testserver', 'localhost']
    ):

        with transaction.atomic():

            try:

                usuario = Usuario.objects.create_user(
                    username=NOMBRE_USUARIO,
                    password=PASSWORD_ORIGINAL,
                    first_name='Usuario',
                    last_name='Prueba Auditoria',
                    rol=Usuario.Rol.OPERADOR,
                    is_active=True,
                    debe_cambiar_password=True,
                )

                DATOS_SENSIBLES.add(
                    usuario.password
                )

                cliente = Client(
                    enforce_csrf_checks=True
                )

                # ==========================
                # 1. LOGIN FALLIDO
                # ==========================

                print('\n1. PASSWORD INCORRECTO')

                respuesta = iniciar_sesion(
                    cliente,
                    PASSWORD_INCORRECTO,
                )

                verificar(
                    respuesta.status_code == 200,
                    'Password incorrecto rechazado.'
                )

                verificar(
                    not autenticado(cliente),
                    'No se creo sesion autenticada.'
                )

                verificar_evento(
                    ACCION.LOGIN_FALLIDO,
                    RESULTADO.FALLIDO,
                )

                # ==========================
                # 2. CAPTCHA OMITIDO
                # ==========================

                print('\n2. CAPTCHA OMITIDO')

                respuesta = iniciar_sesion(
                    cliente,
                    modo='omitido',
                )

                verificar(
                    respuesta.status_code == 200,
                    'CAPTCHA omitido rechazado.'
                )

                verificar_evento(
                    ACCION.LOGIN_FALLIDO,
                    RESULTADO.FALLIDO,
                    motivo='CAPTCHA_OMITIDO',
                )

                # ==========================
                # 3. CAPTCHA INCORRECTO
                # ==========================

                print('\n3. CAPTCHA INCORRECTO')

                respuesta = iniciar_sesion(
                    cliente,
                    modo='incorrecto',
                )

                verificar(
                    respuesta.status_code == 200,
                    'CAPTCHA incorrecto rechazado.'
                )

                verificar_evento(
                    ACCION.LOGIN_FALLIDO,
                    RESULTADO.FALLIDO,
                    motivo='CAPTCHA_INVALIDO_O_EXPIRADO',
                )

                # ==========================
                # 4. GENERAR BLOQUEO
                # ==========================

                print('\n4. BLOQUEO TEMPORAL')

                respuesta = iniciar_sesion(
                    cliente,
                    PASSWORD_INCORRECTO,
                )

                verificar(
                    respuesta.status_code == 200,
                    'Cuarto intento rechazado.'
                )

                respuesta = iniciar_sesion(
                    cliente,
                    PASSWORD_INCORRECTO,
                )

                verificar(
                    respuesta.status_code == 429,
                    'Quinto intento genera bloqueo.'
                )

                respuesta = iniciar_sesion(
                    cliente,
                )

                verificar(
                    respuesta.status_code == 429,
                    'Acceso bloqueado correctamente.'
                )

                verificar_evento(
                    ACCION.ACCESO_DENEGADO,
                    RESULTADO.DENEGADO,
                    motivo='BLOQUEO_FUERZA_BRUTA',
                )

                # Verificar Axes antes de que
                # se eliminen los intentos.

                print('\n5. PROTECCION DE DATOS AXES')

                verificar_datos_axes()

                # Eliminar exclusivamente los intentos
                # del usuario temporal de prueba.

                AccessAttempt.objects.filter(
                    username=NOMBRE_USUARIO,
                    ip_address=IP_PRUEBA,
                ).delete()

                # ==========================
                # 6. LOGIN EXITOSO
                # ==========================

                print('\n6. LOGIN EXITOSO')

                respuesta = iniciar_sesion(
                    cliente,
                )

                verificar(
                    respuesta.status_code == 302,
                    'Autenticacion exitosa.'
                )

                verificar(
                    autenticado(cliente),
                    'Sesion autenticada correctamente.'
                )

                verificar(
                    respuesta.url == reverse(
                        'usuarios:cambiar_password'
                    ),
                    'Cambio obligatorio requerido.'
                )

                evento = verificar_evento(
                    ACCION.LOGIN_EXITOSO,
                    RESULTADO.EXITOSO,
                )

                verificar(
                    evento.usuario_id == usuario.pk,
                    'Usuario asociado al evento.'
                )

                verificar(
                    evento.rol_usuario
                    == Usuario.Rol.OPERADOR,
                    'Rol del usuario registrado.'
                )

                # ==========================
                # 7. PASSWORD ACTUAL ERRONEO
                # ==========================

                print('\n7. CAMBIO FALLIDO')

                respuesta = cambiar_password(
                    cliente,
                    PASSWORD_INCORRECTO,
                    PASSWORD_NUEVO,
                    PASSWORD_NUEVO,
                )

                verificar(
                    respuesta.status_code == 200,
                    'Cambio incorrecto rechazado.'
                )

                verificar_evento(
                    ACCION.CAMBIO_PASSWORD,
                    RESULTADO.FALLIDO,
                    motivo='PASSWORD_ACTUAL_INCORRECTO',
                )

                usuario.refresh_from_db()

                verificar(
                    usuario.check_password(
                        PASSWORD_ORIGINAL
                    ),
                    'Password original conservado.'
                )

                # ==========================
                # 8. PASSWORD NO COINCIDE
                # ==========================

                print('\n8. PASSWORD NO COINCIDE')

                respuesta = cambiar_password(
                    cliente,
                    PASSWORD_ORIGINAL,
                    PASSWORD_NUEVO,
                    PASSWORD_FINAL,
                )

                verificar(
                    respuesta.status_code == 200,
                    'Passwords diferentes rechazados.'
                )

                verificar_evento(
                    ACCION.CAMBIO_PASSWORD,
                    RESULTADO.FALLIDO,
                    motivo='PASSWORD_NO_COINCIDE',
                )

                # ==========================
                # 9. CAMBIO OBLIGATORIO
                # ==========================

                print('\n9. CAMBIO OBLIGATORIO')

                respuesta = cambiar_password(
                    cliente,
                    PASSWORD_ORIGINAL,
                    PASSWORD_NUEVO,
                    PASSWORD_NUEVO,
                )

                verificar(
                    respuesta.status_code == 302,
                    'Cambio obligatorio exitoso.'
                )

                usuario.refresh_from_db()

                DATOS_SENSIBLES.add(
                    usuario.password
                )

                verificar(
                    usuario.check_password(
                        PASSWORD_NUEVO
                    ),
                    'Nuevo password almacenado correctamente.'
                )

                verificar(
                    not usuario.debe_cambiar_password,
                    'Obligacion de cambio eliminada.'
                )

                verificar(
                    autenticado(cliente),
                    'Sesion conservada.'
                )

                verificar_evento(
                    ACCION.CAMBIO_PASSWORD,
                    RESULTADO.EXITOSO,
                    motivo='CAMBIO_OBLIGATORIO_COMPLETADO',
                )

                # ==========================
                # 10. CAMBIO VOLUNTARIO
                # ==========================

                print('\n10. CAMBIO VOLUNTARIO')

                respuesta = cambiar_password(
                    cliente,
                    PASSWORD_NUEVO,
                    PASSWORD_FINAL,
                    PASSWORD_FINAL,
                )

                verificar(
                    respuesta.status_code == 302,
                    'Cambio voluntario exitoso.'
                )

                usuario.refresh_from_db()

                DATOS_SENSIBLES.add(
                    usuario.password
                )

                verificar(
                    usuario.check_password(
                        PASSWORD_FINAL
                    ),
                    'Password final correcto.'
                )

                verificar_evento(
                    ACCION.CAMBIO_PASSWORD,
                    RESULTADO.EXITOSO,
                    motivo='CAMBIO_VOLUNTARIO',
                )

                # ==========================
                # 11. CERRAR SESION
                # ==========================

                print('\n11. CIERRE DE SESION')

                respuesta = cerrar_sesion(
                    cliente
                )

                verificar(
                    respuesta.status_code in (200, 302),
                    'Cierre de sesion ejecutado.'
                )

                verificar(
                    not autenticado(cliente),
                    'Sesion autenticada eliminada.'
                )

                verificar_evento(
                    ACCION.LOGOUT,
                    RESULTADO.EXITOSO,
                )

                # ==========================
                # 12. FILTRADO DE DATOS
                # ==========================

                print('\n12. FILTRADO DE DATOS')

                detalles = limpiar_detalles({
                    'motivo': 'PRUEBA_SEGURIDAD',
                    'usuario_id': usuario.pk,
                    'password': PASSWORD_ORIGINAL,
                    'old_password': PASSWORD_ORIGINAL,
                    'new_password1': PASSWORD_NUEVO,
                    'captcha_1': CAPTCHA_INCORRECTO,
                    'csrfmiddlewaretoken': 'PRUEBA',
                    'sessionid': 'PRUEBA',
                    'secret_key': 'PRUEBA',
                })

                verificar(
                    detalles == {
                        'motivo': 'PRUEBA_SEGURIDAD',
                        'usuario_id': usuario.pk,
                    },
                    'Lista de campos autorizados correcta.'
                )

                verificar_datos_auditoria()

                # ==========================
                # 13. RESUMEN DE EVENTOS
                # ==========================

                print('\n13. RESUMEN DE AUDITORIA')

                for evento in eventos_usuario().order_by(
                    'fecha_evento',
                    'id',
                ):

                    print(
                        f'    {evento.accion} | '
                        f'{evento.resultado} | '
                        f'{evento.detalles.get("motivo", "-")}'
                    )

            finally:

                print('\n14. REVERSION DE DATOS')

                transaction.set_rollback(True)

    verificar(
        not Usuario.objects.filter(
            username=NOMBRE_USUARIO
        ).exists(),
        'Usuario temporal revertido.'
    )

    verificar(
        not AccessAttempt.objects.filter(
            username=NOMBRE_USUARIO
        ).exists(),
        'Intentos temporales revertidos.'
    )

    verificar(
        not eventos_usuario().exists(),
        'Eventos temporales revertidos.'
    )

    verificar(
        Usuario.objects.count() == total_usuarios,
        'Cantidad original de usuarios conservada.'
    )

    verificar(
        EventoAuditoria.objects.count() == total_eventos,
        'Cantidad original de eventos conservada.'
    )

    print('\n' + '=' * 65)

    print(
        f'PRUEBAS SUPERADAS: {PRUEBAS_SUPERADAS}'
    )

    print('RESULTADO: SATISFACTORIO')

    print('=' * 65)


ejecutar_pruebas()
