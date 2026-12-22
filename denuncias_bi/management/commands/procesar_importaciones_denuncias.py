from uuid import UUID

from django.core.management.base import (
    BaseCommand,
    CommandError,
)

from denuncias_bi.models import ImportacionDenuncia

from denuncias_bi.motor_importaciones import (

    verificar_conexion_motor,

    procesar_siguiente_importacion,

)


class Command(BaseCommand):

    help = (
        'Procesa importaciones confirmadas '
        'del dashboard de denuncias.'
    )


    # ==========================================
    # ARGUMENTOS
    # ==========================================

    def add_arguments(self, parser):

        parser.add_argument(

            '--ejecutar',

            action='store_true',

            help='Autoriza el procesamiento real.',

        )

        parser.add_argument(

            '--codigo',

            type=UUID,

            default=None,

            help='Procesa una importacion especifica.',

        )


    # ==========================================
    # EJECUCION
    # ==========================================

    def handle(self, *args, **options):

        self.stdout.write('=' * 65)

        self.stdout.write(
            'PLATAFORMA BI INSTITUCIONAL'
        )

        self.stdout.write(
            'MOTOR DE IMPORTACION DE DENUNCIAS'
        )

        self.stdout.write('=' * 65)

        try:

            conexion = verificar_conexion_motor()

        except Exception as error:

            raise CommandError(
                'Conexion no autorizada para importar. '
                f'Tipo: {type(error).__name__}'
            ) from None

        self.stdout.write(
            f'Usuario PostgreSQL: {conexion[0]}'
        )

        self.stdout.write(
            f'Base de datos: {conexion[2]}'
        )

        self.stdout.write(
            f'Esquema: {conexion[3]}'
        )

        # ======================================
        # MODO VERIFICACION
        # ======================================

        if not options['ejecutar']:

            pendientes = (
                ImportacionDenuncia.objects.filter(

                    estado=(
                        ImportacionDenuncia.Estado.SOLICITADA
                    )

                )
            )

            if options['codigo'] is not None:

                pendientes = pendientes.filter(
                    codigo=options['codigo']
                )

            self.stdout.write(
                'Modo: VERIFICACION'
            )

            self.stdout.write(
                f'Importaciones pendientes: {pendientes.count()}'
            )

            self.stdout.write(

                self.style.SUCCESS(
                    'RESULTADO: VERIFICACION_CORRECTA'
                )

            )

            self.stdout.write(
                'No se modifico PostgreSQL.'
            )

            return

        # ======================================
        # MODO EJECUCION
        # ======================================

        self.stdout.write(
            'Modo: PROCESAMIENTO REAL'
        )

        try:

            resultado = procesar_siguiente_importacion(
                codigo=options['codigo']
            )

        except Exception as error:

            raise CommandError(

                'El procesamiento no pudo completarse. '
                f'Tipo: {type(error).__name__}'

            ) from None

        self.stdout.write(
            f"Estado: {resultado['estado']}"
        )

        if 'codigo' in resultado:

            self.stdout.write(
                f"Importacion: {resultado['codigo']}"
            )

        if resultado['estado'] == 'APLICADA':

            resumen = resultado['resumen']

            self.stdout.write(
                f"Registros validos: {resumen['registros_validos']}"
            )

            self.stdout.write(
                f"Registros nuevos: {resumen['nuevos']}"
            )

            self.stdout.write(
                f"Registros actualizados: {resumen['actualizados']}"
            )

            self.stdout.write(
                f"Registros sin cambios: {resumen['sin_cambios']}"
            )

            self.stdout.write(
                'Registros eliminados: 0'
            )

            self.stdout.write(
                f"Total anterior: {resumen['total_antes']}"
            )

            self.stdout.write(
                f"Total actual: {resumen['total_despues']}"
            )

            self.stdout.write(

                self.style.SUCCESS(
                    'RESULTADO: IMPORTACION_COMPLETADA'
                )

            )

        elif resultado['estado'] == 'FALLIDA':

            raise CommandError(
                'RESULTADO: IMPORTACION_FALLIDA'
            )

        else:

            self.stdout.write(
                f"RESULTADO: {resultado['estado']}"
            )

        self.stdout.write('=' * 65)