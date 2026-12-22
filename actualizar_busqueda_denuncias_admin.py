from pathlib import Path
from datetime import datetime
import shutil
import re


# ==========================================
# CONFIGURACION DE ARCHIVOS
# ==========================================

BASE = Path(__file__).resolve().parent

VIEWS = BASE / (
    "dashboards/modulos/denuncias_admin/views.py"
)

BASE_HTML = BASE / (
    "templates/dashboards/denuncias_admin/"
    "base_denuncias.html"
)

CONSULTA_HTML = BASE / (
    "templates/dashboards/denuncias_admin/"
    "consulta.html"
)

CSS = BASE / (
    "static/css/denuncias_admin.css"
)

RESPALDO = BASE / "respaldos_busqueda_denuncias" / (
    datetime.now().strftime("%Y%m%d_%H%M%S_%f")
)


# ==========================================
# FUNCION DE REEMPLAZO SEGURO
# ==========================================

def reemplazar(contenido, anterior, nuevo, descripcion):

    cantidad = contenido.count(anterior)

    if cantidad != 1:

        raise RuntimeError(

            f"No se encontro el bloque: {descripcion}. "

            f"Coincidencias: {cantidad}"

        )

    return contenido.replace(

        anterior,

        nuevo,

        1

    )


# ==========================================
# LEER ARCHIVOS ORIGINALES
# ==========================================

views = VIEWS.read_text(
    encoding="utf-8-sig"
)

base_html = BASE_HTML.read_text(
    encoding="utf-8-sig"
)

consulta_html = CONSULTA_HTML.read_text(
    encoding="utf-8-sig"
)

css = CSS.read_text(
    encoding="utf-8-sig"
)


# ==========================================
# VERIFICAR RESTRICCIONES ANTERIORES
# ==========================================

if "obtener_perfil_autorizado" not in views:

    raise RuntimeError(

        "Primero debe aplicar las restricciones de "

        "alcance de denuncias administrativas."

    )


if "consultas_restringidas import" in views:

    raise RuntimeError(

        "La actualizacion de busqueda ya fue aplicada."

    )


# ==========================================
# ACTUALIZAR IMPORTACIONES
# ==========================================

views = reemplazar(

    views,

    "from django.views.decorators.http import require_GET",

    """from django.views.decorators.http import (
    require_GET,
    require_http_methods,
)

from django.views.decorators.csrf import csrf_protect""",

    "Importaciones HTTP"

)


views = reemplazar(

    views,

    "from .graficos import (",

    """from .consultas_restringidas import (

    obtener_busqueda_restringida,

    obtener_listado_restringido,

)

from .graficos import (""",

    "Importar consultas restringidas"

)


# ==========================================
# PERMITIR FILTROS POST
# ==========================================

views = reemplazar(

    views,

    "def obtener_contexto_base(request):",

    "def obtener_contexto_base(request, datos=None):",

    "Contexto de filtros"

)


views = reemplazar(

    views,

    """    filtros = obtener_filtros(
        request.GET
    )""",

    """    if datos is None:

        datos = request.GET

    filtros = obtener_filtros(
        datos
    )""",

    "Obtener filtros GET y POST"

)


# ==========================================
# AUDITORIA DE BUSQUEDAS RESTRINGIDAS
# ==========================================

views = reemplazar(

    views,

    "    elif existen_filtros(filtros):",

    """    elif (

        existen_filtros(filtros)

        or operacion == "CONSULTA_RESTRINGIDA_ADMIN"

    ):""",

    "Auditoria de filtros restringidos"

)


# ==========================================
# NUEVA VISTA DE CONSULTA
# ==========================================

