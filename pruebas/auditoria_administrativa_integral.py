
import json

from uuid import uuid4
from unittest.mock import patch

from django.conf import settings
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import transaction, DatabaseError
from django.test import RequestFactory
from django.urls import get_resolver

from dashboards.models import (
    Dashboard,
    PermisoDashboard,
)

from dashboards.permisos import (
    puede_visualizar_dashboard,
    puede_exportar_dashboard,
    obtener_dashboards_autorizados,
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
IP_PRUEBA = '192.0.2.252'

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

    print('\n' + '=' * 70)
    print(f'{numero}. {titulo}')
    print('=' * 70)


def solicitud(usuario, ruta):

    request = RequestFactory().post(
        ruta,
        REMOTE_ADDR=IP_PRUEBA,
        HTTP_USER_AGENT='Prueba Integral Auditoria BI',
    )

    request.user = usuario

    return request

class FormularioPrueba:

    def __init__(self, instance):

        self.instance = instance

    def save_m2m(self):

        pass


def guardar_usuario(actor, usuario, change=True):

    request = solicitud(
        actor,
        '/admin/usuarios/usuario/',
    )

    form = FormularioPrueba(
        instance=usuario,
    )

    with transaction.atomic():

        admin_usuario.save_model(
            request,
            usuario,
            form,
            change,
        )

        admin_usuario.save_related(
            request,
            form,
            [],
            change,
        )

    usuario.refresh_from_db()

    return usuario


def guardar_dashboard(actor, dashboard, change=True):

    request = solicitud(
        actor,
        '/admin/dashboards/dashboard/',
    )

    with transaction.atomic():

        admin_dashboard.save_model(
            request,
            dashboard,
            None,
            change,
        )

    dashboard.refresh_from_db()

    return dashboard


def guardar_permiso(actor, permiso, change=True):

    request = solicitud(
        actor,
        '/admin/dashboards/permisodashboard/',
    )

    with transaction.atomic():

        admin_permiso.save_model(
            request,
            permiso,
            None,
            change,
        )

    permiso.refresh_from_db()

    return permiso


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

    verificar(
        obtener_dashboards_autorizados(
            usuario
        ).filter(
            pk=dashboard.pk
        ).exists() == visualizar,
        'Listado de dashboards coherente con permisos.',
    )


def comprobar_evento(
    actor,
    accion,
    modulo,
    detalles,
):

    evento = EventoAuditoria.objects.filter(
        usuario=actor,
        accion=accion,
        modulo=modulo,
        **{
            f'detalles__{campo}': valor
            for campo, valor in detalles.items()
        },
    ).order_by('-pk').first()

    exigir(
        evento is not None,
        f'Evento {accion} registrado.',
    )

    verificar(
        evento.resultado
        == EventoAuditoria.Resultado.EXITOSO,
        'Resultado exitoso registrado.',
    )

    verificar(
        evento.direccion_ip == IP_PRUEBA,
        'Direccion IP correcta.',
    )

    verificar(
        evento.metodo_http == 'POST',
        'Metodo administrativo registrado.',
    )

    verificar(
        evento.nombre_usuario == actor.username,
        'Responsable identificado.',
    )

    return evento


def estado(objeto):

    return type(objeto).objects.filter(
        pk=objeto.pk
    ).values().get()


# ==========================================
# VALIDACIONES PREVIAS
# ==========================================

if not settings.DEBUG:

    raise RuntimeError(
        'Ejecutar solamente en el entorno local.'
    )


get_resolver().url_patterns

admin_usuario = admin.site._registry.get(
    Usuario
)

admin_dashboard = admin.site._registry.get(
    Dashboard
)

admin_permiso = admin.site._registry.get(
    PermisoDashboard
)

if any(
    componente is None
    for componente in (
        admin_usuario,
        admin_dashboard,
        admin_permiso,
    )
):

    raise RuntimeError(
        'Administradores Django no registrados.'
    )


MODELOS_CONTROLADOS = (
    Usuario,
    Dashboard,
    PermisoDashboard,
    EventoAuditoria,
)

registros_originales = {
    modelo._meta.label: list(
        modelo.objects.order_by('pk').values()
    )
    for modelo in MODELOS_CONTROLADOS
}


print('\n' + '=' * 70)
print('PRUEBAS INTEGRALES DE AUDITORIA ADMINISTRATIVA')
print('PLATAFORMA BI INSTITUCIONAL')
print('=' * 70)


# ==========================================
# TRANSACCION GENERAL DE PRUEBAS
# ==========================================

with transaction.atomic():

    try:

        # ==================================
        # 1. PREPARAR ADMINISTRADORES
        # ==================================

        seccion(1, 'PREPARACION DEL ENTORNO')

        administrador = Usuario.objects.create_superuser(
            username=f'integral_admin_{IDENTIFICADOR}',
            email='',
            password=PASSWORD,
            rol=Usuario.Rol.ADMINISTRADOR,
            debe_cambiar_password=False,
        )

        administrador_b = Usuario.objects.create_superuser(
            username=f'integral_admin_b_{IDENTIFICADOR}',
            email='',
            password=PASSWORD,
            rol=Usuario.Rol.ADMINISTRADOR,
            debe_cambiar_password=False,
        )

        verificar(
            administrador.is_superuser,
            'Administrador principal creado.',
        )

        verificar(
            administrador_b.is_superuser,
            'Administrador secundario creado.',
        )


        # ==================================
        # 2. CREACION AUDITADA DE USUARIO
        # ==================================

        seccion(2, 'CREACION AUDITADA DE USUARIO')

        operador = Usuario(
            username=f'integral_operador_{IDENTIFICADOR}',
            first_name='Operador',
            last_name='Temporal',
            rol=Usuario.Rol.OPERADOR,
            is_active=True,
            debe_cambiar_password=False,
        )

        operador.set_password(PASSWORD)

        guardar_usuario(
            administrador,
            operador,
            change=False,
        )

        verificar(
            operador.pk is not None,
            'Usuario creado.',
        )

        verificar(
            operador.debe_cambiar_password,
            'Cambio obligatorio de password activado.',
        )

        comprobar_evento(
            administrador,
            Accion.CREACION_USUARIO,
            'usuarios',
            {
                'usuario_id': operador.pk,
            },
        )


        # ==================================
        # 3. CREACION AUDITADA DE DASHBOARD
        # ==================================

        seccion(3, 'CREACION AUDITADA DE DASHBOARD')

        dashboard = Dashboard(
            codigo=f'integral-bi-{IDENTIFICADOR}',
            nombre='Dashboard Integral Temporal',
            categoria='Pruebas Integrales',
            orden=100,
            activo=True,
        )

        guardar_dashboard(
            administrador,
            dashboard,
            change=False,
        )

        comprobar_evento(
            administrador,
            Accion.CREACION_DASHBOARD,
            'dashboards',
            {
                'dashboard_id': dashboard.pk,
            },
        )

        comprobar_acceso(
            operador,
            dashboard,
            False,
            False,
        )


        # ==================================
        # 4. ASIGNACION AUDITADA
        # ==================================

        seccion(4, 'ASIGNACION AUDITADA DE PERMISOS')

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

        comprobar_evento(
            administrador,
            Accion.ASIGNACION_PERMISO,
            'dashboards',
            {
                'permiso_id': permiso.pk,
                'usuario_id': operador.pk,
                'dashboard_id': dashboard.pk,
            },
        )

        comprobar_acceso(
            operador,
            dashboard,
            True,
            False,
        )


        # ==================================
        # 5. AUTORIZAR EXPORTACION
        # ==================================

        seccion(5, 'AUTORIZACION DE EXPORTACION')

        permiso.puede_exportar = True

        guardar_permiso(
            administrador_b,
            permiso,
        )

        evento = comprobar_evento(
            administrador_b,
            Accion.CAMBIO_PERMISOS,
            'dashboards',
            {
                'permiso_id': permiso.pk,
            },
        )

        verificar(
            evento.detalles['estado_anterior'][
                'puede_exportar'
            ] is False,
            'Estado anterior correcto.',
        )

        verificar(
            evento.detalles['estado_nuevo'][
                'puede_exportar'
            ] is True,
            'Estado nuevo correcto.',
        )

        verificar(
            permiso.asignado_por_id
            == administrador_b.pk,
            'Ultimo responsable identificado.',
        )

        comprobar_acceso(
            operador,
            dashboard,
            True,
            True,
        )


        # ==================================
        # 6. MODIFICACION DE USUARIO
        # ==================================

        seccion(6, 'MODIFICACION DE USUARIO')

        operador.cargo = 'Analista BI Temporal'
        operador.unidad = 'Unidad Temporal'

        guardar_usuario(
            administrador,
            operador,
        )

        comprobar_evento(
            administrador,
            Accion.MODIFICACION_USUARIO,
            'usuarios',
            {
                'usuario_id': operador.pk,
            },
        )

        verificar(
            operador.cargo == 'Analista BI Temporal',
            'Cargo actualizado.',
        )

        comprobar_acceso(
            operador,
            dashboard,
            True,
            True,
        )


        # ==================================
        # 7. MODIFICACION DE DASHBOARD
        # ==================================

        seccion(7, 'MODIFICACION DE DASHBOARD')

        dashboard.nombre = 'Dashboard Integral Modificado'
        dashboard.orden = 200

        guardar_dashboard(
            administrador_b,
            dashboard,
        )

        comprobar_evento(
            administrador_b,
            Accion.MODIFICACION_DASHBOARD,
            'dashboards',
            {
                'dashboard_id': dashboard.pk,
            },
        )

        comprobar_acceso(
            operador,
            dashboard,
            True,
            True,
        )


        # ==================================
        # 8. DESACTIVACION DE USUARIO
        # ==================================

        seccion(8, 'DESACTIVACION DE USUARIO')

        permiso_original = estado(permiso)

        operador.is_active = False

        guardar_usuario(
            administrador,
            operador,
        )

        comprobar_evento(
            administrador,
            Accion.DESACTIVACION_USUARIO,
            'usuarios',
            {
                'usuario_id': operador.pk,
            },
        )

        comprobar_acceso(
            operador,
            dashboard,
            False,
            False,
        )

        verificar(
            estado(permiso) == permiso_original,
            'Permiso historico conservado.',
        )


        # ==================================
        # 9. REACTIVACION DE USUARIO
        # ==================================

        seccion(9, 'REACTIVACION DE USUARIO')

        operador.is_active = True

        guardar_usuario(
            administrador,
            operador,
        )

        comprobar_evento(
            administrador,
            Accion.ACTIVACION_USUARIO,
            'usuarios',
            {
                'usuario_id': operador.pk,
            },
        )

        comprobar_acceso(
            operador,
            dashboard,
            True,
            True,
        )


        # ==================================
        # 10. DESACTIVACION DE DASHBOARD
        # ==================================

        seccion(10, 'DESACTIVACION DE DASHBOARD')

        dashboard.activo = False

        guardar_dashboard(
            administrador_b,
            dashboard,
        )

        comprobar_evento(
            administrador_b,
            Accion.DESACTIVACION_DASHBOARD,
            'dashboards',
            {
                'dashboard_id': dashboard.pk,
            },
        )

        comprobar_acceso(
            operador,
            dashboard,
            False,
            False,
        )

        verificar(
            estado(permiso) == permiso_original,
            'Permiso conservado durante desactivacion.',
        )


        # ==================================
        # 11. REACTIVACION DE DASHBOARD
        # ==================================

        seccion(11, 'REACTIVACION DE DASHBOARD')

        dashboard.activo = True

        guardar_dashboard(
            administrador_b,
            dashboard,
        )

        comprobar_evento(
            administrador_b,
            Accion.ACTIVACION_DASHBOARD,
            'dashboards',
            {
                'dashboard_id': dashboard.pk,
            },
        )

        comprobar_acceso(
            operador,
            dashboard,
            True,
            True,
        )


        # ==================================
        # 12. REVOCACION DE PERMISO
        # ==================================

        seccion(12, 'REVOCACION DE PERMISO')

        permiso.activo = False

        guardar_permiso(
            administrador,
            permiso,
        )

        comprobar_evento(
            administrador,
            Accion.REVOCACION_PERMISO,
            'dashboards',
            {
                'permiso_id': permiso.pk,
            },
        )

        comprobar_acceso(
            operador,
            dashboard,
            False,
            False,
        )

        verificar(
            operador.is_active,
            'Usuario permanece activo.',
        )

        verificar(
            dashboard.activo,
            'Dashboard permanece activo.',
        )


        # ==================================
        # 13. REACTIVACION DE PERMISO
        # ==================================

        seccion(13, 'REACTIVACION DE PERMISO')

        permiso.activo = True

        guardar_permiso(
            administrador_b,
            permiso,
        )

        comprobar_evento(
            administrador_b,
            Accion.ASIGNACION_PERMISO,
            'dashboards',
            {
                'permiso_id': permiso.pk,
                'operacion': 'REACTIVACION',
            },
        )

        comprobar_acceso(
            operador,
            dashboard,
            True,
            True,
        )


        # ==================================
        # 14. PROTECCION ADMINISTRATIVA
        # ==================================

        seccion(14, 'PROTECCION ADMINISTRATIVA')

        request_operador = solicitud(
            operador,
            '/admin/',
        )

        request_admin = solicitud(
            administrador,
            '/admin/',
        )

        for componente, nombre in (
            (admin_usuario, 'Usuarios'),
            (admin_dashboard, 'Dashboards'),
            (admin_permiso, 'Permisos'),
        ):

            verificar(
                not componente.has_add_permission(
                    request_operador
                ),
                f'{nombre}: creacion no autorizada bloqueada.',
            )

            verificar(
                not componente.has_change_permission(
                    request_operador
                ),
                f'{nombre}: modificacion no autorizada bloqueada.',
            )

            verificar(
                not componente.has_delete_permission(
                    request_admin
                ),
                f'{nombre}: eliminacion fisica bloqueada.',
            )


        # ==================================
        # 15. ROLLBACK MULTICOMPONENTE
        # ==================================

        seccion(15, 'ROLLBACK MULTICOMPONENTE')

        usuario_antes = estado(operador)
        dashboard_antes = estado(dashboard)
        permiso_antes = estado(permiso)

        eventos_antes = list(
            EventoAuditoria.objects.order_by(
                'pk'
            ).values()
        )

        crear_evento_original = (
            EventoAuditoria.objects.create
        )

        llamadas = [0]

        def crear_evento_controlado(*args, **kwargs):

            llamadas[0] += 1

            if llamadas[0] == 3:

                raise DatabaseError(
                    'Fallo integral simulado'
                )

            return crear_evento_original(
                *args,
                **kwargs,
            )

        revertido = False

        try:

            with transaction.atomic():

                with patch(
                    'auditoria.servicios.EventoAuditoria.objects.create',
                    side_effect=crear_evento_controlado,
                ):

                    operador.cargo = 'Cambio revertido'

                    guardar_usuario(
                        administrador,
                        operador,
                    )

                    dashboard.nombre = 'Dashboard revertido'

                    guardar_dashboard(
                        administrador,
                        dashboard,
                    )

                    permiso.activo = False

                    guardar_permiso(
                        administrador,
                        permiso,
                    )

        except ErrorAuditoriaObligatoria:

            revertido = True

        operador.refresh_from_db()
        dashboard.refresh_from_db()
        permiso.refresh_from_db()

        verificar(
            llamadas[0] == 3,
            'Fallo provocado en el tercer evento.',
        )

        verificar(
            revertido,
            'Error obligatorio detectado.',
        )

        verificar(
            estado(operador) == usuario_antes,
            'Modificacion de usuario revertida.',
        )

        verificar(
            estado(dashboard) == dashboard_antes,
            'Modificacion de dashboard revertida.',
        )

        verificar(
            estado(permiso) == permiso_antes,
            'Modificacion de permiso revertida.',
        )

        verificar(
            list(
                EventoAuditoria.objects.order_by(
                    'pk'
                ).values()
            ) == eventos_antes,
            'Eventos parciales revertidos.',
        )

        comprobar_acceso(
            operador,
            dashboard,
            True,
            True,
        )


        # ==================================
        # 16. RECUPERACION DEL SERVICIO
        # ==================================

        seccion(16, 'RECUPERACION DEL SERVICIO')

        permiso.puede_exportar = False

        guardar_permiso(
            administrador,
            permiso,
        )

        comprobar_evento(
            administrador,
            Accion.CAMBIO_PERMISOS,
            'dashboards',
            {
                'permiso_id': permiso.pk,
            },
        )

        comprobar_acceso(
            operador,
            dashboard,
            True,
            False,
        )


        # ==================================
        # 17. TRAZABILIDAD CENTRALIZADA
        # ==================================

        seccion(17, 'TRAZABILIDAD CENTRALIZADA')

        eventos_temporales = EventoAuditoria.objects.filter(
            usuario_id__in=[
                administrador.pk,
                administrador_b.pk,
            ]
        )

        acciones_esperadas = {
            Accion.CREACION_USUARIO,
            Accion.MODIFICACION_USUARIO,
            Accion.ACTIVACION_USUARIO,
            Accion.DESACTIVACION_USUARIO,
            Accion.CREACION_DASHBOARD,
            Accion.MODIFICACION_DASHBOARD,
            Accion.ACTIVACION_DASHBOARD,
            Accion.DESACTIVACION_DASHBOARD,
            Accion.ASIGNACION_PERMISO,
            Accion.REVOCACION_PERMISO,
            Accion.CAMBIO_PERMISOS,
        }

        acciones_registradas = set(
            eventos_temporales.values_list(
                'accion',
                flat=True,
            )
        )

        for accion in sorted(acciones_esperadas):

            verificar(
                accion in acciones_registradas,
                f'Accion centralizada: {accion}.',
            )

        verificar(
            eventos_temporales.filter(
                modulo='usuarios'
            ).exists(),
            'Modulo usuarios integrado.',
        )

        verificar(
            eventos_temporales.filter(
                modulo='dashboards'
            ).exists(),
            'Modulo dashboards integrado.',
        )

        verificar(
            not eventos_temporales.exclude(
                direccion_ip=IP_PRUEBA
            ).exists(),
            'Direccion IP consistente.',
        )

        verificar(
            not eventos_temporales.exclude(
                resultado=EventoAuditoria.Resultado.EXITOSO
            ).exists(),
            'Resultados administrativos consistentes.',
        )


        # ==================================
        # 18. PROTECCION DE DATOS SENSIBLES
        # ==================================

        seccion(18, 'PROTECCION DE DATOS SENSIBLES')

        contenido = json.dumps(
            list(
                eventos_temporales.values(
                    'detalles',
                    'descripcion',
                    'ruta',
                    'nombre_usuario',
                    'agente_usuario',
                )
            ),
            ensure_ascii=False,
        )

        for secreto, etiqueta in (
            (PASSWORD, 'Password'),
            (administrador.password, 'Hash administrador'),
            (administrador_b.password, 'Hash administrador B'),
            (operador.password, 'Hash operador'),
            ('"password"', 'Campo password'),
            ('"token"', 'Campo token'),
            ('"csrfmiddlewaretoken"', 'Campo CSRF'),
        ):

            verificar(
                secreto not in contenido,
                f'{etiqueta} excluido de auditoria.',
            )


        # ==================================
        # 19. RESUMEN DE EVENTOS
        # ==================================

        seccion(19, 'RESUMEN DE EVENTOS TEMPORALES')

        from django.db.models import Count

        resumen = (
            eventos_temporales
            .values('modulo', 'accion')
            .annotate(total=Count('pk'))
            .order_by('modulo', 'accion')
        )

        for registro in resumen:

            print(
                f"{registro['modulo']:15} "
                f"{registro['accion']:30} "
                f"{registro['total']}"
            )

        print(
            '\nTotal de eventos temporales:',
            eventos_temporales.count(),
        )


    finally:

        # Revertir toda la bateria de pruebas.

        transaction.set_rollback(True)


# ==========================================
# 20. CONSERVACION DE REGISTROS
# ==========================================

seccion(20, 'CONSERVACION DE REGISTROS')

for modelo in MODELOS_CONTROLADOS:

    etiqueta = modelo._meta.label

    actuales = list(
        modelo.objects.order_by('pk').values()
    )

    verificar(
        actuales == registros_originales[etiqueta],
        f'{etiqueta}: registros originales intactos.',
    )

    print(
        f'    Registros conservados: {len(actuales)}'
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

print('\n' + '=' * 70)

print('RESULTADO FINAL DE AUDITORIA ADMINISTRATIVA INTEGRAL')

print('=' * 70)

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
    print('Auditoria administrativa integrada.')
    print('Registros temporales revertidos.')

print('=' * 70)
