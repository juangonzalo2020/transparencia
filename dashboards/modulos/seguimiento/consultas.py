
import unicodedata

import pandas as pd

from django.db import connection


# ==========================================
# DATOS GENERALES DE SEGUIMIENTO
# ==========================================

def obtener_datos_seguimiento():

    consulta = """
        SELECT
            e.id AS entidad_id,
            e.codigo_entidad,
            e.nombre_entidad,
            e.tipo,
            s.gestion,
            s.informe_inicial,
            s.acto_inicial,
            s.informe_final,
            s.acto_final
        FROM public.entidades e
        INNER JOIN public.seguimiento s
            ON e.id = s.entidad_id
        ORDER BY
            s.gestion DESC,
            e.nombre_entidad ASC
    """

    with connection.cursor() as cursor:

        cursor.execute(consulta)

        columnas = [
            columna[0]
            for columna in cursor.description
        ]

        registros = cursor.fetchall()

    return pd.DataFrame(
        registros,
        columns=columnas
    )


# ==========================================
# GESTIONES DISPONIBLES
# ==========================================

def obtener_gestiones():

    with connection.cursor() as cursor:

        cursor.execute("""
            SELECT DISTINCT gestion
            FROM public.seguimiento
            ORDER BY gestion DESC
        """)

        return [
            fila[0]
            for fila in cursor.fetchall()
        ]


# ==========================================
# TIPOS DE ENTIDADES
# ==========================================

def obtener_tipos_entidad():

    with connection.cursor() as cursor:

        cursor.execute("""
            SELECT DISTINCT tipo
            FROM public.entidades
            ORDER BY tipo
        """)

        return [
            fila[0]
            for fila in cursor.fetchall()
        ]


# ==========================================
# NORMALIZACION DE TEXTO
# ==========================================

def normalizar_texto(texto):

    texto = str(texto or '').strip().casefold()

    texto = unicodedata.normalize(
        'NFD',
        texto
    )

    texto = ''.join(
        caracter
        for caracter in texto
        if not unicodedata.combining(caracter)
    )

    return ' '.join(texto.split())


# ==========================================
# AUTOCOMPLETADOR DE ENTIDADES
# ==========================================

def buscar_entidades(
    termino,
    tipo='',
    gestion=None,
    limite=20
):

    termino = normalizar_texto(termino)

    if len(termino) < 2:
        return []

    termino = termino[:200]

    limite = max(
        1,
        min(int(limite), 50)
    )

    consulta = """
        SELECT
            e.id,
            e.codigo_entidad,
            e.nombre_entidad,
            e.tipo
        FROM public.entidades e
        WHERE 1 = 1
    """

    parametros = []

    # Filtrar por tipo de entidad.

    if tipo:

        consulta += """
            AND e.tipo = %s
        """

        parametros.append(tipo)

    # Filtrar por gestion seleccionada.

    if gestion is not None:

        consulta += """
            AND EXISTS (
                SELECT 1
                FROM public.seguimiento s
                WHERE s.entidad_id = e.id
                AND s.gestion = %s
            )
        """

        parametros.append(gestion)

    consulta += """
        ORDER BY e.nombre_entidad ASC
    """

    with connection.cursor() as cursor:

        cursor.execute(
            consulta,
            parametros
        )

        registros = cursor.fetchall()

    resultados = []

    palabras = termino.split()

    for registro in registros:

        entidad_id = registro[0]
        codigo = str(registro[1])
        nombre = registro[2]
        tipo_entidad = registro[3]

        codigo_normalizado = normalizar_texto(
            codigo
        )

        nombre_normalizado = normalizar_texto(
            nombre
        )

        texto_completo = (
            codigo_normalizado
            + ' '
            + nombre_normalizado
        )

        coincidencia = all(
            palabra in texto_completo
            for palabra in palabras
        )

        if not coincidencia:
            continue

        # Priorizar coincidencias exactas.

        if codigo_normalizado == termino:

            prioridad = 0

        elif nombre_normalizado == termino:

            prioridad = 1

        elif codigo_normalizado.startswith(termino):

            prioridad = 2

        elif nombre_normalizado.startswith(termino):

            prioridad = 3

        else:

            prioridad = 4

        resultados.append({
            'id': entidad_id,
            'codigo': codigo,
            'nombre': nombre,
            'tipo': tipo_entidad,
            'texto': f'{codigo} - {nombre}',
            'prioridad': prioridad,
        })

    resultados.sort(
        key=lambda entidad: (
            entidad['prioridad'],
            normalizar_texto(entidad['nombre'])
        )
    )

    resultados = resultados[:limite]

    for entidad in resultados:

        entidad.pop('prioridad', None)

    return resultados
