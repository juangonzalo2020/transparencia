
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from django.conf import settings


# ==========================================
# CONFIGURACION
# ==========================================

ARCHIVO_LOG = (
    Path(settings.BASE_DIR)
    / "logs"
    / "sincronizacion_sitpreco.log"
)


CAMPOS = {

    "Publicos informados por API": "publicos_api",

    "Publicos descargados": "publicos_descargados",

    "Publicos faltantes": "publicos_faltantes",

    "Financieros informados por API": "financieros_api",

    "Financieros descargados": "financieros_descargados",

    "Financieros faltantes": "financieros_faltantes",

}


# ==========================================
# CONSULTAR ULTIMA ACTUALIZACION EXITOSA
# ==========================================

@lru_cache(maxsize=2)
def leer_ultima_actualizacion(
    fecha_modificacion,
    tamano_archivo
):

    ultima_actualizacion = None

    resumen = {}

    try:

        with ARCHIVO_LOG.open(
            encoding="utf-8",
            errors="replace"
        ) as archivo:

            for linea in archivo:

                partes = linea.strip().split(
                    " | ",
                    2
                )

                if len(partes) != 3:

                    continue

                fecha_log, nivel, mensaje = partes

                # ==========================
                # NUEVA SINCRONIZACION
                # ==========================

                if mensaje == (
                    "INICIO DE SINCRONIZACION SITPRECO"
                ):

                    resumen = {}

                    continue

                if mensaje == (
                    "RESUMEN DE SINCRONIZACION"
                ):

                    resumen = {}

                    continue

                # ==========================
                # OBTENER CANTIDADES
                # ==========================

                etiqueta, separador, valor = (
                    mensaje.partition(":")
                )

                if separador and etiqueta in CAMPOS:

                    try:

                        resumen[CAMPOS[etiqueta]] = int(
                            valor.strip()
                        )

                    except ValueError:

                        resumen = {}

                # ==========================
                # CONFIRMAR IMPORTACION
                # ==========================

                importacion_finalizada = mensaje in (

                    "BASE DE DATOS ACTUALIZADA CORRECTAMENTE.",

                    "BASE DE DATOS ACTUALIZADA CON DESCARGA PARCIAL AUTORIZADA.",

                )

                if not importacion_finalizada:

                    continue

                if not all(
                    campo in resumen
                    for campo in CAMPOS.values()
                ):

                    continue

                # ==========================
                # VALIDAR TOTALES
                # ==========================

                datos_correctos = all(

                    resumen[
                        f"{tipo}_descargados"
                    ] > 0

                    and resumen[
                        f"{tipo}_faltantes"
                    ] >= 0

                    and resumen[
                        f"{tipo}_api"
                    ] == (

                        resumen[
                            f"{tipo}_descargados"
                        ]

                        + resumen[
                            f"{tipo}_faltantes"
                        ]

                    )

                    for tipo in (
                        "publicos",
                        "financieros"
                    )

                )

                if not datos_correctos:

                    continue

                # ==========================
                # FECHA DE SINCRONIZACION
                # ==========================

                try:

                    fecha = datetime.strptime(
                        fecha_log,
                        "%Y-%m-%d %H:%M:%S,%f"
                    )

                except ValueError:

                    continue

                ultima_actualizacion = {

                    "fecha": fecha.strftime(
                        "%d/%m/%Y %H:%M:%S"
                    ),

                    "publicos": {

                        "total_api": resumen[
                            "publicos_api"
                        ],

                        "descargados": resumen[
                            "publicos_descargados"
                        ],

                        "faltantes": resumen[
                            "publicos_faltantes"
                        ],

                    },

                    "financieros": {

                        "total_api": resumen[
                            "financieros_api"
                        ],

                        "descargados": resumen[
                            "financieros_descargados"
                        ],

                        "faltantes": resumen[
                            "financieros_faltantes"
                        ],

                    },

                }

    except OSError:

        return None

    return ultima_actualizacion


# ==========================================
# OBTENER ESTADO POR TIPO DE FUNCIONARIO
# ==========================================

def obtener_estado_sincronizacion(tipo):

    if tipo not in (
        "publicos",
        "financieros"
    ):

        return None

    try:

        informacion = ARCHIVO_LOG.stat()

    except OSError:

        return None

    actualizacion = leer_ultima_actualizacion(

        informacion.st_mtime_ns,

        informacion.st_size

    )

    if not actualizacion:

        return None

    datos = actualizacion[tipo]

    completa = (
        datos["faltantes"] == 0
    )

    return {

        "fecha": actualizacion["fecha"],

        "total_api": datos["total_api"],

        "descargados": datos["descargados"],

        "faltantes": datos["faltantes"],

        "completa": completa,

        "estado": (
            "Completa"
            if completa
            else "Parcial"
        ),

    }
