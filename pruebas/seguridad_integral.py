
from datetime import timedelta
from uuid import uuid4
from unittest.mock import patch
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.db import transaction, IntegrityError
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from dashboards.models import Dashboard, PermisoDashboard

from dashboards.permisos import (
    puede_visualizar_dashboard,
    puede_exportar_dashboard,
    obtener_dashboards_autorizados,
)

from auditoria.models import EventoAuditoria
from usuarios.models import ControlSolicitud


# ==========================================
# CONFIGURACION DE PRUEBAS
# ==========================================

Usuario = get_user_model()

IDENTIFICADOR = uuid4().hex[:12]

PASSWORD = uuid4().hex + '!Aa9'

IP_PRUEBA = '192.0.2.190'

CODIGO_DASHBOARD = 'seguimiento-institucional'

BACKEND = 'django.contrib.auth.backends.ModelBackend'

superadas = 0
fallidas = []


# ==========================================
# RUTAS DEL SISTEMA
# ==========================================

URL_PANEL = reverse('panel:inicio')

URL_LOGIN = reverse('usuarios:login')

URL_LOGOUT = reverse('usuarios:logout')

URL_PASSWORD = reverse('usuarios:cambiar_password')

URL_DASHBOARD = reverse(
    'dashboards:seguimiento:inicio'
)

URL_AUTOCOMPLETAR = reverse(
    'dashboards:seguimiento:autocompletar_entidades'
)

URL_EXCEL = reverse(
    'dashboards:seguimiento:exportar_excel'
)

URL_CSV = reverse(
    'dashboards:seguimiento:exportar_csv'
)

URL_PDF = reverse(
    'dashboards:seguimiento:exportar_pdf'
)

URL_CAPTCHA = reverse('captcha-refresh')

URL_ADMIN_LOGIN = reverse('admin:login')

EXPORTACIONES = [
    ('Excel', URL_EXCEL),
    ('CSV', URL_CSV),
    ('PDF', URL_PDF),
]


# ==========================================
# FUNCIONES AUXILIARES
# ==========================================

def verificar(condicion, mensaje):

    global superadas

    if condicion:

        superadas += 1

        print(f'[OK] {mensaje}')

    else:

        fallidas.append(mensaje)

        print(f'[ERROR] {mensaje}')


def seccion(numero, titulo):

    print('\n' + '=' * 65)

    print(f'{numero}. {titulo}')

    print('=' * 65)


def nuevo_cliente():

    return Client(
        enforce_csrf_checks=True,
        HTTP_HOST='localhost',
        REMOTE_ADDR=IP_PRUEBA,
    )


def crear_usuario(sufijo, **kwargs):

    datos = {
        'rol': Usuario.Rol.OPERADOR,
        'is_active': True,
        'debe_cambiar_password': False,
    }

    datos.update(kwargs)

    return Usuario.objects.create_user(
        username=f'prueba_seg_{IDENTIFICADOR}_{sufijo}',
        password=PASSWORD,
        **datos,
    )


def autenticar(usuario):

    cliente = nuevo_cliente()

    cliente.force_login(
        usuario,
        backend=BACKEND,
    )

    return cliente


def redirige_a(respuesta, ruta):

    return (
        respuesta.status_code == 302
        and urlsplit(
            respuesta.get('Location', '')
        ).path == ruta
    )


def verificar_encabezados(respuesta, nombre):

    verificar(
        respuesta.get('X-Frame-Options') == 'DENY',
        f'{nombre}: proteccion clickjacking.',
    )

    verificar(
        respuesta.get('X-Content-Type-Options') == 'nosniff',
        f'{nombre}: proteccion nosniff.',
    )

    verificar(
        respuesta.get('Referrer-Policy') == 'same-origin',
        f'{nombre}: politica Referrer.',
    )


def verificar_no_cache(respuesta, nombre):

    verificar(
        'no-store' in respuesta.get('Cache-Control', ''),
        f'{nombre}: almacenamiento en cache deshabilitado.',
    )


def verificar_auditoria(usuario, motivo):

    verificar(
        EventoAuditoria.objects.filter(
            usuario=usuario,
            accion=EventoAuditoria.Accion.ACCESO_DENEGADO,
            resultado=EventoAuditoria.Resultado.DENEGADO,
            detalles__motivo=motivo,
        ).exists(),
        f'Auditoria registrada: {motivo}.',
    )


# ==========================================
# VALIDACIONES PREVIAS
# ==========================================

