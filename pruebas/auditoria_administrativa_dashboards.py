
import json

from uuid import uuid4
from unittest.mock import patch

from django.conf import settings
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import PermissionDenied
from django.db import transaction, DatabaseError
from django.test import RequestFactory
from django.urls import get_resolver

from dashboards.models import (
    Dashboard,
    PermisoDashboard,
)

from auditoria.models import EventoAuditoria

from auditoria.servicios import (
    ErrorAuditoriaObligatoria,
)


# ==========================================
# CONFIGURACION GENERAL
# ==========================================

Usuario = get_user_model()

Accion = EventoAuditoria.Accion

IDENTIFICADOR = uuid4().hex[:12]

PASSWORD = uuid4().hex + '!Aa9'

IP_PRUEBA = '192.0.2.230'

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


def crear_solicitud(usuario):

    request = RequestFactory().post(
        '/admin/dashboards/dashboard/',
        REMOTE_ADDR=IP_PRUEBA,
        HTTP_USER_AGENT='Prueba Administrativa Dashboards BI',
    )

    request.user = usuario

    return request


def obtener_eventos(dashboard, accion=None):

    eventos = EventoAuditoria.objects.filter(
        modulo='dashboards',
        detalles__dashboard_id=dashboard.pk,
    )

    if accion is not None:

        eventos = eventos.filter(
            accion=accion
        )

    return eventos


def ultimo_evento(dashboard, accion):

    return obtener_eventos(
        dashboard,
        accion,
    ).order_by('-pk').first()


def guardar_dashboard(
    administrador,
    dashboard,
    change=True,
):

    request = crear_solicitud(
        administrador
    )

    with transaction.atomic():

        administrador_modelo.save_model(
            request,
            dashboard,
            None,
            change,
        )

    dashboard.refresh_from_db()

    return dashboard


