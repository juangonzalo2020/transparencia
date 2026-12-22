from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone

from openpyxl import load_workbook

from denuncias_bi.models import RegistroDenuncia


COLUMNAS = (
    'Fecha de Registro',
    'Código',
    'Recepción',
    'Presentación',
    'Entidad Posible Hecho',
    'Departamento',
    'Municipio',
    'Posible Acto de Corrupcion',
    'Competencia',
    'Estado de Denuncia',
    'Estado de Admisión',
    'Entidad Registradora',
    'Unidad',
    'Tipo Proceso',
    'Remitente',
    'Fecha Derivación',
    'Destinatario',
    'Fecha Recepción',
    'Unidad Destinataria',
)


CAMPOS_ACTUALIZABLES = (
    'fecha_registro',
    'recepcion',
    'presentacion',
    'entidad_posible_hecho',
    'departamento',
    'municipio',
    'posible_acto_corrupcion',
    'competencia',
    'estado_denuncia',
    'estado_admision',
    'entidad_registradora',
    'unidad',
    'tipo_proceso',
    'fecha_derivacion',
    'fecha_recepcion',
    'unidad_destinataria',
)


MAXIMO_FILAS = 100000
MAXIMO_ARCHIVO = 30 * 1024 * 1024
TAMANO_LOTE = 1000
CLAVE_BLOQUEO_IMPORTACION = 815002


def limpiar_texto(valor, campo, obligatorio=False):

    if valor is None:
        valor = ''

    if not isinstance(valor, str):
        raise ValueError(
            f'Formato de texto incorrecto: {campo}.'
        )

    texto = valor.strip()

    if obligatorio and not texto:
        raise ValueError(
            f'Campo obligatorio vacío: {campo}.'
        )

    if '\x00' in texto:
        raise ValueError(
            f'Caracter no permitido: {campo}.'
        )

    longitud = RegistroDenuncia._meta.get_field(
        campo
    ).max_length

    if longitud and len(texto) > longitud:
        raise ValueError(
            f'Longitud excedida: {campo}.'
        )

    return texto


def convertir_fecha(valor):

    if isinstance(valor, datetime):
        return valor.date()

    if isinstance(valor, date):
        return valor

    if isinstance(valor, str):

        try:

            return datetime.strptime(
                valor.strip(),
                '%Y-%m-%d'
            ).date()

        except ValueError:
            pass

    raise ValueError(
        'Fecha de registro inválida.'
    )


def convertir_fecha_hora(valor, zona):

    if valor is None or valor == '':
        return None

    if isinstance(valor, str):

        try:

            valor = datetime.strptime(
                valor.strip(),
                '%Y-%m-%d %H:%M:%S'
            )

        except ValueError:

            raise ValueError(
                'Fecha y hora inválida.'
            ) from None

    if not isinstance(valor, datetime):

        raise ValueError(
            'Formato de fecha y hora inválido.'
        )

    if timezone.is_naive(valor):

        valor = timezone.make_aware(
            valor,
            zona
        )

    return valor


def convertir_competencia(valor):

    if isinstance(valor, str):

        valor = valor.strip().upper()

        if valor == 'SI':
            return True

        if valor == 'NO':
            return False

    raise ValueError(
        'Competencia debe contener SI o NO.'
    )


def construir_registro(fila, zona):

    return {

        'fecha_registro': convertir_fecha(fila[0]),

        'codigo': limpiar_texto(
            fila[1], 'codigo', obligatorio=True
        ),

        'recepcion': limpiar_texto(
            fila[2], 'recepcion'
        ),

        'presentacion': limpiar_texto(
            fila[3], 'presentacion'
        ),

        'entidad_posible_hecho': limpiar_texto(
            fila[4], 'entidad_posible_hecho'
        ),

        'departamento': limpiar_texto(
            fila[5], 'departamento'
        ),

        'municipio': limpiar_texto(
            fila[6], 'municipio'
        ),

        'posible_acto_corrupcion': limpiar_texto(
            fila[7], 'posible_acto_corrupcion'
        ),

        'competencia': convertir_competencia(
            fila[8]
        ),

        'estado_denuncia': limpiar_texto(
            fila[9],
            'estado_denuncia',
            obligatorio=True
        ),

        'estado_admision': limpiar_texto(
            fila[10], 'estado_admision'
        ),

        'entidad_registradora': limpiar_texto(
            fila[11], 'entidad_registradora'
        ),

        'unidad': limpiar_texto(
            fila[12], 'unidad'
        ),

        'tipo_proceso': limpiar_texto(
            fila[13], 'tipo_proceso'
        ),

        'fecha_derivacion': convertir_fecha_hora(
            fila[15], zona
        ),

        'fecha_recepcion': convertir_fecha_hora(
            fila[17], zona
        ),

        'unidad_destinataria': limpiar_texto(
            fila[18], 'unidad_destinataria'
        ),

    }


