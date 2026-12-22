from dataclasses import dataclass
from urllib.parse import urlsplit

from django.conf import settings
from django.core.exceptions import ValidationError
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from monitoreo.models import Criticidad, EstadoAlerta


PLANTILLA_HTML = "monitoreo/correos/alerta_seguridad.html"

PLANTILLA_TEXTO = "monitoreo/correos/alerta_seguridad.txt"

HOST_INSTITUCIONAL = "portal-estadistico.presidencia.gob.bo"


@dataclass(frozen=True)
class CorreoAlerta:

    asunto: str
    contenido_texto: str
    contenido_html: str
    url_alerta: str


def obtener_url_base():

    url_base = getattr(
        settings,
        "MONITOREO_URL_BASE",
        "",
    ).strip().rstrip("/")

    try:
        componentes = urlsplit(url_base)

        if (
            componentes.scheme != "https"
            or componentes.hostname != HOST_INSTITUCIONAL
            or componentes.username is not None
            or componentes.password is not None
            or componentes.port not in (None, 443)
            or componentes.query
            or componentes.fragment
            or componentes.path
        ):
            raise ValueError("URL no autorizada")

    except ValueError as error:

        raise ValidationError(
            "La URL institucional de monitoreo no es valida."
        ) from error

    return url_base


def construir_url_alerta(alerta):

    ruta = reverse(
        "monitoreo:detalle",
        kwargs={
            "codigo": alerta.codigo,
        },
    )

    return f"{obtener_url_base()}{ruta}"


def construir_contexto_correo(alerta):

    if alerta.criticidad not in Criticidad.values:

        raise ValidationError(
            "La criticidad de la alerta no es valida."
        )

    if alerta.estado not in EstadoAlerta.values:

        raise ValidationError(
            "El estado de la alerta no es valido."
        )

    if (
        alerta.fecha_deteccion is None
        or timezone.is_naive(alerta.fecha_deteccion)
    ):

        raise ValidationError(
            "La fecha de deteccion no es valida."
        )

    fecha_local = timezone.localtime(
        alerta.fecha_deteccion
    )

    return {
        "codigo_alerta": str(alerta.codigo),

        "fecha_deteccion": fecha_local,

        "criticidad": alerta.criticidad,

        "criticidad_nombre": str(
            Criticidad(alerta.criticidad).label
        ),

        "estado_nombre": str(
            EstadoAlerta(alerta.estado).label
        ),

        "url_alerta": construir_url_alerta(alerta),

        "anio": fecha_local.year,
    }


def construir_asunto(alerta):

    if alerta.criticidad not in Criticidad.values:

        raise ValidationError(
            "La criticidad de la alerta no es valida."
        )

    criticidad = str(
        Criticidad(alerta.criticidad).label
    ).upper()

    return (
        f"[Plataforma BI] Alerta de seguridad - "
        f"{criticidad}"
    )


def renderizar_correo_alerta(alerta):

    contexto = construir_contexto_correo(alerta)

    asunto = construir_asunto(alerta)

    contenido_texto = render_to_string(
        PLANTILLA_TEXTO,
        contexto,
    ).strip()

    contenido_html = render_to_string(
        PLANTILLA_HTML,
        contexto,
    ).strip()

    if not contenido_texto or not contenido_html:

        raise ValidationError(
            "No se pudo generar el contenido del correo."
        )

    return CorreoAlerta(
        asunto=asunto,
        contenido_texto=contenido_texto,
        contenido_html=contenido_html,
        url_alerta=contexto["url_alerta"],
    )