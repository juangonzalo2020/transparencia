import uuid

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from unittest.mock import patch

from django.db import connection, transaction
from django.utils import timezone

from auditoria.models import EventoAuditoria

from monitoreo.models import (
    ReglaDeteccion,
    AlertaSeguridad,
    AlertaEvento,
    ActuacionAlerta,
    ControlMonitoreo,
    EstadoAlerta,
    Criticidad,
)

from monitoreo.utilidades import (
    normalizar_usuario,
    normalizar_ip,
    normalizar_id,
    generar_hash,
    generar_clave_agrupacion,
    generar_huella_alerta,
)

from monitoreo.detectores import evaluar_regla

from monitoreo.servicios import (
    procesar_deteccion,
    RESULTADO_CREADA,
    RESULTADO_ACTUALIZADA,
    RESULTADO_DUPLICADA,
)

from monitoreo.motor import (
    ejecutar_motor,
    obtener_bloqueo,
    liberar_bloqueo,
)

from monitoreo.constantes import (
    CLAVE_BLOQUEO_POSTGRESQL,
)


# ==========================================
# CONTROL DE PRUEBAS
# ==========================================

resultados = []

prefijo = 'prueba-mon-' + uuid.uuid4().hex[:12]

ahora = timezone.now()

Accion = EventoAuditoria.Accion
Resultado = EventoAuditoria.Resultado
Tipo = ReglaDeteccion.Tipo


def verificar(nombre, condicion):

    correcto = bool(condicion)

    resultados.append(
        (nombre, correcto)
    )

    estado = 'OK' if correcto else 'ERROR'

    print(f'[{estado}] {nombre}')


def seccion(nombre):

    print()
    print('=' * 65)
    print(nombre)
    print('=' * 65)


# ==========================================
# GENERACION DE DATOS TEMPORALES
# ==========================================

def crear_regla(
    codigo,
    tipo,
    umbral=1,
    ventana=15,
    configuracion=None
):

    return ReglaDeteccion.objects.create(

        codigo=f'{prefijo}-{codigo}',

        nombre=f'Prueba {codigo}',

        tipo=tipo,

        criticidad=Criticidad.ALTA,

        umbral=umbral,

        ventana_minutos=ventana,

        intervalo_repeticion_minutos=30,

        configuracion=configuracion or {},

        activa=True,

        notificar=False,

    )


def crear_evento(
    accion,
    resultado,
    minutos=0,
    usuario='usuario.prueba',
    ip='192.0.2.200',
    detalles=None,
    cantidad=None,
    fecha=None,
    codigo_http=200
):

    return EventoAuditoria.objects.create(

        nombre_usuario=usuario,

        nombre_completo='Usuario temporal',

        rol_usuario='OPERADOR',

        accion=accion,

        resultado=resultado,

        modulo=prefijo,

        recurso='recurso-prueba',

        descripcion='Evento temporal de prueba',

        detalles=detalles or {},

        cantidad_registros=cantidad,

        direccion_ip=ip,

        metodo_http='POST',

        ruta='/prueba-monitoreo/',

        codigo_http=codigo_http,

        fecha_evento=(
            fecha
            if fecha is not None
            else ahora + timedelta(minutes=minutos)
        ),

    )


def detectar(regla, eventos):

    return list(
        evaluar_regla(regla, eventos)
    )


# ==========================================
# REGISTRO DE ESTADO INICIAL
# ==========================================

MODELOS = (

    EventoAuditoria,

    ReglaDeteccion,

    AlertaSeguridad,

    AlertaEvento,

    ActuacionAlerta,

    ControlMonitoreo,

)

conteos_iniciales = {

    modelo.__name__: modelo.objects.count()

    for modelo in MODELOS

}

if ReglaDeteccion.objects.filter(
    activa=True
).exists():

    raise RuntimeError(
        'Existen reglas activas. '
        'La prueba requiere las reglas '
        'institucionales desactivadas.'
    )


# ==========================================
# INICIO DE TRANSACCION
# ==========================================

