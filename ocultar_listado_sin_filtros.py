from pathlib import Path
from datetime import datetime
import shutil
import ast


BASE = Path.cwd()

VIEWS = BASE / "dashboards/modulos/denuncias_sitpreco/views.py"

EXPORTACIONES = (
    BASE
    / "dashboards/modulos/denuncias_sitpreco/exportaciones.py"
)

PLANTILLA = (
    BASE
    / "templates/dashboards/denuncias_sitpreco/base_denuncias.html"
)

RESPALDO = BASE / (
    "respaldos_listado_denuncias_"
    + datetime.now().strftime("%Y%m%d_%H%M%S")
)


def reemplazar(contenido, anterior, nuevo):

    if contenido.count(anterior) != 1:

        raise RuntimeError(
            "No se encontro exactamente un bloque esperado."
        )

    return contenido.replace(
        anterior,
        nuevo,
        1
    )


# ==========================================
# MODIFICAR VIEWS.PY
# ==========================================

views = VIEWS.read_text(encoding="utf-8-sig")

anterior = '''    if seccion == "consulta":
        try:
            listado = obtener_listado(
                filtros, pagina=request.GET.get("pagina", 1), limite=25
            )
        except ValueError:
            return HttpResponseBadRequest("P\u00e1gina incorrecta.")
'''

nuevo = '''    if seccion == "consulta":

        if filtros:

            try:

                listado = obtener_listado(
                    filtros,
                    pagina=request.GET.get("pagina", 1),
                    limite=25
                )

            except ValueError:

                return HttpResponseBadRequest(
                    "P\u00e1gina incorrecta."
                )

'''

views = reemplazar(
    views,
    anterior,
    nuevo
)


# ==========================================
# MODIFICAR EXPORTACIONES.PY
# ==========================================

exportaciones = EXPORTACIONES.read_text(
    encoding="utf-8-sig"
)

anterior = '''    maximo = MAXIMO_EXCEL if formato == "excel" else MAXIMO_PDF'''

nuevo = '''    if not filtros:

        return HttpResponseBadRequest(
            "Debe seleccionar al menos un filtro para exportar."
        )

    maximo = MAXIMO_EXCEL if formato == "excel" else MAXIMO_PDF'''

exportaciones = reemplazar(
    exportaciones,
    anterior,
    nuevo
)


# ==========================================
# MODIFICAR PLANTILLA
# ==========================================

plantilla = PLANTILLA.read_text(
    encoding="utf-8-sig"
)

anterior = "    {% if listado %}"

nuevo = '''    {% if seccion == "consulta" and not filtros %}

        <div class="denuncias-aviso"
             style="text-align:center; padding:30px;">

            <strong>Consulta de denuncias</strong>

            <p style="margin-top:10px;">

                Seleccione al menos un filtro para
                visualizar el listado de denuncias.

            </p>

        </div>

    {% endif %}

    {% if listado %}'''

plantilla = reemplazar(
    plantilla,
    anterior,
    nuevo
)


# ==========================================
# VALIDAR SINTAXIS
# ==========================================

ast.parse(views)
ast.parse(exportaciones)

print("SINTAXIS PYTHON CORRECTA")


# ==========================================
# GENERAR RESPALDOS
# ==========================================

archivos = {
    VIEWS: views,
    EXPORTACIONES: exportaciones,
    PLANTILLA: plantilla,
}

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


# ==========================================
# GUARDAR ACTUALIZACIONES
# ==========================================

for ruta, contenido in archivos.items():

    ruta.write_text(
        contenido,
        encoding="utf-8"
    )

    print(
        "ACTUALIZADO:",
        ruta.relative_to(BASE)
    )


print("=" * 60)
print("ACTUALIZACION FINALIZADA CORRECTAMENTE")
print("RESPALDO:", RESPALDO)
print("=" * 60)