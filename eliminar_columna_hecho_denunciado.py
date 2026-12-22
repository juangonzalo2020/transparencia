from pathlib import Path
from datetime import datetime
import re
import shutil


# ==========================================
# CONFIGURACION
# ==========================================

BASE = Path(__file__).resolve().parent

PLANTILLA = BASE / (
    "templates/dashboards/denuncias_admin/consulta.html"
)

CONSULTAS = BASE / (
    "dashboards/modulos/denuncias_admin/"
    "consultas_restringidas.py"
)

RESPALDO = BASE / "respaldos_columna_hecho" / (

    datetime.now().strftime("%Y%m%d_%H%M%S_%f")

)


html = PLANTILLA.read_text(
    encoding="utf-8-sig"
)

consultas = CONSULTAS.read_text(
    encoding="utf-8-sig"
)


# ==========================================
# ELIMINAR ENCABEZADO
# ==========================================

html, cantidad = re.subn(

    r"<th>\s*Hecho denunciado\s*</th>",

    "",

    html

)


if cantidad != 1:

    raise RuntimeError(

        "No se encontro el encabezado Hecho denunciado."

    )


# ==========================================
# ELIMINAR COLUMNA DE LA TABLA
# ==========================================

html, cantidad = re.subn(

    r'<td\s+class="da-hecho-denunciado">.*?</td>',

    "",

    html,

    flags=re.DOTALL

)


if cantidad != 1:

    raise RuntimeError(

        "No se encontro la columna Hecho denunciado."

    )


# ==========================================
# AJUSTAR CANTIDAD DE COLUMNAS
# ==========================================

anterior = (

    'colspan="{% if puede_ver_detalle %}'

    '18{% else %}15{% endif %}"'

)


nuevo = (

    'colspan="{% if puede_ver_detalle %}'

    '17{% else %}15{% endif %}"'

)


if html.count(anterior) != 1:

    raise RuntimeError(

        "No se encontro el colspan original."

    )


html = html.replace(

    anterior,

    nuevo,

    1

)


# ==========================================
# NO RECUPERAR EL HECHO EN EL LISTADO
# ==========================================

anterior_sql = (

    "                t.denominacion,\n"

    "                t.hecho_denunciado"

)


nuevo_sql = (

    "                t.denominacion"

)


if consultas.count(anterior_sql) != 1:

    raise RuntimeError(

        "No se encontro la consulta SQL del listado."

    )


consultas = consultas.replace(

    anterior_sql,

    nuevo_sql,

    1

)


# ==========================================
# ELIMINAR PROCESAMIENTO DEL HECHO
# SOLO EN EL LISTADO
# ==========================================

patron = (

    r'\n        registro\["hecho_denunciado"\]'

    r'\s*=\s*limpiar_descripcion\('

    r'\s*registro\.get\(\s*"hecho_denunciado"\s*\)'

    r'\s*\)\s*'

)


consultas, cantidad = re.subn(

    patron,

    "\n\n    ",

    consultas

)


if cantidad != 1:

    raise RuntimeError(

        "No se encontro el procesamiento del hecho."

    )


# VALIDAR SINTAXIS

compile(

    consultas,

    str(CONSULTAS),

    "exec"

)


# ==========================================
# RESPALDAR Y GUARDAR
# ==========================================

archivos = {

    PLANTILLA: html,

    CONSULTAS: consultas,

}


RESPALDO.mkdir(

    parents=True,

    exist_ok=False

)


for ruta in archivos:

    destino = RESPALDO / ruta.relative_to(BASE)

    destino.parent.mkdir(

        parents=True,

        exist_ok=True

    )

    shutil.copy2(

        ruta,

        destino

    )


try:

    for ruta, contenido in archivos.items():

        ruta.write_text(

            contenido,

            encoding="utf-8"

        )

        print(

            "ACTUALIZADO:",

            ruta.relative_to(BASE)

        )


except Exception:

    for ruta in archivos:

        shutil.copy2(

            RESPALDO / ruta.relative_to(BASE),

            ruta

        )

    raise


print("=" * 60)

print("COLUMNA HECHO DENUNCIADO ELIMINADA")

print("LA DESCRIPCION SE CONSERVA EN LA FICHA")

print("RESPALDO:", RESPALDO.relative_to(BASE))

print("=" * 60)