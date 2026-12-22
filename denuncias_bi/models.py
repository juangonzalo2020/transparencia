from django.db import models

import uuid

from django.conf import settings

# ==========================================
# REGISTROS DE SEGUIMIENTO DE DENUNCIAS
# ==========================================

class RegistroDenuncia(models.Model):

    # ======================================
    # IDENTIFICACION
    # ======================================

    codigo = models.CharField(
        max_length=100,
        unique=True,
        verbose_name='Código de registro'
    )

    fecha_registro = models.DateField(
        verbose_name='Fecha de registro'
    )

    # ======================================
    # RECEPCION Y PRESENTACION
    # ======================================

    recepcion = models.CharField(
        max_length=100,
        blank=True,
        verbose_name='Recepción'
    )

    presentacion = models.CharField(
        max_length=100,
        blank=True,
        verbose_name='Presentación'
    )

    # ======================================
    # ENTIDAD Y UBICACION GEOGRAFICA
    # ======================================

    entidad_posible_hecho = models.CharField(
        max_length=300,
        blank=True,
        verbose_name='Entidad del posible hecho'
    )

    departamento = models.CharField(
        max_length=50,
        blank=True,
        verbose_name='Departamento'
    )

    municipio = models.CharField(
        max_length=150,
        blank=True,
        verbose_name='Municipio'
    )

    # ======================================
    # CLASIFICACION DEL POSIBLE HECHO
    # ======================================

    posible_acto_corrupcion = models.TextField(
        blank=True,
        verbose_name='Posible acto de corrupción'
    )

    competencia = models.BooleanField(
        verbose_name='Competencia'
    )

    # ======================================
    # ESTADOS
    # ======================================

    estado_denuncia = models.CharField(
        max_length=100,
        verbose_name='Estado de denuncia'
    )

    estado_admision = models.CharField(
        max_length=100,
        blank=True,
        verbose_name='Estado de admisión'
    )

    # ======================================
    # INFORMACION INSTITUCIONAL
    # ======================================

    entidad_registradora = models.CharField(
        max_length=300,
        blank=True,
        verbose_name='Entidad registradora'
    )

    unidad = models.CharField(
        max_length=300,
        blank=True,
        verbose_name='Unidad registradora'
    )

    tipo_proceso = models.CharField(
        max_length=100,
        blank=True,
        verbose_name='Tipo de proceso'
    )

    # ======================================
    # DERIVACIONES
    # ======================================

    fecha_derivacion = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name='Fecha de derivación'
    )

    fecha_recepcion = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name='Fecha de recepción'
    )

    unidad_destinataria = models.CharField(
        max_length=300,
        blank=True,
        verbose_name='Unidad destinataria'
    )

    # ======================================
    # CONTROL DE ACTUALIZACIONES
    # ======================================

    fecha_importacion = models.DateTimeField(
        auto_now_add=True,
        verbose_name='Fecha de importación'
    )

    fecha_actualizacion = models.DateTimeField(
        auto_now=True,
        verbose_name='Última actualización'
    )

    # ======================================
    # CONFIGURACION DEL MODELO
    # ======================================

    class Meta:

        db_table = 'bi_denuncias_registros'

        verbose_name = 'Registro de denuncia'

        verbose_name_plural = 'Registros de denuncias'

        ordering = [
            '-fecha_registro',
            '-id',
        ]

        indexes = [

            models.Index(
                fields=['fecha_registro'],
                name='bi_den_fecha_idx'
            ),

            models.Index(
                fields=['departamento', 'fecha_registro'],
                name='bi_den_depto_fecha_idx'
            ),

            models.Index(
                fields=['estado_denuncia', 'fecha_registro'],
                name='bi_den_estado_fecha_idx'
            ),

            models.Index(
                fields=['estado_admision'],
                name='bi_den_admision_idx'
            ),

            models.Index(
                fields=['entidad_posible_hecho'],
                name='bi_den_entidad_idx'
            ),

            models.Index(
                fields=['competencia'],
                name='bi_den_competencia_idx'
            ),

        ]

    # ======================================
    # REPRESENTACION DEL REGISTRO
    # ======================================

    def __str__(self):

        return self.codigo

# ==========================================================
# CONTROL DE IMPORTACIONES DE DENUNCIAS
# ==========================================================

