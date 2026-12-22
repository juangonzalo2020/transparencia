
from pathlib import Path
from datetime import datetime
import ast
import re
import shutil


# ==========================================
# ARCHIVOS DEL PROYECTO
# ==========================================

archivos = {

    "models": Path(
        "dashboards/models.py"
    ),

    "admin": Path(
        "dashboards/admin.py"
    ),

    "permisos": Path(
        "dashboards/permisos.py"
    ),

    "views": Path(
        "dashboards/modulos/funcionarios/views.py"
    ),

    "exportaciones": Path(
        "dashboards/modulos/funcionarios/exportaciones.py"
    ),

}

contenido = {

    nombre: ruta.read_text(
        encoding="utf-8-sig"
    )

    for nombre, ruta in archivos.items()

}


# ==========================================
# FUNCION DE REEMPLAZO SEGURO
# ==========================================

def reemplazar(texto, anterior, nuevo, descripcion):

    if texto.count(anterior) != 1:

        raise RuntimeError(

            f"No se encontro un bloque unico: {descripcion}"

        )

    return texto.replace(

        anterior,

        nuevo,

        1

    )


# ==========================================
# VERIFICAR QUE NO ESTE INSTALADO
# ==========================================

if "puede_ver_contactos = models.BooleanField" in contenido["models"]:

    raise RuntimeError(

        "El permiso de contactos ya existe. "

        "No se realizaron modificaciones."

    )


# ==========================================
# 1. MODELS.PY
# ==========================================

cabecera, modelo_permiso = contenido["models"].split(

    "class PermisoDashboard(models.Model):",

    1

)

modelo_permiso = reemplazar(

    modelo_permiso,

    "    activo = models.BooleanField(",

    """    puede_ver_contactos = models.BooleanField(
        default=False,
        verbose_name='Puede visualizar datos de contacto'
    )

    activo = models.BooleanField(""",

    "Nuevo campo en PermisoDashboard"

)

modelo_permiso = reemplazar(

    modelo_permiso,

    """                name='exportar_requiere_visualizar'
            ),""",

    """                name='exportar_requiere_visualizar'
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(puede_ver_contactos=False)
                    | models.Q(puede_visualizar=True)
                ),
                name='contactos_requiere_visualizar'
            ),""",

    "Restriccion de seguridad de contactos"

)

contenido["models"] = (

    cabecera

    + "class PermisoDashboard(models.Model):"

    + modelo_permiso

)


# ==========================================
# 2. ADMIN.PY
# ==========================================

# Agregar el nuevo campo a:
# CAMPOS_PERMISO
# list_display
# list_filter
# campos_configuracion

contenido["admin"], cantidad = re.subn(

    r"(?m)^([ \t]*)'puede_exportar',[ \t]*$",

    lambda coincidencia: (

        coincidencia.group(0)

        + "\n"

        + coincidencia.group(1)

        + "'puede_ver_contactos',"

    ),

    contenido["admin"]

)

if cantidad != 4:

    raise RuntimeError(

        f"Se esperaban 4 bloques en admin.py; "

        f"se encontraron {cantidad}."

    )


# ==========================================
# VALIDACION ADMINISTRATIVA
# ==========================================

contenido["admin"] = reemplazar(

    contenido["admin"],

    """        # ==================================
        # OBTENER ESTADO ANTERIOR
        # ==================================""",

    """        if (
            obj.puede_ver_contactos
            and not obj.puede_visualizar
        ):

            raise PermissionDenied(
                'No se puede autorizar datos de contacto '
                'sin permiso de visualizacion.'
            )

        # ==================================
        # OBTENER ESTADO ANTERIOR
        # ==================================""",

    "Validacion administrativa"

)


# ==========================================
# INCORPORAR PERMISO EN AUDITORIA
# ==========================================

