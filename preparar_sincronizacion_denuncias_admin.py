import re
import shutil

from pathlib import Path
from datetime import datetime
from textwrap import indent


def reemplazar(codigo, anterior, nuevo):

    if codigo.count(anterior) != 1:

        raise RuntimeError(
            f"No se encontro una coincidencia unica: {anterior}"
        )

    return codigo.replace(anterior, nuevo, 1)


# ==========================================
# PREPARAR DESCARGADORES
# ==========================================

def preparar_descargador(ruta):

    codigo = ruta.read_text(
        encoding="utf-8-sig"
    )

    if "--token-stdin" in codigo:

        raise RuntimeError(
            f"Archivo previamente actualizado: {ruta}"
        )

    codigo = reemplazar(

        codigo,

        "import json",

        "import argparse\nimport sys\nimport json"

    )

    codigo = reemplazar(

        codigo,

        "def main():",

        '''def main():

    global CARPETA, ARCHIVO

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--token-stdin",
        action="store_true"
    )

    parser.add_argument(
        "--archivo",
        type=Path,
        default=None
    )

    argumentos = parser.parse_args()

    if argumentos.archivo is not None:

        ARCHIVO = argumentos.archivo.resolve()

        CARPETA = ARCHIVO.parent
'''

    )

    patron = (
        r'(?m)^    token = getpass\(\s*'
        r'["\'][^"\'\r\n]*["\']\s*\)\.strip\(\)'
    )

    coincidencias = list(
        re.finditer(patron, codigo)
    )

    if len(coincidencias) != 1:

        raise RuntimeError(
            f"No se encontro la solicitud del token: {ruta}"
        )

    original = coincidencias[0].group(0)

    nuevo = (

        '    if argumentos.token_stdin:\n\n'

        '        token = sys.stdin.readline(16385).strip()\n\n'

        '    else:\n\n'

        + indent(original, "    ")

        + '''

    if len(token) > 16384:

        print("Longitud de token incorrecta.")

        return 1
'''

    )

    return reemplazar(

        codigo,

        original,

        nuevo

    )


# ==========================================
# PREPARAR IMPORTADOR
# ==========================================

def preparar_importador(ruta):

    codigo = ruta.read_text(
        encoding="utf-8-sig"
    )

    if "--archivo-denuncias" in codigo:

        raise RuntimeError(
            "El importador ya fue actualizado."
        )

    codigo = reemplazar(

        codigo,

        "def main():",

        """def main():

    global ARCHIVO_DENUNCIAS, ARCHIVO_ENTIDADES"""

    )

    codigo = reemplazar(

        codigo,

        "    argumentos = parser.parse_args()",

        '''    parser.add_argument(
        "--archivo-denuncias",
        type=Path,
        default=ARCHIVO_DENUNCIAS
    )

    parser.add_argument(
        "--archivo-entidades",
        type=Path,
        default=ARCHIVO_ENTIDADES
    )

    argumentos = parser.parse_args()

    ARCHIVO_DENUNCIAS = (
        argumentos.archivo_denuncias.resolve()
    )

    ARCHIVO_ENTIDADES = (
        argumentos.archivo_entidades.resolve()
    )'''

    )

    return codigo


# ==========================================
# ARCHIVOS A MODIFICAR
# ==========================================

ruta_denuncias = Path(
    "descargar_denuncias_admin_completa.py"
)

ruta_entidades = Path(
    "descargar_entidades_admin.py"
)

ruta_importador = Path(
    "importar_denuncias_admin.py"
)

archivos = {

    ruta_denuncias: preparar_descargador(
        ruta_denuncias
    ),

    ruta_entidades: preparar_descargador(
        ruta_entidades
    ),

    ruta_importador: preparar_importador(
        ruta_importador
    ),

}


# ==========================================
# VALIDAR SINTAXIS
# ==========================================

for ruta, codigo in archivos.items():

    compile(
        codigo,
        str(ruta),
        "exec"
    )

    print("SINTAXIS CORRECTA:", ruta)


# ==========================================
# CREAR RESPALDOS
# ==========================================

fecha = datetime.now().strftime(
    "%Y%m%d_%H%M%S_%f"
)

respaldo = (

    Path.home()

    / "Respaldos_Codigo_PlataformaBI"

    / f"sincronizacion_admin_{fecha}"

)

respaldo.mkdir(
    parents=True,
    exist_ok=False
)

for ruta in archivos:

    shutil.copy2(

        ruta,

        respaldo / ruta.name

    )


# ==========================================
# APLICAR CAMBIOS
# ==========================================

try:

    for ruta, codigo in archivos.items():

        ruta.write_text(

            codigo,

            encoding="utf-8"

        )

        print("ACTUALIZADO:", ruta)

except Exception:

    for ruta in archivos:

        shutil.copy2(

            respaldo / ruta.name,

            ruta

        )

    raise


print("=" * 60)

print("PREPARACION FINALIZADA CORRECTAMENTE")

print("RESPALDO:", respaldo)

print("=" * 60)