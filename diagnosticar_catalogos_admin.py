import requests

from getpass import getpass


URL = (
    "https://sitpreco.s2plus.admin.transparencia.gob.bo"
    "/backend/api/system/entidades"
)


def mostrar_estructura(valor, ruta="", nivel=0):

    if nivel > 5:
        return

    if isinstance(valor, dict):

        for clave, contenido in valor.items():

            nueva_ruta = (
                f"{ruta}.{clave}"
                if ruta
                else clave
            )

            print(
                nueva_ruta,
                ":",
                type(contenido).__name__
            )

            if isinstance(contenido, (dict, list)):

                mostrar_estructura(
                    contenido,
                    nueva_ruta,
                    nivel + 1
                )

    elif isinstance(valor, list) and valor:

        mostrar_estructura(
            valor[0],
            ruta + "[]",
            nivel + 1
        )


token = getpass(
    "Ingrese el Bearer Token: "
).strip()

if token.lower().startswith("bearer "):

    token = token[7:].strip()


try:

    respuesta = requests.get(

        URL,

        params={
            "limit": 100,
            "page": 1,
            "order": "-createdAt",
        },

        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        },

        timeout=(15, 180),

        allow_redirects=False

    )

    print("=" * 60)
    print("CATALOGO DE ENTIDADES")
    print("=" * 60)

    print("ESTADO HTTP:", respuesta.status_code)

    respuesta.raise_for_status()

    contenido = respuesta.json()

    datos = contenido.get("datos", {})

    registros = datos.get("rows", [])

    print("TOTAL API:", datos.get("count"))

    print("REGISTROS RECIBIDOS:", len(registros))

    print("=" * 60)
    print("ESTRUCTURA DE CAMPOS")
    print("=" * 60)

    if registros:

        mostrar_estructura(registros[0])

    else:

        print("No existen registros.")

except Exception as error:

    print("ERROR:", type(error).__name__)

finally:

    token = None