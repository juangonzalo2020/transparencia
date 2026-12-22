from pathlib import Path
from datetime import datetime
import shutil


# ==========================================
# CONFIGURACION
# ==========================================

BASE = Path(__file__).resolve().parent

CONSULTAS = BASE / (
    "dashboards/modulos/denuncias_admin/consultas.py"
)

VIEWS = BASE / (
    "dashboards/modulos/denuncias_admin/views.py"
)

RESPALDO = BASE / "respaldos_alcance_denuncias" / (

    datetime.now().strftime("%Y%m%d_%H%M%S_%f")

)


# ==========================================
# FUNCION DE REEMPLAZO SEGURO
# ==========================================

def reemplazar(contenido, anterior, nuevo, descripcion):

    cantidad = contenido.count(anterior)

    if cantidad != 1:

        raise RuntimeError(

            f"No se pudo actualizar: {descripcion}. "

            f"Coincidencias encontradas: {cantidad}."

        )

    return contenido.replace(

        anterior,

        nuevo,

        1

    )


# ==========================================
# LEER ARCHIVOS ORIGINALES
# ==========================================

consultas = CONSULTAS.read_text(

    encoding="utf-8-sig"

)

views = VIEWS.read_text(

    encoding="utf-8-sig"

)


# ==========================================
# VERIFICAR ACTUALIZACION ANTERIOR
# ==========================================

if "def obtener_perfil_autorizado(" in views:

    raise RuntimeError(

        "Las restricciones de alcance ya fueron aplicadas."

    )


# ==========================================
# ACTUALIZAR IMPORTACIONES CONSULTAS
# ==========================================

consultas = reemplazar(

    consultas,

    "from django.db import connection",

    """from django.db import connection
from django.core.exceptions import PermissionDenied

from accesos_denuncias.permisos import (
    PerfilAccesoDenuncias,
    construir_restriccion_entidades,
)""",

    "Importaciones de consultas"

)


# ==========================================
# RESTRICCION SQL OBLIGATORIA
# ==========================================

consultas = reemplazar(

    consultas,

    '''    condiciones = ["1 = 1"]
    parametros = []

    if filtros.get("errores"):

        return "WHERE FALSE", []''',

    '''    perfil = filtros.get("_perfil")

    if not isinstance(perfil, PerfilAccesoDenuncias):

        raise PermissionDenied(
            "La consulta requiere un perfil autorizado."
        )

    condicion_acceso, parametros_acceso = (
        construir_restriccion_entidades(perfil)
    )

    condiciones = [
        condicion_acceso
    ]

    parametros = list(
        parametros_acceso
    )

    if filtros.get("errores"):

        return "WHERE FALSE", []''',

    "Restriccion obligatoria por entidades"

)


# ==========================================
# RESTRINGIR CATALOGO DE GESTIONES
# ==========================================

consultas = reemplazar(

    consultas,

    '''def obtener_gestiones():

    sql = f"""
        SELECT DISTINCT gestion
        FROM {VISTA}
        WHERE gestion IS NOT NULL
        ORDER BY gestion DESC
    """

    return ejecutar_consulta(sql)''',

    '''def obtener_gestiones(filtros=None):

    where, parametros = construir_where(
        filtros
    )

    sql = f"""
        SELECT DISTINCT gestion
        FROM {VISTA}
        {where}
        AND gestion IS NOT NULL
        ORDER BY gestion DESC
    """

    return ejecutar_consulta(
        sql,
        parametros
    )''',

    "Catalogo de gestiones"

)


# ==========================================
# RESTRINGIR CATALOGOS PROCESALES
# ==========================================

consultas = reemplazar(

    consultas,

    '''def obtener_catalogos():

    catalogos = {

        "gestiones": obtener_gestiones(),''',

    '''def obtener_catalogos(filtros=None):

    perfil = (filtros or {}).get("_perfil")

    filtros_catalogo = {

        "_perfil": perfil,

    }

    where, parametros = construir_where(
        filtros_catalogo
    )

    catalogos = {

        "gestiones": obtener_gestiones(
            filtros_catalogo
        ),''',

    "Configuracion de catalogos"

)


consultas = reemplazar(

    consultas,

    '''            WHERE {campo} IS NOT NULL
            ORDER BY valor
        """

        catalogos[campo] = ejecutar_consulta(sql)''',

    '''            {where}
            AND {campo} IS NOT NULL
            ORDER BY valor
        """

        catalogos[campo] = ejecutar_consulta(

            sql,

            parametros

        )''',

    "Catalogos segun alcance"

)


# ==========================================
# NO CONSIDERAR PERFIL COMO FILTRO
# ==========================================

