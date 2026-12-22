from datetime import datetime

from django.core.management.base import (
    BaseCommand,
    CommandError,
)

from django.utils import timezone

from monitoreo.motor import ejecutar_motor


class Command(BaseCommand):

    help = (
        'Ejecuta el motor de monitoreo '
        'y detección de alertas de seguridad.'
    )

    # ==========================================
    # ARGUMENTOS DEL COMANDO
    # ==========================================

    def add_arguments(self, parser):

        parser.add_argument(

            '--desde',

            type=str,

            default=None,

            help=(
                'Fecha inicial para procesamiento '
                'histórico en formato YYYY-MM-DD '
                'o YYYY-MM-DDTHH:MM:SS.'
            ),

        )

    # ==========================================
    # VALIDAR FECHA INICIAL
    # ==========================================

    def obtener_fecha_desde(self, valor):

        if not valor:

            return None

        try:

            fecha = datetime.fromisoformat(valor)

            if timezone.is_naive(fecha):

                fecha = timezone.make_aware(

                    fecha,

                    timezone.get_current_timezone()

                )

            if fecha > timezone.now():

                raise ValueError(
                    'La fecha no puede ser futura.'
                )

            return fecha

        except (ValueError, TypeError):

            raise CommandError(
                'Fecha inicial inválida.'
            )

    # ==========================================
    # EJECUTAR MOTOR
    # ==========================================

    def handle(self, *args, **options):

        desde = self.obtener_fecha_desde(
            options.get('desde')
        )

        self.stdout.write('')

        self.stdout.write(
            '========================================'
        )

        self.stdout.write(
            ' MOTOR DE MONITOREO DE SEGURIDAD'
        )

        self.stdout.write(
            ' PLATAFORMA BI INSTITUCIONAL'
        )

        self.stdout.write(
            '========================================'
        )

        self.stdout.write('')

        self.stdout.write(

            'Fecha de ejecución: '

            + timezone.localtime().strftime(
                '%d/%m/%Y %H:%M:%S'
            )

        )

        if desde is not None:

            self.stdout.write(

                'Procesamiento histórico desde: '

                + timezone.localtime(
                    desde
                ).strftime(
                    '%d/%m/%Y %H:%M:%S'
                )

            )

        else:

            self.stdout.write(
                'Modo: procesamiento automático'
            )

        self.stdout.write('')

        resultado = ejecutar_motor(
            desde=desde
        )

        estado = resultado['estado']

        # ======================================
        # MOSTRAR ESTADISTICAS
        # ======================================

        self.stdout.write(
            '----------------------------------------'
        )

        self.stdout.write(
            ' RESULTADOS DEL PROCESAMIENTO'
        )

        self.stdout.write(
            '----------------------------------------'
        )

        campos = [

            (
                'Estado',
                'estado'
            ),

            (
                'Reglas activas',
                'reglas_activas'
            ),

            (
                'Reglas procesadas',
                'reglas_procesadas'
            ),

            (
                'Eventos consultados',
                'eventos_consultados'
            ),

            (
                'Eventos procesados',
                'eventos_procesados'
            ),

            (
                'Detecciones identificadas',
                'detecciones'
            ),

            (
                'Alertas creadas',
                'alertas_creadas'
            ),

            (
                'Alertas actualizadas',
                'alertas_actualizadas'
            ),

            (
                'Detecciones duplicadas',
                'detecciones_duplicadas'
            ),

            (
                'Detecciones omitidas',
                'detecciones_omitidas'
            ),

            (
                'Errores',
                'errores'
            ),

            (
                'Duración en segundos',
                'duracion_segundos'
            ),

        ]

        for etiqueta, campo in campos:

            self.stdout.write(

                f'{etiqueta}: '

                f'{resultado.get(campo, 0)}'

            )

        # ======================================
        # MOSTRAR ERRORES CONTROLADOS
        # ======================================

        if resultado['detalle_errores']:

            self.stderr.write('')

            self.stderr.write(
                'DETALLE DE ERRORES:'
            )

            for detalle in resultado[
                'detalle_errores'
            ]:

                regla = (
                    detalle.get('regla')
                    or 'motor-principal'
                )

                error = detalle.get(
                    'error',
                    'Error desconocido'
                )

                self.stderr.write(

                    self.style.ERROR(

                        f'Regla: {regla} | '

                        f'Error: {error}'

                    )

                )

        self.stdout.write('')

        self.stdout.write(
            '========================================'
        )

        # ======================================
        # RESULTADO FINAL
        # ======================================

        if estado == 'EXITOSO':

            self.stdout.write(

                self.style.SUCCESS(

                    'Motor ejecutado correctamente.'

                )

            )

        elif estado == 'SIN_REGLAS_ACTIVAS':

            self.stdout.write(

                self.style.WARNING(

                    'No existen reglas activas.'

                )

            )

        elif estado == 'EJECUCION_EN_CURSO':

            self.stdout.write(

                self.style.WARNING(

                    'Existe otra ejecución del motor.'

                )

            )

        else:

            raise CommandError(

                'El motor finalizó con errores. '

                f'Estado: {estado}'

            )

        self.stdout.write(
            '========================================'
        )