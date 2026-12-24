import argparse
import sys
import json
import math
import re
import time
import requests

from collections import Counter
from datetime import datetime
from getpass import getpass
from pathlib import Path
from uuid import UUID


URL = (
    "https://sitpreco.s2plus.admin.transparencia.gob.bo"
    "/backend/api/denuncia/denuncia"
)

LIMITE = 10000

CARPETA = Path.home() / "sitpreco_admin_restringido"

ARCHIVO = CARPETA / "denuncias_admin_completa.json"


# ==========================================
# CAMPOS AUTORIZADOS PARA ANALISIS ESTADISTICO
# ==========================================

CAMPOS = (

    "id",
    "codigo",
    "createdAt",
    "updatedAt",
    "fechaRegistro",
    "fechaRecepcion",
    "fechaHechoCorrupcion",
    "idDepartamentoRegistro",
    "idDepartamentoHechoCorrupcion",
    "idMunicipioHechoCorrupcion",
    "idFormaRecepcion",
    "idFormaPresentacion",
    "idEntidadActualAsignada",
    "idAreaActualAsignada",
    "idEntidadRegistradora",
    "idEntidadPosibleHecho",
    "idAreaRegistradora",
    "denuncianteAnonimo",
    "cancelado",
    "idEstado",
    "idEstadoAdmision",
    "idEstadoInvestigacion",

    # FECHAS DE CONTROL
    "deletedAt",

    # RELACIONES
    "idDenunciaOrginadora",
    "idUsuarioActualAsignado",

    # INFORMACION DE LA DENUNCIA
    "denominacion",
    "hechoDenunciado",
    "justificacionSiiarbe",
    "hechoGeneradorSiiarbe",
    "codigoDenunciaLinea",

    # USUARIOS DE CONTROL
    "userCreated",
    "userUpdated",
    "userDeleted",

    # ESTADOS ORIGINALES
    "estado",
    "estadoAdmision",
    "estadoInvestigacion",

    # REGISTROS RELACIONADOS
    "participantes",
    "actos",
    "presuntosHechos",

)


# ==========================================
# NORMALIZAR ESTADOS
# ==========================================

def obtener_nombre(valor):

    if isinstance(valor, dict):

        nombre = valor.get("nombre")

        if isinstance(nombre, str):

            return nombre.strip()

    return None


# ==========================================
# DIAGNOSTICO DE FECHAS
# ==========================================

def obtener_anio(valor):

    if not isinstance(valor, str):

        return None

    valor = valor.strip()

    formatos = [

        "%Y-%m-%d",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%Y/%m/%d",

    ]

    for formato in formatos:

        try:

            return datetime.strptime(
                valor[:10],
                formato
            ).year

        except ValueError:

            continue

    return None


