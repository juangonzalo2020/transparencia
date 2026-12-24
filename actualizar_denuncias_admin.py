import argparse
import os
import sys

from pathlib import Path
from uuid import uuid4

import importar_denuncias_admin as origen

from conciliacion_denuncias_admin import (
    conciliar_relaciones,
    ErrorConciliacion,
)


ALIAS = "denuncias_sync"


class ErrorActualizacion(Exception):
    pass


def actualizar_tabla(
    cursor,
    tabla,
    columnas,
    filas,
    claves,
    json_columnas=()
):

    columnas = list(columnas)

    posiciones = [
        columnas.index(clave)
        for clave in claves
    ]

    identificadores = set()

    for fila in filas:

        identificador = tuple(
            fila[posicion]
            for posicion in posiciones
        )

        if (
            None in identificador
            or identificador in identificadores
        ):

            raise ErrorActualizacion(
                f"Clave incorrecta o duplicada en {tabla}."
            )

        identificadores.add(identificador)

    if not filas:
        return

    nombres = ", ".join(
        f'"{columna}"'
        for columna in columnas
    )

    parametros = ", ".join(
        "%s::jsonb"
        if columna in json_columnas
        else "%s"
        for columna in columnas
    )

    conflicto = ", ".join(
        f'"{clave}"'
        for clave in claves
    )

    cambios = ", ".join(
        f'"{columna}" = EXCLUDED."{columna}"'
        for columna in columnas
        if columna not in claves
    )

    accion = (
        f"DO UPDATE SET {cambios}"
        if cambios
        else "DO NOTHING"
    )

    sql = f"""
        INSERT INTO {tabla}
        ({nombres})
        VALUES ({parametros})
        ON CONFLICT ({conflicto})
        {accion}
    """

    cursor.executemany(sql, filas)


def validar_fecha(cursor, tipo, fecha):

    cursor.execute("""
        SELECT MAX(fecha_descarga)
        FROM sitpreco.denuncias_admin_cargas
        WHERE tipo = %s
    """, [tipo])

    anterior = cursor.fetchone()[0]

    if anterior is not None and fecha <= anterior:

        raise ErrorActualizacion(
            f"Descarga antigua o repetida: {tipo}"
        )


