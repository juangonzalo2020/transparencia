from dataclasses import dataclass

from django.core.exceptions import PermissionDenied

from dashboards.models import Dashboard

from dashboards.permisos import (
    puede_visualizar_dashboard
)

from .models import AccesoDenunciasAdmin


# ==========================================
# CONFIGURACION
# ==========================================

CODIGO_DASHBOARD = "gestion-denuncias-admin"


# ==========================================
# PERFIL DE ACCESO
# ==========================================

@dataclass(frozen=True)

class PerfilAccesoDenuncias:

    usuario_id: int

    acceso_id: int

    alcance: str

    entidades: tuple

    puede_ver_detalle: bool

    puede_ver_participantes: bool

    puede_ver_documentos: bool

    puede_ver_contactos: bool

    puede_ver_responsables: bool

    puede_ver_reservadas: bool = False


    @property
    def acceso_nacional(self):

        return self.alcance == "NACIONAL"


# ==========================================
# VALIDAR ACCESO AL DASHBOARD
# ==========================================

def obtener_perfil_acceso(usuario):

    if (

        not usuario.is_authenticated

        or not usuario.is_active

    ):

        raise PermissionDenied(

            "Usuario no autorizado."

        )


    dashboard = Dashboard.objects.filter(

        codigo=CODIGO_DASHBOARD,

        activo=True

    ).first()


    if dashboard is None:

        raise PermissionDenied(

            "Dashboard no disponible."

        )


    if not puede_visualizar_dashboard(

        usuario,

        dashboard

    ):

        raise PermissionDenied(

            "No tiene permiso para visualizar este dashboard."

        )


    # ======================================
    # CONFIGURACION ESPECIFICA
    # ======================================

    acceso = AccesoDenunciasAdmin.objects.filter(

        usuario=usuario,

        activo=True

    ).first()


    if acceso is None:

        raise PermissionDenied(

            "No tiene un alcance de consulta asignado."

        )


    if acceso.alcance not in (

        AccesoDenunciasAdmin.Alcance.NACIONAL,

        AccesoDenunciasAdmin.Alcance.ENTIDADES,

    ):

        raise PermissionDenied(

            "Configuracion de alcance incorrecta."

        )


    # ======================================
    # IDENTIFICAR ENTIDADES AUTORIZADAS
    # ======================================

    entidades = ()


    if acceso.alcance == AccesoDenunciasAdmin.Alcance.ENTIDADES:

        entidades = tuple(

            acceso.entidades_asignadas.filter(

                activo=True

            ).values_list(

                "entidad_id",

                flat=True

            )

        )


        if not entidades:

            raise PermissionDenied(

                "No tiene entidades autorizadas."

            )


    # ======================================
    # DEVOLVER PERFIL
    # ======================================

    return PerfilAccesoDenuncias(

        usuario_id=usuario.pk,

        acceso_id=acceso.pk,

        alcance=acceso.alcance,

        entidades=entidades,

        puede_ver_detalle=acceso.puede_ver_detalle,

        puede_ver_participantes=acceso.puede_ver_participantes,

        puede_ver_documentos=acceso.puede_ver_documentos,

        puede_ver_contactos=acceso.puede_ver_contactos,

        puede_ver_responsables=acceso.puede_ver_responsables,

        puede_ver_reservadas=(
            acceso.puede_ver_reservadas and acceso.puede_ver_detalle
        ),

    )


# ==========================================
# RESTRICCION SQL POR ENTIDADES
# ==========================================

def construir_restriccion_entidades(perfil):

    if not isinstance(perfil, PerfilAccesoDenuncias):

        raise PermissionDenied(

            "Perfil de acceso incorrecto."

        )


    if perfil.acceso_nacional:

        return "1 = 1", []


    if perfil.alcance != "ENTIDADES":

        return "1 = 0", []


    if not perfil.entidades:

        return "1 = 0", []


    marcadores = ", ".join(

        ["%s::uuid"] * len(perfil.entidades)

    )


    condicion = (

        f"id_entidad_actual_asignada IN ({marcadores})"

    )


    parametros = list(perfil.entidades)


    return condicion, parametros