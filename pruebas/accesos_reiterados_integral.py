import json

from uuid import uuid4
from datetime import timedelta
from html.parser import HTMLParser
from unittest.mock import patch

from django.test import Client, override_settings
from django.db import transaction
from django.core.signing import Signer
from django.contrib.auth import SESSION_KEY
from django.urls import reverse
from django.utils import timezone
from django.core.cache import cache

from axes.models import AccessAttempt
from captcha.models import CaptchaStore

from usuarios.models import Usuario, ControlSolicitud

from auditoria.models import EventoAuditoria

from monitoreo.models import (
    ReglaDeteccion,
    AlertaSeguridad,
    AlertaEvento,
    ActuacionAlerta,
    EstadoAlerta,
)

from monitoreo.detectores import evaluar_regla

from monitoreo.servicios import (
    procesar_deteccion,
    RESULTADO_CREADA,
    RESULTADO_ACTUALIZADA,
    RESULTADO_DUPLICADA,
)

from monitoreo.motor import ejecutar_motor


# ==========================================
# CONFIGURACION
# ==========================================

IDENTIFICADOR = uuid4().hex[:12]

NOMBRE_USUARIO = f'prueba_accesos_{IDENTIFICADOR}'

PASSWORD = f'Seguridad!{uuid4().hex}Aa9'

PASSWORD_INCORRECTO = f'Incorrecto!{uuid4().hex}'

IP_PRUEBA = (
    f'2001:db8:{IDENTIFICADOR[:4]}:'
    f'{IDENTIFICADOR[4:8]}:{IDENTIFICADOR[8:]}::1'
)

IP_HTTP = IP_PRUEBA[:-1] + '2'

IP_ERROR = IP_PRUEBA[:-1] + '3'

IPS_PRUEBA = [
    IP_PRUEBA,
    IP_HTTP,
    IP_ERROR,
]

ACCION = EventoAuditoria.Accion
RESULTADO = EventoAuditoria.Resultado
RECURSO = ControlSolicitud.Recurso

RESULTADOS = []

DATOS_SENSIBLES = {
    PASSWORD,
    PASSWORD_INCORRECTO,
}

CODIGOS_REGLAS = [
    'login-fallido',
    'fuerza-bruta',
    'acceso-denegado',
]


# ==========================================
# FUNCIONES DE PRUEBA
# ==========================================

def seccion(nombre):

    print()
    print('=' * 65)
    print(nombre)
    print('=' * 65)


def verificar(nombre, condicion):

    correcto = bool(condicion)

    RESULTADOS.append(
        (nombre, correcto)
    )

    estado = 'OK' if correcto else 'ERROR'

    print(f'[{estado}] {nombre}')

    if not correcto:

        raise AssertionError(nombre)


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

            self.campos[nombre] = (
                atributos.get('value', '')
            )


def eventos_prueba():

    return EventoAuditoria.objects.filter(
        direccion_ip__in=IPS_PRUEBA
    )


def eventos_login():

    return eventos_prueba().filter(

        nombre_usuario=NOMBRE_USUARIO,

        accion=ACCION.LOGIN_FALLIDO,

        resultado=RESULTADO.FALLIDO,

    ).order_by(
        'fecha_evento',
        'pk',
    )


def eventos_fuerza_bruta():

    return eventos_prueba().filter(

        nombre_usuario=NOMBRE_USUARIO,

        accion=ACCION.ACCESO_DENEGADO,

        resultado=RESULTADO.DENEGADO,

        detalles__motivo='BLOQUEO_FUERZA_BRUTA',

    ).order_by(
        'fecha_evento',
        'pk',
    )


def eventos_limite(recurso):

    return eventos_prueba().filter(

        direccion_ip=IP_HTTP,

        accion=ACCION.ACCESO_DENEGADO,

        resultado=RESULTADO.DENEGADO,

        recurso=recurso,

        detalles__motivo='LIMITE_SOLICITUDES',

    ).order_by(
        'fecha_evento',
        'pk',
    )


