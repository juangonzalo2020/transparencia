from pathlib import Path
from datetime import datetime
import shutil


ruta_descarga = Path(
    "descargar_denuncias_sitpreco.py"
)

ruta_importacion = Path(
    "importar_denuncias_sitpreco.py"
)

descarga = ruta_descarga.read_text(
    encoding="utf-8-sig"
)

importacion = ruta_importacion.read_text(
    encoding="utf-8-sig"
)


def reemplazar(codigo, anterior, nuevo):

    if codigo.count(anterior) != 1:

        raise RuntimeError(
            f"No se encontro una coincidencia unica: {anterior}"
        )

    return codigo.replace(anterior, nuevo, 1)


# ==========================================
# EVITAR ACTUALIZACIONES REPETIDAS
# ==========================================

if "--token-stdin" in descarga or "--archivo" in importacion:

    raise RuntimeError(
        "Los scripts ya fueron modificados total o parcialmente."
    )


# ==========================================
# MODIFICAR DESCARGADOR
# ==========================================

descarga = reemplazar(

    descarga,

    "import json",

    "import argparse\nimport sys\nimport json"

)

anterior = '''def main():

    token = getpass(
        "Ingrese el Bearer Token de SITPRECO: "
    ).strip()'''

nuevo = '''def main():

    parser = argparse.ArgumentParser(
        description="Descarga de denuncias SITPRECO"
    )

    parser.add_argument(
        "--token-stdin",
        action="store_true",
        help="Recibir el token mediante entrada estandar"
    )

    argumentos = parser.parse_args()

    if argumentos.token_stdin:

        token = sys.stdin.readline(16385).strip()

    else:

        token = getpass(
            "Ingrese el Bearer Token de SITPRECO: "
        ).strip()

    if len(token) > 16384:

        print("Longitud de token incorrecta.")

        return 1'''

descarga = reemplazar(
    descarga,
    anterior,
    nuevo
)


# ==========================================
# MODIFICAR IMPORTADOR
# ==========================================

importacion = reemplazar(

    importacion,

    "def cargar_archivo():",

    """def cargar_archivo(ruta=None):

    ruta = Path(ruta) if ruta is not None else ARCHIVO"""

)

importacion = reemplazar(

    importacion,

    "if not ARCHIVO.is_file():",

    "if not ruta.is_file():"

)

importacion = reemplazar(

    importacion,

    "with ARCHIVO.open(",

    "with ruta.open("

)

importacion = reemplazar(

    importacion,

    "    argumentos = parser.parse_args()",

    '''    parser.add_argument(
        "--archivo",
        type=Path,
        default=ARCHIVO,
        help="Ruta del archivo JSON de denuncias"
    )

    argumentos = parser.parse_args()'''

)

importacion = reemplazar(

    importacion,

    "registros, fecha_descarga = cargar_archivo()",

    "registros, fecha_descarga = cargar_archivo(argumentos.archivo)"

)


# ==========================================
# VALIDAR SINTAXIS
# ==========================================

compile(
    descarga,
    str(ruta_descarga),
    "exec"
)

compile(
    importacion,
    str(ruta_importacion),
    "exec"
)


# ==========================================
# CREAR RESPALDOS
# ==========================================

fecha = datetime.now().strftime(
    "%Y%m%d_%H%M%S_%f"
)

respaldo = (
    Path.home()
    / "Respaldos_Codigo_PlataformaBI"
    / f"sincronizacion_denuncias_{fecha}"
)

respaldo.mkdir(
    parents=True,
    exist_ok=False
)

shutil.copy2(
    ruta_descarga,
    respaldo / ruta_descarga.name
)

shutil.copy2(
    ruta_importacion,
    respaldo / ruta_importacion.name
)


# ==========================================
# GUARDAR CAMBIOS
# ==========================================

try:

    ruta_descarga.write_text(
        descarga,
        encoding="utf-8"
    )

    ruta_importacion.write_text(
        importacion,
        encoding="utf-8"
    )

except Exception:

    shutil.copy2(
        respaldo / ruta_descarga.name,
        ruta_descarga
    )

    shutil.copy2(
        respaldo / ruta_importacion.name,
        ruta_importacion
    )

    raise


print("=" * 60)

print("ACTUALIZACION FINALIZADA CORRECTAMENTE")

print("Descargador preparado para token por stdin.")

print("Importador preparado para archivos temporales.")

print("Respaldo:", respaldo)

print("=" * 60)