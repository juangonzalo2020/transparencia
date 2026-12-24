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

CARPETA_RESTRINGIDA = (

    Path.home()

    / "sitpreco_admin_restringido"

)

SCRIPT_DENUNCIAS = (

    BASE_DIR

    / "descargar_denuncias_admin_completa.py"

)

SCRIPT_ENTIDADES = (

    BASE_DIR

    / "descargar_entidades_admin.py"

)

SCRIPT_IMPORTACION = (

    BASE_DIR

    / "actualizar_denuncias_admin.py"

)


class ErrorSincronizacion(Exception):

    pass


# ==========================================
# EJECUTAR DESCARGA
# ==========================================

def descargar(script, archivo, token):

    resultado = subprocess.run(

        [

            sys.executable,

            str(script),

            "--token-stdin",

            "--archivo",

            str(archivo),

        ],

        input=token + "\n",

        text=True,

        cwd=archivo.parent,

        timeout=1800,

        check=False

    )

    if resultado.returncode != 0:

        raise ErrorSincronizacion(
            f"Descarga incorrecta: {script.name}"
        )

    if not archivo.is_file():

        raise ErrorSincronizacion(
            "No se genero el archivo esperado."
        )

    if archivo.stat().st_size == 0:

        raise ErrorSincronizacion(
            "El archivo descargado esta vacio."
        )


# ==========================================
# PROCESO PRINCIPAL
# ==========================================

def main():

    parser = argparse.ArgumentParser(

        description=(
            "Sincronizacion administrativa SITPRECO"
        )

    )

    parser.add_argument(

        "--aplicar",

        action="store_true"

    )

    parser.add_argument(

        "--token-stdin",

        action="store_true"

    )

    parser.add_argument(
        "--conciliar-relaciones",
        action="store_true",
        help="Conciliar participantes y actos autorizados"
    )

    argumentos = parser.parse_args()

    if argumentos.conciliar_relaciones and not argumentos.aplicar:

        parser.error(
            "La conciliacion requiere --aplicar."
        )

    inicio = time.monotonic()

    token = None

    try:

        # ==================================
        # VERIFICACION DE ARCHIVOS
        # ==================================

        for script in (

            SCRIPT_DENUNCIAS,

            SCRIPT_ENTIDADES,

            SCRIPT_IMPORTACION,

        ):

            if not script.is_file():

                raise ErrorSincronizacion(
                    f"No se encontro: {script.name}"
                )

        if not CARPETA_RESTRINGIDA.is_dir():

            raise ErrorSincronizacion(
                "No existe la carpeta restringida administrativa."
            )

        # ==================================
        # RECIBIR TOKEN
        # ==================================

        if argumentos.token_stdin:

            token = sys.stdin.readline(16385).strip()

        else:

            token = getpass(

                "Ingrese el Bearer Token de SITPRECO ADMIN: "

            ).strip()

        if len(token) > 16384:

            raise ErrorSincronizacion(
                "Longitud de token incorrecta."
            )

        if token.lower().startswith("bearer "):

            token = token[7:].strip()

        if not token:

            raise ErrorSincronizacion(
                "Token no proporcionado."
            )

        if any(caracter.isspace() for caracter in token):

            raise ErrorSincronizacion(
                "Formato de token incorrecto."
            )

        print("=" * 65)

        print("SINCRONIZACION ADMINISTRATIVA SITPRECO")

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

            prefix="sincronizacion_admin_",

            dir=CARPETA_RESTRINGIDA

        ) as temporal:

            carpeta = Path(temporal)

            archivo_denuncias = (

                carpeta

                / "denuncias_admin_completa.json"

            )

            archivo_entidades = (

                carpeta

                / "entidades_admin.json"

            )

            # ==============================
            # DESCARGA DE DENUNCIAS
            # ==============================

            print(
                "FASE 1: DESCARGANDO DENUNCIAS ADMINISTRATIVAS"
            )

            descargar(

                SCRIPT_DENUNCIAS,

                archivo_denuncias,

                token

            )

            # ==============================
            # DESCARGA DE ENTIDADES
            # ==============================

            print(
                "FASE 2: DESCARGANDO ENTIDADES ADMINISTRATIVAS"
            )

            descargar(

                SCRIPT_ENTIDADES,

                archivo_entidades,

                token

            )

            token = None

            # ==============================
            # PREPARAR IMPORTACION
            # ==============================

            comando = [

                sys.executable,

                str(SCRIPT_IMPORTACION),

                "--archivo-denuncias",

                str(archivo_denuncias),

                "--archivo-entidades",

                str(archivo_entidades),

            ]

            # ==============================
            # VALIDAR INFORMACION
            # ==============================

            print(
                "FASE 3: VALIDANDO INFORMACION"
            )

            resultado = subprocess.run(

                comando,

                cwd=BASE_DIR,

                check=False

            )

            if resultado.returncode != 0:

                raise ErrorSincronizacion(
                    "Los datos no superaron la validacion."
                )

            # ==============================
            # ACTUALIZAR BASE DE DATOS
            # ==============================

            if argumentos.aplicar:

                print(
                    "FASE 4: ACTUALIZANDO POSTGRESQL"
                )

                resultado = subprocess.run(

                    comando + ["--aplicar"] + (
                        ["--conciliar-relaciones"]
                        if argumentos.conciliar_relaciones
                        else []
                    ),

                    cwd=BASE_DIR,

                    check=False

                )

                if resultado.returncode != 0:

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

        duracion = time.monotonic() - inicio

        print("=" * 65)

        print(
            "SINCRONIZACION ADMINISTRATIVA FINALIZADA CORRECTAMENTE"
        )

        print(
            f"Duracion: {duracion:.2f} segundos"
        )

        print("=" * 65)

        return 0

    except ErrorSincronizacion as error:

        print(
            "SINCRONIZACION CANCELADA:", error
        )

        return 1

    except subprocess.TimeoutExpired:

        print(
            "SINCRONIZACION CANCELADA: Tiempo de descarga agotado."
        )

        return 1

    except KeyboardInterrupt:

        print(
            "SINCRONIZACION INTERRUMPIDA."
        )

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