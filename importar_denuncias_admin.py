import argparse
import json
import re
import os
import sys

from datetime import date, datetime
from getpass import getpass
from pathlib import Path
from uuid import UUID, uuid4


# ==========================================
# ARCHIVOS DE ORIGEN
# ==========================================

BASE = Path(__file__).resolve().parent

ARCHIVO_ENTIDADES = (
    BASE
    / "descarga_catalogos_admin"
    / "entidades_admin.json"
)

ARCHIVO_DENUNCIAS = (
    Path.home()
    / "sitpreco_admin_restringido"
    / "denuncias_admin_completa.json"
)


class ErrorImportacion(Exception):
    pass


# ==========================================
# CONVERSION DE TIPOS
# ==========================================

def convertir(valor, tipo):

    if valor is None or valor == "":
        return None

    if tipo == "uuid":
        return UUID(str(valor))

    if tipo == "texto":

        if isinstance(valor, str):
            return valor.strip() or None

        if type(valor) is int:
            return str(valor)

        raise ValueError()

    if tipo == "entero":

        if type(valor) is not int:
            raise ValueError()

        return valor

    if tipo == "booleano":

        if type(valor) is not bool:
            raise ValueError()

        return valor

    if tipo in ("fecha", "fecha_con_anomalia"):

        if (

            tipo == "fecha_con_anomalia"

            and isinstance(valor, str)

            and re.fullmatch(
                r"[0-9]{5,6}-[0-9]{2}-[0-9]{2}",
                valor
            )

        ):

            return None

        for formato in (

            "%Y-%m-%d",
            "%d-%m-%Y",
            "%d/%m/%Y",

        ):

            try:

                return datetime.strptime(
                    valor,
                    formato
                ).date()

            except ValueError:
                continue

        raise ValueError()

    if tipo == "timestamp":

        for formato in (

            "%d-%m-%Y %H:%M:%S",
            "%Y-%m-%d %H:%M:%S",

        ):

            try:

                return datetime.strptime(
                    valor,
                    formato
                )

            except ValueError:
                continue

        raise ValueError()

    if tipo == "json":

        return json.dumps(
            valor,
            ensure_ascii=False
        )

    raise ValueError()


# ==========================================
# TRANSFORMAR REGISTRO
# ==========================================

def transformar(registro, campos, contexto):

    valores = []

    for columna, origen, tipo in campos:

        try:

            valor = convertir(
                registro.get(origen),
                tipo
            )

        except (
            ValueError,
            TypeError,
            AttributeError
        ):

            raise ErrorImportacion(
                f"Formato incorrecto: "
                f"{contexto}, campo {origen}."
            ) from None

        valores.append(valor)

    return tuple(valores)


# ==========================================
# MAPEO DE ENTIDADES
# ==========================================

CAMPOS_ENTIDADES = (

    ("id", "id", "uuid"),
    ("id_departamento", "idDepartamento", "uuid"),
    ("codigo", "codigo", "entero"),
    ("nombre", "nombre", "texto"),
    ("sigla", "sigla", "texto"),
    ("estado", "estado", "texto"),
    ("id_entidad", "idEntidad", "uuid"),
    ("id_tipo", "idTipo", "uuid"),
    ("tipo_entidad", "tipoEntidad", "texto"),
    ("sub_tipo", "subTipo", "texto"),
    ("nivel_organizacion", "nivelOrganizacion", "texto"),
    ("id_entidad_s2plus", "idEntidadS2Plus", "uuid"),
    ("id_tipo_entidad_financiera", "idTipoEntidadFinanciera", "uuid"),
    ("formulario_incompatibilidad", "formularioIncompatibilidad", "booleano"),

)


# ==========================================
# MAPEO DE DENUNCIAS
# ==========================================

