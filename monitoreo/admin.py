from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils.html import format_html

from auditoria.models import EventoAuditoria

from auditoria.servicios import (
    obtener_estado,
    registrar_evento_administrativo,
)

from monitoreo.models import ReglaDeteccion
from monitoreo.forms import ReglaDeteccionAdminForm
from monitoreo.validadores import validar_regla


# ==========================================
# CAMPOS AUTORIZADOS PARA AUDITORIA
# ==========================================

CAMPOS_REGLA = (

    'id',
    'codigo',
    'nombre',
    'tipo',
    'criticidad',
    'umbral',
    'ventana_minutos',
    'intervalo_repeticion_minutos',
    'activa',
    'notificar',

)


# ==========================================
# PERMISOS ADMINISTRATIVOS
# ==========================================

def puede_administrar_monitoreo(request):

    usuario = request.user

    return bool(

        usuario.is_authenticated

        and usuario.is_active

        and usuario.is_staff

        and usuario.is_superuser

        and not getattr(
            usuario,
            'debe_cambiar_password',
            True,
        )

    )


# ==========================================
# ADMINISTRACION DE REGLAS
# ==========================================

@admin.register(ReglaDeteccion)
class ReglaDeteccionAdmin(admin.ModelAdmin):

    form = ReglaDeteccionAdminForm

    list_display = (

        'codigo',
        'nombre',
        'tipo',
        'mostrar_criticidad',
        'umbral',
        'ventana_minutos',
        'intervalo_repeticion_minutos',
        'activa',
        'notificar',
        'fecha_actualizacion',

    )

    list_filter = (

        'tipo',
        'criticidad',
        'activa',
        'notificar',

    )

    search_fields = (

        'codigo',
        'nombre',
        'descripcion',

    )

    readonly_fields = (

        'codigo',
        'tipo',
        'fecha_creacion',
        'fecha_actualizacion',

    )

    ordering = ('nombre',)

    list_per_page = 25

    actions = None

    save_as = False

    save_on_top = True

    fieldsets = (

        (
            'Identificación de la regla',
            {
                'fields': (
                    'codigo',
                    'nombre',
                    'tipo',
                    'descripcion',
                ),
            },
        ),

        (
            'Parámetros de detección',
            {
                'fields': (
                    'criticidad',
                    'umbral',
                    'ventana_minutos',
                    'intervalo_repeticion_minutos',
                ),
            },
        ),

        (
            'Configuración del detector',
            {
                'fields': (
                    'configuracion',
                ),
            },
        ),

        (
            'Activación y notificaciones',
            {
                'fields': (
                    'activa',
                    'notificar',
                ),
            },
        ),

        (
            'Información de control',
            {
                'fields': (
                    'fecha_creacion',
                    'fecha_actualizacion',
                ),
            },
        ),

    )

    # ======================================
    # REPRESENTACION DE CRITICIDAD
    # ======================================

    @admin.display(
        description='Criticidad',
        ordering='criticidad',
    )
    def mostrar_criticidad(self, obj):

        colores = {

            'CRITICA': '#991B1B',
            'ALTA': '#C2410C',
            'MEDIA': '#A16207',
            'BAJA': '#16836B',

        }

        return format_html(

            '<span style="color:{};'
            'font-weight:700;">{}</span>',

            colores.get(
                obj.criticidad,
                '#303030',
            ),

            obj.get_criticidad_display(),

        )

    # ======================================
    # CONTROL DE PERMISOS
    # ======================================

    def has_module_permission(self, request):

        return puede_administrar_monitoreo(
            request
        )

    def has_view_permission(
        self,
        request,
        obj=None,
    ):

        return puede_administrar_monitoreo(
            request
        )

    def has_change_permission(
        self,
        request,
        obj=None,
    ):

        return puede_administrar_monitoreo(
            request
        )

    def has_add_permission(self, request):

        return False

    def has_delete_permission(
        self,
        request,
        obj=None,
    ):

        return False

    def delete_model(self, request, obj):

        raise PermissionDenied(
            'No está permitida la eliminación '
            'de reglas de detección.'
        )

    def delete_queryset(self, request, queryset):

        raise PermissionDenied(
            'No está permitida la eliminación '
            'masiva de reglas de detección.'
        )

    # ======================================
    # GUARDADO CON AUDITORIA OBLIGATORIA
    # ======================================

    @transaction.atomic
    def save_model(
        self,
        request,
        obj,
        form,
        change,
    ):

        if not puede_administrar_monitoreo(request):

            raise PermissionDenied(
                'No tiene autorización para '
                'administrar reglas de detección.'
            )

        if not change or obj.pk is None:

            raise PermissionDenied(
                'No está permitida la creación '
                'administrativa de reglas.'
            )

        anterior = (
            ReglaDeteccion.objects
            .select_for_update()
            .get(pk=obj.pk)
        )

        # Proteger identificadores.

        if (
            obj.codigo != anterior.codigo
            or obj.tipo != anterior.tipo
        ):

            raise PermissionDenied(
                'El código y tipo de regla '
                'no pueden modificarse.'
            )

        # Validar nuevamente antes de guardar.

        validar_regla(obj)

        estado_anterior = obtener_estado(
            anterior,
            CAMPOS_REGLA,
        )

        configuracion_modificada = (
            anterior.configuracion
            != obj.configuracion
        )

        descripcion_modificada = (
            anterior.descripcion
            != obj.descripcion
        )

        estado_propuesto = obtener_estado(
            obj,
            CAMPOS_REGLA,
        )

        # Evitar escrituras y auditorias
        # cuando no existen modificaciones.

        if (

            estado_anterior == estado_propuesto

            and not configuracion_modificada

            and not descripcion_modificada

        ):

            obj.refresh_from_db()

            return

        # Guardar la regla.

        super().save_model(
            request,
            obj,
            form,
            change,
        )

        obj.refresh_from_db()

        estado_nuevo = obtener_estado(
            obj,
            CAMPOS_REGLA,
        )

        detalles = {

            'regla_id': obj.pk,

            'codigo_regla': obj.codigo,

            'tipo_regla': obj.tipo,

            'modelo': 'ReglaDeteccion',

            'configuracion_modificada':
                configuracion_modificada,

            'descripcion_modificada':
                descripcion_modificada,

        }

        # ==================================
        # FUNCION LOCAL DE AUDITORIA
        # ==================================

        def auditar(
            accion,
            operacion,
            descripcion,
            valores_anteriores,
            valores_nuevos,
        ):

            registrar_evento_administrativo(

                request=request,

                accion=accion,

                modulo='monitoreo',

                recurso=f'regla:{obj.codigo}',

                descripcion=descripcion,

                detalles={

                    **detalles,

                    'operacion': operacion,

                },

                estado_anterior=valores_anteriores,

                estado_nuevo=valores_nuevos,

            )

        # ==================================
        # ACTIVACION O DESACTIVACION
        # ==================================

        if anterior.activa != obj.activa:

            accion = (

                EventoAuditoria.Accion.ACTIVACION_REGLA

                if obj.activa

                else EventoAuditoria.Accion.DESACTIVACION_REGLA

            )

            auditar(

                accion,

                'ACTIVACION'
                if obj.activa
                else 'DESACTIVACION',

                'Cambio de activación de regla de seguridad.',

                {'activa': anterior.activa},

                {'activa': obj.activa},

            )

        # ==================================
        # CAMBIO DE NOTIFICACIONES
        # ==================================

        if anterior.notificar != obj.notificar:

            accion = (

                EventoAuditoria.Accion.ACTIVACION_NOTIFICACION

                if obj.notificar

                else EventoAuditoria.Accion.DESACTIVACION_NOTIFICACION

            )

            auditar(

                accion,

                'ACTIVACION_NOTIFICACION'
                if obj.notificar
                else 'DESACTIVACION_NOTIFICACION',

                'Cambio de notificaciones de seguridad.',

                {'notificar': anterior.notificar},

                {'notificar': obj.notificar},

            )

        # ==================================
        # MODIFICACION DE PARAMETROS
        # ==================================

        parametros_anteriores = {

            campo: valor

            for campo, valor in estado_anterior.items()

            if campo not in ('activa', 'notificar')

        }

        parametros_nuevos = {

            campo: valor

            for campo, valor in estado_nuevo.items()

            if campo not in ('activa', 'notificar')

        }

        if (

            parametros_anteriores != parametros_nuevos

            or configuracion_modificada

            or descripcion_modificada

        ):

            auditar(

                EventoAuditoria.Accion.MODIFICACION_REGLA,

                'MODIFICACION',

                'Modificación de parámetros de '
                'una regla de detección.',

                parametros_anteriores,

                parametros_nuevos,

            )


