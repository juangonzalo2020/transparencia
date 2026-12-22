from datetime import date
from math import ceil

from django.db import connection


# ==========================================
# CONFIGURACION
# ==========================================

TABLA = "sitpreco.reporte_denuncias"


CAMPOS_FILTROS = (

    "departamento",

    "municipio",

    "entidad_posible_hecho",

    "entidad_registradora",

    "estado",

    "estado_admision",

    "estado_flujo",

    "competencia",

    "presentacion",

    "recepcion",

    "tipo_proceso",

    "nombre_area",

    "unidad",

    "posible_acto_corrupcion",

)


CAMPOS_DISTRIBUCION = set(
    CAMPOS_FILTROS
)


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
# OBTENER GESTIONES
# ==========================================

def obtener_gestiones():

    sql = f"""

        SELECT DISTINCT

            EXTRACT(
                YEAR FROM fecha_registro
            )::INTEGER AS gestion

        FROM {TABLA}

        WHERE fecha_registro IS NOT NULL

        ORDER BY gestion DESC

    """

    registros = ejecutar_consulta(sql)

    return [

        registro["gestion"]

        for registro in registros

    ]


# ==========================================
# NORMALIZAR FILTROS
# ==========================================

def obtener_filtros(parametros):

    filtros = {}

    gestion = str(
        parametros.get("gestion", "")
    ).strip()

    if gestion:

        try:

            gestion = int(gestion)

        except (ValueError, TypeError):

            raise ValueError(
                "Gestion incorrecta."
            )

        if gestion not in obtener_gestiones():

            raise ValueError(
                "Gestion no disponible."
            )

        filtros["gestion"] = gestion

    for campo in CAMPOS_FILTROS:

        valor = str(
            parametros.get(campo, "")
        ).strip()

        if valor:

            filtros[campo] = valor[:500]

    for campo in ("fecha_desde", "fecha_hasta"):
        valor = str(parametros.get(campo, "") or "").strip()
        if valor:
            try:
                filtros[campo] = date.fromisoformat(valor).isoformat()
            except (ValueError, TypeError):
                raise ValueError("Fecha de consulta incorrecta.")

    if filtros.get("fecha_desde") and filtros.get("fecha_hasta"):
        if filtros["fecha_desde"] > filtros["fecha_hasta"]:
            raise ValueError("El intervalo de fechas es incorrecto.")

    codigo = str(parametros.get("codigo", "") or "").strip()[:200]
    if codigo:
        filtros["codigo"] = codigo

    return filtros


# ==========================================
# CONSTRUIR CONDICIONES SQL
# ==========================================

def construir_where(filtros=None):

    filtros = filtros or {}

    condiciones = []

    parametros = []

    gestion = filtros.get("gestion")

    if gestion:

        condiciones.append(

            "EXTRACT(YEAR FROM fecha_registro) = %s"

        )

        parametros.append(
            int(gestion)
        )

    for campo in CAMPOS_FILTROS:

        valor = filtros.get(campo)

        if valor is None or valor == "":

            continue

        if valor == "__SIN_DATO__":

            condiciones.append(

                f"({campo} IS NULL OR "
                f"BTRIM({campo}) = '')"

            )

        else:

            condiciones.append(
                f"{campo} = %s"
            )

            parametros.append(
                valor
            )

    if filtros.get("fecha_desde"):
        condiciones.append("fecha_registro >= %s")
        parametros.append(date.fromisoformat(str(filtros["fecha_desde"])))

    if filtros.get("fecha_hasta"):
        condiciones.append("fecha_registro <= %s")
        parametros.append(date.fromisoformat(str(filtros["fecha_hasta"])))

    if filtros.get("codigo"):
        condiciones.append("UPPER(BTRIM(codigo)) = UPPER(%s)")
        parametros.append(str(filtros["codigo"]).strip()[:200])

    where = (

        "WHERE " + " AND ".join(condiciones)

        if condiciones

        else ""

    )

    return where, parametros


# ==========================================
# INDICADORES GENERALES
# ==========================================

