import hashlib
import hmac
import logging
import tempfile

from pathlib import Path
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone

from .models import (
    ImportacionDenuncia,
    RegistroDenuncia,
)

from .carga_archivos import (
    obtener_ruta_importacion,
    validar_estructura_xlsx,
)

from .management.commands.importar_denuncias import (
    Command as ImportadorExcel,
    CLAVE_BLOQUEO_IMPORTACION,
)


logger = logging.getLogger(__name__)


# ==========================================
# CONFIGURACION GENERAL
# ==========================================

USUARIO_IMPORTADOR = 'importador_denuncias'

BASE_DATOS_AUTORIZADA = 'dashboard_db'

ESQUEMA_AUTORIZADO = 'plataforma'

TAMANO_MAXIMO_ARCHIVO = 30 * 1024 * 1024

CAMPOS_RESUMEN = (

    'registros_validos',

    'nuevos',

    'actualizados',

    'sin_cambios',

    'eliminados',

)


# ==========================================
# EXCEPCIONES CONTROLADAS
# ==========================================

class ErrorMotorImportaciones(Exception):

    pass


# ==========================================
# VERIFICAR CONEXION POSTGRESQL
# ==========================================

def verificar_conexion_motor():

    if not settings.USE_TZ:

        raise ErrorMotorImportaciones(
            'USE_TZ debe estar habilitado.'
        )

    with connection.cursor() as cursor:

        cursor.execute(
            """
            SELECT
                current_user,
                session_user,
                current_database(),
                current_schema()
            """
        )

        resultado = cursor.fetchone()

    esperado = (

        USUARIO_IMPORTADOR,

        USUARIO_IMPORTADOR,

        BASE_DATOS_AUTORIZADA,

        ESQUEMA_AUTORIZADO,

    )

    if resultado != esperado:

        raise ErrorMotorImportaciones(
            'Conexion PostgreSQL no autorizada '
            'para el procesamiento de importaciones.'
        )

    return resultado


# ==========================================
# OBTENER BLOQUEO EXCLUSIVO
# ==========================================

def obtener_bloqueo_importacion():

    with connection.cursor() as cursor:

        cursor.execute(

            'SELECT pg_try_advisory_xact_lock(%s)',

            [CLAVE_BLOQUEO_IMPORTACION],

        )

        return bool(cursor.fetchone()[0])


# ==========================================
# VALIDAR RESUMEN DE IMPORTACION
# ==========================================

def normalizar_resumen(resumen):

    if not isinstance(resumen, dict):

        raise ErrorMotorImportaciones(
            'Resumen de importacion incorrecto.'
        )

    resultado = {}

    for campo in CAMPOS_RESUMEN:

        valor = resumen.get(campo)

        if type(valor) is not int or valor < 0:

            raise ErrorMotorImportaciones(
                'Cantidad de registros incorrecta.'
            )

        resultado[campo] = valor

    total = (

        resultado['nuevos']

        + resultado['actualizados']

        + resultado['sin_cambios']

    )

    if total != resultado['registros_validos']:

        raise ErrorMotorImportaciones(
            'El resumen no es coherente.'
        )

    if resultado['eliminados'] != 0:

        raise ErrorMotorImportaciones(
            'No se permite eliminar denuncias.'
        )

    return resultado


# ==========================================
# LEER COPIA VERIFICADA DEL EXCEL
# ==========================================

def leer_archivo_confirmado(importacion):

    ruta = obtener_ruta_importacion(
        importacion.codigo
    )

    if not ruta.is_file():

        raise ErrorMotorImportaciones(
            'Archivo de importacion no disponible.'
        )

    with ruta.open('rb') as archivo:

        contenido = archivo.read(
            TAMANO_MAXIMO_ARCHIVO + 1
        )

    if not contenido:

        raise ErrorMotorImportaciones(
            'Archivo vacio.'
        )

    if len(contenido) > TAMANO_MAXIMO_ARCHIVO:

        raise ErrorMotorImportaciones(
            'Archivo superior al limite permitido.'
        )

    if len(contenido) != importacion.tamano_bytes:

        raise ErrorMotorImportaciones(
            'El tamano del archivo fue modificado.'
        )

    hash_actual = hashlib.sha256(
        contenido
    ).hexdigest()

    if not hmac.compare_digest(
        hash_actual,
        importacion.sha256,
    ):

        raise ErrorMotorImportaciones(
            'La integridad del archivo no es valida.'
        )

    zona = ZoneInfo(
        importacion.zona_horaria
    )

    # VALIDAR Y PROCESAR LOS MISMOS BYTES

    with tempfile.TemporaryDirectory(
        prefix='bi_importacion_'
    ) as directorio:

        copia = Path(directorio) / 'archivo.xlsx'

        copia.write_bytes(contenido)

        validar_estructura_xlsx(copia)

        importador = ImportadorExcel()

        registros = importador.leer_excel(
            copia,
            zona,
        )

    return registros


# ==========================================
# CONSTRUIR RESUMEN DE REGISTROS
# ==========================================