# ==========================================
# PROCESO DE DESCARGA
# ==========================================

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

        print("Debe ingresar un token.")

        return 1

    registros = []

    identificadores = set()

    codigos = Counter()

    gestiones = Counter()

    formatos_fecha = Counter()

    campos_actos = set()

    campos_presuntos_hechos = set()

    total_api = None

    pagina = 1

    try:

        with requests.Session() as session:

            session.headers.update({

                "Authorization": f"Bearer {token}",

                "Accept": "application/json",

            })

            while True:

                print("=" * 60)

                print(
                    f"Consultando pagina {pagina}"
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

                if respuesta.status_code in (401, 403):

                    raise RuntimeError(
                        "Token vencido o no autorizado."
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

                cantidad_api = int(datos["count"])

                filas = datos["rows"]

                if not isinstance(filas, list):

                    raise RuntimeError(
                        "Formato incorrecto de registros."
                    )

                if total_api is None:

                    total_api = cantidad_api

                    if total_api <= 0:

                        raise RuntimeError(
                            "Total de registros inesperado."
                        )

                    total_paginas = math.ceil(
                        total_api / LIMITE
                    )

                    if total_paginas > 100:

                        raise RuntimeError(
                            "Cantidad de paginas inesperada."
                        )

                    print("Total API:", total_api)

                    print("Total paginas:", total_paginas)

                elif cantidad_api != total_api:

                    raise RuntimeError(
                        "El contador cambio durante la descarga."
                    )

                esperados = min(

                    LIMITE,

                    total_api - len(registros)

                )

                if len(filas) != esperados:

                    raise RuntimeError(
                        f"Pagina {pagina}: "
                        f"esperados {esperados}, "
                        f"recibidos {len(filas)}."
                    )

                # ==========================
                # PROCESAR REGISTROS
                # ==========================

                for fila in filas:

                    if not isinstance(fila, dict):

                        raise RuntimeError(
                            "Registro incorrecto."
                        )

                    identificador = str(
                        UUID(str(fila["id"]))
                    )

                    if identificador in identificadores:

                        raise RuntimeError(
                            "Se encontraron identificadores duplicados."
                        )

                    identificadores.add(
                        identificador
                    )

                    registro = {

                        campo: fila.get(campo)

                        for campo in CAMPOS

                    }

                    registro["id"] = identificador

                    registro["estado_nombre"] = obtener_nombre(

                        fila.get("estado")

                    )

                    registro["estado_admision"] = obtener_nombre(

                        fila.get("estadoAdmision")

                    )

                    registro["estado_investigacion"] = obtener_nombre(

                        fila.get("estadoInvestigacion")

                    )

                    # ======================
                    # ACTOS Y PRESUNTOS HECHOS
                    # ======================

                    actos = fila.get("actos") or []

                    presuntos = fila.get(
                        "presuntosHechos"
                    ) or []

                    if not isinstance(actos, list):

                        raise RuntimeError(
                            "Formato incorrecto de actos."
                        )

                    if not isinstance(presuntos, list):

                        raise RuntimeError(
                            "Formato incorrecto de presuntos hechos."
                        )

                    registro["cantidad_actos"] = len(actos)

                    registro["cantidad_presuntos_hechos"] = len(
                        presuntos
                    )

                    for acto in actos:

                        if isinstance(acto, dict):

                            campos_actos.update(
                                acto.keys()
                            )

                    for hecho in presuntos:

                        if isinstance(hecho, dict):

                            campos_presuntos_hechos.update(
                                hecho.keys()
                            )

                    # ======================
                    # GESTION DE REGISTRO
                    # ======================

                    fecha = fila.get("fechaRegistro")

                    anio = obtener_anio(fecha)

                    registro["gestion"] = anio

                    gestiones[anio] += 1

                    if isinstance(fecha, str):

                        formato = re.sub(
                            r"\d",
                            "9",
                            fecha
                        )

                        formatos_fecha[formato] += 1

                    codigo = fila.get("codigo")

                    if isinstance(codigo, str) and codigo.strip():

                        codigos[codigo.strip()] += 1

                    registros.append(registro)

                print(
                    "Registros recibidos:",
                    len(filas)
                )

                print(
                    "Total acumulado:",
                    len(registros)
                )

                if pagina >= total_paginas:

                    break

                pagina += 1

                time.sleep(1)

        # ==================================
        # VALIDACION FINAL
        # ==================================

        if len(registros) != total_api:

            raise RuntimeError(
                "Descarga incompleta."
            )

        repetidos = sum(

            1

            for cantidad in codigos.values()

            if cantidad > 1

        )

        # ==================================
        # GUARDAR ARCHIVO
        # ==================================

        CARPETA.mkdir(
            parents=True,
            exist_ok=True
        )

        contenido_final = {

            "finalizado": True,

            "resumen": {

                "fecha_descarga": datetime.now()
                .astimezone()
                .isoformat(),

                "total_api": total_api,

                "total_descargado": len(registros),

                "identificadores_unicos": len(
                    identificadores
                ),

                "codigos_unicos": len(codigos),

                "codigos_repetidos": repetidos,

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

                contenido_final,

                archivo,

                ensure_ascii=False,

                indent=2

            )

        temporal.replace(ARCHIVO)

        # ==================================
        # RESUMEN
        # ==================================

        print("=" * 60)

        print("DESCARGA FINALIZADA CORRECTAMENTE")

        print("=" * 60)

        print("Total API:", total_api)

        print("Total descargado:", len(registros))

        print(
            "UUID unicos:",
            len(identificadores)
        )

        print(
            "Codigos unicos:",
            len(codigos)
        )

        print(
            "Codigos repetidos:",
            repetidos
        )

        print("=" * 60)

        print("DENUNCIAS POR GESTION")

        print(dict(gestiones))

        print("=" * 60)

        print("FORMATOS DE FECHA DE REGISTRO")

        print(dict(formatos_fecha))

        print("=" * 60)

        print("CAMPOS DE ACTOS")

        print(sorted(campos_actos))

        print("=" * 60)

        print("CAMPOS DE PRESUNTOS HECHOS")

        print(sorted(campos_presuntos_hechos))

        print("=" * 60)

        print("Archivo generado:", ARCHIVO)

        return 0

    except RuntimeError as error:

        print("DESCARGA CANCELADA:", error)

        return 1

    except Exception as error:

        print("ERROR:", type(error).__name__)

        return 1

    finally:

        token = None


if __name__ == "__main__":

    raise SystemExit(main())