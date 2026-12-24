from getpass import getpass

import requests


URL = (
    "https://sitpreco.s2plus.admin.transparencia.gob.bo"
    "/backend/api/system/usuarios"
)

IDENTIFICADORES = [

    "8422b234-db7b-413f-ab65-2a72641b6ce9",

    "a876c644-b8df-4ba7-a56c-d802abbea429",

]


def main():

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

        for identificador in IDENTIFICADORES:

            print("=" * 60)

            respuesta = sesion.get(

                f"{URL}/{identificador}",

                timeout=120,

                allow_redirects=False,

            )

            print("ESTADO HTTP:", respuesta.status_code)

            if respuesta.status_code != 200:
                continue

            contenido = respuesta.json()

            if not isinstance(contenido, dict):

                print("ESTRUCTURA NO RECONOCIDA")
                continue

            print("CAMPOS PRINCIPALES:", list(contenido))

            datos = contenido.get("datos", contenido)

            if isinstance(datos, dict):

                print("CAMPOS DISPONIBLES:", list(datos))

                print(
                    "UUID COINCIDENTE:",
                    str(datos.get("id")) == identificador
                )

                persona = datos.get("persona")

                if isinstance(persona, dict):

                    print(
                        "CAMPOS PERSONA:",
                        list(persona)
                    )

                    print(
                        "NOMBRE DISPONIBLE:",
                        bool(persona.get("nombres"))
                    )

            else:

                print("TIPO DE DATOS:", type(datos).__name__)

    print("=" * 60)
    print("DIAGNOSTICO FINALIZADO")
    print("NO SE MODIFICO POSTGRESQL")
    print("=" * 60)


if __name__ == "__main__":

    try:

        main()

    except requests.RequestException:

        print("ERROR DE CONEXION CON SITPRECO ADMIN.")
        raise SystemExit(1)