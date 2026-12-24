from pathlib import Path
from datetime import datetime
import shutil


# ==========================================
# ARCHIVOS
# ==========================================

ruta_views = Path(
    "dashboards/modulos/denuncias_sitpreco/views.py"
)

ruta_html = Path(
    "templates/dashboards/denuncias_sitpreco/base_denuncias.html"
)

codigo_views = ruta_views.read_text(
    encoding="utf-8-sig"
)

codigo_html = ruta_html.read_text(
    encoding="utf-8-sig"
)


# ==========================================
# VALIDAR ACTUALIZACION PREVIA
# ==========================================

if (
    '"puede_ver_estadisticas_sitpreco":' in codigo_views
    or 'id="navegacion-sitpreco"' in codigo_html
):

    raise RuntimeError(
        "La integracion ya fue aplicada total o parcialmente."
    )


# ==========================================
# PERMISOS DE LAS PESTANAS
# ==========================================

ancla_views = (
    "def mostrar_dashboard(request, tipo):"
)

nuevo_views = '''
def mostrar_dashboard(request, tipo):

    from dashboards.permisos import (
        obtener_dashboards_autorizados,
    )

    codigos_autorizados = set(

        obtener_dashboards_autorizados(
            request.user
        ).values_list(
            "codigo",
            flat=True
        )

    )
'''.strip()

if codigo_views.count(ancla_views) != 1:

    raise RuntimeError(
        "No se encontro una unica funcion mostrar_dashboard."
    )

codigo_views = codigo_views.replace(

    ancla_views,

    nuevo_views,

    1

)


# ==========================================
# AGREGAR PERMISOS AL CONTEXTO
# ==========================================

ancla_contexto = (
    '        "tipo_dashboard": tipo,'
)

nuevo_contexto = '''
        "tipo_dashboard": tipo,

        "puede_ver_seguimiento_sitpreco": (
            CODIGO_SEGUIMIENTO in codigos_autorizados
        ),

        "puede_ver_estadisticas_sitpreco": (
            CODIGO_ESTADISTICAS in codigos_autorizados
        ),
'''.rstrip()

if codigo_views.count(ancla_contexto) != 1:

    raise RuntimeError(
        "No se encontro un contexto unico."
    )

codigo_views = codigo_views.replace(

    ancla_contexto,

    nuevo_contexto,

    1

)


# ==========================================
# ESTILOS DE NAVEGACION PRINCIPAL
# ==========================================

css = '''

/* NAVEGACION PRINCIPAL SITPRECO */

.sitpreco-navegacion {

    display: flex;
    flex-wrap: wrap;
    gap: 10px;

    margin-bottom: 25px;
    padding-bottom: 14px;

    border-bottom: 1px solid #dddddd;

}

.sitpreco-pestana {

    display: inline-flex;
    align-items: center;
    justify-content: center;

    padding: 13px 24px;

    background: #ffffff;
    color: #303030;

    border: 1px solid #dddddd;
    border-radius: 6px;

    text-decoration: none;

    font-size: 13px;
    font-weight: 700;

    transition: background-color .2s;

}

.sitpreco-pestana:hover {

    background: #f5f2e7;
    border-color: #b9a35d;
    color: #303030;

}

.sitpreco-pestana.activa {

    background: #303030;
    color: #ffffff;

    border-color: #b9a35d;
    border-bottom: 4px solid #b9a35d;

}

.sitpreco-pestana:focus-visible {

    outline: 2px solid #b9a35d;
    outline-offset: 3px;

}

@media (max-width: 600px) {

    .sitpreco-navegacion {

        flex-direction: column;

    }

    .sitpreco-pestana {

        width: 100%;
        box-sizing: border-box;

    }

}

'''


# ==========================================
# PESTANAS PRINCIPALES
# ==========================================

navegacion = '''

<!-- NAVEGACION GENERAL DE DENUNCIAS SITPRECO -->

<nav id="navegacion-sitpreco"
     class="sitpreco-navegacion"
     aria-label="Modulos de denuncias SITPRECO">

    {% if puede_ver_seguimiento_sitpreco %}

        <a href="{% url 'dashboards:denuncias_sitpreco:seguimiento' %}"

           class="sitpreco-pestana {% if tipo_dashboard == 'seguimiento' %}activa{% endif %}"

           {% if tipo_dashboard == 'seguimiento' %}
               aria-current="page"
           {% endif %}>

            Seguimiento de denuncias

        </a>

    {% endif %}

    {% if puede_ver_estadisticas_sitpreco %}

        <a href="{% url 'dashboards:denuncias_sitpreco:estadisticas' %}"

           class="sitpreco-pestana {% if tipo_dashboard == 'estadisticas' %}activa{% endif %}"

           {% if tipo_dashboard == 'estadisticas' %}
               aria-current="page"
           {% endif %}>

            Estadísticas de denuncias

        </a>

    {% endif %}

</nav>

'''


# ==========================================
# INSERTAR ESTILOS Y NAVEGACION
# ==========================================

if "</style>" not in codigo_html:

    raise RuntimeError(
        "No se encontro el bloque de estilos."
    )

codigo_html = codigo_html.replace(

    "</style>",

    css + "\n</style>\n" + navegacion,

    1

)


# ==========================================
# VALIDAR SINTAXIS PYTHON
# ==========================================

compile(

    codigo_views,

    str(ruta_views),

    "exec"

)

print("SINTAXIS PYTHON CORRECTA")


# ==========================================
# GENERAR RESPALDOS
# ==========================================

fecha = datetime.now().strftime(
    "%Y%m%d_%H%M%S_%f"
)

respaldo = (

    Path.home()

    / "Respaldos_Codigo_PlataformaBI"

    / f"unificacion_denuncias_sitpreco_{fecha}"

)

respaldo.mkdir(
    parents=True,
    exist_ok=False
)

shutil.copy2(

    ruta_views,

    respaldo / "views.py"

)

shutil.copy2(

    ruta_html,

    respaldo / "base_denuncias.html"

)


# ==========================================
# GUARDAR ACTUALIZACION
# ==========================================

try:

    ruta_views.write_text(

        codigo_views,

        encoding="utf-8"

    )

    ruta_html.write_text(

        codigo_html,

        encoding="utf-8"

    )

except Exception:

    shutil.copy2(
        respaldo / "views.py",
        ruta_views
    )

    shutil.copy2(
        respaldo / "base_denuncias.html",
        ruta_html
    )

    raise


print("=" * 60)

print("INTEGRACION FINALIZADA CORRECTAMENTE")

print("ARCHIVOS ACTUALIZADOS:")

print(ruta_views)

print(ruta_html)

print("RESPALDO:", respaldo)

print("=" * 60)