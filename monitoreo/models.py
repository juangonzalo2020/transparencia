
from django.conf import settings
from django.db import models
from django.db.models import Q, F
from django.utils import timezone


# ==========================================
# CLASIFICACION DE CRITICIDAD
# ==========================================

class Criticidad(models.TextChoices):

    CRITICA = 'CRITICA', 'Crítica'
    ALTA = 'ALTA', 'Alta'
    MEDIA = 'MEDIA', 'Media'
    BAJA = 'BAJA', 'Baja'


# ==========================================
# ESTADOS DE ALERTAS
# ==========================================

class EstadoAlerta(models.TextChoices):

    NUEVA = 'NUEVA', 'Nueva'
    EN_REVISION = 'EN_REVISION', 'En revisión'
    EN_ATENCION = 'EN_ATENCION', 'En atención'
    RESUELTA = 'RESUELTA', 'Resuelta'
    DESCARTADA = 'DESCARTADA', 'Descartada'


# ==========================================
# REGLAS DE DETECCION
# ==========================================

class ReglaDeteccion(models.Model):

    class Tipo(models.TextChoices):

        LOGIN_FALLIDO = (
            'LOGIN_FALLIDO',
            'Intentos fallidos de autenticación'
        )

        FUERZA_BRUTA = (
            'FUERZA_BRUTA',
            'Bloqueo por fuerza bruta'
        )

        ACCESO_DENEGADO = (
            'ACCESO_DENEGADO',
            'Accesos no autorizados'
        )

        EXPORTACION_REITERADA = (
            'EXPORTACION_REITERADA',
            'Exportaciones reiteradas'
        )

        EXPORTACION_MASIVA = (
            'EXPORTACION_MASIVA',
            'Exportación masiva'
        )

        ELEVACION_PRIVILEGIOS = (
            'ELEVACION_PRIVILEGIOS',
            'Elevación de privilegios'
        )

        FALLO_AUDITORIA = (
            'FALLO_AUDITORIA',
            'Fallo de auditoría obligatoria'
        )

        FUERA_HORARIO = (
            'FUERA_HORARIO',
            'Acceso fuera de horario'
        )

        ERROR_SISTEMA = (
            'ERROR_SISTEMA',
            'Errores reiterados del sistema'
        )

    codigo = models.SlugField(
        max_length=100,
        unique=True
    )

    nombre = models.CharField(
        max_length=200
    )

    descripcion = models.TextField(
        blank=True
    )

    tipo = models.CharField(
        max_length=40,
        choices=Tipo.choices
    )

    criticidad = models.CharField(
        max_length=10,
        choices=Criticidad.choices,
        default=Criticidad.MEDIA
    )

    umbral = models.PositiveIntegerField(
        default=1
    )

    ventana_minutos = models.PositiveIntegerField(
        default=15
    )

    intervalo_repeticion_minutos = (
        models.PositiveIntegerField(
            default=30
        )
    )

    configuracion = models.JSONField(
        default=dict,
        blank=True
    )

    activa = models.BooleanField(
        default=False
    )

    notificar = models.BooleanField(
        default=False
    )

    fecha_creacion = models.DateTimeField(
        auto_now_add=True
    )

    fecha_actualizacion = models.DateTimeField(
        auto_now=True
    )

    class Meta:

        db_table = 'monitoreo_reglas'

        verbose_name = 'Regla de detección'

        verbose_name_plural = 'Reglas de detección'

        ordering = ['nombre']

        constraints = [

            models.CheckConstraint(
                condition=Q(umbral__gte=1),
                name='mon_regla_umbral_valido'
            ),

            models.CheckConstraint(
                condition=Q(ventana_minutos__gte=1),
                name='mon_regla_ventana_valida'
            ),

            models.CheckConstraint(
                condition=Q(
                    intervalo_repeticion_minutos__gte=1
                ),
                name='mon_regla_intervalo_valido'
            ),

            models.CheckConstraint(
                condition=Q(
                    criticidad__in=Criticidad.values
                ),
                name='mon_regla_criticidad_valida'
            ),

        ]

    def __str__(self):

        return self.nombre


# ==========================================
# ALERTAS DE SEGURIDAD
# ==========================================