def actualizar(datos, conciliar=False):

    os.environ.setdefault(
        "DJANGO_SETTINGS_MODULE",
        "config.settings"
    )

    import django

    django.setup()

    from django.db import connections, transaction

    conexion = connections[ALIAS]

    carga_entidades = uuid4()

    carga_denuncias = uuid4()

    operaciones = [

        (
            "sitpreco.departamentos_admin",
            origen.columnas(
                origen.CAMPOS_DEPARTAMENTOS
            ),
            datos["departamentos"],
            ("id",),
            (),
        ),

        (
            "sitpreco.entidades_admin",
            origen.columnas(
                origen.CAMPOS_ENTIDADES
            ),
            datos["entidades"],
            ("id",),
            (),
        ),

        (
            "sitpreco.denuncias_administrativas",
            list(
                origen.columnas(
                    origen.CAMPOS_DENUNCIAS
                )
            ) + ["ultima_carga_id"],
            [
                tuple(fila) + (carga_denuncias,)
                for fila in datos["denuncias"]
            ],
            ("id",),
            (
                "estado_detalle",
                "estado_admision_detalle",
                "estado_investigacion_detalle",
            ),
        ),

        (
            "sitpreco_admin_privado.denuncias_detalle",
            origen.columnas(
                origen.CAMPOS_DETALLE
            ),
            datos["detalles"],
            ("id_denuncia",),
            (),
        ),

        (
            "sitpreco_admin_privado.participantes",
            origen.columnas(
                origen.CAMPOS_PARTICIPANTES
            ),
            datos["participantes"],
            ("id_denuncia", "id"),
            (),
        ),

        (
            "sitpreco_admin_privado.actos",
            origen.columnas(
                origen.CAMPOS_ACTOS
            ),
            datos["actos"],
            ("id_denuncia", "id"),
            (),
        ),

        (
            "sitpreco_admin_privado.presuntos_hechos",
            ["id_denuncia", "orden", "datos"],
            datos["presuntos_hechos"],
            ("id_denuncia", "orden"),
            ("datos",),
        ),

    ]

    try:

        with transaction.atomic(using=ALIAS):

            with conexion.cursor() as cursor:

                cursor.execute(
                    "SELECT current_database(), current_user"
                )

                if cursor.fetchone() != (
                    "dashboard_db",
                    "app_bi_denuncias_sync"
                ):

                    raise ErrorActualizacion(
                        "Conexion incorrecta."
                    )

                cursor.execute("""
                    SELECT pg_try_advisory_xact_lock(
                        hashtext(%s)::bigint
                    )
                """, [
                    "sitpreco.denuncias_administrativas"
                ])

                if not cursor.fetchone()[0]:

                    raise ErrorActualizacion(
                        "Otra sincronizacion esta en curso."
                    )

                tablas_controladas = [
                    operacion[0]
                    for operacion in operaciones
                ] + [
                    "sitpreco.denuncias_admin_cargas"
                ]

                for tabla in tablas_controladas:

                    cursor.execute("""
                        SELECT relrowsecurity
                        FROM pg_class
                        WHERE oid = %s::regclass
                    """, [tabla])

                    resultado = cursor.fetchone()

                    if resultado is None or resultado[0]:

                        raise ErrorActualizacion(
                            f"Revisar visibilidad de {tabla}."
                        )

                validar_fecha(
                    cursor,
                    "ENTIDADES",
                    datos["fecha_entidades"]
                )

                validar_fecha(
                    cursor,
                    "DENUNCIAS",
                    datos["fecha_denuncias"]
                )

                if conciliar:

                    conciliar_relaciones(
                        cursor,
                        datos
                    )

                cursor.executemany("""
                    INSERT INTO sitpreco.denuncias_admin_cargas
                    (
                        id,
                        tipo,
                        fecha_descarga,
                        cantidad_registros
                    )
                    VALUES (%s, %s, %s, %s)
                """, [

                    (
                        carga_entidades,
                        "ENTIDADES",
                        datos["fecha_entidades"],
                        len(datos["entidades"])
                    ),

                    (
                        carga_denuncias,
                        "DENUNCIAS",
                        datos["fecha_denuncias"],
                        len(datos["denuncias"])
                    ),

                ])

                for (
                    tabla,
                    columnas,
                    filas,
                    claves,
                    json_columnas
                ) in operaciones:

                    actualizar_tabla(
                        cursor,
                        tabla,
                        columnas,
                        filas,
                        claves,
                        json_columnas
                    )

                    print(
                        "PROCESADO:",
                        tabla,
                        len(filas)
                    )

                for (
                    tabla,
                    columnas,
                    filas,
                    claves,
                    json_columnas
                ) in operaciones:

                    cursor.execute(
                        f"SELECT COUNT(*) FROM {tabla}"
                    )

                    total = cursor.fetchone()[0]

                    if total != len(filas):

                        raise ErrorActualizacion(
                            f"Diferencia en {tabla}: "
                            f"API={len(filas)}, "
                            f"PostgreSQL={total}. "
                            "Se cancela toda la actualizacion."
                        )

                    print(
                        "VERIFICADO:",
                        tabla,
                        total
                    )

        print("=" * 65)

        print(
            "ACTUALIZACION FINALIZADA CORRECTAMENTE"
        )

        print("=" * 65)

    finally:

        conexion.close()


def main():

    parser = argparse.ArgumentParser(
        description="Actualizacion administrativa SITPRECO"
    )

    parser.add_argument(
        "--aplicar",
        action="store_true"
    )

    parser.add_argument(
        "--archivo-denuncias",
        type=Path,
        default=origen.ARCHIVO_DENUNCIAS
    )

    parser.add_argument(
        "--archivo-entidades",
        type=Path,
        default=origen.ARCHIVO_ENTIDADES
    )

    parser.add_argument(
        "--conciliar-relaciones",
        action="store_true",
        help="Conciliar participantes y actos autorizados"
    )

    argumentos = parser.parse_args()

    if argumentos.conciliar_relaciones and not argumentos.aplicar:

        parser.error(
            "La conciliacion requiere --aplicar."
        )

    origen.ARCHIVO_DENUNCIAS = (
        argumentos.archivo_denuncias.resolve()
    )

    origen.ARCHIVO_ENTIDADES = (
        argumentos.archivo_entidades.resolve()
    )

    try:

        datos = origen.preparar_datos()

        print("=" * 65)

        print("RESUMEN DE VALIDACION")

        print("=" * 65)

        for nombre, registros in datos.items():

            if isinstance(registros, list):

                print(
                    nombre.upper(),
                    ":",
                    len(registros)
                )

        if argumentos.aplicar:

            actualizar(
                datos,
                conciliar=argumentos.conciliar_relaciones
            )

        else:

            print("VALIDACION CORRECTA")

            print("No se modifico PostgreSQL.")

        return 0

    except (
        ErrorActualizacion,
        ErrorConciliacion,
        origen.ErrorImportacion
    ) as error:

        print("ACTUALIZACION CANCELADA:", error)

        return 1

    except Exception as error:

        print("ERROR:", type(error).__name__)

        return 1


if __name__ == "__main__":

    sys.exit(main())