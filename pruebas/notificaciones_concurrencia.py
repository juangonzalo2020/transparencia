import os
import sys
from pathlib import Path

# Configuracion exclusiva de este proceso.
BASE_PRUEBAS = "dashboard_bi_pruebas_concurrencia"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["DB_NAME"] = BASE_PRUEBAS
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"

import django
django.setup()

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from threading import Barrier, Lock
from time import sleep
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.db import connection, connections, transaction, IntegrityError
from django.utils import timezone

from monitoreo import envio_correo as servicio
from monitoreo.models import (
    ReglaDeteccion, AlertaSeguridad, DestinatarioNotificacion,
    NotificacionAlerta, Criticidad, EstadoAlerta,
)

N = 8
Estado = NotificacionAlerta.Estado
identificador = uuid4().hex
correo = identificador + "@example.invalid"
correctas = 0
envios = []
candado = Lock()


def comprobar(condicion, mensaje):
    global correctas
    if not condicion:
        raise AssertionError(mensaje)
    correctas += 1
    print("[OK]", mensaje)


def huella(etiqueta):
    return sha256((identificador + etiqueta).encode()).hexdigest()


def verificar_conexion(conn):
    if conn.vendor != "postgresql" or conn.settings_dict["NAME"] != BASE_PRUEBAS:
        raise RuntimeError("Base de datos no autorizada.")

    with conn.cursor() as c:
        c.execute("SELECT current_user, current_database(), current_schema(), pg_backend_pid()")
        usuario, base, esquema, pid = c.fetchone()

        if (usuario, base, esquema) != ("app_bi", BASE_PRUEBAS, "plataforma"):
            raise RuntimeError("Conexion no autorizada.")

        c.execute("SET statement_timeout = '30s'")
        c.execute("SET lock_timeout = '20s'")

    return pid


def lanzar(n, operacion):
    barrera = Barrier(n, timeout=25)

    def trabajador():
        conn = connections["default"]
        try:
            pid = verificar_conexion(conn)
            barrera.wait()
            estado = operacion()
            return pid, estado
        except BaseException:
            barrera.abort()
            raise
        finally:
            conn.close()

    with ThreadPoolExecutor(max_workers=n) as ejecutor:
        futuros = [ejecutor.submit(trabajador) for _ in range(n)]
        resultados = [f.result(timeout=65) for f in futuros]

    comprobar(
        len({pid for pid, _ in resultados}) == n,
        f"{n} conexiones PostgreSQL independientes",
    )
    conteo = Counter(estado for _, estado in resultados)
    print("RESULTADOS:", dict(conteo))
    return conteo


def crear_mensaje(*args, **kwargs):
    def enviar(*a, **kw):
        with candado:
            envios.append("SIMULADO")
        sleep(0.25)
        return 1

    mensaje = Mock()
    mensaje.send.side_effect = enviar
    return mensaje


