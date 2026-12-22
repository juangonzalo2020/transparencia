
import argparse
import json
import logging
import os
import runpy
import sys
import tempfile
import time

from getpass import getpass
from pathlib import Path
from uuid import UUID

import requests


# ==========================================
# CONFIGURACION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent

URL = (
    "https://sitpreco.s2plus.transparencia.gob.bo"
    "/backend/api/system/usuarios"
)

MAXIMO_PAGINAS = 1000

DESFASE_MAXIMO_CONTADOR_PUBLICOS = 1

TIEMPO_ESPERA = 1

LOGS = BASE_DIR / "logs"

LOGS.mkdir(exist_ok=True)

ARCHIVO_LOG = LOGS / "sincronizacion_sitpreco.log"


# ==========================================
# REGISTRO DE EJECUCION
# ==========================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.FileHandler(
            ARCHIVO_LOG,
            encoding="utf-8"
        ),
        logging.StreamHandler(),
    ],
)

logger = logging.getLogger(
    "sincronizacion_sitpreco"
)


# ==========================================
# EXCEPCION CONTROLADA
# ==========================================

class ErrorSincronizacion(Exception):
    pass


# ==========================================
# DESCARGAR USUARIOS
# ==========================================

def descargar_usuarios(
    session,
    financiero,
    carpeta,
    permitir_diferencia=False
):

    tipo = (
        "FINANCIEROS"
        if financiero
        else "PUBLICOS"
    )

    limite = (
        200
        if financiero
        else 10000
    )

    logger.info(
        "Iniciando descarga de funcionarios %s",
        tipo
    )

    usuarios = {}

    total_api = None

    descarga_terminada = False

    for pagina in range(
        1,
        MAXIMO_PAGINAS + 1
    ):

        parametros = {

            "esUsuarioFinanciero": (
                "true"
                if financiero
                else "false"
            ),

            "limit": limite,

            "page": pagina,

            "order": "-createdAt",

        }

        logger.info(
            "%s | Consultando pagina %s",
            tipo,
            pagina
        )

        respuesta = session.get(
            URL,
            params=parametros,
            timeout=(15, 180),
            allow_redirects=False,
        )

        # ==================================
        # VALIDAR RESPUESTA HTTP
        # ==================================

        if respuesta.status_code in (401, 403):

            raise ErrorSincronizacion(
                "Token vencido o acceso no autorizado."
            )

        if respuesta.status_code != 200:

            raise ErrorSincronizacion(
                f"Error HTTP {respuesta.status_code} en SITPRECO."
            )

        resultado = respuesta.json()

        if not isinstance(resultado, dict):

            raise ErrorSincronizacion(
                "Formato de respuesta incorrecto."
            )

        if resultado.get("finalizado") is not True:

            raise ErrorSincronizacion(
                "SITPRECO no confirmo la consulta."
            )

        datos = resultado.get("datos")

        if not isinstance(datos, dict):

            raise ErrorSincronizacion(
                "Formato de datos incorrecto."
            )

        registros = datos.get("rows")

        if not isinstance(registros, list):

            raise ErrorSincronizacion(
                "Formato incorrecto de registros."
            )

        cantidad_api = int(datos["count"])

        if cantidad_api <= 0:

            raise ErrorSincronizacion(
                "La API devolvio un total inesperado."
            )

        # ==================================
        # VERIFICAR TOTAL DE REGISTROS
        # ==================================

        if total_api is None:

            total_api = cantidad_api

        elif cantidad_api != total_api:

            raise ErrorSincronizacion(
                "El total de la API cambio durante la descarga."
            )

        # ==================================
        # VERIFICAR ULTIMA PAGINA
        # ==================================

        if not registros:

            descarga_terminada = True

            break

        # ==================================
        # VALIDAR REGISTROS
        # ==================================

        for usuario in registros:

            identificador = str(
                UUID(str(usuario["id"]))
            )

            if identificador in usuarios:

                raise ErrorSincronizacion(
                    f"Se encontraron UUID duplicados en {tipo}."
                )

            if usuario.get(
                "esUsuarioFinanciero"
            ) is not financiero:

                raise ErrorSincronizacion(
                    "Tipo de usuario incompatible con la consulta."
                )

            if not isinstance(
                usuario.get("roles"),
                list
            ):

                raise ErrorSincronizacion(
                    "Formato de roles incorrecto."
                )

            usuarios[identificador] = usuario

        logger.info(
            "%s | Descargados: %s de %s",
            tipo,
            len(usuarios),
            total_api,
        )

        if len(usuarios) > total_api:

            raise ErrorSincronizacion(
                "Existen mas registros que el total informado."
            )

        time.sleep(TIEMPO_ESPERA)

    # ======================================
    # VALIDAR FINALIZACION
    # ======================================

    if not descarga_terminada:

        raise ErrorSincronizacion(
            f"No se pudo finalizar la descarga de {tipo}."
        )

    if not usuarios:

        raise ErrorSincronizacion(
            f"No se recibieron usuarios de {tipo}."
        )

    # ======================================
    # VALIDAR REGISTROS FALTANTES
    # ======================================

    faltantes = total_api - len(usuarios)

    descarga_completa = faltantes == 0

    if faltantes != 0:

        diferencia_autorizada = False

        if not financiero:

            filas_left_join = 0

            for usuario in usuarios.values():

                identificadores_roles = set()

                for rol in usuario["roles"]:

                    try:

                        id_rol = str(
                            UUID(str(rol["id"]))
                        )

                    except (
                        KeyError,
                        ValueError,
                        TypeError
                    ):

                        raise ErrorSincronizacion(
                            "Identificador de rol incorrecto."
                        ) from None

                    if id_rol in identificadores_roles:

                        raise ErrorSincronizacion(
                            "Se encontraron relaciones de roles duplicadas."
                        )

                    identificadores_roles.add(
                        id_rol
                    )

                filas_left_join += max(
                    1,
                    len(identificadores_roles)
                )

            exceso_por_roles = (
                filas_left_join - len(usuarios)
            )

            desfase_contador = (
                total_api - filas_left_join
            )

            logger.info(
                "VALIDACION DINAMICA DEL CONTADOR PUBLICOS"
            )

            logger.info(
                "Usuarios unicos: %s",
                len(usuarios)
            )

            logger.info(
                "Total simulando LEFT JOIN: %s",
                filas_left_join
            )

            logger.info(
                "Filas adicionales por roles: %s",
                exceso_por_roles
            )

            logger.info(
                "Diferencia residual del contador: %s",
                desfase_contador
            )

            diferencia_autorizada = (

                permitir_diferencia

                and exceso_por_roles > 0

                and 0 <= desfase_contador
                <= DESFASE_MAXIMO_CONTADOR_PUBLICOS

            )

        if not diferencia_autorizada:

            raise ErrorSincronizacion(
                f"Descarga incompleta de {tipo}: "
                f"{len(usuarios)} de {total_api} registros. "
                f"Faltantes: {faltantes}"
            )

        logger.warning(
            "DESCARGA PARCIAL AUTORIZADA: %s | "
            "Registros recibidos: %s | Faltantes: %s",
            tipo,
            len(usuarios),
            faltantes,
        )

    # ======================================
    # DEFINIR ARCHIVO TEMPORAL
    # ======================================

    if financiero:

        directorio = (
            carpeta / "descarga_financieros"
        )

        nombre_archivo = (
            "usuarios_financieros.json"
        )

    else:

        directorio = (
            carpeta / "descarga_sitpreco"
        )

        nombre_archivo = (
            "usuarios_sitpreco.json"
        )

    directorio.mkdir(
        parents=True,
        exist_ok=True
    )

    archivo_final = (
        directorio / nombre_archivo
    )

    # ======================================
    # CONSTRUIR ARCHIVO JSON
    # ======================================

    resultado_final = {

        "mensaje": (
            "OK"
            if descarga_completa
            else "Descarga parcial autorizada"
        ),

        "finalizado": descarga_completa,

        "resumen": {

            "total_api": total_api,

            "total_descargado": len(usuarios),

            "faltantes": faltantes,

            "duplicados": 0,

        },

        "datos": {

            "count": len(usuarios),

            "rows": list(
                usuarios.values()
            ),

        },

    }

    with archivo_final.open(
        "w",
        encoding="utf-8"
    ) as archivo:

        json.dump(
            resultado_final,
            archivo,
            ensure_ascii=False
        )

    logger.info(
        "%s | %s | %s registros",
        (
            "DESCARGA COMPLETA"
            if descarga_completa
            else "DESCARGA PARCIAL AUTORIZADA"
        ),
        tipo,
        len(usuarios),
    )

    return {

        "total_api": total_api,

        "descargados": len(usuarios),

        "faltantes": faltantes,

        "completa": descarga_completa,

    }


