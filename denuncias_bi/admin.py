from django.contrib import admin

from .models import ImportacionDenuncia
from .admin_carga import AdminCargaImportacionesMixin


# ==========================================
# ADMINISTRACION DE IMPORTACIONES
# ==========================================

@admin.register(ImportacionDenuncia)
class ImportacionDenunciaAdmin( AdminCargaImportacionesMixin,
admin.ModelAdmin):

    list_display = (
        'codigo',
        'nombre_archivo',
        'estado',
        'usuario',
        'confirmado_por',
        'fecha_creacion',
        'fecha_finalizacion',
'enlace_revision',
    )

    list_filter = (
        'estado',
        'zona_horaria',
        'fecha_creacion',
    )

    search_fields = (
        'nombre_archivo',
        'usuario__username',
        'confirmado_por__username',
    )

    ordering = (
        '-fecha_creacion',
    )

    list_per_page = 25

    date_hierarchy = 'fecha_creacion'

    list_select_related = (
        'usuario',
        'confirmado_por',
    )

    actions = None

    fieldsets = (

        (
            'Información del archivo',
            {
                'fields': (
                    'codigo',
                    'nombre_archivo',
                    'sha256',
                    'tamano_bytes',
                    'zona_horaria',
                )
            }
        ),

        (
            'Control de la importación',
            {
                'fields': (
                    'estado',
                    'usuario',
                    'confirmado_por',
                )
            }
        ),

        (
            'Resultados',
            {
                'fields': (
                    'resumen_validacion',
                    'resumen_aplicacion',
                    'mensaje_error',
                )
            }
        ),

        (
            'Trazabilidad',
            {
                'fields': (
                    'fecha_creacion',
                    'fecha_actualizacion',
                    'fecha_validacion',
                    'fecha_confirmacion',
                    'fecha_inicio',
                    'fecha_finalizacion',
                )
            }
        ),

    )


    # ======================================
    # CONTROL DE ACCESO
    # ======================================

    def usuario_autorizado(self, request):

        usuario = request.user

        return bool(

            usuario.is_authenticated

            and usuario.is_active

            and usuario.is_staff

            and usuario.is_superuser

            and not getattr(
                usuario,
                'debe_cambiar_password',
                True
            )

        )


    def has_module_permission(self, request):

        return self.usuario_autorizado(
            request
        )


    def has_view_permission(self, request, obj=None):

        return self.usuario_autorizado(
            request
        )


    # ======================================
    # PROTECCION CONTRA MODIFICACIONES
    # ======================================

    def has_add_permission(self, request):

        return False


    def has_change_permission(self, request, obj=None):

        return False


    def has_delete_permission(self, request, obj=None):

        return False


    def get_readonly_fields(self, request, obj=None):

        return tuple(

            campo.name

            for campo in self.model._meta.fields

        )