CAMPOS_DENUNCIAS = (

    ("id", "id", "uuid"),
    ("codigo", "codigo", "texto"),
    ("gestion", "gestion", "entero"),
    ("created_at", "createdAt", "timestamp"),
    ("updated_at", "updatedAt", "timestamp"),
    ("deleted_at", "deletedAt", "timestamp"),
    ("fecha_registro", "fechaRegistro", "fecha"),
    ("fecha_recepcion", "fechaRecepcion", "fecha"),
    (
        "fecha_hecho_corrupcion",
        "fechaHechoCorrupcion",
        "fecha_con_anomalia"
    ),

    (
        "fecha_hecho_corrupcion_original",
        "fechaHechoCorrupcion",
        "texto"
    ),
    ("id_departamento_registro", "idDepartamentoRegistro", "uuid"),
    ("id_departamento_hecho", "idDepartamentoHechoCorrupcion", "uuid"),
    ("id_municipio_hecho", "idMunicipioHechoCorrupcion", "uuid"),
    ("id_denuncia_originadora", "idDenunciaOrginadora", "uuid"),
    ("id_forma_recepcion", "idFormaRecepcion", "uuid"),
    ("id_forma_presentacion", "idFormaPresentacion", "uuid"),
    ("id_entidad_actual_asignada", "idEntidadActualAsignada", "uuid"),
    ("id_area_actual_asignada", "idAreaActualAsignada", "uuid"),
    ("id_entidad_registradora", "idEntidadRegistradora", "uuid"),
    ("id_entidad_posible_hecho", "idEntidadPosibleHecho", "uuid"),
    ("id_area_registradora", "idAreaRegistradora", "uuid"),
    ("denunciante_anonimo", "denuncianteAnonimo", "booleano"),
    ("cancelado", "cancelado", "entero"),
    ("id_estado", "idEstado", "uuid"),
    ("id_estado_admision", "idEstadoAdmision", "uuid"),
    ("id_estado_investigacion", "idEstadoInvestigacion", "uuid"),
    ("estado_nombre", "estado_nombre", "texto"),
    ("estado_admision_nombre", "estado_admision", "texto"),
    ("estado_investigacion_nombre", "estado_investigacion", "texto"),
    ("estado_detalle", "estado", "json"),
    ("estado_admision_detalle", "estadoAdmision", "json"),
    ("estado_investigacion_detalle", "estadoInvestigacion", "json"),
    ("cantidad_actos", "cantidad_actos", "entero"),
    ("cantidad_presuntos_hechos", "cantidad_presuntos_hechos", "entero"),

)


# ==========================================
# DETALLE CONFIDENCIAL
# ==========================================

CAMPOS_DETALLE = (

    ("id_denuncia", "id", "uuid"),
    ("denominacion", "denominacion", "texto"),
    ("hecho_denunciado", "hechoDenunciado", "texto"),
    ("justificacion_siiarbe", "justificacionSiiarbe", "texto"),
    ("hecho_generador_siiarbe", "hechoGeneradorSiiarbe", "texto"),
    ("codigo_denuncia_linea", "codigoDenunciaLinea", "texto"),
    ("id_usuario_actual_asignado", "idUsuarioActualAsignado", "uuid"),
    ("user_created", "userCreated", "uuid"),
    ("user_updated", "userUpdated", "uuid"),
    ("user_deleted", "userDeleted", "uuid"),

)


# ==========================================
# PARTICIPANTES
# ==========================================

CAMPOS_PARTICIPANTES = (

    ("id", "id", "uuid"),
    ("id_denuncia", "idDenuncia", "uuid"),
    ("created_at", "createdAt", "timestamp"),
    ("updated_at", "updatedAt", "timestamp"),
    ("deleted_at", "deletedAt", "timestamp"),
    ("numero_documento", "numeroDocumento", "texto"),
    (
        "fecha_nacimiento",
        "fechaNacimiento",
        "fecha_con_anomalia"
    ),

    (
        "fecha_nacimiento_original",
        "fechaNacimiento",
        "texto"
    ),
    ("nombres", "nombres", "texto"),
    ("apellidos", "apellidos", "texto"),
    ("telefono", "telefono", "texto"),
    ("celular", "celular", "texto"),
    ("correo_electronico", "correoElectronico", "texto"),
    ("genero", "genero", "texto"),
    ("direccion", "direccion", "texto"),
    ("id_entidad", "idEntidad", "uuid"),
    ("cargo", "cargo", "texto"),
    ("id_tipo_participante", "idTipoParticipante", "uuid"),
    ("reserva_identidad", "reservaIdentidad", "booleano"),
    ("calidad_persona", "calidadPersona", "texto"),
    ("user_created", "userCreated", "uuid"),
    ("user_updated", "userUpdated", "uuid"),
    ("user_deleted", "userDeleted", "uuid"),

)


# ==========================================
# ACTOS
# ==========================================

CAMPOS_ACTOS = (

    ("id", "id", "uuid"),
    ("id_denuncia", "idDenuncia", "uuid"),
    ("id_acto", "idActo", "uuid"),
    ("created_at", "createdAt", "timestamp"),
    ("updated_at", "updatedAt", "timestamp"),
    ("deleted_at", "deletedAt", "timestamp"),
    ("user_created", "userCreated", "uuid"),
    ("user_updated", "userUpdated", "uuid"),
    ("user_deleted", "userDeleted", "uuid"),

)


