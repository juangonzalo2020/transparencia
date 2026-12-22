
import csv
import json
import uuid

from io import BytesIO, StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import transaction, DatabaseError
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone

from openpyxl import load_workbook

from auditoria.models import (
    EventoAuditoria,
    ErrorAuditoriaInmutable,
)

from auditoria.consultas import (
    obtener_filtros,
    consultar_eventos,
    calcular_indicadores,
    obtener_actividad_diaria,
    obtener_eventos_por_accion,
    obtener_eventos_por_resultado,
    obtener_eventos_por_modulo,
)

from auditoria.servicios import registrar_evento

from auditoria.graficos import (
    generar_graficos_auditoria,
    serializar_graficos_auditoria,
)

from auditoria.exportaciones import texto_seguro


# ==========================================
# CONFIGURACION
# ==========================================

Usuario = get_user_model()

Accion = EventoAuditoria.Accion
Resultado = EventoAuditoria.Resultado

IDENTIFICADOR = uuid.uuid4().hex[:12]

MODULO = f'prueba_integral_{IDENTIFICADOR}'

IP_PRUEBA = '192.0.2.195'

HOY = timezone.localdate().isoformat()

APROBADAS = []
FALLIDAS = []


# ==========================================
# FUNCIONES DE VERIFICACION
# ==========================================

def verificar(nombre, condicion):

    if condicion:

        APROBADAS.append(nombre)

        print(f'[OK] {nombre}')

    else:

        FALLIDAS.append(nombre)

        print(f'[ERROR] {nombre}')


def verificar_estado(nombre, respuesta, esperado):

    verificar(
        f'{nombre}: HTTP {esperado}',
        respuesta.status_code == esperado
    )


def verificar_excepcion(nombre, excepcion, funcion):

    try:

        with transaction.atomic():

            funcion()

    except excepcion:

        verificar(nombre, True)

    except Exception as error:

        verificar(
            f'{nombre}: {type(error).__name__}',
            False
        )

    else:

        verificar(nombre, False)


def seccion(titulo):

    print('\n' + '=' * 65)

    print(titulo)

    print('=' * 65)


# ==========================================
# CREAR USUARIOS TEMPORALES
# ==========================================

def crear_usuario(
    nombre,
    rol='OPERADOR',
    superusuario=False,
    staff=False,
    activo=True,
    cambio_password=False,
):

    return Usuario.objects.create_user(

        username=f'{nombre}_{IDENTIFICADOR}',

        password=None,

        first_name='Prueba',

        last_name='Integral',

        rol=rol,

        is_superuser=superusuario,

        is_staff=staff,

        is_active=activo,

        debe_cambiar_password=cambio_password,

    )


def crear_cliente(usuario=None):

    cliente = Client(
        enforce_csrf_checks=True,
        REMOTE_ADDR=IP_PRUEBA,
    )

    if usuario is not None:

        cliente.force_login(

            usuario,

            backend=(
                'django.contrib.auth.backends.ModelBackend'
            ),

        )

    return cliente


def solicitar(cliente, ruta, parametros=None):

    return cliente.get(

        ruta,

        data=parametros or {},

        secure=True,

    )


# ==========================================
# CREAR EVENTOS TEMPORALES
# ==========================================

def crear_eventos(usuario):

    eventos = []

    configuracion = [

        (
            Accion.LOGIN_EXITOSO,
            Resultado.EXITOSO,
            20,
        ),

        (
            Accion.LOGIN_FALLIDO,
            Resultado.FALLIDO,
            15,
        ),

        (
            Accion.ACCESO_DENEGADO,
            Resultado.DENEGADO,
            10,
        ),

        (
            Accion.EXPORTACION_PDF,
            Resultado.EXITOSO,
            5,
        ),

        (
            Accion.EXPORTACION_EXCEL,
            Resultado.EXITOSO,
            3,
        ),

        (
            Accion.EXPORTACION_CSV,
            Resultado.EXITOSO,
            2,
        ),

    ]

    for accion, resultado, cantidad in configuracion:

        for indice in range(cantidad):

            evento = EventoAuditoria.objects.create(

                usuario=usuario,

                nombre_usuario=usuario.username,

                nombre_completo=usuario.get_full_name(),

                rol_usuario=usuario.rol,

                accion=accion,

                resultado=resultado,

                modulo=MODULO,

                recurso='prueba_integral',

                descripcion=(
                    '=1+1'
                    if indice == 0
                    else f'Evento temporal {indice}'
                ),

                detalles={
                    'motivo': 'PRUEBA_INTEGRAL',
                },

                direccion_ip=IP_PRUEBA,

                metodo_http='GET',

                ruta='/prueba-integral/',

                codigo_http=200,

            )

            eventos.append(evento)

    return eventos


