
from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.db import transaction

from auditoria.models import EventoAuditoria

from auditoria.servicios import (
    ErrorAuditoriaObligatoria,
    obtener_estado,
    obtener_cambios,
    registrar_evento_administrativo,
)

from .models import Dashboard, PermisoDashboard


# ==========================================
# CAMPOS AUTORIZADOS PARA AUDITORIA
# ==========================================

CAMPOS_DASHBOARD = (
    'id',
    'codigo',
    'nombre',
    'categoria',
    'orden',
    'activo',
    'icono',
)


CAMPOS_PERMISO = (
    'id',
    'usuario_id',
    'dashboard_id',
    'puede_visualizar',
    'puede_exportar',
    'puede_ver_contactos',
    'activo',
    'asignado_por_id',
)


# ==========================================
# ADMINISTRACION DE DASHBOARDS
# ==========================================

@admin.register(Dashboard)
class DashboardAdmin(admin.ModelAdmin):

    list_display = (
        'nombre',
        'codigo',
        'categoria',
        'orden',
        'activo',
        'fecha_creacion',
    )

    list_filter = (
        'activo',
        'categoria',
    )

    search_fields = (
        'nombre',
        'codigo',
        'descripcion',
        'categoria',
    )

    list_editable = (
        'orden',
        'activo',
    )

    prepopulated_fields = {
        'codigo': ('nombre',),
    }

    readonly_fields = (
        'fecha_creacion',
        'fecha_actualizacion',
    )


    # ======================================
    # CONTROL DE AUTORIZACION
    # ======================================

    def has_add_permission(self, request):

        return (
            request.user.is_superuser
            and super().has_add_permission(request)
        )


    def has_change_permission(
        self,
        request,
        obj=None,
    ):

        return (
            request.user.is_superuser
            and super().has_change_permission(
                request,
                obj,
            )
        )


    def has_delete_permission(
        self,
        request,
        obj=None,
    ):

        return False


    # ======================================
    # PROTEGER EL CODIGO DEL DASHBOARD
    # ======================================

    def get_readonly_fields(
        self,
        request,
        obj=None,
    ):

        campos = tuple(
            super().get_readonly_fields(
                request,
                obj,
            )
        )

        if obj is not None:

            return campos + ('codigo',)

        return campos


    def get_prepopulated_fields(
        self,
        request,
        obj=None,
    ):

        if obj is not None:

            return {}

        return super().get_prepopulated_fields(
            request,
            obj,
        )


    # ======================================
    # PROTEGER LA ELIMINACION FISICA
    # ======================================

    def delete_model(self, request, obj):

        raise PermissionDenied(
            'La eliminación física de dashboards '
            'no está permitida.'
        )


    def delete_queryset(
        self,
        request,
        queryset,
    ):

        raise PermissionDenied(
            'La eliminación masiva de dashboards '
            'no está permitida.'
        )


    # ======================================
    # GUARDADO CON AUDITORIA OBLIGATORIA
    # ======================================

    def save_model(
        self,
        request,
        obj,
        form,
        change,
    ):

        if not request.user.is_superuser:

            raise PermissionDenied(
                'Operación administrativa no autorizada.'
            )

        if not transaction.get_connection().in_atomic_block:

            raise ErrorAuditoriaObligatoria(
                'El guardado del dashboard requiere '
                'una transacción activa.'
            )

        anterior = {}

        descripcion_modificada = False

        if change:

            dashboard_anterior = (
                Dashboard.objects
                .select_for_update()
                .get(pk=obj.pk)
            )

            # Proteger el identificador utilizado
            # por las rutas y permisos del sistema.

            if dashboard_anterior.codigo != obj.codigo:

                raise PermissionDenied(
                    'No está permitido modificar '
                    'el código de un dashboard existente.'
                )

            anterior = obtener_estado(
                dashboard_anterior,
                CAMPOS_DASHBOARD,
            )

            descripcion_modificada = (
                dashboard_anterior.descripcion
                != obj.descripcion
            )


        # ==================================
        # GUARDAR DASHBOARD
        # ==================================

        super().save_model(
            request,
            obj,
            form,
            change,
        )

        obj.refresh_from_db()

        nuevo = obtener_estado(
            obj,
            CAMPOS_DASHBOARD,
        )

        detalles = {
            'dashboard_id': obj.pk,
            'dashboard': obj.codigo,
            'modelo': 'Dashboard',
        }


        # ==================================
        # CREACION DE DASHBOARD
        # ==================================

        if not change:

            registrar_evento_administrativo(
                request=request,
                accion=(
                    EventoAuditoria.Accion
                    .CREACION_DASHBOARD
                ),
                modulo='dashboards',
                recurso=obj.codigo,
                descripcion=(
                    'Dashboard institucional creado.'
                ),
                detalles={
                    **detalles,
                    'operacion': 'CREACION',
                },
                estado_anterior={},
                estado_nuevo=nuevo,
            )

            return


        # ==================================
        # DETECTAR MODIFICACIONES
        # ==================================

        cambios = obtener_cambios(
            anterior,
            nuevo,
        )

        campos_modificados = (
            set(cambios['estado_anterior'])
            | set(cambios['estado_nuevo'])
        )


        # ==================================
        # ACTIVACION O DESACTIVACION
        # ==================================

        if 'activo' in campos_modificados:

            if obj.activo:

                accion = (
                    EventoAuditoria.Accion
                    .ACTIVACION_DASHBOARD
                )

                descripcion_evento = (
                    'Dashboard institucional activado.'
                )

            else:

                accion = (
                    EventoAuditoria.Accion
                    .DESACTIVACION_DASHBOARD
                )

                descripcion_evento = (
                    'Dashboard institucional desactivado.'
                )

            registrar_evento_administrativo(
                request=request,
                accion=accion,
                modulo='dashboards',
                recurso=obj.codigo,
                descripcion=descripcion_evento,
                detalles={
                    **detalles,
                    'operacion': 'CAMBIO_ESTADO',
                },
                estado_anterior={
                    'activo': anterior['activo'],
                },
                estado_nuevo={
                    'activo': nuevo['activo'],
                },
            )

            campos_modificados.discard('activo')


        # ==================================
        # MODIFICACIONES DE CONFIGURACION
        # ==================================

        if campos_modificados or descripcion_modificada:

            registrar_evento_administrativo(
                request=request,
                accion=(
                    EventoAuditoria.Accion
                    .MODIFICACION_DASHBOARD
                ),
                modulo='dashboards',
                recurso=obj.codigo,
                descripcion=(
                    'Configuración del dashboard '
                    'institucional modificada.'
                ),
                detalles={
                    **detalles,
                    'operacion': 'MODIFICACION',
                    'motivo': (
                        'INCLUYE_CAMBIO_DESCRIPCION'
                        if descripcion_modificada
                        else 'ACTUALIZACION_CONFIGURACION'
                    ),
                },
                estado_anterior={
                    campo: anterior[campo]
                    for campo in campos_modificados
                    if campo in anterior
                },
                estado_nuevo={
                    campo: nuevo[campo]
                    for campo in campos_modificados
                    if campo in nuevo
                },
            )


