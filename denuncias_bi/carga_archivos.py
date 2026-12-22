import hashlib
import re
import uuid
import zipfile

from pathlib import Path, PurePosixPath

from xml.sax.handler import ContentHandler

from zoneinfo import ZoneInfo

from defusedxml import sax

from defusedxml.common import DefusedXmlException

from xml.sax import SAXException

from django.conf import settings

from django.core.management.base import CommandError

from django.db import connection

from denuncias_bi.management.commands.importar_denuncias import (
    Command,
)


# ==========================================================
# CONFIGURACION DE SEGURIDAD
# ==========================================================

DIRECTORIO_IMPORTACIONES = (

    settings.BASE_DIR

    / 'datos'

    / 'importaciones_denuncias'

)


MAXIMO_ARCHIVO = 30 * 1024 * 1024

MAXIMO_DESCOMPRIMIDO = 200 * 1024 * 1024

MAXIMO_COMPONENTES = 1000


ZONAS_HORARIAS = (

    'America/La_Paz',

    'UTC',

)


# ==========================================================
# EXCEPCION CONTROLADA
# ==========================================================

class ErrorImportacion(ValueError):

    pass


# ==========================================================
# VALIDACION XML
# ==========================================================

class ValidadorXML(ContentHandler):

    def startElement(self, name, attrs):

        modo = attrs.get(
            'TargetMode',
            ''
        )

        if modo.lower() == 'external':

            raise ErrorImportacion(

                'No se permiten relaciones externas '

                'dentro del archivo Excel.'

            )


# ==========================================================
# NORMALIZAR NOMBRE ORIGINAL
# ==========================================================

def normalizar_nombre_archivo(nombre):

    nombre = str(nombre or '')

    nombre = nombre.replace('\\', '/')

    nombre = nombre.rsplit('/', 1)[-1]

    nombre = re.sub(

        r'[^A-Za-z0-9._-]',

        '_',

        nombre

    )

    nombre = nombre.strip('.')

    if not nombre.lower().endswith('.xlsx'):

        raise ErrorImportacion(

            'El archivo debe tener extensión XLSX.'

        )

    if len(nombre) > 255:

        raise ErrorImportacion(

            'Nombre de archivo demasiado largo.'

        )

    return nombre


# ==========================================================
# GUARDAR ARCHIVO EN DIRECTORIO PRIVADO
# ==========================================================

def guardar_archivo_privado(archivo):

    nombre_original = normalizar_nombre_archivo(
        archivo.name
    )

    if (

        archivo.size <= 0

        or archivo.size > MAXIMO_ARCHIVO

    ):

        raise ErrorImportacion(

            'Tamaño de archivo no permitido.'

        )

    DIRECTORIO_IMPORTACIONES.mkdir(

        parents=True,

        exist_ok=True

    )

    codigo = uuid.uuid4()

    ruta = DIRECTORIO_IMPORTACIONES / (

        f'{codigo.hex}.xlsx'

    )

    calculador_hash = hashlib.sha256()

    tamano_real = 0

    creado = False

    try:

        with ruta.open('xb') as destino:

            creado = True

            for bloque in archivo.chunks():

                tamano_real += len(bloque)

                if tamano_real > MAXIMO_ARCHIVO:

                    raise ErrorImportacion(

                        'El archivo supera el tamaño permitido.'

                    )

                calculador_hash.update(bloque)

                destino.write(bloque)

        if tamano_real == 0:

            raise ErrorImportacion(

                'El archivo está vacío.'

            )

        if tamano_real != archivo.size:

            raise ErrorImportacion(

                'El tamaño recibido no coincide.'

            )

    except Exception:

        if creado:

            ruta.unlink(missing_ok=True)

        raise

    return {

        'codigo': codigo,

        'nombre_archivo': nombre_original,

        'ruta': ruta,

        'sha256': calculador_hash.hexdigest(),

        'tamano_bytes': tamano_real,

    }


# ==========================================================
# OBTENER RUTA PRIVADA DESDE UUID
# ==========================================================

def obtener_ruta_importacion(codigo):

    try:

        codigo = uuid.UUID(
            str(codigo)
        )

    except (ValueError, TypeError):

        raise ErrorImportacion(

            'Código de importación inválido.'

        ) from None

    return DIRECTORIO_IMPORTACIONES / (

        f'{codigo.hex}.xlsx'

    )


# ==========================================================
# CALCULAR HASH DEL ARCHIVO
# ==========================================================

def calcular_hash_archivo(ruta):

    calculador_hash = hashlib.sha256()

    with Path(ruta).open('rb') as archivo:

        while True:

            bloque = archivo.read(
                1024 * 1024
            )

            if not bloque:

                break

            calculador_hash.update(bloque)

    return calculador_hash.hexdigest()


