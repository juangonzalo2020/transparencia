import uuid

from django.conf import settings
from django.db import models


class SincronizacionSITPRECO(models.Model):

    class Estado(models.TextChoices):

        EN_CURSO = "EN_CURSO", "En curso"
        EXITOSA = "EXITOSA", "Exitosa"
        ERROR = "ERROR", "Error"
        INTERRUMPIDA = "INTERRUMPIDA", "Interrumpida"

    # ======================================
    # IDENTIFICACION
    # ======================================

    codigo = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
        verbose_name="Código de seguimiento"
    )

    solicitado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sincronizaciones_sitpreco",
        verbose_name="Usuario responsable"
    )

    # ======================================
    # ESTADO DE LA SINCRONIZACION
    # ======================================

    estado = models.CharField(
        max_length=20,
        choices=Estado.choices,
        default=Estado.EN_CURSO,
        verbose_name="Estado"
    )

    fase = models.CharField(
        max_length=200,
        default="Preparando sincronización",
        verbose_name="Fase actual"
    )

    mensaje = models.TextField(
        blank=True,
        default="",
        verbose_name="Resultado"
    )

    # ======================================
    # FUNCIONARIOS PUBLICOS
    # ======================================

    publicos_api = models.PositiveIntegerField(
        default=0
    )

    publicos_recibidos = models.PositiveIntegerField(
        default=0
    )

    publicos_faltantes = models.PositiveIntegerField(
        default=0
    )

    # ======================================
    # FUNCIONARIOS FINANCIEROS
    # ======================================

    financieros_api = models.PositiveIntegerField(
        default=0
    )

    financieros_recibidos = models.PositiveIntegerField(
        default=0
    )

    financieros_faltantes = models.PositiveIntegerField(
        default=0
    )

    # ======================================
    # RESULTADO GENERAL
    # ======================================

    # Una ejecucion puede incluir varios modulos. Se conserva
    # el historial anterior (listas vacias = funcionarios).
    modulos = models.JSONField(default=list, blank=True)
    resultados = models.JSONField(default=dict, blank=True)

    total_procesados = models.PositiveIntegerField(
        default=0
    )

    diferencia_autorizada = models.BooleanField(
        default=False
    )

    # ======================================
    # FECHAS Y HORAS
    # ======================================

    fecha_inicio = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Fecha de inicio"
    )

    fecha_fin = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Fecha de finalización"
    )

    fecha_actualizacion = models.DateTimeField(
        auto_now=True
    )

    # ======================================
    # CONFIGURACION
    # ======================================

    class Meta:

        db_table = "sincronizacion_sitpreco"

        verbose_name = "Sincronización SITPRECO"

        verbose_name_plural = "Sincronizaciones SITPRECO"

        ordering = ["-fecha_inicio"]

        constraints = [

            models.UniqueConstraint(
                fields=["estado"],
                condition=models.Q(
                    estado="EN_CURSO"
                ),
                name="sitpreco_una_sincronizacion_activa"
            ),

        ]

    # ======================================
    # PROPIEDADES
    # ======================================

    @property
    def duracion_segundos(self):

        if self.fecha_fin is None:

            return None

        return round(
            (
                self.fecha_fin
                - self.fecha_inicio
            ).total_seconds()
        )

    def __str__(self):

        return (
            f"{self.codigo} - "
            f"{self.get_estado_display()}"
        )
