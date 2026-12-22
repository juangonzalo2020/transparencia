import logging
import smtplib
from datetime import timedelta

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import connection, transaction
from django.db.models import Q
from django.utils import timezone

from monitoreo.models import (
    AlertaSeguridad,
    ReglaDeteccion,
    DestinatarioNotificacion,
    NotificacionAlerta,
)

from monitoreo.constantes import (
    MAXIMO_INTENTOS_NOTIFICACION,
    INTERVALOS_REINTENTO_MINUTOS,
)

from monitoreo.notificaciones import (
    notificaciones_habilitadas,
    normalizar_correo,
    ESTADOS_NOTIFICABLES,
)

from monitoreo.plantillas_correo import (
    renderizar_correo_alerta,
)


# ==========================================
# CONFIGURACION DEL SERVICIO
# ==========================================

logger = logging.getLogger(__name__)

Estado = NotificacionAlerta.Estado

MAXIMO_LOTE_ENVIO = 50

RECUPERACION_MINUTOS = 15


# ==========================================
# AUTORIZACION DEL ENVIO AUTOMATICO
# ==========================================

def envio_automatico_autorizado():

    if not notificaciones_habilitadas():
        return False

    if getattr(
        settings,
        "MONITOREO_SMTP_INSTITUCIONAL_AUTORIZADO",
        False,
    ) is not True:
        return False

    servidor = str(
        getattr(settings, "EMAIL_HOST", "")
    ).strip().lower()

    return bool(
        servidor
        and servidor != "smtp.gmail.com"
    )


# ==========================================
# RESULTADOS DEL PROCESAMIENTO
# ==========================================

def construir_resultado(
    estado,
    notificacion_id=None
):

    return {
        "estado": estado,
        "notificacion_id": notificacion_id,
    }


# ==========================================
# CANCELAR NOTIFICACION
# ==========================================

def cancelar_notificacion(
    notificacion,
    motivo
):

    notificacion.estado = Estado.CANCELADA

    notificacion.ultimo_error = motivo

    notificacion.fecha_proximo_intento = None

    notificacion.save(update_fields=[
        "estado",
        "ultimo_error",
        "fecha_proximo_intento",
    ])

    return construir_resultado(
        Estado.CANCELADA,
        notificacion.pk,
    )


# ==========================================
# VALIDACIONES DEL PROCESAMIENTO
# ==========================================

def validar_limite(limite):

    if (
        type(limite) is not int
        or not 1 <= limite <= MAXIMO_LOTE_ENVIO
    ):

        raise ValueError(
            "Limite de procesamiento no valido."
        )


def verificar_fuera_transaccion():

    if (
        connection.in_atomic_block
        or not connection.get_autocommit()
    ):

        raise RuntimeError(
            "El envio debe ejecutarse "
            "fuera de una transaccion."
        )


# ==========================================
# PREPARAR NOTIFICACION
# ==========================================