def detectar(regla, eventos):

    return list(
        evaluar_regla(
            regla,
            list(eventos),
        )
    )


# ==========================================
# SOLICITUDES HTTP DE AUTENTICACION
# ==========================================

def obtener_formulario(cliente, ruta):

    respuesta = cliente.get(

        ruta,

        secure=True,

        REMOTE_ADDR=IP_PRUEBA,

    )

    verificar(

        f'Formulario disponible: {ruta}',

        respuesta.status_code == 200,

    )

    parser = FormularioParser()

    parser.feed(
        respuesta.content.decode('utf-8')
    )

    campos = parser.campos

    token = campos.get('captcha_0')

    csrf = campos.get('csrfmiddlewaretoken')

    verificar(

        'Formulario contiene CAPTCHA y CSRF',

        bool(token and csrf),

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

        csrf,

        clave,

        sesion,

        captcha.response,

    })

    return {

        'username': NOMBRE_USUARIO,

        'password': PASSWORD,

        'captcha_0': token,

        'captcha_1': captcha.response,

        'csrfmiddlewaretoken': csrf,

        'next': '',

    }


def intentar_login(
    cliente,
    ruta,
    modo='password'
):

    datos = obtener_formulario(
        cliente,
        ruta,
    )

    if modo == 'password':

        datos['password'] = PASSWORD_INCORRECTO

    elif modo == 'omitido':

        datos['captcha_1'] = ''

    elif modo == 'captcha':

        datos['captcha_1'] = (
            f'Error{uuid4().hex}'
        )

        DATOS_SENSIBLES.add(
            datos['captcha_1']
        )

    return cliente.post(

        ruta,

        datos,

        secure=True,

        REMOTE_ADDR=IP_PRUEBA,

        HTTP_REFERER=f'https://testserver{ruta}',

    )


# ==========================================
# SIMULAR VENCIMIENTO DE VENTANA
# ==========================================

def vencer_ventana(recurso):

    cantidad = ControlSolicitud.objects.filter(

        direccion_ip=IP_HTTP,

        recurso=recurso,

    ).update(

        ventana_inicio=(
            timezone.now()
            - timedelta(seconds=65)
        ),

    )

    verificar(

        f'Ventana temporal localizada: {recurso}',

        cantidad == 1,

    )


# ==========================================
# GENERAR BLOQUEOS HTTP CONTROLADOS
# ==========================================

def generar_bloqueo_http(
    cliente,
    ruta,
    recurso,
    limite,
):

    anteriores = eventos_limite(
        recurso
    ).count()

    for _ in range(limite):

        respuesta = cliente.get(

            ruta,

            secure=True,

            REMOTE_ADDR=IP_HTTP,

        )

        verificar(

            'Solicitud dentro del limite permitido',

            respuesta.status_code not in (
                429,
                503,
            ),

        )

    respuesta = cliente.get(

        ruta,

        secure=True,

        REMOTE_ADDR=IP_HTTP,

    )

    verificar(

        'Primera solicitud excedente devuelve 429',

        respuesta.status_code == 429,

    )

    verificar(

        'Respuesta contiene Retry-After',

        bool(
            respuesta.get('Retry-After')
        ),

    )

    verificar(

        'Respuesta de bloqueo no almacenable',

        'no-store' in respuesta.get(
            'Cache-Control',
            '',
        ),

    )

    verificar(

        'Primer bloqueo genera un evento',

        eventos_limite(recurso).count()
        == anteriores + 1,

    )

    for _ in range(3):

        respuesta = cliente.get(

            ruta,

            secure=True,

            REMOTE_ADDR=IP_HTTP,

        )

        verificar(

            'Solicitudes adicionales bloqueadas',

            respuesta.status_code == 429,

        )

    verificar(

        'Sin duplicacion de auditoria en la ventana',

        eventos_limite(recurso).count()
        == anteriores + 1,

    )

    evento = eventos_limite(
        recurso
    ).last()

    verificar(

        'Codigo HTTP 429 registrado en auditoria',

        evento.codigo_http == 429,

    )

    verificar(

        'Direccion IP del bloqueo correcta',

        evento.direccion_ip == IP_HTTP,

    )

    return evento


