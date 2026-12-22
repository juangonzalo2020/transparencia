
import json

from uuid import uuid4
from unittest.mock import patch
from html.parser import HTMLParser

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.contrib.admin.models import LogEntry
from django.contrib.sessions.models import Session
from django.db import transaction, DatabaseError
from django.test import Client
from django.urls import reverse

from auditoria.models import EventoAuditoria

from auditoria.servicios import (
    ErrorAuditoriaObligatoria,
)


# ==========================================
# CONFIGURACION GENERAL
# ==========================================

Usuario = get_user_model()

IDENTIFICADOR = uuid4().hex[:12]

PASSWORD = uuid4().hex + '!Aa9'

PASSWORD_NUEVO = uuid4().hex + '!Bb8'

PASSWORD_FALLIDO = uuid4().hex + '!Cc7'

IP_PRUEBA = '192.0.2.220'

superadas = 0

fallidas = []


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


def exigir(condicion, mensaje):

    verificar(condicion, mensaje)

    if not condicion:

        raise RuntimeError(mensaje)


def seccion(numero, titulo):

    print('\n' + '=' * 65)

    print(f'{numero}. {titulo}')

    print('=' * 65)


def crear_cliente(usuario):

    cliente = Client(
        enforce_csrf_checks=True,
        REMOTE_ADDR=IP_PRUEBA,
        HTTP_USER_AGENT='Prueba HTTP Administrativa BI',
    )

    cliente.force_login(
        usuario,
        backend=(
            'django.contrib.auth.backends.ModelBackend'
        ),
    )

    return cliente


def obtener_eventos(usuario, accion=None):

    eventos = EventoAuditoria.objects.filter(
        modulo='usuarios',
        detalles__usuario_id=usuario.pk,
    )

    if accion is not None:

        eventos = eventos.filter(
            accion=accion
        )

    return eventos


def ultimo_evento(usuario, accion):

    return obtener_eventos(
        usuario,
        accion,
    ).order_by('-pk').first()


# ==========================================
# EXTRAER TOKEN CSRF
# ==========================================

class ExtractorCSRF(HTMLParser):

    def __init__(self):

        super().__init__()

        self.token = None

    def handle_starttag(self, tag, attrs):

        if tag != 'input':

            return

        atributos = dict(attrs)

        if atributos.get('name') == 'csrfmiddlewaretoken':

            self.token = atributos.get('value')


def obtener_csrf(cliente, url):

    respuesta = cliente.get(url)

    if respuesta.status_code != 200:

        raise RuntimeError(
            f'No se pudo abrir {url}. '
            f'HTTP {respuesta.status_code}'
        )

    parser = ExtractorCSRF()

    parser.feed(
        respuesta.content.decode('utf-8')
    )

    if not parser.token:

        raise RuntimeError(
            'No se encontro el token CSRF.'
        )

    return parser.token


def enviar_formulario(cliente, url, datos):

    token = obtener_csrf(
        cliente,
        url,
    )

    return cliente.post(
        url,
        {
            **datos,
            'csrfmiddlewaretoken': token,
        },
    )


def mostrar_errores(respuesta):

    contexto = getattr(
        respuesta,
        'context_data',
        None,
    ) or {}

    formulario = contexto.get('form')

    if formulario is None:

        admin_form = contexto.get('adminform')

        if admin_form is not None:

            formulario = admin_form.form

    if formulario is not None:

        # Mostrar solo nombres de campos y codigos.
        # No imprimir valores enviados.

        errores = formulario.errors.as_data()

        for campo, lista in errores.items():

            print(
                'Campo:',
                campo,
                '| Codigos:',
                [error.code for error in lista],
            )


# ==========================================
# DATOS DE FORMULARIOS
# ==========================================

def datos_creacion(username):

    return {
        'username': username,
        'usable_password': 'true',
        'password1': PASSWORD,
        'password2': PASSWORD,
        'first_name': 'Usuario',
        'last_name': 'Temporal',
        'email': '',
        'rol': Usuario.Rol.OPERADOR,
        'cargo': 'Analista',
        'unidad': 'Unidad de Prueba',
        '_save': 'Guardar',
    }