@transaction.atomic
def preparar_notificacion(notificacion_id):

    if not envio_automatico_autorizado():

        return construir_resultado(
            "ENVIO_DESHABILITADO",
            notificacion_id,
        ), None

    referencia = (
        NotificacionAlerta.objects
        .filter(pk=notificacion_id)
        .values(
            "alerta_id",
            "alerta__regla_id",
        )
        .first()
    )

    if referencia is None:

        return construir_resultado(
            "NO_ENCONTRADA",
            notificacion_id,
        ), None

    # Orden de bloqueo:
    # regla, alerta, destinatario, notificacion.

    regla = (
        ReglaDeteccion.objects
        .select_for_update()
        .get(
            pk=referencia["alerta__regla_id"]
        )
    )

    alerta = (
        AlertaSeguridad.objects
        .select_for_update()
        .get(
            pk=referencia["alerta_id"]
        )
    )

    if alerta.regla_id != regla.pk:

        return construir_resultado(
            "REGLA_MODIFICADA",
            notificacion_id,
        ), None

    correo = (
        NotificacionAlerta.objects
        .filter(pk=notificacion_id)
        .values_list(
            "destinatario",
            flat=True
        )
        .get()
    )

    destinatario = (
        DestinatarioNotificacion.objects
        .select_for_update()
        .filter(
            correo__iexact=normalizar_correo(
                correo
            )
        )
        .first()
    )

    notificacion = (
        NotificacionAlerta.objects
        .select_for_update()
        .get(pk=notificacion_id)
    )

    # Evitar procesamiento simultaneo.

    if notificacion.estado != Estado.PENDIENTE:

        return construir_resultado(
            "ESTADO_NO_PROCESABLE",
            notificacion_id,
        ), None

    if (
        notificacion.alerta_id != alerta.pk

        or normalizar_correo(
            notificacion.destinatario
        ) != normalizar_correo(correo)
    ):

        return construir_resultado(
            "NOTIFICACION_MODIFICADA",
            notificacion_id,
        ), None

    ahora = timezone.now()

    # Respetar la fecha del proximo intento.

    if (
        notificacion.fecha_proximo_intento

        and notificacion.fecha_proximo_intento > ahora
    ):

        return construir_resultado(
            "NO_PROGRAMADA",
            notificacion_id,
        ), None

    # Verificar autorizaciones vigentes.

    if not regla.activa or not regla.notificar:

        return cancelar_notificacion(
            notificacion,
            "REGLA_NO_AUTORIZADA",
        ), None

    if alerta.estado not in ESTADOS_NOTIFICABLES:

        return cancelar_notificacion(
            notificacion,
            "ALERTA_CERRADA",
        ), None

    if destinatario is None:

        return cancelar_notificacion(
            notificacion,
            "DESTINATARIO_NO_REGISTRADO",
        ), None

    if not destinatario.acepta_criticidad(
        alerta.criticidad
    ):

        return cancelar_notificacion(
            notificacion,
            "DESTINATARIO_NO_AUTORIZADO",
        ), None

    # Impedir intentos adicionales al limite.

    if (
        notificacion.intentos
        >= MAXIMO_INTENTOS_NOTIFICACION
    ):

        notificacion.estado = Estado.FALLIDA

        notificacion.ultimo_error = (
            "MAXIMO_INTENTOS_ALCANZADO"
        )

        notificacion.fecha_proximo_intento = None

        notificacion.save(update_fields=[
            "estado",
            "ultimo_error",
            "fecha_proximo_intento",
        ])

        return construir_resultado(
            Estado.FALLIDA,
            notificacion_id,
        ), None

    # Renderizar informacion permitida.

    correo_renderizado = renderizar_correo_alerta(
        alerta
    )

    # Reservar la notificacion.

    notificacion.estado = Estado.PROCESANDO

    notificacion.intentos += 1

    notificacion.fecha_ultimo_intento = ahora

    notificacion.fecha_proximo_intento = None

    notificacion.ultimo_error = ""

    notificacion.asunto = correo_renderizado.asunto

    notificacion.save(update_fields=[
        "estado",
        "intentos",
        "fecha_ultimo_intento",
        "fecha_proximo_intento",
        "ultimo_error",
        "asunto",
    ])

    datos_envio = {

        "notificacion_id": notificacion.pk,

        "intento": notificacion.intentos,

        "destinatario": notificacion.destinatario,

        "asunto": correo_renderizado.asunto,

        "contenido_texto": (
            correo_renderizado.contenido_texto
        ),

        "contenido_html": (
            correo_renderizado.contenido_html
        ),

    }

    return construir_resultado(
        Estado.PROCESANDO,
        notificacion.pk,
    ), datos_envio


# ==========================================
# CLASIFICACION DE ERRORES SMTP
# ==========================================

def es_codigo_temporal(codigo):

    return (
        type(codigo) is int
        and 400 <= codigo <= 499
    )


