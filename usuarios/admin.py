
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.core.exceptions import PermissionDenied
from django.db import transaction

from auditoria.models import EventoAuditoria

from auditoria.servicios import (
    obtener_estado,
    obtener_cambios,
    registrar_evento_administrativo,
)

from .models import Usuario


# ==========================================
# CAMPOS AUTORIZADOS PARA AUDITORIA
# ==========================================

CAMPOS_USUARIO = (
    'id',
    'username',
    'first_name',
    'last_name',
    'rol',
    'cargo',
    'unidad',
    'is_active',
    'is_staff',
    'is_superuser',
    'debe_cambiar_password',
    'groups',
    'user_permissions',
)


# ==========================================
# ADMINISTRACION DE USUARIOS
# ==========================================

@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):

    list_display = (
        'username',
        'first_name',
        'last_name',
        'email',
        'rol',
        'unidad',
        'is_active',
    )

    list_filter = (
        'rol',
        'is_active',
        'is_staff',
        'unidad',
    )

    search_fields = (
        'username',
        'first_name',
        'last_name',
        'email',
        'unidad',
    )

    fieldsets = UserAdmin.fieldsets + (
        (
            'Información institucional',
            {
                'fields': (
                    'rol',
                    'cargo',
                    'unidad',
                    'debe_cambiar_password',
                )
            }
        ),
    )

    add_fieldsets = UserAdmin.add_fieldsets + (
        (
            'Información institucional',
            {
                'fields': (
                    'first_name',
                    'last_name',
                    'email',
                    'rol',
                    'cargo',
                    'unidad',
                    'debe_cambiar_password',
                )
            }
        ),
    )


    # ======================================
    # PROTEGER LA ELIMINACION DE USUARIOS
    # ======================================

    def has_delete_permission(
        self,
        request,
        obj=None,
    ):

        return False


    def delete_model(self, request, obj):

        raise PermissionDenied(
            'La eliminación física de usuarios '
            'no está permitida.'
        )


    def delete_queryset(self, request, queryset):

        raise PermissionDenied(
            'La eliminación masiva de usuarios '
            'no está permitida.'
        )


    # ======================================
    # CONTROL DE PRIVILEGIOS ADMINISTRATIVOS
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


    # ======================================
    # GUARDAR ESTADO ANTERIOR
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

        request._auditoria_usuario_anterior = {}

        request._auditoria_password_modificado = False

        request._auditoria_email_modificado = False

        if change:

            anterior = (
                Usuario.objects
                .select_for_update()
                .get(pk=obj.pk)
            )

            request._auditoria_usuario_anterior = (
                obtener_estado(
                    anterior,
                    CAMPOS_USUARIO,
                )
            )

            # Comparar internamente sin almacenar
            # contraseñas ni hashes en auditoría.

            request._auditoria_password_modificado = (
                anterior.password != obj.password
            )

            request._auditoria_email_modificado = (
                anterior.email != obj.email
            )

            if request._auditoria_password_modificado:

                obj.debe_cambiar_password = True

        else:

            # Los usuarios nuevos deben cambiar
            # su contraseña al iniciar sesión.

            obj.debe_cambiar_password = True

        super().save_model(
            request,
            obj,
            form,
            change,
        )


    # ======================================
    # REGISTRAR AUDITORIA DESPUES DE GUARDAR
    # RELACIONES, GRUPOS Y PERMISOS
    # ======================================

    def save_related(
        self,
        request,
        form,
        formsets,
        change,
    ):

        super().save_related(
            request,
            form,
            formsets,
            change,
        )

        usuario = Usuario.objects.get(
            pk=form.instance.pk
        )

        anterior = getattr(
            request,
            '_auditoria_usuario_anterior',
            {},
        )

        nuevo = obtener_estado(
            usuario,
            CAMPOS_USUARIO,
        )

        detalles = {
            'usuario_id': usuario.pk,
            'usuario_afectado': usuario.username,
            'modelo': 'Usuario',
        }


        # ==================================
        # CREACION DE USUARIO
        # ==================================

        if not change:

            registrar_evento_administrativo(
                request=request,
                accion=(
                    EventoAuditoria.Accion
                    .CREACION_USUARIO
                ),
                modulo='usuarios',
                recurso='administracion_usuarios',
                descripcion=(
                    'Usuario institucional creado.'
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

        if 'is_active' in campos_modificados:

            if usuario.is_active:

                accion = (
                    EventoAuditoria.Accion
                    .ACTIVACION_USUARIO
                )

                descripcion = (
                    'Usuario institucional activado.'
                )

            else:

                accion = (
                    EventoAuditoria.Accion
                    .DESACTIVACION_USUARIO
                )

                descripcion = (
                    'Usuario institucional desactivado.'
                )

            registrar_evento_administrativo(
                request=request,
                accion=accion,
                modulo='usuarios',
                recurso='administracion_usuarios',
                descripcion=descripcion,
                detalles=detalles,
                estado_anterior={
                    'is_active': anterior['is_active'],
                },
                estado_nuevo={
                    'is_active': nuevo['is_active'],
                },
            )

            campos_modificados.discard('is_active')


        # ==================================
        # CAMBIO DE ROL
        # ==================================

        if 'rol' in campos_modificados:

            registrar_evento_administrativo(
                request=request,
                accion=(
                    EventoAuditoria.Accion.CAMBIO_ROL
                ),
                modulo='usuarios',
                recurso='administracion_usuarios',
                descripcion=(
                    'Rol institucional modificado.'
                ),
                detalles=detalles,
                estado_anterior={
                    'rol': anterior['rol'],
                },
                estado_nuevo={
                    'rol': nuevo['rol'],
                },
            )

            campos_modificados.discard('rol')


        # ==================================
        # CAMBIOS DE PRIVILEGIOS
        # ==================================

        campos_privilegios = {
            'is_staff',
            'is_superuser',
            'groups',
            'user_permissions',
        }

        privilegios_modificados = (
            campos_modificados
            & campos_privilegios
        )

        if privilegios_modificados:

            registrar_evento_administrativo(
                request=request,
                accion=(
                    EventoAuditoria.Accion
                    .CAMBIO_PERMISOS
                ),
                modulo='usuarios',
                recurso='privilegios_administrativos',
                descripcion=(
                    'Privilegios del usuario modificados.'
                ),
                detalles=detalles,
                estado_anterior={
                    campo: anterior[campo]
                    for campo in privilegios_modificados
                    if campo in anterior
                },
                estado_nuevo={
                    campo: nuevo[campo]
                    for campo in privilegios_modificados
                    if campo in nuevo
                },
            )

            campos_modificados -= (
                privilegios_modificados
            )


        # ==================================
        # RESTABLECIMIENTO DE PASSWORD
        # ==================================

        if getattr(
            request,
            '_auditoria_password_modificado',
            False,
        ):

            registrar_evento_administrativo(
                request=request,
                accion=(
                    EventoAuditoria.Accion
                    .RESTABLECIMIENTO_PASSWORD
                ),
                modulo='usuarios',
                recurso='seguridad_cuenta',
                descripcion=(
                    'Contraseña restablecida '
                    'administrativamente.'
                ),
                detalles={
                    **detalles,
                    'motivo': 'RESTABLECIMIENTO_ADMIN',
                },
                estado_anterior={
                    'debe_cambiar_password': (
                        anterior['debe_cambiar_password']
                    ),
                },
                estado_nuevo={
                    'debe_cambiar_password': True,
                },
            )

            campos_modificados.discard(
                'debe_cambiar_password'
            )


        # ==================================
        # OTRAS MODIFICACIONES
        # ==================================

        email_modificado = getattr(
            request,
            '_auditoria_email_modificado',
            False,
        )

        if campos_modificados or email_modificado:

            registrar_evento_administrativo(
                request=request,
                accion=(
                    EventoAuditoria.Accion
                    .MODIFICACION_USUARIO
                ),
                modulo='usuarios',
                recurso='administracion_usuarios',
                descripcion=(
                    'Datos institucionales del usuario '
                    'modificados.'
                ),
                detalles={
                    **detalles,
                    'motivo': (
                        'INCLUYE_CAMBIO_EMAIL'
                        if email_modificado
                        else 'ACTUALIZACION_DATOS'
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


    # ======================================
    # RESTABLECIMIENTO DIRECTO DE PASSWORD
    # DESDE EL ADMINISTRADOR DJANGO
    # ======================================

    def user_change_password(
        self,
        request,
        id,
        form_url='',
    ):

        if not request.user.is_superuser:

            raise PermissionDenied(
                'Restablecimiento no autorizado.'
            )

        if request.method != 'POST':

            return super().user_change_password(
                request,
                id,
                form_url,
            )

        with transaction.atomic():

            usuario = (
                Usuario.objects
                .select_for_update()
                .filter(pk=id)
                .first()
            )

            if usuario is None:

                return super().user_change_password(
                    request,
                    id,
                    form_url,
                )

            password_anterior = usuario.password

            estado_anterior = obtener_estado(
                usuario,
                ['debe_cambiar_password'],
            )

            respuesta = super().user_change_password(
                request,
                id,
                form_url,
            )

            usuario.refresh_from_db()

            if usuario.password != password_anterior:

                usuario.debe_cambiar_password = True

                usuario.save(
                    update_fields=[
                        'debe_cambiar_password',
                    ]
                )

                registrar_evento_administrativo(
                    request=request,
                    accion=(
                        EventoAuditoria.Accion
                        .RESTABLECIMIENTO_PASSWORD
                    ),
                    modulo='usuarios',
                    recurso='seguridad_cuenta',
                    descripcion=(
                        'Contraseña restablecida desde '
                        'la administración de Django.'
                    ),
                    detalles={
                        'usuario_id': usuario.pk,
                        'usuario_afectado': (
                            usuario.username
                        ),
                        'modelo': 'Usuario',
                        'motivo': (
                            'RESTABLECIMIENTO_ADMIN'
                        ),
                    },
                    estado_anterior=estado_anterior,
                    estado_nuevo=obtener_estado(
                        usuario,
                        ['debe_cambiar_password'],
                    ),
                )

            return respuesta
