import argparse
import sys
import json
import requests
import math

from pathlib import Path
from datetime import datetime
from getpass import getpass
from uuid import UUID


URL = (
    "https://sitpreco.s2plus.admin.transparencia.gob.bo"
    "/backend/api/system/entidades"
)

LIMITE = 10000

CARPETA = Path("descarga_catalogos_admin")

ARCHIVO = CARPETA / "entidades_admin.json"


CAMPOS = (

    "id",
    "idDepartamento",
    "codigo",
    "nombre",
    "sigla",
    "estado",
    "idEntidad",
    "idTipo",
    "tipoEntidad",
    "idEntidadS2Plus",
    "idTipoEntidadFinanciera",
    "subTipo",
    "nivelOrganizacion",
    "formularioIncompatibilidad",

)


def main():

    global CARPETA, ARCHIVO

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--token-stdin",
        action="store_true"
    )

    parser.add_argument(
        "--archivo",
        type=Path,
        default=None
    )

    argumentos = parser.parse_args()

    if argumentos.archivo is not None:

        ARCHIVO = argumentos.archivo.resolve()

        CARPETA = ARCHIVO.parent


    if argumentos.token_stdin:

        token = sys.stdin.readline(16385).strip()

    else:

        token = getpass(
            "Ingrese el Bearer Token: "
        ).strip()

    if len(token) > 16384:

        print("Longitud de token incorrecta.")

        return 1


    if token.lower().startswith("bearer "):

        token = token[7:].strip()

    if not token:

        print("Token no proporcionado.")

        return 1

    entidades = []

    departamentos = {}

    identificadores = set()

    total_api = None

    pagina = 1

    try:

        with requests.Session() as session:

            session.headers.update({

                "Authorization": f"Bearer {token}",

                "Accept": "application/json",

            })

            while True:

                print(
                    "Consultando pagina:",
                    pagina
                )

                respuesta = session.get(

                    URL,

                    params={

                        "limit": LIMITE,

                        "page": pagina,

                        "order": "-createdAt",

                    },

                    timeout=(15, 180),

                    allow_redirects=False

                )

                if respuesta.status_code != 200:

                    raise RuntimeError(
                        f"Error HTTP {respuesta.status_code}"
                    )

                contenido = respuesta.json()

                if contenido.get("finalizado") is not True:

                    raise RuntimeError(
                        "La API no confirmo la consulta."
                    )

                datos = contenido["datos"]

                filas = datos["rows"]

                if not isinstance(filas, list):

                    raise RuntimeError(
                        "Formato de registros incorrecto."
                    )

                cantidad_api = int(
                    datos["count"]
                )

                if total_api is None:

                    total_api = cantidad_api

                    if total_api <= 0:

                        raise RuntimeError(
                            "Total de entidades inesperado."
                        )

                    total_paginas = math.ceil(
                        total_api / LIMITE
                    )

                    if total_paginas > 100:

                        raise RuntimeError(
                            "Cantidad de paginas inesperada."
                        )

                    print(
                        "Total API:",
                        total_api
                    )

                elif total_api != cantidad_api:

                    raise RuntimeError(
                        "El total informado cambio."
                    )

                esperados = min(

                    LIMITE,

                    total_api - len(entidades)

                )

                if len(filas) != esperados:

                    raise RuntimeError(
                        f"Pagina incompleta: "
                        f"{len(filas)} de {esperados}."
                    )

                for fila in filas:

                    identificador = str(
                        UUID(str(fila["id"]))
                    )

                    if identificador in identificadores:

                        raise RuntimeError(
                            "UUID de entidad duplicado."
                        )

                    identificadores.add(
                        identificador
                    )

                    entidad = {

                        campo: fila.get(campo)

                        for campo in CAMPOS

                    }

                    entidad["id"] = identificador

                    # ======================
                    # CATALOGO DE DEPARTAMENTOS
                    # ======================

                    departamento = fila.get(
                        "departamento"
                    )

                    if isinstance(departamento, dict):

                        departamento_id = str(
                            UUID(str(departamento["id"]))
                        )

                        nombre = departamento.get(
                            "nombre"
                        )

                        if not isinstance(nombre, str) or not nombre.strip():

                            raise RuntimeError(
                                "Nombre departamental incorrecto."
                            )

                        nombre = nombre.strip()

                        if entidad["idDepartamento"] is not None:

                            id_declarado = str(
                                UUID(str(entidad["idDepartamento"]))
                            )

                            if id_declarado != departamento_id:

                                raise RuntimeError(
                                    "Identificadores departamentales inconsistentes."
                                )

                        if (

                            departamento_id in departamentos

                            and departamentos[departamento_id] != nombre

                        ):

                            raise RuntimeError(
                                "Nombres departamentales inconsistentes."
                            )

                        departamentos[departamento_id] = nombre

                        entidad["idDepartamento"] = departamento_id

                        entidad["nombre_departamento"] = nombre

                    else:

                        entidad["nombre_departamento"] = None

                    entidades.append(entidad)

                print(
                    "Registros recibidos:",
                    len(filas)
                )

                print(
                    "Total acumulado:",
                    len(entidades)
                )

                if pagina >= total_paginas:

                    break

                pagina += 1

        if len(entidades) != total_api:

            raise RuntimeError(
                "Descarga incompleta."
            )

        catalogo_departamentos = [

            {

                "id": identificador,

                "nombre": nombre,

            }

            for identificador, nombre
            in departamentos.items()

        ]

        resultado = {

            "finalizado": True,

            "fecha_descarga": datetime.now()
            .astimezone()
            .isoformat(),

            "total_api": total_api,

            "entidades": entidades,

            "departamentos": catalogo_departamentos,

        }

        CARPETA.mkdir(
            parents=True,
            exist_ok=True
        )

        temporal = ARCHIVO.with_suffix(".tmp")

        with temporal.open(
            "w",
            encoding="utf-8"
        ) as archivo:

            json.dump(

                resultado,

                archivo,

                ensure_ascii=False,

                indent=2

            )

        temporal.replace(ARCHIVO)

        print("=" * 60)

        print("DESCARGA FINALIZADA CORRECTAMENTE")

        print("=" * 60)

        print(
            "Entidades descargadas:",
            len(entidades)
        )

        print(
            "Entidades unicas:",
            len(identificadores)
        )

        print(
            "Departamentos identificados:",
            len(departamentos)
        )

        print("=" * 60)

        for nombre in sorted(
            departamentos.values()
        ):

            print(nombre)

        print("=" * 60)

        print(
            "Archivo generado:",
            ARCHIVO
        )

        return 0

    except RuntimeError as error:

        print("DESCARGA CANCELADA:", error)

        return 1

    except Exception as error:

        print(
            "ERROR:",
            type(error).__name__
        )

        return 1

    finally:

        token = None


if __name__ == "__main__":

    raise SystemExit(main())