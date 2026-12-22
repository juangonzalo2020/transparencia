from datetime import date
from uuid import UUID

from django.db import connection
from django.core.exceptions import PermissionDenied

from accesos_denuncias.permisos import (
    PerfilAccesoDenuncias,
    construir_restriccion_entidades,
)


# ==========================================
# CONFIGURACION
# ==========================================

VISTA = "sitpreco.v_denuncias_administrativas"

REGISTROS_POR_PAGINA = 25


CAMPOS_UUID = {

    "entidad_registradora": "id_entidad_registradora",
    "entidad_involucrada": "id_entidad_posible_hecho",
    "entidad_asignada": "id_entidad_actual_asignada",
    "departamento_registro": "id_departamento_registro",
    "departamento_hecho": "id_departamento_hecho",
    "municipio": "id_municipio_hecho",
    "area_registradora": "id_area_registradora",
    "area_asignada": "id_area_actual_asignada",
    "forma_recepcion": "id_forma_recepcion",
    "forma_presentacion": "id_forma_presentacion",

}


CAMPOS_TEXTO = {

    "estado": "estado",
    "estado_admision": "estado_admision",
    "estado_investigacion": "estado_investigacion",

}


# ==========================================
# EJECUTAR CONSULTAS
# ==========================================

def ejecutar_consulta(sql, parametros=None):

    with connection.cursor() as cursor:

        cursor.execute(
            sql,
            parametros or []
        )

        columnas = [
            columna[0]
            for columna in cursor.description
        ]

        return [
            dict(zip(columnas, fila))
            for fila in cursor.fetchall()
        ]


# ==========================================
# OBTENER FILTROS
# ==========================================

def obtener_filtros(datos):

    filtros = {}
    errores = []

    campos = [

        "gestion",
        "codigo",
        "fecha_desde",
        "fecha_hasta",
        "anonimo",
        "cancelado",
        "eliminado",

        *CAMPOS_UUID.keys(),
        *CAMPOS_TEXTO.keys(),

    ]

    for campo in campos:

        filtros[campo] = str(
            datos.get(campo, "") or ""
        ).strip()

    # VALIDAR GESTION

    if filtros["gestion"]:

        try:

            gestion = int(filtros["gestion"])

            if not 1900 <= gestion <= 9999:

                raise ValueError

            filtros["gestion"] = gestion

        except (ValueError, TypeError):

            errores.append("Gestion incorrecta.")

    # VALIDAR CODIGO

    if len(filtros["codigo"]) > 200:

        errores.append(
            "El codigo de denuncia es demasiado largo."
        )

    # VALIDAR IDENTIFICADORES UUID

    for campo in CAMPOS_UUID:

        if filtros[campo]:

            try:

                filtros[campo] = str(
                    UUID(filtros[campo])
                )

            except (ValueError, TypeError):

                errores.append(
                    f"Identificador incorrecto: {campo}."
                )

    # VALIDAR CAMPOS DE TEXTO

    for campo in CAMPOS_TEXTO:

        if len(filtros[campo]) > 200:

            errores.append(
                f"Valor demasiado largo: {campo}."
            )

    # VALIDAR FECHAS

    for campo in ("fecha_desde", "fecha_hasta"):

        if filtros[campo]:

            try:

                filtros[campo] = date.fromisoformat(
                    filtros[campo]
                )

            except ValueError:

                errores.append(
                    f"Fecha incorrecta: {campo}."
                )

    if not errores:

        if (
            filtros["fecha_desde"]
            and filtros["fecha_hasta"]
            and filtros["fecha_desde"]
            > filtros["fecha_hasta"]
        ):

            errores.append(
                "La fecha inicial no puede ser posterior "
                "a la fecha final."
            )

    # VALIDAR OPCIONES

    for campo in ("anonimo", "eliminado"):

        if filtros[campo] not in ("", "SI", "NO"):

            errores.append(
                f"Opcion incorrecta: {campo}."
            )

    if filtros["cancelado"]:

        try:

            valor = int(filtros["cancelado"])

            if not -2147483648 <= valor <= 2147483647:

                raise ValueError

            filtros["cancelado"] = valor

        except (ValueError, TypeError):

            errores.append(
                "Valor de cancelacion incorrecto."
            )

    filtros["errores"] = errores

    return filtros


