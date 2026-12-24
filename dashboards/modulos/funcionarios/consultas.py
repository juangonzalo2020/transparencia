from uuid import UUID

from django.db import connection


# ==========================================
# CONFIGURACION
# ==========================================

VISTAS = {

    "publicos": "sitpreco.v_funcionarios_publicos_departamento",

    "financieros": "sitpreco.v_funcionarios_financieros_departamento",

}

ESTADOS = (

    "ACTIVO",

    "INACTIVO",

)

ROLES = {

    "PERSONAL": "es_personal",

    "OPERADOR UT": "es_operador_ut",

}


# ==========================================
# FUNCIONES GENERALES
# ==========================================

def obtener_vista(tipo):

    if tipo not in VISTAS:

        raise ValueError(
            "Tipo de funcionario no permitido."
        )

    return VISTAS[tipo]


def convertir_uuid(valor):

    if not valor:

        return None

    return UUID(str(valor))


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
# CONSTRUIR FILTROS
# ==========================================

def construir_filtros(
    entidad_id=None,
    busqueda="",
    estado="",
    cargo="",
    rol="",
    codigo_entidad="",
    usuario="",
    departamento="",
    nivel_organizacion="",
    *,
    tipo="publicos"
):

    condiciones = []

    parametros = []


    # ======================================
    # FILTRO POR ENTIDAD
    # ======================================

    if entidad_id:

        condiciones.append(
            "f.id_entidad = %s"
        )

        parametros.append(
            convertir_uuid(entidad_id)
        )


    # ======================================
    # FILTRO POR CODIGO DE ENTIDAD
    # ======================================

    codigo_entidad = (
        codigo_entidad or ""
    ).strip()[:50]

    if codigo_entidad:

        condiciones.append(
            "f.codigo_entidad = %s"
        )

        parametros.append(
            codigo_entidad
        )


    # ======================================
    # FILTRO POR NOMBRES Y APELLIDOS
    # ======================================

    busqueda = (
        busqueda or ""
    ).strip()[:200]

    if busqueda:

        for palabra in busqueda.split():

            condiciones.append("""
                STRPOS(

                    LOWER(
                        COALESCE(f.nombre_completo, '')
                    ),

                    LOWER(%s)

                ) > 0
            """)

            parametros.append(palabra)


    # ======================================
    # FILTRO POR USUARIO
    # ======================================

    usuario = (
        usuario or ""
    ).strip()[:200]

    if usuario:

        condiciones.append("""
            EXISTS (

                SELECT 1

                FROM sitpreco.usuarios u

                WHERE u.id = f.id_funcionario

                AND LOWER(TRIM(u.usuario)) = LOWER(%s)

            )
        """)

        parametros.append(usuario)


    # ======================================
    # FILTRO POR ESTADO
    # ======================================

    if estado:

        if estado not in ESTADOS:

            raise ValueError(
                "Estado no permitido."
            )

        condiciones.append(
            "f.estado = %s"
        )

        parametros.append(estado)


    # ======================================
    # FILTRO POR CARGO
    # ======================================

    cargo = (
        cargo or ""
    ).strip()[:200]

    if cargo:

        condiciones.append("""
            STRPOS(

                LOWER(
                    COALESCE(f.cargo, '')
                ),

                LOWER(%s)

            ) > 0
        """)

        parametros.append(cargo)


    # ======================================
    # FILTRO POR ROL DINAMICO
    # ======================================

    rol = (
        rol or ""
    ).strip()[:200]

    if rol:

        condiciones.append("""
            EXISTS (

                SELECT 1

                FROM sitpreco.usuario_roles ur

                INNER JOIN sitpreco.roles r
                    ON r.id = ur.id_rol

                WHERE ur.id_usuario =
                    f.id_funcionario

                AND TRIM(r.nombre) = %s

            )
        """)

        parametros.append(rol)



    # ======================================
    # FILTRO POR DEPARTAMENTO
    # ======================================

    departamento = str(
        departamento or ""
    ).strip().upper()[:100]

    if departamento:

        if departamento == "SIN DEPARTAMENTO REGISTRADO":

            condiciones.append("""
                NOT EXISTS (

                    SELECT 1

                    FROM sitpreco.catalogo_entidades_funcionarios e

                    WHERE e.id = f.id_entidad

                    AND e.vigente = TRUE

                    AND NULLIF(
                        TRIM(e.nombre_departamento),
                        ''
                    ) IS NOT NULL

                )
            """)

        else:

            condiciones.append("""
                EXISTS (

                    SELECT 1

                    FROM sitpreco.catalogo_entidades_funcionarios e

                    WHERE e.id = f.id_entidad

                    AND e.vigente = TRUE

                    AND UPPER(
                        TRIM(e.nombre_departamento)
                    ) = %s

                )
            """)

            parametros.append(
                departamento
            )


    # ======================================
    # FILTRO POR NIVEL DE ORGANIZACION
    # ======================================

    nivel_organizacion = str(
        nivel_organizacion or ""
    ).strip().upper()[:100]

    if tipo == "publicos" and nivel_organizacion:
        condiciones.append(
            "UPPER(TRIM(f.nivel_organizacion)) = %s"
        )
        parametros.append(nivel_organizacion)

    # ======================================
    # GENERAR CONDICIONES
    # ======================================

    where = ""

    if condiciones:

        where = (

            " WHERE "

            + " AND ".join(condiciones)

        )

    return where, parametros


