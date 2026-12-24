from getpass import getpass

import requests


URL = (
    "https://sitpreco.s2plus.admin.transparencia.gob.bo"
    "/backend/api/system/usuarios"
)

token = getpass(
    "Ingrese el Bearer Token de SITPRECO ADMIN: "
).strip()

if token.lower().startswith("bearer "):
    token = token[7:].strip()

if not token:
    raise SystemExit("Debe proporcionar un token.")

try:

    respuesta = requests.get(
        URL,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        },
        params={
            "limit": 50,
            "page": 1,
        },
        timeout=120,
        allow_redirects=False,
    )

except requests.RequestException:
    raise SystemExit("No fue posible conectar con la API.")

print("=" * 60)
print("DIAGNOSTICO DE USUARIOS SITPRECO ADMIN")
print("=" * 60)

print("ESTADO HTTP:", respuesta.status_code)

if respuesta.status_code != 200:
    raise SystemExit("No se pudo consultar el catalogo.")

contenido = respuesta.json()

if not isinstance(contenido, dict):
    raise SystemExit("Formato de respuesta diferente al esperado.")

print("CAMPOS PRINCIPALES:", list(contenido))

datos = contenido.get("datos", {})

if not isinstance(datos, dict):
    print("TIPO DE DATOS:", type(datos).__name__)
    raise SystemExit("Revisar estructura de la respuesta.")

print("TOTAL API:", datos.get("count"))

registros = datos.get("rows", [])

if not isinstance(registros, list):
    raise SystemExit("Formato de registros incorrecto.")

print("REGISTROS RECIBIDOS:", len(registros))

if registros:

    print("=" * 60)
    print("CAMPOS DISPONIBLES")
    print("=" * 60)

    for campo, valor in registros[0].items():

        print(f"{campo}: {type(valor).__name__}")

        if isinstance(valor, dict):

            for subcampo, subvalor in valor.items():

                print(
                    f"    {campo}.{subcampo}: "
                    f"{type(subvalor).__name__}"
                )

print("=" * 60)
print("DIAGNOSTICO FINALIZADO")
print("NO SE MODIFICO POSTGRESQL")
print("=" * 60)