# ==========================================
# VALIDAR ALERTAS Y EVIDENCIAS
# ==========================================

def validar_alerta(deteccion):

    estado, alerta_id = procesar_deteccion(
        deteccion
    )

    verificar(

        'Alerta creada correctamente',

        estado == RESULTADO_CREADA,

    )

    alerta = AlertaSeguridad.objects.get(
        pk=alerta_id
    )

    verificar(

        'Estado inicial NUEVA',

        alerta.estado == EstadoAlerta.NUEVA,

    )

    verificar(

        'Cantidad de evidencias correcta',

        alerta.evidencias.count()
        == deteccion.cantidad_eventos,

    )

    verificar(

        'Contador de eventos consistente',

        alerta.cantidad_eventos
        == alerta.evidencias.count(),

    )

    verificar(

        'Actuacion automatica de deteccion',

        alerta.actuaciones.filter(

            tipo=ActuacionAlerta.Tipo.DETECCION

        ).count() == 1,

    )

    estado, duplicada_id = procesar_deteccion(
        deteccion
    )

    verificar(

        'Reprocesamiento identificado como duplicado',

        estado == RESULTADO_DUPLICADA,

    )

    verificar(

        'Identificador de alerta conservado',

        duplicada_id == alerta_id,

    )

    verificar(

        'No se duplicaron evidencias',

        alerta.evidencias.count()
        == deteccion.cantidad_eventos,

    )

    return alerta


# ==========================================
# EJECUCION PRINCIPAL
# ==========================================