# ==========================================
# CONSTRUIR CONDICIONES SQL
# ==========================================

def construir_where(filtros=None):

    filtros = filtros or {}

    perfil = filtros.get("_perfil")

    if not isinstance(perfil, PerfilAccesoDenuncias):

        raise PermissionDenied(
            "La consulta requiere un perfil autorizado."
        )

    condicion_acceso, parametros_acceso = (
        construir_restriccion_entidades(perfil)
    )

    condiciones = [
        condicion_acceso
    ]

    parametros = list(
        parametros_acceso
    )

    if filtros.get("errores"):

        return "WHERE FALSE", []

    if filtros.get("gestion"):

        condiciones.append("gestion = %s")
        parametros.append(filtros["gestion"])

    if filtros.get("codigo"):

        condiciones.append(
            "STRPOS(LOWER(codigo), LOWER(%s)) > 0"
        )

        parametros.append(filtros["codigo"])

    if filtros.get("fecha_desde"):

        condiciones.append("fecha_registro >= %s")
        parametros.append(filtros["fecha_desde"])

    if filtros.get("fecha_hasta"):

        condiciones.append("fecha_registro <= %s")
        parametros.append(filtros["fecha_hasta"])

    # FILTROS INSTITUCIONALES Y TERRITORIALES

    for campo, columna in CAMPOS_UUID.items():

        if filtros.get(campo):

            condiciones.append(
                f"{columna} = %s::uuid"
            )

            parametros.append(filtros[campo])

    # FILTROS DE ESTADOS

    for campo, columna in CAMPOS_TEXTO.items():

        if filtros.get(campo):

            condiciones.append(
                f"{columna} = %s"
            )

            parametros.append(filtros[campo])

    # DENUNCIANTE ANONIMO

    if filtros.get("anonimo") == "SI":

        condiciones.append(
            "denunciante_anonimo IS TRUE"
        )

    elif filtros.get("anonimo") == "NO":

        condiciones.append(
            "denunciante_anonimo IS FALSE"
        )

    # CANCELACION

    if filtros.get("cancelado") not in (None, ""):

        condiciones.append("cancelado = %s")
        parametros.append(filtros["cancelado"])

    # REGISTROS ELIMINADOS

    if filtros.get("eliminado") == "SI":

        condiciones.append(
            "deleted_at IS NOT NULL"
        )

    elif filtros.get("eliminado") == "NO":

        condiciones.append(
            "deleted_at IS NULL"
        )

    where = "WHERE " + " AND ".join(condiciones)

    return where, parametros


# ==========================================
# OBTENER CATALOGOS
# ==========================================

def obtener_gestiones(filtros=None):

    where, parametros = construir_where(
        filtros
    )

    sql = f"""
        SELECT DISTINCT gestion
        FROM {VISTA}
        {where}
        AND gestion IS NOT NULL
        ORDER BY gestion DESC
    """

    return ejecutar_consulta(
        sql,
        parametros
    )


def obtener_entidades():

    sql = """
        SELECT
            id,
            codigo,
            nombre,
            sigla,
            tipo_entidad
        FROM sitpreco.entidades_admin
        ORDER BY nombre, id
    """

    return ejecutar_consulta(sql)


def obtener_departamentos():

    sql = """
        SELECT id, nombre
        FROM sitpreco.departamentos_admin
        ORDER BY nombre
    """

    return ejecutar_consulta(sql)


def obtener_municipios(departamento=None):

    sql = """
        SELECT
            id,
            id_departamento,
            nombre
        FROM sitpreco.municipios_admin
    """

    parametros = []

    if departamento:

        sql += " WHERE id_departamento = %s::uuid"

        parametros.append(str(UUID(departamento)))

    sql += " ORDER BY nombre, id"

    return ejecutar_consulta(sql, parametros)


def obtener_catalogos(filtros=None):

    perfil = (filtros or {}).get("_perfil")

    filtros_catalogo = {

        "_perfil": perfil,

    }

    where, parametros = construir_where(
        filtros_catalogo
    )

    catalogos = {

        "gestiones": obtener_gestiones(
            filtros_catalogo
        ),

        "entidades": obtener_entidades(),

        "departamentos": obtener_departamentos(),

        "municipios": obtener_municipios(),

    }

    for campo in (

        "estado",
        "estado_admision",
        "estado_investigacion",
        "cancelado",

    ):

        sql = f"""
            SELECT DISTINCT {campo} AS valor
            FROM {VISTA}
            {where}
            AND {campo} IS NOT NULL
            ORDER BY valor
        """

        catalogos[campo] = ejecutar_consulta(

            sql,

            parametros

        )

    return catalogos