def construir_resumen(registros, resultado):

    resumen = {

        'registros_validos': len(registros),

        'nuevos': resultado['nuevos'],

        'actualizados': resultado['actualizados'],

        'sin_cambios': resultado['sin_cambios'],

        'eliminados': 0,

    }

    return normalizar_resumen(resumen)


# ==========================================
# EJECUTAR IMPORTACION
# ==========================================

def aplicar_importacion(importacion):

    registros = leer_archivo_confirmado(
        importacion
    )

    importador = ImportadorExcel()

    resumen_aprobado = normalizar_resumen(
        importacion.resumen_validacion
    )

    # SIMULACION ANTES DE APLICAR

    resultado_simulacion = importador.procesar_registros(

        registros,

        aplicar=False,

    )

    resumen_actual = construir_resumen(

        registros,

        resultado_simulacion,

    )

    if resumen_actual != resumen_aprobado:

        raise ErrorMotorImportaciones(
            'La simulacion actual difiere de la aprobada. '
            'Debe realizarse una nueva importacion.'
        )

    total_antes = RegistroDenuncia.objects.count()

    # APLICAR CAMBIOS

    resultado_aplicado = importador.procesar_registros(

        registros,

        aplicar=True,

    )

    resumen_aplicado = construir_resumen(

        registros,

        resultado_aplicado,

    )

    if resumen_aplicado != resumen_actual:

        raise ErrorMotorImportaciones(
            'Los resultados aplicados no coinciden '
            'con la simulacion.'
        )

    total_despues = RegistroDenuncia.objects.count()

    if total_despues != (
        total_antes + resumen_aplicado['nuevos']
    ):

        raise ErrorMotorImportaciones(
            'El total final de registros no es coherente.'
        )

    resumen_aplicado['total_antes'] = total_antes

    resumen_aplicado['total_despues'] = total_despues

    return resumen_aplicado


# ==========================================
# PROCESAR LA SIGUIENTE IMPORTACION
# ==========================================

def procesar_siguiente_importacion(codigo=None):

    verificar_conexion_motor()

    with transaction.atomic(durable=True):

        if not obtener_bloqueo_importacion():

            return {
                'estado': 'OCUPADO',
            }

        queryset = (
            ImportacionDenuncia.objects
            .select_for_update()
            .filter(
                estado=ImportacionDenuncia.Estado.SOLICITADA
            )
            .order_by(
                'fecha_confirmacion',
                'id',
            )
        )

        if codigo is not None:

            queryset = queryset.filter(
                codigo=codigo
            )

        importacion = queryset.first()

        if importacion is None:

            return {
                'estado': 'SIN_PENDIENTES',
            }

        # VERIFICAR CONFIRMACION

        if (
            importacion.confirmado_por_id is None

            or importacion.fecha_confirmacion is None

            or importacion.fecha_validacion is None
        ):

            raise ErrorMotorImportaciones(
                'La importacion no tiene '
                'una confirmacion valida.'
            )

        # ======================================
        # INICIO DEL PROCESAMIENTO
        # ======================================

        importacion.estado = (
            ImportacionDenuncia.Estado.PROCESANDO
        )

        importacion.fecha_inicio = timezone.now()

        importacion.save(

            update_fields=[

                'estado',

                'fecha_inicio',

                'fecha_actualizacion',

            ]

        )

        try:

            # ==================================
            # TRANSACCION DE APLICACION
            # ==================================

            with transaction.atomic():

                resumen = aplicar_importacion(
                    importacion
                )

                importacion.estado = (
                    ImportacionDenuncia.Estado.APLICADA
                )

                importacion.resumen_aplicacion = resumen

                importacion.mensaje_error = ''

                importacion.fecha_finalizacion = timezone.now()

                importacion.save(

                    update_fields=[

                        'estado',

                        'resumen_aplicacion',

                        'mensaje_error',

                        'fecha_finalizacion',

                        'fecha_actualizacion',

                    ]

                )

        except Exception as error:

            # LOS CAMBIOS DEL BLOQUE ANTERIOR
            # SON REVERTIDOS ANTES DE CONTINUAR

            logger.error(

                'Importacion %s fallida. Tipo: %s',

                importacion.codigo,

                type(error).__name__,

            )

            importacion.estado = (
                ImportacionDenuncia.Estado.FALLIDA
            )

            importacion.resumen_aplicacion = {}

            importacion.mensaje_error = (
                'El procesamiento no pudo completarse. '
                'Los cambios fueron revertidos.'
            )

            importacion.fecha_finalizacion = timezone.now()

            # EL TRIGGER REGISTRA LA AUDITORIA FALLIDA

            importacion.save(

                update_fields=[

                    'estado',

                    'resumen_aplicacion',

                    'mensaje_error',

                    'fecha_finalizacion',

                    'fecha_actualizacion',

                ]

            )

            return {

                'estado': 'FALLIDA',

                'codigo': str(importacion.codigo),

                'tipo_error': type(error).__name__,

            }

        # EL TRIGGER REGISTRA LA AUDITORIA EXITOSA

        return {

            'estado': 'APLICADA',

            'codigo': str(importacion.codigo),

            'resumen': resumen,

        }