nueva_consulta = '''@never_cache
@dashboard_requerido(CODIGO_DASHBOARD)
@csrf_protect
@require_http_methods(["GET", "POST"])
def consulta(request):

    # ======================================
    # OBTENER DATOS DE CONSULTA
    # ======================================

    datos = (

        request.POST

        if request.method == "POST"

        else request.GET

    )

    contexto = obtener_contexto_base(

        request,

        datos=datos

    )

    filtros = contexto["filtros"]

    perfil = filtros["_perfil"]


    # ======================================
    # VALIDAR BUSQUEDA RESTRINGIDA
    # ======================================

    try:

        busqueda = obtener_busqueda_restringida(

            datos if request.method == "POST" else {},

            perfil

        )

    except PermissionDenied:

        registrar_evento(

            accion=EventoAuditoria.Accion.ACCESO_DENEGADO,

            resultado=EventoAuditoria.Resultado.DENEGADO,

            request=request,

            modulo=MODULO,

            recurso=CODIGO_DASHBOARD,

            descripcion=(

                "Intento de consulta de informacion "

                "restringida sin permiso."

            ),

            detalles={

                "dashboard": CODIGO_DASHBOARD,

                "operacion": "CONSULTA_RESTRINGIDA_DENEGADA",

            },

            codigo_http=403,

            obligatorio=True,

        )

        raise


    # RECHAZAR BUSQUEDAS PRIVADAS MEDIANTE GET

    if request.method == "GET" and (

        request.GET.get("participante")

        or request.GET.get("denominacion")

    ):

        busqueda["errores"].append(

            "Las busquedas restringidas deben realizarse "

            "desde el formulario autorizado."

        )


    filtros["errores"].extend(

        busqueda["errores"]

    )

    errores = filtros["errores"]


    # ======================================
    # VERIFICAR FILTROS
    # ======================================

    hay_busqueda_restringida = bool(

        busqueda["denominacion"]

        or busqueda["participante"]

    )

    hay_filtros = (

        existen_filtros(filtros)

        or hay_busqueda_restringida

    )


    # ======================================
    # PAGINACION
    # ======================================

    try:

        pagina = max(

            1,

            int(datos.get("pagina", 1))

        )

    except (ValueError, TypeError):

        pagina = 1


    registros = []

    total_registros = 0

    total_paginas = 0

    registro_desde = 0

    registro_hasta = 0

    pagina_anterior = None

    pagina_siguiente = None

    paginas_visibles = []


    # ======================================
    # EJECUTAR CONSULTA AUTORIZADA
    # ======================================

    if hay_filtros and not errores:

        registros, total_registros, pagina = (

            obtener_listado_restringido(

                filtros=filtros,

                busqueda=busqueda,

                pagina=pagina,

            )

        )

        total_paginas = ceil(

            total_registros / REGISTROS_POR_PAGINA

        )


        if total_registros and registros:

            registro_desde = (

                (pagina - 1)

                * REGISTROS_POR_PAGINA

            ) + 1

            registro_hasta = min(

                registro_desde + len(registros) - 1,

                total_registros

            )


            if pagina > 1:

                pagina_anterior = pagina - 1


            if pagina < total_paginas:

                pagina_siguiente = pagina + 1


            paginas_visibles = list(

                range(

                    max(1, pagina - 2),

                    min(

                        total_paginas,

                        pagina + 2

                    ) + 1

                )

            )

        else:

            pagina = 1

    else:

        pagina = 1


    # ======================================
    # CONTEXTO DE LA PLANTILLA
    # ======================================

    contexto.update({

        "pestana_activa": "consulta",

        "registros": registros,

        "pagina": pagina,

        "total_paginas": total_paginas,

        "total_registros": total_registros,

        "registro_desde": registro_desde,

        "registro_hasta": registro_hasta,

        "pagina_anterior": pagina_anterior,

        "pagina_siguiente": pagina_siguiente,

        "paginas_visibles": paginas_visibles,

        "hay_filtros": hay_filtros,

        "busqueda_privada": busqueda,

        "errores": errores,

        "querystring": (

            construir_querystring(filtros)

            if not errores

            else ""

        ),

        "sin_resultados": (

            hay_filtros

            and not errores

            and total_registros == 0

        ),

    })


    codigo_http = 400 if errores else 200


    respuesta = render(

        request,

        "dashboards/denuncias_admin/consulta.html",

        contexto,

        status=codigo_http,

    )


    # ======================================
    # REGISTRAR AUDITORIA
    # ======================================

    registrar_consulta(

        request=request,

        filtros=filtros,

        cantidad=len(registros),

        operacion=(

            "CONSULTA_RESTRINGIDA_ADMIN"

            if hay_busqueda_restringida

            else "CONSULTA_DENUNCIAS_ADMIN"

        ),

        codigo_http=respuesta.status_code,

    )

    return respuesta


'''


inicio_vista = (

    "@never_cache\n"

    "@dashboard_requerido(CODIGO_DASHBOARD)\n"

    "@require_GET\n"

    "def consulta(request):"

)


fin_vista = (

    "# ==========================================\n"

    "# AUTOCOMPLETAR ENTIDADES\n"

    "# =========================================="

)


