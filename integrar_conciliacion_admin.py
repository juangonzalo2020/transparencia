import re
import shutil

from pathlib import Path
from datetime import datetime


ruta_importador = Path(
    "actualizar_denuncias_admin.py"
)

ruta_sincronizador = Path(
    "sincronizar_denuncias_admin.py"
)

importador = ruta_importador.read_text(
    encoding="utf-8-sig"
)

sincronizador = ruta_sincronizador.read_text(
    encoding="utf-8-sig"
)


def reemplazar(codigo, anterior, nuevo):

    if codigo.count(anterior) != 1:

        raise RuntimeError(
            f"No se encontro coincidencia unica: {anterior}"
        )

    return codigo.replace(anterior, nuevo, 1)


if (
    "--conciliar-relaciones" in importador
    or "--conciliar-relaciones" in sincronizador
):

    raise RuntimeError(
        "La conciliacion ya fue integrada."
    )


# ==========================================
# IMPORTADOR
# ==========================================

importador = reemplazar(

    importador,

    "import importar_denuncias_admin as origen",

    """import importar_denuncias_admin as origen

from conciliacion_denuncias_admin import (
    conciliar_relaciones,
    ErrorConciliacion,
)"""

)

importador = reemplazar(

    importador,

    "def actualizar(datos):",

    "def actualizar(datos, conciliar=False):"

)

patron = (

    r'(?m)^                cursor\.executemany\('

    r'\s*"""\s*INSERT INTO '

    r'sitpreco\.denuncias_admin_cargas'

)

coincidencias = list(
    re.finditer(patron, importador)
)

if len(coincidencias) != 1:

    raise RuntimeError(
        "No se encontro el registro de historial."
    )

posicion = coincidencias[0].start()

importador = (

    importador[:posicion]

    + """                if conciliar:

                    conciliar_relaciones(
                        cursor,
                        datos
                    )

"""

    + importador[posicion:]

)


# ==========================================
# OPCION DE CONCILIACION
# ==========================================

opcion = '''    parser.add_argument(
        "--conciliar-relaciones",
        action="store_true",
        help="Conciliar participantes y actos autorizados"
    )

    argumentos = parser.parse_args()

    if argumentos.conciliar_relaciones and not argumentos.aplicar:

        parser.error(
            "La conciliacion requiere --aplicar."
        )'''

importador = reemplazar(

    importador,

    "    argumentos = parser.parse_args()",

    opcion

)

importador = reemplazar(

    importador,

    "            actualizar(datos)",

    """            actualizar(
                datos,
                conciliar=argumentos.conciliar_relaciones
            )"""

)

importador = reemplazar(

    importador,

    "        ErrorActualizacion,",

    """        ErrorActualizacion,
        ErrorConciliacion,"""

)


# ==========================================
# SINCRONIZADOR
# ==========================================

sincronizador = reemplazar(

    sincronizador,

    "    argumentos = parser.parse_args()",

    opcion

)

sincronizador = reemplazar(

    sincronizador,

    '                    comando + ["--aplicar"],',

    '''                    comando + ["--aplicar"] + (
                        ["--conciliar-relaciones"]
                        if argumentos.conciliar_relaciones
                        else []
                    ),'''

)


# ==========================================
# VALIDAR Y RESPALDAR
# ==========================================

archivos = {

    ruta_importador: importador,

    ruta_sincronizador: sincronizador,

}

for ruta, codigo in archivos.items():

    compile(codigo, str(ruta), "exec")


fecha = datetime.now().strftime(
    "%Y%m%d_%H%M%S_%f"
)

respaldo = (

    Path.home()

    / "Respaldos_Codigo_PlataformaBI"

    / f"conciliacion_admin_{fecha}"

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


print("INTEGRACION CORRECTA")

print("RESPALDO:", respaldo)