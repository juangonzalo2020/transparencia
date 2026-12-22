
import json

from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.utils.html import format_html

from .models import EventoAuditoria


# ==========================================
# ADMINISTRACION DE EVENTOS DE AUDITORIA
# ==========================================

@admin.register(EventoAuditoria)
class EventoAuditoriaAdmin(admin.ModelAdmin):

    # ======================================
    # CONFIGURACION GENERAL
    # ======================================

    list_display = (
        'id',
        'fecha_evento',
        'nombre_usuario',
        'rol_usuario',
        'accion',
        'resultado_visual',
        'modulo',
        'recurso',
        'direccion_ip',
    )

    list_display_links = (
        'id',
        'fecha_evento',
    )

    list_filter = (
        'resultado',
        'accion',
        'modulo',
        'rol_usuario',
        'fecha_evento',
    )

    search_fields = (
        '=id',
        'nombre_usuario',
        'nombre_completo',
        'accion',
        'modulo',
        'recurso',
        'descripcion',
        'direccion_ip',
    )

    ordering = (
        '-fecha_evento',
        '-id',
    )

    date_hierarchy = 'fecha_evento'

    list_per_page = 50

    list_max_show_all = 200

    show_full_result_count = False

    list_select_related = (
        'usuario',
    )

    actions = None

    save_as = False

    save_on_top = False


    # ======================================
    # CAMPOS DE SOLO LECTURA
    # ======================================

    readonly_fields = (
        'id',
        'fecha_evento',
        'usuario',
        'nombre_usuario',
        'nombre_completo',
        'rol_usuario',
        'accion',
        'resultado',
        'modulo',
        'recurso',
        'descripcion',
        'detalles_formateados',
        'cantidad_registros',
        'direccion_ip',
        'agente_usuario',
        'metodo_http',
        'ruta',
        'codigo_http',
    )


    # ======================================
    # ORGANIZACION DEL FORMULARIO
    # ======================================

    fieldsets = (

        (
            'Identificacion del evento',
            {
                'fields': (
                    'id',
                    'fecha_evento',
                    'accion',
                    'resultado',
                ),
            },
        ),

        (
            'Funcionario responsable',
            {
                'fields': (
                    'usuario',
                    'nombre_usuario',
                    'nombre_completo',
                    'rol_usuario',
                ),
            },
        ),

        (
            'Operacion registrada',
            {
                'fields': (
                    'modulo',
                    'recurso',
                    'descripcion',
                    'cantidad_registros',
                ),
            },
        ),

        (
            'Detalles de auditoria',
            {
                'fields': (
                    'detalles_formateados',
                ),
            },
        ),

        (
            'Informacion tecnica',
            {
                'fields': (
                    'direccion_ip',
                    'agente_usuario',
                    'metodo_http',
                    'ruta',
                    'codigo_http',
                ),
            },
        ),

    )


    # ======================================
    # CONTROL DE AUTORIZACION
    # ======================================

    def acceso_autorizado(self, request):

        usuario = request.user

        return bool(
            usuario.is_authenticated
            and usuario.is_active
            and usuario.is_staff
            and usuario.is_superuser
            and not getattr(
                usuario,
                'debe_cambiar_password',
                False,
            )
        )


    def has_module_permission(self, request):

        return self.acceso_autorizado(
            request
        )


    def has_view_permission(
        self,
        request,
        obj=None,
    ):

        return self.acceso_autorizado(
            request
        )


    # ======================================
    # BLOQUEAR CREACION MANUAL
    # ======================================

    def has_add_permission(self, request):

        return False


    # ======================================
    # BLOQUEAR MODIFICACIONES
    # ======================================

    def has_change_permission(
        self,
        request,
        obj=None,
    ):

        return False


    # ======================================
    # BLOQUEAR ELIMINACIONES
    # ======================================

    def has_delete_permission(
        self,
        request,
        obj=None,
    ):

        return False


    # ======================================
    # PROTECCION ADICIONAL DE GUARDADO
    # ======================================

    def save_model(
        self,
        request,
        obj,
        form,
        change,
    ):

        raise PermissionDenied(
            'Los registros de auditoría '
            'no pueden crearse ni modificarse '
            'manualmente.'
        )


    # ======================================
    # PROTECCION DE ELIMINACION INDIVIDUAL
    # ======================================

    def delete_model(self, request, obj):

        raise PermissionDenied(
            'La eliminación de registros '
            'de auditoría no está permitida.'
        )


    # ======================================
    # PROTECCION DE ELIMINACION MASIVA
    # ======================================

    def delete_queryset(
        self,
        request,
        queryset,
    ):

        raise PermissionDenied(
            'La eliminación masiva de registros '
            'de auditoría no está permitida.'
        )


    # ======================================
    # DESHABILITAR ACCIONES ADMINISTRATIVAS
    # ======================================

    def get_actions(self, request):

        return {}


    # ======================================
    # PROTEGER TODOS LOS CAMPOS DEL MODELO
    # ======================================

    def get_readonly_fields(
        self,
        request,
        obj=None,
    ):

        campos = [
            campo.name
            for campo in self.model._meta.fields
        ]

        campos.extend(
            self.readonly_fields
        )

        return tuple(
            dict.fromkeys(campos)
        )


    # ======================================
    # REPRESENTACION VISUAL DEL RESULTADO
    # ======================================

    @admin.display(
        description='Resultado',
        ordering='resultado',
    )
    def resultado_visual(self, obj):

        colores = {

            EventoAuditoria.Resultado.EXITOSO:
                '#16836B',

            EventoAuditoria.Resultado.FALLIDO:
                '#B91C1C',

            EventoAuditoria.Resultado.DENEGADO:
                '#80692F',

        }

        color = colores.get(
            obj.resultado,
            '#666666',
        )

        return format_html(
            '<span style="'
            'color:{};'
            'font-weight:600;'
            '">{}</span>',
            color,
            obj.get_resultado_display(),
        )


    # ======================================
    # VISUALIZACION SEGURA DE DETALLES JSON
    # ======================================

    @admin.display(
        description='Detalles registrados',
    )
    def detalles_formateados(self, obj):

        if obj is None or not obj.detalles:

            return 'Sin detalles adicionales.'

        contenido = json.dumps(
            obj.detalles,
            ensure_ascii=False,
            indent=4,
            sort_keys=True,
            default=str,
        )

        return format_html(
            '<pre style="'
            'white-space:pre-wrap;'
            'overflow-wrap:anywhere;'
            'padding:16px;'
            'border:1px solid #BCA45E;'
            'border-radius:6px;'
            'max-height:500px;'
            'overflow:auto;'
            '">{}</pre>',
            contenido,
        )