class ImportacionDenuncia(models.Model):

    class Estado(models.TextChoices):

        RECIBIDA = (
            'RECIBIDA',
            'Archivo recibido'
        )

        VALIDADA = (
            'VALIDADA',
            'Validación satisfactoria'
        )

        SOLICITADA = (
            'SOLICITADA',
            'Actualización solicitada'
        )

        PROCESANDO = (
            'PROCESANDO',
            'Procesando actualización'
        )

        APLICADA = (
            'APLICADA',
            'Actualización completada'
        )

        FALLIDA = (
            'FALLIDA',
            'Importación fallida'
        )

        CANCELADA = (
            'CANCELADA',
            'Importación cancelada'
        )


    class ZonaHoraria(models.TextChoices):

        BOLIVIA = (
            'America/La_Paz',
            'Hora de Bolivia'
        )

        UTC = (
            'UTC',
            'Tiempo universal UTC'
        )


    # IDENTIFICACION DE LA IMPORTACION

    codigo = models.UUIDField(

        default=uuid.uuid4,

        unique=True,

        editable=False

    )


    nombre_archivo = models.CharField(

        max_length=255

    )


    sha256 = models.CharField(

        max_length=64,

        editable=False

    )


    tamano_bytes = models.PositiveBigIntegerField()


    zona_horaria = models.CharField(

        max_length=30,

        choices=ZonaHoraria.choices,

        default=ZonaHoraria.BOLIVIA

    )


    # ESTADO DEL PROCESAMIENTO

    estado = models.CharField(

        max_length=20,

        choices=Estado.choices,

        default=Estado.RECIBIDA

    )


    # RESPONSABLE DE LA CARGA

    usuario = models.ForeignKey(

        settings.AUTH_USER_MODEL,

        on_delete=models.PROTECT,

        related_name='importaciones_denuncias'

    )


    confirmado_por = models.ForeignKey(

        settings.AUTH_USER_MODEL,

        on_delete=models.PROTECT,

        null=True,

        blank=True,

        related_name='importaciones_denuncias_confirmadas'

    )


    # RESULTADOS DE VALIDACION

    resumen_validacion = models.JSONField(

        default=dict,

        blank=True

    )


    # RESULTADOS DEFINITIVOS

    resumen_aplicacion = models.JSONField(

        default=dict,

        blank=True

    )


    mensaje_error = models.CharField(

        max_length=500,

        blank=True

    )


    # CONTROL DE FECHAS

    fecha_creacion = models.DateTimeField(

        auto_now_add=True

    )


    fecha_actualizacion = models.DateTimeField(

        auto_now=True

    )


    fecha_validacion = models.DateTimeField(

        null=True,

        blank=True

    )


    fecha_confirmacion = models.DateTimeField(

        null=True,

        blank=True

    )


    fecha_inicio = models.DateTimeField(

        null=True,

        blank=True

    )


    fecha_finalizacion = models.DateTimeField(

        null=True,

        blank=True

    )


    class Meta:

        db_table = 'bi_denuncias_importaciones'

        verbose_name = 'Importación de denuncias'

        verbose_name_plural = 'Importaciones de denuncias'

        ordering = [

            '-fecha_creacion',

            '-id',

        ]

        indexes = [

            models.Index(

                fields=[

                    'estado',

                    'fecha_creacion',

                ],

                name='bi_den_imp_estado_fecha_idx'

            ),

            models.Index(

                fields=[

                    'sha256',

                ],

                name='bi_den_imp_hash_idx'

            ),

        ]

        constraints = [

            models.CheckConstraint(

                condition=models.Q(

                    tamano_bytes__gte=1,

                    tamano_bytes__lte=31457280,

                ),

                name='bi_den_imp_tamano_valido'

            ),

            models.CheckConstraint(

                condition=models.Q(

                    estado__in=[

                        'RECIBIDA',

                        'VALIDADA',

                        'SOLICITADA',

                        'PROCESANDO',

                        'APLICADA',

                        'FALLIDA',

                        'CANCELADA',

                    ]

                ),

                name='bi_den_imp_estado_valido'

            ),

            models.CheckConstraint(

                condition=models.Q(

                    zona_horaria__in=[

                        'America/La_Paz',

                        'UTC',

                    ]

                ),

                name='bi_den_imp_zona_valida'

            ),

            models.CheckConstraint(

                condition=(

                    models.Q(

                        confirmado_por__isnull=True,

                        fecha_confirmacion__isnull=True,

                    )

                    |

                    models.Q(

                        confirmado_por__isnull=False,

                        fecha_confirmacion__isnull=False,

                    )

                ),

                name='bi_den_imp_confirmacion'

            ),

        ]


    def __str__(self):

        return (

            f'{self.nombre_archivo} | '

            f'{self.get_estado_display()}'

        )