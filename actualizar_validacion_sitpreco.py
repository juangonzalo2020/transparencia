import ast

from pathlib import Path
from datetime import datetime


# ==========================================
# ARCHIVOS
# ==========================================

archivos = {

    "script": Path(
        "sincronizar_sitpreco.py"
    ),

    "formulario": Path(
        "sincronizacion/forms.py"
    ),

    "plantilla": Path(
        "templates/sincronizacion/inicio.html"
    ),

}


contenidos = {

    clave: ruta.read_text(
        encoding="utf-8-sig"
    )

    for clave, ruta in archivos.items()

}


# ==========================================
# REEMPLAZO CONTROLADO
# ==========================================

def reemplazar(contenido, anterior, nuevo):

    if contenido.count(anterior) != 1:

        raise RuntimeError(
            "No se encontro exactamente un bloque: "
            + anterior[:100]
        )

    return contenido.replace(
        anterior,
        nuevo,
        1
    )


# ==========================================
# ACTUALIZAR CONFIGURACION
# ==========================================

contenidos["script"] = reemplazar(

    contenidos["script"],

    "DIFERENCIA_CONOCIDA_PUBLICOS = 1016",

    "DESFASE_MAXIMO_CONTADOR_PUBLICOS = 1"

)


# ==========================================
# VALIDACION DINAMICA
# ==========================================

anterior = '''        diferencia_autorizada = (
            permitir_diferencia
            and not financiero
            and faltantes == DIFERENCIA_CONOCIDA_PUBLICOS
        )'''


nuevo = '''        diferencia_autorizada = False

        if not financiero:

            filas_left_join = 0

            for usuario in usuarios.values():

                identificadores_roles = set()

                for rol in usuario["roles"]:

                    try:

                        id_rol = str(
                            UUID(str(rol["id"]))
                        )

                    except (
                        KeyError,
                        ValueError,
                        TypeError
                    ):

                        raise ErrorSincronizacion(
                            "Identificador de rol incorrecto."
                        ) from None

                    if id_rol in identificadores_roles:

                        raise ErrorSincronizacion(
                            "Se encontraron relaciones de roles duplicadas."
                        )

                    identificadores_roles.add(
                        id_rol
                    )

                filas_left_join += max(
                    1,
                    len(identificadores_roles)
                )

            exceso_por_roles = (
                filas_left_join - len(usuarios)
            )

            desfase_contador = (
                total_api - filas_left_join
            )

            logger.info(
                "VALIDACION DINAMICA DEL CONTADOR PUBLICOS"
            )

            logger.info(
                "Usuarios unicos: %s",
                len(usuarios)
            )

            logger.info(
                "Total simulando LEFT JOIN: %s",
                filas_left_join
            )

            logger.info(
                "Filas adicionales por roles: %s",
                exceso_por_roles
            )

            logger.info(
                "Diferencia residual del contador: %s",
                desfase_contador
            )

            diferencia_autorizada = (

                permitir_diferencia

                and exceso_por_roles > 0

                and 0 <= desfase_contador
                <= DESFASE_MAXIMO_CONTADOR_PUBLICOS

            )'''


contenidos["script"] = reemplazar(

    contenidos["script"],

    anterior,

    nuevo

)


# ==========================================
# ACTUALIZAR AYUDA DEL COMANDO
# ==========================================

contenidos["script"] = reemplazar(

    contenidos["script"],

    '''            "Autoriza la diferencia conocida "
            "de 1016 registros publicos."''',

    '''            "Autoriza diferencias del contador "
            "compatibles con las relaciones de roles."'''

)


# ==========================================
# ACTUALIZAR FORMULARIO
# ==========================================

contenidos["formulario"] = reemplazar(

    contenidos["formulario"],

    '''            "Autorizar la diferencia conocida "
            "del contador de funcionarios públicos"''',

    '''            "Autorizar la diferencia del contador "
            "compatible con las relaciones de roles"'''

)


# ==========================================
# ACTUALIZAR PLANTILLA
# ==========================================

contenidos["plantilla"] = reemplazar(

    contenidos["plantilla"],

    '''                Esta autorización únicamente permite
                la diferencia de 1.016 registros públicos
                previamente identificada en el contador
                de la API. Las demás validaciones
                permanecen activas.''',

    '''                Esta autorización permite diferencias
                del contador de funcionarios públicos
                compatibles con las relaciones de roles,
                con un desfase residual máximo de un registro.
                Las demás validaciones permanecen activas.'''

)


# ==========================================
# VALIDAR SINTAXIS
# ==========================================

for clave, ruta in archivos.items():

    if ruta.suffix == ".py":

        ast.parse(
            contenidos[clave]
        )

        print(
            f"SINTAXIS CORRECTA: {ruta}"
        )


# ==========================================
# CREAR RESPALDOS
# ==========================================

respaldo = (

    Path("respaldos_validacion_sitpreco")

    / datetime.now().strftime(
        "%Y%m%d_%H%M%S"
    )

)


for clave, ruta in archivos.items():

    destino = respaldo / ruta

    destino.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    destino.write_bytes(
        ruta.read_bytes()
    )


# ==========================================
# GUARDAR CAMBIOS
# ==========================================

for clave, ruta in archivos.items():

    ruta.write_text(

        contenidos[clave],

        encoding="utf-8"

    )

    print(
        f"ACTUALIZADO: {ruta}"
    )


print("=" * 60)

print(
    "VALIDACION DINAMICA IMPLEMENTADA CORRECTAMENTE"
)

print("=" * 60)

print(
    "RESPALDO:",
    respaldo
)