def datos_modificacion(usuario, **cambios):

    datos = {
        'username': usuario.username,
        'first_name': usuario.first_name,
        'last_name': usuario.last_name,
        'email': usuario.email,
        'rol': usuario.rol,
        'cargo': usuario.cargo,
        'unidad': usuario.unidad,
        'groups': list(
            usuario.groups.values_list(
                'pk',
                flat=True,
            )
        ),
        'user_permissions': list(
            usuario.user_permissions.values_list(
                'pk',
                flat=True,
            )
        ),
        'date_joined_0': (
            usuario.date_joined.strftime('%Y-%m-%d')
        ),
        'date_joined_1': (
            usuario.date_joined.strftime('%H:%M:%S')
        ),
        '_save': 'Guardar',
    }

    if usuario.last_login:

        datos['last_login_0'] = (
            usuario.last_login.strftime('%Y-%m-%d')
        )

        datos['last_login_1'] = (
            usuario.last_login.strftime('%H:%M:%S')
        )

    else:

        datos['last_login_0'] = ''

        datos['last_login_1'] = ''

    for campo in (
        'is_active',
        'is_staff',
        'is_superuser',
        'debe_cambiar_password',
    ):

        if getattr(usuario, campo):

            datos[campo] = 'on'

    for campo, valor in cambios.items():

        if valor is False or valor is None:

            datos.pop(campo, None)

        elif valor is True:

            datos[campo] = 'on'

        else:

            datos[campo] = valor

    return datos


def datos_password(password1, password2):

    return {
        'password1': password1,
        'password2': password2,
        'usable_password': 'true',
        'set-password': 'Guardar',
    }


# ==========================================
# VALIDACIONES PREVIAS
# ==========================================

if not settings.DEBUG:

    raise RuntimeError(
        'Ejecutar solamente en el entorno local.'
    )


MODELOS_CONTROLADOS = [
    Usuario,
    EventoAuditoria,
    Session,
    LogEntry,
]

cantidades_originales = {
    modelo._meta.label: modelo.objects.count()
    for modelo in MODELOS_CONTROLADOS
}


print('\n' + '=' * 65)

print('PRUEBAS HTTP DE AUDITORIA ADMINISTRATIVA')

print('PLATAFORMA BI INSTITUCIONAL')

print('=' * 65)


# ==========================================
# TRANSACCION GENERAL
# ==========================================