try:

    with transaction.atomic():

        try:

            # ==================================
            # 1. UTILIDADES
            # ==================================

            seccion('1. UTILIDADES Y NORMALIZACION')

            verificar(

                'Normalizacion de usuario',

                normalizar_usuario(
                    '  Usuario.Prueba  '
                ) == 'usuario.prueba'

            )

            verificar(

                'Normalizacion IPv4',

                normalizar_ip(
                    '192.0.2.200'
                ) == '192.0.2.200'

            )

            verificar(

                'Normalizacion IPv4 mapeada',

                normalizar_ip(
                    '::ffff:192.0.2.200'
                ) == '192.0.2.200'

            )

            verificar(

                'Rechazo de IP invalida',

                normalizar_ip(
                    'direccion-invalida'
                ) is None

            )

            verificar(

                'Rechazo de identificador booleano',

                normalizar_id(True) is None

            )

            verificar(

                'Rechazo de identificador negativo',

                normalizar_id(-1) is None

            )

            verificar(

                'Identificador numerico valido',

                normalizar_id('100') == 100

            )

            hash1 = generar_hash({
                'a': 1,
                'b': 2,
            })

            hash2 = generar_hash({
                'b': 2,
                'a': 1,
            })

            verificar(

                'SHA-256 de 64 caracteres',

                len(hash1) == 64

            )

            verificar(

                'Hash independiente del orden',

                hash1 == hash2

            )

            clave1 = generar_clave_agrupacion(

                'login-fallido',

                usuario='usuario1',

                ip='192.0.2.1',

            )

            clave2 = generar_clave_agrupacion(

                'login-fallido',

                usuario='usuario2',

                ip='192.0.2.1',

            )

            verificar(

                'Agrupaciones independientes',

                clave1 != clave2

            )

            verificar(

                'Huellas por evento independientes',

                generar_huella_alerta(
                    'login-fallido',
                    clave1,
                    1
                )

                !=

                generar_huella_alerta(
                    'login-fallido',
                    clave1,
                    2
                )

            )


            # ==================================
            # 2. INTENTOS FALLIDOS
            # ==================================

            seccion('2. AUTENTICACION FALLIDA')

            regla_login = crear_regla(

                'login',

                Tipo.LOGIN_FALLIDO,

                umbral=5,

                ventana=15,

            )

            fallidos = [

                crear_evento(

                    Accion.LOGIN_FALLIDO,

                    Resultado.FALLIDO,

                    minutos=-10 + indice,

                )

                for indice in range(5)

            ]

            verificar(

                'Cuatro intentos no generan alerta',

                len(
                    detectar(
                        regla_login,
                        fallidos[:4]
                    )
                ) == 0

            )

            detecciones = detectar(

                regla_login,

                fallidos

            )

            verificar(

                'Cinco intentos generan deteccion',

                len(detecciones) == 1

            )

            deteccion_login = detecciones[0]

            verificar(

                'Cinco evidencias identificadas',

                deteccion_login.cantidad_eventos == 5

            )

            otro_usuario = crear_evento(

                Accion.LOGIN_FALLIDO,

                Resultado.FALLIDO,

                usuario='usuario.diferente',

            )

            verificar(

                'Usuarios diferentes no se mezclan',

                len(
                    detectar(

                        regla_login,

                        fallidos[:4] + [
                            otro_usuario
                        ]

                    )
                ) == 0

            )

            otra_ip = crear_evento(

                Accion.LOGIN_FALLIDO,

                Resultado.FALLIDO,

                ip='192.0.2.201',

            )

            verificar(

                'Direcciones IP diferentes no se mezclan',

                len(
                    detectar(

                        regla_login,

                        fallidos[:4] + [
                            otra_ip
                        ]

                    )
                ) == 0

            )

            evento_antiguo = crear_evento(

                Accion.LOGIN_FALLIDO,

                Resultado.FALLIDO,

                minutos=-60,

            )

            verificar(

                'Respeto de ventana temporal',

                len(
                    detectar(

                        regla_login,

                        fallidos[:4] + [
                            evento_antiguo
                        ]

                    )
                ) == 0

            )


            # ==================================
            # 3. FUERZA BRUTA
            # ==================================

            seccion('3. FUERZA BRUTA')

            regla_fuerza = crear_regla(

                'fuerza',

                Tipo.FUERZA_BRUTA,

            )

            bloqueo = crear_evento(

                Accion.ACCESO_DENEGADO,

                Resultado.DENEGADO,

                detalles={

                    'motivo':
                        'BLOQUEO_FUERZA_BRUTA',

                },

                codigo_http=429,

            )

            verificar(

                'Deteccion de bloqueo por fuerza bruta',

                len(
                    detectar(
                        regla_fuerza,
                        [bloqueo]
                    )
                ) == 1

            )

            verificar(

                'Login fallido ordinario no es bloqueo',

                len(
                    detectar(
                        regla_fuerza,
                        fallidos
                    )
                ) == 0

            )


            # ==================================
            # 4. ACCESOS DENEGADOS
            # ==================================

            seccion('4. ACCESOS DENEGADOS')

            regla_acceso = crear_regla(

                'acceso',

                Tipo.ACCESO_DENEGADO,

                umbral=3,

                ventana=10,

            )

            denegados = [

                crear_evento(

                    Accion.ACCESO_DENEGADO,

                    Resultado.DENEGADO,

                    minutos=-3 + indice,

                    detalles={

                        'motivo':
                            'SIN_PERMISO_VISUALIZACION',

                    },

                    codigo_http=403,

                )

                for indice in range(3)

            ]

            verificar(

                'Dos accesos denegados no generan alerta',

                len(
                    detectar(
                        regla_acceso,
                        denegados[:2]
                    )
                ) == 0

            )

            verificar(

                'Tres accesos denegados generan alerta',

                len(
                    detectar(
                        regla_acceso,
                        denegados
                    )
                ) == 1

            )

            verificar(

                'Bloqueo por fuerza bruta excluido',

                len(
                    detectar(

                        regla_acceso,

                        denegados[:2] + [bloqueo]

                    )
                ) == 0

            )

            password_pendiente = crear_evento(

                Accion.ACCESO_DENEGADO,

                Resultado.DENEGADO,

                detalles={

                    'motivo':
                        'CAMBIO_PASSWORD_PENDIENTE',

                },

                codigo_http=403,

            )

            verificar(

                'Cambio obligatorio de password excluido',

                len(
                    detectar(

                        regla_acceso,

                        denegados[:2] + [
                            password_pendiente
                        ]

                    )
                ) == 0

            )


            # ==================================
            # 5. EXPORTACIONES
            # ==================================

            seccion('5. EXPORTACIONES')

            regla_reiterada = crear_regla(

                'reiterada',

                Tipo.EXPORTACION_REITERADA,

                umbral=5,

                ventana=10,

            )

            regla_masiva = crear_regla(

                'masiva',

                Tipo.EXPORTACION_MASIVA,

                umbral=5000,

            )

            exportaciones = [

                crear_evento(

                    Accion.EXPORTACION_EXCEL,

                    Resultado.EXITOSO,

                    minutos=-5 + indice,

                    cantidad=100,

                )

                for indice in range(5)

            ]

            verificar(

                'Cuatro exportaciones bajo el umbral',

                len(
                    detectar(

                        regla_reiterada,

                        exportaciones[:4]

                    )
                ) == 0

            )

            verificar(

                'Cinco exportaciones generan alerta',

                len(
                    detectar(

                        regla_reiterada,

                        exportaciones

                    )
                ) == 1

            )

            exportacion_menor = crear_evento(

                Accion.EXPORTACION_CSV,

                Resultado.EXITOSO,

                cantidad=4999,

            )

            exportacion_mayor = crear_evento(

                Accion.EXPORTACION_CSV,

                Resultado.EXITOSO,

                cantidad=5000,

            )

            exportacion_fallida = crear_evento(

                Accion.EXPORTACION_EXCEL,

                Resultado.FALLIDO,

                cantidad=10000,

                codigo_http=500,

            )

            verificar(

                '4999 registros bajo el umbral',

                len(
                    detectar(

                        regla_masiva,

                        [exportacion_menor]

                    )
                ) == 0

            )

            verificar(

                '5000 registros generan alerta',

                len(
                    detectar(

                        regla_masiva,

                        [exportacion_mayor]

                    )
                ) == 1

            )

            verificar(

                'Exportacion fallida excluida',

                len(
                    detectar(

                        regla_masiva,

                        [exportacion_fallida]

                    )
                ) == 0

            )


            # ==================================
            # 6. PRIVILEGIOS
            # ==================================

            seccion('6. ELEVACION DE PRIVILEGIOS')

            regla_privilegios = crear_regla(

                'privilegios',

                Tipo.ELEVACION_PRIVILEGIOS,

            )

            elevacion = crear_evento(

                Accion.MODIFICACION_USUARIO,

                Resultado.EXITOSO,

                detalles={

                    'usuario_afectado':
                        'usuario.temporal',

                    'estado_anterior': {
                        'is_superuser': False,
                    },

                    'estado_nuevo': {
                        'is_superuser': True,
                    },

                },

            )

            verificar(

                'Elevacion a superusuario detectada',

                len(
                    detectar(

                        regla_privilegios,

                        [elevacion]

                    )
                ) == 1

            )

            cambio_normal = crear_evento(

                Accion.MODIFICACION_USUARIO,

                Resultado.EXITOSO,

                detalles={

                    'estado_anterior': {
                        'is_superuser': False,
                    },

                    'estado_nuevo': {
                        'is_superuser': False,
                    },

                },

            )

            verificar(

                'Modificacion sin elevacion excluida',

                len(
                    detectar(

                        regla_privilegios,

                        [cambio_normal]

                    )
                ) == 0

            )


            # ==================================
            # 7. HORARIOS
            # ==================================

            seccion('7. HORARIO INSTITUCIONAL')

            zona = ZoneInfo('America/La_Paz')

            regla_horario = crear_regla(

                'horario',

                Tipo.FUERA_HORARIO,

                configuracion={

                    'hora_inicio': '08:00',

                    'hora_fin': '18:00',

                    'dias_laborales': [
                        0, 1, 2, 3, 4
                    ],

                    'zona_horaria':
                        'America/La_Paz',

                    'feriados': [],

                },

            )

            fecha_laboral = datetime(

                2026, 12, 14, 10, 0,

                tzinfo=zona,

            )

            fecha_nocturna = datetime(

                2026, 12, 14, 23, 0,

                tzinfo=zona,

            )

            fecha_domingo = datetime(

                2026, 12, 13, 10, 0,

                tzinfo=zona,

            )

            login_laboral = crear_evento(

                Accion.LOGIN_EXITOSO,

                Resultado.EXITOSO,

                fecha=fecha_laboral,

            )

            login_nocturno = crear_evento(

                Accion.LOGIN_EXITOSO,

                Resultado.EXITOSO,

                fecha=fecha_nocturna,

            )

            login_domingo = crear_evento(

                Accion.LOGIN_EXITOSO,

                Resultado.EXITOSO,

                fecha=fecha_domingo,

            )

            verificar(

                'Horario laboral permitido',

                len(
                    detectar(

                        regla_horario,

                        [login_laboral]

                    )
                ) == 0

            )

            verificar(

                'Acceso nocturno detectado',

                len(
                    detectar(

                        regla_horario,

                        [login_nocturno]

                    )
                ) == 1

            )

            verificar(

                'Acceso en domingo detectado',

                len(
                    detectar(

                        regla_horario,

                        [login_domingo]

                    )
                ) == 1

            )


            # ==================================
            # 8. ERRORES DEL SISTEMA
            # ==================================

            seccion('8. ERRORES DEL SISTEMA')

            regla_error = crear_regla(

                'errores',

                Tipo.ERROR_SISTEMA,

                umbral=5,

                ventana=10,

            )

            errores = [

                crear_evento(

                    Accion.ERROR_SISTEMA,

                    Resultado.FALLIDO,

                    minutos=-5 + indice,

                    codigo_http=500,

                )

                for indice in range(5)

            ]

            verificar(

                'Cuatro errores bajo el umbral',

                len(
                    detectar(

                        regla_error,

                        errores[:4]

                    )
                ) == 0

            )

            verificar(

                'Cinco errores generan deteccion',

                len(
                    detectar(

                        regla_error,

                        errores

                    )
                ) == 1

            )


            # ==================================
            # 9. GESTION DE ALERTAS
            # ==================================

            seccion('9. ALERTAS Y EVIDENCIAS')

            estado, alerta_id = procesar_deteccion(
                deteccion_login
            )

            verificar(

                'Creacion de alerta',

                estado == RESULTADO_CREADA

            )

            alerta = AlertaSeguridad.objects.get(
                pk=alerta_id
            )

            verificar(

                'Estado inicial NUEVA',

                alerta.estado == EstadoAlerta.NUEVA

            )

            verificar(

                'Criticidad ALTA',

                alerta.criticidad == Criticidad.ALTA

            )

            verificar(

                'Cinco evidencias almacenadas',

                alerta.evidencias.count() == 5

            )

            verificar(

                'Contador de eventos correcto',

                alerta.cantidad_eventos == 5

            )

            verificar(

                'Actuacion inicial registrada',

                alerta.actuaciones.filter(

                    tipo=ActuacionAlerta.Tipo.DETECCION

                ).count() == 1

            )

            estado, duplicada_id = procesar_deteccion(
                deteccion_login
            )

            verificar(

                'Deteccion duplicada rechazada',

                estado == RESULTADO_DUPLICADA

            )

            verificar(

                'Se conserva la alerta original',

                duplicada_id == alerta_id

            )

            verificar(

                'No se duplican evidencias',

                alerta.evidencias.count() == 5

            )

            sexto = crear_evento(

                Accion.LOGIN_FALLIDO,

                Resultado.FALLIDO,

                minutos=-1,

            )

            deteccion_actualizada = detectar(

                regla_login,

                fallidos + [sexto]

            )[-1]

            estado, actualizada_id = procesar_deteccion(
                deteccion_actualizada
            )

            verificar(

                'Actualizacion de alerta existente',

                estado == RESULTADO_ACTUALIZADA

            )

            verificar(

                'Actualizacion conserva identificador',

                actualizada_id == alerta_id

            )

            alerta.refresh_from_db()

            verificar(

                'Seis evidencias unicas',

                alerta.evidencias.count() == 6

            )

            verificar(

                'Contador actualizado a seis',

                alerta.cantidad_eventos == 6

            )

            verificar(

                'Actuacion de actualizacion registrada',

                alerta.actuaciones.filter(

                    tipo=ActuacionAlerta.Tipo.ACTUALIZACION

                ).count() == 1

            )

            alerta.estado = EstadoAlerta.RESUELTA

            alerta.fecha_cierre = timezone.now()

            alerta.save(

                update_fields=[

                    'estado',

                    'fecha_cierre',

                    'fecha_actualizacion',

                ]

            )

            estado, _ = procesar_deteccion(
                deteccion_actualizada
            )

            verificar(

                'Alerta cerrada no se reprocesa',

                estado == RESULTADO_DUPLICADA

            )

            alerta.refresh_from_db()

            verificar(

                'Alerta permanece resuelta',

                alerta.estado == EstadoAlerta.RESUELTA

            )

            deteccion_masiva = detectar(

                regla_masiva,

                [exportacion_mayor]

            )[0]

            estado, masiva_id = procesar_deteccion(
                deteccion_masiva
            )

            alerta_masiva = (
                AlertaSeguridad.objects.get(
                    pk=masiva_id
                )
            )

            verificar(

                'Alerta masiva creada',

                estado == RESULTADO_CREADA

            )

            verificar(

                'Cantidad de registros conservada',

                alerta_masiva.cantidad_registros == 5000

            )


            # ==================================
            # 10. BLOQUEO POSTGRESQL
            # ==================================

            seccion('10. CONTROL DE CONCURRENCIA')

            bloqueo_principal = obtener_bloqueo()

            verificar(

                'Bloqueo PostgreSQL adquirido',

                bloqueo_principal

            )

            if bloqueo_principal:

                conexion_secundaria = connection.copy()

                try:

                    with conexion_secundaria.cursor() as cursor:

                        cursor.execute(

                            'SELECT pg_try_advisory_lock(%s)',

                            [CLAVE_BLOQUEO_POSTGRESQL],

                        )

                        segundo_bloqueo = cursor.fetchone()[0]

                    verificar(

                        'Segunda conexion no adquiere bloqueo',

                        segundo_bloqueo is False

                    )

                finally:

                    conexion_secundaria.close()

                    liberado = liberar_bloqueo()

                verificar(

                    'Bloqueo liberado correctamente',

                    liberado

                )


            # ==================================
            # 11. MOTOR CENTRAL
            # ==================================

            seccion('11. MOTOR CENTRAL')

            eventos_temporales = list(

                EventoAuditoria.objects.filter(

                    modulo=prefijo

                ).order_by(

                    'fecha_evento',

                    'pk',

                )

            )

            # Se limita la fuente de eventos a los
            # registros temporales de esta prueba.

            with patch(

                'monitoreo.motor.obtener_eventos',

                return_value=eventos_temporales,

            ):

                resultado_motor = ejecutar_motor(

                    desde=ahora - timedelta(days=3)

                )

            verificar(

                'Motor finaliza exitosamente',

                resultado_motor['estado'] == 'EXITOSO'

            )

            verificar(

                'Ocho reglas temporales activas',

                resultado_motor['reglas_activas'] == 8

            )

            verificar(

                'Ocho reglas procesadas',

                resultado_motor['reglas_procesadas'] == 8

            )

            verificar(

                'Motor sin errores',

                resultado_motor['errores'] == 0

            )

            verificar(

                'Motor identifica detecciones',

                resultado_motor['detecciones'] > 0

            )

            verificar(

                'Motor genera nuevas alertas',

                resultado_motor['alertas_creadas'] > 0

            )

            control = ControlMonitoreo.objects.get(

                codigo='motor-principal'

            )

            verificar(

                'Control finaliza sin ejecucion pendiente',

                control.en_ejecucion is False

            )

            verificar(

                'Control registra fecha de ejecucion',

                control.ultima_ejecucion is not None

            )


            # ==================================
            # 12. RECUPERACION ANTE ERRORES
            # ==================================

            seccion('12. RECUPERACION ANTE ERRORES')

            punto_anterior = (
                control.ultimo_procesamiento_exitoso
            )

            with patch(

                'monitoreo.motor.obtener_eventos',

                side_effect=RuntimeError(
                    'Error temporal simulado'
                ),

            ):

                resultado_error = ejecutar_motor()

            verificar(

                'Motor informa ejecucion fallida',

                resultado_error['estado'] == 'FALLIDO'

            )

            verificar(

                'Motor contabiliza el error',

                resultado_error['errores'] == 1

            )

            control.refresh_from_db()

            verificar(

                'Punto de procesamiento no avanza',

                control.ultimo_procesamiento_exitoso
                == punto_anterior

            )

            verificar(

                'Control no permanece bloqueado',

                control.en_ejecucion is False

            )

            verificar(

                'Error almacenado sin mensaje sensible',

                control.ultimo_error == 'RuntimeError'

            )

            bloqueo_recuperado = obtener_bloqueo()

            try:

                verificar(

                    'Bloqueo disponible despues del error',

                    bloqueo_recuperado

                )

            finally:

                if bloqueo_recuperado:

                    liberar_bloqueo()


        finally:

            # Revertir todas las modificaciones
            # realizadas durante las pruebas.

            transaction.set_rollback(True)