def clasificar_error_envio(error):

    # No almacenar mensajes originales del servidor.
    # Retornar solamente codigo interno y reintento.

    if isinstance(
        error,
        smtplib.SMTPAuthenticationError,
    ):

        return (
            "SMTP_AUTENTICACION_FALLIDA",
            False,
        )

    if isinstance(
        error,
        smtplib.SMTPRecipientsRefused,
    ):

        respuestas = list(
            error.recipients.values()
        )

        temporal = bool(respuestas) and all(

            isinstance(r, (tuple, list))

            and len(r) >= 1

            and es_codigo_temporal(r[0])

            for r in respuestas
        )

        return (
            "SMTP_DESTINATARIO_RECHAZADO",
            temporal,
        )

    tipos = (

        (
            smtplib.SMTPSenderRefused,
            "SMTP_REMITENTE_RECHAZADO",
        ),

        (
            smtplib.SMTPDataError,
            "SMTP_DATOS_RECHAZADOS",
        ),

        (
            smtplib.SMTPConnectError,
            "SMTP_CONEXION_RECHAZADA",
        ),

        (
            smtplib.SMTPHeloError,
            "SMTP_SALUDO_RECHAZADO",
        ),

    )

    for clase, codigo in tipos:

        if isinstance(error, clase):

            return (
                codigo,
                es_codigo_temporal(
                    error.smtp_code
                ),
            )

    # Resultado incierto: no reenviar automaticamente.

    if isinstance(error, TimeoutError):

        return (
            "SMTP_TIEMPO_AGOTADO",
            False,
        )

    if isinstance(
        error,
        smtplib.SMTPServerDisconnected,
    ):

        return (
            "SMTP_CONEXION_INTERRUMPIDA",
            False,
        )

    if isinstance(
        error,
        smtplib.SMTPException
    ):

        return (
            "SMTP_ERROR_PROTOCOLO",
            False,
        )

    if isinstance(error, OSError):

        return (
            "SMTP_ERROR_CONEXION",
            False,
        )

    return (
        "ERROR_ENVIO_CORREO",
        False,
    )


def obtener_error_envio(error):

    return clasificar_error_envio(error)[0]


# ==========================================
# CALCULAR PROXIMO INTENTO
# ==========================================

def obtener_fecha_reintento(
    intento,
    ahora=None
):

    if (
        type(intento) is not int

        or not 1 <= intento < MAXIMO_INTENTOS_NOTIFICACION
    ):

        return None

    indice = intento - 1

    if indice >= len(
        INTERVALOS_REINTENTO_MINUTOS
    ):

        return None

    if ahora is None:

        ahora = timezone.now()

    minutos = INTERVALOS_REINTENTO_MINUTOS[
        indice
    ]

    return ahora + timedelta(
        minutes=minutos
    )


# ==========================================
# FINALIZAR NOTIFICACION
# ==========================================

@transaction.atomic
def finalizar_notificacion(
    notificacion_id,
    intento,
    enviada,
    error="",
    reintentable=False,
):

    notificacion = (
        NotificacionAlerta.objects
        .select_for_update()
        .get(pk=notificacion_id)
    )

    if (
        notificacion.estado != Estado.PROCESANDO

        or notificacion.intentos != intento
    ):

        return construir_resultado(
            "PROCESAMIENTO_MODIFICADO",
            notificacion_id,
        )

    ahora = timezone.now()

    notificacion.fecha_proximo_intento = None

    if enviada:

        notificacion.estado = Estado.ENVIADA

        notificacion.fecha_envio = ahora

        notificacion.ultimo_error = ""

    else:

        notificacion.fecha_envio = None

        notificacion.ultimo_error = error[:250]

        proximo = (

            obtener_fecha_reintento(
                intento,
                ahora,
            )

            if reintentable

            else None

        )

        if proximo is not None:

            notificacion.estado = Estado.PENDIENTE

            notificacion.fecha_proximo_intento = proximo

        else:

            notificacion.estado = Estado.FALLIDA

    notificacion.save(update_fields=[
        "estado",
        "fecha_envio",
        "ultimo_error",
        "fecha_proximo_intento",
    ])

    return construir_resultado(
        notificacion.estado,
        notificacion.pk,
    )


# ==========================================
# RECUPERAR NOTIFICACIONES INTERRUMPIDAS
# ==========================================

