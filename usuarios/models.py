
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


# ==========================================
# MODELO DE USUARIOS
# ==========================================

class Usuario(AbstractUser):

    class Rol(models.TextChoices):

        ADMINISTRADOR = (
            'ADMINISTRADOR',
            'Administrador'
        )

        OPERADOR = (
            'OPERADOR',
            'Operador'
        )

    rol = models.CharField(
        max_length=20,
        choices=Rol.choices,
        default=Rol.OPERADOR,
        verbose_name='Rol'
    )

    cargo = models.CharField(
        max_length=200,
        blank=True,
        verbose_name='Cargo'
    )

    unidad = models.CharField(
        max_length=200,
        blank=True,
        verbose_name='Unidad organizacional'
    )

    debe_cambiar_password = models.BooleanField(
        default=True,
        verbose_name='Debe cambiar contraseña'
    )

    class Meta:

        db_table = 'usuarios'

        verbose_name = 'Usuario'

        verbose_name_plural = 'Usuarios'

        ordering = ['username']

    def __str__(self):

        return self.get_full_name() or self.username


# ==========================================
# CONTROL DE SOLICITUDES DE SEGURIDAD
# ==========================================

class ControlSolicitud(models.Model):

    class Recurso(models.TextChoices):

        CAPTCHA_REFRESH = (
            'CAPTCHA_REFRESH',
            'Renovación de CAPTCHA'
        )

        LOGIN_INSTITUCIONAL = (
            'LOGIN_INSTITUCIONAL',
            'Inicio de sesión institucional'
        )

        LOGIN_ADMINISTRATIVO = (
            'LOGIN_ADMINISTRATIVO',
            'Inicio de sesión administrativo'
        )

    direccion_ip = models.GenericIPAddressField(

        verbose_name='Dirección IP'

    )

    recurso = models.CharField(

        max_length=40,

        choices=Recurso.choices,

        verbose_name='Recurso protegido'

    )

    ventana_inicio = models.DateTimeField(

        default=timezone.now,

        verbose_name='Inicio del intervalo'

    )

    cantidad = models.PositiveIntegerField(

        default=0,

        verbose_name='Cantidad de solicitudes'

    )

    fecha_actualizacion = models.DateTimeField(

        auto_now=True,

        verbose_name='Última actualización'

    )

    class Meta:

        db_table = 'usuarios_control_solicitudes'

        verbose_name = 'Control de solicitud'

        verbose_name_plural = 'Control de solicitudes'

        ordering = ['-fecha_actualizacion']

        constraints = [

            models.UniqueConstraint(

                fields=[
                    'direccion_ip',
                    'recurso'
                ],

                name='control_ip_recurso_unico'

            ),

        ]

        indexes = [

            models.Index(

                fields=['fecha_actualizacion'],

                name='control_fecha_idx'

            ),

        ]

    def __str__(self):

        return (

            f'{self.direccion_ip} | '

            f'{self.get_recurso_display()} | '

            f'{self.cantidad} solicitudes'

        )
