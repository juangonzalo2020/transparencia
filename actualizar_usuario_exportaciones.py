import shutil

from pathlib import Path
from datetime import datetime


BASE = Path(__file__).resolve().parent

MODULO = (
    BASE
    / "dashboards"
    / "modulos"
    / "funcionarios"
)

CONSULTAS = MODULO / "consultas.py"

EXPORTACIONES = MODULO / "exportaciones.py"


consultas = CONSULTAS.read_text(
    encoding="utf-8-sig"
)

exportaciones = EXPORTACIONES.read_text(
    encoding="utf-8-sig"
)


# ==========================================
# FUNCION DE REEMPLAZO SEGURO
# ==========================================

def reemplazar(texto, anterior, nuevo):

    cantidad = texto.count(anterior)

    if cantidad != 1:

        raise RuntimeError(
            "No se encontro un bloque unico:\n"
            + anterior
        )

    return texto.replace(
        anterior,
        nuevo,
        1
    )


# ==========================================
# HABILITAR USUARIO EN EXPORTACIONES
# ==========================================

consultas = reemplazar(

    consultas,

    "if incluir_contactos and not para_exportacion:",

    "if incluir_contactos:"

)


# ==========================================
# REEMPLAZAR COLUMNA EN EXCEL Y PDF
# ==========================================

exportaciones = reemplazar(

    exportaciones,

    '("codigo_entidad", "Código", 14),',

    '''(
            "usuario" if incluir_contactos
            else "usuario_restringido",
            "Usuario",
            18
        ),'''

)


# ==========================================
# ACTUALIZAR ALINEACION DE COLUMNAS
# ==========================================

anterior = '"codigo_entidad",'

cantidad = exportaciones.count(
    anterior
)

if cantidad != 2:

    raise RuntimeError(
        "No se encontraron los dos formatos "
        "esperados de Excel y PDF."
    )

exportaciones = exportaciones.replace(

    anterior,

    '"usuario", "usuario_restringido",'

)


# ==========================================
# VALIDAR SINTAXIS
# ==========================================

compile(

    consultas,

    str(CONSULTAS),

    "exec"

)

print("SINTAXIS CORRECTA: consultas.py")


compile(

    exportaciones,

    str(EXPORTACIONES),

    "exec"

)

print("SINTAXIS CORRECTA: exportaciones.py")


# ==========================================
# RESPALDAR ARCHIVOS
# ==========================================

fecha = datetime.now().strftime(
    "%Y%m%d_%H%M%S_%f"
)

respaldo = (

    Path.home()

    / "Respaldos_Codigo_PlataformaBI"

    / f"usuario_exportaciones_{fecha}"

)

respaldo.mkdir(

    parents=True,

    exist_ok=False

)

shutil.copy2(

    CONSULTAS,

    respaldo / "consultas.py"

)

shutil.copy2(

    EXPORTACIONES,

    respaldo / "exportaciones.py"

)


# ==========================================
# GUARDAR ACTUALIZACIONES
# ==========================================

try:

    CONSULTAS.write_text(

        consultas,

        encoding="utf-8"

    )

    EXPORTACIONES.write_text(

        exportaciones,

        encoding="utf-8"

    )

except Exception:

    shutil.copy2(

        respaldo / "consultas.py",

        CONSULTAS

    )

    shutil.copy2(

        respaldo / "exportaciones.py",

        EXPORTACIONES

    )

    raise


print("=" * 60)

print("ACTUALIZACION FINALIZADA CORRECTAMENTE")

print("EXCEL: COLUMNA USUARIO HABILITADA")

print("PDF: COLUMNA USUARIO HABILITADA")

print("PERMISOS DE INFORMACION PERSONAL CONSERVADOS")

print("RESPALDO:", respaldo)

print("=" * 60)