def obtener_indicadores(filtros=None):

    where, parametros = construir_where(
        filtros
    )

    sql = f"""

        SELECT

            COUNT(*) AS total_denuncias,

            COUNT(
                DISTINCT entidad_posible_hecho
            ) AS total_entidades,

            COUNT(
                DISTINCT entidad_registradora
            ) AS total_entidades_registradoras,

            COUNT(
                DISTINCT departamento
            ) AS total_departamentos,

            COUNT(
                DISTINCT municipio
            ) AS total_municipios,

            COUNT(*) FILTER (

                WHERE competencia = 'SI'

            ) AS competencia_si,

            COUNT(*) FILTER (

                WHERE competencia = 'NO'

            ) AS competencia_no,

            COUNT(*) FILTER (

                WHERE estado_admision = 'ADMITIDO'

            ) AS admitidas,

            COUNT(*) FILTER (

                WHERE estado_admision = 'ADMITIDO EN PARTE'

            ) AS admitidas_en_parte,

            COUNT(*) FILTER (

                WHERE estado_admision = 'RECHAZADO'

            ) AS rechazadas,

            COUNT(*) FILTER (

                WHERE estado_admision = 'PARA REMISION A OTRA ENTIDAD'

            ) AS remitidas,

            COUNT(*) FILTER (

                WHERE estado_admision IS NULL

                OR BTRIM(estado_admision) = ''

            ) AS sin_dato_admision,

            COUNT(*) FILTER (

                WHERE estado_flujo = 'PENDIENTE'

            ) AS flujo_pendiente,

            COUNT(*) FILTER (

                WHERE estado_flujo = 'FINALIZADO'

            ) AS flujo_finalizado,

            COUNT(*) FILTER (

                WHERE estado_flujo = 'VINCULADO'

            ) AS flujo_vinculado,

            COUNT(*) FILTER (

                WHERE estado_flujo = 'CANCELADO'

            ) AS flujo_cancelado,

            COUNT(*) FILTER (

                WHERE estado_flujo = 'ARCHIVADO'

            ) AS flujo_archivado,

            COUNT(*) FILTER (

                WHERE fecha_derivacion IS NOT NULL

            ) AS con_derivacion,

            COUNT(*) FILTER (

                WHERE fecha_recepcion IS NOT NULL

            ) AS con_fecha_recepcion,

            COUNT(*) FILTER (

                WHERE fecha_recepcion IS NULL

            ) AS sin_fecha_recepcion

        FROM {TABLA}

        {where}

    """

    resultado = ejecutar_consulta(

        sql,

        parametros

    )[0]

    total = resultado["total_denuncias"]

    def porcentaje(cantidad):

        if total == 0:

            return 0

        return round(
            cantidad * 100 / total,
            2
        )

    resultado["porcentaje_admitidas"] = porcentaje(

        resultado["admitidas"]

    )

    resultado["porcentaje_rechazadas"] = porcentaje(

        resultado["rechazadas"]

    )

    resultado["porcentaje_pendientes"] = porcentaje(

        resultado["flujo_pendiente"]

    )

    resultado["porcentaje_finalizadas"] = porcentaje(

        resultado["flujo_finalizado"]

    )

    resultado["porcentaje_competencia"] = porcentaje(

        resultado["competencia_si"]

    )

    return resultado


# ==========================================
# INDICADORES DE TIEMPOS DE ATENCION
# ==========================================

def obtener_tiempos(filtros=None):

    where, parametros = construir_where(
        filtros
    )

    sql = f"""

        SELECT

            ROUND(

                AVG(
                    fecha_derivacion - fecha_registro
                ) FILTER (

                    WHERE fecha_registro IS NOT NULL

                    AND fecha_derivacion >= fecha_registro

                ),

                2

            ) AS promedio_dias_derivacion,

            ROUND(

                AVG(
                    fecha_recepcion - fecha_derivacion
                ) FILTER (

                    WHERE fecha_derivacion IS NOT NULL

                    AND fecha_recepcion >= fecha_derivacion

                ),

                2

            ) AS promedio_dias_recepcion,

            COUNT(*) FILTER (

                WHERE fecha_registro IS NOT NULL

                AND fecha_derivacion >= fecha_registro

            ) AS casos_derivacion_validos,

            COUNT(*) FILTER (

                WHERE fecha_derivacion IS NOT NULL

                AND fecha_recepcion >= fecha_derivacion

            ) AS casos_recepcion_validos,

            COUNT(*) FILTER (

                WHERE fecha_derivacion < fecha_registro

            ) AS derivaciones_inconsistentes,

            COUNT(*) FILTER (

                WHERE fecha_recepcion < fecha_derivacion

            ) AS recepciones_inconsistentes

        FROM {TABLA}

        {where}

    """

    return ejecutar_consulta(
        sql,
        parametros
    )[0]


