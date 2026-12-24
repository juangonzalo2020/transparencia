import argparse
import json
import os
import sys

from datetime import date, datetime
from pathlib import Path
from uuid import uuid4


# ==========================================
# CONFIGURACION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent

ARCHIVO = (

    BASE_DIR

    / "descarga_denuncias"

    / "denuncias_sitpreco.json"

)


CAMPOS = (

    "codigo",
    "fecha_registro",
    "fecha_derivacion",
    "fecha_recepcion",
    "nombre_area",
    "entidad_posible_hecho",
    "entidad_registradora",
    "unidad",
    "departamento",
    "municipio",
    "recepcion",
    "presentacion",
    "posible_acto_corrupcion",
    "competencia",
    "estado_admision",
    "tipo_proceso",
    "estado_flujo",
    "estado",

)


CAMPOS_FECHA = (

    "fecha_registro",

    "fecha_derivacion",

    "fecha_recepcion",

)


class ErrorImportacion(Exception):
    pass


# ==========================================
# NORMALIZAR FECHAS
# ==========================================

def convertir_fecha(valor, campo, numero):

    if valor is None or valor == "":

        return None

    if isinstance(valor, str):

        try:

            valor = valor.strip()

            if not valor:

                return None

            fecha = date.fromisoformat(valor)

            if fecha.isoformat() == valor:

                return fecha

        except ValueError:

            pass

    raise ErrorImportacion(
        f"Fecha incorrecta en registro {numero}, "
        f"campo {campo}."
    )


# ==========================================
# NORMALIZAR TEXTO
# ==========================================

def convertir_texto(valor, campo, numero):

    if valor is None:

        return None

    if not isinstance(valor, str):

        raise ErrorImportacion(
            f"Formato incorrecto en registro {numero}, "
            f"campo {campo}."
        )

    valor = valor.strip()

    return valor or None


# ==========================================
# LEER ARCHIVO JSON
# ==========================================

def cargar_archivo(ruta=None):

    ruta = Path(ruta) if ruta is not None else ARCHIVO

    if not ruta.is_file():

        raise ErrorImportacion(
            "No se encontro el archivo de denuncias."
        )

    with ruta.open(
        encoding="utf-8-sig"
    ) as archivo:

        contenido = json.load(archivo)

    if contenido.get("finalizado") is not True:

        raise ErrorImportacion(
            "La descarga no fue finalizada correctamente."
        )

    resumen = contenido["resumen"]

    datos = contenido["datos"]

    registros = datos["rows"]

    total_api = resumen["total_api"]

    if not isinstance(registros, list):

        raise ErrorImportacion(
            "Formato de registros incorrecto."
        )

    if (

        type(total_api) is not int

        or total_api <= 0

        or len(registros) != total_api

        or datos["count"] != total_api

        or resumen["total_descargado"] != total_api

    ):

        raise ErrorImportacion(
            "Los totales del archivo no coinciden."
        )

    fecha_descarga = datetime.fromisoformat(
        resumen["fecha_descarga"]
    )

    if fecha_descarga.utcoffset() is None:

        raise ErrorImportacion(
            "La fecha de descarga no tiene zona horaria."
        )

    return registros, fecha_descarga


# ==========================================
# PREPARAR Y VALIDAR REGISTROS
# ==========================================

def preparar_registros(registros):

    preparados = []

    codigos = set()

    total = len(registros)

    for numero, registro in enumerate(
        registros,
        start=1
    ):

        if (

            not isinstance(registro, dict)

            or not all(
                campo in registro
                for campo in CAMPOS
            )

        ):

            raise ErrorImportacion(
                f"Estructura incorrecta en registro {numero}."
            )

        codigo = convertir_texto(

            registro["codigo"],

            "codigo",

            numero

        )

        if not codigo:

            raise ErrorImportacion(
                f"Registro {numero} sin codigo."
            )

        if codigo in codigos:

            raise ErrorImportacion(
                f"Codigo duplicado en registro {numero}."
            )

        codigos.add(codigo)

        valores = []

        for campo in CAMPOS:

            valor = registro[campo]

            if campo in CAMPOS_FECHA:

                valor = convertir_fecha(

                    valor,

                    campo,

                    numero

                )

            else:

                valor = convertir_texto(

                    valor,

                    campo,

                    numero

                )

            valores.append(valor)

        preparados.append(tuple(valores))

        if numero % 2000 == 0 or numero == total:

            print(
                f"Validados: {numero} de {total}"
            )

    return preparados, codigos


# ==========================================
# IMPORTAR A POSTGRESQL
# ==========================================

