import os
import tempfile

from pathlib import Path
from getpass import getpass

import importar_denuncias_admin as origen

from sincronizar_denuncias_admin import (
    descargar,
    SCRIPT_DENUNCIAS,
    SCRIPT_ENTIDADES,
    CARPETA_RESTRINGIDA,
)


def main():

    token = getpass(
        "Ingrese el Bearer Token de SITPRECO ADMIN: "
    ).strip()

    if token.lower().startswith("bearer "):

        token = token[7:].strip()

    if not token:

        raise RuntimeError("Token no proporcionado.")

    with tempfile.TemporaryDirectory(
        prefix="diagnostico_admin_",
        dir=CARPETA_RESTRINGIDA
    ) as temporal:

        carpeta = Path(temporal)

        archivo_denuncias = (
            carpeta / "denuncias_admin_completa.json"
        )

        archivo_entidades = (
            carpeta / "entidades_admin.json"
        )

        descargar(
            SCRIPT_DENUNCIAS,
            archivo_denuncias,
            token
        )

        descargar(
            SCRIPT_ENTIDADES,
            archivo_entidades,
            token
        )

        token = None

        origen.ARCHIVO_DENUNCIAS = archivo_denuncias

        origen.ARCHIVO_ENTIDADES = archivo_entidades

        datos = origen.preparar_datos()

        os.environ.setdefault(
            "DJANGO_SETTINGS_MODULE",
            "config.settings"
        )

        import django

        django.setup()

        from django.db import connections, transaction

        conexion = connections["denuncias_sync"]

        tablas = [

            (
                "DEPARTAMENTOS",
                "sitpreco.departamentos_admin",
                origen.columnas(
                    origen.CAMPOS_DEPARTAMENTOS
                ),
                datos["departamentos"],
                ("id",),
            ),

            (
                "ENTIDADES",
                "sitpreco.entidades_admin",
                origen.columnas(
                    origen.CAMPOS_ENTIDADES
                ),
                datos["entidades"],
                ("id",),
            ),

            (
                "DENUNCIAS",
                "sitpreco.denuncias_administrativas",
                origen.columnas(
                    origen.CAMPOS_DENUNCIAS
                ),
                datos["denuncias"],
                ("id",),
            ),

            (
                "DETALLES",
                "sitpreco_admin_privado.denuncias_detalle",
                origen.columnas(
                    origen.CAMPOS_DETALLE
                ),
                datos["detalles"],
                ("id_denuncia",),
            ),

            (
                "PARTICIPANTES",
                "sitpreco_admin_privado.participantes",
                origen.columnas(
                    origen.CAMPOS_PARTICIPANTES
                ),
                datos["participantes"],
                ("id_denuncia", "id"),
            ),

            (
                "ACTOS",
                "sitpreco_admin_privado.actos",
                origen.columnas(
                    origen.CAMPOS_ACTOS
                ),
                datos["actos"],
                ("id_denuncia", "id"),
            ),

            (
                "PRESUNTOS HECHOS",
                "sitpreco_admin_privado.presuntos_hechos",
                ["id_denuncia", "orden", "datos"],
                datos["presuntos_hechos"],
                ("id_denuncia", "orden"),
            ),

        ]

        try:

            with transaction.atomic(using="denuncias_sync"):

                with conexion.cursor() as cursor:

                    cursor.execute("""
                        SET TRANSACTION ISOLATION LEVEL
                        REPEATABLE READ READ ONLY
                    """)

                    print("=" * 65)

                    print("DIAGNOSTICO DE DIFERENCIAS")

                    print("=" * 65)

                    for (
                        nombre,
                        tabla,
                        columnas,
                        filas,
                        claves
                    ) in tablas:

                        columnas = list(columnas)

                        posiciones = [
                            columnas.index(clave)
                            for clave in claves
                        ]

                        api = {
                            tuple(
                                str(fila[posicion])
                                for posicion in posiciones
                            )
                            for fila in filas
                        }

                        campos = ", ".join(claves)

                        cursor.execute(
                            f"SELECT {campos} FROM {tabla}"
                        )

                        bd = {
                            tuple(str(valor) for valor in fila)
                            for fila in cursor.fetchall()
                        }

                        print("-" * 65)

                        print(nombre)

                        print("Total API:", len(api))

                        print("Total PostgreSQL:", len(bd))

                        print(
                            "Coincidentes:",
                            len(api & bd)
                        )

                        print(
                            "Solo en API:",
                            len(api - bd)
                        )

                        print(
                            "Solo en PostgreSQL:",
                            len(bd - api)
                        )

                        print(
                            "Claves duplicadas en descarga:",
                            len(filas) - len(api)
                        )

        finally:

            conexion.close()

    print("=" * 65)

    print("DIAGNOSTICO FINALIZADO")

    print("NO SE MODIFICO POSTGRESQL")

    print("=" * 65)


if __name__ == "__main__":

    main()