import argparse
import sys
import json
import math
import time
import requests

from collections import Counter
from datetime import datetime
from getpass import getpass
from pathlib import Path


# ==========================================
# CONFIGURACION
# ==========================================

URL = (
    "https://sitpreco.s2plus.transparencia.gob.bo"
    "/backend/api/system/reporte/denuncias"
)

LIMITE = 10000

CARPETA = Path("descarga_denuncias")

ARCHIVO = CARPETA / "denuncias_sitpreco.json"


# ==========================================
# CAMPOS PARA LOS DASHBOARDS
# ==========================================

CAMPOS = (

    "fecha_registro",
    "codigo",
    "fecha_derivacion",
    "nombre_area",
    "fecha_recepcion",
    "recepcion",
    "presentacion",
    "entidad_posible_hecho",
    "departamento",
    "municipio",
    "posible_acto_corrupcion",
    "competencia",
    "estado_admision",
    "entidad_registradora",
    "unidad",
    "tipo_proceso",
    "estado_flujo",
    "estado",

)


# ==========================================
# PROCESO PRINCIPAL
# ==========================================

def main():

    parser = argparse.ArgumentParser(
        description="Descarga de denuncias SITPRECO"
    )

    parser.add_argument(
        "--token-stdin",
        action="store_true",
        help="Recibir el token mediante entrada estandar"
    )

    argumentos = parser.parse_args()

    if argumentos.token_stdin:

        token = sys.stdin.readline(16385).strip()

    else:

        token = getpass(
            "Ingrese el Bearer Token de SITPRECO: "
        ).strip()

    if len(token) > 16384:

        print("Longitud de token incorrecta.")

        return 1

    if token.lower().startswith("bearer "):

        token = token[7:].strip()

    if not token:

        print("Debe ingresar un token vigente.")

        return 1

    registros = []

    total_api = None

    total_paginas = None

    limite_efectivo = None

    pagina = 1

    print("=" * 60)
    print("DESCARGA DE DENUNCIAS SITPRECO")
    print("=" * 60)

    try:

        with requests.Session() as session:

            session.headers.update({

                "Authorization": f"Bearer {token}",

                "Accept": "application/json",

            })

            while True:

                print(
                    f"Consultando pagina {pagina}..."
                )

                respuesta = session.get(

                    URL,

                    params={

                        "limit": LIMITE,

                        "page": pagina,

                    },

                    timeout=(15, 180),

                    allow_redirects=False

                )

                if respuesta.status_code in (401, 403):

                    raise RuntimeError(
                        "Token vencido o acceso no autorizado."
                    )

                if respuesta.status_code != 200:

                    raise RuntimeError(
                        f"Error HTTP {respuesta.status_code}"
                    )

                resultado = respuesta.json()

                if resultado.get("finalizado") is not True:

                    raise RuntimeError(
                        "SITPRECO no confirmo la consulta."
                    )

                datos = resultado["datos"]

                filas = datos["rows"]

                if not isinstance(filas, list):

                    raise RuntimeError(
                        "Formato incorrecto de registros."
                    )

                cantidad_api = int(datos["count"])

                cantidad_pagina = int(
                    datos["numItemsPerPage"]
                )

                pagina_recibida = int(
                    datos["currentPageNumber"]
                )

                if pagina_recibida != pagina:

                    raise RuntimeError(
                        "La API devolvio una pagina incorrecta."
                    )

                if cantidad_api != int(datos["totalCount"]):

                    raise RuntimeError(
                        "Los contadores de la API no coinciden."
                    )

                if total_api is None:

                    total_api = cantidad_api

                    limite_efectivo = cantidad_pagina

                    if (
                        total_api <= 0
                        or limite_efectivo <= 0
                        or limite_efectivo > LIMITE
                    ):

                        raise RuntimeError(
                            "Valores inesperados de paginacion."
                        )

                    total_paginas = math.ceil(
                        total_api / limite_efectivo
                    )

                    print(
                        "Total informado:",
                        total_api
                    )

                    print(
                        "Limite efectivo:",
                        limite_efectivo
                    )

                    print(
                        "Total de paginas:",
                        total_paginas
                    )

                if cantidad_api != total_api:

                    raise RuntimeError(
                        "El total cambio durante la descarga."
                    )

                if cantidad_pagina != limite_efectivo:

                    raise RuntimeError(
                        "El limite efectivo cambio."
                    )

                esperados = min(

                    limite_efectivo,

                    total_api - len(registros)

                )

                if len(filas) != esperados:

                    raise RuntimeError(
                        "Cantidad inesperada de registros "
                        "en la pagina consultada."
                    )

                # ==============================
                # SELECCIONAR CAMPOS
                # ==============================

                for fila in filas:

                    if not isinstance(fila, dict):

                        raise RuntimeError(
                            "Registro con formato incorrecto."
                        )

                    codigo = fila.get("codigo")

                    if (
                        not isinstance(codigo, str)
                        or not codigo.strip()
                    ):

                        raise RuntimeError(
                            "Se encontro una denuncia sin codigo."
                        )

                    registro = {

                        campo: fila.get(campo)

                        for campo in CAMPOS

                    }

                    registros.append(registro)

                print(
                    "Registros recibidos:",
                    len(filas)
                )

                print(
                    "Total acumulado:",
                    len(registros)
                )

                print("-" * 60)

                if pagina >= total_paginas:

                    break

                pagina += 1

                time.sleep(1)

        # ==================================
        # VALIDAR TOTAL
        # ==================================

        if len(registros) != total_api:

            raise RuntimeError(
                "La descarga esta incompleta."
            )

        # ==================================
        # ANALIZAR CODIGOS
        # ==================================

        codigos = Counter(

            registro["codigo"].strip()

            for registro in registros

        )

        codigos_repetidos = sum(

            1

            for cantidad in codigos.values()

            if cantidad > 1

        )

        filas_distintas = len({

            json.dumps(
                registro,
                sort_keys=True,
                ensure_ascii=False
            )

            for registro in registros

        })

        # ==================================
        # GENERAR ARCHIVO JSON
        # ==================================

        CARPETA.mkdir(
            parents=True,
            exist_ok=True
        )

        resultado_final = {

            "mensaje": "OK",

            "finalizado": True,

            "resumen": {

                "fecha_descarga": datetime.now()
                .astimezone()
                .isoformat(),

                "total_api": total_api,

                "total_descargado": len(registros),

                "codigos_unicos": len(codigos),

                "codigos_repetidos": codigos_repetidos,

                "filas_repetidas": (
                    len(registros) - filas_distintas
                ),

            },

            "datos": {

                "count": len(registros),

                "rows": registros,

            },

        }

        temporal = ARCHIVO.with_suffix(".tmp")

        with temporal.open(
            "w",
            encoding="utf-8"
        ) as archivo:

            json.dump(

                resultado_final,

                archivo,

                ensure_ascii=False,

                indent=2

            )

        temporal.replace(ARCHIVO)

        # ==================================
        # RESUMEN FINAL
        # ==================================

        print("=" * 60)
        print("DESCARGA FINALIZADA CORRECTAMENTE")
        print("=" * 60)

        print("Total informado por API:", total_api)

        print("Total descargado:", len(registros))

        print("Codigos unicos:", len(codigos))

        print("Codigos repetidos:", codigos_repetidos)

        print(
            "Filas repetidas en campos seleccionados:",
            len(registros) - filas_distintas
        )

        print("Archivo generado:", ARCHIVO)

        print("=" * 60)

        return 0

    except RuntimeError as error:

        print("DESCARGA CANCELADA:", error)

        return 1

    except Exception as error:

        print(
            "ERROR DE DESCARGA:",
            type(error).__name__
        )

        return 1

    finally:

        token = None


if __name__ == "__main__":

    raise SystemExit(main())