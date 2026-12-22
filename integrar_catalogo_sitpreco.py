from pathlib import Path
from datetime import datetime
import shutil


RUTA = Path("sincronizar_sitpreco.py")


def reemplazar(contenido, original, nuevo):

    if contenido.count(original) != 1:

        raise RuntimeError(
            "No se encontro un bloque unico "
            "para realizar la actualizacion."
        )

    return contenido.replace(
        original,
        nuevo,
        1
    )


if not RUTA.exists():

    raise RuntimeError(
        "No existe sincronizar_sitpreco.py."
    )


for archivo in (

    "descargar_entidades_funcionarios.py",

    "importar_entidades_funcionarios.py",

):

    if not Path(archivo).exists():

        raise RuntimeError(
            f"No existe el archivo: {archivo}"
        )


contenido = RUTA.read_text(
    encoding="utf-8-sig"
)


if "def descargar_catalogo_sincronizacion(" in contenido:

    raise RuntimeError(
        "La integracion ya fue aplicada."
    )


# ==========================================
# FUNCIONES DEL NUEVO CATALOGO
# ==========================================

funciones = '''
def descargar_catalogo_sincronizacion(token):

    from datetime import datetime, timezone

    from descargar_entidades_funcionarios import (
        descargar_entidades,
    )

    logger.info(
        "Iniciando descarga del catalogo "
        "de entidades y departamentos."
    )

    entidades, total_api = descargar_entidades(
        token
    )

    if (
        total_api <= 0
        or len(entidades) != total_api
    ):

        raise ErrorSincronizacion(
            "Descarga incompleta del catalogo de entidades."
        )

    fecha_descarga = datetime.now(
        timezone.utc
    )

    con_departamento = sum(

        bool(entidad.get("nombre_departamento"))

        for entidad in entidades

    )

    logger.info(
        "Entidades descargadas: %s",
        len(entidades)
    )

    logger.info(
        "Entidades con departamento: %s",
        con_departamento
    )

    logger.info(
        "Entidades sin departamento: %s",
        len(entidades) - con_departamento
    )

    return {

        "entidades": entidades,

        "total_api": total_api,

        "fecha_descarga": fecha_descarga,

    }


def actualizar_catalogo_sincronizacion(
    cursor,
    catalogo
):

    from importar_entidades_funcionarios import (
        SQL_IMPORTACION,
        convertir_uuid,
    )

    entidades = catalogo["entidades"]

    fecha_descarga = catalogo["fecha_descarga"]

    if len(entidades) != catalogo["total_api"]:

        raise ErrorSincronizacion(
            "Cantidad incorrecta de entidades."
        )

    cursor.execute("""
        SELECT pg_try_advisory_xact_lock(
            hashtext(
                'sitpreco.catalogo_entidades_funcionarios'
            )::bigint
        )
    """)

    if not cursor.fetchone()[0]:

        raise ErrorSincronizacion(
            "Existe otra actualizacion del catalogo."
        )

    cursor.execute("""
        SELECT MAX(fecha_actualizacion)
        FROM sitpreco.catalogo_entidades_funcionarios
        WHERE vigente = TRUE
    """)

    ultima_actualizacion = cursor.fetchone()[0]

    if (
        ultima_actualizacion
        and fecha_descarga < ultima_actualizacion
    ):

        raise ErrorSincronizacion(
            "El catalogo descargado es anterior "
            "a la ultima actualizacion."
        )

    filas = []

    identificadores = set()

    for entidad in entidades:

        identificador = convertir_uuid(
            entidad["id"]
        )

        if (
            identificador is None
            or identificador in identificadores
        ):

            raise ErrorSincronizacion(
                "Identificador de entidad incorrecto."
            )

        identificadores.add(
            identificador
        )

        filas.append((

            identificador,

            entidad.get("codigo"),

            entidad["nombre"],

            entidad.get("sigla"),

            entidad.get("estado"),

            entidad.get("tipo_entidad"),

            entidad.get("nivel_organizacion"),

            convertir_uuid(
                entidad.get("id_departamento")
            ),

            entidad.get("nombre_departamento"),

            convertir_uuid(
                entidad.get("id_entidad_admin")
            ),

            fecha_descarga,

        ))

    cursor.execute("""
        UPDATE sitpreco.catalogo_entidades_funcionarios
        SET vigente = FALSE
        WHERE vigente = TRUE
    """)

    cursor.executemany(

        SQL_IMPORTACION,

        filas

    )

    cursor.execute("""
        SELECT COUNT(*)
        FROM sitpreco.catalogo_entidades_funcionarios
        WHERE vigente = TRUE
    """)

    total_importado = cursor.fetchone()[0]

    if total_importado != len(filas):

        raise ErrorSincronizacion(
            "La cantidad de entidades importadas "
            "no coincide con la descarga."
        )

    return total_importado


'''


