from django.conf import settings
from django.db import models
from django.utils import timezone


# ==========================================
# EXCEPCION DE PROTECCION DE AUDITORIA
# ==========================================

class ErrorAuditoriaInmutable(Exception):

    pass


# ==========================================
# QUERYSET PROTEGIDO
# ==========================================

class EventoAuditoriaQuerySet(models.QuerySet):

    def update(self, **kwargs):

        raise ErrorAuditoriaInmutable(
            'No está permitido modificar registros de auditoría.'
        )

    def bulk_update(
        self,
        objs,
        fields,
        batch_size=None,
    ):

        raise ErrorAuditoriaInmutable(
            'No está permitida la modificación masiva '
            'de registros de auditoría.'
        )

    def update_or_create(self, *args, **kwargs):

        raise ErrorAuditoriaInmutable(
            'No está permitido actualizar registros de auditoría.'
        )

    def delete(self):

        raise ErrorAuditoriaInmutable(
            'No está permitida la eliminación '
            'de registros de auditoría.'
        )

    def bulk_create(
        self,
        objs,
        batch_size=None,
        ignore_conflicts=False,
        update_conflicts=False,
        update_fields=None,
        unique_fields=None,
    ):

        if update_conflicts or ignore_conflicts:

            raise ErrorAuditoriaInmutable(
                'No está permitido actualizar ni ignorar '
                'conflictos de registros de auditoría.'
            )

        return super().bulk_create(
            objs,
            batch_size=batch_size,
            ignore_conflicts=False,
            update_conflicts=False,
            update_fields=update_fields,
            unique_fields=unique_fields,
        )


# ==========================================
# MANAGER PROTEGIDO
# ==========================================

class EventoAuditoriaManager(
    models.Manager.from_queryset(
        EventoAuditoriaQuerySet
    )
):

    pass


# ==========================================
# MODELO DE AUDITORIA
# ==========================================

