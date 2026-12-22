
import json

from uuid import uuid4
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.contrib.admin.models import LogEntry
from django.contrib.sessions.models import Session
from django.db import transaction, DatabaseError
from django.test import Client, override_settings
from django.urls import reverse

from dashboards.models import (
    Dashboard,
    PermisoDashboard,
)

from dashboards.permisos import (
    puede_visualizar_dashboard,
    puede_exportar_dashboard,
)

from auditoria.models import EventoAuditoria


# ==========================================
# CONFIGURACION GENERAL
# ==========================================

Usuario = get_user_model()
Accion = EventoAuditoria.Accion

IDENTIFICADOR = uuid4().hex[:12]
PASSWORD = uuid4().hex + '!Aa9'
IP_PRUEBA = '192.0.2.251'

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
        raise_request_exception=False,
        REMOTE_ADDR=IP_PRUEBA,
        HTTP_USER_AGENT='Prueba HTTP Permisos BI',
    )

    cliente.force_login(
        usuario,
        backend='django.contrib.auth.backends.ModelBackend',
    )

    return cliente


def obtener_csrf(cliente, url):

    respuesta = cliente.get(url)

    if respuesta.status_code != 200:

        raise RuntimeError(
            f'HTTP {respuesta.status_code} en {url}'
        )

    cookie = cliente.cookies.get(
        settings.CSRF_COOKIE_NAME
    )

    if cookie is None:
        raise RuntimeError('Cookie CSRF no encontrada.')

    return cookie.value


def enviar(cliente, url, datos):

    token = obtener_csrf(cliente, url)

    return cliente.post(
        url,
        {
            **datos,
            'csrfmiddlewaretoken': token,
        },
    )


def datos_permiso(
    usuario,
    dashboard,
    visualizar=True,
    exportar=False,
    activo=True,
):

    datos = {
        'usuario': usuario.pk,
        'dashboard': dashboard.pk,
        '_save': 'Guardar',
    }

    if visualizar:
        datos['puede_visualizar'] = 'on'

    if exportar:
        datos['puede_exportar'] = 'on'

    if activo:
        datos['activo'] = 'on'

    return datos


def datos_actuales(permiso, **cambios):

    datos = datos_permiso(
        permiso.usuario,
        permiso.dashboard,
        permiso.puede_visualizar,
        permiso.puede_exportar,
        permiso.activo,
    )

    for campo, valor in cambios.items():

        if valor is False or valor is None:
            datos.pop(campo, None)

        elif valor is True:
            datos[campo] = 'on'

        else:
            datos[campo] = valor

    return datos


def eventos(permiso, accion=None):

    consulta = EventoAuditoria.objects.filter(
        modulo='dashboards',
        detalles__permiso_id=permiso.pk,
    )

    if accion is not None:
        consulta = consulta.filter(accion=accion)

    return consulta


def ultimo_evento(permiso, accion):

    return eventos(
        permiso,
        accion,
    ).order_by('-pk').first()


def estado(permiso):

    return PermisoDashboard.objects.filter(
        pk=permiso.pk
    ).values().get()


def comprobar_cambio(
    permiso,
    accion,
    campo,
    anterior,
    nuevo,
):

    evento = ultimo_evento(
        permiso,
        accion,
    )

    exigir(
        evento is not None,
        f'Evento {accion} registrado.',
    )

    verificar(
        evento.detalles.get(
            'estado_anterior', {}
        ).get(campo) == anterior,
        f'Valor anterior de {campo} correcto.',
    )

    verificar(
        evento.detalles.get(
            'estado_nuevo', {}
        ).get(campo) == nuevo,
        f'Valor nuevo de {campo} correcto.',
    )


def comprobar_acceso(
    usuario,
    dashboard,
    visualizar,
    exportar,
):

    verificar(
        puede_visualizar_dashboard(
            usuario,
            dashboard,
        ) == visualizar,
        f'Visualizacion autorizada: {visualizar}.',
    )

    verificar(
        puede_exportar_dashboard(
            usuario,
            dashboard,
        ) == exportar,
        f'Exportacion autorizada: {exportar}.',
    )