# ==========================================
# INDICADORES GENERALES
# ==========================================

def obtener_indicadores(
    tipo="publicos",
    **filtros
):

    vista = obtener_vista(tipo)

    where, parametros = construir_filtros(
        tipo=tipo,
        **filtros
    )

    sql = f"""
        SELECT

            COUNT(*) AS total_funcionarios,

            COUNT(*) FILTER (
                WHERE f.estado = 'ACTIVO'
            ) AS activos,

            COUNT(*) FILTER (
                WHERE f.estado = 'INACTIVO'
            ) AS inactivos,

            COUNT(*) FILTER (

                WHERE f.estado IS NULL

                OR f.estado NOT IN (
                    'ACTIVO',
                    'INACTIVO'
                )

            ) AS otros_estados,

            COUNT(DISTINCT f.id_entidad)
                AS total_entidades,

            ROUND(

                COALESCE(

                    COUNT(*) FILTER (
                        WHERE f.estado = 'ACTIVO'
                    ) * 100.0 /

                    NULLIF(COUNT(*), 0),

                    0

                ),

                2

            ) AS porcentaje_activos

        FROM {vista} f

        {where}
    """

    resultado = ejecutar_consulta(

        sql,

        parametros

    )

    return resultado[0]


# ==========================================
# LISTADO DE FUNCIONARIOS
# INCLUYE CELULAR Y CORREO ELECTRONICO
# ==========================================

