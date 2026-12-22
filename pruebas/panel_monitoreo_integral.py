import uuid
import hashlib

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.test import Client
from django.test.utils import setup_test_environment
from django.urls import reverse
from django.utils import timezone

from auditoria.models import EventoAuditoria

from monitoreo.models import (
    AlertaSeguridad,
    AlertaEvento,
    ActuacionAlerta,
    NotificacionAlerta,
    ReglaDeteccion,
    Criticidad,
    EstadoAlerta,
)

from monitoreo.decorators import (
    puede_acceder_monitoreo,
)

from monitoreo.consultas import (
    obtener_filtros,
    consultar_alertas,
    obtener_catalogos,
    obtener_estado_reglas,
    obtener_estado_motor,
    consultar_evidencias,
    consultar_actuaciones,
    consultar_notificaciones,
)

from monitoreo.indicadores import (
    calcular_indicadores,
)

from monitoreo.graficos import (
    generar_graficos_monitoreo,
    serializar_graficos_monitoreo,
)


# ==========================================
# CONFIGURACION DE PRUEBAS
# ==========================================

Usuario = get_user_model()

HOST = 'portal-estadistico.presidencia.gob.bo'

IDENTIFICADOR = uuid.uuid4().hex

resultados = []

setup_test_environment()


def verificar(nombre, condicion):

    correcto = bool(condicion)

    resultados.append(
        (nombre, correcto)
    )

    estado = 'OK' if correcto else 'ERROR'

    print(f'[{estado}] {nombre}')


def seccion(nombre):

    print('\n' + '=' * 65)
    print(nombre)
    print('=' * 65)


def generar_hash(valor):

    return hashlib.sha256(
        valor.encode('utf-8')
    ).hexdigest()


def crear_cliente(usuario=None):

    cliente = Client(
        HTTP_HOST=HOST,
        REMOTE_ADDR='192.0.2.100',
    )

    if usuario is not None:

        cliente.force_login(usuario)

    return cliente


def crear_usuario(
    sufijo,
    superusuario=False,
    staff=False,
    activo=True,
    cambio_password=False,
):

    return Usuario.objects.create_user(

        username=(
            f'prueba_mon_{IDENTIFICADOR}_{sufijo}'
        ),

        first_name='Usuario',

        last_name='Prueba Monitoreo',

        password=None,

        rol=(
            'ADMINISTRADOR'
            if superusuario or staff
            else 'OPERADOR'
        ),

        is_superuser=superusuario,

        is_staff=staff,

        is_active=activo,

        debe_cambiar_password=cambio_password,

    )


def crear_alerta(
    regla,
    usuario,
    criticidad,
    estado,
    responsable=None,
):

    ahora = timezone.now()

    codigo = uuid.uuid4()

    fecha_cierre = None

    if estado in (
        EstadoAlerta.RESUELTA,
        EstadoAlerta.DESCARTADA,
    ):

        fecha_cierre = ahora

    return AlertaSeguridad.objects.create(

        codigo=codigo,

        regla=regla,

        titulo=f'ALERTA PRUEBA {codigo}',

        descripcion=(
            'Alerta temporal para prueba integral.'
        ),

        criticidad=criticidad,

        estado=estado,

        usuario_afectado=usuario,

        nombre_usuario=usuario.username,

        direccion_ip='192.0.2.100',

        clave_agrupacion=generar_hash(
            f'grupo-{codigo}'
        ),

        huella=generar_hash(
            f'huella-{codigo}'
        ),

        cantidad_eventos=1,

        cantidad_registros=100,

        fecha_primer_evento=(
            ahora - timedelta(hours=3)
        ),

        fecha_ultimo_evento=(
            ahora - timedelta(hours=2)
        ),

        fecha_deteccion=(
            ahora - timedelta(hours=2)
        ),

        fecha_cierre=fecha_cierre,

        responsable=responsable,

        detalles={
            'prueba_integral': True,
        },

    )


# ==========================================
# EJECUCION INTEGRAL
# ==========================================

