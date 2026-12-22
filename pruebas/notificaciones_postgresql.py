from datetime import timedelta
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import connection, transaction, IntegrityError
from django.utils import timezone

from monitoreo import envio_correo as servicio

from monitoreo.models import (
    ReglaDeteccion,
    AlertaSeguridad,
    DestinatarioNotificacion,
    NotificacionAlerta,
    Criticidad,
    EstadoAlerta,
)


# ==========================================
# CONFIGURACION DE LA PRUEBA
# ==========================================

Estado = NotificacionAlerta.Estado

identificador = uuid4().hex

codigo = "prueba-notificacion-" + identificador

correo = identificador + "@example.invalid"

correctas = 0

ids = []


# ==========================================
# FUNCIONES AUXILIARES
# ==========================================

def comprobar(condicion, nombre):

    global correctas

    if not condicion:

        raise AssertionError(nombre)

    correctas += 1

    print("[OK]", nombre)


def huella(texto):

    return sha256(
        (identificador + texto).encode()
    ).hexdigest()


def nueva(alerta, etiqueta, **campos):

    n = NotificacionAlerta.objects.create(

        alerta=alerta,

        destinatario=correo,

        asunto="PRUEBA FICTICIA",

        clave_envio=huella(etiqueta),

        **campos,

    )

    ids.append(n.pk)

    return n


def preparar(n, esperado):

    resultado, datos = (
        servicio.preparar_notificacion(n.pk)
    )

    n.refresh_from_db()

    comprobar(

        resultado["estado"] == esperado,

        f"Preparacion: {esperado}",

    )

    return datos


def finalizar(
    n,
    enviada=False,
    reintentable=False
):

    resultado = servicio.finalizar_notificacion(

        n.pk,

        n.intentos,

        enviada,

        error="" if enviada else "PRUEBA_ERROR",

        reintentable=reintentable,

    )

    n.refresh_from_db()

    return resultado["estado"]


# ==========================================
# VERIFICAR ENTORNO POSTGRESQL
# ==========================================

print("=" * 65)

print("INTEGRACION TRANSACCIONAL DE NOTIFICACIONES - POSTGRESQL")

print("=" * 65)


with connection.cursor() as cursor:

    cursor.execute(
        "SELECT current_user, current_database(), current_schema()"
    )

    conexion = cursor.fetchone()


if connection.vendor != "postgresql" or conexion != (

    "app_bi",

    "dashboard_db",

    "plataforma",

):

    raise RuntimeError(
        "Conexion distinta de la prevista. Prueba cancelada."
    )


if connection.in_atomic_block or not connection.get_autocommit():

    raise RuntimeError(
        "Se requiere una conexion en autocommit."
    )


if servicio.envio_automatico_autorizado():

    raise RuntimeError(
        "El envio real debe estar deshabilitado."
    )


# ==========================================
# ADMINISTRADOR DE REFERENCIA
# ==========================================

usuario_id = (

    get_user_model().objects

    .filter(
        is_superuser=True,
        is_active=True
    )

    .values_list(
        "pk",
        flat=True
    )

    .first()

)


if usuario_id is None:

    raise RuntimeError(
        "No existe un administrador activo para la referencia."
    )


fallo = None


# ==========================================
# COMENZAR PRUEBA TRANSACCIONAL
# ==========================================