consultas = reemplazar(

    consultas,

    '''        if clave != "errores"''',

    '''        if clave not in (
            "errores",
            "_perfil",
        )''',

    "Listado inicial sin filtros"

)


# ==========================================
# IMPORTACIONES VIEWS
# ==========================================

views = reemplazar(

    views,

    "from django.http import JsonResponse",

    """from django.http import JsonResponse
from django.core.exceptions import PermissionDenied

from accesos_denuncias.permisos import (
    obtener_perfil_acceso,
)""",

    "Importaciones views"

)


# ==========================================
# OMITIR PERFIL EN VALIDACION DE FILTROS
# ==========================================

views = reemplazar(

    views,

    '''        if campo != "errores"''',

    '''        if campo not in (
            "errores",
            "_perfil",
        )''',

    "Validacion de filtros"

)


# ==========================================
# EXCLUIR PERFIL DE LA URL
# ==========================================

views = reemplazar(

    views,

    '''        if campo == "errores":

            continue''',

    '''        if campo in (
            "errores",
            "_perfil",
        ):

            continue''',

    "Excluir perfil de querystring"

)


# ==========================================
# VALIDAR PERFIL AUTORIZADO
# ==========================================

views = reemplazar(

    views,

    '''def obtener_contexto_base(request):

    filtros = obtener_filtros(request.GET)

    catalogos = obtener_catalogos()''',

    '''def obtener_perfil_autorizado(request):

    try:

        return obtener_perfil_acceso(
            request.user
        )

    except PermissionDenied:

        registrar_evento(

            accion=EventoAuditoria.Accion.ACCESO_DENEGADO,

            resultado=EventoAuditoria.Resultado.DENEGADO,

            request=request,

            modulo=MODULO,

            recurso=CODIGO_DASHBOARD,

            descripcion=(
                "Acceso denegado por configuracion "
                "de alcance de denuncias."
            ),

            detalles={

                "dashboard": CODIGO_DASHBOARD,

                "operacion": "VALIDACION_ALCANCE",

            },

            codigo_http=403,

        )

        raise


def obtener_contexto_base(request):

    perfil = obtener_perfil_autorizado(
        request
    )

    filtros = obtener_filtros(
        request.GET
    )

    filtros["_perfil"] = perfil

    catalogos = obtener_catalogos(
        filtros
    )''',

    "Validacion del perfil autorizado"

)


# ==========================================
# INCORPORAR PERMISOS AL CONTEXTO
# ==========================================

views = reemplazar(

    views,

    '''        "titulo": TITULO_DASHBOARD,

        "codigo_dashboard": CODIGO_DASHBOARD,''',

    '''        "titulo": TITULO_DASHBOARD,

        "codigo_dashboard": CODIGO_DASHBOARD,

        "alcance_nacional": perfil.acceso_nacional,

        "cantidad_entidades_autorizadas": len(
            perfil.entidades
        ),

        "puede_ver_detalle": perfil.puede_ver_detalle,

        "puede_ver_participantes": perfil.puede_ver_participantes,

        "puede_ver_documentos": perfil.puede_ver_documentos,

        "puede_ver_contactos": perfil.puede_ver_contactos,

        "puede_ver_responsables": perfil.puede_ver_responsables,''',

    "Contexto del perfil autorizado"

)


# ==========================================
# PROTEGER AUTOCOMPLETADO
# ==========================================

views = reemplazar(

    views,

    '''def autocompletar_entidades(request):

    termino = request.GET.get(''',

    '''def autocompletar_entidades(request):

    obtener_perfil_autorizado(
        request
    )

    termino = request.GET.get(''',

    "Proteccion del autocompletado"

)


# ==========================================
# PROTEGER CATALOGO DE MUNICIPIOS
# ==========================================

views = reemplazar(

    views,

    '''def catalogo_municipios(request):

    departamento = request.GET.get(''',

    '''def catalogo_municipios(request):

    obtener_perfil_autorizado(
        request
    )

    departamento = request.GET.get(''',

    "Proteccion del catalogo de municipios"

)


# ==========================================
# VALIDAR SINTAXIS
# ==========================================

archivos = {

    CONSULTAS: consultas,

    VIEWS: views,

}


for ruta, contenido in archivos.items():

    compile(

        contenido,

        str(ruta),

        "exec"

    )

    print(

        "SINTAXIS CORRECTA:",

        ruta.relative_to(BASE)

    )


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
# GUARDAR ARCHIVOS ACTUALIZADOS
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

print("RESTRICCIONES APLICADAS CORRECTAMENTE")

print("RESPALDO:", RESPALDO.relative_to(BASE))

print("=" * 60)