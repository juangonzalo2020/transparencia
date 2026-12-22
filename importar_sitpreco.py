import json
from pathlib import Path
from datetime import datetime, date
from uuid import UUID

from django.db import connection, transaction
from psycopg.types.json import Jsonb


ARCHIVOS = [
    (
        Path("descarga_sitpreco/usuarios_sitpreco.json"),
        False
    ),
    (
        Path("descarga_financieros/usuarios_financieros.json"),
        True
    )
]

TAMANO_LOTE = 2000


# ==========================================
# FUNCIONES DE CONVERSION
# ==========================================

def convertir_uuid(valor):

    if valor in (None, ""):
        return None

    return UUID(str(valor))


def convertir_fecha(valor):

    if not valor:
        return None

    try:
        return date.fromisoformat(valor)

    except ValueError:

        return datetime.strptime(
            valor,
            "%d-%m-%Y"
        ).date()


def convertir_fecha_hora(valor):

    if not valor:
        return None

    try:

        return datetime.strptime(
            valor,
            "%d-%m-%Y %H:%M:%S"
        )

    except ValueError:

        return datetime.fromisoformat(
            valor.replace("Z", "+00:00")
        )


# ==========================================
# INSERCION Y ACTUALIZACION MASIVA
# ==========================================

def guardar_lote(cursor, tabla, registros):

    if not registros:
        return

    columnas = list(registros[0].keys())

    campos = ", ".join(columnas)

    marcadores = ", ".join(
        ["%s"] * len(columnas)
    )

    actualizaciones = ", ".join(
        f"{columna} = EXCLUDED.{columna}"
        for columna in columnas
        if columna != "id"
    )

    sql = f"""
        INSERT INTO sitpreco.{tabla}
        ({campos})
        VALUES ({marcadores})

        ON CONFLICT (id)
        DO UPDATE SET
        {actualizaciones}
    """

    valores = [
        tuple(registro[columna] for columna in columnas)
        for registro in registros
    ]

    cursor.executemany(sql, valores)


# ==========================================
# PREPARAR ENTIDAD
# ==========================================

def preparar_entidad(entidad):

    return {

        "id": convertir_uuid(entidad["id"]),

        "codigo": (
            str(entidad["codigo"])
            if entidad.get("codigo") is not None
            else None
        ),

        "nombre": entidad["nombre"],
        "sigla": entidad.get("sigla"),
        "descripcion": entidad.get("descripcion"),
        "tipo_entidad": entidad.get("tipoEntidad"),
        "direccion": entidad.get("direccion"),
        "correo_electronico": entidad.get("email"),
        "telefono": entidad.get("telefono"),
        "pagina_web": entidad.get("web"),
        "estado": entidad.get("estado"),

        "id_departamento": convertir_uuid(
            entidad.get("idDepartamento")
        ),

        "id_entidad_padre": convertir_uuid(
            entidad.get("idEntidad")
        ),

        "nivel": entidad.get("nivel"),

        "datos_adicionales": Jsonb(entidad)

    }


# ==========================================
# PREPARAR USUARIO
# ==========================================

def preparar_usuario(usuario):

    return {

        "id": convertir_uuid(usuario["id"]),

        "id_entidad": convertir_uuid(
            usuario.get("idEntidad")
        ),

        "id_cargo": convertir_uuid(
            usuario.get("idCargo")
        ),

        "id_usuario_admin": convertir_uuid(
            usuario.get("idUsuarioAdmin")
        ),

        "nombres": usuario.get("nombres"),

        "primer_apellido": usuario.get(
            "primerApellido"
        ),

        "segundo_apellido": usuario.get(
            "segundoApellido"
        ),

        "tipo_documento": usuario.get(
            "tipoDocumento"
        ),

        "numero_documento": usuario.get(
            "numeroDocumento"
        ),

        "fecha_nacimiento": convertir_fecha(
            usuario.get("fechaNacimiento")
        ),

        "cargo": usuario.get("cargo"),

        "correo_electronico": usuario.get(
            "correoElectronico"
        ),

        "celular": usuario.get("celular"),
        "telefono": usuario.get("telefono"),

        "usuario": usuario.get("usuario"),
        "estado": usuario.get("estado"),

        "es_usuario_financiero": usuario[
            "esUsuarioFinanciero"
        ],

        "foto": Jsonb(usuario.get("foto")),

        "grupos": Jsonb(
            usuario.get("usuarioGrupo", [])
        ),

        "fecha_registro": convertir_fecha_hora(
            usuario.get("createdAt")
        )

    }