def main():
    if settings.DATABASES["default"]["NAME"] != BASE_PRUEBAS:
        raise RuntimeError("DB_NAME no fue aplicado. Prueba cancelada.")

    verificar_conexion(connection)

    if connection.in_atomic_block or not connection.get_autocommit():
        raise RuntimeError("Se requiere autocommit.")

    if servicio.envio_automatico_autorizado():
        raise RuntimeError("El envio real debe permanecer deshabilitado.")

    Usuario = get_user_model()
    modelos = (
        Usuario, ReglaDeteccion, AlertaSeguridad,
        DestinatarioNotificacion, NotificacionAlerta,
    )

    if any(m.objects.exists() for m in modelos):
        raise RuntimeError("Las tablas de prueba no estan vacias. No se modificaran.")

    comprobar(True, "Entorno aislado y tablas sin registros")

    # Solo en esta base de pruebas. Los registros quedan confirmados
    # para que otras conexiones puedan acceder a ellos.
    with transaction.atomic():
        usuario = Usuario.objects.create(
            username="prueba_" + identificador,
            password=make_password(None),
            first_name="Usuario", last_name="Ficticio",
            email=correo, cargo="Prueba", unidad="Prueba",
            is_active=False, is_staff=False, is_superuser=False,
            debe_cambiar_password=False,
        )

        regla = ReglaDeteccion.objects.create(
            codigo="prueba-" + identificador,
            nombre="Regla ficticia",
            tipo=ReglaDeteccion.Tipo.LOGIN_FALLIDO,
            criticidad=Criticidad.ALTA,
            activa=True, notificar=True,
        )

        ahora = timezone.now()

        alerta = AlertaSeguridad.objects.create(
            regla=regla,
            titulo="Alerta ficticia",
            descripcion="Prueba de concurrencia",
            criticidad=Criticidad.ALTA,
            estado=EstadoAlerta.NUEVA,
            clave_agrupacion=huella("grupo"),
            huella=huella("alerta"),
            fecha_primer_evento=ahora,
            fecha_ultimo_evento=ahora,
        )

        DestinatarioNotificacion.objects.create(
            nombre_completo="Destinatario ficticio",
            correo=correo, activo=True, recibir_altas=True,
            registrado_por=usuario,
        )

        def notificacion(etiqueta):
            return NotificacionAlerta.objects.create(
                alerta=alerta, destinatario=correo,
                asunto="PRUEBA FICTICIA", clave_envio=huella(etiqueta),
            )

        reserva = notificacion("reserva")
        integral = notificacion("integral")

    comprobar(
        reserva.estado == Estado.PENDIENTE and integral.estado == Estado.PENDIENTE,
        "Registros ficticios confirmados en PostgreSQL",
    )

    with patch.object(
        servicio, "envio_automatico_autorizado", return_value=True,
    ), patch.object(
        servicio, "renderizar_correo_alerta",
        return_value=SimpleNamespace(
            asunto="PRUEBA", contenido_texto="Ficticio",
            contenido_html="<p>Ficticio</p>",
        ),
    ), patch.object(
        servicio, "EmailMultiAlternatives", side_effect=crear_mensaje,
    ), patch(
        "smtplib.SMTP", side_effect=AssertionError("SMTP real prohibido"),
    ), patch(
        "smtplib.SMTP_SSL", side_effect=AssertionError("SMTP real prohibido"),
    ):

        # 1. Reserva concurrente de una notificacion.
        def reservar():
            resultado, datos = servicio.preparar_notificacion(reserva.pk)
            estado = resultado["estado"]
            if estado == Estado.PROCESANDO and (
                datos is None or datos["intento"] != 1
            ):
                raise AssertionError("Reserva incoherente.")
            return estado

        print("\n1. RESERVA CONCURRENTE")
        r = lanzar(N, reservar)
        comprobar(
            r == Counter({Estado.PROCESANDO: 1, "ESTADO_NO_PROCESABLE": N-1}),
            "Una reserva autorizada y siete rechazadas",
        )

        reserva.refresh_from_db()
        comprobar(
            reserva.estado == Estado.PROCESANDO and reserva.intentos == 1,
            "Solo un intento registrado",
        )

        # 2. Finalizacion concurrente del mismo intento.
        def finalizar():
            return servicio.finalizar_notificacion(
                reserva.pk, 1, True,
            )["estado"]

        print("\n2. FINALIZACION CONCURRENTE")
        r = lanzar(N, finalizar)
        comprobar(
            r == Counter({Estado.ENVIADA: 1, "PROCESAMIENTO_MODIFICADO": N-1}),
            "Una finalizacion autorizada y siete rechazadas",
        )

        reserva.refresh_from_db()
        comprobar(
            reserva.estado == Estado.ENVIADA
            and reserva.intentos == 1
            and reserva.fecha_envio is not None,
            "Estado final consistente",
        )

        # 3. Flujo completo con transporte SMTP sustituido.
        print("\n3. PROCESAMIENTO INTEGRAL CON SMTP SIMULADO")
        r = lanzar(N, lambda: servicio.procesar_notificacion(integral.pk)["estado"])
        comprobar(
            r == Counter({Estado.ENVIADA: 1, "ESTADO_NO_PROCESABLE": N-1}),
            "Un procesamiento exitoso y siete omitidos",
        )
        comprobar(len(envios) == 1, "Exactamente una llamada al transporte simulado")

        integral.refresh_from_db()
        comprobar(
            integral.estado == Estado.ENVIADA
            and integral.intentos == 1
            and integral.fecha_envio is not None,
            "Notificacion integral registrada una sola vez",
        )

        # 4. Insercion concurrente con la misma clave de envio.
        clave = huella("duplicados")

        def insertar():
            try:
                NotificacionAlerta.objects.create(
                    alerta_id=alerta.pk, destinatario=correo,
                    asunto="PRUEBA UNICIDAD", clave_envio=clave,
                )
                return "CREADA"
            except IntegrityError as error:
                causa = error.__cause__
                codigo = getattr(causa, "sqlstate", None) or getattr(causa, "pgcode", None)
                if codigo != "23505":
                    raise
                return "DUPLICADA"

        print("\n4. RESTRICCION UNICA CONCURRENTE")
        r = lanzar(N, insertar)
        comprobar(
            r == Counter({"CREADA": 1, "DUPLICADA": N-1}),
            "Una insercion permitida y siete rechazadas por PostgreSQL",
        )
        comprobar(
            NotificacionAlerta.objects.filter(clave_envio=clave).count() == 1,
            "Existe una sola clave de envio",
        )

    comprobar(
        NotificacionAlerta.objects.filter(destinatario=correo).count() == 3,
        "Tres notificaciones ficticias en total",
    )

    comprobar(
        not servicio.envio_automatico_autorizado(),
        "Autorizacion real de SMTP permanece deshabilitada",
    )


if __name__ == "__main__":
    fallo = False
    print("=" * 65)
    print("PRUEBAS DE CONCURRENCIA REAL - POSTGRESQL")
    print("=" * 65)

    try:
        with patch("smtplib.SMTP", side_effect=AssertionError("SMTP real prohibido")), patch("smtplib.SMTP_SSL", side_effect=AssertionError("SMTP real prohibido")):
            main()
    except Exception as error:
        fallo = True
        print("[ERROR]", type(error).__name__, str(error))
    finally:
        connections.close_all()

    print("=" * 65)
    print("RESULTADO FINAL")
    print("Comprobaciones correctas:", correctas)
    print("Fallos:", int(fallo))
    print("Envios SMTP simulados:", len(envios))
    print("RESULTADO:", "REVISAR" if fallo else "SATISFACTORIO")
    print("Base de pruebas:", BASE_PRUEBAS)
    print("Los registros ficticios se conservan para revision.")
    print("=" * 65)
    sys.exit(int(fallo))
