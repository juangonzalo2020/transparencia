from auditoria.models import EventoAuditoria
from monitoreo.models import EstadoAlerta


# ==========================================
# CONFIGURACION DEL MOTOR
# ==========================================

CODIGO_MOTOR = 'motor-principal'

INTERVALO_EJECUCION_SEGUNDOS = 60

TAMANO_LOTE_EVENTOS = 1000

SOLAPAMIENTO_MINUTOS = 30

VENTANA_MAXIMA_MINUTOS = 1440

CLAVE_BLOQUEO_POSTGRESQL = 815001


# ==========================================
# ESTADOS DE ALERTAS
# ==========================================

ESTADOS_ALERTAS_ABIERTAS = (
    EstadoAlerta.NUEVA,
    EstadoAlerta.EN_REVISION,
    EstadoAlerta.EN_ATENCION,
)

ESTADOS_ALERTAS_CERRADAS = (
    EstadoAlerta.RESUELTA,
    EstadoAlerta.DESCARTADA,
)


# ==========================================
# ACCIONES DE AUDITORIA
# ==========================================

ACCIONES_EXPORTACION = (
    EventoAuditoria.Accion.EXPORTACION_PDF,
    EventoAuditoria.Accion.EXPORTACION_EXCEL,
    EventoAuditoria.Accion.EXPORTACION_CSV,
)

ACCIONES_PRIVILEGIOS = (
    EventoAuditoria.Accion.CREACION_USUARIO,
    EventoAuditoria.Accion.MODIFICACION_USUARIO,
    EventoAuditoria.Accion.CAMBIO_ROL,
)


# ==========================================
# RESULTADOS DE AUDITORIA
# ==========================================

RESULTADO_EXITOSO = (
    EventoAuditoria.Resultado.EXITOSO
)

RESULTADO_FALLIDO = (
    EventoAuditoria.Resultado.FALLIDO
)

RESULTADO_DENEGADO = (
    EventoAuditoria.Resultado.DENEGADO
)


# ==========================================
# MOTIVOS DE SEGURIDAD
# ==========================================

MOTIVO_FUERZA_BRUTA = 'BLOQUEO_FUERZA_BRUTA'

MOTIVOS_ACCESO_EXCLUIDOS = (
    'BLOQUEO_FUERZA_BRUTA',
    'CAMBIO_PASSWORD_PENDIENTE',
)


# ==========================================
# TRANSICIONES PERMITIDAS
# ==========================================

TRANSICIONES_ALERTAS = {

    EstadoAlerta.NUEVA: (
        EstadoAlerta.EN_REVISION,
        EstadoAlerta.DESCARTADA,
    ),

    EstadoAlerta.EN_REVISION: (
        EstadoAlerta.EN_ATENCION,
        EstadoAlerta.RESUELTA,
        EstadoAlerta.DESCARTADA,
    ),

    EstadoAlerta.EN_ATENCION: (
        EstadoAlerta.EN_REVISION,
        EstadoAlerta.RESUELTA,
        EstadoAlerta.DESCARTADA,
    ),

    EstadoAlerta.RESUELTA: (),

    EstadoAlerta.DESCARTADA: (),

}


# ==========================================
# LIMITES DE SEGURIDAD
# ==========================================

MAXIMO_LONGITUD_TITULO = 250

MAXIMO_LONGITUD_DESCRIPCION = 2000

MAXIMO_LONGITUD_ERROR = 250

MAXIMO_LONGITUD_NOMBRE_USUARIO = 150

MAXIMO_INTENTOS_NOTIFICACION = 5

INTERVALOS_REINTENTO_MINUTOS = (
    1,
    5,
    15,
    30,
)