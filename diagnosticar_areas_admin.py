from getpass import getpass

import requests


URL = (
    "https://sitpreco.s2plus.admin.transparencia.gob.bo"
    "/backend/api/system/areas"
)

ID_AREA = "526f61c4-4e24-44f4-a33a-4b35fa7a2714"

token = getpass(
    "Ingrese el Bearer Token SITPRECO ADMIN: "
).strip()

if token.lower().startswith("bearer "):
    token = token[7:].strip()

if not token:
    raise SystemExit("Token no proporcionado.")

with requests.Session() as sesion:

    sesion.headers.update({

        "Authorization": f"Bearer {token}",

        "Accept": "application/json",

    })

    print("=" * 60)
    print("CATALOGO GENERAL DE AREAS")
    print("=" * 60)

    respuesta = sesion.get(

        URL,

        params={
            "limit": 50,
            "page": 1,
        },

        timeout=120,

        allow_redirects=False,

    )

    print("ESTADO HTTP:", respuesta.status_code)

    if respuesta.status_code == 200:

        contenido = respuesta.json()

        datos = contenido.get("datos", {})

        print("ESTRUCTURA:", type(datos).__name__)

        if isinstance(datos, dict):

            print("TOTAL API:", datos.get("count"))

            registros = datos.get("rows", [])

        elif isinstance(datos, list):

            registros = datos

        else:

            registros = []

        print("REGISTROS RECIBIDOS:", len(registros))

        if registros:

            print("CAMPOS DISPONIBLES:")

            for campo, valor in registros[0].items():

                print(campo, ":", type(valor).__name__)

    print("=" * 60)
    print("CONSULTA INDIVIDUAL DE AREA")
    print("=" * 60)

    respuesta = sesion.get(

        f"{URL}/{ID_AREA}",

        timeout=120,

        allow_redirects=False,

    )

    print("ESTADO HTTP:", respuesta.status_code)

    if respuesta.status_code == 200:

        datos = respuesta.json().get("datos", {})

        if isinstance(datos, dict):

            print("CAMPOS:", list(datos))

            print("UUID COINCIDENTE:", datos.get("id") == ID_AREA)

            print("NOMBRE:", datos.get("nombre"))

            print("SIGLA:", datos.get("sigla"))

print("=" * 60)
print("DIAGNOSTICO FINALIZADO")
print("NO SE MODIFICO POSTGRESQL")
print("=" * 60)