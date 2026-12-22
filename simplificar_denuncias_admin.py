from pathlib import Path
from datetime import datetime
import re
import shutil


# ==========================================
# CONFIGURACION
# ==========================================

BASE = Path(__file__).resolve().parent

BASE_HTML = BASE / (
    "templates/dashboards/denuncias_admin/"
    "base_denuncias.html"
)

CONSULTA_HTML = BASE / (
    "templates/dashboards/denuncias_admin/"
    "consulta.html"
)

RESPALDO = BASE / "respaldos_simplificar_denuncias" / (

    datetime.now().strftime("%Y%m%d_%H%M%S_%f")

)


base_html = BASE_HTML.read_text(
    encoding="utf-8-sig"
)

consulta_html = CONSULTA_HTML.read_text(
    encoding="utf-8-sig"
)


# ==========================================
# ELIMINAR FILTROS
# ==========================================

filtros = [

    "anonimo",

    "cancelado",

]


for campo in filtros:

    patron = (

        r'<div\s+class="da-campo">\s*'

        r'<label\s+for="'

        + re.escape(campo)

        + r'"\s*>.*?</label>\s*'

        r'<select\b[^>]*\bname="'

        + re.escape(campo)

        + r'"[^>]*>.*?</select>\s*</div>'

    )


    base_html, cantidad = re.subn(

        patron,

        "",

        base_html,

        flags=re.DOTALL

    )


    if cantidad != 1:

        raise RuntimeError(

            f"No se encontro el filtro: {campo}"

        )


    print(

        "FILTRO ELIMINADO:",

        campo

    )


# ==========================================
# ELIMINAR COLUMNAS DEL LISTADO
# ==========================================

columnas = {

    "Anónimo": "denunciante_anonimo",

    "Actos": "cantidad_actos",

}


for encabezado, campo in columnas.items():

    patron_th = (

        r"<th>\s*"

        + re.escape(encabezado)

        + r"\s*</th>"

    )


    patron_td = (

        r"<td>\s*\{\{\s*registro\."

        + re.escape(campo)

        + r"\s*(?:\|[^}]+)?\s*\}\}\s*</td>"

    )


    consulta_html, cantidad_th = re.subn(

        patron_th,

        "",

        consulta_html

    )


    consulta_html, cantidad_td = re.subn(

        patron_td,

        "",

        consulta_html

    )


    if cantidad_th != 1 or cantidad_td != 1:

        raise RuntimeError(

            f"No se encontro la columna: {encabezado}"

        )


    print(

        "COLUMNA ELIMINADA:",

        encabezado

    )


# ==========================================
# AJUSTAR CANTIDAD DE COLUMNAS
# ==========================================

anterior = (

    'colspan="{% if puede_ver_detalle %}'

    '19{% else %}17{% endif %}"'

)


nuevo = (

    'colspan="{% if puede_ver_detalle %}'

    '17{% else %}15{% endif %}"'

)


if consulta_html.count(anterior) != 1:

    raise RuntimeError(

        "No se encontro el colspan original."

    )


consulta_html = consulta_html.replace(

    anterior,

    nuevo,

    1

)


# ==========================================
# RESPALDAR Y ACTUALIZAR ARCHIVOS
# ==========================================

archivos = {

    BASE_HTML: base_html,

    CONSULTA_HTML: consulta_html,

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

print("ACTUALIZACION FINALIZADA CORRECTAMENTE")

print("RESPALDO:", RESPALDO.relative_to(BASE))

print("=" * 60)