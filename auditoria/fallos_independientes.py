import json
import logging
import os
import re

from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.utils import timezone


logger = logging.getLogger(__name__)


# ==========================================
# CONFIGURACION GENERAL
# ==========================================

CODIGO_EVENTO = 'FALLO_AUDITORIA_OBLIGATORIA'

VERSION_REGISTRO = 1


# ==========================================
# DIRECTORIO INDEPENDIENTE
# ==========================================

def obtener_directorio_fallos():

    return (
        Path(settings.BASE_DIR)
        / 'logs'
        / 'fallos_auditoria'
        / 'pendientes'
    )


# ==========================================
# NORMALIZAR TIPO DE ERROR
# ==========================================

def obtener_tipo_error_seguro(error):

    nombre = type(error).__name__

    nombre = re.sub(
        r'[^a-zA-Z0-9_]',
        '',
        nombre
    )

    return nombre[:100] or 'ErrorDesconocido'


# ==========================================
# CONSTRUIR REGISTRO INDEPENDIENTE
# ==========================================

def construir_registro(error):

    return {

        'version': VERSION_REGISTRO,

        'id': uuid4().hex,

        'codigo': CODIGO_EVENTO,

        'modulo': 'auditoria',

        'criticidad': 'CRITICA',

        'fecha_evento': (
            timezone.now().isoformat()
        ),

        'tipo_error': (
            obtener_tipo_error_seguro(error)
        ),

        'descripcion': (
            'No fue posible registrar '
            'la auditoria obligatoria.'
        ),

    }


# ==========================================
# ESCRITURA INDEPENDIENTE DEL REGISTRO
# ==========================================

def registrar_fallo_auditoria(
    error,
    directorio=None
):

    archivo_temporal = None

    try:

        if directorio is None:

            directorio = (
                obtener_directorio_fallos()
            )

        directorio = Path(directorio)

        directorio.mkdir(
            parents=True,
            exist_ok=True
        )

        registro = construir_registro(error)

        identificador = registro['id']

        archivo_final = (
            directorio
            / f'{identificador}.json'
        )

        archivo_temporal = (
            directorio
            / f'.{identificador}.tmp'
        )

        # Escribir primero en archivo temporal.

        with archivo_temporal.open(
            'x',
            encoding='utf-8',
            newline='\n'
        ) as archivo:

            json.dump(

                registro,

                archivo,

                ensure_ascii=False,

                sort_keys=True,

                indent=4,

            )

            archivo.write('\n')

            archivo.flush()

            os.fsync(archivo.fileno())

        # Publicar el registro completo mediante
        # reemplazo dentro del mismo directorio.

        os.replace(
            archivo_temporal,
            archivo_final
        )

        return identificador

    except Exception:

        # Un fallo del almacenamiento independiente
        # no debe ocultar el fallo original.

        try:

            logger.critical(
                'No fue posible almacenar '
                'el fallo independiente de auditoria.'
            )

        except Exception:

            pass

        return None

    finally:

        if archivo_temporal is not None:

            try:

                archivo_temporal.unlink(
                    missing_ok=True
                )

            except OSError:

                pass