contenido = reemplazar(

    contenido,

    "def importar_base_datos(carpeta):",

    funciones
    + "def importar_base_datos(carpeta, catalogo):"

)


# ==========================================
# INCORPORAR TRANSACCION GENERAL
# ==========================================

contenido = reemplazar(

    contenido,

    "    from django.db import connection\n",

    "    from django.db import connection, transaction\n"

)


original = '''        runpy.run_path(
            str(ruta_importador),
            run_name="__main__"
        )'''


nuevo = '''        with transaction.atomic():

            with connection.cursor() as cursor:

                total_entidades = (
                    actualizar_catalogo_sincronizacion(
                        cursor,
                        catalogo
                    )
                )

            runpy.run_path(
                str(ruta_importador),
                run_name="__main__"
            )

        logger.info(
            "Catalogo de entidades actualizado: %s registros.",
            total_entidades
        )'''


contenido = reemplazar(

    contenido,

    original,

    nuevo

)


# ==========================================
# DESCARGAR CATALOGO ANTES DE LOS USUARIOS
# ==========================================

original = '''                # ==========================
                # FUNCIONARIOS PUBLICOS
                # =========================='''


nuevo = '''                # ==========================
                # ENTIDADES Y DEPARTAMENTOS
                # ==========================

                catalogo = descargar_catalogo_sincronizacion(
                    token
                )

                # ==========================
                # FUNCIONARIOS PUBLICOS
                # =========================='''


contenido = reemplazar(

    contenido,

    original,

    nuevo

)


# ==========================================
# ENVIAR CATALOGO A LA IMPORTACION
# ==========================================

contenido = reemplazar(

    contenido,

    "                importar_base_datos(carpeta)",

    """                importar_base_datos(
                    carpeta,
                    catalogo
                )"""

)


# ==========================================
# ACTUALIZAR DESCRIPCION
# ==========================================

contenido = contenido.replace(

    '"de validar ambas descargas"',

    '"de validar todas las descargas"'

)


# ==========================================
# VALIDAR ANTES DE GUARDAR
# ==========================================

compile(

    contenido,

    str(RUTA),

    "exec"

)

print(
    "SINTAXIS CORRECTA:", RUTA
)


# ==========================================
# GENERAR RESPALDO
# ==========================================

marca = datetime.now().strftime(
    "%Y%m%d_%H%M%S_%f"
)

respaldo = Path(
    "respaldos_integracion_catalogo"
) / marca

respaldo.mkdir(
    parents=True,
    exist_ok=False
)

shutil.copy2(

    RUTA,

    respaldo / RUTA.name

)


# ==========================================
# GUARDAR ARCHIVO ACTUALIZADO
# ==========================================

temporal = RUTA.with_suffix(".tmp")

temporal.write_text(

    contenido,

    encoding="utf-8"

)

temporal.replace(RUTA)


print("=" * 60)

print(
    "INTEGRACION FINALIZADA CORRECTAMENTE"
)

print("=" * 60)

print("ARCHIVO ACTUALIZADO:", RUTA)

print("RESPALDO:", respaldo)

print("=" * 60)