# ==========================================
# VALIDACIONES PREVIAS
# ==========================================

if not settings.DEBUG:

    raise RuntimeError(
        'Ejecutar solamente en el entorno local.'
    )


MODELOS_CONTROLADOS = [
    Usuario,
    Dashboard,
    PermisoDashboard,
    EventoAuditoria,
    Session,
    LogEntry,
]

cantidades_originales = {
    modelo._meta.label: modelo.objects.count()
    for modelo in MODELOS_CONTROLADOS
}

usuarios_originales = list(
    Usuario.objects.order_by('pk').values()
)

dashboards_originales = list(
    Dashboard.objects.order_by('pk').values()
)

permisos_originales = list(
    PermisoDashboard.objects.order_by('pk').values()
)

auditoria_original = list(
    EventoAuditoria.objects.order_by('pk').values()
)


print('\n' + '=' * 65)
print('PRUEBAS HTTP DE AUDITORIA DE PERMISOS')
print('PLATAFORMA BI INSTITUCIONAL')
print('=' * 65)


# ==========================================
# ENTORNO TEMPORAL
# ==========================================

with override_settings(
    ALLOWED_HOSTS=list(settings.ALLOWED_HOSTS) + [
        'testserver'
    ],
):

    with transaction.atomic():

        try:

            # ==============================
            # USUARIOS TEMPORALES
            # ==============================

            administrador = Usuario.objects.create_superuser(
                username=f'http_perm_admin_{IDENTIFICADOR}',
                email='',
                password=PASSWORD,
                rol=Usuario.Rol.ADMINISTRADOR,
                debe_cambiar_password=False,
            )

            operador = Usuario.objects.create_user(
                username=f'http_perm_operador_{IDENTIFICADOR}',
                password=PASSWORD,
                rol=Usuario.Rol.OPERADOR,
                debe_cambiar_password=False,
            )

            operador_b = Usuario.objects.create_user(
                username=f'http_perm_operador_b_{IDENTIFICADOR}',
                password=PASSWORD,
                rol=Usuario.Rol.OPERADOR,
                debe_cambiar_password=False,
            )

            delegado = Usuario.objects.create_user(
                username=f'http_perm_delegado_{IDENTIFICADOR}',
                password=PASSWORD,
                rol=Usuario.Rol.ADMINISTRADOR,
                is_staff=True,
                debe_cambiar_password=False,
            )

            delegado.user_permissions.set(
                Permission.objects.filter(
                    content_type__app_label='dashboards',
                    content_type__model='permisodashboard',
                )
            )


            # ==============================
            # DASHBOARDS TEMPORALES
            # ==============================

            dashboard = Dashboard.objects.create(
                codigo=f'http-perm-a-{IDENTIFICADOR}',
                nombre=f'Dashboard A {IDENTIFICADOR}',
                categoria='Pruebas HTTP',
                orden=100,
                activo=True,
            )

            dashboard_b = Dashboard.objects.create(
                codigo=f'http-perm-b-{IDENTIFICADOR}',
                nombre=f'Dashboard B {IDENTIFICADOR}',
                categoria='Pruebas HTTP',
                orden=200,
                activo=True,
            )

            cliente = crear_cliente(administrador)

            cliente_delegado = crear_cliente(delegado)

            url_crear = reverse(
                'admin:dashboards_permisodashboard_add'
            )

            url_listado = reverse(
                'admin:dashboards_permisodashboard_changelist'
            )


            # ==================================
            # 1. AUTORIZACION ADMINISTRATIVA
            # ==================================

            seccion(1, 'AUTORIZACION ADMINISTRATIVA')

            verificar(
                cliente.get(url_crear).status_code == 200,
                'Superusuario puede crear permisos.',
            )

            verificar(
                cliente.get(url_listado).status_code == 200,
                'Listado administrativo accesible.',
            )

            verificar(
                cliente_delegado.get(
                    url_crear
                ).status_code == 403,
                'Delegado no puede crear permisos.',
            )

            verificar(
                Client().get(
                    url_crear
                ).status_code == 302,
                'Usuario anonimo redirigido.',
            )

            comprobar_acceso(
                operador,
                dashboard,
                False,
                False,
            )


            # ==================================
            # 2. PROTECCION CSRF
            # ==================================

            seccion(2, 'PROTECCION CSRF')

            respuesta = cliente.post(
                url_crear,
                datos_permiso(
                    operador,
                    dashboard,
                ),
            )

            verificar(
                respuesta.status_code == 403,
                'Asignacion sin CSRF rechazada.',
            )

            verificar(
                not PermisoDashboard.objects.filter(
                    usuario=operador,
                    dashboard=dashboard,
                ).exists(),
                'No se creo permiso sin CSRF.',
            )


            # ==================================
            # 3. ASIGNACION INICIAL
            # ==================================

            seccion(3, 'ASIGNACION MEDIANTE HTTP')

            respuesta = enviar(
                cliente,
                url_crear,
                datos_permiso(
                    operador,
                    dashboard,
                ),
            )

            exigir(
                respuesta.status_code == 302,
                'Asignacion HTTP exitosa.',
            )

            permiso = PermisoDashboard.objects.get(
                usuario=operador,
                dashboard=dashboard,
            )

            verificar(
                permiso.asignado_por_id
                == administrador.pk,
                'Administrador asignador identificado.',
            )

            evento = ultimo_evento(
                permiso,
                Accion.ASIGNACION_PERMISO,
            )

            exigir(
                evento is not None,
                'Asignacion inicial auditada.',
            )

            verificar(
                evento.usuario_id == administrador.pk,
                'Responsable registrado.',
            )

            verificar(
                evento.detalles['usuario_id']
                == operador.pk,
                'Usuario afectado registrado.',
            )

            verificar(
                evento.detalles['dashboard_id']
                == dashboard.pk,
                'Dashboard afectado registrado.',
            )

            verificar(
                evento.direccion_ip == IP_PRUEBA,
                'Direccion IP registrada.',
            )

            verificar(
                evento.metodo_http == 'POST',
                'Metodo HTTP registrado.',
            )

            verificar(
                evento.ruta == url_crear,
                'Ruta administrativa registrada.',
            )

            comprobar_acceso(
                operador,
                dashboard,
                True,
                False,
            )

            url_modificar = reverse(
                'admin:dashboards_permisodashboard_change',
                args=[permiso.pk],
            )

            url_eliminar = reverse(
                'admin:dashboards_permisodashboard_delete',
                args=[permiso.pk],
            )


            # ==================================
            # 4. AUTORIZAR EXPORTACION
            # ==================================

            seccion(4, 'AUTORIZACION DE EXPORTACION')

            respuesta = enviar(
                cliente,
                url_modificar,
                datos_actuales(
                    permiso,
                    puede_exportar=True,
                ),
            )

            exigir(
                respuesta.status_code == 302,
                'Autorizacion HTTP exitosa.',
            )

            permiso.refresh_from_db()

            comprobar_cambio(
                permiso,
                Accion.CAMBIO_PERMISOS,
                'puede_exportar',
                False,
                True,
            )

            comprobar_acceso(
                operador,
                dashboard,
                True,
                True,
            )


            # ==================================
            # 5. RETIRAR EXPORTACION
            # ==================================

            seccion(5, 'RETIRO DE EXPORTACION')

            respuesta = enviar(
                cliente,
                url_modificar,
                datos_actuales(
                    permiso,
                    puede_exportar=False,
                ),
            )

            exigir(
                respuesta.status_code == 302,
                'Retiro HTTP exitoso.',
            )

            permiso.refresh_from_db()

            comprobar_cambio(
                permiso,
                Accion.CAMBIO_PERMISOS,
                'puede_exportar',
                True,
                False,
            )

            comprobar_acceso(
                operador,
                dashboard,
                True,
                False,
            )


            # ==================================
            # 6. REVOCACION
            # ==================================

            seccion(6, 'REVOCACION MEDIANTE HTTP')

            respuesta = enviar(
                cliente,
                url_modificar,
                datos_actuales(
                    permiso,
                    activo=False,
                ),
            )

            exigir(
                respuesta.status_code == 302,
                'Revocacion HTTP exitosa.',
            )

            permiso.refresh_from_db()

            comprobar_cambio(
                permiso,
                Accion.REVOCACION_PERMISO,
                'activo',
                True,
                False,
            )

            comprobar_acceso(
                operador,
                dashboard,
                False,
                False,
            )

            verificar(
                PermisoDashboard.objects.filter(
                    pk=permiso.pk
                ).exists(),
                'Registro historico conservado.',
            )


            # ==================================
            # 7. REACTIVACION
            # ==================================

            seccion(7, 'REACTIVACION MEDIANTE HTTP')

            respuesta = enviar(
                cliente,
                url_modificar,
                datos_actuales(
                    permiso,
                    activo=True,
                ),
            )

            exigir(
                respuesta.status_code == 302,
                'Reactivacion HTTP exitosa.',
            )

            permiso.refresh_from_db()

            comprobar_cambio(
                permiso,
                Accion.ASIGNACION_PERMISO,
                'activo',
                False,
                True,
            )

            comprobar_acceso(
                operador,
                dashboard,
                True,
                False,
            )


            # ==================================
            # 8. RETIRO DE VISUALIZACION
            # ==================================

            seccion(8, 'RETIRO DE VISUALIZACION')

            respuesta = enviar(
                cliente,
                url_modificar,
                datos_actuales(
                    permiso,
                    puede_visualizar=False,
                ),
            )

            exigir(
                respuesta.status_code == 302,
                'Retiro de visualizacion exitoso.',
            )

            permiso.refresh_from_db()

            comprobar_cambio(
                permiso,
                Accion.REVOCACION_PERMISO,
                'puede_visualizar',
                True,
                False,
            )

            comprobar_acceso(
                operador,
                dashboard,
                False,
                False,
            )

            respuesta = enviar(
                cliente,
                url_modificar,
                datos_actuales(
                    permiso,
                    puede_visualizar=True,
                ),
            )

            exigir(
                respuesta.status_code == 302,
                'Visualizacion restablecida.',
            )

            permiso.refresh_from_db()

            comprobar_cambio(
                permiso,
                Accion.ASIGNACION_PERMISO,
                'puede_visualizar',
                False,
                True,
            )


            # ==================================
            # 9. MANIPULACION DE ASOCIACIONES
            # ==================================

            seccion(9, 'PROTECCION DE ASOCIACIONES')

            original = estado(permiso)

            cantidad_antes = eventos(permiso).count()

            respuesta = enviar(
                cliente,
                url_modificar,
                datos_actuales(
                    permiso,
                    usuario=operador_b.pk,
                    dashboard=dashboard_b.pk,
                ),
            )

            verificar(
                respuesta.status_code in (200, 302, 403),
                'Solicitud procesada sin error interno.',
            )

            permiso.refresh_from_db()

            verificar(
                permiso.usuario_id == operador.pk,
                'Usuario original protegido.',
            )

            verificar(
                permiso.dashboard_id == dashboard.pk,
                'Dashboard original protegido.',
            )

            verificar(
                estado(permiso) == original,
                'Registro completo conservado.',
            )

            verificar(
                eventos(permiso).count() == cantidad_antes,
                'Sin eventos por manipulacion ignorada.',
            )


            # ==================================
            # 10. EXPORTACION SIN VISUALIZACION
            # ==================================

            seccion(10, 'CONFIGURACION INCOMPATIBLE')

            original = estado(permiso)

            cantidad_antes = eventos(permiso).count()

            respuesta = enviar(
                cliente,
                url_modificar,
                datos_actuales(
                    permiso,
                    puede_visualizar=False,
                    puede_exportar=True,
                ),
            )

            verificar(
                respuesta.status_code in (200, 403),
                'Configuracion incompatible rechazada.',
            )

            if respuesta.status_code == 200:

                verificar(
                    bool(
                        respuesta.context_data[
                            'adminform'
                        ].form.errors
                    ),
                    'Formulario presenta errores.',
                )

            verificar(
                estado(permiso) == original,
                'Configuracion original conservada.',
            )

            verificar(
                eventos(permiso).count() == cantidad_antes,
                'Sin auditoria exitosa de operacion invalida.',
            )


            # ==================================
            # 11. PERMISO DUPLICADO
            # ==================================

            seccion(11, 'PROTECCION CONTRA DUPLICADOS')

            cantidad_permisos = (
                PermisoDashboard.objects.count()
            )

            cantidad_eventos = (
                EventoAuditoria.objects.count()
            )

            respuesta = enviar(
                cliente,
                url_crear,
                datos_permiso(
                    operador,
                    dashboard,
                ),
            )

            verificar(
                respuesta.status_code == 200,
                'Formulario duplicado rechazado.',
            )

            if respuesta.status_code == 200:

                verificar(
                    bool(
                        respuesta.context_data[
                            'adminform'
                        ].form.errors
                    ),
                    'Error de duplicidad en formulario.',
                )

            verificar(
                PermisoDashboard.objects.count()
                == cantidad_permisos,
                'No se creo permiso duplicado.',
            )

            verificar(
                EventoAuditoria.objects.count()
                == cantidad_eventos,
                'Sin auditoria exitosa de duplicado.',
            )


            # ==================================
            # 12. GUARDADO SIN CAMBIOS
            # ==================================

            seccion(12, 'GUARDADO SIN CAMBIOS')

            original = estado(permiso)

            cantidad_antes = eventos(permiso).count()

            respuesta = enviar(
                cliente,
                url_modificar,
                datos_actuales(permiso),
            )

            verificar(
                respuesta.status_code == 302,
                'Formulario sin cambios procesado.',
            )

            verificar(
                estado(permiso) == original,
                'Registro y fechas conservados.',
            )

            verificar(
                eventos(permiso).count() == cantidad_antes,
                'Sin eventos adicionales.',
            )


            # ==================================
            # 13. ADMINISTRADOR DELEGADO
            # ==================================

            seccion(13, 'ADMINISTRADOR DELEGADO')

            token = obtener_csrf(
                cliente_delegado,
                url_listado,
            )

            respuesta = cliente_delegado.post(
                url_crear,
                {
                    **datos_permiso(
                        operador_b,
                        dashboard,
                    ),
                    'csrfmiddlewaretoken': token,
                },
            )

            verificar(
                respuesta.status_code == 403,
                'Asignacion por delegado bloqueada.',
            )

            verificar(
                not PermisoDashboard.objects.filter(
                    usuario=operador_b,
                    dashboard=dashboard,
                ).exists(),
                'Sin asignacion no autorizada.',
            )

            original = estado(permiso)

            respuesta = cliente_delegado.post(
                url_modificar,
                {
                    **datos_actuales(
                        permiso,
                        puede_exportar=True,
                    ),
                    'csrfmiddlewaretoken': token,
                },
            )

            verificar(
                respuesta.status_code == 403,
                'Modificacion por delegado bloqueada.',
            )

            verificar(
                estado(permiso) == original,
                'Permiso protegido ante delegado.',
            )


            # ==================================
            # 14. MODIFICACION SIN CSRF
            # ==================================

            seccion(14, 'MODIFICACION SIN CSRF')

            original = estado(permiso)

            respuesta = cliente.post(
                url_modificar,
                datos_actuales(
                    permiso,
                    activo=False,
                ),
            )

            verificar(
                respuesta.status_code == 403,
                'Revocacion sin CSRF bloqueada.',
            )

            verificar(
                estado(permiso) == original,
                'Permiso original conservado.',
            )


            # ==================================
            # 15. ELIMINACION FISICA
            # ==================================

            seccion(15, 'ELIMINACION FISICA')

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
                'Eliminacion directa rechazada.',
            )

            verificar(
                PermisoDashboard.objects.filter(
                    pk=permiso.pk
                ).exists(),
                'Permiso historico conservado.',
            )


            # ==================================
            # 16. ELIMINACION MASIVA
            # ==================================

            seccion(16, 'ELIMINACION MASIVA')

            respuesta = cliente.get(url_listado)

            exigir(
                respuesta.status_code == 200,
                'Listado accesible.',
            )

            formulario_acciones = (
                respuesta.context_data.get('action_form')
            )

            if formulario_acciones is None:

                verificar(
                    True,
                    'No existen acciones masivas disponibles.',
                )

            else:

                acciones = [
                    valor
                    for valor, etiqueta in
                    formulario_acciones.fields[
                        'action'
                    ].choices
                ]

                verificar(
                    'delete_selected' not in acciones,
                    'Accion de eliminacion no disponible.',
                )

            token = obtener_csrf(
                cliente,
                url_listado,
            )

            respuesta = cliente.post(
                url_listado,
                {
                    'action': 'delete_selected',
                    '_selected_action': str(permiso.pk),
                    'index': '0',
                    'select_across': '0',
                    'post': 'yes',
                    'csrfmiddlewaretoken': token,
                },
            )

            verificar(
                respuesta.status_code in (200, 302, 403),
                'Solicitud masiva procesada sin error interno.',
            )

            verificar(
                PermisoDashboard.objects.filter(
                    pk=permiso.pk
                ).exists(),
                'Eliminacion masiva impedida.',
            )


            # ==================================
            # 17. ROLLBACK DE MODIFICACION
            # ==================================

            seccion(17, 'ROLLBACK DE MODIFICACION')

            original = estado(permiso)

            cantidad_antes = eventos(permiso).count()

            logs_antes = LogEntry.objects.count()

            token = obtener_csrf(
                cliente,
                url_modificar,
            )

            with patch(
                'auditoria.servicios.EventoAuditoria.objects.create',
                side_effect=DatabaseError(
                    'Fallo simulado de modificacion HTTP'
                ),
            ):

                respuesta = cliente.post(
                    url_modificar,
                    {
                        **datos_actuales(
                            permiso,
                            puede_exportar=True,
                        ),
                        'csrfmiddlewaretoken': token,
                    },
                )

            verificar(
                respuesta.status_code == 500,
                'Fallo obligatorio detectado por HTTP.',
            )

            verificar(
                estado(permiso) == original,
                'Modificacion revertida.',
            )

            verificar(
                eventos(permiso).count() == cantidad_antes,
                'Sin auditoria parcial.',
            )

            verificar(
                LogEntry.objects.count() == logs_antes,
                'Logs administrativos conservados.',
            )

            comprobar_acceso(
                operador,
                dashboard,
                True,
                False,
            )


            # ==================================
            # 18. ROLLBACK DE REVOCACION
            # ==================================

            seccion(18, 'ROLLBACK DE REVOCACION')

            token = obtener_csrf(
                cliente,
                url_modificar,
            )

            with patch(
                'auditoria.servicios.EventoAuditoria.objects.create',
                side_effect=DatabaseError(
                    'Fallo simulado de revocacion HTTP'
                ),
            ):

                respuesta = cliente.post(
                    url_modificar,
                    {
                        **datos_actuales(
                            permiso,
                            activo=False,
                        ),
                        'csrfmiddlewaretoken': token,
                    },
                )

            verificar(
                respuesta.status_code == 500,
                'Fallo de revocacion detectado.',
            )

            verificar(
                estado(permiso) == original,
                'Revocacion revertida.',
            )

            verificar(
                eventos(permiso).count() == cantidad_antes,
                'Sin auditoria parcial de revocacion.',
            )

            verificar(
                LogEntry.objects.count() == logs_antes,
                'Sin logs administrativos parciales.',
            )

            comprobar_acceso(
                operador,
                dashboard,
                True,
                False,
            )


            # ==================================
            # 19. ROLLBACK DE ASIGNACION
            # ==================================

            seccion(19, 'ROLLBACK DE ASIGNACION')

            cantidad_permisos = (
                PermisoDashboard.objects.count()
            )

            cantidad_eventos = (
                EventoAuditoria.objects.count()
            )

            logs_antes = LogEntry.objects.count()

            token = obtener_csrf(
                cliente,
                url_crear,
            )

            with patch(
                'auditoria.servicios.EventoAuditoria.objects.create',
                side_effect=DatabaseError(
                    'Fallo simulado de asignacion HTTP'
                ),
            ):

                respuesta = cliente.post(
                    url_crear,
                    {
                        **datos_permiso(
                            operador_b,
                            dashboard_b,
                        ),
                        'csrfmiddlewaretoken': token,
                    },
                )

            verificar(
                respuesta.status_code == 500,
                'Fallo de asignacion detectado.',
            )

            verificar(
                not PermisoDashboard.objects.filter(
                    usuario=operador_b,
                    dashboard=dashboard_b,
                ).exists(),
                'Asignacion fallida revertida.',
            )

            verificar(
                PermisoDashboard.objects.count()
                == cantidad_permisos,
                'Cantidad de permisos conservada.',
            )

            verificar(
                EventoAuditoria.objects.count()
                == cantidad_eventos,
                'Cantidad de eventos conservada.',
            )

            verificar(
                LogEntry.objects.count() == logs_antes,
                'Logs administrativos conservados.',
            )


            # ==================================
            # 20. RECUPERACION DEL SERVICIO
            # ==================================

            seccion(20, 'RECUPERACION DEL SERVICIO')

            permiso.refresh_from_db()

            respuesta = enviar(
                cliente,
                url_modificar,
                datos_actuales(
                    permiso,
                    puede_exportar=True,
                ),
            )

            exigir(
                respuesta.status_code == 302,
                'Servicio administrativo recuperado.',
            )

            permiso.refresh_from_db()

            comprobar_cambio(
                permiso,
                Accion.CAMBIO_PERMISOS,
                'puede_exportar',
                False,
                True,
            )

            comprobar_acceso(
                operador,
                dashboard,
                True,
                True,
            )


            # ==================================
            # 21. INFORMACION SENSIBLE
            # ==================================

            seccion(21, 'INFORMACION SENSIBLE')

            contenido = json.dumps(
                list(
                    eventos(permiso).values(
                        'detalles',
                        'descripcion',
                        'ruta',
                    )
                ),
                ensure_ascii=False,
            )

            verificar(
                PASSWORD not in contenido,
                'Password excluido.',
            )

            verificar(
                administrador.password not in contenido,
                'Hash de password excluido.',
            )

            verificar(
                operador.password not in contenido,
                'Hash del operador excluido.',
            )

            verificar(
                '"password"' not in contenido,
                'Campo password excluido.',
            )

            verificar(
                '"csrfmiddlewaretoken"' not in contenido,
                'Campo CSRF excluido.',
            )

            verificar(
                '"token"' not in contenido,
                'Campo token excluido.',
            )

            print(
                '\nEventos administrativos temporales:',
                eventos(permiso).count(),
            )


        finally:

            # Revertir todos los registros temporales.

            transaction.set_rollback(True)


