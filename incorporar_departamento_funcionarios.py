from pathlib import Path
from datetime import datetime
import shutil


RUTA = Path(
    "dashboards/modulos/funcionarios/consultas.py"
)


def reemplazar(contenido, original, nuevo):

    if contenido.count(original) != 1:

        raise RuntimeError(
            "No se encontro un bloque unico para actualizar."
        )

    return contenido.replace(
        original,
        nuevo,
        1
    )


contenido = RUTA.read_text(
    encoding="utf-8-sig"
)


if "def obtener_departamentos(" in contenido:

    raise RuntimeError(
        "El filtro de departamento ya fue incorporado."
    )


# ==========================================
# ACTUALIZAR VISTA DE FUNCIONARIOS PUBLICOS
# ==========================================

contenido = reemplazar(

    contenido,

    '"publicos": "sitpreco.v_funcionarios_publicos",',

    '"publicos": "sitpreco.v_funcionarios_publicos_departamento",'

)


# ==========================================
# INCORPORAR PARAMETRO DE DEPARTAMENTO
# ==========================================

contenido = reemplazar(

    contenido,

    '''    codigo_entidad="",
    usuario=""
):''',

    '''    codigo_entidad="",
    usuario="",
    departamento=""
):'''

)


# ==========================================
# NUEVA CONDICION DE FILTRADO
# ==========================================

filtro_departamento = '''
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

'''


marcador = '''    # ======================================
    # GENERAR CONDICIONES
    # ======================================'''


contenido = reemplazar(

    contenido,

    marcador,

    filtro_departamento + "\n" + marcador

)


# ==========================================
# CATALOGO DE DEPARTAMENTOS
# ==========================================

funcion_departamentos = '''

# ==========================================
# OBTENER DEPARTAMENTOS DISPONIBLES
# ==========================================

def obtener_departamentos(tipo="publicos"):

    if tipo != "publicos":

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

'''


contenido = contenido + funcion_departamentos


# ==========================================
# VALIDAR SINTAXIS
# ==========================================

compile(

    contenido,

    str(RUTA),

    "exec"

)

print("SINTAXIS CORRECTA")


# ==========================================
# RESPALDO
# ==========================================

marca = datetime.now().strftime(
    "%Y%m%d_%H%M%S_%f"
)

respaldo = Path(
    "respaldos_departamento_funcionarios"
) / marca

respaldo.mkdir(
    parents=True,
    exist_ok=False
)

shutil.copy2(

    RUTA,

    respaldo / RUTA.name

)


# ==========================================
# ACTUALIZAR ARCHIVO
# ==========================================

temporal = RUTA.with_suffix(".tmp")

temporal.write_text(

    contenido,

    encoding="utf-8"

)

temporal.replace(RUTA)


print("=" * 60)

print("ACTUALIZACION FINALIZADA CORRECTAMENTE")

print("=" * 60)

print("ARCHIVO:", RUTA)

print("RESPALDO:", respaldo)

print("=" * 60)