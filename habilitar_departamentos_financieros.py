import ast
import os
import re
import shutil

from pathlib import Path
from datetime import datetime


BASE = Path(__file__).resolve().parent

MODULO = (
    BASE / "dashboards" / "modulos" / "funcionarios"
)

PLANTILLAS = (
    BASE / "templates" / "dashboards" / "funcionarios"
)

archivos = {

    "consultas": MODULO / "consultas.py",

    "views": MODULO / "views.py",

    "exportaciones": MODULO / "exportaciones.py",

    "inicio": PLANTILLAS / "inicio.html",

    "exportaciones_html":
        PLANTILLAS / "exportaciones.html",

    "mapa":
        PLANTILLAS / "mapa_departamental.html",

}

originales = {
    nombre: ruta.read_text(encoding="utf-8-sig")
    for nombre, ruta in archivos.items()
}

contenido = originales.copy()

AMBOS = (
    "{% if tipo == 'publicos' "
    "or tipo == 'financieros' %}"
)

PUBLICOS = "{% if tipo == 'publicos' %}"


# ==========================================
# FUNCIONES DE REEMPLAZO SEGURO
# ==========================================

def reemplazar(nombre, anterior, nuevo):

    if contenido[nombre].count(anterior) != 1:

        raise RuntimeError(
            f"{nombre}: no se encontro un bloque unico:\n"
            f"{anterior}"
        )

    contenido[nombre] = contenido[nombre].replace(
        anterior,
        nuevo,
        1
    )


def reemplazar_regex(nombre, patron, nuevo):

    resultado, cantidad = re.subn(
        patron,
        nuevo,
        contenido[nombre],
        flags=re.MULTILINE
    )

    if cantidad != 1:

        raise RuntimeError(
            f"{nombre}: no se encontro un bloque unico "
            f"para el patron {patron}"
        )

    contenido[nombre] = resultado


# ==========================================
# 1. COLUMNAS DE LA CONSULTA FINANCIERA
# ==========================================

reemplazar_regex(

    "consultas",

    r'(columna_departamento\s*=\s*\(\s*'
    r'", f\.departamento AS departamento, '
    r'f\.nivel_organizacion AS nivel_organizacion"\s*'
    r'if tipo == "publicos"\s*else )""',

    lambda m: (
        m.group(1)
        + '", f.departamento AS departamento"'
    )

)


# ==========================================
# 2. FILTRO EN VIEWS.PY
# ==========================================

reemplazar_regex(

    "views",

    r'("departamento":\s*\(\s*'
    r'normalizar_texto\(\s*'
    r'origen\.get\("departamento"\),\s*100\s*'
    r'\)\.upper\(\)\s*if tipo)\s*==\s*"publicos"',

    lambda m: (
        m.group(1)
        + ' in ("publicos", "financieros")'
    )

)


# ==========================================
# 3. SELECTOR DE DEPARTAMENTO
# ==========================================

reemplazar_regex(

    "inicio",

    r"{%\s*if tipo == 'publicos'\s*%}"
    r"(?=\s*<div class=\"funcionarios-campo\">\s*"
    r'<label for="departamento">)',

    AMBOS

)


# Nivel de organizacion continua exclusivo
# para funcionarios publicos.

reemplazar_regex(

    "inicio",

    r'(<div class="funcionarios-campo">\s*'
    r'<label for="nivel_organizacion">)',

    lambda m: (
        "{% endif %}\n\n"
        + PUBLICOS
        + "\n\n"
        + m.group(1)
    )

)


# ==========================================
# 4. COLUMNAS DE LA TABLA HTML
# ==========================================

def separar_columnas(etiqueta):

    patron = (

        r"{%\s*if tipo == 'publicos'\s*%}\s*"

        rf"(?P<departamento><{etiqueta}\b[^>]*>"
        rf"(?:(?!</{etiqueta}>)[\s\S])*?"
        rf"departamento"
        rf"(?:(?!</{etiqueta}>)[\s\S])*?"
        rf"</{etiqueta}>)\s*"

        rf"(?P<nivel><{etiqueta}\b[^>]*>"
        rf"(?:(?!</{etiqueta}>)[\s\S])*?"
        rf"nivel"
        rf"(?:(?!</{etiqueta}>)[\s\S])*?"
        rf"</{etiqueta}>)\s*"

        r"{%\s*endif\s*%}"

    )

    def generar(m):

        return (

            AMBOS

            + "\n"

            + m.group("departamento")

            + "\n{% endif %}\n\n"

            + PUBLICOS

            + "\n"

            + m.group("nivel")

            + "\n{% endif %}"

        )

    resultado, cantidad = re.subn(

        patron,

        generar,

        contenido["inicio"],

        flags=re.IGNORECASE

    )

    if cantidad != 1:

        raise RuntimeError(
            f"No se pudo separar la columna {etiqueta}."
        )

    contenido["inicio"] = resultado