class Command(BaseCommand):

    help = (
        'Valida e importa registros de denuncias '
        'desde un archivo Excel.'
    )

    def add_arguments(self, parser):

        parser.add_argument(
            'archivo',
            type=str
        )

        parser.add_argument(
            '--aplicar',
            action='store_true'
        )

        parser.add_argument(
            '--zona-horaria',
            required=True,
            choices=['America/La_Paz', 'UTC']
        )

    def verificar_conexion(self, aplicar):

        with connection.cursor() as cursor:

            cursor.execute(
                'SELECT current_user, '
                'current_database(), current_schema()'
            )

            usuario, base, esquema = cursor.fetchone()

        if base != 'dashboard_db' or esquema != 'plataforma':

            raise CommandError(
                'Base de datos o esquema incorrecto.'
            )

        usuario_esperado = (
            'importador_denuncias'
            if aplicar
            else 'app_bi'
        )

        if usuario != usuario_esperado:

            raise CommandError(
                f'Usuario requerido: {usuario_esperado}.'
            )

        self.stdout.write(
            f'Usuario PostgreSQL: {usuario}'
        )

    def leer_excel(self, archivo, zona):

        if not archivo.is_file():

            raise CommandError(
                'No se encontró el archivo Excel.'
            )

        if archivo.suffix.lower() != '.xlsx':

            raise CommandError(
                'Solo se permiten archivos XLSX.'
            )

        if archivo.stat().st_size > MAXIMO_ARCHIVO:

            raise CommandError(
                'El archivo supera el tamaño permitido.'
            )

        registros = {}
        errores = []

        libro = load_workbook(
            archivo,
            read_only=True,
            data_only=False
        )

        try:

            if len(libro.worksheets) != 1:

                raise CommandError(
                    'El Excel debe contener una sola hoja.'
                )

            hoja = libro.worksheets[0]

            filas = hoja.iter_rows()

            cabecera = next(filas, None)

            if cabecera is None:

                raise CommandError(
                    'El archivo no contiene información.'
                )

            encabezados = tuple(
                celda.value for celda in cabecera
            )

            if encabezados != COLUMNAS:

                raise CommandError(
                    'Los encabezados no coinciden '
                    'con la estructura autorizada.'
                )

            for numero, celdas in enumerate(filas, start=2):

                if numero > MAXIMO_FILAS + 1:

                    raise CommandError(
                        'Se superó el máximo de filas.'
                    )

                fila = tuple(
                    celda.value for celda in celdas
                )

                if all(
                    valor is None or valor == ''
                    for valor in fila
                ):
                    continue

                try:

                    if len(fila) != len(COLUMNAS):

                        raise ValueError(
                            'Cantidad de columnas incorrecta.'
                        )

                    if any(
                        celda.data_type == 'f'
                        for celda in celdas
                    ):

                        raise ValueError(
                            'No se permiten fórmulas.'
                        )

                    registro = construir_registro(
                        fila,
                        zona
                    )

                    codigo = registro['codigo']

                    if codigo in registros:

                        raise ValueError(
                            'Código duplicado en Excel.'
                        )

                    registros[codigo] = registro

                except ValueError as error:

                    errores.append(
                        f'Fila {numero}: {error}'
                    )

        finally:

            libro.close()

        if errores:

            for error in errores[:20]:

                self.stderr.write(error)

            raise CommandError(
                f'Importación cancelada. '
                f'Total de errores: {len(errores)}.'
            )

        if not registros:

            raise CommandError(
                'No existen registros válidos.'
            )

        return registros

    def procesar_registros(self, registros, aplicar):

        existentes = {}

        codigos = list(registros.keys())

        for inicio in range(
            0, len(codigos), TAMANO_LOTE
        ):

            lote = codigos[
                inicio:inicio + TAMANO_LOTE
            ]

            existentes.update(

                RegistroDenuncia.objects.in_bulk(
                    lote,
                    field_name='codigo'
                )

            )

        nuevos = []
        actualizados = []
        sin_cambios = 0

        ahora = timezone.now()

        for codigo, datos in registros.items():

            registro = existentes.get(codigo)

            if registro is None:

                nuevos.append(
                    RegistroDenuncia(**datos)
                )

                continue

            tiene_cambios = False

            for campo in CAMPOS_ACTUALIZABLES:

                valor = datos[campo]

                if getattr(registro, campo) != valor:

                    setattr(registro, campo, valor)

                    tiene_cambios = True

            if tiene_cambios:

                registro.fecha_actualizacion = ahora

                actualizados.append(registro)

            else:

                sin_cambios += 1

        if aplicar:

            RegistroDenuncia.objects.bulk_create(
                nuevos,
                batch_size=TAMANO_LOTE
            )

            RegistroDenuncia.objects.bulk_update(
                actualizados,
                [
                    *CAMPOS_ACTUALIZABLES,
                    'fecha_actualizacion',
                ],
                batch_size=TAMANO_LOTE
            )

        return {
            'nuevos': len(nuevos),
            'actualizados': len(actualizados),
            'sin_cambios': sin_cambios,
        }

    def handle(self, *args, **options):

        archivo = Path(options['archivo'])

        aplicar = options['aplicar']

        zona = ZoneInfo(options['zona_horaria'])

        if not settings.USE_TZ:

            raise CommandError(
                'USE_TZ debe estar habilitado.'
            )

        self.stdout.write('=' * 65)

        self.stdout.write(
            'IMPORTADOR DE DENUNCIAS - PLATAFORMA BI'
        )

        self.stdout.write('=' * 65)

        self.stdout.write(
            'Modo: EJECUCION' if aplicar
            else 'Modo: SIMULACION'
        )

        self.verificar_conexion(aplicar)

        registros = self.leer_excel(
            archivo,
            zona
        )

        total_antes = RegistroDenuncia.objects.count()

        if aplicar:

            with transaction.atomic():

                with connection.cursor() as cursor:

                    cursor.execute(
                        'SELECT pg_try_advisory_xact_lock(%s)',
                        [CLAVE_BLOQUEO_IMPORTACION]
                    )

                    if not cursor.fetchone()[0]:

                        raise CommandError(
                            'Existe otra importación en curso.'
                        )

                resultado = self.procesar_registros(
                    registros,
                    aplicar=True
                )

        else:

            resultado = self.procesar_registros(
                registros,
                aplicar=False
            )

        total_despues = RegistroDenuncia.objects.count()

        self.stdout.write('=' * 65)

        self.stdout.write('RESULTADO FINAL')

        self.stdout.write('=' * 65)

        self.stdout.write(
            f'Registros válidos: {len(registros)}'
        )

        self.stdout.write(
            f'Registros nuevos: {resultado["nuevos"]}'
        )

        self.stdout.write(
            f'Registros actualizados: '
            f'{resultado["actualizados"]}'
        )

        self.stdout.write(
            f'Registros sin cambios: '
            f'{resultado["sin_cambios"]}'
        )

        self.stdout.write('Registros eliminados: 0')

        self.stdout.write(
            f'Total en BD antes: {total_antes}'
        )

        self.stdout.write(
            f'Total en BD después: {total_despues}'
        )

        if aplicar:

            self.stdout.write(
                self.style.SUCCESS(
                    'IMPORTACION COMPLETADA'
                )
            )

        else:

            self.stdout.write(
                self.style.SUCCESS(
                    'SIMULACION COMPLETADA'
                )
            )

            self.stdout.write(
                'No se modificó PostgreSQL.'
            )

        self.stdout.write('=' * 65)