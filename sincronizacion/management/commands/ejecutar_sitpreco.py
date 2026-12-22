import os
import re
import subprocess
import sys

from pathlib import Path
from uuid import UUID

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from sincronizacion.models import SincronizacionSITPRECO
from sincronizacion.servicios import actualizar

# ==========================================
# CONFIGURACION
# ==========================================

BASE_DIR = Path(settings.BASE_DIR)

SCRIPT = BASE_DIR / "sincronizar_sitpreco.py"

PATRON_PROGRESO = re.compile(
    r"(PUBLICOS|FINANCIEROS) \| "
    r"Descargados: (\d+) de (\d+)"
)


# ==========================================
# ACTUALIZAR ESTADO
# ==========================================



# ==========================================
# COMANDO DE EJECUCION
# ==========================================

class Command(BaseCommand):

    help = "Ejecutar sincronizacion SITPRECO en segundo plano"

    def add_arguments(self, parser):

        parser.add_argument(
            "codigo",
            type=str
        )

        parser.add_argument(
            "--permitir-diferencia-publicos",
            action="store_true"
        )

    def handle(self, *args, **options):

        try:

            codigo = UUID(options["codigo"])

        except ValueError:

            self.stderr.write("Codigo incorrecto.")

            return

        # ==================================
        # VERIFICAR REGISTRO Y RESERVAR TAREA
        # ==================================

        reservado = (
            SincronizacionSITPRECO.objects.filter(
                codigo=codigo,
                estado=SincronizacionSITPRECO.Estado.EN_CURSO,
                fase="Preparando sincronización"
            ).update(
                fase="Validando token",
                fecha_actualizacion=timezone.now()
            )
        )

        if reservado != 1:

            self.stderr.write(
                "La tarea no existe o ya fue iniciada."
            )

            return

        proceso = None
        token = None

        publicos = 0
        financieros = 0

        diferencia_autorizada = False
        importacion_confirmada = False

        try:

            # ==============================
            # RECIBIR TOKEN
            # ==============================

            token = sys.stdin.readline(16385).strip()

            if (
                not token
                or len(token) > 16384
                or any(c.isspace() for c in token)
            ):

                actualizar(
                    codigo,
                    estado="ERROR",
                    fase="Finalizado",
                    mensaje="Token ausente o incorrecto.",
                    fecha_fin=timezone.now()
                )

                return

            if not SCRIPT.is_file():

                actualizar(
                    codigo,
                    estado="ERROR",
                    fase="Finalizado",
                    mensaje="No se encontro el script SITPRECO.",
                    fecha_fin=timezone.now()
                )

                return

            # ==============================
            # PREPARAR PROCESO
            # ==============================

            comando = [

                sys.executable,

                "-u",

                str(SCRIPT),

                "--aplicar",

                "--token-stdin",

            ]

            if options["permitir_diferencia_publicos"]:

                comando.append(
                    "--permitir-diferencia-publicos"
                )

            entorno = os.environ.copy()

            entorno["PYTHONIOENCODING"] = "utf-8"

            actualizar(
                codigo,
                fase="Iniciando descarga de funcionarios"
            )

            # ==============================
            # EJECUTAR SCRIPT
            # ==============================

            proceso = subprocess.Popen(
                comando,
                cwd=str(BASE_DIR),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=entorno,
                shell=False
            )

            # Enviar el token por entrada estandar.

            proceso.stdin.write(token + "\n")

            proceso.stdin.close()

            token = None

            # ==============================
            # LEER PROGRESO
            # ==============================

            mensaje_error = (
                "La sincronizacion no pudo finalizar."
            )

            for linea in proceso.stdout:

                progreso = PATRON_PROGRESO.search(
                    linea
                )

                if progreso:

                    tipo = progreso.group(1)

                    recibidos = int(
                        progreso.group(2)
                    )

                    total_api = int(
                        progreso.group(3)
                    )

                    faltantes = max(
                        total_api - recibidos,
                        0
                    )

                    if tipo == "PUBLICOS":

                        publicos = recibidos

                        actualizar(
                            codigo,
                            fase="Descargando funcionarios publicos",
                            publicos_api=total_api,
                            publicos_recibidos=recibidos,
                            publicos_faltantes=faltantes
                        )

                    else:

                        financieros = recibidos

                        actualizar(
                            codigo,
                            fase="Descargando funcionarios financieros",
                            financieros_api=total_api,
                            financieros_recibidos=recibidos,
                            financieros_faltantes=faltantes
                        )

                # ==========================
                # IMPORTACION
                # ==========================

                if (
                    "Iniciando actualizacion de PostgreSQL."
                    in linea
                ):

                    actualizar(
                        codigo,
                        fase="Actualizando base de datos"
                    )

                if (
                    "BASE DE DATOS ACTUALIZADA CORRECTAMENTE."
                    in linea
                ):

                    importacion_confirmada = True

                if (
                    "BASE DE DATOS ACTUALIZADA "
                    "CON DESCARGA PARCIAL AUTORIZADA."
                    in linea
                ):

                    importacion_confirmada = True

                    diferencia_autorizada = True

                if (
                    "Token vencido o acceso no autorizado"
                    in linea
                ):

                    mensaje_error = (
                        "Token vencido o acceso no autorizado."
                    )

                elif "Descarga incompleta" in linea:

                    mensaje_error = (
                        "La descarga no supero "
                        "la validacion de integridad."
                    )

                elif (
                    "bloqueo de sincronizacion"
                    in linea
                ):

                    mensaje_error = (
                        "Existe un bloqueo de sincronizacion."
                    )

            proceso.stdout.close()

            resultado = proceso.wait()

            # ==============================
            # FINALIZACION
            # ==============================

            if resultado == 0 and importacion_confirmada:

                actualizar(
                    codigo,
                    estado="EXITOSA",
                    fase="Finalizado",
                    mensaje="Sincronizacion realizada correctamente.",
                    total_procesados=(
                        publicos + financieros
                    ),
                    diferencia_autorizada=(
                        diferencia_autorizada
                    ),
                    fecha_fin=timezone.now()
                )

            else:

                actualizar(
                    codigo,
                    estado="ERROR",
                    fase="Finalizado",
                    mensaje=mensaje_error,
                    fecha_fin=timezone.now()
                )

        except Exception:

            if proceso is not None:

                if proceso.poll() is None:

                    proceso.terminate()

                    try:

                        proceso.wait(timeout=15)

                    except subprocess.TimeoutExpired:

                        proceso.kill()

                        proceso.wait()

                if proceso.stdin:

                    proceso.stdin.close()

                if proceso.stdout:

                    proceso.stdout.close()

            actualizar(
                codigo,
                estado="ERROR",
                fase="Finalizado",
                mensaje=(
                    "Error interno. Verifique el registro "
                    "de sincronizacion antes de reintentar."
                ),
                fecha_fin=timezone.now()
            )

        finally:

            token = None