# ==========================================
# DISTRIBUCIONES ESTADISTICAS
# ==========================================

def obtener_distribucion(
    campo,
    filtros=None,
    limite=None
):

    if campo not in CAMPOS_DISTRIBUCION:

        raise ValueError(
            "Campo estadistico no permitido."
        )

    where, parametros = construir_where(
        filtros
    )

    sql = f"""

        SELECT

            COALESCE(

                NULLIF(BTRIM({campo}), ''),

                'Sin dato'

            ) AS categoria,

            COUNT(*) AS cantidad

        FROM {TABLA}

        {where}

        GROUP BY 1

        ORDER BY cantidad DESC, categoria ASC

    """

    if limite is not None:

        limite = max(
            1,
            min(int(limite), 1000)
        )

        sql += " LIMIT %s"

        parametros.append(limite)

    return ejecutar_consulta(
        sql,
        parametros
    )


# ==========================================
# EVOLUCION POR GESTION
# ==========================================

def obtener_evolucion_anual(filtros=None):

    where, parametros = construir_where(
        filtros
    )

    sql = f"""

        SELECT

            EXTRACT(
                YEAR FROM fecha_registro
            )::INTEGER AS gestion,

            COUNT(*) AS cantidad

        FROM {TABLA}

        {where}

        GROUP BY 1

        ORDER BY gestion ASC NULLS LAST

    """

    return ejecutar_consulta(
        sql,
        parametros
    )


# ==========================================
# EVOLUCION MENSUAL
# ==========================================

def obtener_evolucion_mensual(filtros=None):

    where, parametros = construir_where(
        filtros
    )

    if where:

        where += " AND fecha_registro IS NOT NULL"

    else:

        where = "WHERE fecha_registro IS NOT NULL"

    sql = f"""

        SELECT

            TO_CHAR(
                fecha_registro,
                'YYYY-MM'
            ) AS periodo,

            COUNT(*) AS cantidad

        FROM {TABLA}

        {where}

        GROUP BY 1

        ORDER BY periodo ASC

    """

    return ejecutar_consulta(
        sql,
        parametros
    )


# ==========================================
# CATALOGOS DE FILTROS
# ==========================================

def obtener_catalogo(campo, filtros=None):

    if campo not in CAMPOS_FILTROS:

        raise ValueError(
            "Catalogo no permitido."
        )

    filtros = dict(filtros or {})

    filtros.pop(campo, None)

    where, parametros = construir_where(
        filtros
    )

    sql = f"""

        SELECT

            CASE

                WHEN {campo} IS NULL

                OR BTRIM({campo}) = ''

                THEN '__SIN_DATO__'

                ELSE {campo}

            END AS valor,

            COUNT(*) AS cantidad

        FROM {TABLA}

        {where}

        GROUP BY 1

        ORDER BY 1 ASC

    """

    return ejecutar_consulta(
        sql,
        parametros
    )


# ==========================================
# AUTOCOMPLETAR ENTIDADES
# ==========================================

def buscar_entidades(
    termino,
    campo="entidad_posible_hecho",
    filtros=None
):

    campos_permitidos = (

        "entidad_posible_hecho",

        "entidad_registradora",

    )

    if campo not in campos_permitidos:

        raise ValueError(
            "Tipo de entidad incorrecto."
        )

    termino = str(termino).strip()[:100]

    if len(termino) < 2:

        return []

    filtros = dict(filtros or {})

    filtros.pop(campo, None)

    where, parametros = construir_where(
        filtros
    )

    condicion = (

        f"STRPOS(LOWER({campo}), LOWER(%s)) > 0"

    )

    if where:

        where += " AND " + condicion

    else:

        where = "WHERE " + condicion

    parametros.append(termino)

    sql = f"""

        SELECT

            {campo} AS entidad,

            COUNT(*) AS cantidad

        FROM {TABLA}

        {where}

        GROUP BY 1

        ORDER BY entidad ASC

        LIMIT 25

    """

    return ejecutar_consulta(
        sql,
        parametros
    )


# ==========================================
# ULTIMA ACTUALIZACION
# ==========================================

def obtener_ultima_actualizacion():

    sql = """

        SELECT

            fecha_descarga,

            fecha_importacion,

            cantidad_registros

        FROM sitpreco.reporte_denuncias_cargas

        ORDER BY fecha_importacion DESC, id DESC

        LIMIT 1

    """

    registros = ejecutar_consulta(sql)

    return registros[0] if registros else None