def importar(preparados, codigos, fecha_descarga):

    os.environ.setdefault(
        "DJANGO_SETTINGS_MODULE",
        "config.settings"
    )

    import django

    django.setup()

    from django.db import connection, transaction

    id_carga = uuid4()

    columnas = ", ".join(CAMPOS)

    parametros = ", ".join(

        ["%s"] * (len(CAMPOS) + 1)

    )

    actualizaciones = ", ".join(

        f"{campo} = EXCLUDED.{campo}"

        for campo in CAMPOS

        if campo != "codigo"

    )

    sql = f"""

        INSERT INTO sitpreco.reporte_denuncias (

            {columnas},

            ultima_carga_id

        )

        VALUES ({parametros})

        ON CONFLICT (codigo)

        DO UPDATE SET

            {actualizaciones},

            ultima_carga_id = EXCLUDED.ultima_carga_id,

            fecha_actualizacion = CURRENT_TIMESTAMP

    """

    try:

        with transaction.atomic():

            with connection.cursor() as cursor:

                # ==========================
                # VERIFICAR BASE DE DATOS
                # ==========================

                cursor.execute(
                    "SELECT current_database()"
                )

                if cursor.fetchone()[0] != "dashboard_db":

                    raise ErrorImportacion(
                        "Base de datos incorrecta."
                    )

                # ==========================
                # EVITAR CARGAS SIMULTANEAS
                # ==========================

                cursor.execute(

                    """
                    SELECT pg_try_advisory_xact_lock(
                        hashtext(%s)::bigint
                    )
                    """,

                    ["sitpreco.reporte_denuncias"]

                )

                if not cursor.fetchone()[0]:

                    raise ErrorImportacion(
                        "Existe otra importacion en curso."
                    )

                # ==========================
                # VALIDAR FECHA DE DESCARGA
                # ==========================

                cursor.execute("""

                    SELECT MAX(fecha_descarga)

                    FROM sitpreco.reporte_denuncias_cargas

                """)

                ultima_descarga = cursor.fetchone()[0]

                if (

                    ultima_descarga is not None

                    and fecha_descarga <= ultima_descarga

                ):

                    raise ErrorImportacion(
                        "El archivo ya fue importado "
                        "o corresponde a una descarga anterior."
                    )

                # ==========================
                # COMPARAR CODIGOS EXISTENTES
                # ==========================

                cursor.execute("""

                    SELECT codigo

                    FROM sitpreco.reporte_denuncias

                """)

                existentes = {

                    fila[0]

                    for fila in cursor.fetchall()

                }

                ausentes = existentes - codigos

                nuevos = codigos - existentes

                actualizados = codigos & existentes

                print("=" * 60)

                print(
                    "Denuncias existentes:",
                    len(existentes)
                )

                print(
                    "Denuncias nuevas:",
                    len(nuevos)
                )

                print(
                    "Denuncias existentes a actualizar:",
                    len(actualizados)
                )

                print(
                    "Denuncias anteriores no recibidas:",
                    len(ausentes)
                )

                if ausentes:

                    raise ErrorImportacion(
                        "Existen denuncias anteriores "
                        "que no fueron recibidas. "
                        "Se requiere revision."
                    )

                # ==========================
                # REGISTRAR CARGA
                # ==========================

                cursor.execute(

                    """

                    INSERT INTO

                    sitpreco.reporte_denuncias_cargas (

                        id,

                        fecha_descarga,

                        cantidad_registros

                    )

                    VALUES (%s, %s, %s)

                    """,

                    [

                        id_carga,

                        fecha_descarga,

                        len(preparados)

                    ]

                )

                # ==========================
                # IMPORTAR POR LOTES
                # ==========================

                tamano_lote = 2000

                total = len(preparados)

                for inicio in range(
                    0,
                    total,
                    tamano_lote
                ):

                    lote = preparados[
                        inicio:inicio + tamano_lote
                    ]

                    cursor.executemany(

                        sql,

                        [
                            fila + (id_carga,)

                            for fila in lote
                        ]

                    )

                    procesados = min(

                        inicio + len(lote),

                        total

                    )

                    print(
                        f"Importados: {procesados} de {total}"
                    )

                # ==========================
                # VERIFICAR IMPORTACION
                # ==========================

                cursor.execute(

                    """

                    SELECT COUNT(*)

                    FROM sitpreco.reporte_denuncias

                    WHERE ultima_carga_id = %s

                    """,

                    [id_carga]

                )

                total_importado = cursor.fetchone()[0]

                if total_importado != total:

                    raise ErrorImportacion(
                        "La cantidad importada no coincide."
                    )

                cursor.execute("""

                    SELECT COUNT(*)

                    FROM sitpreco.reporte_denuncias

                """)

                total_bd = cursor.fetchone()[0]

                if total_bd != total:

                    raise ErrorImportacion(
                        "El total de PostgreSQL no coincide."
                    )

        # ==================================
        # RESULTADO FINAL
        # ==================================

        print("=" * 60)

        print(
            "IMPORTACION FINALIZADA CORRECTAMENTE"
        )

        print("=" * 60)

        print("Codigo de carga:", id_carga)

        print("Denuncias nuevas:", len(nuevos))

        print(
            "Denuncias existentes actualizadas:",
            len(actualizados)
        )

        print("Total PostgreSQL:", total_bd)

    finally:

        connection.close()


# ==========================================
# EJECUTAR PROGRAMA
# ==========================================

def main():

    parser = argparse.ArgumentParser(

        description=(
            "Importacion de denuncias SITPRECO"
        )

    )

    parser.add_argument(

        "--aplicar",

        action="store_true",

        help="Actualizar PostgreSQL"

    )

    parser.add_argument(
        "--archivo",
        type=Path,
        default=ARCHIVO,
        help="Ruta del archivo JSON de denuncias"
    )

    argumentos = parser.parse_args()

    try:

        print("=" * 60)

        print("IMPORTACION DE DENUNCIAS SITPRECO")

        print("=" * 60)

        registros, fecha_descarga = cargar_archivo(argumentos.archivo)

        print(
            "Registros disponibles:",
            len(registros)
        )

        preparados, codigos = preparar_registros(
            registros
        )

        print(
            "Registros validados:",
            len(preparados)
        )

        print(
            "Codigos unicos:",
            len(codigos)
        )

        if argumentos.aplicar:

            importar(

                preparados,

                codigos,

                fecha_descarga

            )

        else:

            print("=" * 60)

            print("VALIDACION CORRECTA")

            print(
                "No se modifico PostgreSQL."
            )

        return 0

    except ErrorImportacion as error:

        print(
            "IMPORTACION CANCELADA:",
            error
        )

        return 1

    except Exception as error:

        print(

            "ERROR DE IMPORTACION:",

            type(error).__name__

        )

        return 1


if __name__ == "__main__":

    sys.exit(main())