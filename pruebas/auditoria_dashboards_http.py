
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

from dashboards.models import Dashboard, PermisoDashboard
from auditoria.models import EventoAuditoria
from auditoria.servicios import ErrorAuditoriaObligatoria


# ==========================================
# CONFIGURACION GENERAL
# ==========================================

Usuario = get_user_model()
Accion = EventoAuditoria.Accion

IDENTIFICADOR = uuid4().hex[:12]
PASSWORD = uuid4().hex + '!Aa9'
IP_PRUEBA = '192.0.2.240'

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
        HTTP_USER_AGENT='Prueba HTTP Dashboards BI',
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


def eventos(dashboard, accion=None):

    consulta = EventoAuditoria.objects.filter(
        modulo='dashboards',
        detalles__dashboard_id=dashboard.pk,
    )

    if accion is not None:
        consulta = consulta.filter(accion=accion)

    return consulta


def ultimo_evento(dashboard, accion):

    return eventos(
        dashboard,
        accion,
    ).order_by('-pk').first()


def estado(dashboard):

    return Dashboard.objects.filter(
        pk=dashboard.pk
    ).values().get()


def datos_dashboard(dashboard, **cambios):

    datos = {
        'codigo': dashboard.codigo,
        'nombre': dashboard.nombre,
        'descripcion': dashboard.descripcion,
        'categoria': dashboard.categoria,
        'orden': dashboard.orden,
        'icono': dashboard.icono,
        '_save': 'Guardar',
    }

    if dashboard.activo:
        datos['activo'] = 'on'

    for campo, valor in cambios.items():

        if valor is False or valor is None:
            datos.pop(campo, None)

        elif valor is True:
            datos[campo] = 'on'

        else:
            datos[campo] = valor

    return datos


def comprobar_evento(
    dashboard,
    accion,
    campo,
    anterior,
    nuevo,
):

    evento = ultimo_evento(dashboard, accion)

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


# ==========================================
# EDICION RAPIDA
# ==========================================

def datos_edicion_rapida(cliente, url, cambios):

    respuesta = cliente.get(url)

    exigir(
        respuesta.status_code == 200,
        'Listado administrativo accesible.',
    )

    changelist = respuesta.context_data['cl']
    formset = changelist.formset

    if formset is None:
        raise RuntimeError(
            'No se encontro el formulario de edicion rapida.'
        )

    prefijo = formset.prefix

    datos = {
        f'{prefijo}-TOTAL_FORMS': str(
            formset.total_form_count()
        ),
        f'{prefijo}-INITIAL_FORMS': str(
            formset.initial_form_count()
        ),
        f'{prefijo}-MIN_NUM_FORMS': str(
            formset.min_num
        ),
        f'{prefijo}-MAX_NUM_FORMS': str(
            formset.max_num
        ),
        '_save': 'Guardar',
    }

    encontrados = set()

    for formulario in formset.forms:

        objeto = formulario.instance
        nombre = formulario.prefix

        datos[f'{nombre}-id'] = objeto.pk

        configuracion = cambios.get(objeto.pk, {})

        if objeto.pk in cambios:
            encontrados.add(objeto.pk)

        datos[f'{nombre}-orden'] = configuracion.get(
            'orden',
            objeto.orden,
        )

        activo = configuracion.get(
            'activo',
            objeto.activo,
        )

        if activo:
            datos[f'{nombre}-activo'] = 'on'

    exigir(
        encontrados == set(cambios),
        'Dashboards temporales presentes en el listado.',
    )

    datos['csrfmiddlewaretoken'] = (
        cliente.cookies[
            settings.CSRF_COOKIE_NAME
        ].value
    )

    return datos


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

dashboards_originales = list(
    Dashboard.objects.order_by('pk').values()
)

permisos_originales = list(
    PermisoDashboard.objects.order_by('pk').values()
)


print('\n' + '=' * 65)
print('PRUEBAS HTTP DE AUDITORIA DE DASHBOARDS')
print('PLATAFORMA BI INSTITUCIONAL')
print('=' * 65)


# ==========================================
# ENTORNO TEMPORAL DE PRUEBAS
# ==========================================