# ==========================================
# DEPARTAMENTOS
# ==========================================

CAMPOS_DEPARTAMENTOS = (

    ("id", "id", "uuid"),
    ("nombre", "nombre", "texto"),

)


# ==========================================
# LEER ARCHIVOS
# ==========================================

def leer_json(ruta):

    if not ruta.is_file():

        raise ErrorImportacion(
            f"No se encontro el archivo {ruta.name}."
        )

    with ruta.open(
        encoding="utf-8-sig"
    ) as archivo:

        contenido = json.load(archivo)

    if contenido.get("finalizado") is not True:

        raise ErrorImportacion(
            "El archivo no corresponde a una descarga finalizada."
        )

    return contenido


def fecha_descarga_valida(valor):

    fecha = datetime.fromisoformat(valor)

    if fecha.utcoffset() is None:
        raise ErrorImportacion(
            "Fecha de descarga sin zona horaria."
        )

    return fecha


# ==========================================
# VALIDAR IDENTIFICADORES
# ==========================================

def verificar_unicos(filas, posiciones, nombre):

    vistos = set()

    for fila in filas:

        clave = tuple(
            fila[posicion]
            for posicion in posiciones
        )

        if any(valor is None for valor in clave):

            raise ErrorImportacion(
                f"Identificador ausente en {nombre}."
            )

        if clave in vistos:

            raise ErrorImportacion(
                f"Identificador duplicado en {nombre}."
            )

        vistos.add(clave)


# ==========================================
# PREPARAR DATOS
# ==========================================

def preparar_datos():

    catalogos = leer_json(ARCHIVO_ENTIDADES)

    denuncias_json = leer_json(ARCHIVO_DENUNCIAS)

    origen_entidades = catalogos["entidades"]

    origen_denuncias = denuncias_json["datos"]["rows"]

    if len(origen_entidades) != catalogos["total_api"]:

        raise ErrorImportacion(
            "El total de entidades no coincide."
        )

    if (

        len(origen_denuncias)
        != denuncias_json["resumen"]["total_api"]

        or len(origen_denuncias)
        != denuncias_json["datos"]["count"]

    ):

        raise ErrorImportacion(
            "El total de denuncias no coincide."
        )

    departamentos = [

        transformar(
            fila,
            CAMPOS_DEPARTAMENTOS,
            "departamento"
        )

        for fila in catalogos["departamentos"]

    ]

    entidades = [

        transformar(
            fila,
            CAMPOS_ENTIDADES,
            f"entidad {numero}"
        )

        for numero, fila in enumerate(
            origen_entidades,
            1
        )

    ]

    denuncias = []

    detalles = []

    participantes = []

    actos = []

    presuntos_hechos = []

    for numero, registro in enumerate(
        origen_denuncias,
        1
    ):

        if not all(

            campo in registro

            for campo in (

                "participantes",
                "actos",
                "presuntosHechos",
                "hechoDenunciado",
                "denominacion",

            )

        ):

            raise ErrorImportacion(
                "El archivo no corresponde "
                "a la descarga completa."
            )

        denuncia = transformar(

            registro,

            CAMPOS_DENUNCIAS,

            f"denuncia {numero}"

        )

        id_denuncia = denuncia[0]

        denuncias.append(denuncia)

        detalles.append(

            transformar(

                registro,

                CAMPOS_DETALLE,

                f"detalle {numero}"

            )

        )

        listas = {

            "participantes": registro["participantes"],

            "actos": registro["actos"],

            "presuntosHechos": registro["presuntosHechos"],

        }

        for nombre, lista in listas.items():

            if lista is not None and not isinstance(lista, list):

                raise ErrorImportacion(
                    f"Formato incorrecto de {nombre}."
                )

        for participante in listas["participantes"] or []:

            fila = transformar(

                participante,

                CAMPOS_PARTICIPANTES,

                f"participante de denuncia {numero}"

            )

            if fila[1] != id_denuncia:

                raise ErrorImportacion(
                    "Relacion de participante incorrecta."
                )

            participantes.append(fila)

        for acto in listas["actos"] or []:

            fila = transformar(

                acto,

                CAMPOS_ACTOS,

                f"acto de denuncia {numero}"

            )

            if fila[1] != id_denuncia:

                raise ErrorImportacion(
                    "Relacion de acto incorrecta."
                )

            actos.append(fila)

        for orden, hecho in enumerate(

            listas["presuntosHechos"] or [],

            1

        ):

            presuntos_hechos.append((

                id_denuncia,

                orden,

                json.dumps(
                    hecho,
                    ensure_ascii=False
                )

            ))

        if numero % 2000 == 0:

            print(
                "Denuncias validadas:",
                numero
            )

    verificar_unicos(
        departamentos, (0,), "departamentos"
    )

    verificar_unicos(
        entidades, (0,), "entidades"
    )

    verificar_unicos(
        denuncias, (0,), "denuncias"
    )

    verificar_unicos(
        participantes, (0, 1), "participantes"
    )

    verificar_unicos(
        actos, (0, 1), "actos"
    )

    return {

        "departamentos": departamentos,

        "entidades": entidades,

        "denuncias": denuncias,

        "detalles": detalles,

        "participantes": participantes,

        "actos": actos,

        "presuntos_hechos": presuntos_hechos,

        "fecha_entidades": fecha_descarga_valida(
            catalogos["fecha_descarga"]
        ),

        "fecha_denuncias": fecha_descarga_valida(
            denuncias_json["resumen"]["fecha_descarga"]
        ),

    }


