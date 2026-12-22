from django.core.management.base import BaseCommand
from django.db import transaction

from monitoreo.models import (
    ReglaDeteccion,
    ControlMonitoreo,
    Criticidad,
)


# ==========================================
# CONFIGURACION INICIAL DE REGLAS
# ==========================================

REGLAS_INICIALES = [

    {
        'codigo': 'login-fallido',
        'nombre': 'Intentos fallidos de autenticación',
        'descripcion': (
            'Detecta intentos reiterados de autenticación '
            'fallida asociados a un usuario y dirección IP.'
        ),
        'tipo': ReglaDeteccion.Tipo.LOGIN_FALLIDO,
        'criticidad': Criticidad.ALTA,
        'umbral': 5,
        'ventana_minutos': 15,
        'intervalo_repeticion_minutos': 30,
        'configuracion': {
            'agrupar_por': [
                'nombre_usuario',
                'direccion_ip',
            ],
        },
    },

    {
        'codigo': 'fuerza-bruta',
        'nombre': 'Bloqueo por fuerza bruta',
        'descripcion': (
            'Detecta bloqueos de autenticación '
            'registrados por los mecanismos de seguridad.'
        ),
        'tipo': ReglaDeteccion.Tipo.FUERZA_BRUTA,
        'criticidad': Criticidad.ALTA,
        'umbral': 1,
        'ventana_minutos': 15,
        'intervalo_repeticion_minutos': 30,
        'configuracion': {
            'motivo': 'BLOQUEO_FUERZA_BRUTA',
        },
    },

    {
        'codigo': 'acceso-denegado',
        'nombre': 'Accesos no autorizados reiterados',
        'descripcion': (
            'Detecta intentos reiterados de acceso '
            'a recursos restringidos de la plataforma.'
        ),
        'tipo': ReglaDeteccion.Tipo.ACCESO_DENEGADO,
        'criticidad': Criticidad.ALTA,
        'umbral': 3,
        'ventana_minutos': 10,
        'intervalo_repeticion_minutos': 30,
        'configuracion': {
            'agrupar_por': [
                'nombre_usuario',
                'direccion_ip',
            ],
            'motivos_excluidos': [
                'BLOQUEO_FUERZA_BRUTA',
                'CAMBIO_PASSWORD_PENDIENTE',
            ],
        },
    },

    {
        'codigo': 'exportacion-reiterada',
        'nombre': 'Exportaciones reiteradas',
        'descripcion': (
            'Detecta una frecuencia elevada de '
            'exportaciones realizadas por un usuario.'
        ),
        'tipo': ReglaDeteccion.Tipo.EXPORTACION_REITERADA,
        'criticidad': Criticidad.MEDIA,
        'umbral': 5,
        'ventana_minutos': 10,
        'intervalo_repeticion_minutos': 30,
        'configuracion': {
            'formatos': [
                'PDF',
                'EXCEL',
                'CSV',
            ],
            'agrupar_por': [
                'usuario_id',
            ],
        },
    },

    {
        'codigo': 'exportacion-masiva',
        'nombre': 'Exportación masiva de información',
        'descripcion': (
            'Detecta exportaciones individuales '
            'con una cantidad elevada de registros.'
        ),
        'tipo': ReglaDeteccion.Tipo.EXPORTACION_MASIVA,
        'criticidad': Criticidad.ALTA,
        'umbral': 5000,
        'ventana_minutos': 10,
        'intervalo_repeticion_minutos': 30,
        'configuracion': {
            'formatos': [
                'PDF',
                'EXCEL',
                'CSV',
            ],
            'campo': 'cantidad_registros',
        },
    },

    {
        'codigo': 'elevacion-privilegios',
        'nombre': 'Elevación de privilegios',
        'descripcion': (
            'Detecta la asignación de privilegios '
            'administrativos de superusuario.'
        ),
        'tipo': ReglaDeteccion.Tipo.ELEVACION_PRIVILEGIOS,
        'criticidad': Criticidad.ALTA,
        'umbral': 1,
        'ventana_minutos': 5,
        'intervalo_repeticion_minutos': 30,
        'configuracion': {
            'campo': 'is_superuser',
            'valor_nuevo': True,
        },
    },

    {
        'codigo': 'fallo-auditoria',
        'nombre': 'Fallo de auditoría obligatoria',
        'descripcion': (
            'Detecta fallos en el registro obligatorio '
            'de operaciones críticas de auditoría.'
        ),
        'tipo': ReglaDeteccion.Tipo.FALLO_AUDITORIA,
        'criticidad': Criticidad.CRITICA,
        'umbral': 1,
        'ventana_minutos': 5,
        'intervalo_repeticion_minutos': 15,
        'configuracion': {
            'requiere_fuente_independiente': True,
        },
    },

    {
        'codigo': 'fuera-horario',
        'nombre': 'Acceso fuera del horario institucional',
        'descripcion': (
            'Detecta inicios de sesión exitosos '
            'fuera del horario institucional configurado.'
        ),
        'tipo': ReglaDeteccion.Tipo.FUERA_HORARIO,
        'criticidad': Criticidad.MEDIA,
        'umbral': 1,
        'ventana_minutos': 5,
        'intervalo_repeticion_minutos': 60,
        'configuracion': {
            'hora_inicio': '08:00',
            'hora_fin': '18:00',
            'dias_laborales': [0, 1, 2, 3, 4],
            'zona_horaria': 'America/La_Paz',
            'feriados': [],
        },
    },

    {
        'codigo': 'error-sistema',
        'nombre': 'Errores reiterados del sistema',
        'descripcion': (
            'Detecta una frecuencia elevada de '
            'errores registrados por la plataforma.'
        ),
        'tipo': ReglaDeteccion.Tipo.ERROR_SISTEMA,
        'criticidad': Criticidad.ALTA,
        'umbral': 5,
        'ventana_minutos': 10,
        'intervalo_repeticion_minutos': 30,
        'configuracion': {
            'agrupar_por': [
                'modulo',
                'recurso',
            ],
        },
    },

]