if not settings.DEBUG:

    raise RuntimeError(
        'Ejecutar solamente en el entorno local de desarrollo.'
    )


dashboard = Dashboard.objects.get(
    codigo=CODIGO_DASHBOARD,
    activo=True,
)


MODELOS_CONTROLADOS = [
    Usuario,
    Dashboard,
    PermisoDashboard,
    EventoAuditoria,
    Session,
    ControlSolicitud,
]

cantidades_originales = {
    modelo._meta.label: modelo.objects.count()
    for modelo in MODELOS_CONTROLADOS
}


print('\n' + '=' * 65)

print('PRUEBA INTEGRAL DE SEGURIDAD')

print('PLATAFORMA BI INSTITUCIONAL')

print('=' * 65)


# ==========================================
# TRANSACCION DE PRUEBAS
# ==========================================

with transaction.atomic():

    try:

        # ==================================
        # USUARIOS TEMPORALES
        # ==================================

        sin_permiso = crear_usuario(
            'sin_permiso'
        )

        visualizador = crear_usuario(
            'visualizador'
        )

        exportador = crear_usuario(
            'exportador'
        )

        cambio_password = crear_usuario(
            'password',
            debe_cambiar_password=True,
        )

        inactivo = crear_usuario(
            'inactivo',
            is_active=False,
        )

        administrador = crear_usuario(
            'administrador',
            rol=Usuario.Rol.ADMINISTRADOR,
        )

        permiso_visualizador = (
            PermisoDashboard.objects.create(
                usuario=visualizador,
                dashboard=dashboard,
                puede_visualizar=True,
                puede_exportar=False,
                activo=True,
            )
        )

        permiso_exportador = (
            PermisoDashboard.objects.create(
                usuario=exportador,
                dashboard=dashboard,
                puede_visualizar=True,
                puede_exportar=True,
                activo=True,
            )
        )

        PermisoDashboard.objects.create(
            usuario=cambio_password,
            dashboard=dashboard,
            puede_visualizar=True,
            puede_exportar=True,
            activo=True,
        )

        PermisoDashboard.objects.create(
            usuario=inactivo,
            dashboard=dashboard,
            puede_visualizar=True,
            puede_exportar=True,
            activo=True,
        )


        # ==================================
        # 1. ACCESO ANONIMO
        # ==================================

        seccion(1, 'ACCESO ANONIMO')

        cliente = nuevo_cliente()

        rutas_protegidas = [
            ('Panel', URL_PANEL),
            ('Dashboard', URL_DASHBOARD),
            ('Autocompletador', URL_AUTOCOMPLETAR),
        ] + EXPORTACIONES

        for nombre, ruta in rutas_protegidas:

            respuesta = cliente.get(ruta)

            verificar(
                redirige_a(respuesta, URL_LOGIN),
                f'{nombre}: acceso anonimo rechazado.',
            )


        # ==================================
        # 2. OPERADOR SIN PERMISOS
        # ==================================

        seccion(2, 'OPERADOR SIN PERMISOS')

        cliente = autenticar(sin_permiso)

        verificar(
            not puede_visualizar_dashboard(
                sin_permiso,
                dashboard,
            ),
            'Sin permiso de visualizacion.',
        )

        verificar(
            not puede_exportar_dashboard(
                sin_permiso,
                dashboard,
            ),
            'Sin permiso de exportacion.',
        )

        verificar(
            not obtener_dashboards_autorizados(
                sin_permiso
            ).exists(),
            'No tiene dashboards autorizados.',
        )

        verificar(
            cliente.get(URL_PANEL).status_code == 200,
            'Acceso al panel personal permitido.',
        )

        verificar(
            cliente.get(URL_DASHBOARD).status_code == 403,
            'Acceso directo al dashboard rechazado.',
        )

        verificar(
            cliente.get(
                URL_AUTOCOMPLETAR,
                {'q': 'ministerio'},
            ).status_code == 403,
            'Autocompletador protegido.',
        )

        for nombre, ruta in EXPORTACIONES:

            verificar(
                cliente.get(ruta).status_code == 403,
                f'Exportacion {nombre} rechazada.',
            )

        verificar_auditoria(
            sin_permiso,
            'SIN_PERMISO_VISUALIZACION',
        )

        verificar_auditoria(
            sin_permiso,
            'SIN_PERMISO_EXPORTACION',
        )


        # ==================================
        # 3. PERMISO SOLO VISUALIZACION
        # ==================================

        seccion(3, 'PERMISO SOLO VISUALIZACION')

        cliente = autenticar(visualizador)

        verificar(
            puede_visualizar_dashboard(
                visualizador,
                dashboard,
            ),
            'Permiso de visualizacion reconocido.',
        )

        verificar(
            not puede_exportar_dashboard(
                visualizador,
                dashboard,
            ),
            'Exportacion no autorizada.',
        )

        verificar(
            obtener_dashboards_autorizados(
                visualizador
            ).filter(pk=dashboard.pk).exists(),
            'Dashboard disponible para el usuario.',
        )

        respuesta = cliente.get(URL_DASHBOARD)

        verificar(
            respuesta.status_code == 200,
            'Visualizacion autorizada.',
        )

        verificar_encabezados(
            respuesta,
            'Dashboard',
        )

        verificar_no_cache(
            respuesta,
            'Dashboard',
        )

        respuesta = cliente.get(
            URL_AUTOCOMPLETAR,
            {'q': 'ministerio'},
        )

        verificar(
            respuesta.status_code == 200,
            'Autocompletador autorizado.',
        )

        verificar(
            'application/json'
            in respuesta.get('Content-Type', ''),
            'Autocompletador devuelve JSON.',
        )

        verificar_no_cache(
            respuesta,
            'Autocompletador',
        )

        for nombre, ruta in EXPORTACIONES:

            verificar(
                cliente.get(ruta).status_code == 403,
                f'Exportacion {nombre} bloqueada.',
            )

        verificar_auditoria(
            visualizador,
            'SIN_PERMISO_EXPORTACION',
        )


        # ==================================
        # 4. PERMISO DE EXPORTACION
        # ==================================

        seccion(4, 'PERMISO DE EXPORTACION')

        cliente = autenticar(exportador)

        verificar(
            puede_visualizar_dashboard(
                exportador,
                dashboard,
            ),
            'Visualizacion autorizada.',
        )

        verificar(
            puede_exportar_dashboard(
                exportador,
                dashboard,
            ),
            'Exportacion autorizada.',
        )

        formatos = [
            (
                'Excel',
                URL_EXCEL,
                'application/vnd.openxmlformats-'
                'officedocument.spreadsheetml.sheet',
                b'PK',
                EventoAuditoria.Accion.EXPORTACION_EXCEL,
            ),
            (
                'CSV',
                URL_CSV,
                'text/csv',
                b'\xef\xbb\xbf',
                EventoAuditoria.Accion.EXPORTACION_CSV,
            ),
            (
                'PDF',
                URL_PDF,
                'application/pdf',
                b'%PDF',
                EventoAuditoria.Accion.EXPORTACION_PDF,
            ),
        ]

        for nombre, ruta, tipo, firma, accion in formatos:

            print(f'\nGenerando reporte {nombre}...')

            respuesta = cliente.get(ruta)

            verificar(
                respuesta.status_code == 200,
                f'{nombre}: descarga autorizada.',
            )

            verificar(
                tipo in respuesta.get('Content-Type', ''),
                f'{nombre}: tipo de contenido correcto.',
            )

            verificar(
                'attachment' in respuesta.get(
                    'Content-Disposition',
                    '',
                ),
                f'{nombre}: descarga como archivo adjunto.',
            )

            verificar(
                respuesta.content.startswith(firma),
                f'{nombre}: firma de archivo correcta.',
            )

            verificar_no_cache(
                respuesta,
                nombre,
            )

            verificar(
                EventoAuditoria.objects.filter(
                    usuario=exportador,
                    accion=accion,
                    resultado=EventoAuditoria.Resultado.EXITOSO,
                ).exists(),
                f'{nombre}: auditoria de exportacion.',
            )


        # ==================================
        # 5. CAMBIO OBLIGATORIO DE PASSWORD
        # ==================================

        seccion(5, 'CAMBIO OBLIGATORIO DE PASSWORD')

        cliente = autenticar(cambio_password)

        verificar(
            redirige_a(
                cliente.get(URL_PANEL),
                URL_PASSWORD,
            ),
            'Panel redirige al cambio de password.',
        )

        verificar(
            cliente.get(URL_PASSWORD).status_code == 200,
            'Formulario de cambio disponible.',
        )

        verificar(
            cliente.get(URL_DASHBOARD).status_code == 403,
            'Dashboard bloqueado hasta cambiar password.',
        )

        verificar(
            cliente.get(URL_AUTOCOMPLETAR).status_code == 403,
            'Autocompletador bloqueado.',
        )

        for nombre, ruta in EXPORTACIONES:

            verificar(
                cliente.get(ruta).status_code == 403,
                f'{nombre}: bloqueado por password pendiente.',
            )

        verificar_auditoria(
            cambio_password,
            'CAMBIO_PASSWORD_PENDIENTE',
        )


        # ==================================
        # 6. USUARIO INACTIVO
        # ==================================

        seccion(6, 'USUARIO INACTIVO')

        verificar(
            not puede_visualizar_dashboard(
                inactivo,
                dashboard,
            ),
            'Usuario inactivo sin visualizacion.',
        )

        verificar(
            not puede_exportar_dashboard(
                inactivo,
                dashboard,
            ),
            'Usuario inactivo sin exportacion.',
        )

        cliente = autenticar(inactivo)

        for nombre, ruta in rutas_protegidas:

            verificar(
                redirige_a(
                    cliente.get(ruta),
                    URL_LOGIN,
                ),
                f'{nombre}: usuario inactivo rechazado.',
            )


        # ==================================
        # 7. REVOCACION DE PERMISOS
        # ==================================

        seccion(7, 'REVOCACION DE PERMISOS')

        cliente = autenticar(exportador)

        permiso_exportador.activo = False

        permiso_exportador.save(
            update_fields=['activo']
        )

        verificar(
            cliente.get(URL_DASHBOARD).status_code == 403,
            'Revocacion inmediata de visualizacion.',
        )

        verificar(
            cliente.get(URL_CSV).status_code == 403,
            'Revocacion inmediata de exportacion.',
        )

        permiso_exportador.activo = True

        permiso_exportador.puede_exportar = False

        permiso_exportador.save(
            update_fields=[
                'activo',
                'puede_exportar',
            ]
        )

        verificar(
            cliente.get(URL_DASHBOARD).status_code == 200,
            'Visualizacion restablecida.',
        )

        verificar(
            cliente.get(URL_CSV).status_code == 403,
            'Exportacion continua bloqueada.',
        )

        permiso_exportador.puede_exportar = True

        permiso_exportador.save(
            update_fields=['puede_exportar']
        )


        # ==================================
        # 8. RESTRICCIONES DE BASE DE DATOS
        # ==================================

        seccion(8, 'RESTRICCIONES DE BASE DE DATOS')

        duplicado_rechazado = False

        try:

            with transaction.atomic():

                PermisoDashboard.objects.create(
                    usuario=visualizador,
                    dashboard=dashboard,
                )

        except IntegrityError:

            duplicado_rechazado = True

        verificar(
            duplicado_rechazado,
            'Permisos duplicados rechazados.',
        )

        permiso_invalido_rechazado = False

        try:

            with transaction.atomic():

                PermisoDashboard.objects.create(
                    usuario=sin_permiso,
                    dashboard=dashboard,
                    puede_visualizar=False,
                    puede_exportar=True,
                )

        except IntegrityError:

            permiso_invalido_rechazado = True

        verificar(
            permiso_invalido_rechazado,
            'Exportacion sin visualizacion rechazada.',
        )


        # ==================================
        # 9. ROL ADMINISTRADOR
        # ==================================

        seccion(9, 'ROL ADMINISTRADOR')

        verificar(
            puede_visualizar_dashboard(
                administrador,
                dashboard,
            ),
            'Administrador puede visualizar.',
        )

        verificar(
            puede_exportar_dashboard(
                administrador,
                dashboard,
            ),
            'Administrador puede exportar.',
        )

        cliente = autenticar(administrador)

        verificar(
            cliente.get(URL_DASHBOARD).status_code == 200,
            'Acceso del administrador autorizado.',
        )


        # ==================================
        # 10. DASHBOARD INACTIVO
        # ==================================

        seccion(10, 'DASHBOARD INACTIVO')

        cliente = autenticar(exportador)

        try:

            with transaction.atomic():

                Dashboard.objects.filter(
                    pk=dashboard.pk
                ).update(activo=False)

                verificar(
                    cliente.get(
                        URL_DASHBOARD
                    ).status_code == 404,
                    'Dashboard inactivo no disponible.',
                )

                verificar(
                    cliente.get(
                        URL_AUTOCOMPLETAR
                    ).status_code == 404,
                    'Autocompletador inactivo protegido.',
                )

                verificar(
                    cliente.get(URL_CSV).status_code == 404,
                    'Exportacion de dashboard inactivo rechazada.',
                )

                verificar_auditoria(
                    exportador,
                    'DASHBOARD_NO_DISPONIBLE',
                )

        finally:

            Dashboard.objects.filter(
                pk=dashboard.pk
            ).update(activo=True)


        # ==================================
        # 11. EXPIRACION DE SESIONES
        # ==================================

        seccion(11, 'EXPIRACION DE SESIONES')

        cliente = autenticar(visualizador)

        clave_sesion = cliente.cookies[
            settings.SESSION_COOKIE_NAME
        ].value

        verificar(
            Session.objects.filter(
                session_key=clave_sesion,
                expire_date__gt=timezone.now(),
            ).exists(),
            'Sesion activa almacenada en PostgreSQL.',
        )

        verificar(
            cliente.get(URL_DASHBOARD).status_code == 200,
            'Sesion vigente permite acceso.',
        )

        Session.objects.filter(
            session_key=clave_sesion
        ).update(
            expire_date=(
                timezone.now() - timedelta(minutes=1)
            )
        )

        verificar(
            redirige_a(
                cliente.get(URL_DASHBOARD),
                URL_LOGIN,
            ),
            'Sesion expirada rechazada.',
        )

        verificar(
            redirige_a(
                cliente.get(URL_CSV),
                URL_LOGIN,
            ),
            'Sesion expirada no permite exportar.',
        )


        # ==================================
        # 12. LOGOUT E INVALIDACION
        # ==================================

        seccion(12, 'LOGOUT E INVALIDACION')

        cliente = autenticar(visualizador)

        clave_sesion = cliente.cookies[
            settings.SESSION_COOKIE_NAME
        ].value

        cliente.get(URL_PASSWORD)

        csrf = cliente.cookies[
            settings.CSRF_COOKIE_NAME
        ].value

        respuesta = cliente.post(
            URL_LOGOUT,
            {'csrfmiddlewaretoken': csrf},
        )

        verificar(
            redirige_a(respuesta, URL_LOGIN),
            'Cierre de sesion exitoso.',
        )

        verificar(
            not Session.objects.filter(
                session_key=clave_sesion
            ).exists(),
            'Sesion anterior eliminada.',
        )

        cliente_anterior = nuevo_cliente()

        cliente_anterior.cookies[
            settings.SESSION_COOKIE_NAME
        ] = clave_sesion

        verificar(
            redirige_a(
                cliente_anterior.get(URL_DASHBOARD),
                URL_LOGIN,
            ),
            'Reutilizacion de cookie anterior rechazada.',
        )


        # ==================================
        # 13. PROTECCION CSRF
        # ==================================

        seccion(13, 'PROTECCION CSRF')

        cliente = autenticar(visualizador)

        cliente.get(URL_PASSWORD)

        verificar(
            cliente.post(URL_LOGOUT).status_code == 403,
            'Logout sin CSRF rechazado.',
        )

        verificar(
            cliente.post(URL_PASSWORD).status_code == 403,
            'Cambio de password sin CSRF rechazado.',
        )

        verificar(
            cliente.post(
                URL_PASSWORD,
                {'csrfmiddlewaretoken': 'token-invalido'},
            ).status_code == 403,
            'Token CSRF incorrecto rechazado.',
        )

        verificar(
            cliente.post(URL_CAPTCHA).status_code == 403,
            'Renovacion CAPTCHA sin CSRF rechazada.',
        )

        verificar(
            cliente.get(URL_CAPTCHA).status_code == 405,
            'Renovacion CAPTCHA mediante GET rechazada.',
        )

        verificar(
            cliente.get(URL_DASHBOARD).status_code == 200,
            'Sesion conservada tras solicitudes rechazadas.',
        )


        # ==================================
        # 14. CONFIGURACION DE SEGURIDAD
        # ==================================

        seccion(14, 'CONFIGURACION DE SEGURIDAD')

        verificar(
            settings.SESSION_COOKIE_AGE == 1800,
            'Sesion configurada para 30 minutos.',
        )

        verificar(
            settings.SESSION_COOKIE_HTTPONLY,
            'Cookie de sesion HttpOnly.',
        )

        verificar(
            settings.SESSION_COOKIE_SAMESITE == 'Lax',
            'Cookie de sesion SameSite Lax.',
        )

        verificar(
            settings.SESSION_SAVE_EVERY_REQUEST,
            'Renovacion de sesion por actividad.',
        )

        verificar(
            settings.SESSION_EXPIRE_AT_BROWSER_CLOSE,
            'Cookie expira al cerrar navegador.',
        )

        verificar(
            settings.CSRF_COOKIE_SAMESITE == 'Lax',
            'Cookie CSRF SameSite Lax.',
        )

        verificar(
            settings.SECURE_CONTENT_TYPE_NOSNIFF,
            'Proteccion nosniff habilitada.',
        )

        verificar(
            settings.X_FRAME_OPTIONS == 'DENY',
            'Proteccion clickjacking habilitada.',
        )

        verificar(
            settings.SECURE_REFERRER_POLICY == 'same-origin',
            'Politica Referrer correcta.',
        )

        verificar(
            settings.MIDDLEWARE.index(
                'django.middleware.clickjacking.'
                'XFrameOptionsMiddleware'
            )
            <
            settings.MIDDLEWARE.index(
                'usuarios.middleware.'
                'SeguridadSolicitudesMiddleware'
            ),
            'Clickjacking antes del control de solicitudes.',
        )


        # ==================================
        # 15. RESPUESTAS HTTP 429 Y 503
        # ==================================

        seccion(15, 'RESPUESTAS HTTP 429 Y 503')

        rutas_seguridad = [
            ('Login institucional', URL_LOGIN),
            ('Login administrativo', URL_ADMIN_LOGIN),
            ('CAPTCHA', URL_CAPTCHA),
        ]

        for disponible, codigo in [
            (True, 429),
            (False, 503),
        ]:

            resultado_simulado = {
                'permitido': False,
                'disponible': disponible,
                'limite': 10,
                'restantes': 0,
                'reintentar_en': 60,
            }

            for nombre, ruta in rutas_seguridad:

                cliente = nuevo_cliente()

                with patch(
                    'usuarios.middleware.controlar_solicitud',
                    return_value=resultado_simulado,
                ):

                    respuesta = cliente.get(ruta)

                etiqueta = f'{nombre} HTTP {codigo}'

                verificar(
                    respuesta.status_code == codigo,
                    f'{etiqueta}: codigo HTTP correcto.',
                )

                verificar_encabezados(
                    respuesta,
                    etiqueta,
                )

                verificar_no_cache(
                    respuesta,
                    etiqueta,
                )

                verificar(
                    respuesta.get('Retry-After') == '60',
                    f'{etiqueta}: encabezado Retry-After.',
                )

                verificar(
                    settings.SESSION_COOKIE_NAME
                    not in respuesta.cookies,
                    f'{etiqueta}: no crea cookie de sesion.',
                )

                tipo_esperado = (
                    'application/json'
                    if ruta == URL_CAPTCHA
                    else 'text/html'
                )

                verificar(
                    tipo_esperado in respuesta.get(
                        'Content-Type',
                        '',
                    ),
                    f'{etiqueta}: tipo de respuesta correcto.',
                )


    finally:

        # Revertir usuarios, permisos, sesiones,
        # auditoria y demas cambios temporales.

        transaction.set_rollback(True)


