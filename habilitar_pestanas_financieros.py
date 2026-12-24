import os
import shutil

from pathlib import Path
from datetime import datetime


RUTA = Path(
    "templates/dashboards/funcionarios/inicio.html"
)

contenido = RUTA.read_text(
    encoding="utf-8-sig"
)


# ==========================================
# FUNCION DE REEMPLAZO SEGURO
# ==========================================

def reemplazar(texto, anterior, nuevo):

    cantidad = texto.count(anterior)

    if cantidad != 1:

        raise RuntimeError(
            "No se encontro un bloque unico:\n"
            + anterior
        )

    return texto.replace(
        anterior,
        nuevo,
        1
    )


# ==========================================
# HABILITAR NAVEGACION PARA AMBOS DASHBOARDS
# ==========================================

contenido = reemplazar(

    contenido,

    """{% if tipo == 'publicos' %}

<style>

    .fp-navegacion""",

    """{% if tipo == 'publicos' or tipo == 'financieros' %}

<style>

    .fp-navegacion"""

)


# ==========================================
# HABILITAR PANEL DE ESTADISTICAS
# ==========================================

contenido = reemplazar(

    contenido,

    """{% if tipo == 'publicos' %}

</div>

<div id="panel-estadisticas-funcionarios\"""",

    """{% if tipo == 'publicos' or tipo == 'financieros' %}

</div>

<div id="panel-estadisticas-funcionarios\""""

)


# ==========================================
# ORGANIZACION DE ESTADISTICAS
# ==========================================

contenido = reemplazar(

    contenido,

    """    {% include 'dashboards/funcionarios/estadisticas_organizacion.html' %}

    {% include 'dashboards/funcionarios/estadisticas_departamentales.html' %}

    {% include 'dashboards/funcionarios/mapa_departamental.html' %}""",

    """    {% if tipo == 'publicos' %}

        {% include 'dashboards/funcionarios/estadisticas_organizacion.html' %}

    {% endif %}

    {% include 'dashboards/funcionarios/estadisticas_departamentales.html' %}

    {% if tipo == 'publicos' %}

        {% include 'dashboards/funcionarios/mapa_departamental.html' %}

    {% endif %}"""

)


# ==========================================
# VALIDAR PLANTILLA
# ==========================================

os.environ.setdefault(
    "DJANGO_SETTINGS_MODULE",
    "config.settings"
)

import django

django.setup()

from django.template import engines

engines["django"].from_string(contenido)

print("SINTAXIS DJANGO CORRECTA")


# ==========================================
# RESPALDO
# ==========================================

fecha = datetime.now().strftime(
    "%Y%m%d_%H%M%S_%f"
)

respaldo = (
    Path.home()
    / "Respaldos_Codigo_PlataformaBI"
    / f"pestanas_financieros_{fecha}.html"
)

respaldo.parent.mkdir(
    parents=True,
    exist_ok=True
)

shutil.copy2(RUTA, respaldo)


# ==========================================
# GUARDAR ACTUALIZACION
# ==========================================

temporal = RUTA.with_suffix(".html.tmp")

temporal.write_text(
    contenido,
    encoding="utf-8"
)

os.replace(temporal, RUTA)

print("=" * 60)

print("PESTANAS FINANCIERAS HABILITADAS")

print("ARCHIVO:", RUTA)

print("RESPALDO:", respaldo)

print("=" * 60)