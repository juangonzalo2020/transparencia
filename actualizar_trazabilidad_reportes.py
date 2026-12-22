
from pathlib import Path
from datetime import datetime
import ast
import shutil


# ==========================================
# ARCHIVOS A MODIFICAR
# ==========================================

ruta_exportaciones = Path(
    "dashboards/modulos/funcionarios/exportaciones.py"
)

ruta_auditoria = Path(
    "auditoria/servicios.py"
)

exportaciones = ruta_exportaciones.read_text(
    encoding="utf-8-sig"
)

auditoria = ruta_auditoria.read_text(
    encoding="utf-8-sig"
)


# ==========================================
# REEMPLAZO SEGURO
# ==========================================

def reemplazar(
    contenido,
    anterior,
    nuevo,
    descripcion,
    cantidad=1
):

    if contenido.count(anterior) != cantidad:

        raise RuntimeError(
            f"No se encontro el bloque esperado: {descripcion}"
        )

    return contenido.replace(
        anterior,
        nuevo
    )


if "from uuid import uuid4" in exportaciones:

    raise RuntimeError(
        "La trazabilidad puede estar instalada. "
        "No se realizaron cambios."
    )


# ==========================================
# 1. IMPORTAR GENERADOR UUID
# ==========================================

exportaciones = reemplazar(

    exportaciones,

    "from math import ceil",

    """from math import ceil
from uuid import uuid4""",

    "Importacion UUID"

)


# ==========================================
# 2. PARAMETROS DE LOS GENERADORES
# ==========================================

exportaciones = reemplazar(

    exportaciones,

    """    incluir_contactos,
    fecha
):""",

    """    incluir_contactos,
    fecha,
    generado_por="",
    codigo_reporte=""
):""",

    "Parametros de Excel y PDF",

    cantidad=2

)


# ==========================================
# 3. PIE DE PAGINA EXCEL
# ==========================================

exportaciones = reemplazar(

    exportaciones,

    """    hoja.oddFooter.left.text = (

        "Plataforma BI - Uso institucional"

    )""",

    """    # Informacion debajo del ultimo registro

    fila_informacion = (
        fila_encabezados + len(registros) + 2
    )

    informacion = [

        (
            f"Generado por: {generado_por}"
            f" | {fecha:%d/%m/%Y %H:%M:%S}"
        ),

        f"Codigo de seguimiento: {codigo_reporte}",

    ]

    for desplazamiento, valor in enumerate(
        informacion
    ):

        fila = fila_informacion + desplazamiento

        hoja.merge_cells(
            f"A{fila}:{ultima_columna}{fila}"
        )

        celda = hoja.cell(
            row=fila,
            column=1,
            value=valor
        )

        celda.font = Font(
            name="Arial",
            size=8,
            color="777777"
        )

        celda.alignment = Alignment(
            horizontal="left",
            vertical="center",
            wrap_text=True
        )

        hoja.row_dimensions[fila].height = 20

        if desplazamiento == 0:

            celda.border = Border(

                top=Side(
                    style="thin",
                    color=DORADO
                )

            )

    # Pie de pagina para impresion

    usuario_impresion = generado_por

    if len(usuario_impresion) > 70:

        usuario_impresion = (
            usuario_impresion[:67] + "..."
        )

    usuario_impresion = usuario_impresion.replace(
        "&", "&&"
    )

    hoja.oddFooter.left.text = (

        f"Generado por: {usuario_impresion}"

        f" | {fecha:%d/%m/%Y %H:%M:%S}"

        f"\\nCodigo: {codigo_reporte}"

    )

    hoja.oddFooter.left.size = 7

    hoja.oddFooter.left.color = "777777"

    hoja.oddFooter.right.size = 7

    hoja.oddFooter.right.color = "777777" """,

    "Pie de pagina Excel"

)


# ==========================================
# 4. RESERVAR ESPACIO PARA PIE PDF
# ==========================================

exportaciones = reemplazar(

    exportaciones,

    "bottomMargin=42,",

    "bottomMargin=54,",

    "Margen inferior PDF"

)


# ==========================================
# 5. NUEVO PIE DE PAGINA PDF
# ==========================================

inicio_pie = exportaciones.index(

    """        # ==================================
        # PIE DE PAGINA
        # =================================="""

)

fin_pie = exportaciones.index(

    "        canvas.restoreState()",

    inicio_pie

)