# ==========================================
# INDICADORES GENERALES
# ==========================================

def obtener_indicadores(filtros=None):

    where, parametros = construir_where(filtros)

    sql = f"""
        SELECT

            COUNT(*) AS total_denuncias,

            COUNT(*) FILTER (
                WHERE UPPER(TRIM(estado)) = 'ABIERTO'
            ) AS abiertas,

            COUNT(*) FILTER (
                WHERE UPPER(TRIM(estado)) = 'CERRADO'
            ) AS cerradas,

            COUNT(*) FILTER (
                WHERE UPPER(TRIM(estado_admision))
                = 'ADMITIDO'
            ) AS admitidas,

            COUNT(*) FILTER (
                WHERE UPPER(TRIM(estado_admision))
                = 'RECHAZADO'
            ) AS rechazadas,

            COUNT(*) FILTER (
                WHERE denunciante_anonimo IS TRUE
            ) AS anonimas,

            COUNT(*) FILTER (
                WHERE denunciante_anonimo IS FALSE
            ) AS no_anonimas,

            COUNT(*) FILTER (
                WHERE deleted_at IS NOT NULL
            ) AS eliminadas,

            COUNT(
                DISTINCT id_entidad_registradora
            ) AS total_entidades_registradoras,

            COUNT(
                DISTINCT id_entidad_posible_hecho
            ) AS total_entidades_involucradas,

            COUNT(
                DISTINCT id_departamento_hecho
            ) AS total_departamentos,

            COALESCE(
                SUM(cantidad_actos), 0
            ) AS total_actos,

            COALESCE(
                SUM(cantidad_presuntos_hechos), 0
            ) AS total_presuntos_hechos

        FROM {VISTA}

        {where}
    """

    resultado = ejecutar_consulta(
        sql,
        parametros
    )[0]

    total = resultado["total_denuncias"]

    for campo in (

        "abiertas",
        "cerradas",
        "admitidas",
        "rechazadas",
        "anonimas",

    ):

        resultado[f"porcentaje_{campo}"] = (

            round(
                resultado[campo] * 100 / total,
                2
            )

            if total else 0

        )

    return resultado


# ==========================================
# DISTRIBUCIONES ESTADISTICAS
# ==========================================

def obtener_distribucion(campo, filtros=None):

    campos_permitidos = {

        "gestion": "gestion",

        "estado": "estado",

        "estado_admision": "estado_admision",

        "estado_investigacion":
            "estado_investigacion",

        "departamento":
            "departamento_hecho",

        "departamento_registro":
            "departamento_registro",

        "municipio":
            "municipio_hecho",

        "tipo_entidad":
            "tipo_entidad_involucrada",

    }

    if campo not in campos_permitidos:

        raise ValueError("Campo no autorizado.")

    columna = campos_permitidos[campo]

    where, parametros = construir_where(filtros)

    sql = f"""
        SELECT

            COALESCE(
                NULLIF(
                    TRIM({columna}::text),
                    ''
                ),
                'SIN INFORMACION'
            ) AS nombre,

            COUNT(*) AS cantidad

        FROM {VISTA}

        {where}

        GROUP BY 1

        ORDER BY cantidad DESC, nombre
    """

    return ejecutar_consulta(
        sql,
        parametros
    )


# ==========================================
# EVOLUCION MENSUAL
# ==========================================

def obtener_evolucion_mensual(filtros=None):

    where, parametros = construir_where(filtros)

    sql = f"""
        SELECT

            TO_CHAR(
                fecha_registro,
                'YYYY-MM'
            ) AS periodo,

            COUNT(*) AS cantidad

        FROM {VISTA}

        {where}

        AND fecha_registro IS NOT NULL

        GROUP BY 1

        ORDER BY 1
    """

    return ejecutar_consulta(
        sql,
        parametros
    )


# ==========================================
# DENUNCIAS POR ENTIDAD
# ==========================================