# ==========================================
# ADMINISTRACION DE PERMISOS
# ==========================================

@admin.register(PermisoDashboard)
class PermisoDashboardAdmin(admin.ModelAdmin):

    list_display = (
        'usuario',
        'dashboard',
        'puede_visualizar',
        'puede_exportar',
        'puede_ver_contactos',
        'activo',
        'asignado_por',
        'fecha_asignacion',
    )

    list_filter = (
        'dashboard',
        'puede_visualizar',
        'puede_exportar',
        'puede_ver_contactos',
        'activo',
    )

    search_fields = (
        'usuario__username',
        'usuario__first_name',
        'usuario__last_name',
        'dashboard__nombre',
    )

    autocomplete_fields = (
        'usuario',
        'dashboard',
    )

    readonly_fields = (
        'asignado_por',
        'fecha_asignacion',
        'fecha_actualizacion',
    )

    list_select_related = (
        'usuario',
        'dashboard',
        'asignado_por',
    )


    # ======================================
    # CONTROL DE AUTORIZACION
    # ======================================

    def has_add_permission(self, request):

        return (
            request.user.is_superuser
            and super().has_add_permission(request)
        )


    def has_change_permission(
        self,
        request,
        obj=None,
    ):

        return (
            request.user.is_superuser
            and super().has_change_permission(
                request,
                obj,
            )
        )


    def has_delete_permission(
        self,
        request,
        obj=None,
    ):

        return False


    # ======================================
    # PROTEGER USUARIO Y DASHBOARD
    # ======================================

    def get_readonly_fields(
        self,
        request,
        obj=None,
    ):

        campos = tuple(
            super().get_readonly_fields(
                request,
                obj,
            )
        )

        if obj is not None:

            return campos + (
                'usuario',
                'dashboard',
            )

        return campos


    # ======================================
    # PROTEGER ELIMINACION FISICA
    # ======================================

    def delete_model(self, request, obj):

        raise PermissionDenied(
            'La eliminación física de permisos '
            'no está permitida.'
        )


    def delete_queryset(
        self,
        request,
        queryset,
    ):

        raise PermissionDenied(
            'La eliminación masiva de permisos '
            'no está permitida.'
        )


    # ======================================
    # DETERMINAR VIGENCIA DEL PERMISO
    # ======================================

    @staticmethod
    def tiene_acceso_asignado(estado):

        return bool(
            estado.get('activo', False)
            and estado.get(
                'puede_visualizar',
                False,
            )
        )


    # ======================================
    # GUARDADO CON AUDITORIA OBLIGATORIA
    # ======================================

    def save_model(
        self,
        request,
        obj,
        form,
        change,
    ):

        if not request.user.is_superuser:

            raise PermissionDenied(
                'No está autorizado para '
                'administrar permisos.'
            )

        if not transaction.get_connection().in_atomic_block:

            raise ErrorAuditoriaObligatoria(
                'La administración de permisos '
                'requiere una transacción activa.'
            )


        # ==================================
        # VALIDAR REGLAS DE SEGURIDAD
        # ==================================

        if (
            obj.puede_exportar
            and not obj.puede_visualizar
        ):

            raise PermissionDenied(
                'No se puede autorizar la exportación '
                'sin autorización de visualización.'
            )


        if (
            obj.puede_ver_contactos
            and not obj.puede_visualizar
        ):

            raise PermissionDenied(
                'No se puede autorizar datos de contacto '
                'sin permiso de visualizacion.'
            )

        # ==================================
        # OBTENER ESTADO ANTERIOR
        # ==================================

        anterior = {}

        if change:

            permiso_anterior = (
                PermisoDashboard.objects
                .select_for_update()
                .get(pk=obj.pk)
            )

            if (
                permiso_anterior.usuario_id
                != obj.usuario_id
            ):

                raise PermissionDenied(
                    'No está permitido cambiar '
                    'el usuario de un permiso existente.'
                )

            if (
                permiso_anterior.dashboard_id
                != obj.dashboard_id
            ):

                raise PermissionDenied(
                    'No está permitido cambiar '
                    'el dashboard de un permiso existente.'
                )

            anterior = obtener_estado(
                permiso_anterior,
                CAMPOS_PERMISO,
            )


            # ==============================
            # DETECTAR CAMBIOS REALES
            # ==============================

            campos_configuracion = (
                'puede_visualizar',
                'puede_exportar',
                'puede_ver_contactos',
                'activo',
            )

            existe_cambio = any(
                getattr(permiso_anterior, campo)
                != getattr(obj, campo)
                for campo in campos_configuracion
            )

            if not existe_cambio:

                obj.refresh_from_db()

                return


        # ==================================
        # IDENTIFICAR RESPONSABLE
        # ==================================

        obj.asignado_por = request.user


        # ==================================
        # GUARDAR PERMISO
        # ==================================

        super().save_model(
            request,
            obj,
            form,
            change,
        )

        obj.refresh_from_db()


        # ==================================
        # OBTENER ESTADO NUEVO
        # ==================================

        nuevo = obtener_estado(
            obj,
            CAMPOS_PERMISO,
        )

        acceso_anterior = (
            self.tiene_acceso_asignado(
                anterior
            )
        )

        acceso_nuevo = (
            self.tiene_acceso_asignado(
                nuevo
            )
        )


        # ==================================
        # INFORMACION DEL PERMISO
        # ==================================

        detalles = {
            'permiso_id': obj.pk,
            'usuario_id': obj.usuario_id,
            'usuario_afectado': (
                obj.usuario.get_username()
            ),
            'dashboard_id': obj.dashboard_id,
            'dashboard': obj.dashboard.codigo,
            'modelo': 'PermisoDashboard',
            'permiso_visualizar': (
                obj.puede_visualizar
            ),
            'permiso_exportar': (
                obj.puede_exportar
            ),
            'permiso_contactos': (
                obj.puede_ver_contactos
            ),
        }


        # ==================================
        # CLASIFICAR EVENTO ADMINISTRATIVO
        # ==================================

        if not change:

            accion = (
                EventoAuditoria.Accion
                .ASIGNACION_PERMISO
            )

            operacion = 'CREACION'

            motivo = (
                'ASIGNACION_INICIAL'
                if acceso_nuevo
                else 'CREACION_SIN_ACCESO_VIGENTE'
            )

            descripcion_evento = (
                'Registro de permiso de dashboard creado.'
            )


        elif acceso_anterior and not acceso_nuevo:

            accion = (
                EventoAuditoria.Accion
                .REVOCACION_PERMISO
            )

            operacion = 'REVOCACION'

            motivo = (
                'PERMISO_DESACTIVADO'
                if not obj.activo
                else 'VISUALIZACION_REVOCADA'
            )

            descripcion_evento = (
                'Acceso asignado al dashboard revocado.'
            )


        elif not acceso_anterior and acceso_nuevo:

            accion = (
                EventoAuditoria.Accion
                .ASIGNACION_PERMISO
            )

            operacion = 'REACTIVACION'

            motivo = 'ACCESO_RESTABLECIDO'

            descripcion_evento = (
                'Acceso asignado al dashboard restablecido.'
            )


        else:

            accion = (
                EventoAuditoria.Accion
                .CAMBIO_PERMISOS
            )

            operacion = 'MODIFICACION'

            motivo = 'ACTUALIZACION_PERMISOS'

            descripcion_evento = (
                'Configuración de permisos '
                'del dashboard modificada.'
            )


        # ==================================
        # REGISTRAR AUDITORIA OBLIGATORIA
        # ==================================

        registrar_evento_administrativo(
            request=request,
            accion=accion,
            modulo='dashboards',
            recurso=obj.dashboard.codigo,
            descripcion=descripcion_evento,
            detalles={
                **detalles,
                'operacion': operacion,
                'motivo': motivo,
            },
            estado_anterior=anterior,
            estado_nuevo=nuevo,
        )