try:

    with patch.object(

        servicio,

        "envio_automatico_autorizado",

        return_value=True,

    ), patch.object(

        servicio,

        "renderizar_correo_alerta",

        return_value=SimpleNamespace(

            asunto="PRUEBA FICTICIA",

            contenido_texto="Contenido ficticio",

            contenido_html="<p>Contenido ficticio</p>",

        ),

    ), patch.object(

        servicio,

        "EmailMultiAlternatives",

        side_effect=AssertionError(
            "Envio SMTP prohibido durante la prueba"
        ),

    ), patch(

        "smtplib.SMTP",

        side_effect=AssertionError("SMTP prohibido"),

    ), patch(

        "smtplib.SMTP_SSL",

        side_effect=AssertionError("SMTP prohibido"),

    ):

        with transaction.atomic():

            try:

                ahora = timezone.now()


                # ======================================
                # CREAR REGLA FICTICIA
                # ======================================

                regla = ReglaDeteccion.objects.create(

                    codigo=codigo,

                    nombre="PRUEBA FICTICIA",

                    tipo=ReglaDeteccion.Tipo.LOGIN_FALLIDO,

                    criticidad=Criticidad.ALTA,

                    activa=True,

                    notificar=True,

                )


                # ======================================
                # CREAR ALERTA FICTICIA
                # ======================================

                alerta = AlertaSeguridad.objects.create(

                    regla=regla,

                    titulo="Alerta ficticia",

                    descripcion="Integracion de notificaciones",

                    criticidad=Criticidad.ALTA,

                    estado=EstadoAlerta.NUEVA,

                    clave_agrupacion=huella("grupo"),

                    huella=huella("alerta"),

                    fecha_primer_evento=ahora,

                    fecha_ultimo_evento=ahora,

                )


                # ======================================
                # CREAR DESTINATARIO FICTICIO
                # ======================================

                destino = DestinatarioNotificacion.objects.create(

                    nombre_completo="Destinatario ficticio",

                    correo=correo,

                    recibir_altas=True,

                    activo=True,

                    registrado_por_id=usuario_id,

                )

                comprobar(

                    destino.acepta_criticidad(Criticidad.ALTA),

                    "Destinatario temporal autorizado",

                )


                # ======================================
                # 1. REINTENTOS Y AGOTAMIENTO
                # ======================================

                n = nueva(alerta, "reintentos")

                for intento in range(1, 6):

                    datos = preparar(
                        n,
                        Estado.PROCESANDO
                    )

                    comprobar(

                        n.intentos == intento

                        and datos["intento"] == intento,

                        f"Intento {intento} persistido",

                    )

                    resultado, duplicado = (
                        servicio.preparar_notificacion(n.pk)
                    )

                    comprobar(

                        resultado["estado"] == "ESTADO_NO_PROCESABLE"

                        and duplicado is None,

                        f"Intento {intento}: segunda reserva rechazada",

                    )

                    inicio = timezone.now()

                    estado = finalizar(
                        n,
                        reintentable=True
                    )

                    if intento < 5:

                        minutos = (1, 5, 15, 30)[intento - 1]

                        comprobar(

                            estado == Estado.PENDIENTE

                            and n.fecha_proximo_intento is not None,

                            f"Intento {intento}: reprogramado",

                        )

                        comprobar(

                            inicio + timedelta(minutes=minutos)

                            <= n.fecha_proximo_intento

                            <= timezone.now() + timedelta(minutes=minutos),

                            f"Intervalo de {minutos} minutos",

                        )

                        preparar(
                            n,
                            "NO_PROGRAMADA"
                        )

                        # Simular vencimiento del intervalo.

                        NotificacionAlerta.objects.filter(
                            pk=n.pk
                        ).update(

                            fecha_proximo_intento=(
                                timezone.now()
                                - timedelta(seconds=1)
                            )

                        )

                    else:

                        comprobar(

                            estado == Estado.FALLIDA

                            and n.fecha_proximo_intento is None,

                            "Quinto intento: fallo definitivo",

                        )


                # ======================================
                # 2. CONFIRMACION SIMULADA DE ENVIO
                # ======================================

                exito = nueva(alerta, "exito")

                preparar(
                    exito,
                    Estado.PROCESANDO
                )

                comprobar(

                    finalizar(exito, enviada=True) == Estado.ENVIADA,

                    "Confirmacion de envio persistida",

                )

                comprobar(

                    exito.fecha_envio is not None

                    and exito.ultimo_error == "",

                    "Fecha de envio e informacion coherentes",

                )

                preparar(
                    exito,
                    "ESTADO_NO_PROCESABLE"
                )


                # ======================================
                # 3. FALLO DEFINITIVO
                # ======================================

                fallo_smtp = nueva(
                    alerta,
                    "fallo"
                )

                preparar(
                    fallo_smtp,
                    Estado.PROCESANDO
                )

                comprobar(

                    finalizar(fallo_smtp) == Estado.FALLIDA

                    and fallo_smtp.fecha_proximo_intento is None,

                    "Fallo no reintentable",

                )


                # ======================================
                # 4. CANCELACION POR DESTINATARIO
                # ======================================

                destino.activo = False

                destino.save(
                    update_fields=[
                        "activo",
                        "fecha_actualizacion",
                    ]
                )

                cancelada = nueva(
                    alerta,
                    "cancelada"
                )

                preparar(
                    cancelada,
                    Estado.CANCELADA
                )

                comprobar(

                    cancelada.ultimo_error == "DESTINATARIO_NO_AUTORIZADO"

                    and cancelada.intentos == 0,

                    "Destinatario inactivo: cancelacion persistida",

                )

                destino.activo = True

                destino.save(
                    update_fields=[
                        "activo",
                        "fecha_actualizacion",
                    ]
                )


                # ======================================
                # 5. CANCELACION POR REGLA
                # ======================================

                regla.notificar = False

                regla.save(
                    update_fields=[
                        "notificar",
                        "fecha_actualizacion",
                    ]
                )

                sin_regla = nueva(
                    alerta,
                    "sin-regla"
                )

                preparar(
                    sin_regla,
                    Estado.CANCELADA
                )

                comprobar(

                    sin_regla.ultimo_error == "REGLA_NO_AUTORIZADA"

                    and sin_regla.intentos == 0,

                    "Regla sin notificacion: cancelacion persistida",

                )

                regla.notificar = True

                regla.save(
                    update_fields=[
                        "notificar",
                        "fecha_actualizacion",
                    ]
                )


                # ======================================
                # 6. RECUPERACION DE PROCESAMIENTOS
                # ======================================

                antigua = nueva(

                    alerta,

                    "interrumpida",

                    estado=Estado.PROCESANDO,

                    intentos=2,

                    fecha_ultimo_intento=(
                        timezone.now()
                        - timedelta(minutes=16)
                    ),

                )

                reciente = nueva(

                    alerta,

                    "reciente",

                    estado=Estado.PROCESANDO,

                    intentos=1,

                    fecha_ultimo_intento=(
                        timezone.now()
                        - timedelta(minutes=10)
                    ),

                )

                # Limitar la recuperacion exclusivamente
                # a estos dos registros ficticios.

                modelo_acotado = SimpleNamespace(

                    objects=NotificacionAlerta.objects.filter(

                        pk__in=[
                            antigua.pk,
                            reciente.pk,
                        ]

                    )

                )

                with patch.object(

                    servicio,

                    "NotificacionAlerta",

                    modelo_acotado,

                ):

                    recuperadas = (
                        servicio.recuperar_notificaciones_interrumpidas()
                    )

                antigua.refresh_from_db()

                reciente.refresh_from_db()

                comprobar(

                    recuperadas == 1,

                    "Solo un procesamiento recuperado",

                )

                comprobar(

                    antigua.estado == Estado.FALLIDA

                    and antigua.ultimo_error == "RESULTADO_ENVIO_INCIERTO"

                    and antigua.intentos == 2

                    and antigua.fecha_proximo_intento is None,

                    "Procesamiento antiguo: fallo sin reenvio",

                )

                comprobar(

                    reciente.estado == Estado.PROCESANDO,

                    "Procesamiento reciente conservado",

                )


                # ======================================
                # 7. RESTRICCION UNICA POSTGRESQL
                # ======================================

                try:

                    with transaction.atomic():

                        NotificacionAlerta.objects.create(

                            alerta=alerta,

                            destinatario=correo,

                            asunto="Duplicado ficticio",

                            clave_envio=exito.clave_envio,

                        )

                except IntegrityError:

                    comprobar(

                        True,

                        "PostgreSQL rechaza clave duplicada",

                    )

                else:

                    raise AssertionError(
                        "Se admitio una clave duplicada"
                    )


                # ======================================
                # 8. PROTECCION DE TRANSACCIONES
                # ======================================

                try:

                    servicio.procesar_notificacion(
                        reciente.pk
                    )

                except RuntimeError:

                    comprobar(

                        True,

                        "Envio bloqueado dentro de transaccion",

                    )

                else:

                    raise AssertionError(
                        "No se bloqueo el envio"
                    )


            # ======================================
            # REVERTIR REGISTROS TEMPORALES
            # ======================================

            finally:

                transaction.set_rollback(True)


