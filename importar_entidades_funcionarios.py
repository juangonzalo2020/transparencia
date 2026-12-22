import json
import argparse
import psycopg

from pathlib import Path
from uuid import UUID
from getpass import getpass
from datetime import datetime


ARCHIVO = Path(
    "descarga_entidades_funcionarios"
) / "entidades_funcionarios.json"


SQL_IMPORTACION = """
    INSERT INTO sitpreco.catalogo_entidades_funcionarios (

        id,
        codigo,
        nombre,
        sigla,
        estado,
        tipo_entidad,
        nivel_organizacion,
        id_departamento,
        nombre_departamento,
        id_entidad_admin,
        vigente,
        fecha_actualizacion

    )
    VALUES (
        %s, %s, %s, %s, %s,
        %s, %s, %s, %s, %s,
        TRUE, %s
    )

    ON CONFLICT (id)

    DO UPDATE SET

        codigo = EXCLUDED.codigo,

        nombre = EXCLUDED.nombre,

        sigla = EXCLUDED.sigla,

        estado = EXCLUDED.estado,

        tipo_entidad = EXCLUDED.tipo_entidad,

        nivel_organizacion = EXCLUDED.nivel_organizacion,

        id_departamento = EXCLUDED.id_departamento,

        nombre_departamento = EXCLUDED.nombre_departamento,

        id_entidad_admin = EXCLUDED.id_entidad_admin,

        vigente = TRUE,

        fecha_actualizacion = EXCLUDED.fecha_actualizacion
"""


def convertir_uuid(valor):

    if valor is None or valor == "":
        return None

    return UUID(str(valor))


def preparar_datos():

    if not ARCHIVO.exists():

        raise RuntimeError(
            "No existe el archivo de descarga."
        )

    with ARCHIVO.open(
        "r",
        encoding="utf-8-sig"
    ) as archivo:

        contenido = json.load(archivo)

    if contenido.get("finalizado") is not True:

        raise RuntimeError(
            "La descarga no ha finalizado."
        )

    entidades = contenido["entidades"]

    total_api = int(
        contenido["total_api"]
    )

    total_descargado = int(
        contenido["total_descargado"]
    )

    if (
        total_api <= 0
        or len(entidades) != total_api
        or len(entidades) != total_descargado
    ):

        raise RuntimeError(
            "La descarga esta incompleta."
        )

    fecha_descarga = datetime.fromisoformat(
        contenido["fecha_descarga"]
    )

    if fecha_descarga.utcoffset() is None:

        raise RuntimeError(
            "Fecha de descarga sin zona horaria."
        )

    filas = []

    identificadores = set()

    for entidad in entidades:

        identificador = convertir_uuid(
            entidad["id"]
        )

        if identificador is None:

            raise RuntimeError(
                "Identificador de entidad incorrecto."
            )

        if identificador in identificadores:

            raise RuntimeError(
                "Existen entidades repetidas."
            )

        identificadores.add(
            identificador
        )

        nombre = str(
            entidad.get("nombre") or ""
        ).strip()

        if not nombre:

            raise RuntimeError(
                "Existe una entidad sin nombre."
            )

        filas.append((

            identificador,

            entidad.get("codigo"),

            nombre,

            entidad.get("sigla"),

            entidad.get("estado"),

            entidad.get("tipo_entidad"),

            entidad.get("nivel_organizacion"),

            convertir_uuid(
                entidad.get("id_departamento")
            ),

            entidad.get(
                "nombre_departamento"
            ),

            convertir_uuid(
                entidad.get("id_entidad_admin")
            ),

            fecha_descarga,

        ))

    return filas, fecha_descarga


def importar(filas, fecha_descarga):

    password = getpass(
        "Contrasena del administrador PostgreSQL: "
    )

    with psycopg.connect(

        host="127.0.0.1",

        port=5432,

        dbname="dashboard_db",

        user="postgres",

        password=password,

        connect_timeout=10

    ) as conexion:

        with conexion.cursor() as cursor:

            cursor.execute("""
                SELECT pg_try_advisory_xact_lock(
                    hashtext(
                        'sitpreco.catalogo_entidades_funcionarios'
                    )::bigint
                )
            """)

            if not cursor.fetchone()[0]:

                raise RuntimeError(
                    "Existe otra importacion en ejecucion."
                )

            cursor.execute("""
                SELECT MAX(fecha_actualizacion)
                FROM sitpreco.catalogo_entidades_funcionarios
                WHERE vigente = TRUE
            """)

            ultima_actualizacion = (
                cursor.fetchone()[0]
            )

            if (
                ultima_actualizacion
                and fecha_descarga < ultima_actualizacion
            ):

                raise RuntimeError(
                    "El archivo es anterior a la ultima actualizacion."
                )

            # Marcar registros anteriores como no vigentes.
            # No se eliminan registros del catalogo.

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
                SELECT

                    COUNT(*),

                    COUNT(*) FILTER (
                        WHERE vigente = TRUE
                    ),

                    COUNT(*) FILTER (
                        WHERE vigente = TRUE
                        AND nombre_departamento IS NOT NULL
                    ),

                    COUNT(*) FILTER (
                        WHERE vigente = TRUE
                        AND nombre_departamento IS NULL
                    )

                FROM sitpreco.catalogo_entidades_funcionarios
            """)

            (
                total,
                vigentes,
                con_departamento,
                sin_departamento
            ) = cursor.fetchone()

            if vigentes != len(filas):

                raise RuntimeError(
                    "La cantidad importada es incorrecta."
                )

    print("=" * 60)

    print(
        "IMPORTACION FINALIZADA CORRECTAMENTE"
    )

    print("=" * 60)

    print("TOTAL CATALOGO:", total)

    print("ENTIDADES VIGENTES:", vigentes)

    print(
        "CON DEPARTAMENTO:",
        con_departamento
    )

    print(
        "SIN DEPARTAMENTO:",
        sin_departamento
    )

    print("=" * 60)


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(

        "--aplicar",

        action="store_true",

        help="Aplicar la importacion en PostgreSQL"

    )

    argumentos = parser.parse_args()

    try:

        filas, fecha_descarga = preparar_datos()

        print("=" * 60)

        print("VALIDACION DEL CATALOGO")

        print("=" * 60)

        print(
            "ENTIDADES VALIDADAS:",
            len(filas)
        )

        print(
            "FECHA DESCARGA:",
            fecha_descarga
        )

        if not argumentos.aplicar:

            print(
                "MODO VALIDACION: "
                "PostgreSQL no fue modificado."
            )

            return 0

        importar(
            filas,
            fecha_descarga
        )

        return 0

    except psycopg.Error as error:

        print(
            "ERROR POSTGRESQL. SQLSTATE:",
            error.sqlstate
        )

        print(
            "La importacion no fue confirmada."
        )

        return 1

    except (
        RuntimeError,
        ValueError,
        KeyError,
        TypeError,
        OSError
    ) as error:

        print(
            "IMPORTACION CANCELADA:",
            error
        )

        return 1


if __name__ == "__main__":

    raise SystemExit(main())