try:

    with transaction.atomic():

        seccion('1. PREPARACION DE DATOS TEMPORALES')

        administrador = crear_usuario(
            'admin',
            superusuario=True,
            staff=True,
        )

        operador = crear_usuario(
            'operador'
        )

        administrador_limitado = crear_usuario(
            'limitado',
            staff=True,
        )

        usuario_inactivo = crear_usuario(
            'inactivo',
            superusuario=True,
            staff=True,
            activo=False,
        )

        usuario_password = crear_usuario(
            'password',
            superusuario=True,
            staff=True,
            cambio_password=True,
        )

        usuario_sin_staff = crear_usuario(
            'sin_staff',
            superusuario=True,
            staff=False,
        )

        regla = ReglaDeteccion.objects.create(

            codigo=f'prueba-{IDENTIFICADOR}',

            nombre='Regla temporal de prueba',

            tipo=ReglaDeteccion.Tipo.LOGIN_FALLIDO,

            criticidad=Criticidad.ALTA,

            umbral=5,

            ventana_minutos=15,

            intervalo_repeticion_minutos=30,

            activa=False,

            notificar=False,

        )

        alerta_critica = crear_alerta(
            regla,
            operador,
            Criticidad.CRITICA,
            EstadoAlerta.NUEVA,
        )

        alerta_alta = crear_alerta(
            regla,
            operador,
            Criticidad.ALTA,
            EstadoAlerta.EN_REVISION,
            administrador,
        )

        alerta_media = crear_alerta(
            regla,
            operador,
            Criticidad.MEDIA,
            EstadoAlerta.RESUELTA,
            administrador,
        )

        alerta_baja = crear_alerta(
            regla,
            operador,
            Criticidad.BAJA,
            EstadoAlerta.DESCARTADA,
        )

        alertas = [
            alerta_critica,
            alerta_alta,
            alerta_media,
            alerta_baja,
        ]

        ids_alertas = [
            alerta.pk
            for alerta in alertas
        ]

        queryset = AlertaSeguridad.objects.filter(
            pk__in=ids_alertas
        )

        verificar(
            'Creacion de cuatro alertas temporales',
            queryset.count() == 4,
        )

        # ----------------------------------
        # Evidencias, actuaciones y avisos
        # ----------------------------------

        evento_ids = []

        for numero in range(26):

            evento = EventoAuditoria.objects.create(

                usuario=operador,

                nombre_usuario=operador.username,

                nombre_completo=(
                    operador.get_full_name()
                ),

                rol_usuario=operador.rol,

                accion=(
                    EventoAuditoria.Accion.LOGIN_FALLIDO
                ),

                resultado=(
                    EventoAuditoria.Resultado.FALLIDO
                ),

                modulo='prueba_monitoreo',

                recurso='prueba_integral',

                descripcion=(
                    f'Evento temporal numero {numero}'
                ),

                direccion_ip='192.0.2.100',

                metodo_http='POST',

                ruta='/cuentas/login/',

                fecha_evento=(
                    alerta_critica.fecha_primer_evento
                    + timedelta(seconds=numero)
                ),

            )

            evento_ids.append(evento.pk)

            AlertaEvento.objects.create(
                alerta=alerta_critica,
                evento=evento,
            )

            ActuacionAlerta.objects.create(

                alerta=alerta_critica,

                funcionario=administrador,

                tipo=(
                    ActuacionAlerta.Tipo.OBSERVACION
                ),

                descripcion=(
                    f'Actuacion temporal {numero}'
                ),

            )

            NotificacionAlerta.objects.create(

                alerta=alerta_critica,

                destinatario='prueba@example.invalid',

                asunto=(
                    f'Notificacion temporal {numero}'
                ),

                estado=(
                    NotificacionAlerta.Estado.CANCELADA
                ),

                clave_envio=generar_hash(
                    f'{IDENTIFICADOR}-{numero}'
                ),

            )

        alerta_critica.cantidad_eventos = 26

        alerta_critica.save(
            update_fields=['cantidad_eventos']
        )

        verificar(
            'Evidencias temporales vinculadas',
            consultar_evidencias(
                alerta_critica
            ).count() == 26,
        )

        verificar(
            'Actuaciones temporales registradas',
            consultar_actuaciones(
                alerta_critica
            ).count() == 26,
        )

        verificar(
            'Notificaciones temporales registradas',
            consultar_notificaciones(
                alerta_critica
            ).count() == 26,
        )

        # ==================================
        # SEGURIDAD
        # ==================================

        seccion('2. CONTROL DE ACCESO')

        verificar(
            'Superusuario autorizado',
            puede_acceder_monitoreo(
                administrador
            ),
        )

        for nombre, usuario in [

            ('Operador', operador),

            (
                'Administrador limitado',
                administrador_limitado,
            ),

            (
                'Usuario inactivo',
                usuario_inactivo,
            ),

            (
                'Cambio de password pendiente',
                usuario_password,
            ),

            (
                'Superusuario sin staff',
                usuario_sin_staff,
            ),

        ]:

            verificar(
                f'Acceso restringido: {nombre}',
                not puede_acceder_monitoreo(
                    usuario
                ),
            )

        url_panel = reverse('monitoreo:inicio')

        url_detalle = reverse(
            'monitoreo:detalle',
            kwargs={
                'codigo': alerta_critica.codigo,
            },
        )

        cliente_admin = crear_cliente(
            administrador
        )

        cliente_operador = crear_cliente(
            operador
        )

        cliente_anonimo = crear_cliente()

        verificar(
            'Usuario anonimo redirigido al login',
            cliente_anonimo.get(
                url_panel,
                secure=True,
            ).status_code == 302,
        )

        verificar(
            'Operador recibe HTTP 403 en panel',
            cliente_operador.get(
                url_panel,
                secure=True,
            ).status_code == 403,
        )

        verificar(
            'Operador recibe HTTP 403 en detalle',
            cliente_operador.get(
                url_detalle,
                secure=True,
            ).status_code == 403,
        )

        for nombre, usuario in [

            (
                'Administrador limitado',
                administrador_limitado,
            ),

            (
                'Password pendiente',
                usuario_password,
            ),

            (
                'Superusuario sin staff',
                usuario_sin_staff,
            ),

        ]:

            cliente = crear_cliente(usuario)

            verificar(
                f'HTTP 403: {nombre}',
                cliente.get(
                    url_panel,
                    secure=True,
                ).status_code == 403,
            )

        verificar(
            'Metodo POST rechazado en panel',
            cliente_admin.post(
                url_panel,
                secure=True,
            ).status_code == 405,
        )

        verificar(
            'Metodo POST rechazado en detalle',
            cliente_admin.post(
                url_detalle,
                secure=True,
            ).status_code == 405,
        )

        # ==================================
        # FILTROS
        # ==================================

        seccion('3. CONSULTAS Y FILTROS')

        filtros = obtener_filtros({
            'regla': regla.codigo,
            'fecha_desde': '',
            'fecha_hasta': '',
        })

        verificar(
            'Regla de prueba reconocida',
            not filtros['errores'],
        )

        verificar(
            'Consulta por regla devuelve cuatro alertas',
            consultar_alertas(
                filtros
            ).count() == 4,
        )

        casos = [

            (
                'Criticidad',
                {'criticidad': 'CRITICA'},
                1,
            ),

            (
                'Estado',
                {'estado': 'RESUELTA'},
                1,
            ),

            (
                'Usuario',
                {'usuario': operador.username},
                4,
            ),

            (
                'Direccion IP',
                {'direccion_ip': '192.0.2.100'},
                4,
            ),

            (
                'IPv4 representada como IPv6',
                {
                    'direccion_ip':
                    '::ffff:192.0.2.100',
                },
                4,
            ),

            (
                'Responsable',
                {
                    'responsable':
                    administrador.username,
                },
                2,
            ),

            (
                'Codigo UUID',
                {
                    'codigo':
                    str(alerta_critica.codigo),
                },
                1,
            ),

            (
                'Fecha sin coincidencias',
                {
                    'fecha_desde': '2000-01-01',
                    'fecha_hasta': '2000-01-02',
                },
                0,
            ),

            (
                'Filtros combinados',
                {
                    'criticidad': 'ALTA',
                    'estado': 'EN_REVISION',
                    'usuario': operador.username,
                    'direccion_ip': '192.0.2.100',
                },
                1,
            ),

        ]

        for nombre, parametros, esperado in casos:

            datos = {

                'regla': regla.codigo,

                'fecha_desde': '',

                'fecha_hasta': '',

                **parametros,

            }

            filtros = obtener_filtros(datos)

            verificar(

                f'Filtro: {nombre}',

                not filtros['errores']

                and consultar_alertas(
                    filtros
                ).count() == esperado,

            )

        casos_invalidos = [

            {'criticidad': 'INVALIDA'},

            {'estado': 'INVALIDO'},

            {'regla': 'regla-inexistente-' + IDENTIFICADOR},

            {'direccion_ip': '999.999.999.999'},

            {'codigo': 'uuid-invalido'},

            {'fecha_desde': 'fecha-invalida'},

            {
                'fecha_desde': '2026-12-31',
                'fecha_hasta': '2026-01-01',
            },

            {'usuario': 'x' * 151},

            {'responsable': 'x' * 151},

        ]

        for parametros in casos_invalidos:

            filtros = obtener_filtros(
                parametros
            )

            verificar(

                f'Rechazo de filtro invalido: '
                f'{list(parametros.keys())}',

                bool(filtros['errores'])

                and not consultar_alertas(
                    filtros
                ).exists(),

            )

        # ==================================
        # INDICADORES
        # ==================================

        seccion('4. INDICADORES ESTADISTICOS')

        indicadores = calcular_indicadores(
            queryset
        )

        esperados = {

            'total_alertas': 4,

            'alertas_abiertas': 2,

            'alertas_cerradas': 2,

            'alertas_criticas': 1,

            'alertas_altas': 1,

            'alertas_medias': 1,

            'alertas_bajas': 1,

            'alertas_resueltas': 1,

            'alertas_descartadas': 1,

            'alertas_prioritarias': 2,

            'alertas_criticas_abiertas': 1,

            'alertas_altas_abiertas': 1,

            'alertas_asignadas': 1,

            'alertas_sin_asignar': 1,

            'usuarios_afectados': 1,

            'direcciones_ip': 1,

            'reglas_con_alertas': 1,

            'porcentaje_resolucion': 25,

            'porcentaje_cierre': 50,

            'porcentaje_abiertas': 50,

            'porcentaje_asignacion': 50,

            'tiempo_promedio_resolucion_horas': 2,

        }

        for campo, esperado in esperados.items():

            obtenido = indicadores.get(campo)

            verificar(

                f'{campo}: '
                f'esperado={esperado}, '
                f'obtenido={obtenido}',

                obtenido == esperado,

            )

        vacios = calcular_indicadores(
            queryset.none()
        )

        verificar(
            'Indicadores sin alertas',
            vacios['total_alertas'] == 0,
        )

        verificar(
            'Porcentaje sin division entre cero',
            vacios['porcentaje_resolucion'] == 0,
        )

        verificar(
            'Tiempo promedio sin datos',
            vacios[
                'tiempo_promedio_resolucion_horas'
            ] is None,
        )

        # ==================================
        # GRAFICOS
        # ==================================

        seccion('5. GRAFICOS ESTADISTICOS')

        nombres_graficos = {

            'criticidad',

            'estados',

            'evolucion',

            'reglas',

            'usuarios',

            'direcciones_ip',

        }

        figuras = generar_graficos_monitoreo(
            queryset
        )

        verificar(
            'Generacion de seis graficos',
            set(figuras.keys()) == nombres_graficos,
        )

        graficos = serializar_graficos_monitoreo(
            figuras
        )

        for nombre in sorted(nombres_graficos):

            grafico = graficos.get(
                nombre,
                {},
            )

            verificar(

                f'Grafico serializado: {nombre}',

                'data' in grafico

                and 'layout' in grafico

                and bool(grafico['data']),

            )

        graficos_vacios = (
            serializar_graficos_monitoreo(
                generar_graficos_monitoreo(
                    queryset.none()
                )
            )
        )

        verificar(

            'Seis graficos sin datos',

            set(graficos_vacios.keys())
            == nombres_graficos

            and all(

                not grafico['data']

                and bool(
                    grafico['layout'].get(
                        'annotations'
                    )
                )

                for grafico in
                graficos_vacios.values()

            ),

        )

        # ==================================
        # REGLAS Y MOTOR
        # ==================================

        seccion('6. ESTADO DE REGLAS Y MOTOR')

        catalogos = obtener_catalogos()

        verificar(
            'Catalogo de cuatro criticidades',
            len(catalogos['criticidades']) == 4,
        )

        verificar(
            'Catalogo de cinco estados',
            len(catalogos['estados']) == 5,
        )

        verificar(

            'Regla temporal incluida en catalogo',

            any(

                item['codigo'] == regla.codigo

                for item in catalogos['reglas']

            ),

        )

        estado_reglas = obtener_estado_reglas()

        verificar(

            'Coherencia de reglas activas e inactivas',

            estado_reglas['total_reglas']

            == estado_reglas['reglas_activas']

            + estado_reglas['reglas_inactivas'],

        )

        estado_motor = obtener_estado_motor()

        verificar(

            'Estructura del estado del motor',

            {

                'disponible',

                'estado',

                'eventos_procesados',

                'alertas_generadas',

                'errores',

            }.issubset(estado_motor),

        )

        verificar(

            'Estado reconocido del motor',

            estado_motor['estado'] in {

                'NO_CONFIGURADO',

                'EJECUCION_REGISTRADA',

                'SIN_EJECUCIONES',

                'CON_ERRORES',

                'SIN_PROCESAMIENTO_EXITOSO',

                'SIN_ERROR_REGISTRADO',

            },

        )

        # ==================================
        # INTERFAZ PRINCIPAL
        # ==================================

        seccion('7. INTERFAZ DEL PANEL')

        respuesta = cliente_admin.get(

            url_panel,

            {

                'regla': regla.codigo,

                'fecha_desde': '',

                'fecha_hasta': '',

            },

            secure=True,

        )

        verificar(
            'Panel responde HTTP 200',
            respuesta.status_code == 200,
        )

        contenido = respuesta.content.decode(
            'utf-8'
        )

        verificar(
            'Menu de monitoreo visible',
            'Monitoreo y seguridad' in contenido,
        )

        verificar(
            'Panel contiene alerta temporal',
            alerta_critica.titulo in contenido,
        )

        verificar(
            'Datos JSON de graficos presentes',
            'datos-graficos-monitoreo' in contenido,
        )

        verificar(

            'Total de registros en contexto',

            respuesta.context is not None

            and respuesta.context[
                'total_registros'
            ] == 4,

        )

        verificar(

            'Respuesta no almacenable en cache',

            'no-store' in respuesta.get(
                'Cache-Control',
                '',
            ),

        )

        respuesta_operador = cliente_operador.get(
            reverse('panel:inicio'),
            secure=True,
        )

        verificar(

            'Menu oculto para operador',

            respuesta_operador.status_code == 200

            and 'Monitoreo y seguridad'
            not in respuesta_operador.content.decode(
                'utf-8'
            ),

        )

        # ==================================
        # DETALLE INDIVIDUAL
        # ==================================

        seccion('8. DETALLE INDIVIDUAL')

        respuesta = cliente_admin.get(
            url_detalle,
            secure=True,
        )

        verificar(
            'Detalle responde HTTP 200',
            respuesta.status_code == 200,
        )

        contenido = respuesta.content.decode(
            'utf-8'
        )

        verificar(
            'Codigo UUID visible',
            str(alerta_critica.codigo) in contenido,
        )

        verificar(
            'Titulo de alerta visible',
            alerta_critica.titulo in contenido,
        )

        verificar(
            'Seccion de evidencias visible',
            'Evidencias de auditoría' in contenido,
        )

        verificar(
            'Historial de actuaciones visible',
            'Historial de actuaciones' in contenido,
        )

        verificar(
            'Historial de notificaciones visible',
            'Historial de notificaciones' in contenido,
        )

        verificar(
            'Detalles tecnicos visibles',
            'prueba_integral' in contenido,
        )

        url_evento = reverse(

            'auditoria:detalle',

            args=[evento_ids[-1]],

        )

        verificar(
            'Enlace al evento original de auditoria',
            url_evento in contenido,
        )

        verificar(

            'Evento original accesible',

            cliente_admin.get(
                url_evento,
                secure=True,
            ).status_code == 200,

        )

        verificar(

            'Alerta inexistente devuelve HTTP 404',

            cliente_admin.get(

                reverse(

                    'monitoreo:detalle',

                    kwargs={
                        'codigo': uuid.uuid4(),
                    },

                ),

                secure=True,

            ).status_code == 404,

        )

        # ==================================
        # PAGINACION
        # ==================================

        seccion('9. PAGINACION INDEPENDIENTE')

        for nombre in [

            'evidencias',

            'actuaciones',

            'notificaciones',

        ]:

            pagina = respuesta.context[
                f'pagina_{nombre}'
            ]

            verificar(

                f'{nombre}: 25 registros primera pagina',

                len(pagina.object_list) == 25,

            )

            verificar(

                f'{nombre}: total de 26 registros',

                pagina.paginator.count == 26,

            )

            verificar(

                f'{nombre}: dos paginas',

                pagina.paginator.num_pages == 2,

            )

        segunda_pagina = cliente_admin.get(

            url_detalle,

            {

                'pagina_evidencias': 2,

                'pagina_actuaciones': 2,

                'pagina_notificaciones': 2,

            },

            secure=True,

        )

        verificar(

            'Segunda pagina responde HTTP 200',

            segunda_pagina.status_code == 200,

        )

        for nombre in [

            'evidencias',

            'actuaciones',

            'notificaciones',

        ]:

            pagina = segunda_pagina.context[
                f'pagina_{nombre}'
            ]

            verificar(

                f'{nombre}: segundo bloque correcto',

                pagina.number == 2

                and len(pagina.object_list) == 1,

            )

        independiente = cliente_admin.get(

            url_detalle,

            {

                'pagina_evidencias': 2,

                'pagina_actuaciones': 1,

                'pagina_notificaciones': 1,

            },

            secure=True,

        )

        verificar(

            'Paginaciones independientes',

            independiente.context[
                'pagina_evidencias'
            ].number == 2

            and independiente.context[
                'pagina_actuaciones'
            ].number == 1

            and independiente.context[
                'pagina_notificaciones'
            ].number == 1,

        )

        # ==================================
        # AUDITORIA
        # ==================================

        seccion('10. AUDITORIA DEL MODULO')

        eventos_admin = EventoAuditoria.objects.filter(

            usuario=administrador,

            modulo='monitoreo',

        )

        verificar(

            'Consulta de filtros auditada',

            eventos_admin.filter(

                accion=(
                    EventoAuditoria.Accion.CONSULTA_FILTROS
                ),

                resultado=(
                    EventoAuditoria.Resultado.EXITOSO
                ),

            ).exists(),

        )

        verificar(

            'Consulta individual auditada',

            eventos_admin.filter(

                accion=(
                    EventoAuditoria.Accion.ACCESO_DASHBOARD
                ),

                recurso=(
                    f'alerta_seguridad:'
                    f'{alerta_critica.codigo}'
                ),

                resultado=(
                    EventoAuditoria.Resultado.EXITOSO
                ),

            ).exists(),

        )

        verificar(

            'Acceso denegado auditado',

            EventoAuditoria.objects.filter(

                usuario=operador,

                modulo='monitoreo',

                accion=(
                    EventoAuditoria.Accion.ACCESO_DENEGADO
                ),

                resultado=(
                    EventoAuditoria.Resultado.DENEGADO
                ),

            ).exists(),

        )

        # ==================================
        # ROLLBACK OBLIGATORIO
        # ==================================

        seccion('11. REVERSIÓN DE DATOS TEMPORALES')

        transaction.set_rollback(True)

    verificar(

        'Usuarios temporales revertidos',

        not Usuario.objects.filter(

            username__startswith=(
                f'prueba_mon_{IDENTIFICADOR}'
            ),

        ).exists(),

    )

    verificar(

        'Alertas temporales revertidas',

        not AlertaSeguridad.objects.filter(

            pk__in=ids_alertas,

        ).exists(),

    )

    verificar(

        'Regla temporal revertida',

        not ReglaDeteccion.objects.filter(

            codigo=f'prueba-{IDENTIFICADOR}',

        ).exists(),

    )

    verificar(

        'Eventos temporales revertidos',

        not EventoAuditoria.objects.filter(

            pk__in=evento_ids,

        ).exists(),

    )

    verificar(

        'Evidencias temporales revertidas',

        not AlertaEvento.objects.filter(

            alerta_id__in=ids_alertas,

        ).exists(),

    )

    verificar(

        'Actuaciones temporales revertidas',

        not ActuacionAlerta.objects.filter(

            alerta_id__in=ids_alertas,

        ).exists(),

    )

    verificar(

        'Notificaciones temporales revertidas',

        not NotificacionAlerta.objects.filter(

            alerta_id__in=ids_alertas,

        ).exists(),

    )

except Exception as error:

    verificar(
        f'Excepcion durante la prueba: {error}',
        False,
    )

    import traceback

    traceback.print_exc()


# ==========================================
# RESULTADO FINAL
# ==========================================

seccion('RESULTADO FINAL DE LA PRUEBA INTEGRAL')

total = len(resultados)

correctas = sum(
    1 for _, correcto in resultados
    if correcto
)

fallidas = total - correctas

print(f'Total de comprobaciones: {total}')
print(f'Comprobaciones correctas: {correctas}')
print(f'Comprobaciones fallidas: {fallidas}')

if fallidas:

    print('\nCOMPROBACIONES PENDIENTES:')

    for nombre, correcto in resultados:

        if not correcto:

            print(f' - {nombre}')

    print('\nRESULTADO: PRUEBA NO SUPERADA')

    raise SystemExit(1)

else:

    print('\nRESULTADO: PRUEBA SUPERADA')

    print(
        'Panel de monitoreo validado correctamente.'
    )

    print(
        'Datos temporales revertidos mediante rollback.'
    )