import logging
import os
import subprocess
import sys

from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from auditoria.models import EventoAuditoria
from auditoria.servicios import registrar_evento

from .models import SincronizacionSITPRECO


logger = logging.getLogger(__name__)

MODULOS = {
    "funcionarios": "Funcionarios y catálogo de entidades",
    "denuncias": "Denuncias SITPRECO",
    "admin": "Gestión Administrativa de Denuncias",
}


def preparar_resultados(modulos):
    return {
        modulo: {
            "nombre": MODULOS[modulo],
            "estado": "PENDIENTE",
            "cantidad": None,
            "mensaje": "En espera",
        }
        for modulo in modulos
    }


BASE_DIR = Path(settings.BASE_DIR)


# ==========================================
# EXCEPCIONES
# ==========================================

class ErrorInicioSincronizacion(Exception):
    pass


# ==========================================
# ACTUALIZAR ESTADO Y AUDITORIA
# ==========================================

def actualizar(codigo, **campos):

    campos["fecha_actualizacion"] = timezone.now()

    cantidad = SincronizacionSITPRECO.objects.filter(
        codigo=codigo,
        estado=SincronizacionSITPRECO.Estado.EN_CURSO
    ).update(**campos)

    estados_finales = (

        SincronizacionSITPRECO.Estado.EXITOSA,

        SincronizacionSITPRECO.Estado.ERROR,

        SincronizacionSITPRECO.Estado.INTERRUMPIDA,

    )

    if (
        cantidad == 1
        and campos.get("estado") in estados_finales
    ):

        registro = (
            SincronizacionSITPRECO.objects
            .select_related("solicitado_por")
            .get(codigo=codigo)
        )

        exitosa = (
            registro.estado == "EXITOSA"
        )

        resultado = (

            EventoAuditoria.Resultado.EXITOSO

            if exitosa

            else EventoAuditoria.Resultado.FALLIDO

        )

        try:

            registrar_evento(

                accion=(
                    EventoAuditoria.Accion.EJECUCION_IMPORTACION
                ),

                usuario=registro.solicitado_por,

                resultado=resultado,

                modulo="sincronizacion",

                recurso="sitpreco",

                descripcion=(
                    f"Sincronización SITPRECO "
                    f"{registro.get_estado_display()} | "
                    f"{registro.codigo}"
                ),

                cantidad_registros=(
                    registro.total_procesados
                    if exitosa
                    else None
                ),

                detalles={

                    "operacion": "SINCRONIZACION_SITPRECO",

                    "estado": registro.estado,
                    "modulos": registro.modulos,
                    "resultados": registro.resultados,

                    "cantidad_registros": (
                        registro.total_procesados
                    ),

                },

                obligatorio=False

            )

        except Exception:

            logger.error(
                "No se pudo registrar la auditoria "
                "de finalizacion SITPRECO. Codigo: %s",
                codigo
            )

    return cantidad


# ==========================================
# INICIAR SINCRONIZACION
# ==========================================

@sensitive_variables("token")
def iniciar_sincronizacion(
    request,
    token,
    permitir_diferencia=False,
    modulos=None,
):
    modulos = ["funcionarios"] if modulos is None else list(modulos)
    if (
        not modulos
        or any(m not in MODULOS for m in modulos)
        or len(set(modulos)) != len(modulos)
        or ("admin" in modulos and modulos != ["admin"])
        or (permitir_diferencia and "funcionarios" not in modulos)
    ):
        raise ErrorInicioSincronizacion("Selección de módulos incorrecta.")

    modulos = [m for m in MODULOS if m in modulos]


    # ======================================
    # CREAR REGISTRO Y AUDITORIA OBLIGATORIA
    # ======================================

    with transaction.atomic():

        registro = SincronizacionSITPRECO.objects.create(

            solicitado_por=request.user,

            estado=SincronizacionSITPRECO.Estado.EN_CURSO,

            fase="Preparando sincronización",
            modulos=modulos,
            resultados=preparar_resultados(modulos)

        )

        registrar_evento(

            accion=(
                EventoAuditoria.Accion.CONFIRMACION_IMPORTACION
            ),

            request=request,

            resultado=EventoAuditoria.Resultado.EXITOSO,

            modulo="sincronizacion",

            recurso="sitpreco",

            descripcion=(
                "Inicio autorizado de sincronización "
                f"SITPRECO | {registro.codigo}"
            ),

            detalles={
                "modulos": modulos,
                "operacion": (

                    "SINCRONIZACION_SITPRECO_CON_DIFERENCIA"

                    if permitir_diferencia

                    else "SINCRONIZACION_SITPRECO"

                )

            },

            obligatorio=True

        )

    # ======================================
    # PREPARAR COMANDO
    # ======================================

    comando = [

        sys.executable,

        "-u",

        str(BASE_DIR / "manage.py"),

        "ejecutar_centro_sitpreco",

        str(registro.codigo),

    ]

    if permitir_diferencia:

        comando.append(
            "--permitir-diferencia-publicos"
        )

    entorno = os.environ.copy()

    entorno["PYTHONIOENCODING"] = "utf-8"

    # ======================================
    # INICIAR PROCESO INDEPENDIENTE
    # ======================================

    try:

        proceso = subprocess.Popen(

            comando,

            cwd=str(BASE_DIR),

            stdin=subprocess.PIPE,

            stdout=subprocess.DEVNULL,

            stderr=subprocess.DEVNULL,

            text=True,

            encoding="utf-8",

            env=entorno,

            shell=False,

            creationflags=getattr(
                subprocess,
                "CREATE_NO_WINDOW",
                0
            )

        )

    except OSError:

        actualizar(

            registro.codigo,

            estado="ERROR",

            fase="Finalizado",

            mensaje=(
                "No se pudo iniciar el proceso "
                "de sincronización."
            ),

            fecha_fin=timezone.now()

        )

        raise ErrorInicioSincronizacion(
            "No se pudo iniciar la sincronización."
        ) from None

    # ======================================
    # ENTREGAR TOKEN SIN GUARDARLO
    # ======================================

    try:

        with proceso.stdin as entrada:

            entrada.write(token + "\n")

            entrada.flush()

    except OSError:

        raise ErrorInicioSincronizacion(

            "No se pudo confirmar la entrega del token. "
            "Verifique el estado de la sincronización."

        ) from None

    finally:

        token = None

    return registro
