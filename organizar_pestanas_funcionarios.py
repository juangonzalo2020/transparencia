import os
import re
import shutil

from datetime import datetime
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent

RUTA = (
    BASE_DIR
    / "templates"
    / "dashboards"
    / "funcionarios"
    / "inicio.html"
)


# ==========================================
# VALIDACIONES INICIALES
# ==========================================

if not RUTA.is_file():
    raise RuntimeError("No se encontro inicio.html")

contenido = RUTA.read_text(encoding="utf-8-sig")

if 'id="panel-estadisticas-funcionarios"' in contenido:
    raise RuntimeError(
        "Las pestanas ya se encuentran instaladas."
    )


# ==========================================
# LOCALIZAR ESTADISTICAS EXISTENTES
# ==========================================

patron_estadisticas = re.compile(
    r"{%\s*if\s+tipo\s*==\s*'publicos'\s*%}\s*"
    r"{%\s*include\s+'dashboards/funcionarios/"
    r"estadisticas_organizacion.html'\s*%}\s*"
    r"{%\s*include\s+'dashboards/funcionarios/"
    r"estadisticas_departamentales.html'\s*%}\s*"
    r"{%\s*include\s+'dashboards/funcionarios/"
    r"mapa_departamental.html'\s*%}\s*"
    r"{%\s*endif\s*%}"
)

coincidencias = list(
    patron_estadisticas.finditer(contenido)
)

if len(coincidencias) != 1:
    raise RuntimeError(
        "No se encontro un bloque unico de estadisticas."
    )

estadisticas = coincidencias[0]


# ==========================================
# LOCALIZAR FORMULARIO
# ==========================================

formulario = re.search(
    r'<form\b[^>]*\bid=["\']form-funcionarios["\'][^>]*>',
    contenido,
    re.IGNORECASE
)

if formulario is None:
    raise RuntimeError(
        "No se encontro el formulario de funcionarios."
    )

secciones = list(
    re.finditer(
        r"<section\b[^>]*>",
        contenido[:formulario.start()],
        re.IGNORECASE
    )
)

if not secciones:
    raise RuntimeError(
        "No se encontro la seccion de filtros."
    )

inicio_consulta = secciones[-1].start()

if not re.search(
    r"</form>\s*</section>\s*$",
    contenido[formulario.end():estadisticas.start()]
):
    raise RuntimeError(
        "No se pudo identificar el cierre de los filtros."
    )


# ==========================================
# LOCALIZAR CIERRE DEL DASHBOARD
# ==========================================

patron_cierre = re.compile(
    r"{%\s*endif\s*%}\s*"
    r"(?P<cierre></div>)\s*"
    r"<script>\s*"
    r'document\.addEventListener\("DOMContentLoaded",'
    r"\s*function\s*\(\s*\)\s*\{"
)

cierres = list(
    patron_cierre.finditer(
        contenido,
        estadisticas.end()
    )
)

if len(cierres) != 1:
    raise RuntimeError(
        "No se encontro un cierre unico del dashboard."
    )

fin_consulta = cierres[0].start("cierre")


# ==========================================
# NAVEGACION DE PESTANAS
# ==========================================

navegacion = """
{% if tipo == 'publicos' %}

<style>

    .fp-navegacion {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
        margin: 20px 0 25px;
        padding-bottom: 10px;
        border-bottom: 1px solid #e1e1e1;
    }

    .fp-pestana {
        padding: 13px 24px;
        background: #ffffff;
        color: #303030;
        border: 1px solid #ddd;
        border-radius: 6px;
        font-size: 13px;
        font-weight: 600;
        cursor: pointer;
        transition: background-color .15s ease,
                    color .15s ease;
    }

    .fp-pestana:hover {
        border-color: #b8a15a;
        background: #faf8f2;
    }

    .fp-pestana.activa {
        background: #303030;
        color: #ffffff;
        border-color: #b8a15a;
        border-bottom: 3px solid #b8a15a;
    }

    .fp-pestana:focus-visible {
        outline: 2px solid #16836b;
        outline-offset: 3px;
    }

    .fp-panel[hidden] {
        display: none !important;
    }

    @media (max-width: 600px) {

        .fp-pestana {
            flex: 1 1 100%;
        }

    }

</style>

<nav class="fp-navegacion"
     id="fp-navegacion"
     role="tablist"
     aria-label="Secciones de funcionarios publicos">

    <button type="button"
            id="fp-tab-consulta"
            class="fp-pestana activa"
            role="tab"
            aria-selected="true"
            aria-controls="panel-consulta-funcionarios"
            tabindex="0">

        Consulta de funcionarios

    </button>

    <button type="button"
            id="fp-tab-estadisticas"
            class="fp-pestana"
            role="tab"
            aria-selected="false"
            aria-controls="panel-estadisticas-funcionarios"
            tabindex="-1">

        Estadísticas

    </button>

</nav>

<div id="panel-consulta-funcionarios"
     class="fp-panel"
     role="tabpanel"
     aria-labelledby="fp-tab-consulta">

{% endif %}

"""


# ==========================================
# PANEL DE ESTADISTICAS
# ==========================================