# ==========================================================
# VALIDAR ESTRUCTURA INTERNA DEL XLSX
# ==========================================================

def validar_estructura_xlsx(ruta):

    ruta = Path(ruta)

    if not ruta.is_file():

        raise ErrorImportacion(

            'No se encontró el archivo.'

        )

    if ruta.suffix.lower() != '.xlsx':

        raise ErrorImportacion(

            'Extensión de archivo no autorizada.'

        )

    if not (
        0 < ruta.stat().st_size <= MAXIMO_ARCHIVO
    ):

        raise ErrorImportacion(

            'El tamaño del archivo no está autorizado.'

        )

    if not zipfile.is_zipfile(ruta):

        raise ErrorImportacion(

            'El archivo no tiene una estructura XLSX válida.'

        )

    try:

        with zipfile.ZipFile(ruta, 'r') as libro:

            componentes = libro.infolist()

            if len(componentes) > MAXIMO_COMPONENTES:

                raise ErrorImportacion(

                    'El archivo contiene demasiados componentes.'

                )

            total_descomprimido = sum(

                componente.file_size

                for componente in componentes

            )

            if total_descomprimido > MAXIMO_DESCOMPRIMIDO:

                raise ErrorImportacion(

                    'El contenido descomprimido supera '

                    'el límite permitido.'

                )

            nombres = set()

            for componente in componentes:

                nombre = componente.filename

                nombre_normalizado = nombre.lower()

                ruta_interna = PurePosixPath(nombre)

                if (

                    ruta_interna.is_absolute()

                    or '..' in ruta_interna.parts

                    or '\\' in nombre

                    or ':' in nombre

                ):

                    raise ErrorImportacion(

                        'Ruta interna del Excel inválida.'

                    )

                if nombre_normalizado in nombres:

                    raise ErrorImportacion(

                        'Existen componentes internos duplicados.'

                    )

                nombres.add(nombre_normalizado)

                if componente.flag_bits & 1:

                    raise ErrorImportacion(

                        'No se permiten archivos cifrados.'

                    )

                if (

                    nombre_normalizado.startswith(
                        'xl/externallinks/'
                    )

                    or nombre_normalizado.startswith(
                        'xl/embeddings/'
                    )

                    or 'vbaproject' in nombre_normalizado

                    or nombre_normalizado.startswith(
                        'xl/activex/'
                    )

                ):

                    raise ErrorImportacion(

                        'El Excel contiene componentes '

                        'activos o externos no autorizados.'

                    )

                if nombre_normalizado.endswith(

                    ('.xml', '.rels')

                ):

                    with libro.open(componente) as contenido:

                        sax.parse(

                            contenido,

                            ValidadorXML(),

                            forbid_dtd=True,

                            forbid_entities=True,

                            forbid_external=True,

                        )

            requeridos = {

                '[content_types].xml',

                'xl/workbook.xml',

            }

            if not requeridos.issubset(nombres):

                raise ErrorImportacion(

                    'El archivo no contiene los '

                    'componentes requeridos de Excel.'

                )

    except ErrorImportacion:

        raise

    except (

        zipfile.BadZipFile,

        DefusedXmlException,

        SAXException,

        RuntimeError,

        NotImplementedError,

    ):

        raise ErrorImportacion(

            'El archivo está dañado o contiene '

            'estructuras no permitidas.'

        ) from None

    return True


# ==========================================================
# VALIDAR CONEXION DE SOLO LECTURA
# ==========================================================

def verificar_conexion_validacion():

    with connection.cursor() as cursor:

        cursor.execute(

            'SELECT current_user, '

            'current_database(), current_schema()'

        )

        resultado = cursor.fetchone()

    if resultado != (

        'app_bi',

        'dashboard_db',

        'plataforma',

    ):

        raise ErrorImportacion(

            'Conexión no autorizada para la validación.'

        )


# ==========================================================
# SIMULAR IMPORTACION SIN MODIFICAR REGISTROS
# ==========================================================

def simular_archivo(ruta, zona_horaria):

    verificar_conexion_validacion()

    if zona_horaria not in ZONAS_HORARIAS:

        raise ErrorImportacion(

            'Zona horaria no autorizada.'

        )

    validar_estructura_xlsx(ruta)

    try:

        importador = Command()

        registros = importador.leer_excel(

            Path(ruta),

            ZoneInfo(zona_horaria)

        )

        resultado = importador.procesar_registros(

            registros,

            aplicar=False

        )

    except CommandError as error:

        raise ErrorImportacion(

            str(error)

        ) from None

    return {

        'registros_validos': len(registros),

        'nuevos': resultado['nuevos'],

        'actualizados': resultado['actualizados'],

        'sin_cambios': resultado['sin_cambios'],

        'eliminados': 0,

    }