# ==========================================
# LISTADO PAGINADO
# ==========================================

COLUMNAS_LISTADO = (
    "codigo", "fecha_registro", "fecha_derivacion",
    "fecha_recepcion", "nombre_area", "entidad_posible_hecho",
    "entidad_registradora", "unidad", "departamento", "municipio",
    "recepcion", "presentacion", "posible_acto_corrupcion",
    "competencia", "estado_admision", "tipo_proceso",
    "estado_flujo", "estado",
)


def obtener_listado(filtros=None, pagina=1, limite=25):

    try:
        pagina = max(1, int(pagina))
        limite = max(1, min(100, int(limite)))
    except (ValueError, TypeError):
        raise ValueError("Parámetros de paginación incorrectos.")

    where, parametros = construir_where(filtros)
    total = ejecutar_consulta(
        f"SELECT COUNT(*) AS total FROM {TABLA} {where}",
        parametros
    )[0]["total"]

    total_paginas = max(1, ceil(total / limite))
    pagina = min(pagina, total_paginas)
    offset = (pagina - 1) * limite

    columnas = ", ".join(COLUMNAS_LISTADO)
    registros = ejecutar_consulta(
        f"""
        SELECT {columnas}
        FROM {TABLA}
        {where}
        ORDER BY fecha_registro DESC NULLS LAST, codigo ASC
        LIMIT %s OFFSET %s
        """,
        parametros + [limite, offset]
    )

    return {
        "registros": registros,
        "total": total,
        "pagina": pagina,
        "total_paginas": total_paginas,
        "paginas": list(range(max(1,pagina-3), min(total_paginas,pagina+3)+1)),
        "anterior": pagina - 1 if pagina > 1 else None,
        "siguiente": pagina + 1 if pagina < total_paginas else None,
        "desde": offset + 1 if registros else 0,
        "hasta": offset + len(registros) if registros else 0,
    }


# ==========================================
# ANALISIS TERRITORIAL
# ==========================================

def obtener_resumen_territorial(filtros=None, por_municipio=False):
    where, parametros = construir_where(filtros)
    dimensiones = "COALESCE(NULLIF(BTRIM(departamento), ''), 'Sin dato') AS departamento"
    if por_municipio:
        dimensiones += ", COALESCE(NULLIF(BTRIM(municipio), ''), 'Sin dato') AS municipio"
    agrupacion = "1, 2" if por_municipio else "1"
    orden = "cantidad DESC, departamento ASC, municipio ASC" if por_municipio else "cantidad DESC, departamento ASC"

    sql = f"""
        SELECT {dimensiones},
            COUNT(*) AS cantidad,
            COUNT(*) FILTER (WHERE estado_admision = 'ADMITIDO') AS admitidas,
            COUNT(*) FILTER (WHERE estado_admision = 'RECHAZADO') AS rechazadas,
            COUNT(*) FILTER (WHERE estado_flujo = 'PENDIENTE') AS pendientes,
            COUNT(*) FILTER (WHERE estado_flujo = 'FINALIZADO') AS finalizadas
        FROM {TABLA}
        {where}
        GROUP BY {agrupacion}
        ORDER BY {orden}
    """
    return ejecutar_consulta(sql, parametros)


# ==========================================
# RANKING INSTITUCIONAL
# ==========================================

def obtener_ranking_entidades(filtros=None, campo="entidad_posible_hecho", limite=20):
    if campo not in ("entidad_posible_hecho", "entidad_registradora"):
        raise ValueError("Campo de entidad no permitido.")

    limite = max(1, min(1000, int(limite)))
    where, parametros = construir_where(filtros)
    condicion = f"NULLIF(BTRIM({campo}), '') IS NOT NULL"
    where = (where + " AND " if where else "WHERE ") + condicion

    sql = f"""
        SELECT BTRIM({campo}) AS entidad,
            COUNT(*) AS cantidad,
            COUNT(*) FILTER (WHERE estado_admision = 'ADMITIDO') AS admitidas,
            COUNT(*) FILTER (WHERE estado_admision = 'RECHAZADO') AS rechazadas,
            COUNT(*) FILTER (WHERE estado_flujo = 'PENDIENTE') AS pendientes,
            COUNT(*) FILTER (WHERE estado_flujo = 'FINALIZADO') AS finalizadas
        FROM {TABLA}
        {where}
        GROUP BY 1
        ORDER BY cantidad DESC, entidad ASC
        LIMIT %s
    """
    filas = ejecutar_consulta(sql, parametros + [limite])
    for fila in filas:
        total = fila["cantidad"]
        fila["porcentaje_finalizadas"] = (
            round(fila["finalizadas"] * 100 / total, 2) if total else 0
        )
    return filas


