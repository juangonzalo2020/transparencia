from django.core.management.base import (
    BaseCommand,
    CommandError,
)

from monitoreo.envio_correo import (
    MAXIMO_LOTE_ENVIO,
    envio_automatico_autorizado,
    procesar_notificaciones_pendientes,
)


class Command(BaseCommand):

    help = (
        "Verifica o procesa las notificaciones "
        "de seguridad. Sin --ejecutar no realiza "
        "envios ni modifica la cola."
    )

    # ==========================================
    # ARGUMENTOS DEL COMANDO
    # ==========================================

    def add_arguments(self, parser):

        parser.add_argument(

            "--limite",

            type=int,

            default=MAXIMO_LOTE_ENVIO,

            help=(
                "Cantidad maxima de notificaciones "
                "por lote."
            ),

        )

        parser.add_argument(

            "--ejecutar",

            action="store_true",

            help=(
                "Autoriza la ejecucion del lote, "
                "si la configuracion lo permite."
            ),

        )

    # ==========================================
    # PROCESAMIENTO PRINCIPAL
    # ==========================================

    def handle(self, *args, **options):

        limite = options["limite"]

        if (
            type(limite) is not int

            or not 1 <= limite <= MAXIMO_LOTE_ENVIO
        ):

            raise CommandError(
                f"El limite debe estar entre "
                f"1 y {MAXIMO_LOTE_ENVIO}."
            )

        autorizado = envio_automatico_autorizado()

        self.stdout.write("=" * 65)

        self.stdout.write(
            "SERVICIO DE NOTIFICACIONES DE SEGURIDAD"
        )

        self.stdout.write("=" * 65)

        self.stdout.write(
            f"Limite por lote: {limite}"
        )

        self.stdout.write(
            f"Envio autorizado: "
            f"{'SI' if autorizado else 'NO'}"
        )

        # ======================================
        # MODO VERIFICACION
        # ======================================

        if not options["ejecutar"]:

            self.stdout.write(
                "Modo: VERIFICACION"
            )

            self.stdout.write(

                self.style.SUCCESS(
                    "Verificacion completada. "
                    "No se procesaron notificaciones."
                )

            )

            return

        # ======================================
        # MODO EJECUCION
        # ======================================

        self.stdout.write(
            "Modo: EJECUCION"
        )

        if not autorizado:

            self.stdout.write(

                self.style.WARNING(
                    "RESULTADO: ENVIO_DESHABILITADO"
                )

            )

            return

        # ======================================
        # PROCESAR NOTIFICACIONES
        # ======================================

        try:

            resultado = (
                procesar_notificaciones_pendientes(
                    limite=limite
                )
            )

        except Exception as error:

            raise CommandError(
                f"Error de procesamiento: "
                f"{type(error).__name__}"
            ) from None

        # ======================================
        # RESUMEN DE RESULTADOS
        # ======================================

        for campo in (

            "consultadas",

            "enviadas",

            "fallidas",

            "canceladas",

            "omitidas",

            "reprogramadas",

            "recuperadas",

            "errores",

        ):

            self.stdout.write(
                f"{campo.capitalize()}: "
                f"{resultado[campo]}"
            )

        estado = resultado["estado"]

        if estado == "ENVIO_DESHABILITADO":

            self.stdout.write(

                self.style.WARNING(
                    "RESULTADO: ENVIO_DESHABILITADO"
                )

            )

            return

        if (
            estado != "EXITOSO"
            or resultado["errores"]
        ):

            raise CommandError(
                "Procesamiento completado "
                "con errores operativos."
            )

        if (
            resultado["fallidas"]

            or resultado["recuperadas"]
        ):

            self.stdout.write(

                self.style.WARNING(
                    "RESULTADO: "
                    "COMPLETADO_CON_NOTIFICACIONES_PARA_REVISION"
                )

            )

        else:

            self.stdout.write(

                self.style.SUCCESS(
                    "RESULTADO: EXITOSO"
                )

            )