def comprobar_cambio(
    dashboard,
    accion,
    campo,
    anterior,
    nuevo,
):

    evento = ultimo_evento(
        dashboard,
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


# ==========================================
# VALIDACIONES PREVIAS
# ==========================================

if not settings.DEBUG:

    raise RuntimeError(
        'Ejecutar solamente en el entorno local.'
    )


get_resolver().url_patterns

administrador_modelo = admin.site._registry.get(
    Dashboard
)

if administrador_modelo is None:

    raise RuntimeError(
        'Dashboard no registrado en Django Admin.'
    )


MODELOS_CONTROLADOS = [
    Usuario,
    Dashboard,
    PermisoDashboard,
    EventoAuditoria,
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

print('PRUEBAS DE AUDITORIA ADMINISTRATIVA DE DASHBOARDS')

print('PLATAFORMA BI INSTITUCIONAL')

print('=' * 65)


# ==========================================
# TRANSACCION GENERAL DE PRUEBAS
# ==========================================

with transaction.atomic():

    try:

        administrador = Usuario.objects.create_superuser(
            username=f'prueba_dash_admin_{IDENTIFICADOR}',
            email='',
            password=PASSWORD,
            rol=Usuario.Rol.ADMINISTRADOR,
            debe_cambiar_password=False,
        )

        delegado = Usuario.objects.create_user(
            username=f'prueba_dash_delegado_{IDENTIFICADOR}',
            password=PASSWORD,
            rol=Usuario.Rol.ADMINISTRADOR,
            is_staff=True,
            is_active=True,
            debe_cambiar_password=False,
        )

        permisos = Permission.objects.filter(
            content_type__app_label='dashboards',
            content_type__model='dashboard',
        )

        delegado.user_permissions.set(permisos)

        request_admin = crear_solicitud(
            administrador
        )

        request_delegado = crear_solicitud(
            delegado
        )


        # ==================================
        # 1. AUTORIZACION ADMINISTRATIVA
        # ==================================

        seccion(1, 'AUTORIZACION ADMINISTRATIVA')

        verificar(
            administrador_modelo.has_add_permission(
                request_admin
            ),
            'Superusuario autorizado para crear.',
        )

        verificar(
            administrador_modelo.has_change_permission(
                request_admin
            ),
            'Superusuario autorizado para modificar.',
        )

        verificar(
            not administrador_modelo.has_add_permission(
                request_delegado
            ),
            'Delegado no autorizado para crear.',
        )

        verificar(
            not administrador_modelo.has_change_permission(
                request_delegado
            ),
            'Delegado no autorizado para modificar.',
        )

        verificar(
            not administrador_modelo.has_delete_permission(
                request_admin
            ),
            'Eliminacion fisica deshabilitada.',
        )


        # ==================================
        # 2. CREACION DE DASHBOARD
        # ==================================

        seccion(2, 'CREACION DE DASHBOARD')

        dashboard = Dashboard(
            codigo=f'prueba-dashboard-{IDENTIFICADOR}',
            nombre='Dashboard Temporal',
            descripcion='Descripcion temporal inicial',
            categoria='Categoria de Prueba',
            orden=100,
            activo=True,
            icono='bi-bar-chart',
        )

        guardar_dashboard(
            administrador,
            dashboard,
            change=False,
        )

        verificar(
            dashboard.pk is not None,
            'Dashboard temporal creado.',
        )

        evento = ultimo_evento(
            dashboard,
            Accion.CREACION_DASHBOARD,
        )

        exigir(
            evento is not None,
            'Evento CREACION_DASHBOARD registrado.',
        )

        verificar(
            evento.usuario_id == administrador.pk,
            'Administrador responsable identificado.',
        )

        verificar(
            evento.detalles['dashboard_id']
            == dashboard.pk,
            'Dashboard afectado identificado.',
        )

        verificar(
            evento.recurso == dashboard.codigo,
            'Codigo del dashboard registrado.',
        )

        verificar(
            evento.direccion_ip == IP_PRUEBA,
            'Direccion IP registrada.',
        )

        verificar(
            evento.resultado
            == EventoAuditoria.Resultado.EXITOSO,
            'Resultado exitoso registrado.',
        )

        verificar(
            evento.detalles['estado_nuevo']['nombre']
            == 'Dashboard Temporal',
            'Nombre inicial registrado.',
        )

        verificar(
            evento.detalles['estado_nuevo']['activo']
            is True,
            'Estado inicial registrado.',
        )

        verificar(
            evento.detalles['estado_anterior'] == {},
            'Estado anterior vacio en creacion.',
        )


        # ==================================
        # 3. MODIFICACION DE NOMBRE
        # ==================================

        seccion(3, 'MODIFICACION DE NOMBRE')

        dashboard.nombre = 'Dashboard Modificado'

        guardar_dashboard(
            administrador,
            dashboard,
        )

        comprobar_cambio(
            dashboard,
            Accion.MODIFICACION_DASHBOARD,
            'nombre',
            'Dashboard Temporal',
            'Dashboard Modificado',
        )


        # ==================================
        # 4. CAMBIO DE CATEGORIA
        # ==================================

        seccion(4, 'CAMBIO DE CATEGORIA')

        dashboard.categoria = 'Gestion de Prueba'

        guardar_dashboard(
            administrador,
            dashboard,
        )

        comprobar_cambio(
            dashboard,
            Accion.MODIFICACION_DASHBOARD,
            'categoria',
            'Categoria de Prueba',
            'Gestion de Prueba',
        )


        # ==================================
        # 5. CAMBIO DE ORDEN
        # ==================================

        seccion(5, 'CAMBIO DE ORDEN')

        dashboard.orden = 200

        guardar_dashboard(
            administrador,
            dashboard,
        )

        comprobar_cambio(
            dashboard,
            Accion.MODIFICACION_DASHBOARD,
            'orden',
            100,
            200,
        )


        # ==================================
        # 6. CAMBIO DE ICONO
        # ==================================

        seccion(6, 'CAMBIO DE ICONO')

        dashboard.icono = 'bi-pie-chart'

        guardar_dashboard(
            administrador,
            dashboard,
        )

        comprobar_cambio(
            dashboard,
            Accion.MODIFICACION_DASHBOARD,
            'icono',
            'bi-bar-chart',
            'bi-pie-chart',
        )


        # ==================================
        # 7. CAMBIO DE DESCRIPCION
        # ==================================

        seccion(7, 'CAMBIO DE DESCRIPCION')

        descripcion_prueba = (
            f'Contenido reservado de prueba {IDENTIFICADOR}'
        )

        dashboard.descripcion = descripcion_prueba

        guardar_dashboard(
            administrador,
            dashboard,
        )

        evento = ultimo_evento(
            dashboard,
            Accion.MODIFICACION_DASHBOARD,
        )

        verificar(
            dashboard.descripcion == descripcion_prueba,
            'Descripcion actualizada.',
        )

        verificar(
            evento.detalles.get('motivo')
            == 'INCLUYE_CAMBIO_DESCRIPCION',
            'Cambio de descripcion auditado.',
        )

        verificar(
            descripcion_prueba not in json.dumps(
                evento.detalles
            ),
            'Contenido de descripcion excluido.',
        )


        # ==================================
        # 8. DESACTIVACION
        # ==================================

        seccion(8, 'DESACTIVACION DE DASHBOARD')

        dashboard.activo = False

        guardar_dashboard(
            administrador,
            dashboard,
        )

        verificar(
            not dashboard.activo,
            'Dashboard desactivado.',
        )

        comprobar_cambio(
            dashboard,
            Accion.DESACTIVACION_DASHBOARD,
            'activo',
            True,
            False,
        )


        # ==================================
        # 9. ACTIVACION
        # ==================================

        seccion(9, 'ACTIVACION DE DASHBOARD')

        dashboard.activo = True

        guardar_dashboard(
            administrador,
            dashboard,
        )

        verificar(
            dashboard.activo,
            'Dashboard activado.',
        )

        comprobar_cambio(
            dashboard,
            Accion.ACTIVACION_DASHBOARD,
            'activo',
            False,
            True,
        )


        # ==================================
        # 10. MODIFICACION MULTIPLE
        # ==================================

        seccion(10, 'MODIFICACION MULTIPLE')

        cantidad_antes = obtener_eventos(
            dashboard
        ).count()

        dashboard.activo = False

        dashboard.orden = 300

        dashboard.nombre = 'Dashboard Multiple'

        guardar_dashboard(
            administrador,
            dashboard,
        )

        verificar(
            obtener_eventos(dashboard).count()
            == cantidad_antes + 2,
            'Dos eventos generados para cambios multiples.',
        )

        evento_estado = ultimo_evento(
            dashboard,
            Accion.DESACTIVACION_DASHBOARD,
        )

        evento_configuracion = ultimo_evento(
            dashboard,
            Accion.MODIFICACION_DASHBOARD,
        )

        verificar(
            evento_estado.detalles['estado_nuevo']
            == {'activo': False},
            'Evento de estado independiente.',
        )

        verificar(
            evento_configuracion.detalles['estado_nuevo']
            == {
                'nombre': 'Dashboard Multiple',
                'orden': 300,
            },
            'Cambios de configuracion independientes.',
        )


        # ==================================
        # 11. GUARDADO SIN CAMBIOS
        # ==================================

        seccion(11, 'GUARDADO SIN CAMBIOS')

        cantidad_antes = obtener_eventos(
            dashboard
        ).count()

        guardar_dashboard(
            administrador,
            dashboard,
        )

        verificar(
            obtener_eventos(dashboard).count()
            == cantidad_antes,
            'Sin eventos innecesarios.',
        )


        # ==================================
        # 12. PROTECCION DEL CODIGO
        # ==================================

        seccion(12, 'PROTECCION DEL CODIGO')

        codigo_original = dashboard.codigo

        verificar(
            'codigo' in (
                administrador_modelo.get_readonly_fields(
                    request_admin,
                    dashboard,
                )
            ),
            'Codigo de solo lectura al modificar.',
        )

        verificar(
            'codigo' not in (
                administrador_modelo.get_readonly_fields(
                    request_admin,
                    None,
                )
            ),
            'Codigo editable durante la creacion.',
        )

        verificar(
            administrador_modelo.get_prepopulated_fields(
                request_admin,
                dashboard,
            ) == {},
            'Autocompletado de codigo deshabilitado al editar.',
        )

        dashboard.codigo = (
            f'codigo-alterado-{IDENTIFICADOR}'
        )

        rechazado = False

        try:

            guardar_dashboard(
                administrador,
                dashboard,
            )

        except PermissionDenied:

            rechazado = True

        dashboard.refresh_from_db()

        verificar(
            rechazado,
            'Cambio de codigo rechazado.',
        )

        verificar(
            dashboard.codigo == codigo_original,
            'Codigo original conservado.',
        )


        # ==================================
        # 13. ELIMINACION FISICA
        # ==================================

        seccion(13, 'ELIMINACION FISICA')

        rechazado = False

        try:

            administrador_modelo.delete_model(
                request_admin,
                dashboard,
            )

        except PermissionDenied:

            rechazado = True

        verificar(
            rechazado,
            'Eliminacion individual rechazada.',
        )

        rechazado = False

        try:

            administrador_modelo.delete_queryset(
                request_admin,
                Dashboard.objects.filter(
                    pk=dashboard.pk
                ),
            )

        except PermissionDenied:

            rechazado = True

        verificar(
            rechazado,
            'Eliminacion masiva rechazada.',
        )

        verificar(
            Dashboard.objects.filter(
                pk=dashboard.pk
            ).exists(),
            'Dashboard conservado.',
        )


        # ==================================
        # 14. CONSERVACION DE PERMISOS
        # ==================================

        seccion(14, 'CONSERVACION DE PERMISOS')

        permiso = PermisoDashboard.objects.create(
            usuario=delegado,
            dashboard=dashboard,
            puede_visualizar=True,
            puede_exportar=True,
            activo=True,
            asignado_por=administrador,
        )

        estado_permiso = (
            PermisoDashboard.objects
            .filter(pk=permiso.pk)
            .values()
            .get()
        )

        dashboard.activo = True

        guardar_dashboard(
            administrador,
            dashboard,
        )

        dashboard.activo = False

        guardar_dashboard(
            administrador,
            dashboard,
        )

        verificar(
            PermisoDashboard.objects.filter(
                pk=permiso.pk
            ).exists(),
            'Permiso conservado al desactivar dashboard.',
        )

        verificar(
            PermisoDashboard.objects
            .filter(pk=permiso.pk)
            .values()
            .get() == estado_permiso,
            'Configuracion del permiso sin alteraciones.',
        )


        # ==================================
        # 15. ADMINISTRADOR NO AUTORIZADO
        # ==================================

        seccion(15, 'ADMINISTRADOR NO AUTORIZADO')

        nombre_original = dashboard.nombre

        cantidad_antes = obtener_eventos(
            dashboard
        ).count()

        dashboard.nombre = 'Cambio no autorizado'

        rechazado = False

        try:

            guardar_dashboard(
                delegado,
                dashboard,
            )

        except PermissionDenied:

            rechazado = True

        dashboard.refresh_from_db()

        verificar(
            rechazado,
            'Modificacion por delegado rechazada.',
        )

        verificar(
            dashboard.nombre == nombre_original,
            'Nombre original conservado.',
        )

        verificar(
            obtener_eventos(dashboard).count()
            == cantidad_antes,
            'Sin evento exitoso no autorizado.',
        )


        # ==================================
        # 16. ROLLBACK DE MODIFICACION
        # ==================================

        seccion(16, 'ROLLBACK DE MODIFICACION')

        estado_original = (
            Dashboard.objects
            .filter(pk=dashboard.pk)
            .values()
            .get()
        )

        cantidad_antes = obtener_eventos(
            dashboard
        ).count()

        dashboard.nombre = 'Modificacion fallida'

        dashboard.orden = 999

        dashboard.activo = True

        revertido = False

        try:

            with patch(
                'auditoria.servicios.EventoAuditoria.objects.create',
                side_effect=DatabaseError(
                    'Fallo simulado de auditoria'
                ),
            ):

                guardar_dashboard(
                    administrador,
                    dashboard,
                )

        except ErrorAuditoriaObligatoria:

            revertido = True

        dashboard.refresh_from_db()

        verificar(
            revertido,
            'Excepcion obligatoria detectada.',
        )

        verificar(
            Dashboard.objects
            .filter(pk=dashboard.pk)
            .values()
            .get() == estado_original,
            'Configuracion original restaurada.',
        )

        verificar(
            obtener_eventos(dashboard).count()
            == cantidad_antes,
            'Sin eventos parciales.',
        )


        # ==================================
        # 17. ROLLBACK DEL SEGUNDO EVENTO
        # ==================================

        seccion(17, 'ROLLBACK DE EVENTOS MULTIPLES')

        crear_evento_original = (
            EventoAuditoria.objects.create
        )

        llamadas = [0]

        def fallo_segundo_evento(*args, **kwargs):

            llamadas[0] += 1

            if llamadas[0] == 2:

                raise DatabaseError(
                    'Fallo simulado del segundo evento'
                )

            return crear_evento_original(
                *args,
                **kwargs,
            )

        dashboard.activo = True

        dashboard.nombre = 'Segundo evento fallido'

        revertido = False

        try:

            with patch(
                'auditoria.servicios.EventoAuditoria.objects.create',
                side_effect=fallo_segundo_evento,
            ):

                guardar_dashboard(
                    administrador,
                    dashboard,
                )

        except ErrorAuditoriaObligatoria:

            revertido = True

        dashboard.refresh_from_db()

        verificar(
            llamadas[0] == 2,
            'Se intento registrar ambos eventos.',
        )

        verificar(
            revertido,
            'Fallo del segundo evento detectado.',
        )

        verificar(
            Dashboard.objects
            .filter(pk=dashboard.pk)
            .values()
            .get() == estado_original,
            'Dashboard restaurado completamente.',
        )

        verificar(
            obtener_eventos(dashboard).count()
            == cantidad_antes,
            'Primer evento tambien revertido.',
        )


        # ==================================
        # 18. ROLLBACK DE CREACION
        # ==================================

        seccion(18, 'ROLLBACK DE CREACION')

        codigo_fallido = (
            f'prueba-fallida-{IDENTIFICADOR}'
        )

        dashboard_fallido = Dashboard(
            codigo=codigo_fallido,
            nombre='Dashboard Fallido',
            categoria='Prueba',
            orden=500,
            activo=True,
        )

        cantidad_dashboards = (
            Dashboard.objects.count()
        )

        cantidad_eventos = (
            EventoAuditoria.objects.count()
        )

        revertido = False

        try:

            with patch(
                'auditoria.servicios.EventoAuditoria.objects.create',
                side_effect=DatabaseError(
                    'Fallo simulado de creacion'
                ),
            ):

                guardar_dashboard(
                    administrador,
                    dashboard_fallido,
                    change=False,
                )

        except ErrorAuditoriaObligatoria:

            revertido = True

        verificar(
            revertido,
            'Fallo de creacion detectado.',
        )

        verificar(
            not Dashboard.objects.filter(
                codigo=codigo_fallido
            ).exists(),
            'Creacion de dashboard revertida.',
        )

        verificar(
            Dashboard.objects.count()
            == cantidad_dashboards,
            'Cantidad de dashboards conservada.',
        )

        verificar(
            EventoAuditoria.objects.count()
            == cantidad_eventos,
            'Cantidad de eventos conservada.',
        )


        # ==================================
        # 19. INFORMACION SENSIBLE
        # ==================================

        seccion(19, 'INFORMACION SENSIBLE')

        contenido = json.dumps(
            list(
                obtener_eventos(
                    dashboard
                ).values(
                    'descripcion',
                    'detalles',
                    'recurso',
                    'ruta',
                    'nombre_usuario',
                )
            ),
            ensure_ascii=False,
        )

        verificar(
            PASSWORD not in contenido,
            'Password excluido de auditoria.',
        )

        verificar(
            administrador.password not in contenido,
            'Hash de password excluido.',
        )

        verificar(
            descripcion_prueba not in contenido,
            'Descripcion reservada excluida.',
        )

        verificar(
            '"password"' not in contenido,
            'Campo password excluido.',
        )

        verificar(
            '"token"' not in contenido,
            'Campo token excluido.',
        )


        # ==================================
        # 20. RECUPERACION DEL SERVICIO
        # ==================================

        seccion(20, 'RECUPERACION DEL SERVICIO')

        dashboard.nombre = 'Dashboard Recuperado'

        guardar_dashboard(
            administrador,
            dashboard,
        )

        verificar(
            dashboard.nombre == 'Dashboard Recuperado',
            'Servicio administrativo recuperado.',
        )

        evento = ultimo_evento(
            dashboard,
            Accion.MODIFICACION_DASHBOARD,
        )

        verificar(
            evento.detalles['estado_nuevo']['nombre']
            == 'Dashboard Recuperado',
            'Auditoria posterior operativa.',
        )

        print(
            '\nEventos administrativos temporales:',
            obtener_eventos(dashboard).count(),
        )


    finally:

        # Revertir todos los registros temporales.

        transaction.set_rollback(True)


# ==========================================
# 21. CONSERVACION DE REGISTROS
# ==========================================

seccion(21, 'CONSERVACION DE REGISTROS')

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
    'Dashboards institucionales sin modificaciones.',
)

verificar(
    list(
        PermisoDashboard.objects.order_by('pk').values()
    ) == permisos_originales,
    'Permisos institucionales sin modificaciones.',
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

print('RESULTADO FINAL DE AUDITORIA DE DASHBOARDS')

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
