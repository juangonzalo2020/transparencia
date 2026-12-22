import json
import requests

from pathlib import Path
from uuid import UUID
from getpass import getpass
from datetime import datetime, timezone
from collections import Counter


URL = (
    "https://sitpreco.s2plus.transparencia.gob.bo"
    "/backend/api/system/entidades"
)

LIMITE = 10000

CARPETA = Path(
    "descarga_entidades_funcionarios"
)

ARCHIVO = CARPETA / "entidades_funcionarios.json"


def convertir_uuid(valor):

    if valor is None or valor == "":
        return None

    return str(UUID(str(valor)))


def transformar_entidad(entidad):

    departamento = entidad.get("departamento") or {}

    if not isinstance(departamento, dict):
        raise ValueError(
            "Estructura de departamento incorrecta."
        )

    id_departamento = convertir_uuid(
        entidad.get("idDepartamento")
    )

    id_departamento_objeto = convertir_uuid(
        departamento.get("id")
    )

    if (
        id_departamento
        and id_departamento_objeto
        and id_departamento != id_departamento_objeto
    ):
        raise ValueError(
            "Identificador de departamento inconsistente."
        )

    id_departamento = (
        id_departamento
        or id_departamento_objeto
    )

    nombre_departamento = departamento.get(
        "nombre"
    )

    if nombre_departamento:

        nombre_departamento = (
            nombre_departamento.strip().upper()
        )

    identificador = convertir_uuid(
        entidad.get("id")
    )

    nombre = str(
        entidad.get("nombre") or ""
    ).strip()

    if not identificador or not nombre:

        raise ValueError(
            "Entidad sin identificador o nombre."
        )

    return {

        "id": identificador,

        "codigo": entidad.get("codigo"),

        "nombre": nombre,

        "sigla": entidad.get("sigla"),

        "estado": entidad.get("estado"),

        "tipo_entidad": entidad.get("tipoEntidad"),

        "nivel_organizacion": entidad.get(
            "nivelOrganizacion"
        ),

        "id_departamento": id_departamento,

        "nombre_departamento": (
            nombre_departamento or None
        ),

        "id_entidad_admin": convertir_uuid(
            entidad.get("idEntidadAdmin")
        ),

    }


def descargar_entidades_por_tipo(token, tipo_entidad):

    entidades = []

    identificadores = set()

    pagina = 1

    total_api = None

    with requests.Session() as sesion:

        sesion.headers.update({

            "Authorization": f"Bearer {token}",

            "Accept": "application/json",

        })

        while True:

            print("=" * 60)

            print(
                f"Consultando pagina {pagina}"
            )

            respuesta = sesion.get(

                URL,

                params={

                    "tipoEntidad": tipo_entidad,

                    "limit": LIMITE,

                    "page": pagina,

                    "order": "-createdAt",

                },

                timeout=180,

                allow_redirects=False,

            )

            if respuesta.status_code != 200:

                raise RuntimeError(
                    f"Error HTTP: {respuesta.status_code}"
                )

            resultado = respuesta.json()

            datos = resultado["datos"]

            total_actual = int(datos["count"])

            registros = datos["rows"]

            if not isinstance(registros, list):

                raise ValueError(
                    "Formato de registros incorrecto."
                )

            if total_api is None:

                total_api = total_actual

                if total_api <= 0:

                    raise RuntimeError(
                        "El catalogo no contiene registros."
                    )

            elif total_actual != total_api:

                raise RuntimeError(
                    "El total cambio durante la descarga."
                )

            print("TOTAL API:", total_api)

            print(
                "REGISTROS RECIBIDOS:",
                len(registros)
            )

            if not registros:
                break

            for registro in registros:

                entidad = transformar_entidad(
                    registro
                )

                identificador = entidad["id"]

                if identificador in identificadores:

                    raise RuntimeError(
                        "Se detectaron entidades repetidas."
                    )

                identificadores.add(
                    identificador
                )

                entidades.append(entidad)

            print(
                "TOTAL ACUMULADO:",
                len(entidades)
            )

            if len(entidades) > total_api:

                raise RuntimeError(
                    "La descarga supera el total informado."
                )

            if len(entidades) == total_api:
                break

            pagina += 1

    if len(entidades) != total_api:

        raise RuntimeError(
            "La descarga esta incompleta."
        )

    return entidades, total_api