# ==========================================
# ADMINISTRACION DE DESTINATARIOS
# ==========================================

from monitoreo.models import DestinatarioNotificacion


CAMPOS_DESTINATARIO = (
    'id',
    'activo',
    'recibir_criticas',
    'recibir_altas',
    'recibir_medias',
    'recibir_bajas',
    'registrado_por_id',
)


@admin.register(DestinatarioNotificacion)
class DestinatarioNotificacionAdmin(admin.ModelAdmin):

    list_display = (
        'nombre_completo',
        'correo',
        'cargo',
        'unidad',
        'recibir_criticas',
        'recibir_altas',
        'recibir_medias',
        'recibir_bajas',
        'activo',
        'fecha_actualizacion',
    )

    list_filter = (
        'activo',
        'recibir_criticas',
        'recibir_altas',
        'recibir_medias',
        'recibir_bajas',
    )

    search_fields = (
        'nombre_completo',
        'correo',
        'cargo',
        'unidad',
    )

    readonly_fields = (
        'registrado_por',
        'fecha_creacion',
        'fecha_actualizacion',
    )

    ordering = ('nombre_completo',)

    list_per_page = 25

    actions = None

    save_as = False

    save_on_top = True

    fieldsets = (

        (
            'Identificación del destinatario',
            {
                'fields': (
                    'nombre_completo',
                    'correo',
                    'cargo',
                    'unidad',
                ),
            },
        ),

        (
            'Niveles de criticidad autorizados',
            {
                'fields': (
                    'recibir_criticas',
                    'recibir_altas',
                    'recibir_medias',
                    'recibir_bajas',
                ),
            },
        ),

        (
            'Estado del destinatario',
            {
                'fields': (
                    'activo',
                ),
            },
        ),

        (
            'Información de control',
            {
                'fields': (
                    'registrado_por',
                    'fecha_creacion',
                    'fecha_actualizacion',
                ),
            },
        ),

    )

    # ======================================
    # CONTROL DE PERMISOS
    # ======================================

    def has_module_permission(self, request):

        return puede_administrar_monitoreo(request)

    def has_view_permission(self, request, obj=None):

        return puede_administrar_monitoreo(request)

    def has_add_permission(self, request):

        return puede_administrar_monitoreo(request)

    def has_change_permission(self, request, obj=None):

        return puede_administrar_monitoreo(request)

    def has_delete_permission(self, request, obj=None):

        return False

    def delete_model(self, request, obj):

        raise PermissionDenied(
            'No está permitida la eliminación '
            'de destinatarios.'
        )

    def delete_queryset(self, request, queryset):

        raise PermissionDenied(
            'No está permitida la eliminación '
            'masiva de destinatarios.'
        )

    # ======================================
    # GUARDADO CON AUDITORIA OBLIGATORIA
    # ======================================

    @transaction.atomic
    def save_model(self, request, obj, form, change):

        if not puede_administrar_monitoreo(request):

            raise PermissionDenied(
                'No tiene autorización para '
                'administrar destinatarios.'
            )

        anterior = None

        if change:

            anterior = (
                DestinatarioNotificacion.objects
                .select_for_update()
                .get(pk=obj.pk)
            )

            obj.registrado_por_id = (
                anterior.registrado_por_id
            )

        else:

            obj.registrado_por = request.user

            # Todo destinatario nuevo debe
            # registrarse inicialmente inactivo.

            obj.activo = False

        obj.full_clean()

        estado_anterior = obtener_estado(
            anterior,
            CAMPOS_DESTINATARIO,
        )

        indicadores = {

            'correo_modificado': (
                anterior is not None
                and anterior.correo != obj.correo
            ),

            'nombre_modificado': (
                anterior is not None
                and anterior.nombre_completo
                != obj.nombre_completo
            ),

            'cargo_modificado': (
                anterior is not None
                and anterior.cargo != obj.cargo
            ),

            'unidad_modificada': (
                anterior is not None
                and anterior.unidad != obj.unidad
            ),

        }

        # Si cambia el correo, exigir una nueva
        # activación administrativa.

        if indicadores['correo_modificado']:

            obj.activo = False

        estado_propuesto = obtener_estado(
            obj,
            CAMPOS_DESTINATARIO,
        )

        if (
            anterior is not None
            and estado_anterior == estado_propuesto
            and not any(indicadores.values())
        ):

            obj.refresh_from_db()

            return

        super().save_model(
            request,
            obj,
            form,
            change,
        )

        obj.refresh_from_db()

        estado_nuevo = obtener_estado(
            obj,
            CAMPOS_DESTINATARIO,
        )

        detalles = {

            'destinatario_id': obj.pk,

            'modelo': 'DestinatarioNotificacion',

            **indicadores,

        }

        def auditar(
            accion,
            operacion,
            descripcion,
            valores_anteriores,
            valores_nuevos,
        ):

            registrar_evento_administrativo(

                request=request,

                accion=accion,

                modulo='monitoreo',

                recurso=f'destinatario:{obj.pk}',

                descripcion=descripcion,

                detalles={
                    **detalles,
                    'operacion': operacion,
                },

                estado_anterior=valores_anteriores,

                estado_nuevo=valores_nuevos,

            )

        # ==================================
        # CREACION DEL DESTINATARIO
        # ==================================

        if anterior is None:

            auditar(

                EventoAuditoria.Accion.CREACION_DESTINATARIO,

                'CREACION',

                'Registro de destinatario de notificaciones.',

                {},

                estado_nuevo,

            )

            return

        # ==================================
        # ACTIVACION O DESACTIVACION
        # ==================================

        if anterior.activo != obj.activo:

            accion = (

                EventoAuditoria.Accion.ACTIVACION_DESTINATARIO

                if obj.activo

                else EventoAuditoria.Accion.DESACTIVACION_DESTINATARIO

            )

            auditar(

                accion,

                'ACTIVACION'
                if obj.activo
                else 'DESACTIVACION',

                'Cambio de activación del destinatario.',

                {'activo': anterior.activo},

                {'activo': obj.activo},

            )

        # ==================================
        # MODIFICACION DE DATOS Y CRITICIDAD
        # ==================================

        parametros_anteriores = {

            campo: valor

            for campo, valor in estado_anterior.items()

            if campo != 'activo'

        }

        parametros_nuevos = {

            campo: valor

            for campo, valor in estado_nuevo.items()

            if campo != 'activo'

        }

        if (
            parametros_anteriores != parametros_nuevos
            or any(indicadores.values())
        ):

            auditar(

                EventoAuditoria.Accion.MODIFICACION_DESTINATARIO,

                'MODIFICACION',

                'Modificación de destinatario de notificaciones.',

                parametros_anteriores,

                parametros_nuevos,

            )