except Exception as error:

    fallo = error

    print(
        "[ERROR]",
        type(error).__name__,
        str(error)
    )


# ==========================================
# VERIFICAR REVERSION DE REGISTROS
# ==========================================

try:

    comprobar(

        not ReglaDeteccion.objects.filter(
            codigo=codigo
        ).exists()

        and not AlertaSeguridad.objects.filter(
            huella=huella("alerta")
        ).exists()

        and not DestinatarioNotificacion.objects.filter(
            correo=correo
        ).exists()

        and not NotificacionAlerta.objects.filter(
            destinatario=correo
        ).exists()

        and not NotificacionAlerta.objects.filter(
            pk__in=ids
        ).exists(),

        "Todos los registros de prueba fueron revertidos",

    )

except Exception as error:

    fallo = fallo or error

    print(
        "[ERROR]",
        type(error).__name__,
        str(error)
    )


# ==========================================
# RESULTADO FINAL
# ==========================================

print("=" * 65)

print("RESULTADO DE INTEGRACION TRANSACCIONAL")

print("Comprobaciones correctas:", correctas)

print("Fallos:", 0 if fallo is None else 1)

print(

    "RESULTADO:",

    "SATISFACTORIO"

    if fallo is None

    else "REVISAR"

)

print("No se envio correo real.")

print("=" * 65)


if fallo is not None:

    raise SystemExit(1)