panel_estadisticas = """
{% if tipo == 'publicos' %}

</div>

<div id="panel-estadisticas-funcionarios"
     class="fp-panel"
     role="tabpanel"
     aria-labelledby="fp-tab-estadisticas"
     hidden>

    {% include 'dashboards/funcionarios/estadisticas_organizacion.html' %}

    {% include 'dashboards/funcionarios/estadisticas_departamentales.html' %}

    {% include 'dashboards/funcionarios/mapa_departamental.html' %}

</div>

<script>

(function () {

    "use strict";

    function iniciarPestanas() {

        const consulta = document.getElementById(
            "panel-consulta-funcionarios"
        );

        const estadisticas = document.getElementById(
            "panel-estadisticas-funcionarios"
        );

        const tabConsulta = document.getElementById(
            "fp-tab-consulta"
        );

        const tabEstadisticas = document.getElementById(
            "fp-tab-estadisticas"
        );

        if (!consulta || !estadisticas ||
            !tabConsulta || !tabEstadisticas) {
            return;
        }

        function activar(nombre) {

            const mostrarConsulta = nombre === "consulta";

            consulta.hidden = !mostrarConsulta;

            estadisticas.hidden = mostrarConsulta;

            tabConsulta.classList.toggle(
                "activa",
                mostrarConsulta
            );

            tabEstadisticas.classList.toggle(
                "activa",
                !mostrarConsulta
            );

            tabConsulta.setAttribute(
                "aria-selected",
                String(mostrarConsulta)
            );

            tabEstadisticas.setAttribute(
                "aria-selected",
                String(!mostrarConsulta)
            );

            tabConsulta.tabIndex = mostrarConsulta ? 0 : -1;

            tabEstadisticas.tabIndex = mostrarConsulta ? -1 : 0;

            if (!mostrarConsulta) {

                requestAnimationFrame(function () {

                    if (window.Plotly && window.Plotly.Plots) {

                        estadisticas.querySelectorAll(
                            ".js-plotly-plot"
                        ).forEach(function (grafico) {

                            try {

                                Promise.resolve(
                                    Plotly.Plots.resize(grafico)
                                ).catch(function () {});

                            } catch (error) {

                                console.warn(
                                    "No se pudo redimensionar un grafico."
                                );

                            }

                        });

                    }

                    window.dispatchEvent(
                        new Event("resize")
                    );

                });

            }

        }

        tabConsulta.addEventListener("click", function () {

            activar("consulta");

        });

        tabEstadisticas.addEventListener("click", function () {

            activar("estadisticas");

        });

        [tabConsulta, tabEstadisticas].forEach(function (tab) {

            tab.addEventListener("keydown", function (evento) {

                let destino = null;

                if (evento.key === "Home") {

                    destino = tabConsulta;

                } else if (evento.key === "End") {

                    destino = tabEstadisticas;

                } else if (
                    evento.key === "ArrowLeft" ||
                    evento.key === "ArrowRight"
                ) {

                    destino = tab === tabConsulta
                        ? tabEstadisticas
                        : tabConsulta;

                }

                if (destino) {

                    evento.preventDefault();

                    destino.click();

                    destino.focus();

                }

            });

        });

        activar("consulta");

    }

    if (document.readyState === "loading") {

        document.addEventListener(
            "DOMContentLoaded",
            iniciarPestanas,
            { once: true }
        );

    } else {

        iniciarPestanas();

    }

})();

</script>

{% endif %}

"""


# ==========================================
# REORGANIZAR PLANTILLA
# ==========================================

nuevo = (
    contenido[:inicio_consulta]
    + navegacion
    + contenido[inicio_consulta:estadisticas.start()]
    + contenido[estadisticas.end():fin_consulta]
    + panel_estadisticas
    + contenido[fin_consulta:]
)


# ==========================================
# VALIDAR SINTAXIS DJANGO
# ==========================================

os.environ.setdefault(
    "DJANGO_SETTINGS_MODULE",
    "config.settings"
)

import django

django.setup()

from django.template import engines

engines["django"].from_string(nuevo)

print("SINTAXIS DJANGO CORRECTA")


# ==========================================
# GENERAR RESPALDO
# ==========================================

fecha = datetime.now().strftime(
    "%Y%m%d_%H%M%S_%f"
)

carpeta_respaldo = (
    Path.home()
    / "Respaldos_Codigo_PlataformaBI"
    / f"pestanas_funcionarios_{fecha}"
)

carpeta_respaldo.mkdir(
    parents=True,
    exist_ok=False
)

shutil.copy2(
    RUTA,
    carpeta_respaldo / "inicio.html"
)


# ==========================================
# GUARDAR ACTUALIZACION
# ==========================================

temporal = RUTA.with_name(
    "inicio.html.tmp"
)

temporal.write_text(
    nuevo,
    encoding="utf-8"
)

os.replace(temporal, RUTA)

print("=" * 60)

print("PESTANAS INSTALADAS CORRECTAMENTE")

print("ARCHIVO:", RUTA)

print("RESPALDO:", carpeta_respaldo)

print("=" * 60)