def ejecutar_pruebas():

    seccion(
        'PRUEBA INTEGRAL DE ACCESOS REITERADOS'
    )

    if ReglaDeteccion.objects.filter(
        activa=True
    ).exists():

        raise RuntimeError(

            'La prueba requiere todas las '
            'reglas institucionales desactivadas.'

        )

    if eventos_prueba().exists():

        raise RuntimeError(
            'Las IP temporales ya tienen eventos.'
        )

    if ControlSolicitud.objects.filter(
        direccion_ip__in=IPS_PRUEBA
    ).exists():

        raise RuntimeError(
            'Las IP temporales ya tienen contadores.'
        )

    estado_reglas_inicial = list(

        ReglaDeteccion.objects.order_by(
            'pk'
        ).values_list(

            'pk',
            'activa',
            'notificar',

        )

    )

    alertas_temporales = []

    ruta_login = reverse('usuarios:login')

    ruta_admin = reverse('admin:login')

    ruta_captcha = reverse('captcha-refresh')

    clave_cache_error = (

        'plataforma_bi:seguridad:'
        f'error_control:{RECURSO.CAPTCHA_REFRESH}'

    )

    try:

        with override_settings(

            ALLOWED_HOSTS=[
                'testserver',
                'localhost',
            ],

        ):

            with transaction.atomic():

                try:

                    # ==========================
                    # 1. PREPARACION
                    # ==========================

                    seccion(
                        '1. PREPARACION TEMPORAL'
                    )

                    usuario = Usuario.objects.create_user(

                        username=NOMBRE_USUARIO,

                        password=PASSWORD,

                        first_name='Prueba',

                        last_name='Accesos reiterados',

                        rol=Usuario.Rol.OPERADOR,

                        is_active=True,

                        is_staff=False,

                        debe_cambiar_password=False,

                    )

                    DATOS_SENSIBLES.add(
                        usuario.password
                    )

                    reglas = {

                        regla.codigo: regla

                        for regla in
                        ReglaDeteccion.objects.filter(

                            codigo__in=CODIGOS_REGLAS

                        )

                    }

                    verificar(

                        'Tres reglas localizadas',

                        len(reglas) == 3,

                    )

                    for regla in reglas.values():

                        regla.activa = True

                        regla.notificar = False

                        regla.save(

                            update_fields=[
                                'activa',
                                'notificar',
                            ]

                        )

                    verificar(

                        'Tres reglas activadas temporalmente',

                        ReglaDeteccion.objects.filter(
                            activa=True
                        ).count() == 3,

                    )

                    cliente = Client(
                        enforce_csrf_checks=True
                    )

                    # ==========================
                    # 2. INTENTOS FALLIDOS
                    # ==========================

                    seccion(
                        '2. AUTENTICACION FALLIDA'
                    )

                    intentos = [

                        (
                            ruta_login,
                            'password',
                        ),

                        (
                            ruta_admin,
                            'omitido',
                        ),

                        (
                            ruta_login,
                            'captcha',
                        ),

                        (
                            ruta_admin,
                            'password',
                        ),

                    ]

                    for numero, intento in enumerate(
                        intentos,
                        start=1,
                    ):

                        ruta, modo = intento

                        respuesta = intentar_login(

                            cliente,
                            ruta,
                            modo,

                        )

                        verificar(

                            f'Intento {numero} rechazado',

                            respuesta.status_code == 200,

                        )

                        verificar(

                            'Intento fallido auditado una vez',

                            eventos_login().count()
                            == numero,

                        )

                        verificar(

                            'No existe sesion autenticada',

                            SESSION_KEY
                            not in cliente.session,

                        )

                    verificar(

                        'CAPTCHA omitido auditado',

                        eventos_login().filter(

                            detalles__motivo=(
                                'CAPTCHA_OMITIDO'
                            )

                        ).count() == 1,

                    )

                    verificar(

                        'CAPTCHA incorrecto auditado',

                        eventos_login().filter(

                            detalles__motivo=(
                                'CAPTCHA_INVALIDO_O_EXPIRADO'
                            )

                        ).count() == 1,

                    )

                    verificar(

                        'Cuatro intentos no generan deteccion',

                        not detectar(

                            reglas['login-fallido'],

                            eventos_login(),

                        ),

                    )

                    # ==========================
                    # 3. FUERZA BRUTA
                    # ==========================

                    seccion(
                        '3. BLOQUEO POR FUERZA BRUTA'
                    )

                    respuesta = intentar_login(

                        cliente,

                        ruta_admin,

                        'password',

                    )

                    verificar(

                        'Quinto intento genera HTTP 429',

                        respuesta.status_code == 429,

                    )

                    verificar(

                        'Cinco intentos fallidos registrados',

                        eventos_login().count() == 5,

                    )

                    verificar(

                        'Bloqueo inmediato auditado una vez',

                        eventos_fuerza_bruta().count() == 1,

                    )

                    verificar(

                        'Bloqueo registrado con codigo 429',

                        eventos_fuerza_bruta()
                        .first().codigo_http == 429,

                    )

                    respuesta = intentar_login(

                        cliente,

                        ruta_login,

                        'correcto',

                    )

                    verificar(

                        'Bloqueo compartido entre rutas',

                        respuesta.status_code == 429,

                    )

                    verificar(

                        'Bloqueo no agrega login fallido',

                        eventos_login().count() == 5,

                    )

                    verificar(

                        'Nuevo rechazo auditado una sola vez',

                        eventos_fuerza_bruta().count() == 2,

                    )

                    verificar(

                        'Usuario permanece sin autenticacion',

                        SESSION_KEY not in cliente.session,

                    )

                    # ==========================
                    # 4. ALERTAS DE AUTENTICACION
                    # ==========================

                    seccion(
                        '4. ALERTAS DE AUTENTICACION'
                    )

                    detecciones_login = detectar(

                        reglas['login-fallido'],

                        eventos_login(),

                    )

                    verificar(

                        'Una deteccion de login fallido',

                        len(detecciones_login) == 1,

                    )

                    alerta_login = validar_alerta(
                        detecciones_login[0]
                    )

                    alertas_temporales.append(
                        alerta_login.pk
                    )

                    detecciones_fuerza = detectar(

                        reglas['fuerza-bruta'],

                        eventos_fuerza_bruta(),

                    )

                    verificar(

                        'Dos bloqueos detectados',

                        len(detecciones_fuerza) == 2,

                    )

                    alerta_fuerza = validar_alerta(
                        detecciones_fuerza[0]
                    )

                    alertas_temporales.append(
                        alerta_fuerza.pk
                    )

                    estado, alerta_id = procesar_deteccion(
                        detecciones_fuerza[-1]
                    )

                    verificar(

                        'Segundo bloqueo actualiza alerta',

                        estado == RESULTADO_ACTUALIZADA,

                    )

                    verificar(

                        'Se conserva la alerta de fuerza bruta',

                        alerta_id == alerta_fuerza.pk,

                    )

                    alerta_fuerza.refresh_from_db()

                    verificar(

                        'Dos evidencias de fuerza bruta',

                        alerta_fuerza.cantidad_eventos == 2,

                    )

                    verificar(

                        'Fuerza bruta excluida de acceso denegado',

                        not detectar(

                            reglas['acceso-denegado'],

                            eventos_fuerza_bruta(),

                        ),

                    )

                    # ==========================
                    # 5. ACCESOS SIN PERMISO
                    # ==========================

                    seccion(
                        '5. ACCESOS NO AUTORIZADOS'
                    )

                    cliente_operador = Client(
                        enforce_csrf_checks=True
                    )

                    cliente_operador.force_login(

                        usuario,

                        backend=(
                            'django.contrib.auth.backends.'
                            'ModelBackend'
                        ),

                    )

                    ruta_dashboard = (
                        '/dashboards/'
                        'seguimiento-institucional/'
                    )

                    for _ in range(3):

                        respuesta = cliente_operador.get(

                            ruta_dashboard,

                            secure=True,

                            REMOTE_ADDR=IP_PRUEBA,

                        )

                        verificar(

                            'Dashboard sin permiso devuelve 403',

                            respuesta.status_code == 403,

                        )

                    denegados = eventos_prueba().filter(

                        usuario_id=usuario.pk,

                        accion=ACCION.ACCESO_DENEGADO,

                        resultado=RESULTADO.DENEGADO,

                        detalles__motivo=(
                            'SIN_PERMISO_VISUALIZACION'
                        ),

                    ).order_by(
                        'fecha_evento',
                        'pk',
                    )

                    verificar(

                        'Tres accesos denegados auditados',

                        denegados.count() == 3,

                    )

                    verificar(

                        'Dos accesos no alcanzan umbral',

                        not detectar(

                            reglas['acceso-denegado'],

                            list(denegados)[:2],

                        ),

                    )

                    detecciones_acceso = detectar(

                        reglas['acceso-denegado'],

                        denegados,

                    )

                    verificar(

                        'Tres accesos generan una deteccion',

                        len(detecciones_acceso) == 1,

                    )

                    alerta_acceso = validar_alerta(
                        detecciones_acceso[0]
                    )

                    alertas_temporales.append(
                        alerta_acceso.pk
                    )

                    # ==========================
                    # 6. LIMITES HTTP
                    # ==========================

                    seccion(
                        '6. CONTROL HTTP 429'
                    )

                    cliente_http = Client(
                        enforce_csrf_checks=True
                    )

                    for ventana in range(3):

                        if ventana:

                            vencer_ventana(
                                RECURSO.CAPTCHA_REFRESH
                            )

                        generar_bloqueo_http(

                            cliente_http,

                            ruta_captcha,

                            RECURSO.CAPTCHA_REFRESH,

                            10,

                        )

                    verificar(

                        'Tres ventanas generan tres eventos',

                        eventos_limite(
                            RECURSO.CAPTCHA_REFRESH
                        ).count() == 3,

                    )

                    generar_bloqueo_http(

                        cliente_http,

                        ruta_admin,

                        RECURSO.LOGIN_ADMINISTRATIVO,

                        30,

                    )

                    eventos_captcha = list(

                        eventos_limite(
                            RECURSO.CAPTCHA_REFRESH
                        )

                    )

                    eventos_admin = list(

                        eventos_limite(
                            RECURSO.LOGIN_ADMINISTRATIVO
                        )

                    )

                    verificar(

                        'Recursos diferentes no se mezclan',

                        not detectar(

                            reglas['acceso-denegado'],

                            eventos_captcha[:2]
                            + eventos_admin,

                        ),

                    )

                    detecciones_http = detectar(

                        reglas['acceso-denegado'],

                        eventos_captcha + eventos_admin,

                    )

                    verificar(

                        'Una deteccion independiente de CAPTCHA',

                        len(detecciones_http) == 1,

                    )

                    alerta_http = validar_alerta(
                        detecciones_http[0]
                    )

                    alertas_temporales.append(
                        alerta_http.pk
                    )

                    verificar(

                        'Alerta HTTP distinta del acceso denegado',

                        alerta_http.pk != alerta_acceso.pk,

                    )

                    # ==========================
                    # 7. INDISPONIBILIDAD HTTP
                    # ==========================

                    seccion(
                        '7. CONTROL HTTP 503'
                    )

                    resultado_no_disponible = {

                        'permitido': False,

                        'disponible': False,

                        'limite': 10,

                        'restantes': 0,

                        'reintentar_en': 60,

                        'primer_bloqueo': False,

                    }

                    cache.delete(
                        clave_cache_error
                    )

                    with patch(

                        'usuarios.middleware.controlar_solicitud',

                        return_value=resultado_no_disponible,

                    ):

                        for _ in range(3):

                            respuesta = cliente_http.get(

                                ruta_captcha,

                                secure=True,

                                REMOTE_ADDR=IP_ERROR,

                            )

                            verificar(

                                'Indisponibilidad devuelve HTTP 503',

                                respuesta.status_code == 503,

                            )

                    errores = eventos_prueba().filter(

                        direccion_ip=IP_ERROR,

                        accion=ACCION.ERROR_SISTEMA,

                        resultado=RESULTADO.FALLIDO,

                        detalles__motivo=(

                            'CONTROL_SOLICITUDES_NO_DISPONIBLE'

                        ),

                    )

                    verificar(

                        'Tres errores generan un evento auditado',

                        errores.count() == 1,

                    )

                    verificar(

                        'Codigo HTTP 503 auditado',

                        errores.first().codigo_http == 503,

                    )

                    # ==========================
                    # 8. PROTECCION DE DATOS
                    # ==========================

                    seccion(
                        '8. PROTECCION DE DATOS SENSIBLES'
                    )

                    contenido = json.dumps(

                        list(
                            eventos_prueba().values()
                        ),

                        default=str,

                        ensure_ascii=False,

                    )

                    verificar(

                        'Datos sensibles ausentes en auditoria',

                        all(

                            valor not in contenido

                            for valor in DATOS_SENSIBLES

                            if valor

                        ),

                    )

                    # ==========================
                    # 9. MOTOR CENTRAL
                    # ==========================

                    seccion(
                        '9. MOTOR CENTRAL DE MONITOREO'
                    )

                    eventos_temporales = list(

                        eventos_prueba().order_by(

                            'fecha_evento',

                            'pk',

                        )

                    )

                    with patch(

                        'monitoreo.motor.obtener_eventos',

                        return_value=eventos_temporales,

                    ):

                        resultado_motor = ejecutar_motor(

                            desde=(

                                timezone.now()

                                - timedelta(minutes=30)

                            )

                        )

                    verificar(

                        'Motor ejecutado exitosamente',

                        resultado_motor['estado']
                        == 'EXITOSO',

                    )

                    verificar(

                        'Tres reglas procesadas',

                        resultado_motor['reglas_procesadas']
                        == 3,

                    )

                    verificar(

                        'Motor sin errores',

                        resultado_motor['errores'] == 0,

                    )

                    verificar(

                        'Motor reconoce detecciones existentes',

                        resultado_motor['detecciones_duplicadas']
                        > 0,

                    )

                    verificar(

                        'Motor no crea alertas duplicadas',

                        resultado_motor['alertas_creadas']
                        == 0,

                    )

                    verificar(

                        'Cuatro alertas independientes',

                        len(set(alertas_temporales)) == 4,

                    )

                    verificar(

                        'Cuatro alertas conservadas',

                        AlertaSeguridad.objects.filter(

                            pk__in=alertas_temporales

                        ).count() == 4,

                    )

                finally:

                    seccion(
                        '10. REVERSION TRANSACCIONAL'
                    )

                    transaction.set_rollback(True)

    except Exception as error:

        print()

        print(
            'Error durante la prueba:',
            type(error).__name__,
        )

        RESULTADOS.append(

            (
                'Ejecucion integral completa',
                False,
            )

        )

    finally:

        cache.delete(
            clave_cache_error
        )

    # ======================================
    # COMPROBAR REVERSIÓN
    # ======================================

    seccion(
        '11. COMPROBACION DE LIMPIEZA'
    )

    verificar(

        'Usuario temporal revertido',

        not Usuario.objects.filter(

            username=NOMBRE_USUARIO

        ).exists(),

    )

    verificar(

        'Eventos temporales revertidos',

        not eventos_prueba().exists(),

    )

    verificar(

        'Intentos Axes revertidos',

        not AccessAttempt.objects.filter(

            username=NOMBRE_USUARIO

        ).exists(),

    )

    verificar(

        'Contadores HTTP revertidos',

        not ControlSolicitud.objects.filter(

            direccion_ip__in=IPS_PRUEBA

        ).exists(),

    )

    verificar(

        'Alertas temporales revertidas',

        not AlertaSeguridad.objects.filter(

            pk__in=alertas_temporales

        ).exists(),

    )

    verificar(

        'Evidencias temporales revertidas',

        not AlertaEvento.objects.filter(

            alerta_id__in=alertas_temporales

        ).exists(),

    )

    verificar(

        'Actuaciones temporales revertidas',

        not ActuacionAlerta.objects.filter(

            alerta_id__in=alertas_temporales

        ).exists(),

    )

    estado_reglas_final = list(

        ReglaDeteccion.objects.order_by(
            'pk'
        ).values_list(

            'pk',

            'activa',

            'notificar',

        )

    )

    verificar(

        'Configuracion original de reglas conservada',

        estado_reglas_final
        == estado_reglas_inicial,

    )

    # ======================================
    # RESULTADO FINAL
    # ======================================

    total = len(RESULTADOS)

    exitosas = sum(

        1

        for _, correcto in RESULTADOS

        if correcto

    )

    fallidas = total - exitosas

    porcentaje = (

        exitosas / total * 100

        if total else 0

    )

    seccion(
        'RESULTADO FINAL'
    )

    print(f'Total de pruebas: {total}')

    print(f'Pruebas exitosas: {exitosas}')

    print(f'Pruebas fallidas: {fallidas}')

    print(f'Porcentaje de exito: {porcentaje:.2f}%')

    if fallidas:

        print()
        print('PRUEBAS FALLIDAS:')

        for nombre, correcto in RESULTADOS:

            if not correcto:

                print(f' - {nombre}')

        raise SystemExit(1)

    print()

    print(

        'DETECCION DE ACCESOS REITERADOS '

        'VALIDADA SATISFACTORIAMENTE.'

    )

    print('=' * 65)


ejecutar_pruebas()