import smtplib
import unittest

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

from monitoreo import envio_correo as s


class PruebasNotificaciones(unittest.TestCase):

    def setUp(self):

        self.ahora = datetime(
            2026, 12, 15, 12,
            tzinfo=timezone.utc
        )

        self.n = SimpleNamespace(
            pk=1,
            alerta_id=2,
            destinatario="prueba@example.invalid",
            estado=s.Estado.PENDIENTE,
            intentos=0,
            fecha_proximo_intento=None,
            fecha_ultimo_intento=None,
            fecha_envio=None,
            ultimo_error="",
            asunto="",
            save=Mock(),
        )

        self.regla = SimpleNamespace(
            pk=3,
            activa=True,
            notificar=True,
        )

        self.alerta = SimpleNamespace(
            pk=2,
            regla_id=3,
            estado=next(iter(s.ESTADOS_NOTIFICABLES)),
            criticidad="ALTA",
        )

        self.dest = SimpleNamespace(
            acepta_criticidad=Mock(return_value=True)
        )

        self.q = MagicMock()

        self.q.filter.return_value = self.q

        self.q.select_for_update.return_value = self.q

        self.q.values.return_value.first.return_value = {
            "alerta_id": 2,
            "alerta__regla_id": 3,
        }

        self.q.values_list.return_value.get.return_value = (
            self.n.destinatario
        )

        self.q.get.return_value = self.n

        cambios = {

            "NotificacionAlerta": SimpleNamespace(
                objects=self.q
            ),

            "ReglaDeteccion": self.modelo(self.regla),

            "AlertaSeguridad": self.modelo(self.alerta),

            "DestinatarioNotificacion": self.modelo(self.dest),

            "settings": SimpleNamespace(
                MONITOREO_SMTP_INSTITUCIONAL_AUTORIZADO=True,
                EMAIL_HOST="smtp.example.invalid",
                DEFAULT_FROM_EMAIL="prueba@example.invalid",
            ),

            "connection": SimpleNamespace(
                in_atomic_block=False,
                get_autocommit=lambda: True,
            ),

            "notificaciones_habilitadas": Mock(
                return_value=True
            ),

            "normalizar_correo": (
                lambda valor: valor.strip().lower()
            ),

            "renderizar_correo_alerta": Mock(
                return_value=SimpleNamespace(
                    asunto="PRUEBA",
                    contenido_texto="PRUEBA",
                    contenido_html="<p>PRUEBA</p>",
                )
            ),

            "timezone": SimpleNamespace(
                now=lambda: self.ahora
            ),

            "EmailMultiAlternatives": MagicMock(),

            "logger": Mock(),

        }

        p = patch.multiple(s, **cambios)

        p.start()

        self.addCleanup(p.stop)

        # Impedir conexiones SMTP reales.

        for nombre in ("SMTP", "SMTP_SSL"):

            p = patch.object(
                smtplib,
                nombre,
                side_effect=AssertionError(
                    "SMTP real prohibido"
                ),
            )

            p.start()

            self.addCleanup(p.stop)


    @staticmethod
    def modelo(objeto):

        q = MagicMock()

        q.select_for_update.return_value = q

        q.filter.return_value = q

        q.get.return_value = objeto

        q.first.return_value = objeto

        return SimpleNamespace(objects=q)


    def preparar(self):

        return s.preparar_notificacion.__wrapped__(1)


    def finalizar(
        self,
        intento,
        enviada=False,
        reintentable=False
    ):

        self.n.estado = s.Estado.PROCESANDO

        self.n.intentos = intento

        return s.finalizar_notificacion.__wrapped__(
            1,
            intento,
            enviada,
            "PRUEBA",
            reintentable,
        )


    # ======================================
    # 1. AUTORIZACION
    # ======================================

    def test_01_autorizacion(self):

        self.assertTrue(
            s.envio_automatico_autorizado()
        )

        s.settings.EMAIL_HOST = "smtp.gmail.com"

        self.assertFalse(
            s.envio_automatico_autorizado()
        )

        s.settings.EMAIL_HOST = "smtp.example.invalid"

        s.settings.MONITOREO_SMTP_INSTITUCIONAL_AUTORIZADO = False

        self.assertFalse(
            s.envio_automatico_autorizado()
        )

        s.settings.MONITOREO_SMTP_INSTITUCIONAL_AUTORIZADO = True

        s.notificaciones_habilitadas.return_value = False

        self.assertFalse(
            s.envio_automatico_autorizado()
        )

        self.assertEqual(
            s.procesar_notificaciones_pendientes()["estado"],
            "ENVIO_DESHABILITADO",
        )

        self.q.filter.assert_not_called()

        s.EmailMultiAlternatives.assert_not_called()


    # ======================================
    # 2. ERRORES SMTP
    # ======================================

    def test_02_clasificacion_smtp(self):

        casos = [

            (smtplib.SMTPDataError(451, b"secreto"), True),

            (smtplib.SMTPDataError(550, b"secreto"), False),

            (
                smtplib.SMTPRecipientsRefused({
                    "x": (450, b"secreto")
                }),
                True,
            ),

            (
                smtplib.SMTPRecipientsRefused({
                    "x": (550, b"secreto")
                }),
                False,
            ),

            (
                smtplib.SMTPRecipientsRefused({
                    "x": (450, b""),
                    "y": (550, b""),
                }),
                False,
            ),

            (smtplib.SMTPRecipientsRefused({}), False),

            (
                smtplib.SMTPAuthenticationError(
                    454, b"secreto"
                ),
                False,
            ),

            (
                smtplib.SMTPSenderRefused(
                    450, b"secreto", "x"
                ),
                True,
            ),

            (
                smtplib.SMTPConnectError(
                    421, b"secreto"
                ),
                True,
            ),

            (
                smtplib.SMTPHeloError(
                    450, b"secreto"
                ),
                True,
            ),

            (TimeoutError("secreto"), False),

            (
                smtplib.SMTPServerDisconnected("secreto"),
                False,
            ),

            (OSError("secreto"), False),

            (
                smtplib.SMTPResponseException(
                    450, b"secreto"
                ),
                False,
            ),

        ]

        for error, esperado in casos:

            with self.subTest(
                tipo=type(error).__name__,
                esperado=esperado,
            ):

                codigo, reintentar = (
                    s.clasificar_error_envio(error)
                )

                self.assertEqual(
                    reintentar,
                    esperado,
                )

                self.assertNotIn(
                    "secreto",
                    codigo,
                )


    # ======================================
    # 3. INTERVALOS
    # ======================================

    def test_03_intervalos(self):

        for intento, minutos in enumerate(
            (1, 5, 15, 30), 1
        ):

            self.assertEqual(

                s.obtener_fecha_reintento(
                    intento,
                    self.ahora,
                ),

                self.ahora + timedelta(
                    minutes=minutos
                ),

            )

        for intento in (-1, 0, 5, 6, True, "1"):

            self.assertIsNone(
                s.obtener_fecha_reintento(
                    intento,
                    self.ahora,
                )
            )


    # ======================================
    # 4. CONTROL DE DUPLICADOS
    # ======================================

    def test_04_reserva_y_segundo_procesamiento(self):

        resultado, datos = self.preparar()

        self.assertEqual(
            resultado["estado"],
            s.Estado.PROCESANDO,
        )

        self.assertEqual(datos["intento"], 1)

        self.assertEqual(self.n.intentos, 1)

        self.assertEqual(
            self.n.fecha_ultimo_intento,
            self.ahora,
        )

        resultado, datos = self.preparar()

        self.assertEqual(
            resultado["estado"],
            "ESTADO_NO_PROCESABLE",
        )

        self.assertIsNone(datos)

        self.n.save.assert_called_once()


    # ======================================
    # 5. LIMITES Y PROGRAMACION
    # ======================================

    def test_05_limite_y_fecha_futura(self):

        self.n.fecha_proximo_intento = (
            self.ahora + timedelta(minutes=1)
        )

        self.assertEqual(
            self.preparar()[0]["estado"],
            "NO_PROGRAMADA",
        )

        self.n.save.assert_not_called()

        self.n.fecha_proximo_intento = None

        self.n.intentos = 5

        self.assertEqual(
            self.preparar()[0]["estado"],
            s.Estado.FALLIDA,
        )

        self.assertEqual(self.n.intentos, 5)


    # ======================================
    # 6. CANCELACIONES
    # ======================================

    def test_06_cancelacion(self):

        self.regla.notificar = False

        self.assertEqual(
            self.preparar()[0]["estado"],
            s.Estado.CANCELADA,
        )

        self.assertEqual(
            self.n.ultimo_error,
            "REGLA_NO_AUTORIZADA",
        )

        self.n.estado = s.Estado.PENDIENTE

        self.regla.notificar = True

        self.dest.acepta_criticidad.return_value = False

        self.assertEqual(
            self.preparar()[0]["estado"],
            s.Estado.CANCELADA,
        )

        self.assertEqual(
            self.n.ultimo_error,
            "DESTINATARIO_NO_AUTORIZADO",
        )

        self.assertEqual(self.n.intentos, 0)


    # ======================================
    # 7. REINTENTOS
    # ======================================

    def test_07_reprogramacion_y_agotamiento(self):

        for intento, minutos in enumerate(
            (1, 5, 15, 30), 1
        ):

            resultado = self.finalizar(
                intento,
                reintentable=True,
            )

            self.assertEqual(
                resultado["estado"],
                s.Estado.PENDIENTE,
            )

            self.assertEqual(

                self.n.fecha_proximo_intento,

                self.ahora + timedelta(
                    minutes=minutos
                ),

            )

        resultado = self.finalizar(
            5,
            reintentable=True,
        )

        self.assertEqual(
            resultado["estado"],
            s.Estado.FALLIDA,
        )

        self.assertIsNone(
            self.n.fecha_proximo_intento
        )


    # ======================================
    # 8. EXITO Y FALLO DEFINITIVO
    # ======================================

    def test_08_exito_y_fallo_definitivo(self):

        self.assertEqual(

            self.finalizar(
                1,
                enviada=True,
            )["estado"],

            s.Estado.ENVIADA,

        )

        self.assertEqual(
            self.n.fecha_envio,
            self.ahora,
        )

        self.assertEqual(
            self.n.ultimo_error,
            "",
        )

        self.assertEqual(
            self.finalizar(1)["estado"],
            s.Estado.FALLIDA,
        )

        self.assertIsNone(self.n.fecha_envio)

        self.assertIsNone(
            self.n.fecha_proximo_intento
        )


    # ======================================
    # 9. FINALIZACION OBSOLETA
    # ======================================

    def test_09_finalizacion_obsoleta(self):

        self.n.estado = s.Estado.PROCESANDO

        self.n.intentos = 2

        resultado = (
            s.finalizar_notificacion.__wrapped__(
                1, 1, True
            )
        )

        self.assertEqual(
            resultado["estado"],
            "PROCESAMIENTO_MODIFICADO",
        )

        self.n.save.assert_not_called()


    # ======================================
    # 10. RECUPERACION
    # ======================================

    def test_10_recuperacion(self):

        self.n.estado = s.Estado.PROCESANDO

        self.n.intentos = 2

        self.n.fecha_ultimo_intento = (
            self.ahora - timedelta(minutes=16)
        )

        self.q.order_by.return_value.__getitem__.return_value = [
            self.n
        ]

        total = (
            s.recuperar_notificaciones_interrumpidas
            .__wrapped__()
        )

        self.assertEqual(total, 1)

        self.q.select_for_update.assert_called_once_with(
            skip_locked=True
        )

        self.assertEqual(
            self.n.estado,
            s.Estado.FALLIDA,
        )

        self.assertEqual(
            self.n.ultimo_error,
            "RESULTADO_ENVIO_INCIERTO",
        )

        self.assertEqual(self.n.intentos, 2)

        self.assertIsNone(
            self.n.fecha_proximo_intento
        )


    # ======================================
    # 11. ENVIO SIMULADO
    # ======================================

    def test_11_envio_simulado(self):

        _, datos = self.preparar()

        with patch.object(

            s,
            "preparar_notificacion",
            return_value=({}, datos),

        ), patch.object(

            s,
            "finalizar_notificacion",

        ) as finalizar:

            mensaje = s.EmailMultiAlternatives.return_value

            mensaje.send.return_value = 1

            s.procesar_notificacion(1)

            self.assertTrue(
                finalizar.call_args.kwargs["enviada"]
            )

            mensaje.send.side_effect = (
                smtplib.SMTPDataError(
                    451,
                    b"secreto",
                )
            )

            s.procesar_notificacion(1)

            self.assertTrue(
                finalizar.call_args.kwargs["reintentable"]
            )

            mensaje.send.side_effect = TimeoutError()

            s.procesar_notificacion(1)

            self.assertFalse(
                finalizar.call_args.kwargs["reintentable"]
            )

            mensaje.send.side_effect = None

            mensaje.send.return_value = 0

            s.procesar_notificacion(1)

            self.assertEqual(
                finalizar.call_args.kwargs["error"],
                "SMTP_ENVIO_NO_CONFIRMADO",
            )


    # ======================================
    # 12. PROCESAMIENTO POR LOTES
    # ======================================

    def test_12_procesamiento_por_lote(self):

        self.q.order_by.return_value.values_list.return_value.__getitem__.return_value = [
            1, 2, 3, 4
        ]

        estados = [

            s.Estado.ENVIADA,

            s.Estado.PENDIENTE,

            s.Estado.CANCELADA,

            s.Estado.FALLIDA,

        ]

        with patch.object(

            s,
            "recuperar_notificaciones_interrumpidas",
            return_value=2,

        ), patch.object(

            s,
            "procesar_notificacion",
            side_effect=[
                {"estado": e}
                for e in estados
            ],

        ):

            r = s.procesar_notificaciones_pendientes()

        self.assertEqual(r["consultadas"], 4)

        for campo in (

            "enviadas",
            "reprogramadas",
            "canceladas",
            "fallidas",

        ):

            self.assertEqual(r[campo], 1)

        self.assertEqual(r["recuperadas"], 2)

        self.assertEqual(r["errores"], 0)


    # ======================================
    # 13. LIMITES Y TRANSACCIONES
    # ======================================

    def test_13_limites_y_transacciones(self):

        for limite in (0, 51, True, "1"):

            with self.assertRaises(ValueError):

                s.procesar_notificaciones_pendientes(
                    limite
                )

        s.connection.in_atomic_block = True

        with self.assertRaises(RuntimeError):

            s.procesar_notificacion(1)

        with self.assertRaises(RuntimeError):

            s.procesar_notificaciones_pendientes()

        s.EmailMultiAlternatives.assert_not_called()


# ==========================================
# EJECUCION DE PRUEBAS
# ==========================================

suite = unittest.defaultTestLoader.loadTestsFromTestCase(
    PruebasNotificaciones
)

resultado = unittest.TextTestRunner(
    verbosity=2
).run(suite)

print("\n" + "=" * 65)

print("RESULTADO DE PRUEBAS SIMULADAS DE NOTIFICACIONES")

print("Total de pruebas:", resultado.testsRun)

print("Fallos:", len(resultado.failures))

print("Errores:", len(resultado.errors))

print(

    "RESULTADO:",

    "SATISFACTORIO"

    if resultado.wasSuccessful()

    else "REVISAR"

)

print(
    "Sin envios reales ni modificaciones en PostgreSQL."
)

print("=" * 65)

if not resultado.wasSuccessful():

    raise SystemExit(1)