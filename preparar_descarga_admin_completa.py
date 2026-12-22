import ast

from pathlib import Path


origen = Path(
    "descargar_denuncias_admin.py"
)

destino = Path(
    "descargar_denuncias_admin_completa.py"
)

contenido = origen.read_text(
    encoding="utf-8-sig"
)


def reemplazar(anterior, nuevo):

    global contenido

    if contenido.count(anterior) != 1:

        raise RuntimeError(
            "No se encontro el bloque: "
            + anterior[:100]
        )

    contenido = contenido.replace(
        anterior,
        nuevo,
        1
    )


# ==========================================
# DIRECTORIO PARA INFORMACION RESTRINGIDA
# ==========================================

reemplazar(

    'CARPETA = Path("descarga_denuncias_admin")',

    'CARPETA = Path.home() / "sitpreco_admin_restringido"'

)


reemplazar(

    'ARCHIVO = CARPETA / "denuncias_admin.json"',

    'ARCHIVO = CARPETA / "denuncias_admin_completa.json"'

)


# ==========================================
# INCORPORAR LOS CAMPOS ADICIONALES
# ==========================================

reemplazar(

    '''    "idEstadoInvestigacion",

)''',

    '''    "idEstadoInvestigacion",

    # FECHAS DE CONTROL
    "deletedAt",

    # RELACIONES
    "idDenunciaOrginadora",
    "idUsuarioActualAsignado",

    # INFORMACION DE LA DENUNCIA
    "denominacion",
    "hechoDenunciado",
    "justificacionSiiarbe",
    "hechoGeneradorSiiarbe",
    "codigoDenunciaLinea",

    # USUARIOS DE CONTROL
    "userCreated",
    "userUpdated",
    "userDeleted",

    # ESTADOS ORIGINALES
    "estado",
    "estadoAdmision",
    "estadoInvestigacion",

    # REGISTROS RELACIONADOS
    "participantes",
    "actos",
    "presuntosHechos",

)'''

)


# ==========================================
# CONSERVAR LOS OBJETOS DE ESTADOS
# ==========================================

reemplazar(

    'registro["estado"] = obtener_nombre(',

    'registro["estado_nombre"] = obtener_nombre('

)


# ==========================================
# VALIDAR Y GUARDAR EL NUEVO SCRIPT
# ==========================================

ast.parse(contenido)

destino.write_text(

    contenido,

    encoding="utf-8"

)

print("=" * 60)

print("SCRIPT COMPLETO GENERADO CORRECTAMENTE")

print("=" * 60)

print("Archivo:", destino)

print("Se conserva el descargador anterior.")