def obtener_funcionarios(
    tipo="publicos",
    pagina=1,
    limite=25,
    incluir_contactos=False,
    *,
    para_exportacion=False,
    **filtros
):

    vista = obtener_vista(tipo)

    pagina = max(1, int(pagina))

    limite_maximo = (
        5000
        if para_exportacion
        else 100
    )

    limite = min(
        limite_maximo,
        max(1, int(limite))
    )

    offset = (pagina - 1) * limite

    where, parametros = construir_filtros(
        tipo=tipo,
        **filtros
    )
    columna_departamento = (
        ", f.departamento AS departamento, f.nivel_organizacion AS nivel_organizacion"
        if tipo == "publicos"
        else ", f.departamento AS departamento"
    )
    columnas_contacto = ""

    if incluir_contactos:

        columnas_contacto = """
            ,

            (
                SELECT u.celular

                FROM sitpreco.usuarios u

                WHERE u.id = f.id_funcionario

            ) AS celular,

            (
                SELECT u.correo_electronico

                FROM sitpreco.usuarios u

                WHERE u.id = f.id_funcionario

            ) AS correo_electronico
        """


    if incluir_contactos:

        columnas_contacto += """
            ,

            (
                SELECT u.usuario

                FROM sitpreco.usuarios u

                WHERE u.id = f.id_funcionario

            ) AS usuario
        """

    sql = f"""
        SELECT

            f.id_funcionario,

            f.id_entidad,

            f.codigo_entidad,

            f.nombre_entidad,

            f.sigla,

            f.tipo_entidad,

            f.nombres,

            f.primer_apellido,

            f.segundo_apellido,

            f.nombre_completo,

            f.cargo,

            f.estado,

            f.roles,

            f.es_usuario_financiero,

                        f.fecha_registro

            {columna_departamento}

            {columnas_contacto}

        FROM {vista} f

        {where}

        ORDER BY

            f.nombre_entidad NULLS LAST,

            f.primer_apellido,

            f.segundo_apellido,

            f.nombres,

            f.id_funcionario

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


# ==========================================
# AUTOCOMPLETADO DE ENTIDADES Y CODIGOS
# ==========================================

def buscar_entidades(
    termino="",
    tipo="publicos",
    limite=20,
    campo="entidad",
    departamento="",
    nivel_organizacion=""
):

    vista = obtener_vista(tipo)

    parametros_vista = []
    condiciones_vista = []

    departamento = str(
        departamento or ""
    ).strip().upper()[:100]

    nivel_organizacion = str(
        nivel_organizacion or ""
    ).strip().upper()[:100]

    if tipo == "publicos":
        if departamento:
            condiciones_vista.append(
                "departamento = %s"
            )
            parametros_vista.append(departamento)

        if nivel_organizacion:
            condiciones_vista.append(
                "UPPER(TRIM(nivel_organizacion)) = %s"
            )
            parametros_vista.append(nivel_organizacion)

    if condiciones_vista:
        condiciones_sql = " AND ".join(condiciones_vista)
        vista = f"""
            (
                SELECT *
                FROM {vista}
                WHERE {condiciones_sql}
            )
        """

    columnas = {

        "entidad": "f.nombre_entidad",

        "codigo": "f.codigo_entidad",

    }

    if campo not in columnas:

        raise ValueError(
            "Campo no permitido."
        )

    columna = columnas[campo]

    termino = (

        termino or ""

    ).strip()[:200]

    minimo = (

        1 if campo == "codigo"

        else 2

    )

    if len(termino) < minimo:

        return []

    limite = min(

        50,

        max(1, int(limite))

    )

    sql = f"""
        SELECT DISTINCT

            f.id_entidad,

            f.codigo_entidad,

            f.nombre_entidad,

            f.sigla

        FROM {vista} f

        WHERE f.id_entidad IS NOT NULL

        AND STRPOS(

            LOWER(
                COALESCE({columna}, '')
            ),

            LOWER(%s)

        ) > 0

        ORDER BY

            {columna},

            f.nombre_entidad

        LIMIT %s
    """

    return ejecutar_consulta(

        sql,

        parametros_vista + [termino, limite]

    )


# ==========================================
# AUTOCOMPLETADO DE NOMBRES Y CARGOS
# ==========================================

def buscar_sugerencias(
    termino="",
    campo="nombre",
    tipo="publicos",
    limite=15,
    **filtros
):

    vista = obtener_vista(tipo)

    columnas = {

        "nombre": "f.nombre_completo",

        "cargo": "f.cargo",

    }

    if campo not in columnas:

        raise ValueError(
            "Campo no permitido."
        )

    columna = columnas[campo]

    termino = (

        termino or ""

    ).strip()[:200]

    if len(termino) < 3:

        return []

    limite = min(

        30,

        max(1, int(limite))

    )

    if campo == "nombre":

        filtros["busqueda"] = termino

    else:

        filtros["cargo"] = termino

    where, parametros = construir_filtros(
        tipo=tipo,
        **filtros

    )

    sql = f"""
        SELECT DISTINCT

            {columna} AS valor

        FROM {vista} f

        {where}

        AND {columna} IS NOT NULL

        AND TRIM({columna}) <> ''

        ORDER BY valor

        LIMIT %s
    """

    parametros.append(limite)

    return ejecutar_consulta(

        sql,

        parametros

    )


# ==========================================
# ENTIDAD SELECCIONADA
# ==========================================

def obtener_entidad_seleccionada(
    entidad_id,
    tipo="publicos"
):

    if not entidad_id:

        return None

    vista = obtener_vista(tipo)

    sql = f"""
        SELECT DISTINCT

            f.id_entidad,

            f.codigo_entidad,

            f.nombre_entidad,

            f.sigla

        FROM {vista} f

        WHERE f.id_entidad = %s

        LIMIT 1
    """

    resultado = ejecutar_consulta(

        sql,

        [convertir_uuid(entidad_id)]

    )

    return resultado[0] if resultado else None


# ==========================================
# OBTENER ROLES DINAMICOS
# ==========================================

def obtener_roles(tipo="publicos"):

    vista = obtener_vista(tipo)

    sql = f"""
        SELECT DISTINCT

            TRIM(r.nombre) AS nombre

        FROM {vista} f

        INNER JOIN sitpreco.usuario_roles ur

            ON ur.id_usuario = f.id_funcionario

        INNER JOIN sitpreco.roles r

            ON r.id = ur.id_rol

        WHERE r.nombre IS NOT NULL

        AND TRIM(r.nombre) <> ''

        ORDER BY nombre
    """

    resultado = ejecutar_consulta(sql)

    return [

        registro["nombre"]

        for registro in resultado

    ]


# ==========================================
# FUNCIONARIOS AGRUPADOS POR ENTIDAD
# ==========================================

def obtener_funcionarios_por_entidad(
    tipo="publicos",
    limite=20,
    **filtros
):

    vista = obtener_vista(tipo)

    limite = min(

        100,

        max(1, int(limite))

    )

    where, parametros = construir_filtros(
        tipo=tipo,
        **filtros

    )

    sql = f"""
        SELECT

            f.id_entidad,

            f.codigo_entidad,

            f.nombre_entidad,

            COUNT(*) AS total,

            COUNT(*) FILTER (

                WHERE f.estado = 'ACTIVO'

            ) AS activos,

            COUNT(*) FILTER (

                WHERE f.estado = 'INACTIVO'

            ) AS inactivos

        FROM {vista} f

        {where}

        GROUP BY

            f.id_entidad,

            f.codigo_entidad,

            f.nombre_entidad

        ORDER BY

            total DESC,

            f.nombre_entidad

        LIMIT %s
    """

    parametros.append(limite)

    return ejecutar_consulta(

        sql,

        parametros

    )


# ==========================================
# INDICADORES POR ROL
# ==========================================

def obtener_indicadores_roles(
    tipo="publicos",
    **filtros
):

    vista = obtener_vista(tipo)

    where, parametros = construir_filtros(
        tipo=tipo,
        **filtros

    )

    sql = f"""
        SELECT

            COUNT(*) FILTER (

                WHERE f.es_personal = TRUE

            ) AS personal,

            COUNT(*) FILTER (

                WHERE f.es_operador_ut = TRUE

            ) AS operadores_ut

        FROM {vista} f

        {where}
    """

    resultado = ejecutar_consulta(

        sql,

        parametros

    )

    return resultado[0]

# ==========================================
# OBTENER DEPARTAMENTOS DISPONIBLES
# ==========================================

def obtener_departamentos(tipo="publicos"):

    if tipo not in ("publicos", "financieros"):
        return []

    vista = obtener_vista(tipo)

    sql = f"""
        SELECT

            f.departamento,

            COUNT(*) AS total_funcionarios

        FROM {vista} f

        GROUP BY f.departamento

        ORDER BY

            CASE

                WHEN f.departamento =
                    'SIN DEPARTAMENTO REGISTRADO'

                THEN 1

                ELSE 0

            END,

            f.departamento
    """

    return ejecutar_consulta(sql)

def obtener_estadisticas_departamentales(
    tipo="publicos",
    **filtros
):

    if tipo not in ("publicos", "financieros"):
        return {}

    vista = obtener_vista(tipo)

    where, parametros = construir_filtros(
        tipo=tipo,
        **filtros
    )

    sql = f"""
        SELECT

            f.departamento,

            COUNT(*) AS total_funcionarios,

            COUNT(DISTINCT f.id_entidad)
                AS total_entidades,

            COUNT(*) FILTER (
                WHERE f.estado = 'ACTIVO'
            ) AS activos,

            COUNT(*) FILTER (
                WHERE f.estado = 'INACTIVO'
            ) AS inactivos

        FROM {vista} f

        {where}

        GROUP BY f.departamento

        ORDER BY total_funcionarios DESC
    """

    registros = ejecutar_consulta(
        sql,
        parametros
    )

    total = sum(
        r["total_funcionarios"]
        for r in registros
    )

    departamentos = []

    sin_departamento = 0

    for registro in registros:

        if (
            registro["departamento"]
            == "SIN DEPARTAMENTO REGISTRADO"
        ):

            sin_departamento += (
                registro["total_funcionarios"]
            )

        else:

            departamentos.append(registro)

    maximo_funcionarios = max(

        (
            r["total_funcionarios"]
            for r in departamentos
        ),

        default=1

    )

    maximo_entidades = max(

        (
            r["total_entidades"]
            for r in departamentos
        ),

        default=1

    )

    for registro in departamentos:

        cantidad = registro["total_funcionarios"]

        registro["porcentaje_activos"] = round(
            registro["activos"] * 100 / cantidad,
            2
        ) if cantidad else 0

    return {

        "total": total,

        "con_departamento": (
            total - sin_departamento
        ),

        "sin_departamento": sin_departamento,

        "porcentaje_sin_departamento": (
            round(
                sin_departamento * 100 / total,
                2
            )
            if total
            else 0
        ),

        "departamentos": departamentos,

        "maximo_funcionarios": maximo_funcionarios,

        "maximo_entidades": maximo_entidades,

    }


# ==========================================
# CATALOGO DE NIVELES DE ORGANIZACION
# ==========================================

def obtener_niveles_organizacion(tipo="publicos"):

    if tipo != "publicos":
        return []

    vista = obtener_vista(tipo)

    sql = f"""
        SELECT
            UPPER(TRIM(f.nivel_organizacion)) AS nivel_organizacion,
            COUNT(*) AS total_funcionarios
        FROM {vista} f
        GROUP BY 1
        ORDER BY
            CASE
                WHEN UPPER(TRIM(f.nivel_organizacion)) =
                    'SIN CLASIFICACION'
                THEN 1
                ELSE 0
            END,
            UPPER(TRIM(f.nivel_organizacion))
    """

    return ejecutar_consulta(sql)


# ==========================================
# ESTADISTICAS POR NIVEL DE ORGANIZACION
# ==========================================

def obtener_estadisticas_organizacion(
    tipo="publicos",
    **filtros
):

    if tipo != "publicos":
        return {}

    vista = obtener_vista(tipo)

    where, parametros = construir_filtros(
        tipo=tipo,
        **filtros
    )

    sql = f"""
        SELECT
            UPPER(TRIM(f.nivel_organizacion)) AS nivel_organizacion,
            COUNT(*) AS total_funcionarios,
            COUNT(DISTINCT f.id_entidad) AS total_entidades,
            COUNT(*) FILTER (
                WHERE f.estado = 'ACTIVO'
            ) AS activos,
            COUNT(*) FILTER (
                WHERE f.estado = 'INACTIVO'
            ) AS inactivos
        FROM {vista} f
        {where}
        GROUP BY 1
        ORDER BY total_funcionarios DESC, nivel_organizacion
    """

    niveles = ejecutar_consulta(sql, parametros)

    total = sum(
        r["total_funcionarios"]
        for r in niveles
    )

    maximo = max(
        (r["total_funcionarios"] for r in niveles),
        default=1
    )

    sin_clasificacion = sum(
        r["total_funcionarios"]
        for r in niveles
        if r["nivel_organizacion"] == "SIN CLASIFICACION"
    )

    for registro in niveles:
        cantidad = registro["total_funcionarios"]

        registro["porcentaje_total"] = (
            round(cantidad * 100 / total, 2)
            if total else 0
        )

        registro["porcentaje_activos"] = (
            round(registro["activos"] * 100 / cantidad, 2)
            if cantidad else 0
        )

    return {
        "total": total,
        "niveles": niveles,
        "total_niveles": len(niveles),
        "sin_clasificacion": sin_clasificacion,
        "maximo_funcionarios": maximo,
    }
