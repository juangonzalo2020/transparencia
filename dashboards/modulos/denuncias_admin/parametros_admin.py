"""Etiquetas de los parametros de SITPRECO en fichas ya autorizadas."""
from uuid import UUID

from django.db import connection


MAPA_GENERAL = {
    "id_forma_recepcion": ("FORMA_RECEPCION_DENUNCIA", "forma_recepcion_nombre", None),
    "id_forma_presentacion": ("FORMA_PRESENTACION_DENUNCIA", "forma_presentacion_nombre", None),
    "id_estado": ("ESTADO_DENUNCIA", "estado_nombre_catalogo", "estado"),
    "id_estado_admision": ("ESTADO_ADMISION", "estado_admision_nombre_catalogo", "estado_admision"),
    "id_estado_investigacion": ("ESTADO_INVESTIGACION", "estado_investigacion_nombre_catalogo", "estado_investigacion"),
}
DENUNCIANTE = UUID("a044459d-ba7a-448c-acf5-dac8e2ffb388")
DENUNCIADO = UUID("00f7ba7a-6954-4fa9-95dd-7a38e2409c5d")


def uuid_valido(valor):
    try:
        return UUID(str(valor))
    except (ValueError, TypeError, AttributeError):
        return None


def enriquecer_ficha_parametros(ficha):
    # Se usa exclusivamente lo que ya devolvieron las consultas autorizadas.
    # La consulta siguiente no accede a participantes ni denuncias.
    general = ficha["general"]
    participantes = ficha["participantes"]
    actos = ficha["actos"]
    ids = {
        uuid_valido(general.get(campo)) or uuid_valido(general.get(respaldo))
        for campo, (_, _, respaldo) in MAPA_GENERAL.items()
    }
    ids.update(uuid_valido(p.get("id_tipo_participante")) for p in participantes)
    ids.update(uuid_valido(a.get("id_acto")) for a in actos)
    ids.discard(None)
    catalogo = {}
    if ids:
        with connection.cursor() as c:
            c.execute(
                "SELECT id, grupo, nombre FROM sitpreco.catalogo_parametros_admin "
                "WHERE id = ANY(%s::uuid[])",
                [list(ids)],
            )
            catalogo = {(uuid_valido(i), g): n for i, g, n in c.fetchall()}

    def etiqueta(valor, grupo, respaldo=None):
        nombre = catalogo.get((uuid_valido(valor), grupo))
        if nombre:
            return nombre
        if respaldo and not uuid_valido(respaldo):
            return respaldo
        return "Parámetro no identificado" if valor or respaldo else "Sin información"

    for campo, (grupo, destino, respaldo) in MAPA_GENERAL.items():
        general[destino] = etiqueta(
            general.get(campo) or (general.get(respaldo) if respaldo else None),
            grupo, general.get(respaldo) if respaldo else None
        )

    grupos = [
        {"titulo": "Denunciantes", "personas": []},
        {"titulo": "Denunciados", "personas": []},
        {"titulo": "Otros participantes / no clasificados", "personas": []},
    ]
    for persona in participantes:
        valor = persona.get("id_tipo_participante")
        persona["tipo_participante_nombre"] = etiqueta(valor, "TIPO_PARTICIPANTE")
        identificador = uuid_valido(valor)
        indice = 0 if identificador == DENUNCIANTE else 1 if identificador == DENUNCIADO else 2
        grupos[indice]["personas"].append(persona)
    ficha["grupos_participantes"] = [g for g in grupos if g["personas"]]
    for acto in actos:
        acto["tipo_acto_nombre"] = etiqueta(acto.get("id_acto"), "TIPO_ACTO_CORRUPCION")
    enriquecer_areas_admin(general)
    return ficha


def enriquecer_areas_admin(general):
    campos = {
        "id_area_registradora": "area_registradora_nombre",
        "id_area_actual_asignada": "area_asignada_nombre",
    }
    ids = {uuid_valido(general.get(campo)) for campo in campos}
    ids.discard(None)
    catalogo = {}
    if ids:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT id, nombre FROM sitpreco.areas_admin WHERE id = ANY(%s::uuid[])",
                [list(ids)],
            )
            catalogo = {uuid_valido(i): n for i, n in cursor.fetchall()}
    for campo, destino in campos.items():
        valor = general.get(campo)
        general[destino] = (
            catalogo.get(uuid_valido(valor), "Área no identificada")
            if valor else "—"
        )