# ==========================================
# PRUEBA PRINCIPAL
# ==========================================

def ejecutar_pruebas():

    seccion('1. PREPARACION DE DATOS TEMPORALES')

    superusuario = crear_usuario(

        'super_auditoria',

        rol='ADMINISTRADOR',

        superusuario=True,

        staff=True,

    )

    administrador = crear_usuario(

        'admin_auditoria',

        rol='ADMINISTRADOR',

    )

    operador = crear_usuario(
        'operador_auditoria'
    )

    inactivo = crear_usuario(

        'inactivo_auditoria',

        superusuario=True,

        staff=True,

        activo=False,

    )

    password_pendiente = crear_usuario(

        'password_auditoria',

        superusuario=True,

        staff=True,

        cambio_password=True,

    )

    sin_staff = crear_usuario(

        'sin_staff_auditoria',

        superusuario=True,

        staff=False,

    )

    eventos = crear_eventos(superusuario)

    verificar(
        'Creación de 55 eventos temporales',
        len(eventos) == 55
    )

    parametros = {

        'fecha_desde': HOY,

        'fecha_hasta': HOY,

        'modulo': MODULO,

    }

    rutas = {

        'panel': reverse('auditoria:inicio'),

        'detalle': reverse(

            'auditoria:detalle',

            args=[eventos[0].pk],

        ),

        'PDF': reverse('auditoria:exportar_pdf'),

        'EXCEL': reverse('auditoria:exportar_excel'),

        'CSV': reverse('auditoria:exportar_csv'),

    }

    cliente = crear_cliente(superusuario)

    # ======================================
    # AUTENTICACION Y AUTORIZACION
    # ======================================

    seccion('2. AUTENTICACION Y AUTORIZACION')

    anonimo = crear_cliente()

    for nombre, ruta in rutas.items():

        respuesta = solicitar(
            anonimo,
            ruta,
            parametros
        )

        verificar_estado(

            f'Usuario anónimo - {nombre}',

            respuesta,

            302,

        )

    for nombre_usuario, usuario in [

        ('Administrador sin superusuario', administrador),

        ('Operador', operador),

        ('Cambio de contraseña pendiente', password_pendiente),

        ('Superusuario sin staff', sin_staff),

    ]:

        cliente_restringido = crear_cliente(usuario)

        for nombre, ruta in rutas.items():

            respuesta = solicitar(

                cliente_restringido,

                ruta,

                parametros,

            )

            verificar_estado(

                f'{nombre_usuario} - {nombre}',

                respuesta,

                403,

            )

    cliente_inactivo = crear_cliente(inactivo)

    for nombre, ruta in rutas.items():

        respuesta = solicitar(

            cliente_inactivo,

            ruta,

            parametros,

        )

        verificar(

            f'Usuario inactivo bloqueado - {nombre}',

            respuesta.status_code in (302, 403),

        )

    # ======================================
    # PANEL Y MENU
    # ======================================

    seccion('3. PANEL Y MENU PRINCIPAL')

    respuesta = solicitar(

        cliente,

        rutas['panel'],

        parametros,

    )

    verificar_estado(
        'Superusuario autorizado',
        respuesta,
        200
    )

    contenido = respuesta.content.decode('utf-8')

    verificar(

        'Menú de auditoría visible',

        'AUDITORÍA Y CONTROL' in contenido,

    )

    verificar(

        'Botón PDF disponible',

        rutas['PDF'] in contenido,

    )

    verificar(

        'Botón Excel disponible',

        rutas['EXCEL'] in contenido,

    )

    verificar(

        'Botón CSV disponible',

        rutas['CSV'] in contenido,

    )

    respuesta_operador = solicitar(

        crear_cliente(operador),

        reverse('panel:inicio'),

    )

    verificar_estado(

        'Panel principal del operador',

        respuesta_operador,

        200,

    )

    verificar(

        'Menú de auditoría oculto al operador',

        'AUDITORÍA Y CONTROL'
        not in respuesta_operador.content.decode('utf-8'),

    )

    # ======================================
    # CONSULTAS Y FILTROS
    # ======================================

    seccion('4. CONSULTAS Y FILTROS')

    filtros = obtener_filtros(parametros)

    queryset = consultar_eventos(filtros)

    verificar(

        'Filtros válidos',

        not filtros['errores'],

    )

    verificar(

        'Consulta de 55 eventos',

        queryset.count() == 55,

    )

    casos = [

        ('resultado', Resultado.EXITOSO, 30),

        ('resultado', Resultado.FALLIDO, 15),

        ('resultado', Resultado.DENEGADO, 10),

        ('accion', Accion.LOGIN_EXITOSO, 20),

        ('accion', Accion.EXPORTACION_PDF, 5),

        ('accion', Accion.EXPORTACION_EXCEL, 3),

        ('accion', Accion.EXPORTACION_CSV, 2),

        ('usuario', superusuario.username, 55),

        ('usuario', 'usuario_inexistente_xyz', 0),

        ('rol', superusuario.rol, 55),

        ('direccion_ip', IP_PRUEBA, 55),

        ('direccion_ip', '192.0.2.196', 0),

    ]

    for campo, valor, esperado in casos:

        datos = dict(parametros)

        datos[campo] = valor

        resultado = consultar_eventos(

            obtener_filtros(datos)

        )

        verificar(

            f'Filtro {campo}={valor}: {esperado} registros',

            resultado.count() == esperado,

        )

    invalidos = [

        ('fecha_desde', 'fecha-invalida'),

        ('fecha_hasta', '2026-02-30'),

        ('accion', 'ACCION_INVALIDA'),

        ('resultado', 'RESULTADO_INVALIDO'),

        ('direccion_ip', '999.999.999.999'),

    ]

    for campo, valor in invalidos:

        datos = dict(parametros)

        datos[campo] = valor

        filtros_invalidos = obtener_filtros(datos)

        verificar(

            f'Rechazo de filtro inválido: {campo}',

            bool(filtros_invalidos['errores']),

        )

        verificar(

            f'Consulta vacía ante filtro inválido: {campo}',

            consultar_eventos(
                filtros_invalidos
            ).count() == 0,

        )

    # ======================================
    # INDICADORES Y GRAFICOS
    # ======================================

    seccion('5. INDICADORES Y GRAFICOS')

    indicadores = calcular_indicadores(queryset)

    esperados = {

        'total_eventos': 55,

        'eventos_exitosos': 30,

        'eventos_fallidos': 15,

        'eventos_denegados': 10,

        'accesos_exitosos': 20,

        'accesos_fallidos': 15,

        'accesos_denegados': 10,

        'exportaciones': 10,

        'usuarios_activos': 1,

        'porcentaje_exitosos': 54.55,

        'porcentaje_fallidos': 27.27,

        'porcentaje_denegados': 18.18,

    }

    for campo, esperado in esperados.items():

        verificar(

            f'Indicador {campo} = {esperado}',

            indicadores[campo] == esperado,

        )

    for nombre, funcion in [

        ('Actividad diaria', obtener_actividad_diaria),

        ('Distribución por acción', obtener_eventos_por_accion),

        ('Distribución por resultado', obtener_eventos_por_resultado),

        ('Distribución por módulo', obtener_eventos_por_modulo),

    ]:

        verificar(

            f'{nombre}: total consistente',

            sum(

                registro['total']

                for registro in funcion(queryset)

            ) == 55,

        )

    figuras = generar_graficos_auditoria(queryset)

    verificar(

        'Generación de seis gráficos',

        len(figuras) == 6,

    )

    graficos = serializar_graficos_auditoria(figuras)

    verificar(

        'Serialización de seis gráficos',

        len(graficos) == 6,

    )

    verificar(

        'Gráficos compatibles con JSON',

        bool(json.dumps(graficos)),

    )

    # ======================================
    # PAGINACION Y DETALLE
    # ======================================

    seccion('6. PAGINACION Y DETALLE')

    respuesta = solicitar(

        cliente,

        rutas['panel'],

        parametros,

    )

    contenido = respuesta.content.decode('utf-8')

    verificar(

        'Primera página disponible',

        'Siguiente' in contenido,

    )

    pagina_dos = dict(parametros)

    pagina_dos['pagina'] = 2

    respuesta = solicitar(

        cliente,

        rutas['panel'],

        pagina_dos,

    )

    verificar_estado(

        'Segunda página',

        respuesta,

        200,

    )

    verificar(

        'Segunda página conserva el módulo filtrado',

        MODULO in respuesta.content.decode('utf-8'),

    )

    respuesta = solicitar(

        cliente,

        rutas['detalle'],

    )

    verificar_estado(

        'Detalle individual',

        respuesta,

        200,

    )

    verificar(

        'Detalle contiene el evento seleccionado',

        MODULO in respuesta.content.decode('utf-8'),

    )

    id_inexistente = (

        EventoAuditoria.objects.order_by('-pk')
        .values_list('pk', flat=True)
        .first() + 1000000

    )

    respuesta = solicitar(

        cliente,

        reverse(

            'auditoria:detalle',

            args=[id_inexistente],

        ),

    )

    verificar_estado(

        'Evento inexistente',

        respuesta,

        404,

    )

    # ======================================
    # EXPORTACIONES
    # ======================================

    seccion('7. EXPORTACIONES PDF, EXCEL Y CSV')

    acciones_exportacion = {

        'PDF': Accion.EXPORTACION_PDF,

        'EXCEL': Accion.EXPORTACION_EXCEL,

        'CSV': Accion.EXPORTACION_CSV,

    }

    for formato in ('PDF', 'EXCEL', 'CSV'):

        print(f'\nGenerando reporte {formato}...')

        respuesta = solicitar(

            cliente,

            rutas[formato],

            parametros,

        )

        verificar_estado(

            f'Exportación {formato}',

            respuesta,

            200,

        )

        if respuesta.status_code != 200:

            continue

        verificar(

            f'{formato}: descarga adjunta',

            'attachment' in respuesta.get(

                'Content-Disposition', ''

            ),

        )

        verificar(

            f'{formato}: caché deshabilitada',

            'no-store' in respuesta.get(

                'Cache-Control', ''

            ),

        )

        verificar(

            f'{formato}: protección nosniff',

            respuesta.get(

                'X-Content-Type-Options'

            ) == 'nosniff',

        )

        if formato == 'PDF':

            verificar(

                'PDF: firma válida',

                respuesta.content.startswith(b'%PDF-'),

            )

            verificar(

                'PDF: tipo de contenido correcto',

                respuesta['Content-Type'] == 'application/pdf',

            )

        elif formato == 'EXCEL':

            libro = load_workbook(

                BytesIO(respuesta.content),

                read_only=True,

                data_only=False,

            )

            verificar(

                'Excel: cuatro hojas disponibles',

                len(libro.sheetnames) == 4,

            )

            hoja = libro['Historial de auditoría']

            verificar(

                'Excel: 55 registros más encabezado',

                hoja.max_row == 56,

            )

            formulas = [

                celda.value

                for fila in hoja.iter_rows()

                for celda in fila

                if celda.data_type == 'f'

            ]

            verificar(

                'Excel: ninguna fórmula ejecutable',

                not formulas,

            )

            libro.close()

        elif formato == 'CSV':

            verificar(

                'CSV: codificación UTF-8 con BOM',

                respuesta.content.startswith(

                    b'\xef\xbb\xbf'

                ),

            )

            lector = csv.reader(

                StringIO(

                    respuesta.content.decode('utf-8-sig')

                ),

                delimiter=';',

            )

            filas = list(lector)

            verificar(

                'CSV: 55 registros más encabezado',

                len(filas) == 56,

            )

            verificar(

                'CSV: 18 columnas por registro',

                all(len(fila) == 18 for fila in filas),

            )

            verificar(

                'CSV: fórmula peligrosa neutralizada',

                any(

                    fila[10] == "'=1+1"

                    for fila in filas[1:]

                ),

            )

        evento_exportacion = (

            EventoAuditoria.objects.filter(

                usuario=superusuario,

                accion=acciones_exportacion[formato],

                resultado=Resultado.EXITOSO,

                modulo='auditoria',

                recurso='panel_auditoria',

            ).first()

        )

        verificar(

            f'{formato}: evento de auditoría registrado',

            evento_exportacion is not None,

        )

        if evento_exportacion:

            verificar(

                f'{formato}: cantidad auditada correcta',

                evento_exportacion.cantidad_registros == 55,

            )

            verificar(

                f'{formato}: código HTTP auditado',

                evento_exportacion.codigo_http == 200,

            )

    # ======================================
    # EXPORTACIONES RESTRINGIDAS
    # ======================================

    seccion('8. VALIDACION DE EXPORTACIONES')

    for formato in ('PDF', 'EXCEL', 'CSV'):

        datos = dict(parametros)

        datos['resultado'] = 'INVALIDO'

        respuesta = solicitar(

            cliente,

            rutas[formato],

            datos,

        )

        verificar_estado(

            f'{formato}: filtros inválidos',

            respuesta,

            400,

        )

        verificar(

            f'{formato}: sin archivo ante filtros inválidos',

            'Content-Disposition' not in respuesta,

        )

        with patch.dict(

            'auditoria.exportaciones.LIMITES_EXPORTACION',

            {formato: 10},

        ):

            respuesta = solicitar(

                cliente,

                rutas[formato],

                parametros,

            )

        verificar_estado(

            f'{formato}: límite de registros',

            respuesta,

            400,

        )

        verificar(

            f'{formato}: sin archivo al exceder límite',

            'Content-Disposition' not in respuesta,

        )

    respuesta = cliente.post(

        rutas['CSV'],

        secure=True,

    )

    verificar(

        'Método POST rechazado',

        respuesta.status_code in (403, 405),

    )

    # ======================================
    # AUDITORIA OBLIGATORIA
    # ======================================

    seccion('9. AUDITORIA OBLIGATORIA')

    exitosas_antes = EventoAuditoria.objects.filter(

        usuario=superusuario,

        accion=Accion.EXPORTACION_CSV,

        resultado=Resultado.EXITOSO,

        modulo='auditoria',

    ).count()

    with patch(

        'auditoria.servicios.EventoAuditoria.objects.create',

        side_effect=DatabaseError(

            'Fallo simulado de auditoría'

        ),

    ):

        respuesta = solicitar(

            cliente,

            rutas['CSV'],

            parametros,

        )

    verificar_estado(

        'Bloqueo ante fallo de auditoría obligatoria',

        respuesta,

        503,

    )

    verificar(

        'No se entrega archivo sin auditoría',

        'Content-Disposition' not in respuesta,

    )

    exitosas_despues = EventoAuditoria.objects.filter(

        usuario=superusuario,

        accion=Accion.EXPORTACION_CSV,

        resultado=Resultado.EXITOSO,

        modulo='auditoria',

    ).count()

    verificar(

        'No se registra exportación exitosa inexistente',

        exitosas_antes == exitosas_despues,

    )

    with patch(

        'auditoria.exportaciones.generar_csv',

        side_effect=RuntimeError(

            'Fallo simulado de generación'

        ),

    ):

        respuesta = solicitar(

            cliente,

            rutas['CSV'],

            parametros,

        )

    verificar_estado(

        'Error controlado de generación',

        respuesta,

        500,

    )

    verificar(

        'No se entrega archivo defectuoso',

        'Content-Disposition' not in respuesta,

    )

    verificar(

        'Error de generación registrado en auditoría',

        EventoAuditoria.objects.filter(

            usuario=superusuario,

            accion=Accion.EXPORTACION_CSV,

            resultado=Resultado.FALLIDO,

            modulo='auditoria',

            detalles__motivo='ERROR_GENERACION_REPORTE',

        ).exists(),

    )

    # ======================================
    # INTEGRIDAD DE EVENTOS
    # ======================================

    seccion('10. INTEGRIDAD DE AUDITORIA')

    evento = eventos[0]

    descripcion_original = evento.descripcion

    evento.descripcion = 'MODIFICACION NO AUTORIZADA'

    verificar_excepcion(

        'ORM: modificación individual bloqueada',

        ErrorAuditoriaInmutable,

        lambda: evento.save(),

    )

    verificar_excepcion(

        'ORM: eliminación individual bloqueada',

        ErrorAuditoriaInmutable,

        lambda: evento.delete(),

    )

    verificar_excepcion(

        'ORM: actualización masiva bloqueada',

        ErrorAuditoriaInmutable,

        lambda: EventoAuditoria.objects.filter(

            pk=evento.pk

        ).update(

            descripcion='MODIFICACION NO AUTORIZADA'

        ),

    )

    verificar_excepcion(

        'ORM: eliminación masiva bloqueada',

        ErrorAuditoriaInmutable,

        lambda: EventoAuditoria.objects.filter(

            pk=evento.pk

        ).delete(),

    )

    evento.refresh_from_db()

    verificar(

        'Evento original permanece intacto',

        evento.descripcion == descripcion_original,

    )

    # ======================================
    # CONFIDENCIALIDAD
    # ======================================

    seccion('11. CONFIDENCIALIDAD')

    for valor in [

        '=1+1',

        '+123',

        '-123',

        '@SUM(A1:A2)',

        '   =1+1',

        '\t=1+1',

        '＝1+1',

    ]:

        verificar(

            f'Neutralización de fórmula: {repr(valor)}',

            texto_seguro(valor).startswith("'"),

        )

    evento_seguridad = registrar_evento(

        usuario=superusuario,

        accion=Accion.ACCESO_DASHBOARD,

        modulo=MODULO,

        recurso='prueba_confidencialidad',

        detalles={

            'dashboard': 'prueba-integral',

            'password': 'SECRETO_FICTICIO',

            'token': 'TOKEN_FICTICIO',

            'secret_key': 'CLAVE_FICTICIA',

            'motivo': 'PRUEBA_CONFIDENCIALIDAD',

        },

        obligatorio=True,

    )

    verificar(

        'Campos sensibles excluidos de auditoría',

        all(

            campo not in evento_seguridad.detalles

            for campo in (

                'password',

                'token',

                'secret_key',

            )

        ),

    )

    verificar(

        'Campos autorizados conservados',

        evento_seguridad.detalles.get('motivo')

        == 'PRUEBA_CONFIDENCIALIDAD',

    )