# ==========================================
# DISTRIBUCION DE TIEMPOS
# ==========================================

def obtener_distribucion_tiempos(filtros=None, etapa="derivacion"):
    etapas = {
        "derivacion": ("fecha_registro", "fecha_derivacion"),
        "recepcion": ("fecha_derivacion", "fecha_recepcion"),
    }
    if etapa not in etapas:
        raise ValueError("Etapa no permitida.")

    inicio, final = etapas[etapa]
    where, parametros = construir_where(filtros)

    # Rangos descriptivos de días calendario; no son plazos legales.
    sql = f"""
        WITH tiempos AS (
            SELECT {final} - {inicio} AS dias
            FROM {TABLA}
            {where}
        ),
        grupos AS (
            SELECT CASE
                WHEN dias IS NULL THEN 7
                WHEN dias < 0 THEN 6
                WHEN dias = 0 THEN 1
                WHEN dias <= 7 THEN 2
                WHEN dias <= 30 THEN 3
                WHEN dias <= 90 THEN 4
                ELSE 5
            END AS orden
            FROM tiempos
        )
        SELECT orden, COUNT(*) AS cantidad FROM grupos
        GROUP BY orden ORDER BY orden
    """
    nombres = {
        1: "Mismo día", 2: "1 a 7 días", 3: "8 a 30 días",
        4: "31 a 90 días", 5: "Más de 90 días",
        6: "Fecha inconsistente", 7: "Sin fechas completas",
    }
    filas = ejecutar_consulta(sql, parametros)
    cantidades = {fila["orden"]: fila["cantidad"] for fila in filas}

    return [
        {"categoria": nombre, "cantidad": cantidades.get(orden, 0)}
        for orden, nombre in nombres.items()
    ]


# ==========================================
# COMPARACION MENSUAL ENTRE GESTIONES
# ==========================================

def obtener_comparativo_mensual(filtros=None):
    where, parametros = construir_where(filtros)
    where = (where + " AND " if where else "WHERE ") + "fecha_registro IS NOT NULL"
    sql = f"""
        SELECT
            EXTRACT(YEAR FROM fecha_registro)::INTEGER AS gestion,
            EXTRACT(MONTH FROM fecha_registro)::INTEGER AS mes,
            COUNT(*) AS cantidad
        FROM {TABLA}
        {where}
        GROUP BY 1, 2
        ORDER BY gestion, mes
    """
    return ejecutar_consulta(sql, parametros)


# ==========================================
# CALIDAD Y COBERTURA DE INFORMACION
# ==========================================

def obtener_calidad_datos(filtros=None):
    where, parametros = construir_where(filtros)
    campos = (
        "departamento", "municipio", "entidad_posible_hecho",
        "entidad_registradora", "estado_admision", "estado_flujo",
        "tipo_proceso", "posible_acto_corrupcion",
    )

    columnas = ", ".join(
        f"COUNT(*) FILTER (WHERE NULLIF(BTRIM({campo}), '') IS NULL) AS {campo}"
        for campo in campos
    )
    sql = f"""
        SELECT COUNT(*) AS total,
            {columnas},
            COUNT(*) FILTER (WHERE fecha_registro IS NULL) AS fecha_registro,
            COUNT(*) FILTER (WHERE fecha_derivacion IS NULL) AS fecha_derivacion,
            COUNT(*) FILTER (WHERE fecha_recepcion IS NULL) AS fecha_recepcion
        FROM {TABLA}
        {where}
    """
    fila = ejecutar_consulta(sql, parametros)[0]
    total = fila["total"]
    cobertura = []

    for campo in (*campos, "fecha_registro", "fecha_derivacion", "fecha_recepcion"):
        sin_dato = fila[campo]
        cobertura.append({
            "campo": campo,
            "con_dato": total - sin_dato,
            "sin_dato": sin_dato,
            "porcentaje_con_dato": (
                round((total - sin_dato) * 100 / total, 2) if total else 0
            ),
        })

    return {"total": total, "campos": cobertura}
