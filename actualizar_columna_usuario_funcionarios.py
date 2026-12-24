import os
import re
import ast
import shutil

from pathlib import Path
from datetime import datetime


BASE = Path(__file__).resolve().parent

CONSULTAS = (
    BASE
    / "dashboards"
    / "modulos"
    / "funcionarios"
    / "consultas.py"
)

PLANTILLA = (
    BASE
    / "templates"
    / "dashboards"
    / "funcionarios"
    / "inicio.html"
)

consultas = CONSULTAS.read_text(
    encoding="utf-8-sig"
)

plantilla = PLANTILLA.read_text(
    encoding="utf-8-sig"
)


# ==========================================
# LOCALIZAR CONSULTA DE FUNCIONARIOS
# ==========================================

arbol = ast.parse(consultas)

funcion = next(

    (
        nodo
        for nodo in arbol.body

        if isinstance(nodo, ast.FunctionDef)

        and nodo.name == "obtener_funcionarios"
    ),

    None

)

if funcion is None:

    raise RuntimeError(
        "No se encontro obtener_funcionarios."
    )

codigo_funcion = ast.get_source_segment(
    consultas,
    funcion
)

if "AS usuario" in codigo_funcion:

    raise RuntimeError(
        "La columna usuario ya se encuentra incorporada."
    )


# ==========================================
# INCORPORAR CAMPO USUARIO
# ==========================================

bloque = '''
    if incluir_contactos and not para_exportacion:

        columnas_contacto += """
            ,

            (
                SELECT u.usuario

                FROM sitpreco.usuarios u

                WHERE u.id = f.id_funcionario

            ) AS usuario
        """

'''

anterior = '    sql = f"""'

if codigo_funcion.count(anterior) != 1:

    raise RuntimeError(
        "No se encontro la consulta SQL esperada."
    )

nueva_funcion = codigo_funcion.replace(

    anterior,

    bloque + anterior,

    1

)

consultas = consultas.replace(

    codigo_funcion,

    nueva_funcion,

    1

)


# ==========================================
# REEMPLAZAR ENCABEZADO CODIGO
# ==========================================

plantilla, cantidad = re.subn(

    r"(<th\b[^>]*>\s*)"
    r"C[oó]digo"
    r"(\s*</th>)",

    lambda m: (
        m.group(1)
        + "Usuario"
        + m.group(2)
    ),

    plantilla,

    flags=re.IGNORECASE

)

if cantidad != 1:

    raise RuntimeError(
        "No se encontro un encabezado unico de Codigo."
    )


# ==========================================
# REEMPLAZAR DATO DE LA COLUMNA
# ==========================================

plantilla, cantidad = re.subn(

    r"{{\s*funcionario\.codigo_entidad"
    r"[^}]*}}",

    lambda m: (
        "{% if puede_ver_contactos %}"
        '{{ funcionario.usuario|default:"—" }}'
        "{% else %}"
        "—"
        "{% endif %}"
    ),

    plantilla

)

if cantidad != 1:

    raise RuntimeError(
        "No se encontro la columna codigo_entidad."
    )


# ==========================================
# VALIDAR SINTAXIS
# ==========================================

compile(

    consultas,

    str(CONSULTAS),

    "exec"

)

print("SINTAXIS PYTHON CORRECTA")


os.environ.setdefault(

    "DJANGO_SETTINGS_MODULE",

    "config.settings"

)

import django

django.setup()

from django.template import engines

engines["django"].from_string(
    plantilla
)

print("PLANTILLA DJANGO CORRECTA")


# ==========================================
# CREAR RESPALDO
# ==========================================

fecha = datetime.now().strftime(
    "%Y%m%d_%H%M%S_%f"
)

respaldo = (

    Path.home()

    / "Respaldos_Codigo_PlataformaBI"

    / f"columna_usuario_funcionarios_{fecha}"

)

respaldo.mkdir(

    parents=True,

    exist_ok=False

)

shutil.copy2(

    CONSULTAS,

    respaldo / "consultas.py"

)

shutil.copy2(

    PLANTILLA,

    respaldo / "inicio.html"

)


# ==========================================
# GUARDAR ARCHIVOS
# ==========================================

try:

    CONSULTAS.write_text(

        consultas,

        encoding="utf-8"

    )

    PLANTILLA.write_text(

        plantilla,

        encoding="utf-8"

    )

except Exception:

    shutil.copy2(

        respaldo / "consultas.py",

        CONSULTAS

    )

    shutil.copy2(

        respaldo / "inicio.html",

        PLANTILLA

    )

    raise


print("=" * 60)

print("ACTUALIZACION FINALIZADA CORRECTAMENTE")

print("COLUMNA CODIGO REEMPLAZADA POR USUARIO")

print("DASHBOARD PUBLICOS: ACTUALIZADO")

print("DASHBOARD FINANCIEROS: ACTUALIZADO")

print("RESPALDO:", respaldo)

print("=" * 60)