class AlertaSeguridad(models.Model):

    codigo = models.UUIDField(
        default=__import__('uuid').uuid4,
        unique=True,
        editable=False
    )

    regla = models.ForeignKey(
        ReglaDeteccion,
        on_delete=models.PROTECT,
        related_name='alertas'
    )

    titulo = models.CharField(
        max_length=250
    )

    descripcion = models.TextField()

    criticidad = models.CharField(
        max_length=10,
        choices=Criticidad.choices
    )

    estado = models.CharField(
        max_length=20,
        choices=EstadoAlerta.choices,
        default=EstadoAlerta.NUEVA
    )

    usuario_afectado = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='alertas_seguridad'
    )

    nombre_usuario = models.CharField(
        max_length=150,
        blank=True
    )

    direccion_ip = models.GenericIPAddressField(
        null=True,
        blank=True
    )

    clave_agrupacion = models.CharField(
        max_length=64
    )

    huella = models.CharField(
        max_length=64,
        unique=True,
        editable=False
    )

    cantidad_eventos = models.PositiveIntegerField(
        default=1
    )

    cantidad_registros = models.PositiveBigIntegerField(
        null=True,
        blank=True
    )

    detalles = models.JSONField(
        default=dict,
        blank=True
    )

    fecha_primer_evento = models.DateTimeField()

    fecha_ultimo_evento = models.DateTimeField()

    fecha_deteccion = models.DateTimeField(
        default=timezone.now
    )

    fecha_actualizacion = models.DateTimeField(
        auto_now=True
    )

    fecha_cierre = models.DateTimeField(
        null=True,
        blank=True
    )

    responsable = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='alertas_asignadas'
    )

    eventos = models.ManyToManyField(
        'auditoria.EventoAuditoria',
        through='AlertaEvento',
        related_name='alertas_monitoreo',
        blank=True
    )

    class Meta:

        db_table = 'monitoreo_alertas'

        verbose_name = 'Alerta de seguridad'

        verbose_name_plural = 'Alertas de seguridad'

        ordering = ['-fecha_deteccion', '-id']

        indexes = [

            models.Index(
                fields=['estado', '-fecha_deteccion'],
                name='mon_alerta_estado_fecha_idx'
            ),

            models.Index(
                fields=['criticidad', '-fecha_deteccion'],
                name='mon_alerta_critic_fecha_idx'
            ),

            models.Index(
                fields=['regla', 'clave_agrupacion'],
                name='mon_alerta_grupo_idx'
            ),

            models.Index(
                fields=['usuario_afectado', '-fecha_deteccion'],
                name='mon_alerta_usuario_idx'
            ),

        ]

        constraints = [

            models.CheckConstraint(
                condition=Q(
                    fecha_ultimo_evento__gte=F(
                        'fecha_primer_evento'
                    )
                ),
                name='mon_alerta_fechas_validas'
            ),

            models.CheckConstraint(
                condition=Q(cantidad_eventos__gte=1),
                name='mon_alerta_cantidad_valida'
            ),

            models.CheckConstraint(
                condition=Q(
                    estado__in=EstadoAlerta.values
                ),
                name='mon_alerta_estado_valido'
            ),

            models.CheckConstraint(
                condition=Q(
                    criticidad__in=Criticidad.values
                ),
                name='mon_alerta_critic_valida'
            ),

            models.CheckConstraint(
                condition=(
                    Q(
                        estado__in=[
                            EstadoAlerta.RESUELTA,
                            EstadoAlerta.DESCARTADA,
                        ],
                        fecha_cierre__isnull=False
                    )
                    |
                    Q(
                        estado__in=[
                            EstadoAlerta.NUEVA,
                            EstadoAlerta.EN_REVISION,
                            EstadoAlerta.EN_ATENCION,
                        ],
                        fecha_cierre__isnull=True
                    )
                ),
                name='mon_alerta_cierre_coherente'
            ),

            models.UniqueConstraint(
                fields=['regla', 'clave_agrupacion'],
                condition=Q(
                    estado__in=[
                        EstadoAlerta.NUEVA,
                        EstadoAlerta.EN_REVISION,
                        EstadoAlerta.EN_ATENCION,
                    ]
                ),
                name='mon_alerta_abierta_unica'
            ),

        ]

    def __str__(self):

        return (
            f'{self.get_criticidad_display()} | '
            f'{self.titulo}'
        )


# ==========================================
# VINCULACION CON EVENTOS DE AUDITORIA
# ==========================================

class AlertaEvento(models.Model):

    alerta = models.ForeignKey(
        AlertaSeguridad,
        on_delete=models.PROTECT,
        related_name='evidencias'
    )

    evento = models.ForeignKey(
        'auditoria.EventoAuditoria',
        on_delete=models.PROTECT,
        related_name='vinculos_monitoreo'
    )

    fecha_vinculacion = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:

        db_table = 'monitoreo_alerta_eventos'

        verbose_name = 'Evento asociado a alerta'

        verbose_name_plural = (
            'Eventos asociados a alertas'
        )

        constraints = [

            models.UniqueConstraint(
                fields=['alerta', 'evento'],
                name='mon_alerta_evento_unico'
            ),

        ]

    def __str__(self):

        return (
            f'Alerta {self.alerta_id} | '
            f'Evento {self.evento_id}'
        )