except Exception as error:

    verificar(

        'Ejecucion completa sin excepciones inesperadas',

        False

    )

    print()

    print(
        'Excepcion:',
        type(error).__name__,
        str(error)
    )


# ==========================================
# 13. VALIDAR REVERSIÓN
# ==========================================

seccion('13. LIMPIEZA DE DATOS TEMPORALES')

verificar(

    'Eventos temporales revertidos',

    not EventoAuditoria.objects.filter(

        modulo=prefijo

    ).exists()

)

verificar(

    'Reglas temporales revertidas',

    not ReglaDeteccion.objects.filter(

        codigo__startswith=prefijo

    ).exists()

)

verificar(

    'Alertas temporales revertidas',

    not AlertaSeguridad.objects.filter(

        regla__codigo__startswith=prefijo

    ).exists()

)

for modelo in MODELOS:

    verificar(

        f'Cantidad original conservada: {modelo.__name__}',

        modelo.objects.count()

        == conteos_iniciales[modelo.__name__]

    )


# ==========================================
# RESULTADO FINAL
# ==========================================

total = len(resultados)

exitosas = sum(

    1

    for _, correcto in resultados

    if correcto

)

fallidas = total - exitosas

porcentaje = (

    exitosas / total * 100

    if total else 0

)

seccion('RESULTADO FINAL DE LA PRUEBA INTEGRAL')

print(f'Total de pruebas: {total}')

print(f'Pruebas exitosas: {exitosas}')

print(f'Pruebas fallidas: {fallidas}')

print(f'Porcentaje de exito: {porcentaje:.2f}%')

if fallidas:

    print()
    print('PRUEBAS FALLIDAS:')

    for nombre, correcto in resultados:

        if not correcto:

            print(f' - {nombre}')

    raise SystemExit(1)

else:

    print()

    print(
        'MOTOR DE MONITOREO VALIDADO '
        'EN LOS ESCENARIOS EVALUADOS.'
    )

print('=' * 65)