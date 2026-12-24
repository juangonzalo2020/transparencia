import os
from math import ceil
from getpass import getpass
from uuid import UUID

import requests

os.environ.setdefault(
    "DJANGO_SETTINGS_MODULE",
    "config.settings"
)

import django

django.setup()

from django.db import connections


URL = (
    "https://sitpreco.s2plus.admin.transparencia.gob.bo"
    "/backend/api/system/usuarios"
)

LIMITE = 1000


def main():

    token = getpass(
        "Ingrese el Bearer Token SITPRECO ADMIN: "
    ).strip()

    if token.lower().startswith("bearer "):
        token = token[7:].strip()

    if not token:
        raise RuntimeError("Token no proporcionado.")

    identificadores = set()
    repetidos = 0
    recibidos = 0
    total_api = None
    paginas = None
    pagina = 1

    with requests.Session() as sesion:

        sesion.headers.update({
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        })

        while True:

            respuesta = sesion.get(
                URL,
                params={
                    "limit": LIMITE,
                    "page": pagina,
                    "order": "-createdAt",
                },
                timeout=180,
                allow_redirects=False,
            )

            if respuesta.status_code != 200:
                raise RuntimeError(
                    f"Error HTTP: {respuesta.status_code}"
                )

            datos = respuesta.json()["datos"]

            total_actual = int(datos["count"])
            registros = datos["rows"]

            if not isinstance(registros, list):
                raise RuntimeError(
                    "Formato de registros incorrecto."
                )

            if total_api is None:

                total_api = total_actual

                if total_api <= 0:
                    raise RuntimeError("Catalogo vacio.")

                paginas = ceil(total_api / LIMITE)

                print("=" * 60)
                print("TOTAL API:", total_api)
                print("PAGINAS ESPERADAS:", paginas)
                print("=" * 60)

                if total_api > LIMITE and len(registros) < LIMITE / 2:
                    raise RuntimeError(
                        "La API podria estar aplicando un limite menor."
                    )

            elif total_actual != total_api:

                raise RuntimeError(
                    "El total de usuarios cambio durante la descarga."
                )

            for usuario in registros:

                identificador = UUID(str(usuario["id"]))

                if identificador in identificadores:
                    repetidos += 1

                identificadores.add(identificador)

            recibidos += len(registros)

            print(
                f"Pagina {pagina}/{paginas} | "
                f"Recibidos: {len(registros)} | "
                f"Unicos acumulados: {len(identificadores)}"
            )

            if pagina >= paginas:
                break

            if not registros:
                raise RuntimeError(
                    "Pagina vacia antes de finalizar."
                )

            # No terminar anticipadamente por paginas cortas.
            pagina += 1

    print("=" * 60)
    print("RESULTADO DE DESCARGA")
    print("=" * 60)

    print("TOTAL API:", total_api)
    print("REGISTROS RECIBIDOS:", recibidos)
    print("UUID UNICOS:", len(identificadores))
    print("REPETIDOS:", repetidos)
    print("DIFERENCIA:", total_api - len(identificadores))

    print("=" * 60)
    print("COINCIDENCIAS CON DENUNCIAS ADMINISTRATIVAS")
    print("=" * 60)

    with connections["denuncias_sync"].cursor() as cursor:

        campos = [
            "id_usuario_actual_asignado",
            "user_created",
            "user_updated",
        ]

        for campo in campos:

            cursor.execute(f"""
                SELECT {campo}, COUNT(*)
                FROM sitpreco_admin_privado.denuncias_detalle
                WHERE {campo} IS NOT NULL
                GROUP BY {campo}
            """)

            registros = cursor.fetchall()

            total = sum(
                cantidad
                for identificador, cantidad in registros
            )

            coincidencias = sum(
                cantidad
                for identificador, cantidad in registros
                if UUID(str(identificador)) in identificadores
            )

            print("-" * 60)
            print("CAMPO:", campo)
            print("UUID DISTINTOS:", len(registros))
            print("REGISTROS:", total)
            print("IDENTIFICADOS:", coincidencias)
            print("SIN IDENTIFICAR:", total - coincidencias)

    print("=" * 60)

    if len(identificadores) == total_api and repetidos == 0:

        print("DESCARGA COMPLETA VALIDADA")

    else:

        print("EXISTEN DIFERENCIAS DE PAGINACION")
        print("NO APTA TODAVIA PARA IMPORTACION COMPLETA")

    print("NO SE MODIFICO POSTGRESQL")
    print("=" * 60)


if __name__ == "__main__":

    try:
        main()

    except requests.RequestException:
        print("ERROR DE CONEXION CON SITPRECO ADMIN.")
        raise SystemExit(1)

    except (RuntimeError, ValueError, KeyError, TypeError) as error:
        print("DIAGNOSTICO CANCELADO:", error)
        raise SystemExit(1)