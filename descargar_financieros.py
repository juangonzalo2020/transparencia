import json
import time
from pathlib import Path
from getpass import getpass
from collections import Counter

import requests


URL = (
    "https://sitpreco.s2plus.transparencia.gob.bo"
    "/backend/api/system/usuarios"
)

LIMITE = 200

CARPETA = Path("descarga_financieros")
ARCHIVO_FINAL = CARPETA / "usuarios_financieros.json"

CARPETA.mkdir(exist_ok=True)

TOKEN = getpass("Ingrese el Bearer Token: ").strip()

headers = {
    "Authorization": f"Bearer {TOKEN}",
    "Accept": "application/json"
}


def guardar_json(ruta, contenido):

    temporal = ruta.with_suffix(".tmp")

    with temporal.open("w", encoding="utf-8") as archivo:

        json.dump(
            contenido,
            archivo,
            ensure_ascii=False,
            indent=2
        )

    temporal.replace(ruta)


usuarios = {}
pagina = 1
total_api = None
descarga_terminada = False
duplicados = 0

try:

    with requests.Session() as session:

        session.headers.update(headers)

        while True:

            archivo_pagina = CARPETA / f"pagina_{pagina:04d}.json"

            if archivo_pagina.exists():

                print(f"Recuperando página {pagina} guardada...")

                with archivo_pagina.open(
                    encoding="utf-8"
                ) as archivo:

                    resultado = json.load(archivo)

            else:

                print(f"Consultando página {pagina}...")

                parametros = {
                    "esUsuarioFinanciero": "true",
                    "limit": LIMITE,
                    "page": pagina,
                    "order": "-createdAt"
                }

                respuesta = session.get(
                    URL,
                    params=parametros,
                    timeout=(15, 180)
                )

                respuesta.raise_for_status()

                resultado = respuesta.json()

                if resultado.get("finalizado") is not True:

                    raise RuntimeError(
                        resultado.get("mensaje", "Error de API")
                    )

                guardar_json(archivo_pagina, resultado)

                time.sleep(1)

            datos = resultado["datos"]
            registros = datos["rows"]

            if total_api is None:

                total_api = int(datos["count"])

            elif int(datos["count"]) != total_api:

                print("ADVERTENCIA: cambió el total de la API.")

            if not registros:

                print("No existen más registros.")

                descarga_terminada = True

                break

            nuevos = 0

            for usuario in registros:

                identificador = usuario["id"]

                if identificador in usuarios:

                    duplicados += 1

                else:

                    nuevos += 1

                usuarios[identificador] = usuario

            print(f"Total informado por API: {total_api}")
            print(f"Registros recibidos: {len(registros)}")
            print(f"Nuevos registros: {nuevos}")
            print(f"Usuarios acumulados: {len(usuarios)}")
            print("-" * 60)

            if nuevos == 0:

                print("ADVERTENCIA: página sin usuarios nuevos.")
                break

            pagina += 1

except (Exception, KeyboardInterrupt) as error:

    print(f"Descarga interrumpida: {error}")
    print("Se conservarán los registros recuperados.")


total_descargado = len(usuarios)

faltantes = (
    max(0, total_api - total_descargado)
    if total_api is not None
    else None
)

descarga_completa = (
    descarga_terminada
    and total_api == total_descargado
)

roles = Counter()

for usuario in usuarios.values():

    nombres_roles = {
        rol.get("nombre", "SIN ROL")
        for rol in usuario.get("roles", [])
    }

    for nombre in nombres_roles:

        roles[nombre] += 1


resultado_final = {
    "mensaje": (
        "OK" if descarga_completa
        else "Descarga con diferencias o interrupciones"
    ),
    "finalizado": descarga_completa,
    "resumen": {
        "total_api": total_api,
        "total_descargado": total_descargado,
        "faltantes": faltantes,
        "duplicados": duplicados,
        "roles": dict(roles)
    },
    "datos": {
        "count": total_descargado,
        "rows": list(usuarios.values())
    }
}

if usuarios:

    guardar_json(ARCHIVO_FINAL, resultado_final)


print("\n" + "=" * 60)
print("RESUMEN DE LA DESCARGA")
print("=" * 60)

print(f"Total informado por API: {total_api}")
print(f"Total descargado: {total_descargado}")
print(f"Registros faltantes: {faltantes}")
print(f"Registros duplicados: {duplicados}")

print("\nUSUARIOS POR ROL:")

for rol, cantidad in roles.items():

    print(f"{rol}: {cantidad}")

if usuarios:

    print(f"\nArchivo generado: {ARCHIVO_FINAL}")

print("=" * 60)