# ==========================================
# IMPORTAR A POSTGRESQL
# ==========================================


def descargar_catalogo_sincronizacion(token):

    from datetime import datetime, timezone

    from descargar_entidades_funcionarios import (
        descargar_entidades,
    )

    logger.info(
        "Iniciando descarga del catalogo "
        "de entidades y departamentos."
    )

    entidades, total_api = descargar_entidades(
        token
    )

    if (
        total_api <= 0
        or len(entidades) != total_api
    ):

        raise ErrorSincronizacion(
            "Descarga incompleta del catalogo de entidades."
        )

    fecha_descarga = datetime.now(
        timezone.utc
    )

    con_departamento = sum(

        bool(entidad.get("nombre_departamento"))

        for entidad in entidades

    )

    logger.info(
        "Entidades descargadas: %s",
        len(entidades)
    )

    logger.info(
        "Entidades con departamento: %s",
        con_departamento
    )

    logger.info(
        "Entidades sin departamento: %s",
        len(entidades) - con_departamento
    )

    return {

        "entidades": entidades,

        "total_api": total_api,

        "fecha_descarga": fecha_descarga,

    }


def actualizar_catalogo_sincronizacion(
    cursor,
    catalogo
):

    from importar_entidades_funcionarios import (
        SQL_IMPORTACION,
        convertir_uuid,
    )

    entidades = catalogo["entidades"]

    fecha_descarga = catalogo["fecha_descarga"]

    if len(entidades) != catalogo["total_api"]:

        raise ErrorSincronizacion(
            "Cantidad incorrecta de entidades."
        )

    cursor.execute("""
        SELECT pg_try_advisory_xact_lock(
            hashtext(
                'sitpreco.catalogo_entidades_funcionarios'
            )::bigint
        )
    """)

    if not cursor.fetchone()[0]:

        raise ErrorSincronizacion(
            "Existe otra actualizacion del catalogo."
        )

    cursor.execute("""
        SELECT MAX(fecha_actualizacion)
        FROM sitpreco.catalogo_entidades_funcionarios
        WHERE vigente = TRUE
    """)

    ultima_actualizacion = cursor.fetchone()[0]

    if (
        ultima_actualizacion
        and fecha_descarga < ultima_actualizacion
    ):

        raise ErrorSincronizacion(
            "El catalogo descargado es anterior "
            "a la ultima actualizacion."
        )

    filas = []

    identificadores = set()

    for entidad in entidades:

        identificador = convertir_uuid(
            entidad["id"]
        )

        if (
            identificador is None
            or identificador in identificadores
        ):

            raise ErrorSincronizacion(
                "Identificador de entidad incorrecto."
            )

        identificadores.add(
            identificador
        )

        filas.append((

            identificador,

            entidad.get("codigo"),

            entidad["nombre"],

            entidad.get("sigla"),

            entidad.get("estado"),

            entidad.get("tipo_entidad"),

            entidad.get("nivel_organizacion"),

            convertir_uuid(
                entidad.get("id_departamento")
            ),

            entidad.get("nombre_departamento"),

            convertir_uuid(
                entidad.get("id_entidad_admin")
            ),

            fecha_descarga,

        ))

    cursor.execute("""
        UPDATE sitpreco.catalogo_entidades_funcionarios
        SET vigente = FALSE
        WHERE vigente = TRUE
    """)

    cursor.executemany(

        SQL_IMPORTACION,

        filas

    )

    cursor.execute("""
        SELECT COUNT(*)
        FROM sitpreco.catalogo_entidades_funcionarios
        WHERE vigente = TRUE
    """)

    total_importado = cursor.fetchone()[0]

    if total_importado != len(filas):

        raise ErrorSincronizacion(
            "La cantidad de entidades importadas "
            "no coincide con la descarga."
        )

    return total_importado


