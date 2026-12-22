
import json

from uuid import uuid4
from unittest.mock import patch

from django.conf import settings
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import PermissionDenied
from django.db import (
    transaction,
    DatabaseError,
    IntegrityError,
)
from django.test import RequestFactory
from django.urls import get_resolver

from dashboards.models import (
    Dashboard,
    PermisoDashboard,
)

from dashboards.permisos import (
    puede_visualizar_dashboard,
    puede_exportar_dashboard,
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

IP_PRUEBA = '192.0.2.250'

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
        '/admin/dashboards/permisodashboard/',
        REMOTE_ADDR=IP_PRUEBA,
        HTTP_USER_AGENT='Prueba Auditoria Permisos BI',
    )

    request.user = usuario

    return request


def guardar_permiso(
    administrador,
    permiso,
    change=True,
):

    request = crear_solicitud(administrador)

    with transaction.atomic():

        administrador_modelo.save_model(
            request,
            permiso,
            None,
            change,
        )

    permiso.refresh_from_db()

    return permiso


def eventos(permiso, accion=None):

    consulta = EventoAuditoria.objects.filter(
        modulo='dashboards',
        detalles__permiso_id=permiso.pk,
    )

    if accion is not None:

        consulta = consulta.filter(
            accion=accion
        )

    return consulta


def ultimo_evento(permiso, accion):

    return eventos(
        permiso,
        accion,
    ).order_by('-pk').first()


def estado_permiso(permiso):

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
        f'Autorizacion de visualizacion: {visualizar}.',
    )

    verificar(
        puede_exportar_dashboard(
            usuario,
            dashboard,
        ) == exportar,
        f'Autorizacion de exportacion: {exportar}.',
    )


def comprobar_rechazo(
    administrador,
    permiso,
    mensaje,
):

    original = estado_permiso(permiso)

    cantidad_antes = eventos(permiso).count()

    rechazado = False

    try:

        guardar_permiso(
            administrador,
            permiso,
        )

    except PermissionDenied:

        rechazado = True

    permiso.refresh_from_db()

    verificar(
        rechazado,
        mensaje,
    )

    verificar(
        estado_permiso(permiso) == original,
        'Configuracion original conservada.',
    )

    verificar(
        eventos(permiso).count() == cantidad_antes,
        'Sin eventos exitosos no autorizados.',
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
    PermisoDashboard
)

