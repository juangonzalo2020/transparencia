from uuid import UUID

from django.contrib import admin
from django.db import transaction

from dashboards.permisos import es_administrador

from auditoria.models import EventoAuditoria
from auditoria.servicios import registrar_evento

from .forms import AccesoDenunciasAdminForm

from .models import (

    AccesoDenunciasAdmin,

    EntidadAccesoDenuncias,

)


# ==========================================
# ADMINISTRACION DE ACCESOS
# ==========================================

class AccesoDenunciasIntegralForm(AccesoDenunciasAdminForm):
    class Meta(AccesoDenunciasAdminForm.Meta):
        campos_base = getattr(AccesoDenunciasAdminForm.Meta, "fields", None)
        fields = (
            tuple(campos_base) + ("puede_ver_reservadas",)
            if isinstance(campos_base, (tuple, list))
            and "puede_ver_reservadas" not in campos_base
            else campos_base
        )

    def clean(self):
        datos = super().clean()
        if datos is None:
            datos = self.cleaned_data
        if datos.get("puede_ver_reservadas") and not datos.get("puede_ver_detalle"):
            self.add_error("puede_ver_reservadas", "Requiere permiso de detalle.")
        return datos


@admin.register(AccesoDenunciasAdmin)
class AccesoDenunciasAdminConfiguracion(admin.ModelAdmin):

    form = AccesoDenunciasIntegralForm

    list_display = (

        "usuario",

        "alcance",

        "cantidad_entidades",

        "puede_ver_detalle",

        "puede_ver_participantes",

        "puede_ver_documentos",

        "puede_ver_contactos",

        "puede_ver_responsables",

        "puede_ver_reservadas",

        "activo",

        "fecha_actualizacion",

    )


    list_filter = (

        "alcance",

        "activo",

        "puede_ver_detalle",

        "puede_ver_participantes",

        "puede_ver_documentos",

        "puede_ver_contactos",

        "puede_ver_responsables",

        "puede_ver_reservadas",

    )


    search_fields = (

        "usuario__username",

        "usuario__first_name",

        "usuario__last_name",

    )


    list_select_related = (

        "usuario",

        "asignado_por",

    )


    readonly_fields = (

        "asignado_por",

        "fecha_asignacion",

        "fecha_actualizacion",

    )


    raw_id_fields = (

        "usuario",

    )


    list_per_page = 25

    actions = None


    fieldsets = (

        (

            "Configuración de acceso",

            {

                "fields": (

                    "usuario",

                    "alcance",

                    "activo",

                )

            }

        ),

        (

            "Entidades autorizadas",

            {

                "fields": (

                    "entidades",

                ),

                "description": (

                    "Seleccione entidades únicamente cuando "

                    "el alcance sea por entidades asignadas."

                ),

            }

        ),

        (

            "Permisos de información restringida",

            {

                "fields": (

                    "puede_ver_detalle",

                    "puede_ver_participantes",

                    "puede_ver_documentos",

                    "puede_ver_contactos",

                    "puede_ver_responsables",

                    "puede_ver_reservadas",

                ),

                "description": (

                    "Estos permisos no autorizan por sí solos "

                    "el acceso a identidades reservadas. La consulta integral requiere autorización explícita."

                ),

            }

        ),

        (

            "Información de auditoría",

            {

                "fields": (

                    "asignado_por",

                    "fecha_asignacion",

                    "fecha_actualizacion",

                )

            }

        ),

    )


    # ======================================
    # MOSTRAR CANTIDAD DE ENTIDADES
    # ======================================

    @admin.display(description="Entidades")
    def cantidad_entidades(self, obj):

        if obj.alcance == obj.Alcance.NACIONAL:

            return "TODAS"

        return obj.entidades_asignadas.filter(

            activo=True

        ).count()


    # ======================================
    # CONTROL DE ADMINISTRADORES
    # ======================================

    def has_module_permission(self, request):

        return (

            es_administrador(request.user)

            and super().has_module_permission(request)

        )


    def has_view_permission(self, request, obj=None):

        return (

            es_administrador(request.user)

            and super().has_view_permission(request, obj)

        )


    def has_add_permission(self, request):

        return (

            es_administrador(request.user)

            and super().has_add_permission(request)

        )


    def has_change_permission(self, request, obj=None):

        return (

            es_administrador(request.user)

            and super().has_change_permission(request, obj)

        )


    def has_delete_permission(self, request, obj=None):

        # Las revocaciones se realizan desactivando
        # el acceso para conservar el historial.

        return False


    # ======================================
    # GUARDAR ADMINISTRADOR RESPONSABLE
    # ======================================

    def save_model(self, request, obj, form, change):

        obj.asignado_por = request.user

        super().save_model(

            request,

            obj,

            form,

            change

        )


    # ======================================
    # GUARDAR ENTIDADES Y AUDITORIA
    # ======================================

    def save_related(

        self,

        request,

        form,

        formsets,

        change

    ):

        with transaction.atomic():

            super().save_related(

                request,

                form,

                formsets,

                change

            )

            acceso = form.instance


            entidades = {

                UUID(entidad_id)

                for entidad_id in

                form.cleaned_data.get("entidades", [])

            }


            if acceso.alcance == acceso.Alcance.NACIONAL:

                entidades = set()


            # DESACTIVAR ENTIDADES RETIRADAS

            acceso.entidades_asignadas.filter(

                activo=True

            ).exclude(

                entidad_id__in=entidades

            ).update(

                activo=False

            )


            # CREAR O REACTIVAR ENTIDADES

            for entidad_id in entidades:

                EntidadAccesoDenuncias.objects.update_or_create(

                    acceso=acceso,

                    entidad_id=entidad_id,

                    defaults={

                        "activo": True,

                    }

                )


            # REGISTRAR AUDITORIA OBLIGATORIA

            registrar_evento(

                accion=EventoAuditoria.Accion.CAMBIO_PERMISOS,

                resultado=EventoAuditoria.Resultado.EXITOSO,

                request=request,

                modulo="accesos_denuncias",

                recurso="gestion-denuncias-admin",

                descripcion=(

                    "Configuración de acceso a denuncias "

                    f"| Alcance: {acceso.alcance} "

                    f"| Activo: {acceso.activo} | Integral: {acceso.puede_ver_reservadas}"

                ),

                detalles={

                    "dashboard": "gestion-denuncias-admin",

                    "usuario_id": acceso.usuario_id,

                    "motivo": "Configuracion de acceso",

                    "permiso_contactos": acceso.puede_ver_contactos,

                    "permiso_integral": acceso.puede_ver_reservadas,

                    "cantidad_registros": len(entidades),

                    "operacion": "PERMISOS_DENUNCIAS_ADMIN",

                },

                cantidad_registros=len(entidades),

                obligatorio=True,

            )