# ==========================================
# INSERTAR REGISTROS
# ==========================================

def insertar(cursor, tabla, columnas, filas, json_columnas=()):

    if not filas:

        print(tabla, ": 0 registros")

        return

    marcadores = [

        "%s::jsonb"
        if columna in json_columnas
        else "%s"

        for columna in columnas

    ]

    sql = (

        f"INSERT INTO {tabla} "

        f"({', '.join(columnas)}) "

        f"VALUES ({', '.join(marcadores)})"

    )

    lote = 1000

    for inicio in range(
        0,
        len(filas),
        lote
    ):

        cursor.executemany(

            sql,

            filas[inicio:inicio + lote]

        )

    print(
        tabla,
        ":",
        len(filas),
        "registros"
    )


def columnas(campos):

    return [
        campo[0]
        for campo in campos
    ]


# ==========================================
# IMPORTAR A POSTGRESQL
# ==========================================

def importar(datos):

    os.environ.setdefault(

        "DJANGO_SETTINGS_MODULE",

        "config.settings"

    )

    from django.conf import settings

    settings.DATABASES["default"]["USER"] = "postgres"

    settings.DATABASES["default"]["PASSWORD"] = getpass(
        "Password de PostgreSQL: "
    )

    import django

    django.setup()

    from django.db import connection, transaction

    tablas = {

        "sitpreco.departamentos_admin": len(
            datos["departamentos"]
        ),

        "sitpreco.entidades_admin": len(
            datos["entidades"]
        ),

        "sitpreco.denuncias_administrativas": len(
            datos["denuncias"]
        ),

        "sitpreco.denuncias_admin_cargas": 2,

        "sitpreco_admin_privado.denuncias_detalle": len(
            datos["detalles"]
        ),

        "sitpreco_admin_privado.participantes": len(
            datos["participantes"]
        ),

        "sitpreco_admin_privado.actos": len(
            datos["actos"]
        ),

        "sitpreco_admin_privado.presuntos_hechos": len(
            datos["presuntos_hechos"]
        ),

    }

    id_carga_entidades = uuid4()

    id_carga_denuncias = uuid4()

    try:

        with transaction.atomic():

            with connection.cursor() as cursor:

                cursor.execute(
                    "SELECT current_database(), current_user"
                )

                if cursor.fetchone() != (
                    "dashboard_db",
                    "postgres"
                ):

                    raise ErrorImportacion(
                        "Conexion a base de datos incorrecta."
                    )

                cursor.execute(

                    """
                    SELECT pg_try_advisory_xact_lock(
                        hashtext(%s)::bigint
                    )
                    """,

                    ["sitpreco.denuncias_administrativas"]

                )

                if not cursor.fetchone()[0]:

                    raise ErrorImportacion(
                        "Existe otra importacion en curso."
                    )

                # ==========================
                # IMPORTACION INICIAL
                # ==========================

                for tabla in tablas:

                    cursor.execute(
                        f"SELECT COUNT(*) FROM {tabla}"
                    )

                    if cursor.fetchone()[0] != 0:

                        raise ErrorImportacion(
                            f"La tabla {tabla} no esta vacia. "
                            "Este script es para la carga inicial."
                        )

                # ==========================
                # HISTORIAL DE CARGAS
                # ==========================

                cursor.executemany(

                    """
                    INSERT INTO sitpreco.denuncias_admin_cargas
                    (
                        id,
                        tipo,
                        fecha_descarga,
                        cantidad_registros
                    )
                    VALUES (%s, %s, %s, %s)
                    """,

                    [

                        (

                            id_carga_entidades,

                            "ENTIDADES",

                            datos["fecha_entidades"],

                            len(datos["entidades"])

                        ),

                        (

                            id_carga_denuncias,

                            "DENUNCIAS",

                            datos["fecha_denuncias"],

                            len(datos["denuncias"])

                        ),

                    ]

                )

                # ==========================
                # DEPARTAMENTOS
                # ==========================

                insertar(

                    cursor,

                    "sitpreco.departamentos_admin",

                    columnas(CAMPOS_DEPARTAMENTOS),

                    datos["departamentos"]

                )

                # ==========================
                # ENTIDADES
                # ==========================

                insertar(

                    cursor,

                    "sitpreco.entidades_admin",

                    columnas(CAMPOS_ENTIDADES),

                    datos["entidades"]

                )

                # ==========================
                # DENUNCIAS
                # ==========================

                insertar(

                    cursor,

                    "sitpreco.denuncias_administrativas",

                    columnas(CAMPOS_DENUNCIAS) + [
                        "ultima_carga_id"
                    ],

                    [

                        fila + (id_carga_denuncias,)

                        for fila in datos["denuncias"]

                    ],

                    json_columnas=(

                        "estado_detalle",

                        "estado_admision_detalle",

                        "estado_investigacion_detalle",

                    )

                )

                # ==========================
                # DETALLES PRIVADOS
                # ==========================

                insertar(

                    cursor,

                    "sitpreco_admin_privado.denuncias_detalle",

                    columnas(CAMPOS_DETALLE),

                    datos["detalles"]

                )

                # ==========================
                # PARTICIPANTES
                # ==========================

                insertar(

                    cursor,

                    "sitpreco_admin_privado.participantes",

                    columnas(CAMPOS_PARTICIPANTES),

                    datos["participantes"]

                )

                # ==========================
                # ACTOS
                # ==========================

                insertar(

                    cursor,

                    "sitpreco_admin_privado.actos",

                    columnas(CAMPOS_ACTOS),

                    datos["actos"]

                )

                # ==========================
                # PRESUNTOS HECHOS
                # ==========================

                insertar(

                    cursor,

                    "sitpreco_admin_privado.presuntos_hechos",

                    ["id_denuncia", "orden", "datos"],

                    datos["presuntos_hechos"],

                    json_columnas=("datos",)

                )

                # ==========================
                # VERIFICACION FINAL
                # ==========================

                for tabla, cantidad in tablas.items():

                    cursor.execute(
                        f"SELECT COUNT(*) FROM {tabla}"
                    )

                    total_real = cursor.fetchone()[0]

                    if total_real != cantidad:

                        raise ErrorImportacion(
                            f"Cantidad incorrecta en {tabla}."
                        )

        print("=" * 60)

        print("IMPORTACION FINALIZADA CORRECTAMENTE")

        print("=" * 60)

    finally:

        connection.close()


