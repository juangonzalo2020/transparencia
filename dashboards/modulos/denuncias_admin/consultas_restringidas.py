from html import unescape
from math import ceil

from django.core.exceptions import PermissionDenied
from django.db import connections
from django.utils.html import strip_tags

from accesos_denuncias.permisos import (
    PerfilAccesoDenuncias
)

from .parametros_admin import enriquecer_ficha_parametros

from .consultas import (

    construir_where,

    obtener_denuncias,

    contar_denuncias,

    REGISTROS_POR_PAGINA,

)


# ==========================================
# CONFIGURACION
# ==========================================

CONEXION = "denuncias_detalle"

VISTA = "sitpreco.v_denuncias_administrativas"

VISTA_TEXTO = (
    "sitpreco_admin_privado."
    "v_denuncias_texto_autorizado"
)

VISTA_PARTICIPANTES = (
    "sitpreco_admin_privado."
    "v_participantes_busqueda"
)


# ==========================================
# LIMPIAR DESCRIPCIONES
# ==========================================

def limpiar_descripcion(valor):

    if not valor:

        return ""

    texto = unescape(str(valor))

    texto = strip_tags(texto)

    texto = texto.replace("\xa0", " ")

    return " ".join(texto.split())


# ==========================================
# VALIDAR BUSQUEDA RESTRINGIDA
# ==========================================

def obtener_busqueda_restringida(datos, perfil):

    if not isinstance(
        perfil,
        PerfilAccesoDenuncias
    ):

        raise PermissionDenied(
            "Perfil de acceso incorrecto."
        )

    denominacion = str(

        datos.get("denominacion", "") or ""

    ).strip()

    participante = str(

        datos.get("participante", "") or ""

    ).strip()


    if denominacion and not perfil.puede_ver_detalle:

        raise PermissionDenied(

            "No tiene permiso para buscar denominaciones."

        )


    if participante and not perfil.puede_ver_participantes:

        raise PermissionDenied(

            "No tiene permiso para buscar participantes."

        )


    errores = []


    for nombre, valor in (

        ("Denominacion", denominacion),

        ("Participante", participante),

    ):

        if valor and len(valor) < 2:

            errores.append(

                f"{nombre}: ingrese al menos dos caracteres."

            )

        if len(valor) > 200:

            errores.append(

                f"{nombre}: maximo 200 caracteres."

            )


    return {

        "denominacion": denominacion,

        "participante": participante,

        "errores": errores,

    }


# ==========================================
# EJECUTAR CONSULTAS
# ==========================================