with override_settings(
    ALLOWED_HOSTS=list(settings.ALLOWED_HOSTS) + [
        'testserver'
    ],
):

    with transaction.atomic():

        try:

            administrador = Usuario.objects.create_superuser(
                username=f'http_dash_admin_{IDENTIFICADOR}',
                email='',
                password=PASSWORD,
                rol=Usuario.Rol.ADMINISTRADOR,
                debe_cambiar_password=False,
            )

            delegado = Usuario.objects.create_user(
                username=f'http_dash_delegado_{IDENTIFICADOR}',
                password=PASSWORD,
                rol=Usuario.Rol.ADMINISTRADOR,
                is_staff=True,
                is_active=True,
                debe_cambiar_password=False,
            )

            delegado.user_permissions.set(
                Permission.objects.filter(
                    content_type__app_label='dashboards',
                    content_type__model='dashboard',
                )
            )

            cliente = crear_cliente(administrador)

            cliente_delegado = crear_cliente(delegado)

            url_crear = reverse(
                'admin:dashboards_dashboard_add'
            )

            url_listado = reverse(
                'admin:dashboards_dashboard_changelist'
            )

            # Limitar el listado a los registros temporales.

            url_temporales = (
                f'{url_listado}?q={IDENTIFICADOR}'
            )


            # ==================================
            # 1. AUTORIZACION
            # ==================================

            seccion(1, 'AUTORIZACION ADMINISTRATIVA')

            verificar(
                cliente.get(url_crear).status_code == 200,
                'Formulario de creacion accesible.',
            )

            verificar(
                cliente.get(url_listado).status_code == 200,
                'Listado administrativo accesible.',
            )

            verificar(
                cliente_delegado.get(
                    url_crear
                ).status_code == 403,
                'Creacion por delegado bloqueada.',
            )

            verificar(
                Client().get(
                    url_crear
                ).status_code == 302,
                'Usuario anonimo redirigido.',
            )


            # ==================================
            # 2. CREACION SIN CSRF
            # ==================================

            seccion(2, 'PROTECCION CSRF')

            temporal = Dashboard(
                codigo=f'http-dash-a-{IDENTIFICADOR}',
                nombre=f'Dashboard A {IDENTIFICADOR}',
                descripcion='Descripcion temporal',
                categoria='Pruebas HTTP',
                orden=100,
                activo=True,
                icono='bi-bar-chart',
            )

            respuesta = cliente.post(
                url_crear,
                datos_dashboard(temporal),
            )

            verificar(
                respuesta.status_code == 403,
                'Creacion sin CSRF rechazada.',
            )

            verificar(
                not Dashboard.objects.filter(
                    codigo=temporal.codigo
                ).exists(),
                'No se creo dashboard sin CSRF.',
            )


            # ==================================
            # 3. CREACION HTTP
            # ==================================

            seccion(3, 'CREACION MEDIANTE HTTP')

            respuesta = enviar(
                cliente,
                url_crear,
                datos_dashboard(temporal),
            )

            exigir(
                respuesta.status_code == 302,
                'Creacion HTTP exitosa.',
            )

            dashboard = Dashboard.objects.get(
                codigo=temporal.codigo
            )

            evento = ultimo_evento(
                dashboard,
                Accion.CREACION_DASHBOARD,
            )

            exigir(
                evento is not None,
                'Creacion auditada.',
            )

            verificar(
                evento.usuario_id == administrador.pk,
                'Administrador identificado.',
            )

            verificar(
                evento.direccion_ip == IP_PRUEBA,
                'Direccion IP registrada.',
            )

            verificar(
                evento.metodo_http == 'POST',
                'Metodo POST registrado.',
            )

            verificar(
                evento.ruta == url_crear,
                'Ruta de creacion registrada.',
            )

            verificar(
                evento.detalles['estado_nuevo']['orden']
                == 100,
                'Orden inicial registrado.',
            )


            # ==================================
            # 4. MODIFICACION HTTP
            # ==================================

            seccion(4, 'MODIFICACION MEDIANTE HTTP')

            url_modificar = reverse(
                'admin:dashboards_dashboard_change',
                args=[dashboard.pk],
            )

            url_eliminar = reverse(
                'admin:dashboards_dashboard_delete',
                args=[dashboard.pk],
            )

            respuesta = enviar(
                cliente,
                url_modificar,
                datos_dashboard(
                    dashboard,
                    categoria='Gestion de Prueba',
                    orden=150,
                ),
            )

            exigir(
                respuesta.status_code == 302,
                'Modificacion HTTP exitosa.',
            )

            dashboard.refresh_from_db()

            comprobar_evento(
                dashboard,
                Accion.MODIFICACION_DASHBOARD,
                'categoria',
                'Pruebas HTTP',
                'Gestion de Prueba',
            )

            comprobar_evento(
                dashboard,
                Accion.MODIFICACION_DASHBOARD,
                'orden',
                100,
                150,
            )


            # ==================================
            # 5. PROTECCION DEL CODIGO
            # ==================================

            seccion(5, 'PROTECCION DEL CODIGO')

            codigo_original = dashboard.codigo

            cantidad_antes = eventos(dashboard).count()

            respuesta = enviar(
                cliente,
                url_modificar,
                datos_dashboard(
                    dashboard,
                    codigo=f'alterado-{IDENTIFICADOR}',
                ),
            )

            verificar(
                respuesta.status_code in (200, 302, 403),
                'Solicitud procesada sin error interno.',
            )

            dashboard.refresh_from_db()

            verificar(
                dashboard.codigo == codigo_original,
                'Codigo original protegido.',
            )

            verificar(
                eventos(dashboard).count() == cantidad_antes,
                'Sin evento por cambio de codigo ignorado.',
            )


            # ==================================
            # 6. DESACTIVACION Y ACTIVACION
            # ==================================

            seccion(6, 'CAMBIOS DE ESTADO HTTP')

            for activo, accion in [
                (False, Accion.DESACTIVACION_DASHBOARD),
                (True, Accion.ACTIVACION_DASHBOARD),
            ]:

                respuesta = enviar(
                    cliente,
                    url_modificar,
                    datos_dashboard(
                        dashboard,
                        activo=activo,
                    ),
                )

                exigir(
                    respuesta.status_code == 302,
                    f'Operacion HTTP {accion}.',
                )

                dashboard.refresh_from_db()

                verificar(
                    dashboard.activo == activo,
                    'Estado almacenado correctamente.',
                )

                comprobar_evento(
                    dashboard,
                    accion,
                    'activo',
                    not activo,
                    activo,
                )


            # ==================================
            # 7. EDICION RAPIDA DE ORDEN
            # ==================================

            seccion(7, 'EDICION RAPIDA DE ORDEN')

            datos = datos_edicion_rapida(
                cliente,
                url_temporales,
                {
                    dashboard.pk: {
                        'orden': 250,
                    },
                },
            )

            respuesta = cliente.post(
                url_temporales,
                datos,
            )

            exigir(
                respuesta.status_code == 302,
                'Edicion rapida de orden exitosa.',
            )

            dashboard.refresh_from_db()

            verificar(
                dashboard.orden == 250,
                'Orden actualizado desde listado.',
            )

            comprobar_evento(
                dashboard,
                Accion.MODIFICACION_DASHBOARD,
                'orden',
                150,
                250,
            )


            # ==================================
            # 8. EDICION RAPIDA DE ESTADO
            # ==================================

            seccion(8, 'EDICION RAPIDA DE ESTADO')

            datos = datos_edicion_rapida(
                cliente,
                url_temporales,
                {
                    dashboard.pk: {
                        'activo': False,
                    },
                },
            )

            respuesta = cliente.post(
                url_temporales,
                datos,
            )

            exigir(
                respuesta.status_code == 302,
                'Edicion rapida de estado exitosa.',
            )

            dashboard.refresh_from_db()

            verificar(
                not dashboard.activo,
                'Dashboard desactivado desde listado.',
            )

            comprobar_evento(
                dashboard,
                Accion.DESACTIVACION_DASHBOARD,
                'activo',
                True,
                False,
            )


            # ==================================
            # 9. EDICION RAPIDA SIN CSRF
            # ==================================

            seccion(9, 'EDICION RAPIDA SIN CSRF')

            datos = datos_edicion_rapida(
                cliente,
                url_temporales,
                {
                    dashboard.pk: {
                        'orden': 999,
                    },
                },
            )

            datos.pop('csrfmiddlewaretoken')

            respuesta = cliente.post(
                url_temporales,
                datos,
            )

            verificar(
                respuesta.status_code == 403,
                'Edicion rapida sin CSRF rechazada.',
            )

            dashboard.refresh_from_db()

            verificar(
                dashboard.orden == 250,
                'Orden original conservado.',
            )


            # ==================================
            # 10. ADMINISTRADOR DELEGADO
            # ==================================

            seccion(10, 'ADMINISTRADOR DELEGADO')

            token = obtener_csrf(
                cliente_delegado,
                url_modificar,
            )

            respuesta = cliente_delegado.post(
                url_modificar,
                {
                    **datos_dashboard(
                        dashboard,
                        orden=999,
                    ),
                    'csrfmiddlewaretoken': token,
                },
            )

            verificar(
                respuesta.status_code == 403,
                'Modificacion por delegado rechazada.',
            )

            dashboard.refresh_from_db()

            verificar(
                dashboard.orden == 250,
                'Configuracion original conservada.',
            )

            respuesta = cliente_delegado.get(
                url_temporales
            )

            exigir(
                respuesta.status_code == 200,
                'Listado de solo lectura accesible.',
            )

            verificar(
                respuesta.context_data['cl'].formset is None,
                'Delegado sin formulario de edicion rapida.',
            )

            datos = datos_edicion_rapida(
                cliente,
                url_temporales,
                {
                    dashboard.pk: {
                        'orden': 999,
                    },
                },
            )

            datos['csrfmiddlewaretoken'] = token

            respuesta = cliente_delegado.post(
                url_temporales,
                datos,
            )

            verificar(
                respuesta.status_code == 403,
                'Edicion rapida por delegado rechazada.',
            )

            dashboard.refresh_from_db()

            verificar(
                dashboard.orden == 250,
                'Orden protegido ante delegado.',
            )


            # ==================================
            # 11. ELIMINACION DIRECTA
            # ==================================

            seccion(11, 'ELIMINACION POR URL DIRECTA')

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
                Dashboard.objects.filter(
                    pk=dashboard.pk
                ).exists(),
                'Dashboard conservado.',
            )


            # ==================================
            # 12. ROLLBACK HTTP
            # ==================================

            seccion(12, 'ROLLBACK DE MODIFICACION HTTP')

            estado_original = estado(dashboard)

            cantidad_antes = eventos(dashboard).count()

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
                            **datos_dashboard(
                                dashboard,
                                orden=999,
                            ),
                            'csrfmiddlewaretoken': token,
                        },
                    )

            except ErrorAuditoriaObligatoria:

                revertido = True

            verificar(
                revertido,
                'Fallo obligatorio detectado.',
            )

            verificar(
                estado(dashboard) == estado_original,
                'Modificacion HTTP revertida.',
            )

            verificar(
                eventos(dashboard).count() == cantidad_antes,
                'Sin eventos parciales.',
            )

            verificar(
                LogEntry.objects.count() == logs_antes,
                'Log administrativo conservado.',
            )


            # ==================================
            # 13. SEGUNDO DASHBOARD TEMPORAL
            # ==================================

            seccion(13, 'SEGUNDO DASHBOARD TEMPORAL')

            temporal_b = Dashboard(
                codigo=f'http-dash-b-{IDENTIFICADOR}',
                nombre=f'Dashboard B {IDENTIFICADOR}',
                categoria='Pruebas HTTP',
                orden=350,
                activo=True,
                icono='bi-pie-chart',
            )

            respuesta = enviar(
                cliente,
                url_crear,
                datos_dashboard(temporal_b),
            )

            exigir(
                respuesta.status_code == 302,
                'Segundo dashboard creado.',
            )

            dashboard_b = Dashboard.objects.get(
                codigo=temporal_b.codigo
            )

            verificar(
                ultimo_evento(
                    dashboard_b,
                    Accion.CREACION_DASHBOARD,
                ) is not None,
                'Segundo dashboard auditado.',
            )


            # ==================================
            # 14. EDICION RAPIDA MULTIPLE
            # ==================================

            seccion(14, 'EDICION RAPIDA MULTIPLE')

            datos = datos_edicion_rapida(
                cliente,
                url_temporales,
                {
                    dashboard.pk: {'orden': 400},
                    dashboard_b.pk: {'orden': 500},
                },
            )

            respuesta = cliente.post(
                url_temporales,
                datos,
            )

            exigir(
                respuesta.status_code == 302,
                'Edicion de dos dashboards exitosa.',
            )

            dashboard.refresh_from_db()
            dashboard_b.refresh_from_db()

            verificar(
                dashboard.orden == 400,
                'Primer dashboard actualizado.',
            )

            verificar(
                dashboard_b.orden == 500,
                'Segundo dashboard actualizado.',
            )

            comprobar_evento(
                dashboard,
                Accion.MODIFICACION_DASHBOARD,
                'orden',
                250,
                400,
            )

            comprobar_evento(
                dashboard_b,
                Accion.MODIFICACION_DASHBOARD,
                'orden',
                350,
                500,
            )


            # ==================================
            # 15. ROLLBACK MULTIPLE
            # ==================================

            seccion(15, 'ROLLBACK DE EDICION MULTIPLE')

            estado_a = estado(dashboard)
            estado_b = estado(dashboard_b)

            cantidad_a = eventos(dashboard).count()
            cantidad_b = eventos(dashboard_b).count()

            logs_antes = LogEntry.objects.count()

            crear_original = EventoAuditoria.objects.create

            llamadas = [0]

            def fallo_segundo_evento(*args, **kwargs):

                llamadas[0] += 1

                if llamadas[0] == 2:

                    raise DatabaseError(
                        'Fallo simulado segundo dashboard'
                    )

                return crear_original(*args, **kwargs)

            datos = datos_edicion_rapida(
                cliente,
                url_temporales,
                {
                    dashboard.pk: {'orden': 800},
                    dashboard_b.pk: {'orden': 900},
                },
            )

            revertido = False

            try:

                with patch(
                    'auditoria.servicios.EventoAuditoria.objects.create',
                    side_effect=fallo_segundo_evento,
                ):

                    cliente.post(
                        url_temporales,
                        datos,
                    )

            except ErrorAuditoriaObligatoria:

                revertido = True

            verificar(
                llamadas[0] == 2,
                'Ambos eventos fueron intentados.',
            )

            verificar(
                revertido,
                'Fallo del segundo dashboard detectado.',
            )

            verificar(
                estado(dashboard) == estado_a,
                'Primer dashboard restaurado.',
            )

            verificar(
                estado(dashboard_b) == estado_b,
                'Segundo dashboard restaurado.',
            )

            verificar(
                eventos(dashboard).count() == cantidad_a,
                'Auditoria del primer dashboard revertida.',
            )

            verificar(
                eventos(dashboard_b).count() == cantidad_b,
                'Auditoria del segundo dashboard revertida.',
            )

            verificar(
                LogEntry.objects.count() == logs_antes,
                'Logs administrativos revertidos.',
            )


            # ==================================
            # 16. RECUPERACION DEL SERVICIO
            # ==================================

            seccion(16, 'RECUPERACION DEL SERVICIO')

            dashboard.refresh_from_db()

            respuesta = enviar(
                cliente,
                url_modificar,
                datos_dashboard(
                    dashboard,
                    orden=600,
                ),
            )

            exigir(
                respuesta.status_code == 302,
                'Servicio HTTP recuperado.',
            )

            dashboard.refresh_from_db()

            verificar(
                dashboard.orden == 600,
                'Modificacion posterior exitosa.',
            )

            comprobar_evento(
                dashboard,
                Accion.MODIFICACION_DASHBOARD,
                'orden',
                400,
                600,
            )


            # ==================================
            # 17. INFORMACION SENSIBLE
            # ==================================

            seccion(17, 'INFORMACION SENSIBLE')

            contenido = json.dumps(
                list(
                    eventos(dashboard).values(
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
                'Hash excluido.',
            )

            verificar(
                '"csrfmiddlewaretoken"' not in contenido,
                'Campo CSRF excluido.',
            )

            verificar(
                '"password"' not in contenido,
                'Campo password excluido.',
            )

            print(
                '\nEventos temporales:',
                eventos(dashboard).count()
                + eventos(dashboard_b).count(),
            )


        finally:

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
    not Dashboard.objects.filter(
        codigo__endswith=IDENTIFICADOR
    ).exists(),
    'Dashboards temporales revertidos.',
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
print('RESULTADO FINAL DE AUDITORIA HTTP DE DASHBOARDS')
print('=' * 65)

print(f'PRUEBAS SUPERADAS: {superadas}')
print(f'PRUEBAS FALLIDAS: {len(fallidas)}')
print(f'TOTAL DE PRUEBAS: {superadas + len(fallidas)}')

if fallidas:

    print('\nRESULTADO: REQUIERE REVISION')

    for numero, mensaje in enumerate(fallidas, 1):
        print(f'{numero}. {mensaje}')

    raise SystemExit(1)

else:

    print('\nRESULTADO: SATISFACTORIO')
    print('Registros temporales revertidos.')

print('=' * 65)
