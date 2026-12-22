import ast

from pathlib import Path


archivo = Path(
    "importar_denuncias_admin.py"
)

contenido = archivo.read_text(
    encoding="utf-8-sig"
)


def reemplazar(anterior, nuevo):

    global contenido

    if contenido.count(anterior) != 1:

        raise RuntimeError(
            "No se encontro el bloque: "
            + anterior[:100]
        )

    contenido = contenido.replace(
        anterior,
        nuevo,
        1
    )


# ==========================================
# IMPORTAR EXPRESIONES REGULARES
# ==========================================

reemplazar(

    "import json\n",

    "import json\nimport re\n"

)


# ==========================================
# NORMALIZAR FECHAS ANOMALAS
# ==========================================

reemplazar(

    '''    if tipo == "fecha":

        for formato in (''',

    '''    if tipo in ("fecha", "fecha_con_anomalia"):

        if (

            tipo == "fecha_con_anomalia"

            and isinstance(valor, str)

            and re.fullmatch(
                r"[0-9]{5,6}-[0-9]{2}-[0-9]{2}",
                valor
            )

        ):

            return None

        for formato in ('''

)


# ==========================================
# FECHA DEL HECHO DENUNCIADO
# ==========================================

reemplazar(

    '    ("fecha_hecho_corrupcion", "fechaHechoCorrupcion", "fecha"),',

    '''    (
        "fecha_hecho_corrupcion",
        "fechaHechoCorrupcion",
        "fecha_con_anomalia"
    ),

    (
        "fecha_hecho_corrupcion_original",
        "fechaHechoCorrupcion",
        "texto"
    ),'''

)


# ==========================================
# FECHA DE NACIMIENTO
# ==========================================

reemplazar(

    '    ("fecha_nacimiento", "fechaNacimiento", "fecha"),',

    '''    (
        "fecha_nacimiento",
        "fechaNacimiento",
        "fecha_con_anomalia"
    ),

    (
        "fecha_nacimiento_original",
        "fechaNacimiento",
        "texto"
    ),'''

)


# ==========================================
# VALIDAR SINTAXIS
# ==========================================

ast.parse(contenido)

respaldo = archivo.with_suffix(
    ".py.bak_fechas"
)

respaldo.write_bytes(
    archivo.read_bytes()
)

archivo.write_text(

    contenido,

    encoding="utf-8"

)

print("=" * 60)

print("ACTUALIZACION FINALIZADA CORRECTAMENTE")

print("=" * 60)

print("Fechas originales: CONSERVADAS")

print("Fechas con anomalias conocidas: NORMALIZADAS")

print("Respaldo:", respaldo)