import requests

from getpass import getpass
from collections import Counter


URL = (
    "https://sitpreco.s2plus.transparencia.gob.bo"
    "/backend/api/system/entidades"
)


def main():

    token = getpass(
        "Ingrese el Bearer Token: "
    ).strip()

    if token.lower().startswith("bearer "):
        token = token[7:].strip()

    encabezados = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    }

    parametros = {
        "tipoEntidad": "ENTIDAD",
        "limit": 10000,
        "page": 1,
        "order": "-createdAt",
    }

    respuesta = requests.get(
        URL,
        headers=encabezados,
        params=parametros,
        timeout=180,
        allow_redirects=False,
    )

    print("=" * 60)
    print("CATALOGO DE ENTIDADES SITPRECO")
    print("=" * 60)

    print("ESTADO HTTP:", respuesta.status_code)

    if respuesta.status_code != 200:
        print("No fue posible consultar el servicio.")
        return

    datos = respuesta.json()["datos"]

    entidades = datos["rows"]

    print("TOTAL API:", datos["count"])
    print("REGISTROS RECIBIDOS:", len(entidades))

    if not entidades:
        print("No existen registros.")
        return

    print("=" * 60)
    print("CAMPOS DISPONIBLES")
    print("=" * 60)

    for campo, valor in entidades[0].items():

        print(
            campo,
            ":",
            type(valor).__name__
        )

        if (
            campo == "departamento"
            and isinstance(valor, dict)
        ):
            for subcampo, contenido in valor.items():

                print(
                    f"    departamento.{subcampo}:",
                    type(contenido).__name__
                )

    departamentos = Counter()

    sin_departamento = 0

    for entidad in entidades:

        departamento = entidad.get("departamento")

        nombre = None

        if isinstance(departamento, dict):

            nombre = departamento.get("nombre")

        if nombre:

            departamentos[nombre] += 1

        else:

            sin_departamento += 1

    print("=" * 60)
    print("ENTIDADES POR DEPARTAMENTO")
    print("=" * 60)

    for nombre, cantidad in sorted(
        departamentos.items()
    ):

        print(f"{nombre}: {cantidad}")

    print(
        "SIN NOMBRE DE DEPARTAMENTO:",
        sin_departamento
    )

    print(
        "CON ID DE DEPARTAMENTO:",
        sum(
            bool(e.get("idDepartamento"))
            for e in entidades
        )
    )

    print("=" * 60)


if __name__ == "__main__":
    main()