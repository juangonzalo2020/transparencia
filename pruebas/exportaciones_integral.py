import csv
import uuid

from datetime import timedelta
from io import BytesIO, StringIO
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction, DatabaseError
from django.test import Client, override_settings
from django.utils import timezone
from django.urls import reverse

from openpyxl import load_workbook

from dashboards.models import Dashboard, PermisoDashboard
from auditoria.models import EventoAuditoria

from monitoreo.models import (
    ReglaDeteccion,
    AlertaSeguridad,
    AlertaEvento,
    ActuacionAlerta,
    EstadoAlerta,
)

from monitoreo.detectores import evaluar_regla
from monitoreo.servicios import procesar_deteccion


# =========================================================
# CONFIGURACION
# =========================================================

Usuario = get_user_model()

Accion = EventoAuditoria.Accion
Resultado = EventoAuditoria.Resultado

IDENTIFICADOR = uuid.uuid4().hex[:12]
MODULO = f'prueba_exportaciones_{IDENTIFICADOR}'

IP_PRUEBA = '192.0.2.210'
IP_ALTERNATIVA = '192.0.2.211'

HOY = timezone.localdate().isoformat()

APROBADAS = []
FALLIDAS = []

USUARIOS_IDS = []
EVENTOS_IDS = []
ALERTAS_IDS = []

ACCIONES = {
    'PDF': Accion.EXPORTACION_PDF,
    'EXCEL': Accion.EXPORTACION_EXCEL,
    'CSV': Accion.EXPORTACION_CSV,
}

RUTAS_SEGUIMIENTO = {
    'PDF': '/dashboards/seguimiento-institucional/exportar/pdf/',
    'EXCEL': '/dashboards/seguimiento-institucional/exportar/excel/',
    'CSV': '/dashboards/seguimiento-institucional/exportar/csv/',
}

RUTAS_AUDITORIA = {
    'PDF': reverse('auditoria:exportar_pdf'),
    'EXCEL': reverse('auditoria:exportar_excel'),
    'CSV': reverse('auditoria:exportar_csv'),
}


# =========================================================
# FUNCIONES AUXILIARES
# =========================================================

def seccion(titulo):

    print('\n' + '=' * 65)
    print(titulo)
    print('=' * 65)


def verificar(nombre, condicion):

    if condicion:

        APROBADAS.append(nombre)
        print(f'[OK] {nombre}')

    else:

        FALLIDAS.append(nombre)
        print(f'[ERROR] {nombre}')


def exigir(nombre, condicion):

    verificar(nombre, condicion)

    if not condicion:
        raise RuntimeError(nombre)


def crear_usuario(nombre, administrador=False):

    usuario = Usuario.objects.create_user(
        username=f'{nombre}_{IDENTIFICADOR}',
        password=None,
        first_name='Prueba',
        last_name='Exportaciones',
        rol=(
            Usuario.Rol.ADMINISTRADOR
            if administrador
            else Usuario.Rol.OPERADOR
        ),
        is_staff=administrador,
        is_superuser=administrador,
        is_active=True,
        debe_cambiar_password=False,
    )

    USUARIOS_IDS.append(usuario.pk)

    return usuario