# ==========================================
# EJECUCION CONTROLADA
# ==========================================

print('\nPRUEBA INTEGRAL DEL MODULO DE AUDITORIA')

print('PLATAFORMA BI INSTITUCIONAL')

print(f'Identificador temporal: {IDENTIFICADOR}')


try:

    with override_settings(

        ALLOWED_HOSTS=[

            'testserver',

            'localhost',

            '127.0.0.1',

            'portal-estadistico.presidencia.gob.bo',

        ],

    ):

        with transaction.atomic():

            try:

                ejecutar_pruebas()

            finally:

                transaction.set_rollback(True)

except Exception as error:

    FALLIDAS.append(

        f'Error inesperado: {type(error).__name__}: {error}'

    )

    print('\nERROR INESPERADO:')

    print(type(error).__name__, str(error))


# ==========================================
# VERIFICAR REVERSION
# ==========================================

seccion('12. LIMPIEZA DE DATOS TEMPORALES')

verificar(

    'Usuarios temporales revertidos',

    not Usuario.objects.filter(

        username__endswith=IDENTIFICADOR

    ).exists(),

)

verificar(

    'Eventos temporales revertidos',

    not EventoAuditoria.objects.filter(

        modulo=MODULO

    ).exists(),

)

verificar(

    'Auditoría de usuarios temporales revertida',

    not EventoAuditoria.objects.filter(

        nombre_usuario__endswith=IDENTIFICADOR

    ).exists(),

)


# ==========================================
# RESULTADO FINAL
# ==========================================

total = len(APROBADAS) + len(FALLIDAS)

porcentaje = (

    len(APROBADAS) * 100 / total

    if total

    else 0

)

seccion('RESULTADO FINAL')

print(f'Total de verificaciones : {total}')

print(f'Pruebas aprobadas       : {len(APROBADAS)}')

print(f'Pruebas fallidas        : {len(FALLIDAS)}')

print(f'Porcentaje de éxito     : {porcentaje:.2f}%')

if FALLIDAS:

    print('\nVERIFICACIONES PENDIENTES:')

    for nombre in FALLIDAS:

        print(f' - {nombre}')

    print('\nRESULTADO: REQUIERE REVISION')

else:

    print('\nRESULTADO: TODAS LAS PRUEBAS APROBADAS')

print('\nProceso de prueba finalizado.')

if FALLIDAS:

    raise SystemExit(1)