# ==========================================
# HISTORIAL DE ACTUACIONES
# ==========================================

class ActuacionAlerta(models.Model):

    class Tipo(models.TextChoices):

        DETECCION = 'DETECCION', 'Detección automática'

        ASIGNACION = 'ASIGNACION', 'Asignación'

        CAMBIO_ESTADO = (
            'CAMBIO_ESTADO',
            'Cambio de estado'
        )

        CAMBIO_CRITICIDAD = (
            'CAMBIO_CRITICIDAD',
            'Cambio de criticidad'
        )

        OBSERVACION = 'OBSERVACION', 'Observación'

        ACTUALIZACION = (
            'ACTUALIZACION',
            'Actualización automática'
        )

    alerta = models.ForeignKey(
        AlertaSeguridad,
        on_delete=models.PROTECT,
        related_name='actuaciones'
    )

    funcionario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='actuaciones_monitoreo'
    )

    tipo = models.CharField(
        max_length=30,
        choices=Tipo.choices
    )

    descripcion = models.TextField()

    estado_anterior = models.CharField(
        max_length=20,
        choices=EstadoAlerta.choices,
        blank=True
    )

    estado_nuevo = models.CharField(
        max_length=20,
        choices=EstadoAlerta.choices,
        blank=True
    )

    detalles = models.JSONField(
        default=dict,
        blank=True
    )

    fecha_registro = models.DateTimeField(
        default=timezone.now,
        editable=False
    )

    class Meta:

        db_table = 'monitoreo_actuaciones'

        verbose_name = 'Actuación de alerta'

        verbose_name_plural = 'Actuaciones de alertas'

        ordering = ['-fecha_registro', '-id']

        indexes = [

            models.Index(
                fields=['alerta', '-fecha_registro'],
                name='mon_actuacion_fecha_idx'
            ),

        ]

    def __str__(self):

        return (
            f'{self.alerta_id} | '
            f'{self.get_tipo_display()}'
        )


# ==========================================
# NOTIFICACIONES
# ==========================================

class NotificacionAlerta(models.Model):

    class Estado(models.TextChoices):

        PENDIENTE = 'PENDIENTE', 'Pendiente'
        PROCESANDO = 'PROCESANDO', 'Procesando'
        ENVIADA = 'ENVIADA', 'Enviada'
        FALLIDA = 'FALLIDA', 'Fallida'
        CANCELADA = 'CANCELADA', 'Cancelada'

    alerta = models.ForeignKey(
        AlertaSeguridad,
        on_delete=models.PROTECT,
        related_name='notificaciones'
    )

    destinatario = models.EmailField()

    asunto = models.CharField(
        max_length=250
    )

    estado = models.CharField(
        max_length=15,
        choices=Estado.choices,
        default=Estado.PENDIENTE
    )

    intentos = models.PositiveIntegerField(
        default=0
    )

    clave_envio = models.CharField(
        max_length=64,
        unique=True,
        editable=False
    )

    ultimo_error = models.CharField(
        max_length=250,
        blank=True
    )

    fecha_creacion = models.DateTimeField(
        auto_now_add=True
    )

    fecha_ultimo_intento = models.DateTimeField(
        null=True,
        blank=True
    )

    fecha_proximo_intento = models.DateTimeField(
        null=True,
        blank=True
    )

    fecha_envio = models.DateTimeField(
        null=True,
        blank=True
    )

    class Meta:

        db_table = 'monitoreo_notificaciones'

        verbose_name = 'Notificación de alerta'

        verbose_name_plural = 'Notificaciones de alertas'

        ordering = ['-fecha_creacion']

        indexes = [

            models.Index(
                fields=['estado', 'fecha_proximo_intento'],
                name='mon_notificacion_estado_idx'
            ),

        ]

    def __str__(self):

        return (
            f'{self.alerta_id} | '
            f'{self.get_estado_display()}'
        )


# ==========================================
# CONTROL DEL MOTOR DE MONITOREO
# ==========================================

