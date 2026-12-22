import argparse
import os

from collections import Counter
from getpass import getpass

os.environ.setdefault(
    "DJANGO_SETTINGS_MODULE",
    "config.settings"
)

import django

django.setup()

from django.db import connection, transaction

from sincronizar_sitpreco import (
    descargar_catalogo_sincronizacion,
    actualizar_catalogo_sincronizacion,
)


TIPOS_PERMITIDOS = {
    "ENTIDAD",
    "ENTIDAD_FINANCIERA",
}


# ==========================================
# CONSULTAR CATALOGO EXISTENTE
# ==========================================

def obtener_catalogo_actual(cursor):

    cursor.execute("""
        SELECT id, tipo_entidad
        FROM sitpreco.catalogo_entidades_funcionarios
        WHERE vigente = TRUE
    """)

    return {
        str(identificador): tipo
        for identificador, tipo in cursor.fetchall()
    }


# ==========================================
# PROCESO PRINCIPAL
# ==========================================

def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--aplicar",
        action="store_true",
        help="Actualizar el catalogo en PostgreSQL."
    )

    argumentos = parser.parse_args()

    if connection.settings_dict["NAME"] != "dashboard_db":

        raise RuntimeError(
            "Base de datos incorrecta."
        )

    token = getpass(
        "Ingrese el Bearer Token: "
    ).strip()

    if token.lower().startswith("bearer "):

        token = token[7:].strip()

    if not token or any(c.isspace() for c in token):

        raise RuntimeError(
            "Token incorrecto."
        )


    # ======================================
    # DESCARGAR CATALOGO COMPLETO
    # ======================================

    catalogo = descargar_catalogo_sincronizacion(
        token
    )

    token = None

    entidades = catalogo["entidades"]

    descargadas = {
        str(entidad["id"]): entidad["tipo_entidad"]
        for entidad in entidades
    }

    cantidades = Counter(
        descargadas.values()
    )

    if len(descargadas) != len(entidades):

        raise RuntimeError(
            "Existen identificadores duplicados."
        )

    if set(cantidades) != TIPOS_PERMITIDOS:

        raise RuntimeError(
            "No se descargaron ambos catalogos."
        )

    print("=" * 60)

    print("CATALOGO DESCARGADO")

    print("=" * 60)

    for tipo, cantidad in sorted(cantidades.items()):

        print(f"{tipo}: {cantidad}")

    print("TOTAL:", len(entidades))


    # ======================================
    # VALIDAR Y ACTUALIZAR
    # ======================================

    with transaction.atomic():

        with connection.cursor() as cursor:

            if argumentos.aplicar:

                cursor.execute("""
                    SELECT pg_try_advisory_xact_lock(
                        hashtext(
                            'sitpreco.catalogo_entidades_funcionarios'
                        )::bigint
                    )
                """)

                if not cursor.fetchone()[0]:

                    raise RuntimeError(
                        "Existe otra actualizacion en proceso."
                    )

            anteriores = obtener_catalogo_actual(
                cursor
            )

            faltantes = (
                anteriores.keys()
                - descargadas.keys()
            )

            reclasificadas = sum(
                anteriores[identificador]
                != descargadas[identificador]
                for identificador in (
                    anteriores.keys()
                    & descargadas.keys()
                )
            )

            print("=" * 60)

            print("VALIDACION DEL CATALOGO")

            print("=" * 60)

            print(
                "Entidades vigentes anteriores:",
                len(anteriores)
            )

            print(
                "Entidades nuevas:",
                len(descargadas.keys() - anteriores.keys())
            )

            print(
                "Entidades anteriores no recibidas:",
                len(faltantes)
            )

            print(
                "Entidades reclasificadas:",
                reclasificadas
            )

            if faltantes or reclasificadas:

                raise RuntimeError(
                    "Existen diferencias que requieren revision."
                )

            if not argumentos.aplicar:

                print("=" * 60)

                print("VALIDACION FINALIZADA CORRECTAMENTE")

                print("NO SE MODIFICO POSTGRESQL")

                print("=" * 60)

                return

            total = actualizar_catalogo_sincronizacion(
                cursor,
                catalogo
            )

            actualizadas = obtener_catalogo_actual(
                cursor
            )

            if actualizadas != descargadas:

                raise RuntimeError(
                    "El catalogo importado no coincide "
                    "con el catalogo descargado."
                )

    print("=" * 60)

    print("CATALOGO ACTUALIZADO CORRECTAMENTE")

    print("TOTAL IMPORTADO:", total)

    print("=" * 60)


if __name__ == "__main__":

    try:

        main()

    except Exception as error:

        print("ACTUALIZACION CANCELADA:", error)

        raise SystemExit(1)

    finally:

        connection.close()