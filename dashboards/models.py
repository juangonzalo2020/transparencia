
from django.conf import settings
from django.db import models


class Dashboard(models.Model):

    codigo = models.SlugField(
        max_length=100,
        unique=True,
        verbose_name='Código'
    )

    nombre = models.CharField(
        max_length=200,
        verbose_name='Nombre del dashboard'
    )

    descripcion = models.TextField(
        blank=True,
        verbose_name='Descripción'
    )

    categoria = models.CharField(
        max_length=150,
        blank=True,
        verbose_name='Categoría'
    )

    icono = models.CharField(
        max_length=100,
        default='bi-bar-chart',
        verbose_name='Icono'
    )

    orden = models.PositiveIntegerField(
        default=0,
        verbose_name='Orden de visualización'
    )

    activo = models.BooleanField(
        default=True,
        verbose_name='Activo'
    )

    fecha_creacion = models.DateTimeField(
        auto_now_add=True
    )

    fecha_actualizacion = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        db_table = 'dashboards'
        verbose_name = 'Dashboard'
        verbose_name_plural = 'Dashboards'
        ordering = ['orden', 'nombre']

    def __str__(self):
        return self.nombre


class PermisoDashboard(models.Model):

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='permisos_dashboards',
        verbose_name='Usuario'
    )

    dashboard = models.ForeignKey(
        Dashboard,
        on_delete=models.CASCADE,
        related_name='permisos_usuarios',
        verbose_name='Dashboard'
    )

    puede_visualizar = models.BooleanField(
        default=True,
        verbose_name='Puede visualizar'
    )

    puede_exportar = models.BooleanField(
        default=False,
        verbose_name='Puede exportar'
    )

    puede_ver_contactos = models.BooleanField(
        default=False,
        verbose_name='Puede visualizar datos de contacto'
    )

    activo = models.BooleanField(
        default=True,
        verbose_name='Permiso activo'
    )

    asignado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='permisos_asignados',
        verbose_name='Asignado por'
    )

    fecha_asignacion = models.DateTimeField(
        auto_now_add=True
    )

    fecha_actualizacion = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        db_table = 'usuario_dashboard'
        verbose_name = 'Permiso de dashboard'
        verbose_name_plural = 'Permisos de dashboards'

        constraints = [
            models.UniqueConstraint(
                fields=['usuario', 'dashboard'],
                name='permiso_usuario_dashboard_unico'
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(puede_exportar=False)
                    | models.Q(puede_visualizar=True)
                ),
                name='exportar_requiere_visualizar'
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(puede_ver_contactos=False)
                    | models.Q(puede_visualizar=True)
                ),
                name='contactos_requiere_visualizar'
            ),
        ]

    def __str__(self):
        return (
            f'{self.usuario.username} - '
            f'{self.dashboard.nombre}'
        )
