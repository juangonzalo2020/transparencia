
import logging

from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.contrib.sessions.models import Session
from django.db import transaction, DatabaseError
from django.utils import timezone

from captcha.models import CaptchaStore

from axes.models import (
    AccessAttempt,
    AccessLog,
    AccessFailureLog,
)

from usuarios.models import ControlSolicitud


logger = logging.getLogger(__name__)


class Command(BaseCommand):

    help = (
        'Mantenimiento de registros expirados '
        'de seguridad de la Plataforma BI Institucional.'
    )

    def add_arguments(self, parser):

        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Simular limpieza sin eliminar registros.'
        )

        parser.add_argument(
            '--horas-contadores',
            type=int,
            default=24,
            help='Horas de inactividad de los contadores.'
        )

        parser.add_argument(
            '--dias-intentos',
            type=int,
            default=30,
            help='Dias de retencion de intentos Axes.'
        )

        parser.add_argument(
            '--dias-accesos',
            type=int,
            default=180,
            help='Dias de retencion de accesos Axes.'
        )

        parser.add_argument(
            '--dias-fallidos',
            type=int,
            default=180,
            help='Dias de retencion de accesos fallidos Axes.'
        )

        parser.add_argument(
            '--incluir-axes',
            action='store_true',
            help='Habilitar limpieza de registros Axes.'
        )

        parser.add_argument(
            '--lote',
            type=int,
            default=1000,
            help='Cantidad de registros por lote.'
        )

    # ==========================================
    # ELIMINACION SEGURA POR LOTES
    # ==========================================

    def eliminar_por_lotes(self, queryset, lote):

        total_eliminados = 0

        while True:

            with transaction.atomic(using=queryset.db):

                identificadores = list(
                    queryset
                    .select_for_update()
                    .order_by('pk')
                    .values_list('pk', flat=True)[:lote]
                )

                if not identificadores:
                    break

                _, detalle = queryset.filter(
                    pk__in=identificadores
                ).delete()

                eliminados = detalle.get(
                    queryset.model._meta.label,
                    0
                )

                total_eliminados += eliminados

                if eliminados == 0:
                    break

        return total_eliminados

    # ==========================================
    # EJECUCION PRINCIPAL
    # ==========================================

    def handle(self, *args, **options):

        simulacion = options['dry_run']

        horas_contadores = options['horas_contadores']

        dias_intentos = options['dias_intentos']

        dias_accesos = options['dias_accesos']

        dias_fallidos = options['dias_fallidos']

        incluir_axes = options['incluir_axes']

        lote = options['lote']

        # ======================================
        # VALIDACION DE PARAMETROS
        # ======================================

        if not 24 <= horas_contadores <= 8760:

            raise CommandError(
                'Las horas de contadores deben '
                'estar entre 24 y 8760.'
            )

        if not 30 <= dias_intentos <= 3650:

            raise CommandError(
                'La retencion de intentos debe '
                'estar entre 30 y 3650 dias.'
            )

        if not 180 <= dias_accesos <= 3650:

            raise CommandError(
                'La retencion de accesos debe '
                'estar entre 180 y 3650 dias.'
            )

        if not 180 <= dias_fallidos <= 3650:

            raise CommandError(
                'La retencion de accesos fallidos debe '
                'estar entre 180 y 3650 dias.'
            )

        if not 1 <= lote <= 10000:

            raise CommandError(
                'El lote debe estar entre 1 y 10000.'
            )

        ahora = timezone.now()

        limite_contadores = ahora - timedelta(
            hours=horas_contadores
        )

        limite_intentos = ahora - timedelta(
            days=dias_intentos
        )

        limite_accesos = ahora - timedelta(
            days=dias_accesos
        )

        limite_fallidos = ahora - timedelta(
            days=dias_fallidos
        )

        # ======================================
        # PROTECCION DE BLOQUEOS VIGENTES
        # ======================================

        if incluir_axes:

            tiempo_bloqueo = getattr(
                settings,
                'AXES_COOLOFF_TIME',
                None
            )

            if isinstance(tiempo_bloqueo, (int, float)):

                tiempo_bloqueo = timedelta(
                    hours=tiempo_bloqueo
                )

            if (
                not isinstance(tiempo_bloqueo, timedelta)
                or tiempo_bloqueo <= timedelta(0)
            ):

                raise CommandError(
                    'No se puede garantizar la proteccion '
                    'de bloqueos vigentes de Axes.'
                )

            if timedelta(days=dias_intentos) <= tiempo_bloqueo:

                raise CommandError(
                    'La retencion de intentos debe ser '
                    'superior al tiempo de bloqueo.'
                )

            if getattr(
                settings,
                'AXES_USE_ATTEMPT_EXPIRATION',
                False
            ):

                raise CommandError(
                    'La expiracion individual de intentos '
                    'requiere una politica adicional.'
                )

        # ======================================
        # ENCABEZADO
        # ======================================

        self.stdout.write(
            '\n=========================================='
        )

        self.stdout.write(
            'PLATAFORMA BI INSTITUCIONAL'
        )

        self.stdout.write(
            'MANTENIMIENTO DE SEGURIDAD'
        )

        self.stdout.write(
            '=========================================='
        )

        self.stdout.write(
            f'Fecha: {timezone.localtime(ahora):%d/%m/%Y %H:%M:%S}'
        )

        self.stdout.write(
            f'Modo: {"SIMULACION" if simulacion else "EJECUCION"}'
        )

        self.stdout.write(
            f'Retencion contadores: {horas_contadores} horas'
        )

        self.stdout.write(
            f'Retencion intentos Axes: {dias_intentos} dias'
        )

        self.stdout.write(
            f'Retencion accesos Axes: {dias_accesos} dias'
        )

        self.stdout.write(
            f'Retencion fallidos Axes: {dias_fallidos} dias'
        )

        self.stdout.write(
            f'Limpieza Axes: {"HABILITADA" if incluir_axes else "DESHABILITADA"}'
        )

        self.stdout.write(
            f'Tamano de lote: {lote}\n'
        )

        try:

            # ==================================
            # REGISTROS EXPIRADOS
            # ==================================

            captcha_expirados = (
                CaptchaStore.objects.filter(
                    expiration__lte=ahora
                )
            )

            sesiones_expiradas = (
                Session.objects.filter(
                    expire_date__lte=ahora
                )
            )

            contadores_expirados = (
                ControlSolicitud.objects.filter(
                    fecha_actualizacion__lt=limite_contadores,
                    ventana_inicio__lt=limite_contadores
                )
            )

            registros = [

                (
                    'CAPTCHA expirados',
                    captcha_expirados
                ),

                (
                    'Sesiones expiradas',
                    sesiones_expiradas
                ),

                (
                    'Contadores antiguos',
                    contadores_expirados
                ),

            ]

            # ==================================
            # REGISTROS AXES
            # ==================================

            if incluir_axes:

                intentos_antiguos = (
                    AccessAttempt.objects.filter(
                        attempt_time__lt=limite_intentos
                    )
                )

                accesos_antiguos = (
                    AccessLog.objects.filter(
                        attempt_time__lt=limite_accesos
                    )
                )

                fallidos_antiguos = (
                    AccessFailureLog.objects.filter(
                        attempt_time__lt=limite_fallidos
                    )
                )

                registros.extend([

                    (
                        'Axes - Intentos antiguos',
                        intentos_antiguos
                    ),

                    (
                        'Axes - Accesos antiguos',
                        accesos_antiguos
                    ),

                    (
                        'Axes - Accesos fallidos antiguos',
                        fallidos_antiguos
                    ),

                ])

            # ==================================
            # PROCESAMIENTO
            # ==================================

            total_detectados = 0

            total_eliminados = 0

            for nombre, queryset in registros:

                cantidad = queryset.count()

                total_detectados += cantidad

                self.stdout.write(
                    f'{nombre} detectados: {cantidad}'
                )

                if simulacion:

                    self.stdout.write(
                        self.style.WARNING(
                            f'  Se eliminarian: {cantidad}'
                        )
                    )

                else:

                    eliminados = self.eliminar_por_lotes(
                        queryset,
                        lote
                    )

                    total_eliminados += eliminados

                    self.stdout.write(
                        self.style.SUCCESS(
                            f'  Eliminados: {eliminados}'
                        )
                    )

            # ==================================
            # RESULTADO FINAL
            # ==================================

            self.stdout.write(
                '\n=========================================='
            )

            self.stdout.write(
                'RESULTADO FINAL'
            )

            self.stdout.write(
                '=========================================='
            )

            self.stdout.write(
                f'Total detectados: {total_detectados}'
            )

            self.stdout.write(
                f'Total eliminados: {total_eliminados}'
            )

            if incluir_axes:

                self.stdout.write(
                    'Registros Axes: RETENCION APLICADA'
                    if not simulacion else
                    'Registros Axes: RETENCION SIMULADA'
                )

                self.stdout.write(
                    'Bloqueos vigentes: CONSERVADOS '
                    'POR CRITERIO DE ANTIGUEDAD'
                )

            else:

                self.stdout.write(
                    'Registros de Axes: CONSERVADOS'
                )

            self.stdout.write(
                'Auditoria institucional: CONSERVADA'
            )

            self.stdout.write(
                'Usuarios y permisos: CONSERVADOS'
            )

            if simulacion:

                self.stdout.write(
                    self.style.WARNING(
                        '\nSIMULACION FINALIZADA. '
                        'No se eliminaron registros.'
                    )
                )

            else:

                self.stdout.write(
                    self.style.SUCCESS(
                        '\nMANTENIMIENTO FINALIZADO CORRECTAMENTE.'
                    )
                )

            logger.info(
                'Mantenimiento de seguridad: '
                'simulacion=%s axes=%s detectados=%s eliminados=%s',
                simulacion,
                incluir_axes,
                total_detectados,
                total_eliminados
            )

        except DatabaseError as error:

            logger.exception(
                'Error durante el mantenimiento de seguridad.'
            )

            raise CommandError(
                'No se pudo completar el mantenimiento. '
                'Los lotes anteriores pueden haberse confirmado.'
            ) from error