class EventoAuditoria(models.Model):

    objects = EventoAuditoriaManager()


    # ======================================
    # TIPOS DE EVENTOS
    # ======================================

    class Accion(models.TextChoices):

        LOGIN_EXITOSO = (
            'LOGIN_EXITOSO',
            'Inicio de sesión exitoso'
        )

        LOGIN_FALLIDO = (
            'LOGIN_FALLIDO',
            'Inicio de sesión fallido'
        )

        LOGOUT = (
            'LOGOUT',
            'Cierre de sesión'
        )

        CAMBIO_PASSWORD = (
            'CAMBIO_PASSWORD',
            'Cambio de contraseña'
        )

        ACCESO_DASHBOARD = (
            'ACCESO_DASHBOARD',
            'Acceso a dashboard'
        )

        CONSULTA_FILTROS = (
            'CONSULTA_FILTROS',
            'Consulta mediante filtros'
        )

        EXPORTACION_PDF = (
            'EXPORTACION_PDF',
            'Exportación PDF'
        )

        EXPORTACION_EXCEL = (
            'EXPORTACION_EXCEL',
            'Exportación Excel'
        )

        EXPORTACION_CSV = (
            'EXPORTACION_CSV',
            'Exportación CSV'
        )

        ACCESO_DENEGADO = (
            'ACCESO_DENEGADO',
            'Acceso denegado'
        )

        CREACION_USUARIO = (
            'CREACION_USUARIO',
            'Creación de usuario'
        )

        MODIFICACION_USUARIO = (
            'MODIFICACION_USUARIO',
            'Modificación de usuario'
        )

        CAMBIO_PERMISOS = (
            'CAMBIO_PERMISOS',
            'Cambio de permisos'
        )

        ACTIVACION_USUARIO = (
            'ACTIVACION_USUARIO',
            'Activación de usuario'
        )

        DESACTIVACION_USUARIO = (
            'DESACTIVACION_USUARIO',
            'Desactivación de usuario'
        )

        ELIMINACION_USUARIO = (
            'ELIMINACION_USUARIO',
            'Eliminación de usuario'
        )

        CAMBIO_ROL = (
            'CAMBIO_ROL',
            'Cambio de rol institucional'
        )

        RESTABLECIMIENTO_PASSWORD = (
            'RESTABLECIMIENTO_PASSWORD',
            'Restablecimiento administrativo de contraseña'
        )

        ASIGNACION_PERMISO = (
            'ASIGNACION_PERMISO',
            'Asignación de permiso'
        )

        REVOCACION_PERMISO = (
            'REVOCACION_PERMISO',
            'Revocación de permiso'
        )

        ELIMINACION_PERMISO = (
            'ELIMINACION_PERMISO',
            'Eliminación de permiso'
        )

        CREACION_DASHBOARD = (
            'CREACION_DASHBOARD',
            'Creación de dashboard'
        )

        MODIFICACION_DASHBOARD = (
            'MODIFICACION_DASHBOARD',
            'Modificación de dashboard'
        )

        ACTIVACION_DASHBOARD = (
            'ACTIVACION_DASHBOARD',
            'Activación de dashboard'
        )

        DESACTIVACION_DASHBOARD = (
            'DESACTIVACION_DASHBOARD',
            'Desactivación de dashboard'
        )

        ELIMINACION_DASHBOARD = (
            'ELIMINACION_DASHBOARD',
            'Eliminación de dashboard'
        )


        # ==================================
        # MONITOREO DE SEGURIDAD
        # ==================================

        MODIFICACION_REGLA = (
            'MODIFICACION_REGLA',
            'Modificación de regla de detección'
        )

        ACTIVACION_REGLA = (
            'ACTIVACION_REGLA',
            'Activación de regla de detección'
        )

        DESACTIVACION_REGLA = (
            'DESACTIVACION_REGLA',
            'Desactivación de regla de detección'
        )

        ACTIVACION_NOTIFICACION = (
            'ACTIVACION_NOTIFICACION',
            'Activación de notificaciones de seguridad'
        )

        DESACTIVACION_NOTIFICACION = (
            'DESACTIVACION_NOTIFICACION',
            'Desactivación de notificaciones de seguridad'
        )

        ASIGNACION_ALERTA = (
            'ASIGNACION_ALERTA',
            'Asignación de responsable de alerta'
        )

        CAMBIO_ESTADO_ALERTA = (
            'CAMBIO_ESTADO_ALERTA',
            'Cambio de estado de alerta'
        )

        CAMBIO_CRITICIDAD_ALERTA = (
            'CAMBIO_CRITICIDAD_ALERTA',
            'Cambio de criticidad de alerta'
        )

        OBSERVACION_ALERTA = (
            'OBSERVACION_ALERTA',
            'Registro de observación de alerta'
        )
        # ==================================
        # DESTINATARIOS DE NOTIFICACIONES
        # ==================================

        CREACION_DESTINATARIO = (
            'CREACION_DESTINATARIO',
            'Creación de destinatario de notificaciones'
        )

        MODIFICACION_DESTINATARIO = (
            'MODIFICACION_DESTINATARIO',
            'Modificación de destinatario de notificaciones'
        )

        ACTIVACION_DESTINATARIO = (
            'ACTIVACION_DESTINATARIO',
            'Activación de destinatario de notificaciones'
        )

        DESACTIVACION_DESTINATARIO = (
            'DESACTIVACION_DESTINATARIO',
            'Desactivación de destinatario de notificaciones'
        )


        # ==================================
        # ERRORES DEL SISTEMA
        # ==================================

        ERROR_SISTEMA = (
            'ERROR_SISTEMA',
            'Error del sistema'
        )
        # IMPORTACION DE INFORMACION BI

        CARGA_IMPORTACION = (
            'CARGA_IMPORTACION',
            'Carga de archivo de importación'
        )

        VALIDACION_IMPORTACION = (
            'VALIDACION_IMPORTACION',
            'Validación de importación'
        )

        CONFIRMACION_IMPORTACION = (
            'CONFIRMACION_IMPORTACION',
            'Confirmación de importación'
        )

        CANCELACION_IMPORTACION = (
            'CANCELACION_IMPORTACION',
            'Cancelación de importación'
        )

        EJECUCION_IMPORTACION = (
            'EJECUCION_IMPORTACION',
            'Ejecución de importación'
        )

    # ======================================
    # RESULTADO DEL EVENTO
    # ======================================

    class Resultado(models.TextChoices):

        EXITOSO = 'EXITOSO', 'Exitoso'

        FALLIDO = 'FALLIDO', 'Fallido'

        DENEGADO = 'DENEGADO', 'Denegado'


    # ======================================
    # INFORMACION DEL USUARIO
    # ======================================

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='eventos_auditoria',
        verbose_name='Usuario'
    )

    nombre_usuario = models.CharField(
        max_length=150,
        blank=True,
        verbose_name='Nombre de usuario'
    )

    nombre_completo = models.CharField(
        max_length=300,
        blank=True,
        verbose_name='Nombre completo'
    )

    rol_usuario = models.CharField(
        max_length=30,
        blank=True,
        verbose_name='Rol del usuario'
    )


    # ======================================
    # INFORMACION DEL EVENTO
    # ======================================

    accion = models.CharField(
        max_length=40,
        choices=Accion.choices,
        verbose_name='Acción'
    )

    resultado = models.CharField(
        max_length=15,
        choices=Resultado.choices,
        default=Resultado.EXITOSO,
        verbose_name='Resultado'
    )

    modulo = models.CharField(
        max_length=100,
        blank=True,
        verbose_name='Módulo'
    )

    recurso = models.CharField(
        max_length=200,
        blank=True,
        verbose_name='Recurso'
    )

    descripcion = models.TextField(
        blank=True,
        verbose_name='Descripción del evento'
    )


    # ======================================
    # INFORMACION ADICIONAL
    # ======================================

    detalles = models.JSONField(
        default=dict,
        blank=True,
        verbose_name='Detalles adicionales'
    )

    cantidad_registros = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name='Cantidad de registros'
    )


    # ======================================
    # INFORMACION DE LA SOLICITUD HTTP
    # ======================================

    direccion_ip = models.GenericIPAddressField(
        null=True,
        blank=True,
        verbose_name='Dirección IP'
    )

    agente_usuario = models.CharField(
        max_length=500,
        blank=True,
        verbose_name='Navegador o dispositivo'
    )

    metodo_http = models.CharField(
        max_length=10,
        blank=True,
        verbose_name='Método HTTP'
    )

    ruta = models.CharField(
        max_length=500,
        blank=True,
        verbose_name='Ruta solicitada'
    )

    codigo_http = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        verbose_name='Código HTTP'
    )


    # ======================================
    # FECHA Y HORA
    # ======================================

    fecha_evento = models.DateTimeField(
        default=timezone.now,
        editable=False,
        verbose_name='Fecha y hora del evento'
    )


    # ======================================
    # CONFIGURACION DEL MODELO
    # ======================================

    class Meta:

        db_table = 'auditoria_eventos'

        verbose_name = 'Evento de auditoría'

        verbose_name_plural = 'Eventos de auditoría'

        ordering = ['-fecha_evento', '-id']

        default_permissions = ('view',)

        base_manager_name = 'objects'

        default_manager_name = 'objects'

        indexes = [

            models.Index(
                fields=['-fecha_evento'],
                name='aud_fecha_idx'
            ),

            models.Index(
                fields=['accion', '-fecha_evento'],
                name='aud_accion_fecha_idx'
            ),

            models.Index(
                fields=['usuario', '-fecha_evento'],
                name='aud_usuario_fecha_idx'
            ),

            models.Index(
                fields=['modulo', '-fecha_evento'],
                name='aud_modulo_fecha_idx'
            ),

            models.Index(
                fields=['resultado', '-fecha_evento'],
                name='aud_resultado_fecha_idx'
            ),

        ]


    # ======================================
    # PROTECCION DE GUARDADO
    # ======================================

    def save(
        self,
        *,
        force_insert=False,
        force_update=False,
        using=None,
        update_fields=None,
    ):

        if not self._state.adding:

            raise ErrorAuditoriaInmutable(
                'Los registros de auditoría existentes '
                'no pueden modificarse.'
            )

        if force_update or update_fields is not None:

            raise ErrorAuditoriaInmutable(
                'No está permitido actualizar '
                'registros de auditoría.'
            )

        # Forzar INSERT evita que Django actualice
        # un registro existente por coincidencia de PK.

        return super().save(
            force_insert=True,
            force_update=False,
            using=using,
            update_fields=None,
        )


    # ======================================
    # PROTECCION DE ELIMINACION
    # ======================================

    def delete(
        self,
        using=None,
        keep_parents=False,
    ):

        raise ErrorAuditoriaInmutable(
            'Los registros de auditoría '
            'no pueden eliminarse.'
        )


    # ======================================
    # REPRESENTACION DEL EVENTO
    # ======================================

    def __str__(self):

        usuario = (
            self.nombre_usuario
            or 'Usuario no identificado'
        )

        return (
            f'{usuario} | '
            f'{self.get_accion_display()} | '
            f'{self.fecha_evento:%d/%m/%Y %H:%M:%S}'
        )