def crear_cliente(usuario=None):

    cliente = Client(
        enforce_csrf_checks=True,
        REMOTE_ADDR=IP_PRUEBA,
        HTTP_USER_AGENT='Prueba integral exportaciones',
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


def eventos_exportacion(usuario, modulo=None):

    consulta = EventoAuditoria.objects.filter(
        usuario=usuario,
        accion__in=list(ACCIONES.values()),
    )

    if modulo is not None:
        consulta = consulta.filter(modulo=modulo)

    return consulta


def crear_evento(
    usuario,
    formato='CSV',
    cantidad=100,
    minutos=0,
    resultado=Resultado.EXITOSO,
    modulo=MODULO,
    ip=IP_PRUEBA,
    fecha_base=None,
):

    fecha_base = fecha_base or timezone.now()

    evento = EventoAuditoria.objects.create(
        usuario=usuario,
        nombre_usuario=usuario.username,
        nombre_completo=usuario.get_full_name(),
        rol_usuario=usuario.rol,
        accion=ACCIONES[formato],
        resultado=resultado,
        modulo=modulo,
        recurso='prueba_exportaciones',
        descripcion='Evento temporal de exportacion.',
        cantidad_registros=cantidad,
        detalles={
            'formato': formato,
            'motivo': 'PRUEBA_INTEGRAL',
        },
        direccion_ip=ip,
        metodo_http='GET',
        ruta='/prueba-exportaciones/',
        codigo_http=(
            200
            if resultado == Resultado.EXITOSO
            else 500
        ),
        fecha_evento=(
            fecha_base + timedelta(minutes=minutos)
        ),
    )

    EVENTOS_IDS.append(evento.pk)

    return evento


def detectar(regla, eventos):

    eventos = sorted(
        eventos,
        key=lambda evento: (
            evento.fecha_evento,
            evento.pk,
        ),
    )

    return list(
        evaluar_regla(regla, eventos)
    )


def verificar_archivo(formato, respuesta):

    exigir(
        f'{formato}: respuesta HTTP 200',
        respuesta.status_code == 200,
    )

    verificar(
        f'{formato}: archivo adjunto',
        'attachment' in respuesta.get(
            'Content-Disposition', ''
        ),
    )

    verificar(
        f'{formato}: cache deshabilitada',
        'no-store' in respuesta.get(
            'Cache-Control', ''
        ),
    )

    verificar(
        f'{formato}: proteccion nosniff',
        respuesta.get(
            'X-Content-Type-Options'
        ) == 'nosniff',
    )

    if formato == 'PDF':

        verificar(
            'PDF: firma valida',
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

        try:

            verificar(
                'Excel: libro valido',
                bool(libro.sheetnames),
            )

            formulas = [
                celda.value
                for hoja in libro.worksheets
                for fila in hoja.iter_rows()
                for celda in fila
                if celda.data_type == 'f'
            ]

            verificar(
                'Excel: sin formulas ejecutables',
                not formulas,
            )

        finally:

            libro.close()

    elif formato == 'CSV':

        verificar(
            'CSV: codificacion UTF-8 con BOM',
            respuesta.content.startswith(
                b'\xef\xbb\xbf'
            ),
        )

        filas = list(
            csv.reader(
                StringIO(
                    respuesta.content.decode(
                        'utf-8-sig'
                    )
                ),
                delimiter=';',
            )
        )

        verificar(
            'CSV: estructura valida',
            bool(filas),
        )


def verificar_auditoria(
    usuario,
    modulo,
    formato,
    cantidad_esperada=None,
):

    evento = eventos_exportacion(
        usuario,
        modulo,
    ).filter(
        accion=ACCIONES[formato],
        resultado=Resultado.EXITOSO,
    ).order_by('-pk').first()

    exigir(
        f'{modulo} {formato}: evento registrado',
        evento is not None,
    )

    verificar(
        f'{formato}: usuario identificado',
        evento.usuario_id == usuario.pk,
    )

    verificar(
        f'{formato}: formato auditado',
        evento.detalles.get('formato') == formato,
    )

    verificar(
        f'{formato}: direccion IP registrada',
        evento.direccion_ip == IP_PRUEBA,
    )

    verificar(
        f'{formato}: metodo GET registrado',
        evento.metodo_http == 'GET',
    )

    verificar(
        f'{formato}: codigo HTTP auditado',
        evento.codigo_http == 200,
    )

    verificar(
        f'{formato}: cantidad disponible',
        evento.cantidad_registros is not None
        and evento.cantidad_registros >= 0,
    )

    if cantidad_esperada is not None:

        verificar(
            f'{formato}: cantidad exacta auditada',
            evento.cantidad_registros
            == cantidad_esperada,
        )

    return evento


# =========================================================
# PRUEBA PRINCIPAL
# =========================================================

def ejecutar_pruebas():

    seccion('1. PREPARACION DEL ENTORNO')

    dashboard = Dashboard.objects.get(
        codigo='seguimiento-institucional'
    )

    exigir(
        'Dashboard institucional activo',
        dashboard.activo,
    )

    regla_reiterada = ReglaDeteccion.objects.get(
        codigo='exportacion-reiterada'
    )

    regla_masiva = ReglaDeteccion.objects.get(
        codigo='exportacion-masiva'
    )

    exigir(
        'Regla reiterada inicialmente desactivada',
        not regla_reiterada.activa,
    )

    exigir(
        'Regla masiva inicialmente desactivada',
        not regla_masiva.activa,
    )

    verificar(
        'Umbral reiterado igual a cinco',
        regla_reiterada.umbral == 5,
    )

    verificar(
        'Ventana reiterada de diez minutos',
        regla_reiterada.ventana_minutos == 10,
    )

    verificar(
        'Umbral masivo igual a 5000',
        regla_masiva.umbral == 5000,
    )

    verificar(
        'Criticidad reiterada MEDIA',
        regla_reiterada.criticidad == 'MEDIA',
    )

    verificar(
        'Criticidad masiva ALTA',
        regla_masiva.criticidad == 'ALTA',
    )

    for regla in (regla_reiterada, regla_masiva):

        regla.activa = True
        regla.notificar = False

        regla.save(
            update_fields=[
                'activa',
                'notificar',
            ]
        )

    administrador = crear_usuario(
        'admin_exportaciones',
        administrador=True,
    )

    operador = crear_usuario(
        'operador_exportaciones'
    )

    solo_visualizacion = crear_usuario(
        'visualizador_exportaciones'
    )

    sin_permiso = crear_usuario(
        'restringido_exportaciones'
    )

    usuario_deteccion = crear_usuario(
        'deteccion_exportaciones'
    )

    otro_usuario = crear_usuario(
        'otro_exportador'
    )

    usuario_masivo = crear_usuario(
        'masivo_exportaciones'
    )

    PermisoDashboard.objects.create(
        usuario=operador,
        dashboard=dashboard,
        puede_visualizar=True,
        puede_exportar=True,
        activo=True,
        asignado_por=administrador,
    )

    PermisoDashboard.objects.create(
        usuario=solo_visualizacion,
        dashboard=dashboard,
        puede_visualizar=True,
        puede_exportar=False,
        activo=True,
        asignado_por=administrador,
    )

    cliente_operador = crear_cliente(operador)
    cliente_admin = crear_cliente(administrador)

    cliente_anonimo = crear_cliente()

    cliente_visualizador = crear_cliente(
        solo_visualizacion
    )

    cliente_restringido = crear_cliente(
        sin_permiso
    )

    parametros_seguimiento = {
        'gestion': '2026',
    }

    parametros_auditoria = {
        'fecha_desde': HOY,
        'fecha_hasta': HOY,
        'modulo': MODULO,
    }

    # =====================================================
    # AUTORIZACION
    # =====================================================

    seccion('2. PERMISOS DE EXPORTACION')

    for formato, ruta in RUTAS_SEGUIMIENTO.items():

        for nombre, cliente, esperado in [

            (
                'Anonimo',
                cliente_anonimo,
                302,
            ),

            (
                'Solo visualizacion',
                cliente_visualizador,
                403,
            ),

            (
                'Sin permiso',
                cliente_restringido,
                403,
            ),

        ]:

            respuesta = solicitar(
                cliente,
                ruta,
                parametros_seguimiento,
            )

            verificar(
                f'{nombre} {formato}: HTTP {esperado}',
                respuesta.status_code == esperado,
            )

            verificar(
                f'{nombre} {formato}: sin archivo',
                'Content-Disposition' not in respuesta,
            )

    for formato, ruta in RUTAS_AUDITORIA.items():

        respuesta = solicitar(
            cliente_operador,
            ruta,
            parametros_auditoria,
        )

        verificar(
            f'Auditoria {formato}: operador bloqueado',
            respuesta.status_code == 403,
        )

        verificar(
            f'Auditoria {formato}: sin archivo',
            'Content-Disposition' not in respuesta,
        )

    # =====================================================
    # EXPORTACIONES REALES
    # =====================================================

    seccion('3. EXPORTACIONES DE SEGUIMIENTO')

    eventos_reales = []

    for formato, ruta in RUTAS_SEGUIMIENTO.items():

        print(f'\nGenerando seguimiento {formato}...')

        respuesta = solicitar(
            cliente_operador,
            ruta,
            parametros_seguimiento,
        )

        verificar_archivo(
            formato,
            respuesta,
        )

        evento = verificar_auditoria(
            operador,
            'dashboards',
            formato,
        )

        eventos_reales.append(evento)

    verificar(
        'Cantidad consistente entre los tres formatos',
        len({
            evento.cantidad_registros
            for evento in eventos_reales
        }) == 1,
    )

    # =====================================================
    # EXPORTACIONES DEL PANEL DE AUDITORIA
    # =====================================================

    seccion('4. EXPORTACIONES DEL PANEL DE AUDITORIA')

    for indice in range(10):

        crear_evento(
            otro_usuario,
            cantidad=100,
        )

    cantidad_auditoria = (
        EventoAuditoria.objects.filter(
            modulo=MODULO
        ).count()
    )

    for formato, ruta in RUTAS_AUDITORIA.items():

        print(f'\nGenerando auditoria {formato}...')

        respuesta = solicitar(
            cliente_admin,
            ruta,
            parametros_auditoria,
        )

        verificar_archivo(
            formato,
            respuesta,
        )

        verificar_auditoria(
            administrador,
            'auditoria',
            formato,
            cantidad_esperada=cantidad_auditoria,
        )

    # =====================================================
    # METODOS HTTP
    # =====================================================

    seccion('5. RESTRICCION DE METODOS HTTP')

    for cliente, rutas in [

        (
            cliente_operador,
            RUTAS_SEGUIMIENTO,
        ),

        (
            cliente_admin,
            RUTAS_AUDITORIA,
        ),

    ]:

        for formato, ruta in rutas.items():

            respuesta = cliente.head(
                ruta,
                secure=True,
            )

            verificar(
                f'{ruta}: HEAD rechazado con 405',
                respuesta.status_code == 405,
            )

            respuesta = cliente.post(
                ruta,
                secure=True,
            )

            verificar(
                f'{ruta}: POST rechazado',
                respuesta.status_code in (403, 405),
            )

            verificar(
                f'{ruta}: POST sin archivo',
                'Content-Disposition' not in respuesta,
            )

    # =====================================================
    # AUDITORIA OBLIGATORIA
    # =====================================================

    seccion('6. AUDITORIA OBLIGATORIA')

    configuraciones = [

        (
            operador,
            cliente_operador,
            RUTAS_SEGUIMIENTO,
            parametros_seguimiento,
            'dashboards',
        ),

        (
            administrador,
            cliente_admin,
            RUTAS_AUDITORIA,
            parametros_auditoria,
            'auditoria',
        ),

    ]

    for usuario, cliente, rutas, parametros, modulo in configuraciones:

        for formato, ruta in rutas.items():

            antes = eventos_exportacion(
                usuario,
                modulo,
            ).filter(
                resultado=Resultado.EXITOSO
            ).count()

            with patch(
                'auditoria.servicios.EventoAuditoria.objects.create',
                side_effect=DatabaseError(
                    'Fallo simulado de auditoria'
                ),
            ):

                respuesta = solicitar(
                    cliente,
                    ruta,
                    parametros,
                )

            verificar(
                f'{modulo} {formato}: bloqueo HTTP 503',
                respuesta.status_code == 503,
            )

            verificar(
                f'{modulo} {formato}: archivo no entregado',
                'Content-Disposition' not in respuesta,
            )

            verificar(
                f'{modulo} {formato}: respuesta sin cache',
                'no-store' in respuesta.get(
                    'Cache-Control', ''
                ),
            )

            despues = eventos_exportacion(
                usuario,
                modulo,
            ).filter(
                resultado=Resultado.EXITOSO
            ).count()

            verificar(
                f'{modulo} {formato}: sin falso evento exitoso',
                antes == despues,
            )

    # =====================================================
    # ERRORES DE GENERACION
    # =====================================================

    seccion('7. ERRORES CONTROLADOS DE GENERACION')

    with patch(
        'dashboards.modulos.seguimiento.exportaciones.aplicar_filtros',
        side_effect=RuntimeError(
            'Fallo simulado de seguimiento'
        ),
    ):

        respuesta = solicitar(
            cliente_operador,
            RUTAS_SEGUIMIENTO['CSV'],
            parametros_seguimiento,
        )

    verificar(
        'Seguimiento: error controlado HTTP 500',
        respuesta.status_code == 500,
    )

    verificar(
        'Seguimiento: archivo defectuoso no entregado',
        'Content-Disposition' not in respuesta,
    )

    verificar(
        'Seguimiento: error registrado',
        eventos_exportacion(
            operador,
            'dashboards',
        ).filter(
            resultado=Resultado.FALLIDO,
            detalles__motivo='ERROR_GENERACION_REPORTE',
        ).exists(),
    )

    with patch(
        'auditoria.exportaciones.generar_csv',
        side_effect=RuntimeError(
            'Fallo simulado de auditoria'
        ),
    ):

        respuesta = solicitar(
            cliente_admin,
            RUTAS_AUDITORIA['CSV'],
            parametros_auditoria,
        )

    verificar(
        'Auditoria: error controlado HTTP 500',
        respuesta.status_code == 500,
    )

    verificar(
        'Auditoria: archivo defectuoso no entregado',
        'Content-Disposition' not in respuesta,
    )

    verificar(
        'Auditoria: error registrado',
        eventos_exportacion(
            administrador,
            'auditoria',
        ).filter(
            resultado=Resultado.FALLIDO,
            detalles__motivo='ERROR_GENERACION_REPORTE',
        ).exists(),
    )

    # =====================================================
    # RECUPERACION
    # =====================================================

    seccion('8. RECUPERACION DE EXPORTACIONES')

    for usuario, cliente, rutas, parametros, modulo in configuraciones:

        respuesta = solicitar(
            cliente,
            rutas['CSV'],
            parametros,
        )

        verificar_archivo(
            'CSV',
            respuesta,
        )

        verificar_auditoria(
            usuario,
            modulo,
            'CSV',
        )

    # =====================================================
    # DETECCION REITERADA
    # =====================================================

    seccion('9. DETECCION DE EXPORTACIONES REITERADAS')

    base = timezone.now() - timedelta(minutes=20)

    eventos = []

    formatos = [
        'PDF',
        'EXCEL',
        'CSV',
        'PDF',
        'EXCEL',
    ]

    cantidades = [
        1200,
        800,
        500,
        1500,
        6000,
    ]

    for indice in range(5):

        evento = crear_evento(
            usuario_deteccion,
            formato=formatos[indice],
            cantidad=cantidades[indice],
            minutos=indice,
            modulo=(
                'dashboards'
                if indice % 2 == 0
                else 'auditoria'
            ),
            ip=(
                IP_PRUEBA
                if indice % 2 == 0
                else IP_ALTERNATIVA
            ),
            fecha_base=base,
        )

        eventos.append(evento)

    verificar(
        'Cuatro exportaciones no generan deteccion',
        len(
            detectar(
                regla_reiterada,
                eventos[:4],
            )
        ) == 0,
    )

    detecciones = detectar(
        regla_reiterada,
        eventos,
    )

    exigir(
        'Cinco exportaciones generan una deteccion',
        len(detecciones) == 1,
    )

    deteccion = detecciones[0]

    verificar(
        'Agrupacion por usuario correcta',
        deteccion.usuario_id == usuario_deteccion.pk,
    )

    verificar(
        'Cinco evidencias correlacionadas',
        deteccion.cantidad_eventos == 5,
    )

    verificar(
        'Formatos, modulos e IP correlacionados',
        set(deteccion.eventos_ids)
        == {evento.pk for evento in eventos},
    )

    fallido = crear_evento(
        usuario_deteccion,
        cantidad=10000,
        resultado=Resultado.FALLIDO,
        minutos=4,
        fecha_base=base,
    )

    verificar(
        'Exportacion fallida excluida del umbral',
        not detectar(
            regla_reiterada,
            eventos[:4] + [fallido],
        ),
    )

    diferente = crear_evento(
        otro_usuario,
        minutos=4,
        fecha_base=base,
    )

    verificar(
        'Usuarios diferentes no se mezclan',
        not detectar(
            regla_reiterada,
            eventos[:4] + [diferente],
        ),
    )

    fuera_ventana = crear_evento(
        usuario_deteccion,
        minutos=11,
        fecha_base=base,
    )

    verificar(
        'Evento fuera de ventana excluido',
        not detectar(
            regla_reiterada,
            eventos[:4] + [fuera_ventana],
        ),
    )

    limite_ventana = crear_evento(
        usuario_deteccion,
        minutos=10,
        fecha_base=base,
    )

    verificar(
        'Limite exacto de diez minutos incluido',
        len(
            detectar(
                regla_reiterada,
                eventos[:4] + [limite_ventana],
            )
        ) == 1,
    )

    # =====================================================
    # DETECCION MASIVA
    # =====================================================

    seccion('10. DETECCION DE EXPORTACIONES MASIVAS')

    evento_4999 = crear_evento(
        usuario_masivo,
        cantidad=4999,
        fecha_base=base,
    )

    evento_5000 = crear_evento(
        usuario_masivo,
        cantidad=5000,
        minutos=1,
        fecha_base=base,
    )

    evento_10000 = crear_evento(
        usuario_masivo,
        cantidad=10000,
        minutos=2,
        fecha_base=base,
    )

    evento_sin_cantidad = crear_evento(
        usuario_masivo,
        cantidad=None,
        minutos=3,
        fecha_base=base,
    )

    verificar(
        '4999 registros no generan deteccion masiva',
        not detectar(
            regla_masiva,
            [evento_4999],
        ),
    )

    verificar(
        '5000 registros generan deteccion masiva',
        len(
            detectar(
                regla_masiva,
                [evento_5000],
            )
        ) == 1,
    )

    verificar(
        '10000 registros generan deteccion masiva',
        len(
            detectar(
                regla_masiva,
                [evento_10000],
            )
        ) == 1,
    )

    verificar(
        'Cantidad nula excluida',
        not detectar(
            regla_masiva,
            [evento_sin_cantidad],
        ),
    )

    verificar(
        'Exportacion masiva fallida excluida',
        not detectar(
            regla_masiva,
            [fallido],
        ),
    )

    verificar(
        'Exportaciones pequenas no se acumulan',
        not detectar(
            regla_masiva,
            eventos[:4],
        ),
    )

    detecciones_masivas = detectar(
        regla_masiva,
        eventos,
    )

    exigir(
        'Exportacion de 6000 registros detectada',
        len(detecciones_masivas) == 1,
    )

    verificar(
        'Cantidad masiva correcta',
        detecciones_masivas[0].cantidad_registros
        == 6000,
    )

    # =====================================================
    # CREACION DE ALERTAS
    # =====================================================

    seccion('11. CREACION Y CORRELACION DE ALERTAS')

    resultado, alerta_id = procesar_deteccion(
        deteccion
    )

    exigir(
        'Alerta reiterada creada',
        resultado == 'CREADA'
        and alerta_id is not None,
    )

    ALERTAS_IDS.append(alerta_id)

    alerta = AlertaSeguridad.objects.get(
        pk=alerta_id
    )

    verificar(
        'Estado inicial NUEVA',
        alerta.estado == EstadoAlerta.NUEVA,
    )

    verificar(
        'Criticidad MEDIA almacenada',
        alerta.criticidad == 'MEDIA',
    )

    verificar(
        'Cinco eventos vinculados',
        alerta.cantidad_eventos == 5,
    )

    verificar(
        '10000 registros acumulados',
        alerta.cantidad_registros == 10000,
    )

    verificar(
        'Cinco evidencias almacenadas',
        AlertaEvento.objects.filter(
            alerta=alerta
        ).count() == 5,
    )

    verificar(
        'Actuacion inicial registrada',
        ActuacionAlerta.objects.filter(
            alerta=alerta,
            tipo='DETECCION',
        ).exists(),
    )

    resultado, alerta_masiva_id = procesar_deteccion(
        detecciones_masivas[0]
    )

    exigir(
        'Alerta masiva independiente creada',
        resultado == 'CREADA'
        and alerta_masiva_id is not None,
    )

    ALERTAS_IDS.append(alerta_masiva_id)

    alerta_masiva = AlertaSeguridad.objects.get(
        pk=alerta_masiva_id
    )

    verificar(
        'Criticidad ALTA almacenada',
        alerta_masiva.criticidad == 'ALTA',
    )

    verificar(
        'Una evidencia masiva almacenada',
        alerta_masiva.cantidad_eventos == 1,
    )

    verificar(
        '6000 registros masivos almacenados',
        alerta_masiva.cantidad_registros == 6000,
    )

    verificar(
        'Misma evidencia permitida en reglas distintas',
        AlertaEvento.objects.filter(
            evento=eventos[4],
            alerta_id__in=[
                alerta_id,
                alerta_masiva_id,
            ],
        ).count() == 2,
    )

    # =====================================================
    # PREVENCION DE DUPLICADOS
    # =====================================================

    seccion('12. PREVENCION DE DUPLICADOS')

    actuaciones_antes = (
        ActuacionAlerta.objects.filter(
            alerta=alerta
        ).count()
    )

    resultado, id_repetido = procesar_deteccion(
        deteccion
    )

    verificar(
        'Deteccion repetida identificada',
        resultado == 'DUPLICADA',
    )

    verificar(
        'Identificador original conservado',
        id_repetido == alerta_id,
    )

    alerta.refresh_from_db()

    verificar(
        'Cantidad de evidencias sin duplicados',
        alerta.cantidad_eventos == 5,
    )

    verificar(
        'Cantidad de registros sin duplicados',
        alerta.cantidad_registros == 10000,
    )

    verificar(
        'Sin actuaciones redundantes',
        ActuacionAlerta.objects.filter(
            alerta=alerta
        ).count() == actuaciones_antes,
    )

    # =====================================================
    # ACTUALIZACION DE ALERTAS
    # =====================================================

    seccion('13. ACTUALIZACION DE ALERTAS ABIERTAS')

    nuevo_evento = crear_evento(
        usuario_deteccion,
        formato='CSV',
        cantidad=7000,
        minutos=5,
        fecha_base=base,
    )

    eventos.append(nuevo_evento)

    nuevas_detecciones = detectar(
        regla_reiterada,
        eventos,
    )

    exigir(
        'Nueva deteccion reiterada disponible',
        len(nuevas_detecciones) == 2,
    )

    resultado, id_actualizado = procesar_deteccion(
        nuevas_detecciones[-1]
    )

    verificar(
        'Alerta reiterada actualizada',
        resultado == 'ACTUALIZADA',
    )

    verificar(
        'Se conserva la alerta original',
        id_actualizado == alerta_id,
    )

    alerta.refresh_from_db()

    verificar(
        'Seis evidencias acumuladas',
        alerta.cantidad_eventos == 6,
    )

    verificar(
        '17000 registros acumulados',
        alerta.cantidad_registros == 17000,
    )

    verificar(
        'Actuacion de actualizacion registrada',
        ActuacionAlerta.objects.filter(
            alerta=alerta,
            tipo='ACTUALIZACION',
        ).exists(),
    )

    nueva_masiva = detectar(
        regla_masiva,
        [nuevo_evento],
    )

    exigir(
        'Nueva deteccion masiva disponible',
        len(nueva_masiva) == 1,
    )

    resultado, id_masivo = procesar_deteccion(
        nueva_masiva[0]
    )

    verificar(
        'Alerta masiva actualizada',
        resultado == 'ACTUALIZADA',
    )

    verificar(
        'Identificador masivo conservado',
        id_masivo == alerta_masiva_id,
    )

    alerta_masiva.refresh_from_db()

    verificar(
        'Dos evidencias masivas acumuladas',
        alerta_masiva.cantidad_eventos == 2,
    )

    verificar(
        '13000 registros masivos acumulados',
        alerta_masiva.cantidad_registros == 13000,
    )

    verificar(
        'Una sola alerta reiterada para el usuario',
        AlertaSeguridad.objects.filter(
            regla=regla_reiterada,
            usuario_afectado=usuario_deteccion,
        ).count() == 1,
    )

    verificar(
        'Una sola alerta masiva para el usuario',
        AlertaSeguridad.objects.filter(
            regla=regla_masiva,
            usuario_afectado=usuario_deteccion,
        ).count() == 1,
    )

    verificar(
        'Total de ocho vinculaciones de evidencia',
        AlertaEvento.objects.filter(
            alerta_id__in=ALERTAS_IDS
        ).count() == 8,
    )

    # =====================================================
    # CONFIDENCIALIDAD
    # =====================================================

    seccion('14. CONFIDENCIALIDAD')

    for evento in eventos_exportacion(
        operador
    ):

        verificar(
            f'Evento {evento.pk}: sin campos sensibles',
            not {
                'password',
                'token',
                'secret_key',
                'csrfmiddlewaretoken',
                'contenido_archivo',
            }.intersection(
                evento.detalles.keys()
            ),
        )


# =========================================================
# EJECUCION CONTROLADA
# =========================================================

seccion('PRUEBA INTEGRAL DE EXPORTACIONES')
print('PLATAFORMA BI INSTITUCIONAL')
print(f'Identificador: {IDENTIFICADOR}')

REGLAS_ORIGINALES = list(
    ReglaDeteccion.objects.order_by(
        'pk'
    ).values(
        'pk',
        'activa',
        'notificar',
    )
)

try:

    with override_settings(
        ALLOWED_HOSTS=list(
            settings.ALLOWED_HOSTS
        ) + ['testserver'],
    ):

        with transaction.atomic():

            try:

                ejecutar_pruebas()

            finally:

                transaction.set_rollback(True)

except Exception as error:

    FALLIDAS.append(
        f'Error inesperado: {type(error).__name__}'
    )

    print('\nERROR INESPERADO:')
    print(type(error).__name__, str(error))


# =========================================================
# VERIFICACION DE REVERSION
# =========================================================

seccion('15. REVERSION DE DATOS TEMPORALES')

verificar(
    'Usuarios temporales revertidos',
    not Usuario.objects.filter(
        pk__in=USUARIOS_IDS
    ).exists(),
)

verificar(
    'Permisos temporales revertidos',
    not PermisoDashboard.objects.filter(
        usuario_id__in=USUARIOS_IDS
    ).exists(),
)

verificar(
    'Auditoria temporal revertida',
    not EventoAuditoria.objects.filter(
        usuario_id__in=USUARIOS_IDS
    ).exists(),
)

verificar(
    'Eventos sinteticos revertidos',
    not EventoAuditoria.objects.filter(
        pk__in=EVENTOS_IDS
    ).exists(),
)

verificar(
    'Alertas temporales revertidas',
    not AlertaSeguridad.objects.filter(
        pk__in=ALERTAS_IDS
    ).exists(),
)

verificar(
    'Evidencias temporales revertidas',
    not AlertaEvento.objects.filter(
        alerta_id__in=ALERTAS_IDS
    ).exists(),
)

verificar(
    'Actuaciones temporales revertidas',
    not ActuacionAlerta.objects.filter(
        alerta_id__in=ALERTAS_IDS
    ).exists(),
)

verificar(
    'Configuracion original de reglas conservada',
    list(
        ReglaDeteccion.objects.order_by(
            'pk'
        ).values(
            'pk',
            'activa',
            'notificar',
        )
    ) == REGLAS_ORIGINALES,
)


# =========================================================
# RESULTADO FINAL
# =========================================================

total = len(APROBADAS) + len(FALLIDAS)

porcentaje = (
    len(APROBADAS) * 100 / total
    if total
    else 0
)

seccion('RESULTADO FINAL')

print(f'Total de pruebas: {total}')
print(f'Pruebas exitosas: {len(APROBADAS)}')
print(f'Pruebas fallidas: {len(FALLIDAS)}')
print(f'Porcentaje de exito: {porcentaje:.2f}%')

if FALLIDAS:

    print('\nVERIFICACIONES PENDIENTES:')

    for nombre in FALLIDAS:
        print(f' - {nombre}')

    print('\nRESULTADO: REQUIERE REVISION.')

    raise SystemExit(1)

else:

    print(
        '\nDETECCION DE EXPORTACIONES MASIVAS Y '
        'REITERADAS VALIDADA SATISFACTORIAMENTE.'
    )

print('=' * 65)