# ==========================================
# COMANDO DE INICIALIZACION
# ==========================================

class Command(BaseCommand):

    help = (
        'Inicializa las reglas de detección '
        'y el control del motor de monitoreo.'
    )

    @transaction.atomic
    def handle(self, *args, **options):

        creadas = 0
        existentes = 0

        self.stdout.write('')
        self.stdout.write(
            '========================================'
        )
        self.stdout.write(
            ' INICIALIZACION DEL SISTEMA DE MONITOREO'
        )
        self.stdout.write(
            '========================================'
        )
        self.stdout.write('')

        for datos in REGLAS_INICIALES:

            valores = datos.copy()

            codigo = valores.pop('codigo')

            valores['activa'] = False

            valores['notificar'] = False

            regla, creada = (
                ReglaDeteccion.objects.get_or_create(
                    codigo=codigo,
                    defaults=valores,
                )
            )

            if creada:

                creadas += 1

                self.stdout.write(
                    self.style.SUCCESS(
                        f'[CREADA] {regla.nombre}'
                    )
                )

            else:

                existentes += 1

                self.stdout.write(
                    self.style.WARNING(
                        f'[EXISTENTE] {regla.nombre}'
                    )
                )

        control, control_creado = (
            ControlMonitoreo.objects.get_or_create(
                codigo='motor-principal'
            )
        )

        self.stdout.write('')

        if control_creado:

            self.stdout.write(
                self.style.SUCCESS(
                    '[CREADO] Control del motor principal'
                )
            )

        else:

            self.stdout.write(
                '[EXISTENTE] Control del motor principal'
            )

        self.stdout.write('')
        self.stdout.write(
            '========================================'
        )

        self.stdout.write(
            f'Reglas creadas: {creadas}'
        )

        self.stdout.write(
            f'Reglas existentes: {existentes}'
        )

        self.stdout.write(
            f'Total de reglas: '
            f'{ReglaDeteccion.objects.count()}'
        )

        self.stdout.write(
            f'Reglas activas: '
            f'{ReglaDeteccion.objects.filter(activa=True).count()}'
        )

        self.stdout.write(
            f'Reglas con notificaciones: '
            f'{ReglaDeteccion.objects.filter(notificar=True).count()}'
        )

        self.stdout.write(
            '========================================'
        )

        self.stdout.write(
            self.style.SUCCESS(
                'Inicialización completada correctamente.'
            )
        )