with transaction.atomic():

    try:

        administrador = Usuario.objects.create_superuser(
            username=f'prueba_http_admin_{IDENTIFICADOR}',
            email='',
            password=PASSWORD,
            rol=Usuario.Rol.ADMINISTRADOR,
            debe_cambiar_password=False,
        )

        delegado = Usuario.objects.create_user(
            username=f'prueba_http_delegado_{IDENTIFICADOR}',
            password=PASSWORD,
            rol=Usuario.Rol.ADMINISTRADOR,
            is_staff=True,
            is_active=True,
            debe_cambiar_password=False,
        )

        # Otorgar permisos nativos para comprobar
        # que la restriccion de superusuario funciona
        # incluso cuando el delegado tiene permisos.

        permisos = Permission.objects.filter(
            content_type__app_label='usuarios',
            content_type__model='usuario',
            codename__in=[
                'add_usuario',
                'change_usuario',
                'delete_usuario',
                'view_usuario',
            ],
        )

        delegado.user_permissions.set(permisos)

        cliente = crear_cliente(administrador)

        cliente_delegado = crear_cliente(delegado)

        url_crear = reverse(
            'admin:usuarios_usuario_add'
        )


        # ==================================
        # 1. ACCESO ADMINISTRATIVO
        # ==================================

        seccion(1, 'ACCESO ADMINISTRATIVO')

        respuesta = cliente.get(url_crear)

        exigir(
            respuesta.status_code == 200,
            'Formulario de creacion accesible.',
        )

        verificar(
            cliente_delegado.get(
                url_crear
            ).status_code == 403,
            'Delegado sin acceso a creacion.',
        )

        verificar(
            Client().get(
                url_crear
            ).status_code == 302,
            'Usuario anonimo redirigido al login.',
        )


        # ==================================
        # 2. PROTECCION CSRF
        # ==================================

        seccion(2, 'PROTECCION CSRF')

        nombre_usuario = (
            f'prueba_http_usuario_{IDENTIFICADOR}'
        )

        respuesta = cliente.post(
            url_crear,
            datos_creacion(nombre_usuario),
        )

        verificar(
            respuesta.status_code == 403,
            'Creacion sin CSRF rechazada.',
        )

        verificar(
            not Usuario.objects.filter(
                username=nombre_usuario
            ).exists(),
            'No se creo usuario sin CSRF.',
        )


        # ==================================
        # 3. CREACION MEDIANTE HTTP
        # ==================================

        seccion(3, 'CREACION MEDIANTE HTTP')

        respuesta = enviar_formulario(
            cliente,
            url_crear,
            datos_creacion(nombre_usuario),
        )

        if respuesta.status_code != 302:

            mostrar_errores(respuesta)

        exigir(
            respuesta.status_code == 302,
            'Creacion HTTP exitosa.',
        )

        afectado = Usuario.objects.filter(
            username=nombre_usuario
        ).first()

        exigir(
            afectado is not None,
            'Usuario creado en PostgreSQL.',
        )

        verificar(
            afectado.check_password(PASSWORD),
            'Password inicial valido.',
        )

        verificar(
            afectado.debe_cambiar_password,
            'Cambio obligatorio habilitado.',
        )

        evento = ultimo_evento(
            afectado,
            EventoAuditoria.Accion.CREACION_USUARIO,
        )

        exigir(
            evento is not None,
            'Evento de creacion registrado.',
        )

        verificar(
            evento.usuario_id == administrador.pk,
            'Administrador responsable identificado.',
        )

        verificar(
            evento.detalles['usuario_id'] == afectado.pk,
            'Usuario afectado identificado.',
        )

        verificar(
            evento.metodo_http == 'POST',
            'Metodo HTTP registrado.',
        )

        verificar(
            evento.ruta == url_crear,
            'Ruta de creacion registrada.',
        )

        verificar(
            evento.direccion_ip == IP_PRUEBA,
            'Direccion IP registrada.',
        )


        # ==================================
        # RUTAS DEL USUARIO TEMPORAL
        # ==================================

        url_modificar = reverse(
            'admin:usuarios_usuario_change',
            args=[afectado.pk],
        )

        url_password = reverse(
            'admin:auth_user_password_change',
            args=[afectado.pk],
        )

        url_eliminar = reverse(
            'admin:usuarios_usuario_delete',
            args=[afectado.pk],
        )


        # ==================================
        # 4. MODIFICACION MEDIANTE HTTP
        # ==================================

        seccion(4, 'MODIFICACION MEDIANTE HTTP')

        respuesta = enviar_formulario(
            cliente,
            url_modificar,
            datos_modificacion(
                afectado,
                cargo='Profesional de Sistemas',
                unidad='Unidad de Tecnologia',
            ),
        )

        if respuesta.status_code != 302:

            mostrar_errores(respuesta)

        exigir(
            respuesta.status_code == 302,
            'Modificacion HTTP exitosa.',
        )

        afectado.refresh_from_db()

        verificar(
            afectado.cargo == 'Profesional de Sistemas',
            'Cargo actualizado.',
        )

        verificar(
            afectado.unidad == 'Unidad de Tecnologia',
            'Unidad actualizada.',
        )

        evento = ultimo_evento(
            afectado,
            EventoAuditoria.Accion.MODIFICACION_USUARIO,
        )

        exigir(
            evento is not None,
            'Modificacion auditada.',
        )

        verificar(
            evento.detalles['estado_anterior']['cargo']
            == 'Analista',
            'Cargo anterior registrado.',
        )

        verificar(
            evento.detalles['estado_nuevo']['cargo']
            == 'Profesional de Sistemas',
            'Cargo nuevo registrado.',
        )


        # ==================================
        # 5. CAMBIO DE ROL
        # ==================================

        seccion(5, 'CAMBIO DE ROL MEDIANTE HTTP')

        respuesta = enviar_formulario(
            cliente,
            url_modificar,
            datos_modificacion(
                afectado,
                rol=Usuario.Rol.ADMINISTRADOR,
            ),
        )

        exigir(
            respuesta.status_code == 302,
            'Cambio de rol HTTP exitoso.',
        )

        afectado.refresh_from_db()

        verificar(
            afectado.rol == Usuario.Rol.ADMINISTRADOR,
            'Rol nuevo almacenado.',
        )

        evento = ultimo_evento(
            afectado,
            EventoAuditoria.Accion.CAMBIO_ROL,
        )

        exigir(
            evento is not None,
            'Cambio de rol auditado.',
        )

        verificar(
            evento.detalles['estado_anterior']
            == {'rol': 'OPERADOR'},
            'Rol anterior correcto.',
        )

        verificar(
            evento.detalles['estado_nuevo']
            == {'rol': 'ADMINISTRADOR'},
            'Rol nuevo correcto.',
        )


        # ==================================
        # 6. DESACTIVACION Y ACTIVACION
        # ==================================

        seccion(6, 'DESACTIVACION Y ACTIVACION')

        for estado, accion in [
            (
                False,
                EventoAuditoria.Accion.DESACTIVACION_USUARIO,
            ),
            (
                True,
                EventoAuditoria.Accion.ACTIVACION_USUARIO,
            ),
        ]:

            respuesta = enviar_formulario(
                cliente,
                url_modificar,
                datos_modificacion(
                    afectado,
                    is_active=estado,
                ),
            )

            exigir(
                respuesta.status_code == 302,
                f'Operacion HTTP: {accion}.',
            )

            afectado.refresh_from_db()

            verificar(
                afectado.is_active == estado,
                'Estado actualizado correctamente.',
            )

            verificar(
                ultimo_evento(
                    afectado,
                    accion,
                ) is not None,
                f'Evento registrado: {accion}.',
            )


        # ==================================
        # 7. PREPARAR SESION ANTERIOR
        # ==================================

        seccion(7, 'SESION ANTERIOR DEL USUARIO')

        # Preparacion directa de un usuario temporal.
        # No modifica usuarios institucionales.

        Usuario.objects.filter(
            pk=afectado.pk
        ).update(
            debe_cambiar_password=False,
        )

        afectado.refresh_from_db()

        cliente_afectado = crear_cliente(
            afectado
        )

        url_panel = reverse(
            'panel:inicio'
        )

        verificar(
            cliente_afectado.get(
                url_panel
            ).status_code == 200,
            'Sesion anterior operativa.',
        )

        hash_anterior = afectado.password

        cantidad_antes = obtener_eventos(
            afectado,
            EventoAuditoria.Accion.RESTABLECIMIENTO_PASSWORD,
        ).count()


        # ==================================
        # 8. PASSWORD SIN CSRF
        # ==================================

        seccion(8, 'RESTABLECIMIENTO SIN CSRF')

        respuesta = cliente.post(
            url_password,
            datos_password(
                PASSWORD_NUEVO,
                PASSWORD_NUEVO,
            ),
        )

        verificar(
            respuesta.status_code == 403,
            'Restablecimiento sin CSRF rechazado.',
        )

        afectado.refresh_from_db()

        verificar(
            afectado.password == hash_anterior,
            'Password original conservado.',
        )


        # ==================================
        # 9. PASSWORD NO COINCIDENTE
        # ==================================

        seccion(9, 'PASSWORD NO COINCIDENTE')

        respuesta = enviar_formulario(
            cliente,
            url_password,
            datos_password(
                PASSWORD_NUEVO,
                PASSWORD_FALLIDO,
            ),
        )

        verificar(
            respuesta.status_code == 200,
            'Formulario invalido rechazado.',
        )

        afectado.refresh_from_db()

        verificar(
            afectado.password == hash_anterior,
            'Password original sin cambios.',
        )

        verificar(
            obtener_eventos(
                afectado,
                EventoAuditoria.Accion.RESTABLECIMIENTO_PASSWORD,
            ).count() == cantidad_antes,
            'No se genero evento exitoso incorrecto.',
        )


        # ==================================
        # 10. RESTABLECIMIENTO EXITOSO
        # ==================================

        seccion(10, 'RESTABLECIMIENTO EXITOSO')

        respuesta = enviar_formulario(
            cliente,
            url_password,
            datos_password(
                PASSWORD_NUEVO,
                PASSWORD_NUEVO,
            ),
        )

        if respuesta.status_code != 302:

            mostrar_errores(respuesta)

        exigir(
            respuesta.status_code == 302,
            'Restablecimiento HTTP exitoso.',
        )

        afectado.refresh_from_db()

        exigir(
            afectado.check_password(PASSWORD_NUEVO),
            'Password nuevo valido.',
        )

        verificar(
            not afectado.check_password(PASSWORD),
            'Password anterior invalidado.',
        )

        verificar(
            afectado.debe_cambiar_password,
            'Cambio obligatorio reactivado.',
        )

        verificar(
            obtener_eventos(
                afectado,
                EventoAuditoria.Accion.RESTABLECIMIENTO_PASSWORD,
            ).count() == cantidad_antes + 1,
            'Un evento de restablecimiento generado.',
        )

        evento = ultimo_evento(
            afectado,
            EventoAuditoria.Accion.RESTABLECIMIENTO_PASSWORD,
        )

        exigir(
            evento is not None,
            'Restablecimiento auditado.',
        )

        verificar(
            evento.usuario_id == administrador.pk,
            'Responsable del restablecimiento identificado.',
        )

        verificar(
            evento.detalles['estado_anterior']
            == {'debe_cambiar_password': False},
            'Estado de seguridad anterior registrado.',
        )

        verificar(
            evento.detalles['estado_nuevo']
            == {'debe_cambiar_password': True},
            'Estado de seguridad nuevo registrado.',
        )

        verificar(
            evento.ruta == url_password,
            'Ruta especifica de password registrada.',
        )


        # ==================================
        # 11. INVALIDACION DE SESION
        # ==================================

        seccion(11, 'INVALIDACION DE SESION ANTERIOR')

        respuesta = cliente_afectado.get(
            url_panel
        )

        verificar(
            respuesta.status_code == 302,
            'Sesion anterior rechazada.',
        )

        verificar(
            '_auth_user_id' not in cliente_afectado.session,
            'Autenticacion anterior eliminada.',
        )

        verificar(
            cliente.get(url_modificar).status_code == 200,
            'Sesion del administrador conservada.',
        )


        # ==================================
        # 12. ACCESOS NO AUTORIZADOS
        # ==================================

        seccion(12, 'ACCESOS NO AUTORIZADOS')

        token_delegado = obtener_csrf(
            cliente_delegado,
            reverse('admin:index'),
        ) if False else None

        # Obtener CSRF desde el formulario
        # administrativo de solo lectura.

        token_delegado = obtener_csrf(
            cliente_delegado,
            url_modificar,
        )

        verificar(
            cliente_delegado.get(
                url_password
            ).status_code == 403,
            'Delegado sin acceso al restablecimiento.',
        )

        respuesta = cliente_delegado.post(
            url_password,
            {
                **datos_password(
                    PASSWORD_FALLIDO,
                    PASSWORD_FALLIDO,
                ),
                'csrfmiddlewaretoken': token_delegado,
            },
        )

        verificar(
            respuesta.status_code == 403,
            'Restablecimiento por delegado rechazado.',
        )

        respuesta = cliente_delegado.post(
            url_modificar,
            {
                **datos_modificacion(
                    afectado,
                    cargo='Cambio no autorizado',
                ),
                'csrfmiddlewaretoken': token_delegado,
            },
        )

        verificar(
            respuesta.status_code == 403,
            'Modificacion por delegado rechazada.',
        )

        afectado.refresh_from_db()

        verificar(
            afectado.check_password(PASSWORD_NUEVO),
            'Password conservado.',
        )

        verificar(
            afectado.cargo == 'Profesional de Sistemas',
            'Cargo original conservado.',
        )


        # ==================================
        # 13. ELIMINACION POR URL DIRECTA
        # ==================================

        seccion(13, 'ELIMINACION POR URL DIRECTA')

        verificar(
            cliente.get(
                url_eliminar
            ).status_code == 403,
            'Formulario de eliminacion bloqueado.',
        )

        token = obtener_csrf(
            cliente,
            url_modificar,
        )

        respuesta = cliente.post(
            url_eliminar,
            {
                'post': 'yes',
                'csrfmiddlewaretoken': token,
            },
        )

        verificar(
            respuesta.status_code == 403,
            'Eliminacion HTTP rechazada.',
        )

        verificar(
            Usuario.objects.filter(
                pk=afectado.pk
            ).exists(),
            'Usuario conservado.',
        )


        # ==================================
        # 14. ROLLBACK DE MODIFICACION HTTP
        # ==================================

        seccion(14, 'ROLLBACK DE MODIFICACION HTTP')

        cargo_original = afectado.cargo

        cantidad_antes = obtener_eventos(
            afectado
        ).count()

        logs_antes = LogEntry.objects.count()

        token = obtener_csrf(
            cliente,
            url_modificar,
        )

        revertido = False

        try:

            with patch(
                'auditoria.servicios.EventoAuditoria.objects.create',
                side_effect=DatabaseError(
                    'Fallo simulado HTTP'
                ),
            ):

                cliente.post(
                    url_modificar,
                    {
                        **datos_modificacion(
                            afectado,
                            cargo='Cambio temporal fallido',
                        ),
                        'csrfmiddlewaretoken': token,
                    },
                )

        except ErrorAuditoriaObligatoria:

            revertido = True

        afectado.refresh_from_db()

        verificar(
            revertido,
            'Fallo obligatorio HTTP detectado.',
        )

        verificar(
            afectado.cargo == cargo_original,
            'Modificacion HTTP revertida.',
        )

        verificar(
            obtener_eventos(afectado).count()
            == cantidad_antes,
            'Sin eventos parciales.',
        )

        verificar(
            LogEntry.objects.count() == logs_antes,
            'Sin registros administrativos parciales.',
        )


        # ==================================
        # 15. ROLLBACK DE PASSWORD HTTP
        # ==================================

        seccion(15, 'ROLLBACK DE PASSWORD HTTP')

        hash_actual = afectado.password

        estado_actual = afectado.debe_cambiar_password

        cantidad_antes = obtener_eventos(
            afectado
        ).count()

        logs_antes = LogEntry.objects.count()

        token = obtener_csrf(
            cliente,
            url_password,
        )

        revertido = False

        try:

            with patch(
                'auditoria.servicios.EventoAuditoria.objects.create',
                side_effect=DatabaseError(
                    'Fallo simulado password HTTP'
                ),
            ):

                cliente.post(
                    url_password,
                    {
                        **datos_password(
                            PASSWORD_FALLIDO,
                            PASSWORD_FALLIDO,
                        ),
                        'csrfmiddlewaretoken': token,
                    },
                )

        except ErrorAuditoriaObligatoria:

            revertido = True

        afectado.refresh_from_db()

        verificar(
            revertido,
            'Fallo de auditoria de password detectado.',
        )

        verificar(
            afectado.password == hash_actual,
            'Hash anterior restaurado.',
        )

        verificar(
            afectado.check_password(PASSWORD_NUEVO),
            'Password valido conservado.',
        )

        verificar(
            not afectado.check_password(PASSWORD_FALLIDO),
            'Password fallido no aplicado.',
        )

        verificar(
            afectado.debe_cambiar_password == estado_actual,
            'Estado de seguridad restaurado.',
        )

        verificar(
            obtener_eventos(afectado).count()
            == cantidad_antes,
            'Sin eventos de password parciales.',
        )

        verificar(
            LogEntry.objects.count() == logs_antes,
            'Log administrativo revertido.',
        )


        # ==================================
        # 16. INFORMACION SENSIBLE
        # ==================================

        seccion(16, 'INFORMACION SENSIBLE')

        registros = list(
            obtener_eventos(
                afectado
            ).values(
                'descripcion',
                'detalles',
                'ruta',
                'recurso',
                'nombre_usuario',
                'agente_usuario',
            )
        )

        contenido = json.dumps(
            registros,
            ensure_ascii=False,
        )

        secretos = [
            PASSWORD,
            PASSWORD_NUEVO,
            PASSWORD_FALLIDO,
            hash_anterior,
            hash_actual,
        ]

        for numero, secreto in enumerate(
            secretos,
            1,
        ):

            verificar(
                secreto not in contenido,
                f'Dato sensible {numero} excluido.',
            )

        for campo in [
            'password',
            'password1',
            'password2',
            'csrfmiddlewaretoken',
        ]:

            verificar(
                f'"{campo}"' not in contenido,
                f'Campo sensible {campo} excluido.',
            )


        # ==================================
        # 17. RECUPERACION DEL SERVICIO
        # ==================================

        seccion(17, 'RECUPERACION DEL SERVICIO')

        respuesta = enviar_formulario(
            cliente,
            url_modificar,
            datos_modificacion(
                afectado,
                cargo='Cargo de Recuperacion HTTP',
            ),
        )

        exigir(
            respuesta.status_code == 302,
            'Servicio HTTP recuperado.',
        )

        afectado.refresh_from_db()

        verificar(
            afectado.cargo == 'Cargo de Recuperacion HTTP',
            'Modificacion posterior exitosa.',
        )

        evento = ultimo_evento(
            afectado,
            EventoAuditoria.Accion.MODIFICACION_USUARIO,
        )

        verificar(
            evento is not None
            and evento.detalles['estado_nuevo'].get('cargo')
            == 'Cargo de Recuperacion HTTP',
            'Auditoria posterior operativa.',
        )

        print(
            '\nEventos administrativos temporales:',
            obtener_eventos(afectado).count(),
        )


    finally:

        # Revertir usuarios, sesiones, eventos
        # y registros administrativos temporales.

        transaction.set_rollback(True)