if views.count(inicio_vista) != 1:

    raise RuntimeError(

        "No se encontro la vista original de consulta."

    )


posicion_inicio = views.index(
    inicio_vista
)


posicion_fin = views.find(

    fin_vista,

    posicion_inicio

)


if posicion_fin == -1:

    raise RuntimeError(

        "No se encontro el final de la vista consulta."

    )


views = (

    views[:posicion_inicio]

    + nueva_consulta

    + views[posicion_fin:]

)


# ==========================================
# ACTUALIZAR FORMULARIO HTML
# ==========================================

base_html = reemplazar(

    base_html,

    '<form method="get"',

    '''<form method="{% if pestana_activa == 'consulta' %}post{% else %}get{% endif %}"''',

    "Metodo del formulario"

)


base_html = reemplazar(

    base_html,

    '<div class="da-filtros">',

    '''{% if pestana_activa == 'consulta' %}

                {% csrf_token %}

            {% endif %}

            <div class="da-filtros">''',

    "Proteccion CSRF"

)


# ==========================================
# AGREGAR LOS NUEVOS FILTROS
# ==========================================

filtros_nuevos = '''

                <!-- BUSQUEDA RESTRINGIDA -->

                {% if pestana_activa == 'consulta' %}

                    {% if puede_ver_participantes %}

                        <div class="da-campo da-campo-amplio">

                            <label for="participante">

                                Buscar participante

                            </label>

                            <input type="search"

                                   name="participante"

                                   id="participante"

                                   maxlength="200"

                                   autocomplete="off"

                                   value="{{ busqueda_privada.participante|default:'' }}"

                                   placeholder="Nombres y apellidos">

                        </div>

                    {% endif %}


                    {% if puede_ver_detalle %}

                        <div class="da-campo da-campo-amplio">

                            <label for="denominacion">

                                Denominación de la denuncia

                            </label>

                            <input type="search"

                                   name="denominacion"

                                   id="denominacion"

                                   maxlength="200"

                                   autocomplete="off"

                                   value="{{ busqueda_privada.denominacion|default:'' }}"

                                   placeholder="Buscar denominación">

                        </div>

                    {% endif %}

                {% endif %}

'''


base_html = reemplazar(

    base_html,

    '<div class="da-filtros">',

    '<div class="da-filtros">\n' + filtros_nuevos,

    "Filtros de participantes y denominacion"

)


# ==========================================
# ELIMINAR COLUMNAS NO REQUERIDAS
# ==========================================

columnas_eliminar = {

    "Código entidad registradora":
        "codigo_entidad_registradora",

    "Código entidad involucrada":
        "codigo_entidad_involucrada",

    "Código entidad asignada":
        "codigo_entidad_asignada",

    "Código de cancelación":
        "cancelado",

}


for encabezado, campo in columnas_eliminar.items():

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


    coincidencias_th = re.findall(

        patron_th,

        consulta_html

    )


    coincidencias_td = re.findall(

        patron_td,

        consulta_html

    )


    # PERMITIR COLUMNAS YA ELIMINADAS

    if not coincidencias_th and not coincidencias_td:

        print(

            "COLUMNA YA ELIMINADA:",

            encabezado

        )

        continue


    if (

        len(coincidencias_th) != 1

        or len(coincidencias_td) != 1

    ):

        raise RuntimeError(

            f"No se pudo verificar la columna: {encabezado}"

        )


    consulta_html = re.sub(

        patron_th,

        "",

        consulta_html,

        count=1

    )


    consulta_html = re.sub(

        patron_td,

        "",

        consulta_html,

        count=1

    )


    print(

        "COLUMNA ELIMINADA:",

        encabezado

    )


# ==========================================
# NUEVAS COLUMNAS DE LA TABLA
# ==========================================

consulta_html = reemplazar(

    consulta_html,

    "<th>Código de denuncia</th>",

    """<th>Código de denuncia</th>

                            {% if puede_ver_detalle %}

                                <th>Denominación</th>

                                <th>Hecho denunciado</th>

                            {% endif %}""",

    "Encabezados de nuevas columnas"

)


patron_codigo = (

    r'<td\s+class="da-codigo">.*?</td>'

)


coincidencias = list(

    re.finditer(

        patron_codigo,

        consulta_html,

        flags=re.DOTALL

    )

)


if len(coincidencias) != 1:

    raise RuntimeError(

        "No se encontro la columna del codigo de denuncia."

    )


posicion = coincidencias[0].end()


