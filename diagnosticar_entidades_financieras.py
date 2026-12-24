import os
import requests

from collections import Counter
from getpass import getpass

os.environ.setdefault(
    "DJANGO_SETTINGS_MODULE",
    "config.settings"
)

import django

django.setup()

from django.db import connection


URL = (
    "https://sitpreco.s2plus.transparencia.gob.bo"
    "/backend/api/system/entidades"
)


# ==========================================
# IDENTIFICAR ENTIDADES FINANCIERAS LOCALES
# ==========================================

with connection.cursor() as cursor:

    cursor.execute("""
        SELECT DISTINCT id_entidad, tipo_entidad
        FROM sitpreco.v_funcionarios_financieros
        WHERE id_entidad IS NOT NULL
    """)

    registros = cursor.fetchall()


ids_locales = {
    str(fila[0])
    for fila in registros
}

tipos = sorted({
    str(fila[1]).strip()
    for fila in registros
    if fila[1]
})

print("=" * 60)
print("DIAGNOSTICO DE ENTIDADES FINANCIERAS")
print("=" * 60)

print("Entidades locales:", len(ids_locales))
print("Tipos identificados:", tipos)

if not tipos:
    raise SystemExit(
        "No se identificaron tipos de entidad."
    )


# ==========================================
# SOLICITAR TOKEN
# ==========================================

token = getpass("Ingrese el Bearer Token: ").strip()

if token.lower().startswith("bearer "):
    token = token[7:].strip()

if not token or any(c.isspace() for c in token):
    raise SystemExit("Token incorrecto.")


# ==========================================
# CONSULTAR API
# ==========================================

with requests.Session() as session:

    session.headers.update({
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    })

    for tipo in tipos:

        print("=" * 60)

        print("TIPO DE ENTIDAD:", tipo)

        respuesta = session.get(
            URL,
            params={
                "tipoEntidad": tipo,
                "limit": 10000,
                "page": 1,
                "order": "-createdAt",
            },
            timeout=180,
            allow_redirects=False
        )

        print("ESTADO HTTP:", respuesta.status_code)

        if respuesta.status_code != 200:

            print("No se pudo consultar este tipo.")

            continue

        datos = respuesta.json().get("datos", {})

        filas = datos.get("rows", [])

        total = datos.get("count")

        print("TOTAL API:", total)

        print("REGISTROS RECIBIDOS:", len(filas))

        if total != len(filas):

            print(
                "ADVERTENCIA: resultado posiblemente paginado."
            )

        ids_api = {
            str(fila["id"])
            for fila in filas
            if fila.get("id")
        }

        coincidencias = ids_locales & ids_api

        print("ENTIDADES UNICAS API:", len(ids_api))

        print(
            "COINCIDENCIAS CON POSTGRESQL:",
            len(coincidencias)
        )


        # ==================================
        # DEPARTAMENTOS
        # ==================================

        departamentos = Counter()

        niveles = Counter()

        for fila in filas:

            if str(fila.get("id")) not in coincidencias:

                continue

            departamento = fila.get("departamento") or {}

            nombre = (
                departamento.get("nombre")
                or "SIN DEPARTAMENTO REGISTRADO"
            )

            nivel = (
                fila.get("nivelOrganizacion")
                or "SIN CLASIFICACION"
            )

            departamentos[nombre] += 1

            niveles[nivel] += 1

        print("=" * 60)

        print("ENTIDADES FINANCIERAS POR DEPARTAMENTO")

        print("=" * 60)

        for nombre, cantidad in departamentos.most_common():

            print(f"{nombre}: {cantidad}")

        print("=" * 60)

        print("NIVELES DE ORGANIZACION")

        print("=" * 60)

        for nombre, cantidad in niveles.most_common():

            print(f"{nombre}: {cantidad}")

        print("=" * 60)

        print("CAMPOS DISPONIBLES")

        print("=" * 60)

        if filas:

            for campo, valor in filas[0].items():

                print(
                    f"{campo}: {type(valor).__name__}"
                )

print("=" * 60)

print("DIAGNOSTICO FINALIZADO")

print("NO SE MODIFICO POSTGRESQL")

print("=" * 60)