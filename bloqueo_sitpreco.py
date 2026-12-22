import msvcrt
import sys

from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent

ARCHIVO_BLOQUEO = (
    BASE_DIR
    / "logs"
    / "sincronizacion_sitpreco.lock"
)


def ejecutar_con_bloqueo(funcion):

    ARCHIVO_BLOQUEO.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with ARCHIVO_BLOQUEO.open("a+b") as archivo:

        archivo.seek(0)

        try:

            msvcrt.locking(
                archivo.fileno(),
                msvcrt.LK_NBLCK,
                1
            )

        except OSError:

            print(
                "No se pudo obtener el bloqueo de sincronizacion. "
                "Puede existir otra sincronizacion en curso.",
                file=sys.stderr
            )

            return 2

        try:

            return funcion()

        finally:

            archivo.seek(0)

            msvcrt.locking(
                archivo.fileno(),
                msvcrt.LK_UNLCK,
                1
            )