# ==========================================
# 16. CONSERVACION DE REGISTROS
# ==========================================

seccion(16, 'CONSERVACION DE REGISTROS')

for modelo in MODELOS_CONTROLADOS:

    etiqueta = modelo._meta.label

    cantidad_actual = modelo.objects.count()

    verificar(
        cantidad_actual == cantidades_originales[etiqueta],
        f'{etiqueta}: cantidad original conservada.',
    )

verificar(
    not Usuario.objects.filter(
        username__startswith=(
            f'prueba_seg_{IDENTIFICADOR}_'
        )
    ).exists(),
    'Usuarios temporales revertidos.',
)

verificar(
    Dashboard.objects.filter(
        codigo=CODIGO_DASHBOARD,
        activo=True,
    ).exists(),
    'Dashboard institucional activo y conservado.',
)


# ==========================================
# RESULTADO FINAL
# ==========================================

print('\n' + '=' * 65)

print('RESUMEN FINAL DE SEGURIDAD')

print('=' * 65)

print(f'PRUEBAS SUPERADAS: {superadas}')

print(f'PRUEBAS FALLIDAS: {len(fallidas)}')

print(
    f'TOTAL DE PRUEBAS: '
    f'{superadas + len(fallidas)}'
)

if fallidas:

    print('\nRESULTADO: REQUIERE REVISION')

    for numero, mensaje in enumerate(fallidas, 1):

        print(f'{numero}. {mensaje}')

    raise SystemExit(1)

else:

    print('\nRESULTADO: SATISFACTORIO')

    print('Registros temporales revertidos.')

print('=' * 65)