@transaction.atomic
def recuperar_notificaciones_interrumpidas(
    limite=50
):

    validar_limite(limite)

    if not envio_automatico_autorizado():

        return 0

    corte = timezone.now() - timedelta(
        minutes=RECUPERACION_MINUTOS
    )

    registros = list(

        NotificacionAlerta.objects

        .select_for_update(
            skip_locked=True
        )

        .filter(
            estado=Estado.PROCESANDO
        )

        .filter(

            Q(
                fecha_ultimo_intento__isnull=True
            )

            | Q(
                fecha_ultimo_intento__lte=corte
            )

        )

        .order_by(
            "fecha_ultimo_intento",
            "pk",
        )[:limite]

    )

    for notificacion in registros:

        # El servidor SMTP pudo aceptar el mensaje
        # antes de producirse la interrupcion.
        # No reenviar automaticamente.

        notificacion.estado = Estado.FALLIDA

        notificacion.fecha_envio = None

        notificacion.fecha_proximo_intento = None

        notificacion.ultimo_error = (
            "RESULTADO_ENVIO_INCIERTO"
        )

        notificacion.save(update_fields=[
            "estado",
            "fecha_envio",
            "fecha_proximo_intento",
            "ultimo_error",
        ])

    return len(registros)


# ==========================================
# PROCESAR NOTIFICACION INDIVIDUAL
# ==========================================

def procesar_notificacion(notificacion_id):

    verificar_fuera_transaccion()

    resultado, datos = preparar_notificacion(
        notificacion_id
    )

    if datos is None:

        return resultado

    # La reserva ya fue confirmada en PostgreSQL.

    try:

        mensaje = EmailMultiAlternatives(

            subject=datos["asunto"],

            body=datos["contenido_texto"],

            from_email=settings.DEFAULT_FROM_EMAIL,

            to=[datos["destinatario"]],

        )

        mensaje.attach_alternative(

            datos["contenido_html"],

            "text/html",

        )

        cantidad = mensaje.send(
            fail_silently=False
        )

    except Exception as error:

        codigo, reintentable = clasificar_error_envio(
            error
        )

        logger.warning(

            "Fallo de notificacion %s: %s",

            notificacion_id,

            codigo,

        )

        return finalizar_notificacion(

            notificacion_id=notificacion_id,

            intento=datos["intento"],

            enviada=False,

            error=codigo,

            reintentable=reintentable,

        )

    return finalizar_notificacion(

        notificacion_id=notificacion_id,

        intento=datos["intento"],

        enviada=(cantidad == 1),

        error=(

            ""

            if cantidad == 1

            else "SMTP_ENVIO_NO_CONFIRMADO"

        ),

    )


# ==========================================
# PROCESAMIENTO DE NOTIFICACIONES PENDIENTES
# ==========================================

def procesar_notificaciones_pendientes(
    limite=50
):

    verificar_fuera_transaccion()

    validar_limite(limite)

    resultado = {

        "estado": "EXITOSO",

        "consultadas": 0,

        "enviadas": 0,

        "fallidas": 0,

        "canceladas": 0,

        "omitidas": 0,

        "errores": 0,

        "reprogramadas": 0,

        "recuperadas": 0,

    }

    if not envio_automatico_autorizado():

        resultado["estado"] = "ENVIO_DESHABILITADO"

        return resultado

    # Recuperar procesamientos abandonados.

    resultado["recuperadas"] = (
        recuperar_notificaciones_interrumpidas(
            limite
        )
    )

    ahora = timezone.now()

    identificadores = list(

        NotificacionAlerta.objects

        .filter(
            estado=Estado.PENDIENTE
        )

        .filter(

            Q(
                fecha_proximo_intento__isnull=True
            )

            | Q(
                fecha_proximo_intento__lte=ahora
            )

        )

        .order_by(
            "fecha_creacion",
            "pk",
        )

        .values_list(
            "pk",
            flat=True,
        )[:limite]

    )

    resultado["consultadas"] = len(
        identificadores
    )

    for notificacion_id in identificadores:

        try:

            estado = procesar_notificacion(
                notificacion_id
            )["estado"]

            if estado == Estado.ENVIADA:

                resultado["enviadas"] += 1

            elif estado == Estado.FALLIDA:

                resultado["fallidas"] += 1

            elif estado == Estado.CANCELADA:

                resultado["canceladas"] += 1

            elif estado == Estado.PENDIENTE:

                resultado["reprogramadas"] += 1

            else:

                resultado["omitidas"] += 1

        except Exception as error:

            resultado["errores"] += 1

            logger.error(

                "Error procesando notificacion %s: %s",

                notificacion_id,

                type(error).__name__,

            )

    if resultado["errores"]:

        resultado["estado"] = (
            "COMPLETADO_CON_ERRORES"
        )

    return resultado