# ==========================================
# PREPARAR ROL
# ==========================================

def preparar_rol(rol):

    return {

        "id": convertir_uuid(rol["id"]),

        "id_entidad": convertir_uuid(
            rol.get("idEntidad")
        ),

        "nombre": rol["nombre"],
        "descripcion": rol.get("descripcion"),
        "estado": rol.get("estado"),
        "ciudadano": rol.get("ciudadano"),

        "datos_adicionales": Jsonb(rol)

    }


# ==========================================
# PROCESAMIENTO DE ARCHIVOS
# ==========================================

def importar():

    if connection.settings_dict["NAME"] != "dashboard_db":

        raise RuntimeError(
            "La base de datos configurada no es dashboard_db."
        )

    for ruta, _ in ARCHIVOS:

        if not ruta.exists():

            raise FileNotFoundError(
                f"No existe el archivo: {ruta}"
            )

    total_importado = 0
    usuarios_vistos = set()

    with transaction.atomic():

        with connection.cursor() as cursor:

            for ruta, financiero in ARCHIVOS:

                print("\n" + "=" * 60)
                print(f"Procesando: {ruta}")
                print("=" * 60)

                with ruta.open(
                    encoding="utf-8-sig"
                ) as archivo:

                    contenido = json.load(archivo)

                usuarios = contenido["datos"]["rows"]

                total = len(usuarios)

                print(f"Registros disponibles: {total}")

                if contenido.get("finalizado") is not True:

                    print(
                        "ADVERTENCIA: el archivo de origen "
                        "corresponde a una descarga incompleta."
                    )

                for inicio in range(0, total, TAMANO_LOTE):

                    lote = usuarios[
                        inicio:inicio + TAMANO_LOTE
                    ]

                    entidades_lote = {}
                    roles_lote = {}
                    usuarios_lote = []
                    relaciones_lote = set()

                    for usuario in lote:

                        id_usuario = convertir_uuid(
                            usuario["id"]
                        )

                        if id_usuario in usuarios_vistos:

                            raise RuntimeError(
                                "Se detectó un UUID de usuario "
                                "duplicado entre los registros."
                            )

                        usuarios_vistos.add(id_usuario)

                        if (
                            usuario["esUsuarioFinanciero"]
                            is not financiero
                        ):

                            raise RuntimeError(
                                "Usuario incompatible con "
                                "el tipo de archivo."
                            )

                        entidad = usuario.get("entidad")

                        if entidad:

                            registro_entidad = preparar_entidad(
                                entidad
                            )

                            entidades_lote[
                                registro_entidad["id"]
                            ] = registro_entidad

                        usuarios_lote.append(
                            preparar_usuario(usuario)
                        )

                        roles_usuario = usuario["roles"]

                        if not isinstance(roles_usuario, list):

                            raise ValueError(
                                "Formato incorrecto de roles."
                            )

                        for rol in roles_usuario:

                            registro_rol = preparar_rol(rol)

                            id_rol = registro_rol["id"]

                            roles_lote[id_rol] = registro_rol

                            relaciones_lote.add(
                                (id_usuario, id_rol)
                            )

                    # Importar entidades

                    guardar_lote(
                        cursor,
                        "entidades",
                        list(entidades_lote.values())
                    )

                    # Importar usuarios

                    guardar_lote(
                        cursor,
                        "usuarios",
                        usuarios_lote
                    )

                    # Importar roles

                    guardar_lote(
                        cursor,
                        "roles",
                        list(roles_lote.values())
                    )

                    # Actualizar roles de los usuarios del lote

                    ids_lote = [
                        registro["id"]
                        for registro in usuarios_lote
                    ]

                    cursor.execute(
                        """
                        DELETE FROM sitpreco.usuario_roles
                        WHERE id_usuario = ANY(%s::uuid[])
                        """,
                        [ids_lote]
                    )

                    if relaciones_lote:

                        cursor.executemany(
                            """
                            INSERT INTO sitpreco.usuario_roles
                                (id_usuario, id_rol)
                            VALUES (%s, %s)
                            ON CONFLICT DO NOTHING
                            """,
                            list(relaciones_lote)
                        )

                    total_importado += len(lote)

                    print(
                        f"Procesados: "
                        f"{min(inicio + len(lote), total)}"
                        f" de {total}"
                    )

                del usuarios
                del contenido

    print("\n" + "=" * 60)
    print("IMPORTACION FINALIZADA CORRECTAMENTE")
    print("=" * 60)

    print(f"Usuarios importados: {total_importado}")


importar()