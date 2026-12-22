
from datetime import timedelta
from io import StringIO
from uuid import uuid4

from django.core.management import call_command
from django.db import transaction
from django.utils import timezone

from axes.models import (
    AccessAttempt,
    AccessLog,
    AccessFailureLog,
)

from auditoria.models import EventoAuditoria
from usuarios.models import Usuario


def verificar(descripcion, condicion):

    if not condicion:
        raise AssertionError(descripcion)

    print(f'[OK] {descripcion}')


def crear_registro(modelo, datos, fecha, agente, **extras):

    valores = {
        **datos,
        'user_agent': agente,
        **extras,
    }

    registro = modelo.objects.create(**valores)

    modelo.objects.filter(
        pk=registro.pk
    ).update(
        attempt_time=fecha
    )

    registro.refresh_from_db()

    return registro


def ejecutar_prueba():

    ahora = timezone.now()

    identificador = (
        f'prueba_retencion_{uuid4().hex[:12]}'
    )

    datos = {
        'username': identificador,
        'ip_address': '192.0.2.150',
        'http_accept': 'text/html',
        'path_info': '/cuentas/login/',
    }

    print('\n========================================')
    print('PRUEBA CONTROLADA DE RETENCION AXES')
    print('========================================\n')

    with transaction.atomic():

        try:

            total_usuarios = Usuario.objects.count()

            total_auditoria = (
                EventoAuditoria.objects.count()
            )

            # ==================================
            # INTENTOS DE AUTENTICACION
            # ==================================

            intento_antiguo = crear_registro(
                AccessAttempt,
                datos,
                ahora - timedelta(days=31),
                'Prueba retencion - Intento antiguo',
                failures_since_start=1,
                get_data='',
                post_data='',
            )

            intento_reciente = crear_registro(
                AccessAttempt,
                datos,
                ahora - timedelta(days=1),
                'Prueba retencion - Intento reciente',
                failures_since_start=1,
                get_data='',
                post_data='',
            )

            intento_bloqueado = crear_registro(
                AccessAttempt,
                datos,
                ahora - timedelta(minutes=1),
                'Prueba retencion - Bloqueo reciente',
                failures_since_start=5,
                get_data='',
                post_data='',
            )

            # ==================================
            # REGISTROS DE ACCESO
            # ==================================

            acceso_antiguo = crear_registro(
                AccessLog,
                datos,
                ahora - timedelta(days=181),
                'Prueba retencion - Acceso antiguo',
            )

            acceso_reciente = crear_registro(
                AccessLog,
                datos,
                ahora - timedelta(days=179),
                'Prueba retencion - Acceso reciente',
            )

            # ==================================
            # REGISTROS DE ACCESOS FALLIDOS
            # ==================================

            fallido_antiguo = crear_registro(
                AccessFailureLog,
                datos,
                ahora - timedelta(days=181),
                'Prueba retencion - Fallido antiguo',
                locked_out=False,
            )

            fallido_reciente = crear_registro(
                AccessFailureLog,
                datos,
                ahora - timedelta(days=179),
                'Prueba retencion - Fallido reciente',
                locked_out=True,
            )

            print('Registros ficticios creados: 7\n')

            # ==================================
            # PRUEBA DE SIMULACION
            # ==================================

            salida = StringIO()

            call_command(
                'limpiar_seguridad',
                '--dry-run',
                '--incluir-axes',
                stdout=salida,
                no_color=True,
            )

            verificar(
                'Simulacion conserva los 7 registros ficticios',
                AccessAttempt.objects.filter(
                    username=identificador
                ).count() == 3
                and AccessLog.objects.filter(
                    username=identificador
                ).count() == 2
                and AccessFailureLog.objects.filter(
                    username=identificador
                ).count() == 2
            )

            verificar(
                'Simulacion no elimina registros',
                'Total eliminados: 0' in salida.getvalue()
            )

            # ==================================
            # PRUEBA DE ELIMINACION
            # ==================================

            salida = StringIO()

            call_command(
                'limpiar_seguridad',
                '--incluir-axes',
                stdout=salida,
                no_color=True,
            )

            verificar(
                'Intento antiguo eliminado',
                not AccessAttempt.objects.filter(
                    pk=intento_antiguo.pk
                ).exists()
            )

            verificar(
                'Intento reciente conservado',
                AccessAttempt.objects.filter(
                    pk=intento_reciente.pk
                ).exists()
            )

            verificar(
                'Registro de bloqueo reciente conservado',
                AccessAttempt.objects.filter(
                    pk=intento_bloqueado.pk,
                    failures_since_start=5,
                ).exists()
            )

            verificar(
                'Acceso antiguo eliminado',
                not AccessLog.objects.filter(
                    pk=acceso_antiguo.pk
                ).exists()
            )

            verificar(
                'Acceso reciente conservado',
                AccessLog.objects.filter(
                    pk=acceso_reciente.pk
                ).exists()
            )

            verificar(
                'Acceso fallido antiguo eliminado',
                not AccessFailureLog.objects.filter(
                    pk=fallido_antiguo.pk
                ).exists()
            )

            verificar(
                'Acceso fallido reciente conservado',
                AccessFailureLog.objects.filter(
                    pk=fallido_reciente.pk
                ).exists()
            )

            # ==================================
            # VERIFICAR REGISTROS PROTEGIDOS
            # ==================================

            verificar(
                'Usuarios conservados',
                Usuario.objects.count() == total_usuarios
            )

            verificar(
                'Auditoria institucional conservada',
                EventoAuditoria.objects.count()
                == total_auditoria
            )

            verificar(
                'Dos intentos ficticios conservados',
                AccessAttempt.objects.filter(
                    username=identificador
                ).count() == 2
            )

            verificar(
                'Un acceso ficticio conservado',
                AccessLog.objects.filter(
                    username=identificador
                ).count() == 1
            )

            verificar(
                'Un acceso fallido ficticio conservado',
                AccessFailureLog.objects.filter(
                    username=identificador
                ).count() == 1
            )

        finally:

            # Revertir todas las modificaciones.
            transaction.set_rollback(True)

    # ======================================
    # VERIFICAR REVERSIÓN DE LA TRANSACCION
    # ======================================

    verificar(
        'Registros ficticios retirados mediante rollback',
        not AccessAttempt.objects.filter(
            username=identificador
        ).exists()
        and not AccessLog.objects.filter(
            username=identificador
        ).exists()
        and not AccessFailureLog.objects.filter(
            username=identificador
        ).exists()
    )

    print('\n========================================')
    print('TODAS LAS PRUEBAS SUPERADAS')
    print('No se conservaron cambios en los registros.')
    print('========================================')


ejecutar_prueba()
