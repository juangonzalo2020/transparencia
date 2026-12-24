import argparse
import subprocess
import sys
import tempfile
import time

from getpass import getpass
from pathlib import Path


# ==========================================
# CONFIGURACION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent

SCRIPT_DESCARGA = (
    BASE_DIR / "descargar_denuncias_sitpreco.py"
)

SCRIPT_IMPORTACION = (
    BASE_DIR / "importar_denuncias_sitpreco.py"
)


# ==========================================
# ERROR DE SINCRONIZACION
# ==========================================

class ErrorSincronizacion(Exception):

    pass


# ==========================================
# PROCESO PRINCIPAL
# ==========================================

def main():

    parser = argparse.ArgumentParser(

        description=(
            "Sincronizacion de denuncias SITPRECO"
        )

    )

    parser.add_argument(

        "--aplicar",

        action="store_true",

        help="Actualizar PostgreSQL"

    )

    parser.add_argument(

        "--token-stdin",

        action="store_true",

        help="Recibir el token mediante entrada estandar"

    )

    argumentos = parser.parse_args()

    inicio = time.monotonic()

    token = None

    try:

        # ==================================
        # VALIDAR ARCHIVOS
        # ==================================

        if not SCRIPT_DESCARGA.is_file():

            raise ErrorSincronizacion(
                "No se encontro el script de descarga."
            )

        if not SCRIPT_IMPORTACION.is_file():

            raise ErrorSincronizacion(
                "No se encontro el script de importacion."
            )

        # ==================================
        # SOLICITAR TOKEN
        # ==================================

        if argumentos.token_stdin:

            token = sys.stdin.readline(16385).strip()

        else:

            token = getpass(
                "Ingrese el Bearer Token de SITPRECO: "
            ).strip()

        if len(token) > 16384:

            raise ErrorSincronizacion(
                "Longitud de token incorrecta."
            )

        if token.lower().startswith("bearer "):

            token = token[7:].strip()

        if not token:

            raise ErrorSincronizacion(
                "Debe proporcionar un token vigente."
            )

        if any(caracter.isspace() for caracter in token):

            raise ErrorSincronizacion(
                "Formato de token incorrecto."
            )

        print("=" * 65)

        print("SINCRONIZACION DE DENUNCIAS SITPRECO")

        print("=" * 65)

        print(

            "Modo:",

            "ACTUALIZACION"
            if argumentos.aplicar
            else "VALIDACION"

        )

        # ==================================
        # CARPETA TEMPORAL
        # ==================================

        with tempfile.TemporaryDirectory(

            prefix="sitpreco_denuncias_"

        ) as temporal:

            carpeta = Path(temporal)

            archivo = (

                carpeta

                / "descarga_denuncias"

                / "denuncias_sitpreco.json"

            )

            # ==============================
            # DESCARGAR DENUNCIAS
            # ==============================

            print("FASE 1: DESCARGANDO DENUNCIAS")

            proceso = subprocess.run(

                [
                    sys.executable,
                    str(SCRIPT_DESCARGA),
                    "--token-stdin",
                ],

                input=token + "\n",

                text=True,

                cwd=carpeta,

                timeout=1800,

                check=False

            )

            token = None

            if proceso.returncode != 0:

                raise ErrorSincronizacion(
                    "No se completo la descarga de denuncias."
                )

            if not archivo.is_file():

                raise ErrorSincronizacion(
                    "No se genero el archivo de descarga."
                )

            if archivo.stat().st_size == 0:

                raise ErrorSincronizacion(
                    "El archivo descargado esta vacio."
                )

            # ==============================
            # VALIDAR DESCARGA
            # ==============================

            print("FASE 2: VALIDANDO DESCARGA")

            comando_importacion = [

                sys.executable,

                str(SCRIPT_IMPORTACION),

                "--archivo",

                str(archivo),

            ]

            proceso = subprocess.run(

                comando_importacion,

                cwd=BASE_DIR,

                check=False

            )

            if proceso.returncode != 0:

                raise ErrorSincronizacion(
                    "La descarga no supero la validacion."
                )

            # ==============================
            # ACTUALIZAR POSTGRESQL
            # ==============================

            if argumentos.aplicar:

                print("FASE 3: ACTUALIZANDO POSTGRESQL")

                proceso = subprocess.run(

                    comando_importacion + ["--aplicar"],

                    cwd=BASE_DIR,

                    check=False

                )

                if proceso.returncode != 0:

                    raise ErrorSincronizacion(
                        "La importacion no fue exitosa."
                    )

                print(
                    "BASE DE DATOS ACTUALIZADA."
                )

            else:

                print(
                    "MODO VALIDACION: PostgreSQL no fue modificado."
                )

        # ==================================
        # RESULTADO FINAL
        # ==================================

        duracion = (
            time.monotonic() - inicio
        )

        print("=" * 65)

        print("SINCRONIZACION FINALIZADA CORRECTAMENTE")

        print(
            f"Duracion: {duracion:.2f} segundos"
        )

        print("=" * 65)

        return 0

    except ErrorSincronizacion as error:

        print("SINCRONIZACION CANCELADA:", error)

        return 1

    except subprocess.TimeoutExpired:

        print(
            "SINCRONIZACION CANCELADA: "
            "Tiempo de descarga agotado."
        )

        return 1

    except KeyboardInterrupt:

        print("SINCRONIZACION INTERRUMPIDA.")

        return 1

    except Exception as error:

        print(
            "ERROR DE SINCRONIZACION:",
            type(error).__name__
        )

        return 1

    finally:

        token = None


if __name__ == "__main__":

    sys.exit(main())