def guardar_archivo(entidades, total_api):

    CARPETA.mkdir(

        parents=True,

        exist_ok=True

    )

    resultado = {

        "finalizado": True,

        "fecha_descarga": datetime.now(
            timezone.utc
        ).isoformat(),

        "total_api": total_api,

        "total_descargado": len(entidades),

        "entidades": entidades,

    }

    temporal = ARCHIVO.with_suffix(".tmp")

    with temporal.open(
        "w",
        encoding="utf-8"
    ) as archivo:

        json.dump(

            resultado,

            archivo,

            ensure_ascii=False,

            indent=4

        )

    temporal.replace(ARCHIVO)


def mostrar_resumen(entidades):

    departamentos = Counter()

    con_entidad_admin = 0

    for entidad in entidades:

        departamento = (
            entidad["nombre_departamento"]
            or "SIN DEPARTAMENTO REGISTRADO"
        )

        departamentos[departamento] += 1

        if entidad["id_entidad_admin"]:

            con_entidad_admin += 1

    print("=" * 60)

    print(
        "DESCARGA FINALIZADA CORRECTAMENTE"
    )

    print("=" * 60)

    print(
        "TOTAL ENTIDADES:",
        len(entidades)
    )

    print(
        "CON ID ENTIDAD ADMIN:",
        con_entidad_admin
    )

    print("=" * 60)

    print("ENTIDADES POR DEPARTAMENTO")

    print("=" * 60)

    for departamento, cantidad in sorted(
        departamentos.items()
    ):

        print(
            f"{departamento}: {cantidad}"
        )

    print("=" * 60)

    print(
        "ARCHIVO GENERADO:",
        ARCHIVO
    )

    print("=" * 60)

def descargar_entidades(token):

    tipos_entidad = (
        "ENTIDAD",
        "ENTIDAD_FINANCIERA",
    )

    catalogo = []

    identificadores = set()

    total_general = 0

    for tipo in tipos_entidad:

        print("=" * 60)

        print("DESCARGANDO CATALOGO:", tipo)

        print("=" * 60)

        entidades, total_api = (
            descargar_entidades_por_tipo(
                token,
                tipo
            )
        )

        if total_api <= 0:

            raise RuntimeError(
                f"Catalogo vacio: {tipo}"
            )

        if len(entidades) != total_api:

            raise RuntimeError(
                f"Descarga incompleta: {tipo}"
            )

        for entidad in entidades:

            identificador = entidad["id"]

            if identificador in identificadores:

                raise RuntimeError(
                    "Identificador repetido entre catalogos."
                )

            if entidad.get("tipo_entidad") != tipo:

                raise RuntimeError(
                    f"Tipo de entidad incorrecto: {tipo}"
                )

            identificadores.add(
                identificador
            )

            catalogo.append(entidad)

        total_general += total_api

        print("=" * 60)

        print("CATALOGO VALIDADO:", tipo)

        print("ENTIDADES:", len(entidades))

        print("=" * 60)

    if len(catalogo) != total_general:

        raise RuntimeError(
            "El catalogo completo no supero "
            "la validacion de integridad."
        )

    print("=" * 60)

    print("CATALOGO COMPLETO VALIDADO")

    print("TOTAL ENTIDADES:", total_general)

    print("=" * 60)

    return catalogo, total_general
def main():

    token = getpass(
        "Ingrese el Bearer Token: "
    ).strip()

    if token.lower().startswith("bearer "):

        token = token[7:].strip()

    if not token:

        print("Debe proporcionar un token.")

        return 1

    try:

        entidades, total_api = descargar_entidades(
            token
        )

        guardar_archivo(

            entidades,

            total_api

        )

        mostrar_resumen(entidades)

        return 0

    except requests.RequestException:

        print(
            "ERROR: No fue posible conectar con SITPRECO."
        )

        return 1

    except (ValueError, KeyError, TypeError):

        print(
            "ERROR: Estructura de datos incorrecta."
        )

        return 1

    except RuntimeError as error:

        print("DESCARGA CANCELADA:", error)

        return 1


if __name__ == "__main__":

    raise SystemExit(main())