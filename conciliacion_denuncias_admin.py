import json
import os

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import importar_denuncias_admin as origen


LIMITES_AUTORIZADOS = {

    "sitpreco_admin_privado.participantes": 87,

    "sitpreco_admin_privado.actos": 17,

}


class ErrorConciliacion(Exception):

    pass


def conciliar_relaciones(cursor, datos):

    # ======================================
    # VERIFICAR QUE NO FALTEN DENUNCIAS
    # ======================================

    columnas_denuncias = list(
        origen.columnas(
            origen.CAMPOS_DENUNCIAS
        )
    )

    posicion_id = columnas_denuncias.index("id")

    denuncias_api = {

        str(fila[posicion_id])

        for fila in datos["denuncias"]

    }

    cursor.execute("""
        SELECT id
        FROM sitpreco.denuncias_administrativas
    """)

    denuncias_bd = {

        str(fila[0])

        for fila in cursor.fetchall()

    }

    if denuncias_bd - denuncias_api:

        raise ErrorConciliacion(
            "Existen denuncias ausentes de la API. "
            "Conciliacion cancelada."
        )

    # ======================================
    # TABLAS AUTORIZADAS
    # ======================================

    operaciones = [

        (
            "sitpreco_admin_privado.participantes",
            origen.columnas(
                origen.CAMPOS_PARTICIPANTES
            ),
            datos["participantes"],
        ),

        (
            "sitpreco_admin_privado.actos",
            origen.columnas(
                origen.CAMPOS_ACTOS
            ),
            datos["actos"],
        ),

    ]

    pendientes = []

    respaldo = {

        "fecha_respaldo": datetime.now(
            timezone.utc
        ).isoformat(),

        "fecha_descarga": (
            datos["fecha_denuncias"].isoformat()
        ),

        "tipo": "RESPALDO_PREVIO_CONCILIACION",

        "tablas": {},

    }

    # ======================================
    # IDENTIFICAR REGISTROS AUSENTES
    # ======================================

    for tabla, columnas, filas in operaciones:

        columnas = list(columnas)

        posicion_denuncia = columnas.index(
            "id_denuncia"
        )

        posicion_id = columnas.index("id")

        claves_api = {

            (
                str(fila[posicion_denuncia]),
                str(fila[posicion_id])
            )

            for fila in filas

        }

        if len(claves_api) != len(filas):

            raise ErrorConciliacion(
                f"Claves duplicadas en {tabla}."
            )

        if not claves_api:

            raise ErrorConciliacion(
                f"Descarga vacia en {tabla}."
            )

        cursor.execute(f"""
            SELECT id_denuncia, id
            FROM {tabla}
        """)

        claves_bd = {

            (str(fila[0]), str(fila[1])): fila

            for fila in cursor.fetchall()

        }

        ausentes = sorted(
            set(claves_bd) - claves_api
        )

        cantidad = len(ausentes)

        print(
            "RELACIONES AUSENTES:",
            tabla,
            cantidad
        )

        if cantidad > LIMITES_AUTORIZADOS[tabla]:

            raise ErrorConciliacion(
                f"La diferencia en {tabla} supera "
                "la cantidad autorizada."
            )

        filas_respaldo = []

        claves_eliminar = []

        # ==================================
        # RECUPERAR Y BLOQUEAR FILAS
        # ==================================

        for clave in ausentes:

            identificadores = claves_bd[clave]

            cursor.execute(f"""
                SELECT to_jsonb(t)::text
                FROM {tabla} t
                WHERE t.id_denuncia = %s
                AND t.id = %s
                FOR UPDATE
            """, identificadores)

            resultado = cursor.fetchone()

            if resultado is None:

                raise ErrorConciliacion(
                    "El registro cambio durante "
                    "la conciliacion."
                )

            filas_respaldo.append(
                json.loads(resultado[0])
            )

            claves_eliminar.append(
                identificadores
            )

        respaldo["tablas"][tabla] = {

            "cantidad": cantidad,

            "registros": filas_respaldo,

        }

        pendientes.append(

            (
                tabla,
                claves_eliminar
            )

        )

    total = sum(
        len(claves)
        for tabla, claves in pendientes
    )

    if total == 0:

        print("NO EXISTEN RELACIONES PARA CONCILIAR")

        return

    # ======================================
    # GUARDAR RESPALDO RESTRINGIDO
    # ======================================

    carpeta_restringida = (

        Path.home()

        / "sitpreco_admin_restringido"

    )

    if not carpeta_restringida.is_dir():

        raise ErrorConciliacion(
            "No existe la carpeta restringida."
        )

    carpeta_respaldos = (

        carpeta_restringida

        / "respaldos_conciliacion"

    )

    carpeta_respaldos.mkdir(
        exist_ok=True
    )

    fecha = datetime.now().strftime(
        "%Y%m%d_%H%M%S"
    )

    archivo = (

        carpeta_respaldos

        / f"respaldo_{fecha}_{uuid4().hex}.json"

    )

    with archivo.open(
        "x",
        encoding="utf-8"
    ) as salida:

        json.dump(
            respaldo,
            salida,
            ensure_ascii=False,
            indent=2
        )

        salida.flush()

        os.fsync(salida.fileno())

    if not archivo.is_file():

        raise ErrorConciliacion(
            "No se pudo verificar el respaldo."
        )

    print("RESPALDO PREVIO GENERADO:", archivo)

    # ======================================
    # ELIMINACION CONTROLADA
    # ======================================

    for tabla, claves in pendientes:

        cantidad_eliminada = 0

        for identificadores in claves:

            cursor.execute(f"""
                DELETE FROM {tabla}
                WHERE id_denuncia = %s
                AND id = %s
            """, identificadores)

            if cursor.rowcount != 1:

                raise ErrorConciliacion(
                    f"No se pudo conciliar {tabla}."
                )

            cantidad_eliminada += 1

        print(

            "RELACIONES CONCILIADAS:",

            tabla,

            cantidad_eliminada

        )

    print(
        "TOTAL RELACIONES CONCILIADAS:",
        total
    )