def ejecutar_consulta_restringida(sql, parametros, *, perfil=None):

    conexion = CONEXION

    if (
        isinstance(perfil, PerfilAccesoDenuncias)
        and perfil.puede_ver_detalle
        and perfil.puede_ver_reservadas
    ):
        if "denuncias_integral" not in connections:
            raise PermissionDenied("Consulta integral no configurada.")
        conexion = "denuncias_integral"
        # Solo se sustituyen nombres de vistas constantes, nunca parámetros.
        vistas = {'v_denuncias_texto_autorizado': 'v_denuncias_texto_integral', 'v_denuncias_ficha': 'v_denuncias_ficha_integral', 'v_participantes_busqueda': 'v_participantes_busqueda_integral', 'v_participantes_ficha': 'v_participantes_ficha_integral', 'v_actos_ficha': 'v_actos_ficha_integral', 'v_presuntos_hechos_ficha': 'v_presuntos_hechos_ficha_integral', 'v_responsables_ficha': 'v_responsables_ficha_integral'}
        for restringida, integral in vistas.items():
            sql = sql.replace(
                "sitpreco_admin_privado." + restringida,
                "sitpreco_admin_privado." + integral,
            )

    with connections[conexion].cursor() as cursor:

        cursor.execute(

            sql,

            parametros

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
# CONSTRUIR CONSULTA SQL
# ==========================================

def construir_busqueda(filtros, busqueda):

    perfil = filtros.get("_perfil")

    if not isinstance(

        perfil,

        PerfilAccesoDenuncias

    ):

        raise PermissionDenied(

            "Consulta sin perfil autorizado."

        )


    if not perfil.puede_ver_detalle:

        raise PermissionDenied(

            "No tiene permiso de consulta detallada."

        )


    where, parametros = construir_where(

        filtros

    )


    denominacion = busqueda.get(

        "denominacion",

        ""

    )


    participante = busqueda.get(

        "participante",

        ""

    )


    sql = f"""

        WITH resultado AS (

            SELECT

                v.*,

                t.denominacion

            FROM {VISTA} v

            LEFT JOIN {VISTA_TEXTO} t

                ON t.id_denuncia = v.id

        )

        SELECT resultado.*

        FROM resultado

        {where}

    """


    # ======================================
    # FILTRO POR DENOMINACION
    # ======================================

    if denominacion:

        sql += """

            AND STRPOS(

                LOWER(
                    COALESCE(denominacion, '')
                ),

                LOWER(%s)

            ) > 0

        """

        parametros.append(

            denominacion

        )


    # ======================================
    # FILTRO POR PARTICIPANTE
    # ======================================

    if participante:

        if not perfil.puede_ver_participantes:

            raise PermissionDenied(

                "No tiene permiso de participantes."

            )


        sql += f"""

            AND EXISTS (

                SELECT 1

                FROM {VISTA_PARTICIPANTES} p

                WHERE p.id_denuncia = resultado.id

        """


        palabras = participante.split()


        for palabra in palabras:

            sql += """

                AND STRPOS(

                    LOWER(p.nombre_completo),

                    LOWER(%s)

                ) > 0

            """

            parametros.append(

                palabra

            )


        sql += """

            )

        """


    return sql, parametros


# ==========================================
# LISTADO RESTRINGIDO Y PAGINADO
# ==========================================

def obtener_listado_restringido(

    filtros,

    busqueda,

    pagina=1,

):

    perfil = filtros.get("_perfil")


    if not isinstance(

        perfil,

        PerfilAccesoDenuncias

    ):

        raise PermissionDenied(

            "Consulta sin autorizacion."

        )


    busqueda = obtener_busqueda_restringida(

        busqueda,

        perfil

    )


    if (

        filtros.get("errores")

        or busqueda.get("errores")

    ):

        return [], 0, 1


    hay_filtros = any(

        valor is not None and valor != ""

        for campo, valor in filtros.items()

        if campo not in (

            "errores",

            "_perfil",

        )

    )


    hay_busqueda = bool(

        busqueda["denominacion"]

        or busqueda["participante"]

    )


    # NO MOSTRAR LISTADO SIN FILTROS

    if not hay_filtros and not hay_busqueda:

        return [], 0, 1


    try:

        pagina = max(

            1,

            int(pagina)

        )

    except (ValueError, TypeError):

        pagina = 1


    # ======================================
    # USUARIO SIN PERMISO DE DETALLE
    # ======================================

    if not perfil.puede_ver_detalle:

        total = contar_denuncias(

            filtros

        )

        total_paginas = max(

            1,

            ceil(

                total / REGISTROS_POR_PAGINA

            )

        )

        pagina = min(

            pagina,

            total_paginas

        )

        registros = obtener_denuncias(

            filtros=filtros,

            pagina=pagina,

            limite=REGISTROS_POR_PAGINA,

        )

        return registros, total, pagina


    # ======================================
    # USUARIO CON PERMISO DE DETALLE
    # ======================================

    sql, parametros = construir_busqueda(

        filtros,

        busqueda

    )


    # ======================================
    # TOTAL DE RESULTADOS
    # ======================================

    sql_total = f"""

        SELECT COUNT(*) AS total

        FROM (

            {sql}

        ) consulta

    """


    total = ejecutar_consulta_restringida(

        sql_total,

        parametros,

        perfil=perfil,
    )[0]["total"]


    total_paginas = max(

        1,

        ceil(

            total / REGISTROS_POR_PAGINA

        )

    )


    pagina = min(

        pagina,

        total_paginas

    )


    offset = (

        pagina - 1

    ) * REGISTROS_POR_PAGINA


    # ======================================
    # ORDENAMIENTO ESTABLE Y PAGINACION
    # ======================================

    sql += """

        ORDER BY

            fecha_registro DESC NULLS LAST,

            created_at DESC NULLS LAST,

            id ASC

        LIMIT %s

        OFFSET %s

    """


    registros = ejecutar_consulta_restringida(

        sql,

        parametros + [

            REGISTROS_POR_PAGINA,

            offset

        ],

        perfil=perfil,
    )


    # ======================================
    # LIMPIAR DENOMINACION Y DESCRIPCION
    # ======================================

    for registro in registros:

        registro["denominacion"] = limpiar_descripcion(

            registro.get("denominacion")

        )


        


    return registros, total, pagina


# ==========================================
# AUTOCOMPLETAR PARTICIPANTES
# ==========================================

def buscar_participantes(

    termino,

    filtros,

    limite=15

):

    perfil = filtros.get("_perfil")


    if not isinstance(

        perfil,

        PerfilAccesoDenuncias

    ):

        raise PermissionDenied(

            "Perfil de acceso incorrecto."

        )


    if not (

        perfil.puede_ver_detalle

        and perfil.puede_ver_participantes

    ):

        raise PermissionDenied(

            "No tiene permiso de participantes."

        )


    termino = str(

        termino or ""

    ).strip()[:200]


    if len(termino) < 3:

        return []


    limite = max(

        1,

        min(int(limite), 15)

    )


    if filtros.get("errores"):

        return []


    where, parametros = construir_where(

        filtros

    )


    sql = f"""

        WITH denuncias_autorizadas AS (

            SELECT id

            FROM {VISTA}

            {where}

        )

        SELECT DISTINCT

            p.nombre_completo AS nombre

        FROM {VISTA_PARTICIPANTES} p

        INNER JOIN denuncias_autorizadas d

            ON d.id = p.id_denuncia

        WHERE p.nombre_completo IS NOT NULL

        AND TRIM(p.nombre_completo) <> ''

    """


    palabras = termino.split()


    for palabra in palabras:

        sql += """

            AND STRPOS(

                TRANSLATE(

                    LOWER(p.nombre_completo),

                    'áéíóúü',

                    'aeiouu'

                ),

                TRANSLATE(

                    LOWER(%s),

                    'áéíóúü',

                    'aeiouu'

                )

            ) > 0

        """

        parametros.append(

            palabra

        )


    sql += """

        ORDER BY nombre

        LIMIT %s

    """


    parametros.append(

        limite

    )


    return ejecutar_consulta_restringida(

        sql,

        parametros,

        perfil=perfil,
    )

# ==========================================
# OBTENER FICHA DETALLADA DE DENUNCIA
# ==========================================

def obtener_ficha_denuncia(denuncia_id, perfil):

    if not isinstance(

        perfil,

        PerfilAccesoDenuncias

    ):

        raise PermissionDenied(

            "Perfil de acceso incorrecto."

        )


    if not perfil.puede_ver_detalle:

        raise PermissionDenied(

            "No tiene permiso para ver el detalle."

        )


    # ======================================
    # VALIDAR ALCANCE DE LA DENUNCIA
    # ======================================

    where, parametros = construir_where({

        "_perfil": perfil,

    })


    sql = f"""

        SELECT *

        FROM {VISTA}

        {where}

        AND id = %s::uuid

    """


    resultado = ejecutar_consulta_restringida(

        sql,

        parametros + [str(denuncia_id)],

        perfil=perfil,
    )


    if not resultado:

        return None


    # ======================================
    # INFORMACION GENERAL
    # ======================================

    ficha = {

        "general": resultado[0],

        "detalle": None,

        "participantes": [],

        "responsables": None,

        "actos": [],

        "presuntos_hechos": [],

    }


    # ======================================
    # DESCRIPCION DE LA DENUNCIA
    # ======================================

    detalle = ejecutar_consulta_restringida(

        """

        SELECT

            denominacion,

            hecho_denunciado,

            justificacion_siiarbe,

            hecho_generador_siiarbe,

            codigo_denuncia_linea

        FROM sitpreco_admin_privado.v_denuncias_ficha

        WHERE id_denuncia = %s::uuid

        """,

        [str(denuncia_id)],

        perfil=perfil,
    )


    if not detalle:

        # La informacion privada no esta disponible
        # segun las restricciones aplicadas en SQL.

        return enriquecer_ficha_parametros(ficha)


    ficha["detalle"] = detalle[0]


    for campo in (

        "denominacion",

        "hecho_denunciado",

        "justificacion_siiarbe",

        "hecho_generador_siiarbe",

    ):

        ficha["detalle"][campo] = limpiar_descripcion(

            ficha["detalle"].get(campo)

        )


    # ======================================
    # PARTICIPANTES SEGUN PERMISOS
    # ======================================

    if perfil.puede_ver_participantes:

        columnas = [

            "nombres",

            "apellidos",

            "cargo",

            "calidad_persona",

            "entidad",

            "id_tipo_participante",

        ]


        if perfil.puede_ver_documentos:

            columnas.append(

                "numero_documento"

            )


        if perfil.puede_ver_contactos:

            columnas.extend([

                "telefono",

                "celular",

                "correo_electronico",

                "direccion",

            ])


        sql_participantes = f"""

            SELECT

                {", ".join(columnas)}

            FROM

                sitpreco_admin_privado.v_participantes_ficha

            WHERE

                id_denuncia = %s::uuid

            ORDER BY

                nombres,

                apellidos,

                id

        """


        ficha["participantes"] = (

            ejecutar_consulta_restringida(

                sql_participantes,

                [str(denuncia_id)],

                perfil=perfil,
            )

        )


    # ======================================
    # FUNCIONARIOS RESPONSABLES
    # ======================================

    if perfil.puede_ver_responsables:

        responsables = ejecutar_consulta_restringida(

            """

            SELECT

                id_usuario_actual_asignado,

                user_created,

                user_updated,
                nombre_asignado,
                nombre_creador,
                nombre_actualizador
            FROM
                sitpreco_admin_privado.v_responsables_ficha_nombres

            WHERE

                id_denuncia = %s::uuid

            """,

            [str(denuncia_id)],

            perfil=perfil,
        )


        if responsables:

            ficha["responsables"] = responsables[0]


    # ======================================
    # ACTOS REGISTRADOS
    # ======================================

    ficha["actos"] = ejecutar_consulta_restringida(

        """

        SELECT

            id,

            id_acto,

            created_at,

            updated_at

        FROM sitpreco_admin_privado.v_actos_ficha

        WHERE id_denuncia = %s::uuid

        ORDER BY

            created_at,

            id

        """,

        [str(denuncia_id)],

        perfil=perfil,
    )


    # ======================================
    # PRESUNTOS HECHOS
    # ======================================

    presuntos = ejecutar_consulta_restringida(

        """

        SELECT

            orden,

            datos

        FROM

            sitpreco_admin_privado.v_presuntos_hechos_ficha

        WHERE

            id_denuncia = %s::uuid

        ORDER BY orden

        """,

        [str(denuncia_id)],

        perfil=perfil,
    )


    for item in presuntos:

        datos = item.get("datos") or {}


        if isinstance(datos, dict):

            descripcion = limpiar_descripcion(

                datos.get("presuntoHecho")

            )

            codigo = datos.get("codigoUnico")

        else:

            descripcion = limpiar_descripcion(

                datos

            )

            codigo = None


        ficha["presuntos_hechos"].append({

            "orden": item["orden"],

            "codigo": codigo,

            "descripcion": descripcion,

        })


    return enriquecer_ficha_parametros(ficha)