class ControlMonitoreo(models.Model):

    codigo = models.SlugField(
        max_length=100,
        unique=True
    )

    ultima_ejecucion = models.DateTimeField(
        null=True,
        blank=True
    )

    ultimo_procesamiento_exitoso = models.DateTimeField(
        null=True,
        blank=True
    )

    ultimo_evento_id = models.PositiveBigIntegerField(
        default=0
    )

    ultima_fecha_evento = models.DateTimeField(
        null=True,
        blank=True
    )

    en_ejecucion = models.BooleanField(
        default=False
    )

    fecha_inicio_ejecucion = models.DateTimeField(
        null=True,
        blank=True
    )

    eventos_procesados = models.PositiveBigIntegerField(
        default=0
    )

    alertas_generadas = models.PositiveBigIntegerField(
        default=0
    )

    errores = models.PositiveIntegerField(
        default=0
    )

    ultimo_error = models.CharField(
        max_length=250,
        blank=True
    )

    fecha_actualizacion = models.DateTimeField(
        auto_now=True
    )

    class Meta:

        db_table = 'monitoreo_control'

        verbose_name = 'Control de monitoreo'

        verbose_name_plural = 'Controles de monitoreo'

        ordering = ['codigo']

    def __str__(self):

        return self.codigo


# ==========================================
# DESTINATARIOS AUTORIZADOS DE NOTIFICACIONES
# ==========================================

class DestinatarioNotificacion(models.Model):

    nombre_completo = models.CharField(
        max_length=200,
        verbose_name='Nombre completo'
    )

    correo = models.EmailField(
        max_length=254,
        unique=True,
        verbose_name='Correo electrónico'
    )

    cargo = models.CharField(
        max_length=200,
        blank=True
    )

    unidad = models.CharField(
        max_length=200,
        blank=True
    )

    recibir_criticas = models.BooleanField(
        default=True,
        verbose_name='Recibir alertas críticas'
    )

    recibir_altas = models.BooleanField(
        default=True,
        verbose_name='Recibir alertas altas'
    )

    recibir_medias = models.BooleanField(
        default=False,
        verbose_name='Recibir alertas medias'
    )

    recibir_bajas = models.BooleanField(
        default=False,
        verbose_name='Recibir alertas bajas'
    )

    activo = models.BooleanField(
        default=False
    )

    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='destinatarios_monitoreo_registrados',
        editable=False
    )

    fecha_creacion = models.DateTimeField(
        auto_now_add=True
    )

    fecha_actualizacion = models.DateTimeField(
        auto_now=True
    )

    class Meta:

        db_table = 'monitoreo_destinatarios'

        verbose_name = 'Destinatario de notificación'

        verbose_name_plural = (
            'Destinatarios de notificaciones'
        )

        ordering = ['nombre_completo', 'correo']

        constraints = [

            models.UniqueConstraint(
                models.functions.Lower('correo'),
                name='mon_dest_correo_unico_ci'
            ),

            models.CheckConstraint(
                condition=(
                    Q(activo=False)
                    |
                    Q(recibir_criticas=True)
                    |
                    Q(recibir_altas=True)
                    |
                    Q(recibir_medias=True)
                    |
                    Q(recibir_bajas=True)
                ),
                name='mon_dest_criticidad_valida'
            ),

        ]

    def clean(self):

        from django.core.exceptions import ValidationError

        super().clean()

        self.correo = (
            self.correo or ''
        ).strip().lower()

        self.nombre_completo = (
            self.nombre_completo or ''
        ).strip()

        self.cargo = (
            self.cargo or ''
        ).strip()

        self.unidad = (
            self.unidad or ''
        ).strip()

        errores = {}

        if not self.nombre_completo:

            errores['nombre_completo'] = (
                'Debe ingresar el nombre completo.'
            )

        duplicados = (
            type(self).objects
            .filter(correo__iexact=self.correo)
        )

        if self.pk is not None:

            duplicados = duplicados.exclude(
                pk=self.pk
            )

        if duplicados.exists():

            errores['correo'] = (
                'Este correo electrónico ya está registrado.'
            )

        if self.activo and not any((
            self.recibir_criticas,
            self.recibir_altas,
            self.recibir_medias,
            self.recibir_bajas,
        )):

            errores['activo'] = (
                'Debe seleccionar al menos un nivel '
                'de criticidad para activar el destinatario.'
            )

        if errores:

            raise ValidationError(errores)

    def save(self, *args, **kwargs):

        self.correo = (
            self.correo or ''
        ).strip().lower()

        self.full_clean()

        return super().save(*args, **kwargs)

    def acepta_criticidad(self, criticidad):

        if not self.activo:

            return False

        niveles = {

            Criticidad.CRITICA: self.recibir_criticas,

            Criticidad.ALTA: self.recibir_altas,

            Criticidad.MEDIA: self.recibir_medias,

            Criticidad.BAJA: self.recibir_bajas,

        }

        return niveles.get(criticidad, False)

    def __str__(self):

        return self.nombre_completo