# ==========================================
# 22. CONSERVACION DE REGISTROS
# ==========================================

seccion(22, 'CONSERVACION DE REGISTROS')

for modelo in MODELOS_CONTROLADOS:

    etiqueta = modelo._meta.label

    verificar(
        modelo.objects.count()
        == cantidades_originales[etiqueta],
        f'{etiqueta}: registros originales conservados.',
    )

verificar(
    list(
        Usuario.objects.order_by('pk').values()
    ) == usuarios_originales,
    'Usuarios institucionales intactos.',
)

verificar(
    list(
        Dashboard.objects.order_by('pk').values()
    ) == dashboards_originales,
    'Dashboards institucionales intactos.',
)

verificar(
    list(
        PermisoDashboard.objects.order_by('pk').values()
    ) == permisos_originales,
    'Permisos institucionales intactos.',
)

verificar(
    list(
        EventoAuditoria.objects.order_by('pk').values()
    ) == auditoria_original,
    'Eventos originales de auditoria intactos.',
)

verificar(
    not Usuario.objects.filter(
        username__endswith=IDENTIFICADOR
    ).exists(),
    'Usuarios temporales revertidos.',
)

verificar(
    not Dashboard.objects.filter(
        codigo__endswith=IDENTIFICADOR
    ).exists(),
    'Dashboards temporales revertidos.',
)


# ==========================================
# RESULTADO FINAL
# ==========================================

print('\n' + '=' * 65)

print('RESULTADO FINAL DE AUDITORIA HTTP DE PERMISOS')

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
