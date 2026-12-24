import logging

from django.contrib import messages

from django.contrib.auth.decorators import login_required

from django.core.exceptions import PermissionDenied

from django.db import IntegrityError, transaction
from django.db.models import Q

from django.http import JsonResponse, HttpResponseBadRequest

from django.shortcuts import (
    render,
    redirect,
    get_object_or_404,
)

from django.views.decorators.cache import never_cache

from django.views.decorators.csrf import csrf_protect

from django.views.decorators.debug import (
    sensitive_post_parameters,
    sensitive_variables,
)

from django.views.decorators.http import (
    require_GET,
    require_POST,
)

from .forms import (
    SincronizacionTransparenciaForm,
    SincronizacionAdministrativaForm,
)

from .models import SincronizacionSITPRECO

from .servicios import (
    iniciar_sincronizacion,
    ErrorInicioSincronizacion,
)


logger = logging.getLogger(__name__)


# ==========================================
# CONTROL DE PERMISOS
# ==========================================

def verificar_permiso(request):

    usuario = request.user

    if not (

        usuario.is_authenticated

        and usuario.is_active

        and usuario.is_staff

        and usuario.is_superuser

        and not usuario.debe_cambiar_password

    ):

        raise PermissionDenied


# ==========================================
# CONTEXTO DEL MODULO
# ==========================================

def obtener_contexto(formulario=None, fuente=None):

    registros = (
        SincronizacionSITPRECO.objects
        .select_related("solicitado_por")
        .order_by("-fecha_inicio")
    )

    activa = registros.filter(
        estado="EN_CURSO"
    ).first()

    finalizadas = registros.filter(fecha_fin__isnull=False)
    ultima_funcionarios = finalizadas.filter(
        Q(resultados__funcionarios__estado="EXITOSA")
        | Q(modulos=[], estado="EXITOSA")
    ).first()
    ultima_denuncias = finalizadas.filter(
        resultados__denuncias__estado="EXITOSA"
    ).first()
    ultima_admin = finalizadas.filter(
        resultados__admin__estado="EXITOSA"
    ).first()

    return {
        "formulario": formulario if fuente == "transparencia"
            else SincronizacionTransparenciaForm(auto_id="trans_%s"),
        "formulario_admin": formulario if fuente == "admin"
            else SincronizacionAdministrativaForm(auto_id="admin_%s"),
        "activa": activa,
        "ultima_funcionarios": ultima_funcionarios,
        "ultima_denuncias": ultima_denuncias,
        "ultima_admin": ultima_admin,
        "historial": registros[:30],
    }


# ==========================================
# PANTALLA PRINCIPAL
# ==========================================

@never_cache
@login_required
@require_GET
def inicio(request):

    verificar_permiso(request)

    return render(

        request,

        "sincronizacion/inicio.html",

        obtener_contexto()

    )


# ==========================================
# INICIAR SINCRONIZACION
# ==========================================

@transaction.non_atomic_requests
@sensitive_post_parameters("token")
@sensitive_variables("token", "formulario")
@never_cache
@login_required
@csrf_protect
@require_POST
def iniciar(request):

    verificar_permiso(request)

    if not request.is_secure():

        raise PermissionDenied(
            "La sincronización requiere una conexión HTTPS."
        )

    if SincronizacionSITPRECO.objects.filter(
        estado="EN_CURSO"
    ).exists():

        messages.warning(

            request,

            "Ya existe una sincronización en curso."

        )

        return redirect("sincronizacion:inicio")

    fuente = request.POST.get("fuente", "")
    if fuente == "transparencia":
        formulario = SincronizacionTransparenciaForm(
            request.POST, auto_id="trans_%s"
        )
    elif fuente == "admin":
        formulario = SincronizacionAdministrativaForm(
            request.POST, auto_id="admin_%s"
        )
    else:
        return HttpResponseBadRequest("Origen de sincronización incorrecto.")

    if not formulario.is_valid():
        return render(
            request, "sincronizacion/inicio.html",
            obtener_contexto(formulario, fuente), status=400
        )

    token = formulario.cleaned_data.pop("token")
    if fuente == "admin":
        modulos = ["admin"]
        permitir_diferencia = False
    else:
        modulos = formulario.cleaned_data["modulos"]
        permitir_diferencia = formulario.cleaned_data["permitir_diferencia_publicos"]

    try:

        iniciar_sincronizacion(

            request=request,

            token=token,

            permitir_diferencia=permitir_diferencia,
            modulos=modulos

        )

        messages.success(

            request,

            "La sincronización ha comenzado correctamente."

        )

    except IntegrityError:

        if SincronizacionSITPRECO.objects.filter(
            estado="EN_CURSO"
        ).exists():

            messages.warning(

                request,

                "Otro administrador inició una sincronización."

            )

        else:

            logger.error(
                "Error de integridad al iniciar SITPRECO."
            )

            messages.error(

                request,

                "No se pudo registrar la sincronización."

            )

    except ErrorInicioSincronizacion as error:

        messages.error(
            request,
            str(error)
        )

    except Exception:

        logger.error(
            "Error interno al iniciar sincronizacion SITPRECO."
        )

        messages.error(

            request,

            "No se pudo iniciar la sincronización. "
            "Verifique el registro del sistema."

        )

    finally:

        token = None

    return redirect("sincronizacion:inicio")


# ==========================================
# CONSULTAR PROGRESO
# ==========================================

@never_cache
@login_required
@require_GET
def estado(request, codigo):

    verificar_permiso(request)

    registro = get_object_or_404(

        SincronizacionSITPRECO,

        codigo=codigo

    )

    return JsonResponse({

        "codigo": str(registro.codigo),

        "estado": registro.estado,

        "estado_nombre": registro.get_estado_display(),

        "fase": registro.fase,

        "mensaje": registro.mensaje,

        "publicos_api": registro.publicos_api,

        "publicos_recibidos": registro.publicos_recibidos,

        "financieros_api": registro.financieros_api,

        "financieros_recibidos": (
            registro.financieros_recibidos
        ),

        "total_procesados": registro.total_procesados,

        "modulos": registro.modulos,
        "resultados": registro.resultados,
        "finalizado": registro.estado != "EN_CURSO",

    })
