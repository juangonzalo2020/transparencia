from pathlib import Path
from datetime import datetime
import shutil
import os


RUTAS = {

    "consultas": Path(
        "dashboards/modulos/funcionarios/consultas.py"
    ),

    "views": Path(
        "dashboards/modulos/funcionarios/views.py"
    ),

    "plantilla": Path(
        "templates/dashboards/funcionarios/inicio.html"
    ),

}


def reemplazar(contenido, original, nuevo, nombre):

    if contenido.count(original) != 1:

        raise RuntimeError(
            f"No se encontro un bloque unico: {nombre}"
        )

    return contenido.replace(
        original,
        nuevo,
        1
    )


archivos = {

    nombre: ruta.read_text(
        encoding="utf-8-sig"
    )

    for nombre, ruta in RUTAS.items()

}


# ==========================================
# AUTOCOMPLETADO POR DEPARTAMENTO
# ==========================================

consultas = archivos["consultas"]

inicio = consultas.index(
    "def buscar_entidades("
)

fin = consultas.index(
    "\ndef ",
    inicio + 1
)

bloque = consultas[inicio:fin]

bloque = reemplazar(

    bloque,

    '''    campo="entidad"
):''',

    '''    campo="entidad",
    departamento=""
):''',

    "Parametro de departamento"

)

bloque = reemplazar(

    bloque,

    "    vista = obtener_vista(tipo)",

    '''    vista = obtener_vista(tipo)

    parametros_vista = []

    departamento = str(
        departamento or ""
    ).strip().upper()[:100]

    if tipo == "publicos" and departamento:

        vista = f"""
            (
                SELECT *
                FROM {vista}
                WHERE departamento = %s
            )
        """

        parametros_vista.append(
            departamento
        )
''',

    "Filtrar sugerencias por departamento"

)

bloque = reemplazar(

    bloque,

    "[termino, limite]",

    "parametros_vista + [termino, limite]",

    "Parametros del autocompletado"

)

archivos["consultas"] = (

    consultas[:inicio]

    + bloque

    + consultas[fin:]

)


# ==========================================
# ACTUALIZAR VIEWS.PY
# ==========================================

views = archivos["views"]

views = reemplazar(

    views,

    "    contexto = {",

    '''    from .consultas import obtener_departamentos

    departamentos = obtener_departamentos(tipo)

    contexto = {

        "departamentos": departamentos,''',

    "Catalogo de departamentos"

)

views = reemplazar(

    views,

    '''            limite=20,

            campo=campo,''',

    '''            limite=20,

            campo=campo,

            departamento=obtener_filtros(
                request,
                tipo
            )["departamento"],''',

    "Autocompletado en views"

)

archivos["views"] = views


# ==========================================
# SELECTOR DE DEPARTAMENTO
# ==========================================

plantilla = archivos["plantilla"]

selector = '''
            <div class="funcionarios-filtros">

                {% if tipo == 'publicos' %}

                <div class="funcionarios-campo">

                    <label for="departamento">
                        Departamento de la entidad
                    </label>

                    <select name="departamento"
                            id="departamento">

                        <option value="">
                            Todos los departamentos
                        </option>

                        {% for item in departamentos %}

                        <option value="{{ item.departamento }}"
                            {% if filtros.departamento == item.departamento %}selected{% endif %}>

                            {{ item.departamento }}

                        </option>

                        {% endfor %}

                    </select>

                </div>

                {% endif %}
'''

plantilla = reemplazar(

    plantilla,

    '            <div class="funcionarios-filtros">',

    selector,

    "Selector de departamento"

)


# ==========================================
# COLUMNA DEPARTAMENTO EN EL LISTADO
# ==========================================

plantilla = reemplazar(

    plantilla,

    "                        <th>Entidad</th>",

    '''                        <th>Entidad</th>

                        {% if tipo == 'publicos' %}

                        <th>Departamento</th>

                        {% endif %}''',

    "Encabezado de departamento"

)

plantilla = reemplazar(

    plantilla,

    '''                            {{ funcionario.nombre_entidad|default:"—" }}

                        </td>''',

    '''                            {{ funcionario.nombre_entidad|default:"—" }}

                        </td>

                        {% if tipo == 'publicos' %}

                        <td>

                            {{ funcionario.departamento|default:"SIN DEPARTAMENTO REGISTRADO" }}

                        </td>

                        {% endif %}''',

    "Columna de departamento"

)

plantilla = reemplazar(

    plantilla,

    '''colspan="{% if puede_ver_contactos %}8{% else %}6{% endif %}"''',

    '''colspan="{% if tipo == 'publicos' %}{% if puede_ver_contactos %}9{% else %}7{% endif %}{% else %}{% if puede_ver_contactos %}8{% else %}6{% endif %}{% endif %}"''',

    "Columnas de tabla vacia"

)


# ==========================================
# APLICAR FILTRO AUTOMATICAMENTE
# ==========================================

evento_departamento = '''
    const selectorDepartamento = document.getElementById(
        "departamento"
    );

    if (selectorDepartamento) {

        selectorDepartamento.addEventListener(
            "change",
            function () {

                if (procesandoConsulta) {
                    return;
                }

                cancelarAutocompletado();

                cerrarSugerencias();

                entidadId.value = "";

                entidadTexto.value = "";

                const codigoEntidad = formulario.querySelector(
                    '[name="codigo_entidad"]'
                );

                if (codigoEntidad) {
                    codigoEntidad.value = "";
                }

                aplicarFiltros();

            }
        );

    }


    ["rol", "estado"].forEach(function (id) {
'''

plantilla = reemplazar(

    plantilla,

    '    ["rol", "estado"].forEach(function (id) {',

    evento_departamento,

    "Evento automatico de departamento"

)

archivos["plantilla"] = plantilla


# ==========================================
# VALIDAR ARCHIVOS PYTHON
# ==========================================

for nombre in ("consultas", "views"):

    compile(

        archivos[nombre],

        str(RUTAS[nombre]),

        "exec"

    )

    print(

        "SINTAXIS CORRECTA:",

        RUTAS[nombre]

    )


# ==========================================
# VALIDAR PLANTILLA DJANGO
# ==========================================

os.environ.setdefault(
    "DJANGO_SETTINGS_MODULE",
    "config.settings"
)

import django

django.setup()

from django.template import engines

engines["django"].from_string(
    archivos["plantilla"]
)

print("PLANTILLA CORRECTA")


# ==========================================
# REALIZAR RESPALDO
# ==========================================

marca = datetime.now().strftime(
    "%Y%m%d_%H%M%S_%f"
)

respaldo = Path(
    "respaldos_filtro_departamento"
) / marca

for ruta in RUTAS.values():

    destino = respaldo / ruta

    destino.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    shutil.copy2(
        ruta,
        destino
    )


# ==========================================
# GUARDAR CAMBIOS
# ==========================================

try:

    for nombre, ruta in RUTAS.items():

        temporal = ruta.with_suffix(".tmp")

        temporal.write_text(

            archivos[nombre],

            encoding="utf-8"

        )

        temporal.replace(ruta)

        print("ACTUALIZADO:", ruta)

except Exception:

    for ruta in RUTAS.values():

        shutil.copy2(
            respaldo / ruta,
            ruta
        )

    raise


print("=" * 60)

print("ACTUALIZACION FINALIZADA CORRECTAMENTE")

print("=" * 60)

print("RESPALDO:", respaldo)

print("=" * 60)