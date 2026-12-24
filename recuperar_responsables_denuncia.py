import argparse
from getpass import getpass

import requests

from instalar_responsables_admin import (
    iniciar,
    preparar,
    TABLE,
    URL,
)

iniciar()

from django.db import connections, transaction


parser = argparse.ArgumentParser()

parser.add_argument("codigo")

parser.add_argument(
    "--aplicar",
    action="store_true"
)

args = parser.parse_args()

db = connections["denuncias_sync"]

SQL_DENUNCIA = """
    SELECT
        d.id_denuncia,
        d.id_usuario_actual_asignado,
        d.user_created,
        d.user_updated
    FROM sitpreco.denuncias_administrativas a
    JOIN sitpreco_admin_privado.denuncias_detalle d
        ON d.id_denuncia = a.id
    WHERE COALESCE(
        to_jsonb(a)->>'codigo',
        to_jsonb(a)->>'codigo_denuncia'
    ) = %s
"""


with db.cursor() as c:

    c.execute(SQL_DENUNCIA, [args.codigo])

    registros = c.fetchall()

    if len(registros) != 1:

        raise SystemExit(
            f"Denuncias encontradas: {len(registros)}. "
            "Se esperaba exactamente una."
        )

    registro = registros[0]

    responsables = {

        "ASIGNADO": registro[1],

        "CREADOR": registro[2],

        "ACTUALIZADOR": registro[3],

    }

    pendientes = set()

    print("=" * 60)
    print("DENUNCIA:", args.codigo)
    print("=" * 60)

    for tipo, identificador in responsables.items():

        print("-" * 60)
        print("RESPONSABLE:", tipo)

        if identificador is None:

            print("SIN USUARIO REGISTRADO")
            continue

        c.execute(
            f"""
            SELECT COUNT(*)
            FROM {TABLE}
            WHERE id = %s
            AND TRIM(nombre_completo) <> ''
            """,
            [identificador]
        )

        encontrado = c.fetchone()[0]

        if encontrado:

            print("DISPONIBLE EN POSTGRESQL")

        else:

            print("NO DISPONIBLE EN POSTGRESQL")

            pendientes.add(identificador)


if not pendientes:

    raise SystemExit(
        "Todos los usuarios registrados existen en el catalogo. "
        "Se debe revisar la vista del dashboard."
    )


token = getpass(
    "Ingrese el Bearer Token SITPRECO ADMIN: "
).strip()

if token.lower().startswith("bearer "):

    token = token[7:].strip()

if not token:

    raise SystemExit("Token no proporcionado.")


recuperados = []

with requests.Session() as sesion:

    sesion.headers.update({

        "Authorization": f"Bearer {token}",

        "Accept": "application/json",

    })

    for identificador in pendientes:

        print("-" * 60)

        respuesta = sesion.get(

            f"{URL}/{identificador}",

            timeout=120,

            allow_redirects=False,

        )

        print("ESTADO HTTP:", respuesta.status_code)

        if respuesta.status_code in (404, 410):

            print("USUARIO NO DISPONIBLE EN LA API")
            continue

        if respuesta.status_code != 200:

            raise SystemExit(
                "Consulta cancelada por error de API."
            )

        datos = respuesta.json()["datos"]

        recibido, fila = preparar(datos)

        if recibido != identificador:

            raise SystemExit("UUID recibido incorrecto.")

        if fila is None:

            print("USUARIO EXISTE PERO NO TIENE NOMBRE")
            continue

        recuperados.append(fila)

        print("USUARIO RECUPERADO CORRECTAMENTE")


print("=" * 60)
print("USUARIOS RECUPERADOS:", len(recuperados))
print("=" * 60)


if args.aplicar and recuperados:

    with transaction.atomic(using="denuncias_sync"):

        with db.cursor() as c:

            c.execute(
                "SELECT pg_try_advisory_xact_lock(hashtext(%s)::bigint)",
                ["sitpreco.denuncias_administrativas"]
            )

            if not c.fetchone()[0]:

                raise RuntimeError(
                    "Existe una sincronizacion en curso."
                )

            c.execute(
                "SELECT pg_try_advisory_xact_lock(hashtext(%s)::bigint)",
                [TABLE]
            )

            if not c.fetchone()[0]:

                raise RuntimeError(
                    "Existe una actualizacion de responsables."
                )

            c.execute(SQL_DENUNCIA, [args.codigo])

            if c.fetchall() != [registro]:

                raise RuntimeError(
                    "La denuncia cambio durante la consulta."
                )

            c.executemany(
                f"""
                INSERT INTO {TABLE}
                (
                    id,
                    nombre_completo,
                    usuario,
                    cargo,
                    estado
                )
                VALUES (%s,%s,%s,%s,%s)

                ON CONFLICT (id)

                DO UPDATE SET

                    nombre_completo = EXCLUDED.nombre_completo,

                    usuario = EXCLUDED.usuario,

                    cargo = EXCLUDED.cargo,

                    estado = EXCLUDED.estado,

                    fecha_actualizacion = NOW()
                """,
                recuperados
            )

    print("POSTGRESQL ACTUALIZADO CORRECTAMENTE")

else:

    print("NO SE MODIFICO POSTGRESQL")