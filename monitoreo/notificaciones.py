import hashlib

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from monitoreo.models import (
    AlertaSeguridad,
    Criticidad,
    EstadoAlerta,
    DestinatarioNotificacion,
    NotificacionAlerta,
)

from monitoreo.plantillas_correo import construir_asunto


ESTADOS_NOTIFICABLES = (
    EstadoAlerta.NUEVA,
    EstadoAlerta.EN_REVISION,
    EstadoAlerta.EN_ATENCION,
)


CAMPOS_CRITICIDAD = {
    Criticidad.CRITICA: "recibir_criticas",
    Criticidad.ALTA: "recibir_altas",
    Criticidad.MEDIA: "recibir_medias",
    Criticidad.BAJA: "recibir_bajas",
}


def notificaciones_habilitadas():

    return getattr(
        settings,
        "MONITOREO_NOTIFICACIONES_HABILITADAS",
        False,
    ) is True


def normalizar_correo(correo):

    return (correo or "").strip().lower()


def generar_clave_envio(codigo_alerta, correo):

    correo_normalizado = normalizar_correo(correo)

    contenido = (
        f"alerta-seguridad:v1:"
        f"{codigo_alerta}:"
        f"{correo_normalizado}"
    )

    return hashlib.sha256(
        contenido.encode("utf-8")
    ).hexdigest()


def obtener_destinatarios(criticidad):

    campo = CAMPOS_CRITICIDAD.get(criticidad)

    if campo is None:

        return DestinatarioNotificacion.objects.none()

    return (
        DestinatarioNotificacion.objects
        .filter(
            activo=True,
            **{campo: True},
        )
        .order_by("pk")
    )


def construir_resultado(estado, alerta_id):

    return {
        "estado": estado,
        "alerta_id": alerta_id,
        "destinatarios": 0,
        "notificaciones_creadas": 0,
        "notificaciones_duplicadas": 0,
    }


@transaction.atomic
def generar_notificaciones_alerta(alerta_id):

    resultado = construir_resultado(
        "OMITIDA",
        alerta_id,
    )

    # Interruptor global de seguridad.

    if not notificaciones_habilitadas():

        resultado["estado"] = (
            "NOTIFICACIONES_DESHABILITADAS"
        )

        return resultado

    # Obtener y bloquear la regla antes de la alerta.
    # Se conserva el orden de bloqueo del motor.

    referencia = (
        AlertaSeguridad.objects
        .filter(pk=alerta_id)
        .values("regla_id")
        .first()
    )

    if referencia is None:

        resultado["estado"] = "ALERTA_NO_ENCONTRADA"

        return resultado

    from monitoreo.models import ReglaDeteccion

    regla = (
        ReglaDeteccion.objects
        .select_for_update()
        .get(pk=referencia["regla_id"])
    )

    alerta = (
        AlertaSeguridad.objects
        .select_for_update()
        .get(pk=alerta_id)
    )

    if alerta.regla_id != regla.pk:

        resultado["estado"] = "REGLA_MODIFICADA"

        return resultado

    # Verificar configuracion de la regla.

    if not regla.activa:

        resultado["estado"] = "REGLA_INACTIVA"

        return resultado

    if not regla.notificar:

        resultado["estado"] = (
            "NOTIFICACION_REGLA_DESHABILITADA"
        )

        return resultado

    # No generar notificaciones para alertas cerradas.

    if alerta.estado not in ESTADOS_NOTIFICABLES:

        resultado["estado"] = "ALERTA_NO_NOTIFICABLE"

        return resultado

    # Validar criticidad.

    if alerta.criticidad not in Criticidad.values:

        resultado["estado"] = "CRITICIDAD_INVALIDA"

        return resultado

    # Seleccionar destinatarios autorizados.

    destinatarios = list(
        obtener_destinatarios(alerta.criticidad)
        .select_for_update()
    )

    resultado["destinatarios"] = len(destinatarios)

    if not destinatarios:

        resultado["estado"] = "SIN_DESTINATARIOS"

        return resultado

    asunto = construir_asunto(alerta)

    fecha_actual = timezone.now()

    # Generar una notificacion por alerta y correo.

    for destinatario in destinatarios:

        correo = normalizar_correo(
            destinatario.correo
        )

        clave_envio = generar_clave_envio(
            alerta.codigo,
            correo,
        )

        notificacion, creada = (
            NotificacionAlerta.objects.get_or_create(
                clave_envio=clave_envio,
                defaults={
                    "alerta": alerta,
                    "destinatario": correo,
                    "asunto": asunto,
                    "estado": (
                        NotificacionAlerta.Estado.PENDIENTE
                    ),
                    "intentos": 0,
                    "ultimo_error": "",
                    "fecha_proximo_intento": fecha_actual,
                },
            )
        )

        if creada:

            resultado["notificaciones_creadas"] += 1

        else:

            resultado["notificaciones_duplicadas"] += 1

    resultado["estado"] = "EXITOSO"

    return resultado