if administrador_modelo is None:

    raise RuntimeError(
        'PermisoDashboard no registrado en Django Admin.'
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

usuarios_originales = list(
    Usuario.objects.order_by('pk').values()
)

dashboards_originales = list(
    Dashboard.objects.order_by('pk').values()
)

permisos_originales = list(
    PermisoDashboard.objects.order_by('pk').values()
)


print('\n' + '=' * 65)
print('PRUEBAS DE AUDITORIA ADMINISTRATIVA DE PERMISOS')
print('PLATAFORMA BI INSTITUCIONAL')
print('=' * 65)


# ==========================================
# TRANSACCION GENERAL
# ==========================================

with transaction.atomic():

    try:

        # ==================================
        # CREAR USUARIOS TEMPORALES
        # ==================================

        administrador = Usuario.objects.create_superuser(
            username=f'perm_admin_{IDENTIFICADOR}',
            email='',
            password=PASSWORD,
            rol=Usuario.Rol.ADMINISTRADOR,
            debe_cambiar_password=False,
        )

        administrador_b = Usuario.objects.create_superuser(
            username=f'perm_admin_b_{IDENTIFICADOR}',
            email='',
            password=PASSWORD,
            rol=Usuario.Rol.ADMINISTRADOR,
            debe_cambiar_password=False,
        )

        operador = Usuario.objects.create_user(
            username=f'perm_operador_{IDENTIFICADOR}',
            password=PASSWORD,
            rol=Usuario.Rol.OPERADOR,
            debe_cambiar_password=False,
        )

        operador_b = Usuario.objects.create_user(
            username=f'perm_operador_b_{IDENTIFICADOR}',
            password=PASSWORD,
            rol=Usuario.Rol.OPERADOR,
            debe_cambiar_password=False,
        )

        delegado = Usuario.objects.create_user(
            username=f'perm_delegado_{IDENTIFICADOR}',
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


        # ==================================
        # CREAR DASHBOARDS TEMPORALES
        # ==================================

        dashboard = Dashboard.objects.create(
            codigo=f'perm-dashboard-a-{IDENTIFICADOR}',
            nombre='Dashboard Temporal A',
            categoria='Pruebas de Seguridad',
            orden=100,
            activo=True,
        )

        dashboard_b = Dashboard.objects.create(
            codigo=f'perm-dashboard-b-{IDENTIFICADOR}',
            nombre='Dashboard Temporal B',
            categoria='Pruebas de Seguridad',
            orden=200,
            activo=True,
        )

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
            'Superusuario autorizado para asignar.',
        )

        verificar(
            administrador_modelo.has_change_permission(
                request_admin
            ),
            'Superusuario autorizado para modificar.',
        )

        verificar(
            not administrador_modelo.has_delete_permission(
                request_admin
            ),
            'Eliminacion fisica deshabilitada.',
        )

        verificar(
            not administrador_modelo.has_add_permission(
                request_delegado
            ),
            'Delegado no autorizado para asignar.',
        )

        verificar(
            not administrador_modelo.has_change_permission(
                request_delegado
            ),
            'Delegado no autorizado para modificar.',
        )

        comprobar_acceso(
            operador,
            dashboard,
            False,
            False,
        )


        # ==================================
        # 2. ASIGNACION INICIAL
        # ==================================

        seccion(2, 'ASIGNACION INICIAL')

        permiso = PermisoDashboard(
            usuario=operador,
            dashboard=dashboard,
            puede_visualizar=True,
            puede_exportar=False,
            activo=True,
        )

        guardar_permiso(
            administrador,
            permiso,
            change=False,
        )

        verificar(
            permiso.pk is not None,
            'Permiso creado correctamente.',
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
            'Responsable del evento correcto.',
        )

        verificar(
            evento.detalles['usuario_id']
            == operador.pk,
            'Usuario afectado identificado.',
        )

        verificar(
            evento.detalles['usuario_afectado']
            == operador.username,
            'Nombre del usuario afectado correcto.',
        )

        verificar(
            evento.detalles['dashboard_id']
            == dashboard.pk,
            'Dashboard afectado identificado.',
        )

        verificar(
            evento.detalles['permiso_id']
            == permiso.pk,
            'Identificador del permiso correcto.',
        )

        verificar(
            evento.direccion_ip == IP_PRUEBA,
            'Direccion IP registrada.',
        )

        verificar(
            evento.recurso == dashboard.codigo,
            'Recurso registrado correctamente.',
        )

        verificar(
            evento.resultado
            == EventoAuditoria.Resultado.EXITOSO,
            'Resultado exitoso registrado.',
        )

        verificar(
            evento.detalles['motivo']
            == 'ASIGNACION_INICIAL',
            'Motivo de asignacion correcto.',
        )

        verificar(
            evento.detalles['estado_anterior'] == {},
            'Estado anterior vacio.',
        )

        verificar(
            evento.detalles['estado_nuevo']['activo']
            is True,
            'Estado inicial registrado.',
        )

        comprobar_acceso(
            operador,
            dashboard,
            True,
            False,
        )


        # ==================================
        # 3. AUTORIZAR EXPORTACION
        # ==================================

        seccion(3, 'AUTORIZACION DE EXPORTACION')

        permiso.puede_exportar = True

        guardar_permiso(
            administrador,
            permiso,
        )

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
        # 4. RETIRAR EXPORTACION
        # ==================================

        seccion(4, 'RETIRO DE EXPORTACION')

        permiso.puede_exportar = False

        guardar_permiso(
            administrador,
            permiso,
        )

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
        # 5. REVOCACION LOGICA
        # ==================================

        seccion(5, 'REVOCACION LOGICA')

        permiso.activo = False

        guardar_permiso(
            administrador,
            permiso,
        )

        comprobar_cambio(
            permiso,
            Accion.REVOCACION_PERMISO,
            'activo',
            True,
            False,
        )

        evento = ultimo_evento(
            permiso,
            Accion.REVOCACION_PERMISO,
        )

        verificar(
            evento.detalles['motivo']
            == 'PERMISO_DESACTIVADO',
            'Motivo de revocacion correcto.',
        )

        verificar(
            PermisoDashboard.objects.filter(
                pk=permiso.pk
            ).exists(),
            'Registro historico conservado.',
        )

        comprobar_acceso(
            operador,
            dashboard,
            False,
            False,
        )


        # ==================================
        # 6. REACTIVACION
        # ==================================

        seccion(6, 'REACTIVACION DEL PERMISO')

        permiso.activo = True

        guardar_permiso(
            administrador,
            permiso,
        )

        comprobar_cambio(
            permiso,
            Accion.ASIGNACION_PERMISO,
            'activo',
            False,
            True,
        )

        evento = ultimo_evento(
            permiso,
            Accion.ASIGNACION_PERMISO,
        )

        verificar(
            evento.detalles['operacion']
            == 'REACTIVACION',
            'Operacion de reactivacion identificada.',
        )

        verificar(
            evento.detalles['motivo']
            == 'ACCESO_RESTABLECIDO',
            'Motivo de reactivacion correcto.',
        )

        comprobar_acceso(
            operador,
            dashboard,
            True,
            False,
        )


        # ==================================
        # 7. RETIRO DE VISUALIZACION
        # ==================================

        seccion(7, 'RETIRO DE VISUALIZACION')

        permiso.puede_visualizar = False

        guardar_permiso(
            administrador,
            permiso,
        )

        comprobar_cambio(
            permiso,
            Accion.REVOCACION_PERMISO,
            'puede_visualizar',
            True,
            False,
        )

        evento = ultimo_evento(
            permiso,
            Accion.REVOCACION_PERMISO,
        )

        verificar(
            evento.detalles['motivo']
            == 'VISUALIZACION_REVOCADA',
            'Retiro de visualizacion identificado.',
        )

        comprobar_acceso(
            operador,
            dashboard,
            False,
            False,
        )


        # ==================================
        # 8. RESTABLECER VISUALIZACION
        # ==================================

        seccion(8, 'RESTABLECER VISUALIZACION')

        permiso.puede_visualizar = True

        guardar_permiso(
            administrador,
            permiso,
        )

        comprobar_cambio(
            permiso,
            Accion.ASIGNACION_PERMISO,
            'puede_visualizar',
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
        # 9. EXPORTACION SIN VISUALIZACION
        # ==================================

        seccion(9, 'EXPORTACION SIN VISUALIZACION')

        permiso.puede_visualizar = False
        permiso.puede_exportar = True

        comprobar_rechazo(
            administrador,
            permiso,
            'Configuracion incompatible rechazada.',
        )

        comprobar_acceso(
            operador,
            dashboard,
            True,
            False,
        )


        # ==================================
        # 10. PROTEGER USUARIO ASOCIADO
        # ==================================

        seccion(10, 'PROTECCION DEL USUARIO')

        campos = administrador_modelo.get_readonly_fields(
            request_admin,
            permiso,
        )

        verificar(
            'usuario' in campos,
            'Usuario protegido en formulario.',
        )

        permiso.usuario = operador_b

        comprobar_rechazo(
            administrador,
            permiso,
            'Cambio de usuario rechazado.',
        )

        verificar(
            permiso.usuario_id == operador.pk,
            'Usuario original conservado.',
        )


        # ==================================
        # 11. PROTEGER DASHBOARD ASOCIADO
        # ==================================

        seccion(11, 'PROTECCION DEL DASHBOARD')

        verificar(
            'dashboard' in campos,
            'Dashboard protegido en formulario.',
        )

        permiso.dashboard = dashboard_b

        comprobar_rechazo(
            administrador,
            permiso,
            'Cambio de dashboard rechazado.',
        )

        verificar(
            permiso.dashboard_id == dashboard.pk,
            'Dashboard original conservado.',
        )


        # ==================================
        # 12. PERMISOS DUPLICADOS
        # ==================================

        seccion(12, 'PROTECCION CONTRA DUPLICADOS')

        cantidad_antes = PermisoDashboard.objects.count()

        auditoria_antes = EventoAuditoria.objects.count()

        duplicado = PermisoDashboard(
            usuario=operador,
            dashboard=dashboard,
            puede_visualizar=True,
            puede_exportar=False,
            activo=True,
        )

        rechazado = False

        try:

            guardar_permiso(
                administrador,
                duplicado,
                change=False,
            )

        except IntegrityError:

            rechazado = True

        verificar(
            rechazado,
            'Permiso duplicado rechazado por PostgreSQL.',
        )

        verificar(
            PermisoDashboard.objects.count()
            == cantidad_antes,
            'Cantidad de permisos conservada.',
        )

        verificar(
            EventoAuditoria.objects.count()
            == auditoria_antes,
            'Sin auditoria exitosa de duplicado.',
        )


        # ==================================
        # 13. RESTRICCION DE BASE DE DATOS
        # ==================================

        seccion(13, 'RESTRICCION DE POSTGRESQL')

        rechazado = False

        try:

            with transaction.atomic():

                PermisoDashboard.objects.filter(
                    pk=permiso.pk
                ).update(
                    puede_visualizar=False,
                    puede_exportar=True,
                )

        except IntegrityError:

            rechazado = True

        verificar(
            rechazado,
            'PostgreSQL impide exportar sin visualizar.',
        )

        permiso.refresh_from_db()

        verificar(
            permiso.puede_visualizar is True,
            'Visualizacion original conservada.',
        )

        verificar(
            permiso.puede_exportar is False,
            'Exportacion original conservada.',
        )


        # ==================================
        # 14. ADMINISTRADOR DELEGADO
        # ==================================

        seccion(14, 'ADMINISTRADOR NO AUTORIZADO')

        permiso.puede_exportar = True

        comprobar_rechazo(
            delegado,
            permiso,
            'Modificacion por delegado rechazada.',
        )

        nuevo_permiso = PermisoDashboard(
            usuario=operador_b,
            dashboard=dashboard,
            puede_visualizar=True,
            puede_exportar=False,
            activo=True,
        )

        rechazado = False

        try:

            guardar_permiso(
                delegado,
                nuevo_permiso,
                change=False,
            )

        except PermissionDenied:

            rechazado = True

        verificar(
            rechazado,
            'Asignacion por delegado rechazada.',
        )

        verificar(
            not PermisoDashboard.objects.filter(
                usuario=operador_b,
                dashboard=dashboard,
            ).exists(),
            'No se creo permiso no autorizado.',
        )


        # ==================================
        # 15. ELIMINACION FISICA
        # ==================================

        seccion(15, 'ELIMINACION FISICA')

        rechazado = False

        try:

            administrador_modelo.delete_model(
                request_admin,
                permiso,
            )

        except PermissionDenied:

            rechazado = True

        verificar(
            rechazado,
            'Eliminacion individual bloqueada.',
        )

        rechazado = False

        try:

            administrador_modelo.delete_queryset(
                request_admin,
                PermisoDashboard.objects.filter(
                    pk=permiso.pk
                ),
            )

        except PermissionDenied:

            rechazado = True

        verificar(
            rechazado,
            'Eliminacion masiva bloqueada.',
        )

        verificar(
            PermisoDashboard.objects.filter(
                pk=permiso.pk
            ).exists(),
            'Permiso historico conservado.',
        )


        # ==================================
        # 16. GUARDADO SIN CAMBIOS
        # ==================================

        seccion(16, 'GUARDADO SIN CAMBIOS')

        original = estado_permiso(permiso)

        cantidad_antes = eventos(permiso).count()

        guardar_permiso(
            administrador_b,
            permiso,
        )

        verificar(
            estado_permiso(permiso) == original,
            'Registro completo sin modificaciones.',
        )

        verificar(
            eventos(permiso).count()
            == cantidad_antes,
            'Sin eventos innecesarios.',
        )

        verificar(
            permiso.asignado_por_id
            == administrador.pk,
            'Responsable anterior conservado.',
        )

        verificar(
            permiso.fecha_actualizacion
            == original['fecha_actualizacion'],
            'Fecha de actualizacion conservada.',
        )


        # ==================================
        # 17. CAMBIO DE RESPONSABLE
        # ==================================

        seccion(17, 'TRAZABILIDAD DEL RESPONSABLE')

        permiso.puede_exportar = True

        guardar_permiso(
            administrador_b,
            permiso,
        )

        verificar(
            permiso.asignado_por_id
            == administrador_b.pk,
            'Ultimo responsable actualizado.',
        )

        comprobar_cambio(
            permiso,
            Accion.CAMBIO_PERMISOS,
            'asignado_por_id',
            administrador.pk,
            administrador_b.pk,
        )

        evento = ultimo_evento(
            permiso,
            Accion.CAMBIO_PERMISOS,
        )

        verificar(
            evento.usuario_id == administrador_b.pk,
            'Nuevo administrador identificado.',
        )

        verificar(
            evento.detalles['usuario_id']
            == operador.pk,
            'Usuario afectado diferenciado del responsable.',
        )


        # ==================================
        # 18. DASHBOARD INACTIVO
        # ==================================

        seccion(18, 'DASHBOARD INACTIVO')

        original = estado_permiso(permiso)

        dashboard.activo = False

        dashboard.save(
            update_fields=['activo']
        )

        comprobar_acceso(
            operador,
            dashboard,
            False,
            False,
        )

        verificar(
            estado_permiso(permiso) == original,
            'Permiso conservado durante desactivacion.',
        )

        dashboard.activo = True

        dashboard.save(
            update_fields=['activo']
        )

        comprobar_acceso(
            operador,
            dashboard,
            True,
            True,
        )


        # ==================================
        # 19. USUARIO INACTIVO
        # ==================================

        seccion(19, 'USUARIO INACTIVO')

        operador.is_active = False

        operador.save(
            update_fields=['is_active']
        )

        comprobar_acceso(
            operador,
            dashboard,
            False,
            False,
        )

        operador.is_active = True

        operador.save(
            update_fields=['is_active']
        )

        comprobar_acceso(
            operador,
            dashboard,
            True,
            True,
        )


        # ==================================
        # 20. CREACION SIN ACCESO VIGENTE
        # ==================================

        seccion(20, 'CREACION SIN ACCESO VIGENTE')

        permiso_b = PermisoDashboard(
            usuario=operador_b,
            dashboard=dashboard_b,
            puede_visualizar=True,
            puede_exportar=False,
            activo=False,
        )

        guardar_permiso(
            administrador,
            permiso_b,
            change=False,
        )

        evento = ultimo_evento(
            permiso_b,
            Accion.ASIGNACION_PERMISO,
        )

        exigir(
            evento is not None,
            'Creacion de permiso inactivo auditada.',
        )

        verificar(
            evento.detalles['motivo']
            == 'CREACION_SIN_ACCESO_VIGENTE',
            'Motivo de permiso inactivo correcto.',
        )

        comprobar_acceso(
            operador_b,
            dashboard_b,
            False,
            False,
        )


        # ==================================
        # 21. MODIFICAR PERMISO INACTIVO
        # ==================================

        seccion(21, 'MODIFICACION DE PERMISO INACTIVO')

        permiso_b.puede_exportar = True

        guardar_permiso(
            administrador,
            permiso_b,
        )

        comprobar_cambio(
            permiso_b,
            Accion.CAMBIO_PERMISOS,
            'puede_exportar',
            False,
            True,
        )

        comprobar_acceso(
            operador_b,
            dashboard_b,
            False,
            False,
        )


        # ==================================
        # 22. ROLLBACK DE MODIFICACION
        # ==================================

        seccion(22, 'ROLLBACK DE MODIFICACION')

        original = estado_permiso(permiso)

        cantidad_antes = eventos(permiso).count()

        permiso.puede_exportar = False

        revertido = False

        try:

            with patch(
                'auditoria.servicios.EventoAuditoria.objects.create',
                side_effect=DatabaseError(
                    'Fallo simulado de modificacion'
                ),
            ):

                guardar_permiso(
                    administrador,
                    permiso,
                )

        except ErrorAuditoriaObligatoria:

            revertido = True

        permiso.refresh_from_db()

        verificar(
            revertido,
            'Fallo obligatorio detectado.',
        )

        verificar(
            estado_permiso(permiso) == original,
            'Modificacion revertida completamente.',
        )

        verificar(
            eventos(permiso).count()
            == cantidad_antes,
            'Sin eventos parciales.',
        )

        comprobar_acceso(
            operador,
            dashboard,
            True,
            True,
        )


        # ==================================
        # 23. ROLLBACK DE REVOCACION
        # ==================================

        seccion(23, 'ROLLBACK DE REVOCACION')

        permiso.activo = False

        revertido = False

        try:

            with patch(
                'auditoria.servicios.EventoAuditoria.objects.create',
                side_effect=DatabaseError(
                    'Fallo simulado de revocacion'
                ),
            ):

                guardar_permiso(
                    administrador,
                    permiso,
                )

        except ErrorAuditoriaObligatoria:

            revertido = True

        permiso.refresh_from_db()

        verificar(
            revertido,
            'Fallo de revocacion detectado.',
        )

        verificar(
            estado_permiso(permiso) == original,
            'Revocacion revertida.',
        )

        verificar(
            eventos(permiso).count()
            == cantidad_antes,
            'Sin auditoria parcial de revocacion.',
        )

        comprobar_acceso(
            operador,
            dashboard,
            True,
            True,
        )


        # ==================================
        # 24. ROLLBACK DE ASIGNACION
        # ==================================

        seccion(24, 'ROLLBACK DE ASIGNACION')

        cantidad_permisos = (
            PermisoDashboard.objects.count()
        )

        cantidad_eventos = (
            EventoAuditoria.objects.count()
        )

        permiso_fallido = PermisoDashboard(
            usuario=operador_b,
            dashboard=dashboard,
            puede_visualizar=True,
            puede_exportar=True,
            activo=True,
        )

        revertido = False

        try:

            with patch(
                'auditoria.servicios.EventoAuditoria.objects.create',
                side_effect=DatabaseError(
                    'Fallo simulado de asignacion'
                ),
            ):

                guardar_permiso(
                    administrador,
                    permiso_fallido,
                    change=False,
                )

        except ErrorAuditoriaObligatoria:

            revertido = True

        verificar(
            revertido,
            'Fallo de asignacion detectado.',
        )

        verificar(
            not PermisoDashboard.objects.filter(
                usuario=operador_b,
                dashboard=dashboard,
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

        comprobar_acceso(
            operador_b,
            dashboard,
            False,
            False,
        )


        # ==================================
        # 25. INFORMACION SENSIBLE
        # ==================================

        seccion(25, 'PROTECCION DE INFORMACION SENSIBLE')

        contenido = json.dumps(
            list(
                EventoAuditoria.objects.filter(
                    detalles__permiso_id__in=[
                        permiso.pk,
                        permiso_b.pk,
                    ]
                ).values(
                    'descripcion',
                    'detalles',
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
            operador.password not in contenido,
            'Hash del operador excluido.',
        )

        verificar(
            '"password"' not in contenido,
            'Campo password excluido.',
        )

        verificar(
            '"token"' not in contenido,
            'Campo token excluido.',
        )

        verificar(
            '"csrfmiddlewaretoken"' not in contenido,
            'Campo CSRF excluido.',
        )


        # ==================================
        # 26. RECUPERACION DEL SERVICIO
        # ==================================

        seccion(26, 'RECUPERACION DEL SERVICIO')

        permiso.puede_exportar = False

        guardar_permiso(
            administrador,
            permiso,
        )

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

        verificar(
            permiso.asignado_por_id
            == administrador.pk,
            'Responsable actualizado correctamente.',
        )

        print(
            '\nEventos administrativos temporales:',
            eventos(permiso).count()
            + eventos(permiso_b).count(),
        )


    finally:

        # Revertir todos los registros temporales.

        transaction.set_rollback(True)


# ==========================================
# 27. CONSERVACION DE REGISTROS
# ==========================================

seccion(27, 'CONSERVACION DE REGISTROS')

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

print('RESULTADO FINAL DE AUDITORIA DE PERMISOS')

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
