
import os
import time

from getpass import getpass
from uuid import UUID

import requests
import django


os.environ.setdefault(
    "DJANGO_SETTINGS_MODULE",
    "config.settings"
)

django.setup()

from django.db import connection


URL = (
    "https://sitpreco.s2plus.transparencia.gob.bo"
    "/backend/api/system/usuarios"
)

LIMITE = 10000


# ==========================================
# OBTENER UUID ALMACENADOS
# ==========================================

with connection.cursor() as cursor:

    cursor.execute(
        """
        SELECT id
        FROM sitpreco.usuarios
        WHERE es_usuario_financiero = false
        """
    )

    usuarios_db = {
        str(UUID(str(fila[0])))
        for fila in cursor.fetchall()
    }


# ==========================================
# DESCARGAR UUID EN ORDEN ASCENDENTE
# ==========================================

token = getpass(
    "Ingrese el Bearer Token: "
).strip()

usuarios_api = set()

total_api = None

total_roles = 0

total_left_join = 0

duplicados = 0

descarga_terminada = False


with requests.Session() as session:

    session.headers.update({

        "Authorization": f"Bearer {token}",

        "Accept": "application/json",

    })

    for pagina in range(1, 1001):

        respuesta = session.get(

            URL,

            params={

                "esUsuarioFinanciero": "false",

                "limit": LIMITE,

                "page": pagina,

                "order": "createdAt",

            },

            timeout=(15, 180),

            allow_redirects=False,

        )

        respuesta.raise_for_status()

        resultado = respuesta.json()

        if resultado.get("finalizado") is not True:

            raise RuntimeError(
                "La API no confirmo la consulta."
            )

        datos = resultado["datos"]

        cantidad_api = int(datos["count"])

        if total_api is None:

            total_api = cantidad_api

        elif total_api != cantidad_api:

            raise RuntimeError(
                "Cambio el total de la API durante la prueba."
            )

        registros = datos["rows"]

        if not registros:

            descarga_terminada = True

            break

        for usuario in registros:

            if usuario.get("esUsuarioFinanciero") is not False:

                raise RuntimeError(
                    "Tipo de usuario incorrecto."
                )

            identificador = str(
                UUID(str(usuario["id"]))
            )

            if identificador in usuarios_api:

                duplicados += 1

                continue

            usuarios_api.add(identificador)

            roles = usuario["roles"]

            if not isinstance(roles, list):

                raise RuntimeError(
                    "Formato de roles incorrecto."
                )

            total_roles += len(roles)

            total_left_join += max(
                1,
                len(roles)
            )

        print(
            f"Pagina {pagina}: "
            f"{len(usuarios_api)} usuarios unicos"
        )

        time.sleep(1)


if not descarga_terminada:

    raise RuntimeError(
        "La descarga no finalizo correctamente."
    )


# ==========================================
# COMPARAR RESULTADOS
# ==========================================

solo_api = usuarios_api - usuarios_db

solo_db = usuarios_db - usuarios_api

coincidentes = usuarios_api & usuarios_db


print()
print("=" * 60)
print("DIAGNOSTICO FINAL SITPRECO")
print("=" * 60)

print(
    "Total informado por API:",
    total_api
)

print(
    "Usuarios unicos API:",
    len(usuarios_api)
)

print(
    "Usuarios unicos PostgreSQL:",
    len(usuarios_db)
)

print(
    "Usuarios coincidentes:",
    len(coincidentes)
)

print(
    "Usuarios solo en API:",
    len(solo_api)
)

print(
    "Usuarios solo en PostgreSQL:",
    len(solo_db)
)

print(
    "UUID duplicados:",
    duplicados
)

print(
    "Total relaciones de roles:",
    total_roles
)

print(
    "Total simulando LEFT JOIN:",
    total_left_join
)

print(
    "Diferencia del contador:",
    total_api - total_left_join
)

print("=" * 60)

connection.close()
