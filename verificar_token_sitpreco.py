import base64
import json

from getpass import getpass
from datetime import datetime, timezone


token = getpass(
    "Ingrese el Bearer Token: "
).strip()

if token.lower().startswith("bearer "):
    token = token[7:].strip()

partes = token.split(".")

if len(partes) != 3:

    print("El token no tiene formato JWT convencional.")
    print("No se puede obtener directamente su vencimiento.")
    raise SystemExit(0)

try:

    contenido = partes[1]

    contenido += "=" * (-len(contenido) % 4)

    datos = json.loads(
        base64.urlsafe_b64decode(contenido)
    )

    print("=" * 50)
    print("INFORMACION DEL TOKEN")
    print("=" * 50)

    ahora = datetime.now(timezone.utc)

    if "iat" in datos:

        emision = datetime.fromtimestamp(
            datos["iat"],
            timezone.utc
        ).astimezone()

        print(
            "Fecha de emision:",
            emision.strftime("%d/%m/%Y %H:%M:%S")
        )

    if "exp" in datos:

        vencimiento = datetime.fromtimestamp(
            datos["exp"],
            timezone.utc
        )

        restante = vencimiento - ahora

        print(
            "Fecha de vencimiento:",
            vencimiento.astimezone().strftime(
                "%d/%m/%Y %H:%M:%S"
            )
        )

        if restante.total_seconds() <= 0:

            print("ESTADO SEGUN FECHA: VENCIDO")

        else:

            print("ESTADO SEGUN FECHA: NO VENCIDO")

            print(
                "Tiempo restante:",
                str(restante).split(".")[0]
            )

        if "iat" in datos:

            duracion = (
                datos["exp"] - datos["iat"]
            )

            print(
                "Duracion original:",
                round(duracion / 3600, 2),
                "horas"
            )

    else:

        print("El token no contiene el campo exp.")

except Exception:

    print("No fue posible interpretar el token.")