nuevas_columnas = '''

                                {% if puede_ver_detalle %}

                                    <td class="da-denominacion">

                                        {{ registro.denominacion|default:"Información no disponible" }}

                                    </td>

                                    <td class="da-hecho-denunciado">

                                        {{ registro.hecho_denunciado|default:"Información no disponible" }}

                                    </td>

                                {% endif %}

'''


consulta_html = (

    consulta_html[:posicion]

    + nuevas_columnas

    + consulta_html[posicion:]

)


# ==========================================
# AJUSTAR CANTIDAD DE COLUMNAS
# ==========================================

consulta_html, cantidad = re.subn(

    r'colspan="(?:17|21)"',

    '''colspan="{% if puede_ver_detalle %}19{% else %}17{% endif %}"''',

    consulta_html

)


if cantidad != 1:

    raise RuntimeError(

        "No se encontro el colspan del listado."

    )


# ==========================================
# PAGINACION MEDIANTE POST
# ==========================================

paginacion = '''<nav class="da-paginacion"
                     aria-label="Paginación de denuncias">

                    {% if pagina_anterior %}

                        <button type="submit"

                                class="da-boton-secundario"

                                form="form-filtros-denuncias"

                                name="pagina"

                                value="1">

                            Primera

                        </button>

                        <button type="submit"

                                class="da-boton-secundario"

                                form="form-filtros-denuncias"

                                name="pagina"

                                value="{{ pagina_anterior }}">

                            Anterior

                        </button>

                    {% endif %}


                    {% for numero in paginas_visibles %}

                        {% if numero == pagina %}

                            <span class="da-pagina-activa"
                                  aria-current="page">

                                {{ numero }}

                            </span>

                        {% else %}

                            <button type="submit"

                                    class="da-boton-secundario"

                                    form="form-filtros-denuncias"

                                    name="pagina"

                                    value="{{ numero }}">

                                {{ numero }}

                            </button>

                        {% endif %}

                    {% endfor %}


                    {% if pagina_siguiente %}

                        <button type="submit"

                                class="da-boton-secundario"

                                form="form-filtros-denuncias"

                                name="pagina"

                                value="{{ pagina_siguiente }}">

                            Siguiente

                        </button>

                        <button type="submit"

                                class="da-boton-secundario"

                                form="form-filtros-denuncias"

                                name="pagina"

                                value="{{ total_paginas }}">

                            Última

                        </button>

                    {% endif %}

                </nav>'''


consulta_html, cantidad = re.subn(

    r'<nav\s+class="da-paginacion".*?</nav>',

    lambda coincidencia: paginacion,

    consulta_html,

    flags=re.DOTALL

)


if cantidad != 1:

    raise RuntimeError(

        "No se encontro el bloque de paginacion."

    )


# ==========================================
# ESTILOS DE LAS NUEVAS COLUMNAS
# ==========================================

css += """

/* ==========================================
   DENOMINACION Y HECHO DENUNCIADO
========================================== */

.da-denominacion {

    min-width: 260px;

    max-width: 340px;

    font-weight: 650;

    white-space: normal;

    overflow-wrap: anywhere;

    line-height: 1.6;

}

.da-hecho-denunciado {

    min-width: 420px;

    max-width: 600px;

    white-space: normal;

    overflow-wrap: anywhere;

    line-height: 1.65;

    text-align: left;

    vertical-align: top;

}

.da-tabla td.da-hecho-denunciado {

    font-size: 12px;

    color: #404040;

}

.da-paginacion button {

    min-width: 36px;

    min-height: 36px;

    padding: 8px 11px;

    font-size: 11px;

}

"""


# ==========================================
# VALIDAR SINTAXIS PYTHON
# ==========================================

compile(

    views,

    str(VIEWS),

    "exec"

)

print("SINTAXIS CORRECTA: views.py")


# ==========================================
# ARCHIVOS A ACTUALIZAR
# ==========================================

archivos = {

    VIEWS: views,

    BASE_HTML: base_html,

    CONSULTA_HTML: consulta_html,

    CSS: css,

}


# ==========================================
# CREAR RESPALDOS
# ==========================================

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


# ==========================================
# GUARDAR ACTUALIZACIONES
# ==========================================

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


# ==========================================
# FINALIZAR
# ==========================================

print("=" * 60)

print("ACTUALIZACION FINALIZADA CORRECTAMENTE")

print("RESPALDO:", RESPALDO.relative_to(BASE))

print("=" * 60)