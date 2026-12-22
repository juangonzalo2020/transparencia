import requests

from getpass import getpass
from collections import Counter


URL = (
    "https://sitpreco.s2plus.admin.transparencia.gob.bo"
    "/backend/api/denuncia/denuncia"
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

            "limit": 10000,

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
    print("ESTADO HTTP:", respuesta.status_code)
    print("=" * 60)

    respuesta.raise_for_status()

    contenido = respuesta.json()

    print("CAMPOS PRINCIPALES:", list(contenido.keys()))

    datos = contenido.get("datos")

    if isinstance(datos, dict):

        print("CAMPOS DE DATOS:", list(datos.keys()))

        print("TOTAL API:", datos.get("count"))

        print("TOTAL COUNT:", datos.get("totalCount"))

        registros = datos.get("rows", [])

    elif isinstance(datos, list):

        registros = datos

    else:

        print("Estructura de datos no reconocida.")

        raise SystemExit(1)

    print("REGISTROS RECIBIDOS:", len(registros))

    if registros:

        print("=" * 60)
        print("CAMPOS DISPONIBLES")
        print("=" * 60)

        for campo, valor in registros[0].items():

            print(
                f"{campo}: {type(valor).__name__}"
            )

            if isinstance(valor, dict):

                for subcampo in valor:

                    print(f"    - {subcampo}")

        print("=" * 60)
        print("REGISTROS POR GESTION")
        print("=" * 60)

        gestiones = Counter()

        for registro in registros:

            gestion = str(
                registro.get("gestion", "")
            )

            if len(gestion) == 4 and gestion.isdigit():

                gestiones[gestion] += 1

        print(dict(gestiones))

        print("=" * 60)
        print("REGISTROS POR ANIO DE CREACION")
        print("=" * 60)

        anios = Counter()

        for registro in registros:

            fecha = str(
                registro.get("createdAt") or ""
            )

            if len(fecha) >= 10 and fecha[:4].isdigit():

                anios[fecha[:4]] += 1

        print(dict(anios))

except Exception as error:

    print("ERROR:", type(error).__name__)

finally:

    token = None