contenido["admin"] = reemplazar(

    contenido["admin"],

    """            'permiso_exportar': (
                obj.puede_exportar
            ),""",

    """            'permiso_exportar': (
                obj.puede_exportar
            ),
            'permiso_contactos': (
                obj.puede_ver_contactos
            ),""",

    "Detalles del permiso en auditoria"

)


# ==========================================
# 3. PERMISOS.PY
# ==========================================

if "def puede_ver_contactos_dashboard(" in contenido["permisos"]:

    raise RuntimeError(

        "La funcion de permisos ya existe."

    )

contenido["permisos"] += """


# ==========================================
# PERMISO DE VISUALIZACION DE CONTACTOS
# ==========================================

def puede_ver_contactos_dashboard(
    usuario,
    dashboard
):

    if dashboard is None:

        return False

    if not puede_visualizar_dashboard(
        usuario,
        dashboard
    ):

        return False

    if es_administrador(usuario):

        return True

    return PermisoDashboard.objects.filter(

        usuario=usuario,

        dashboard=dashboard,

        activo=True,

        puede_visualizar=True,

        puede_ver_contactos=True,

    ).exists()
"""


# ==========================================
# 4. VIEWS.PY
# ==========================================

contenido["views"] = reemplazar(

    contenido["views"],

    "    obtener_dashboards_autorizados,\n",

    """    obtener_dashboards_autorizados,
    puede_ver_contactos_dashboard,
""",

    "Importacion del permiso de contactos"

)

contenido["views"], cantidad = re.subn(

    r"puede_ver_contactos\s*=\s*"
    r"es_administrador\(\s*request\.user\s*\)",

    """dashboard_contactos = obtener_dashboards_autorizados(
        request.user
    ).filter(
        codigo=configuracion["codigo"]
    ).first()

    puede_ver_contactos = puede_ver_contactos_dashboard(
        request.user,
        dashboard_contactos
    )""",

    contenido["views"]

)

if cantidad != 1:

    raise RuntimeError(

        "No se encontro el control de contactos en views.py."

    )


# ==========================================
# 5. EXPORTACIONES.PY
# ==========================================

contenido["exportaciones"] = reemplazar(

    contenido["exportaciones"],

    "    es_administrador,\n",

    "    puede_ver_contactos_dashboard,\n",

    "Importacion de permisos en reportes"

)

contenido["exportaciones"], cantidad = re.subn(

    r"incluir_contactos\s*=\s*"
    r"es_administrador\(\s*request\.user\s*\)",

    """incluir_contactos = puede_ver_contactos_dashboard(

        request.user,

        dashboard

    )""",

    contenido["exportaciones"]

)

if cantidad != 1:

    raise RuntimeError(

        "No se encontro el permiso de contactos en reportes."

    )


# ==========================================
# VERIFICAR SINTAXIS ANTES DE GUARDAR
# ==========================================

for nombre, codigo in contenido.items():

    ast.parse(

        codigo,

        filename=str(archivos[nombre])

    )

    print(

        f"SINTAXIS CORRECTA: {archivos[nombre]}"

    )


# ==========================================
# CREAR COPIAS DE RESPALDO
# ==========================================

fecha = datetime.now().strftime(

    "%Y%m%d_%H%M%S"

)

respaldo = Path(

    "respaldos_permiso_contactos"

) / fecha

for nombre, ruta in archivos.items():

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
# GUARDAR ARCHIVOS ACTUALIZADOS
# ==========================================

try:

    for nombre, ruta in archivos.items():

        ruta.write_text(

            contenido[nombre],

            encoding="utf-8"

        )

        print(

            f"ACTUALIZADO: {ruta}"

        )

except Exception:

    for nombre, ruta in archivos.items():

        shutil.copy2(

            respaldo / ruta,

            ruta

        )

    raise


print()

print("=" * 60)

print("ACTUALIZACION FINALIZADA CORRECTAMENTE")

print(f"RESPALDO: {respaldo}")

print("=" * 60)