# ==========================================
# PROGRAMA PRINCIPAL
# ==========================================

def main():

    global ARCHIVO_DENUNCIAS, ARCHIVO_ENTIDADES

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--aplicar",
        action="store_true"
    )

    parser.add_argument(
        "--archivo-denuncias",
        type=Path,
        default=ARCHIVO_DENUNCIAS
    )

    parser.add_argument(
        "--archivo-entidades",
        type=Path,
        default=ARCHIVO_ENTIDADES
    )

    argumentos = parser.parse_args()

    ARCHIVO_DENUNCIAS = (
        argumentos.archivo_denuncias.resolve()
    )

    ARCHIVO_ENTIDADES = (
        argumentos.archivo_entidades.resolve()
    )

    try:

        datos = preparar_datos()

        print("=" * 60)

        print("RESUMEN DE VALIDACION")

        print("=" * 60)

        for nombre, registros in datos.items():

            if isinstance(registros, list):

                print(
                    nombre.upper(),
                    ":",
                    len(registros)
                )

        if argumentos.aplicar:

            importar(datos)

        else:

            print("=" * 60)

            print("VALIDACION CORRECTA")

            print("No se modifico PostgreSQL.")

        return 0

    except ErrorImportacion as error:

        print("IMPORTACION CANCELADA:", error)

        return 1

    except Exception as error:

        print(
            "ERROR:",
            type(error).__name__
        )

        return 1


if __name__ == "__main__":

    sys.exit(main())