# ==========================================
# 18. CONSERVACION DE REGISTROS
# ==========================================

seccion(18, 'CONSERVACION DE REGISTROS')

for modelo in MODELOS_CONTROLADOS:

    etiqueta = modelo._meta.label

    verificar(
        modelo.objects.count()
        == cantidades_originales[etiqueta],
        f'{etiqueta}: registros originales conservados.',
    )

verificar(
    not Usuario.objects.filter(
        username__endswith=IDENTIFICADOR
    ).exists(),
    'Usuarios temporales revertidos.',
)


# ==========================================
# RESULTADO FINAL
# ==========================================

print('\n' + '=' * 65)

print('RESULTADO FINAL DE AUDITORIA HTTP')

print('=' * 65)

print(f'PRUEBAS SUPERADAS: {superadas}')

print(f'PRUEBAS FALLIDAS: {len(fallidas)}')

print(
    f'TOTAL DE PRUEBAS: '
    f'{superadas + len(fallidas)}'
)

if fallidas:

    print('\nRESULTADO: REQUIERE REVISION')

    for numero, mensaje in enumerate(
        fallidas,
        1,
    ):

        print(f'{numero}. {mensaje}')

    raise SystemExit(1)

else:

    print('\nRESULTADO: SATISFACTORIO')

    print('Registros temporales revertidos.')

print('=' * 65)