def importar_base_datos(carpeta, catalogo):

    os.environ.setdefault(
        "DJANGO_SETTINGS_MODULE",
        "config.settings"
    )

    import django

    django.setup()

    from django.db import connection, transaction

    if connection.settings_dict["NAME"] != "dashboard_db":

        raise ErrorSincronizacion(
            "La base de datos configurada es incorrecta."
        )

    ruta_importador = (
        BASE_DIR / "importar_sitpreco.py"
    )

    if not ruta_importador.exists():

        raise ErrorSincronizacion(
            "No se encontro importar_sitpreco.py."
        )

    directorio_anterior = Path.cwd()

    try:

        # Utilizar exclusivamente los archivos
        # descargados en esta ejecucion.

        os.chdir(carpeta)

        with transaction.atomic():

            with connection.cursor() as cursor:

                total_entidades = (
                    actualizar_catalogo_sincronizacion(
                        cursor,
                        catalogo
                    )
                )

            runpy.run_path(
                str(ruta_importador),
                run_name="__main__"
            )

        logger.info(
            "Catalogo de entidades actualizado: %s registros.",
            total_entidades
        )

    finally:

        os.chdir(directorio_anterior)

        connection.close()


# ==========================================
# PROCESO PRINCIPAL
# ==========================================

def main():

    parser = argparse.ArgumentParser(
        description=(
            "Sincronizacion de funcionarios SITPRECO"
        )
    )

    # ======================================
    # PARAMETRO DE ACTUALIZACION
    # ======================================

    parser.add_argument(
        "--aplicar",
        action="store_true",
        help=(
            "Actualizar PostgreSQL despues "
            "de validar todas las descargas"
        ),
    )

    # ======================================
    # AUTORIZAR DIFERENCIA CONOCIDA
    # ======================================

    parser.add_argument(
        "--permitir-diferencia-publicos",
        action="store_true",
        help=(
            "Autoriza diferencias del contador "
            "compatibles con las relaciones de roles."
        ),
    )

    parser.add_argument(
        "--token-stdin",
        action="store_true",
        help="Recibir el token mediante entrada estandar.",
    )

    argumentos = parser.parse_args()

    inicio = time.monotonic()

    logger.info("=" * 60)

    logger.info(
        "INICIO DE SINCRONIZACION SITPRECO"
    )

    logger.info(
        "Modo: %s",
        (
            "ACTUALIZACION"
            if argumentos.aplicar
            else "SOLO VALIDACION"
        )
    )

    logger.info(
        "Permitir diferencia conocida: %s",
        (
            "SI"
            if argumentos.permitir_diferencia_publicos
            else "NO"
        )
    )

    # ======================================
    # SOLICITAR TOKEN
    # ======================================

    if argumentos.token_stdin:

        token = sys.stdin.readline(16385).strip()

    else:

        token = getpass(
            "Ingrese el Bearer Token de SITPRECO: "
        ).strip()

    if token.lower().startswith("bearer "):

        token = token[7:].strip()

    if len(token) > 16384:

        logger.error("Longitud de token incorrecta.")

        return 1

    if any(caracter.isspace() for caracter in token):

        logger.error("Formato de token incorrecto.")

        return 1

    if not token:

        logger.error(
            "No se proporciono un token."
        )

        return 1

    try:

        with tempfile.TemporaryDirectory(
            prefix="sitpreco_sync_"
        ) as temporal:

            carpeta = Path(temporal)

            with requests.Session() as session:

                session.headers.update({

                    "Authorization": f"Bearer {token}",

                    "Accept": "application/json",

                })

                # ==========================
                # ENTIDADES Y DEPARTAMENTOS
                # ==========================

                catalogo = descargar_catalogo_sincronizacion(
                    token
                )

                # ==========================
                # FUNCIONARIOS PUBLICOS
                # ==========================

                publicos = descargar_usuarios(
                    session,
                    False,
                    carpeta,
                    permitir_diferencia=(
                        argumentos.permitir_diferencia_publicos
                    )
                )

                # ==========================
                # FUNCIONARIOS FINANCIEROS
                # ==========================

                financieros = descargar_usuarios(
                    session,
                    True,
                    carpeta
                )

            # ==============================
            # RESUMEN DE DESCARGA
            # ==============================

            total_descargado = (
                publicos["descargados"]
                + financieros["descargados"]
            )

            parcial = (
                not publicos["completa"]
                or not financieros["completa"]
            )

            logger.info("=" * 60)

            logger.info(
                "RESUMEN DE SINCRONIZACION"
            )

            logger.info(
                "Publicos informados por API: %s",
                publicos["total_api"]
            )

            logger.info(
                "Publicos descargados: %s",
                publicos["descargados"]
            )

            logger.info(
                "Publicos faltantes: %s",
                publicos["faltantes"]
            )

            logger.info(
                "Financieros informados por API: %s",
                financieros["total_api"]
            )

            logger.info(
                "Financieros descargados: %s",
                financieros["descargados"]
            )

            logger.info(
                "Financieros faltantes: %s",
                financieros["faltantes"]
            )

            logger.info(
                "TOTAL DESCARGADO: %s",
                total_descargado
            )

            # ==============================
            # ACTUALIZAR BASE DE DATOS
            # ==============================

            if argumentos.aplicar:

                logger.info(
                    "Iniciando actualizacion de PostgreSQL."
                )

                importar_base_datos(
                    carpeta,
                    catalogo
                )

                if parcial:

                    logger.warning(
                        "BASE DE DATOS ACTUALIZADA "
                        "CON DESCARGA PARCIAL AUTORIZADA."
                    )

                else:

                    logger.info(
                        "BASE DE DATOS ACTUALIZADA CORRECTAMENTE."
                    )

            else:

                logger.info(
                    "MODO VALIDACION: "
                    "No se modifico PostgreSQL."
                )

        # ==================================
        # TIEMPO DE EJECUCION
        # ==================================

        duracion = time.monotonic() - inicio

        logger.info(
            "Duracion: %.2f minutos",
            duracion / 60
        )

        if parcial:

            logger.warning(
                "PROCESO FINALIZADO CON DIFERENCIA AUTORIZADA."
            )

        else:

            logger.info(
                "PROCESO FINALIZADO CORRECTAMENTE."
            )

        logger.info("=" * 60)

        return 0

    except ErrorSincronizacion as error:

        logger.error(
            "SINCRONIZACION CANCELADA: %s",
            error
        )

        return 1

    except KeyboardInterrupt:

        logger.warning(
            "Proceso cancelado por el usuario."
        )

        return 1

    except Exception as error:

        logger.error(
            "ERROR DE SINCRONIZACION: %s",
            type(error).__name__
        )

        return 1

    finally:

        token = None


# ==========================================
# EJECUTAR PROGRAMA
# ==========================================

if __name__ == "__main__":

    from bloqueo_sitpreco import ejecutar_con_bloqueo

    sys.exit(
        ejecutar_con_bloqueo(main)
    )