def obtener_ranking_entidades(
    tipo="involucrada",
    filtros=None,
    limite=15
):

    campos = {

        "registradora": (
            "id_entidad_registradora",
            "codigo_entidad_registradora",
            "entidad_registradora",
        ),

        "involucrada": (
            "id_entidad_posible_hecho",
            "codigo_entidad_involucrada",
            "entidad_involucrada",
        ),

        "asignada": (
            "id_entidad_actual_asignada",
            "codigo_entidad_asignada",
            "entidad_asignada",
        ),

    }

    if tipo not in campos:

        raise ValueError("Tipo de entidad incorrecto.")

    columna_id, columna_codigo, columna_nombre = (
        campos[tipo]
    )

    limite = max(1, min(int(limite), 100))

    where, parametros = construir_where(filtros)

    sql = f"""
        SELECT

            {columna_id} AS entidad_id,

            {columna_codigo} AS codigo,

            COALESCE(
                {columna_nombre},
                'ENTIDAD SIN CATALOGO'
            ) AS nombre,

            COUNT(*) AS cantidad

        FROM {VISTA}

        {where}

        AND {columna_id} IS NOT NULL

        GROUP BY 1, 2, 3

        ORDER BY cantidad DESC, nombre, entidad_id

        LIMIT %s
    """

    parametros.append(limite)

    return ejecutar_consulta(
        sql,
        parametros
    )


# ==========================================
# AUTOCOMPLETAR ENTIDADES
# ==========================================

def buscar_entidades(termino, limite=20):

    termino = str(termino or "").strip()[:200]

    if len(termino) < 2:

        return []

    limite = max(1, min(int(limite), 50))

    sql = """
        SELECT

            id,

            codigo,

            nombre,

            sigla,

            tipo_entidad,

            id_departamento

        FROM sitpreco.entidades_admin

        WHERE

            STRPOS(
                LOWER(nombre),
                LOWER(%s)
            ) > 0

            OR STRPOS(
                LOWER(COALESCE(sigla, '')),
                LOWER(%s)
            ) > 0

            OR STRPOS(
                codigo::text,
                %s
            ) > 0

        ORDER BY nombre, id

        LIMIT %s
    """

    return ejecutar_consulta(

        sql,

        [
            termino,
            termino,
            termino,
            limite
        ]

    )


# ==========================================
# CONTAR DENUNCIAS FILTRADAS
# ==========================================

def contar_denuncias(filtros=None):

    where, parametros = construir_where(filtros)

    sql = f"""
        SELECT COUNT(*) AS total
        FROM {VISTA}
        {where}
    """

    return ejecutar_consulta(
        sql,
        parametros
    )[0]["total"]


# ==========================================
# LISTADO PAGINADO
# ==========================================

def obtener_denuncias(
    filtros=None,
    pagina=1,
    limite=REGISTROS_POR_PAGINA
):

    filtros = filtros or {}

    # No mostrar el listado inicial sin filtros.

    hay_filtros = any(

        valor is not None and valor != ""

        for clave, valor in filtros.items()

        if clave not in (
            "errores",
            "_perfil",
        )

    )

    if not hay_filtros or filtros.get("errores"):

        return []

    try:

        pagina = max(1, int(pagina))

    except (ValueError, TypeError):

        pagina = 1

    limite = max(1, min(int(limite), 100))

    offset = (pagina - 1) * limite

    where, parametros = construir_where(filtros)

    sql = f"""
        SELECT

            id,
            codigo,
            gestion,

            fecha_registro,
            fecha_recepcion,
            fecha_hecho_corrupcion,

            departamento_registro,
            departamento_hecho,
            municipio_hecho,

            codigo_entidad_registradora,
            entidad_registradora,

            codigo_entidad_involucrada,
            entidad_involucrada,

            codigo_entidad_asignada,
            entidad_asignada,

            estado,
            estado_admision,
            estado_investigacion,

            denunciante_anonimo,
            cancelado,

            cantidad_actos,
            cantidad_presuntos_hechos

        FROM {VISTA}

        {where}

        ORDER BY

            fecha_registro DESC NULLS LAST,

            created_at DESC NULLS LAST,

            id ASC

        LIMIT %s

        OFFSET %s
    """

    parametros.extend([
        limite,
        offset
    ])

    return ejecutar_consulta(
        sql,
        parametros
    )