separar_columnas("th")

separar_columnas("td")


# Corregir cantidad de columnas cuando
# no existen resultados.

reemplazar(

    "inicio",

    "{% else %}{% if puede_ver_contactos %}"
    "8{% else %}6{% endif %}{% endif %}",

    "{% else %}{% if puede_ver_contactos %}"
    "9{% else %}7{% endif %}{% endif %}"

)


# ==========================================
# 5. HABILITAR MAPA FINANCIERO
# ==========================================

reemplazar_regex(

    "inicio",

    r"{%\s*if tipo == 'publicos'\s*%}\s*"
    r"({%\s*include "
    r"'dashboards/funcionarios/"
    r"mapa_departamental.html'\s*%})"
    r"\s*{%\s*endif\s*%}",

    lambda m: m.group(1)

)


# ==========================================
# 6. TITULO DINAMICO DEL MAPA
# ==========================================

reemplazar(

    "mapa",

    "Distribución geográfica de funcionarios públicos",

    "Distribución geográfica de funcionarios "
    "{% if tipo == 'financieros' %}"
    "financieros"
    "{% else %}"
    "públicos"
    "{% endif %}"

)


# ==========================================
# 7. FORMULARIO DE EXPORTACION
# ==========================================

reemplazar_regex(

    "exportaciones_html",

    r"{%\s*if tipo == 'publicos'\s*%}"
    r'(?=\s*<input type="hidden"\s+'
    r'name="departamento")',

    AMBOS

)


# ==========================================
# 8. VALIDACION DE EXPORTACIONES
# ==========================================

reemplazar(

    "exportaciones",

    'if tipo == "publicos" and '
    '"departamento" not in request.POST:',

    'if tipo in ("publicos", "financieros") and '
    '"departamento" not in request.POST:'

)


# Confirmar que la exportacion reutiliza
# la funcion de lectura de filtros.

arbol_exportaciones = ast.parse(
    contenido["exportaciones"]
)

usa_filtros = any(

    isinstance(nodo, ast.Call)

    and (

        (
            isinstance(nodo.func, ast.Name)
            and nodo.func.id == "obtener_filtros"
        )

        or

        (
            isinstance(nodo.func, ast.Attribute)
            and nodo.func.attr == "obtener_filtros"
        )

    )

    for nodo in ast.walk(arbol_exportaciones)

)

if not usa_filtros:

    raise RuntimeError(
        "La exportacion no utiliza obtener_filtros. "
        "Se requiere revision adicional."
    )


# ==========================================
# 9. VALIDAR TODOS LOS ARCHIVOS
# ==========================================

for nombre in (
    "consultas",
    "views",
    "exportaciones"
):

    compile(
        contenido[nombre],
        str(archivos[nombre]),
        "exec"
    )

    print(
        "SINTAXIS PYTHON CORRECTA:",
        archivos[nombre].name
    )


os.environ.setdefault(
    "DJANGO_SETTINGS_MODULE",
    "config.settings"
)

import django

django.setup()

from django.template import engines

motor = engines["django"]

for nombre in (
    "inicio",
    "exportaciones_html",
    "mapa"
):

    motor.from_string(contenido[nombre])

    print(
        "PLANTILLA CORRECTA:",
        archivos[nombre].name
    )


# ==========================================
# 10. RESPALDAR ARCHIVOS ORIGINALES
# ==========================================

fecha = datetime.now().strftime(
    "%Y%m%d_%H%M%S_%f"
)

respaldo = (

    Path.home()

    / "Respaldos_Codigo_PlataformaBI"

    / f"departamentos_financieros_{fecha}"

)

respaldo.mkdir(
    parents=True,
    exist_ok=False
)

copias = {}

for nombre, ruta in archivos.items():

    copia = respaldo / ruta.relative_to(BASE)

    copia.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    shutil.copy2(ruta, copia)

    copias[nombre] = copia


# ==========================================
# 11. GUARDAR CAMBIOS
# ==========================================

actualizados = []

try:

    for nombre, ruta in archivos.items():

        temporal = ruta.with_name(
            ruta.name + ".tmp"
        )

        temporal.write_text(
            contenido[nombre],
            encoding="utf-8"
        )

        os.replace(temporal, ruta)

        actualizados.append(nombre)

        print("ACTUALIZADO:", ruta)

except Exception:

    for nombre in actualizados:

        shutil.copy2(
            copias[nombre],
            archivos[nombre]
        )

    raise


print("=" * 60)

print("DEPARTAMENTOS FINANCIEROS HABILITADOS")

print("RESPALDO:", respaldo)

print("=" * 60)