nuevo_pie = """        # ==================================
        # PIE DE PAGINA CON TRAZABILIDAD
        # ==================================

        canvas.setStrokeColor(
            colors.HexColor("#B8A15A")
        )

        canvas.setLineWidth(0.7)

        canvas.line(
            24,
            42,
            ancho - 24,
            42
        )

        canvas.setFillColor(
            colors.HexColor("#777777")
        )

        canvas.setFont(
            "Helvetica",
            7
        )

        nombre_visible = generado_por

        texto_usuario = (
            f"Generado por: {nombre_visible}"
            f" | {fecha:%d/%m/%Y %H:%M:%S}"
        )

        # Evitar que un nombre excesivamente largo
        # sobrepase el ancho del documento.

        while (
            canvas.stringWidth(
                texto_usuario,
                "Helvetica",
                7
            ) > ancho - 48
            and len(nombre_visible) > 3
        ):

            nombre_visible = nombre_visible[:-1]

            texto_usuario = (
                f"Generado por: {nombre_visible}..."
                f" | {fecha:%d/%m/%Y %H:%M:%S}"
            )

        canvas.drawString(
            24,
            29,
            texto_usuario
        )

        canvas.drawString(
            24,
            17,
            f"Codigo de seguimiento: {codigo_reporte}"
        )

        canvas.drawRightString(
            ancho - 24,
            17,
            f"Pagina {doc.page}"
        )

"""

exportaciones = (

    exportaciones[:inicio_pie]

    + nuevo_pie

    + exportaciones[fin_pie:]

)


# ==========================================
# 6. IDENTIFICAR USUARIO Y GENERAR CODIGO
# ==========================================

exportaciones = reemplazar(

    exportaciones,

    "    nombre_base = (",

    """    # ======================================
    # IDENTIFICACION DEL REPORTE
    # ======================================

    generado_por = (

        request.user.get_full_name().strip()

        or request.user.get_username()

    )

    generado_por = " ".join(
        texto(generado_por).split()
    )

    codigo_reporte = (

        "REP-" + str(uuid4()).upper()

    )

    nombre_base = (""",

    "Identificador del reporte"

)


# ==========================================
# 7. ENVIAR DATOS AL GENERADOR
# ==========================================

exportaciones = reemplazar(

    exportaciones,

    """            fecha,

        )""",

    """            fecha,

            generado_por=generado_por,

            codigo_reporte=codigo_reporte,

        )""",

    "Invocacion de los generadores",

    cantidad=2

)


# ==========================================
# 8. REGISTRAR CODIGO EN AUDITORIA
# ==========================================

exportaciones = reemplazar(

    exportaciones,

    'descripcion="Exportación de funcionarios",',

    """descripcion=(
                f"Exportación de funcionarios | {codigo_reporte}"
            ),""",

    "Descripcion del evento"

)

exportaciones = reemplazar(

    exportaciones,

    '                "incluye_contactos": incluir_contactos,',

    """                "incluye_contactos": incluir_contactos,

                "codigo_reporte": codigo_reporte,""",

    "Codigo en detalles del evento"

)


# ==========================================
# 9. AUTORIZAR CAMPOS DE AUDITORIA
# ==========================================

campos_nuevos = []

if "'codigo_reporte'," not in auditoria:

    campos_nuevos.append(
        "    'codigo_reporte',"
    )

if "'incluye_contactos'," not in auditoria:

    campos_nuevos.append(
        "    'incluye_contactos',"
    )

if campos_nuevos:

    auditoria = reemplazar(

        auditoria,

        """    'formato',
    'cantidad_registros',""",

        """    'formato',
    'cantidad_registros',
""" + "\n".join(campos_nuevos),

        "Campos autorizados de auditoria"

    )


# ==========================================
# 10. COMPROBAR SINTAXIS
# ==========================================

ast.parse(
    exportaciones,
    filename=str(ruta_exportaciones)
)

ast.parse(
    auditoria,
    filename=str(ruta_auditoria)
)

print(
    "SINTAXIS CORRECTA: exportaciones.py"
)

print(
    "SINTAXIS CORRECTA: auditoria/servicios.py"
)


# ==========================================
# 11. CREAR RESPALDOS
# ==========================================

respaldo = Path(

    "respaldos_trazabilidad_reportes"

) / datetime.now().strftime(

    "%Y%m%d_%H%M%S"

)

for ruta in (
    ruta_exportaciones,
    ruta_auditoria
):

    destino = respaldo / ruta

    destino.parent.mkdir(

        parents=True,

        exist_ok=True

    )

    shutil.copy2(
        ruta,
        destino
    )


# ==========================================
# 12. GUARDAR CAMBIOS
# ==========================================

try:

    ruta_exportaciones.write_text(

        exportaciones,

        encoding="utf-8"

    )

    ruta_auditoria.write_text(

        auditoria,

        encoding="utf-8"

    )

except Exception:

    for ruta in (
        ruta_exportaciones,
        ruta_auditoria
    ):

        shutil.copy2(
            respaldo / ruta,
            ruta
        )

    raise


print()

print("=" * 60)

print("TRAZABILIDAD INCORPORADA CORRECTAMENTE")

print(f"RESPALDO: {respaldo}")

print("=" * 60)
