from copy import deepcopy
from unittest.mock import patch

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import (
    PermissionDenied,
    ValidationError,
)
from django.db import transaction
from django.test import RequestFactory

from auditoria.models import EventoAuditoria
from auditoria.consultas import calcular_indicadores
from auditoria.servicios import ErrorAuditoriaObligatoria

from monitoreo.models import ReglaDeteccion
from monitoreo.admin import ReglaDeteccionAdmin
from monitoreo.forms import ReglaDeteccionAdminForm
from monitoreo.validadores import validar_regla


Usuario = get_user_model()

resultados = []


def verificar(nombre, condicion):

    correcto = bool(condicion)

    resultados.append(correcto)

    estado = 'OK' if correcto else 'ERROR'

    print(f'[{estado}] {nombre}')


def rechaza(funcion, excepcion):

    try:
        funcion()
    except excepcion:
        return True

    return False


def probar_campo(regla, campo, valor):

    copia = deepcopy(regla)

    setattr(copia, campo, valor)

    return rechaza(
        lambda: validar_regla(copia),
        ValidationError,
    )


def ejecutar_pruebas():

    administrador = Usuario.objects.filter(
        is_superuser=True,
        is_staff=True,
        is_active=True,
        debe_cambiar_password=False,
    ).first()

    if administrador is None:

        raise RuntimeError(
            'No existe un superusuario autorizado.'
        )

    reglas = ReglaDeteccion.objects.all()

    verificar(
        'Existencia de nueve reglas',
        reglas.count() == 9,
    )

    verificar(
        'Todas las reglas desactivadas',
        not reglas.filter(activa=True).exists(),
    )

    verificar(
        'Notificaciones desactivadas',
        not reglas.filter(notificar=True).exists(),
    )

    for regla in reglas:

        try:

            validar_regla(regla)

            verificar(
                f'Configuracion valida: {regla.codigo}',
                True,
            )

        except ValidationError:

            verificar(
                f'Configuracion valida: {regla.codigo}',
                False,
            )

    regla = reglas.get(codigo='login-fallido')

    regla_original = deepcopy(regla)

    factory = RequestFactory()

    solicitud = factory.post(
        '/admin/monitoreo/regladeteccion/',
        REMOTE_ADDR='192.0.2.195',
    )

    solicitud.user = administrador

    administrador_reglas = ReglaDeteccionAdmin(
        ReglaDeteccion,
        admin.site,
    )

    print('\n=== PERMISOS ADMINISTRATIVOS ===')

    verificar(
        'Superusuario puede consultar',
        administrador_reglas.has_view_permission(
            solicitud
        ),
    )

    verificar(
        'Superusuario puede modificar',
        administrador_reglas.has_change_permission(
            solicitud
        ),
    )

    verificar(
        'Creacion administrativa prohibida',
        not administrador_reglas.has_add_permission(
            solicitud
        ),
    )

    verificar(
        'Eliminacion administrativa prohibida',
        not administrador_reglas.has_delete_permission(
            solicitud
        ),
    )

    operador = Usuario(
        username='operador_temporal',
        is_active=True,
        is_staff=False,
        is_superuser=False,
        debe_cambiar_password=False,
    )

    solicitud.user = operador

    verificar(
        'Operador sin permiso de consulta',
        not administrador_reglas.has_view_permission(
            solicitud
        ),
    )

    verificar(
        'Operador sin permiso de modificacion',
        not administrador_reglas.has_change_permission(
            solicitud
        ),
    )

    solicitud.user = deepcopy(administrador)

    solicitud.user.debe_cambiar_password = True

    verificar(
        'Cambio obligatorio de password bloquea acceso',
        not administrador_reglas.has_view_permission(
            solicitud
        ),
    )

    solicitud.user = administrador

    print('\n=== VALIDACION DE PARAMETROS ===')

    casos = [

        ('umbral', 0),

        ('umbral', -1),

        ('umbral', 10001),

        ('umbral', True),

        ('ventana_minutos', 0),

        ('ventana_minutos', 1441),

        ('intervalo_repeticion_minutos', 0),

        ('intervalo_repeticion_minutos', 1441),

        ('criticidad', 'INVALIDA'),

        ('configuracion', []),

        ('configuracion', 'INVALIDA'),

        ('configuracion', {'password': 'PRUEBA'}),

        ('configuracion', {'agrupar_por': ['id']}),

        ('notificar', True),

    ]

    for campo, valor in casos:

        verificar(
            f'Rechazo de {campo}: {valor}',
            probar_campo(regla, campo, valor),
        )

    for criticidad in (
        'CRITICA',
        'ALTA',
        'MEDIA',
        'BAJA',
    ):

        copia = deepcopy(regla)

        copia.criticidad = criticidad

        try:

            validar_regla(copia)

            verificar(
                f'Criticidad permitida: {criticidad}',
                True,
            )

        except ValidationError:

            verificar(
                f'Criticidad permitida: {criticidad}',
                False,
            )

    for codigo in (
        'fallo-auditoria',
        'fuera-horario',
    ):

        restringida = reglas.get(codigo=codigo)

        verificar(
            f'Activacion restringida: {codigo}',
            probar_campo(
                restringida,
                'activa',
                True,
            ),
        )

    print('\n=== FORMULARIO ADMINISTRATIVO ===')

    datos = {

        'nombre': regla.nombre,

        'descripcion': regla.descripcion,

        'criticidad': regla.criticidad,

        'umbral': regla.umbral,

        'ventana_minutos': regla.ventana_minutos,

        'intervalo_repeticion_minutos':
            regla.intervalo_repeticion_minutos,

        'configuracion': regla.configuracion,

        'activa': False,

        'notificar': False,

    }

    formulario = ReglaDeteccionAdminForm(
        data=datos,
        instance=deepcopy(regla),
    )

    verificar(
        'Formulario con configuracion valida',
        formulario.is_valid(),
    )

    formulario_invalido = ReglaDeteccionAdminForm(
        data={**datos, 'umbral': 0},
        instance=deepcopy(regla),
    )

    verificar(
        'Formulario rechaza umbral invalido',
        not formulario_invalido.is_valid(),
    )

    print('\n=== PROTECCION DE IDENTIFICADORES ===')

    copia = deepcopy(regla)

    copia.codigo = 'codigo-no-autorizado'

    verificar(
        'Codigo de regla protegido',
        rechaza(
            lambda: administrador_reglas.save_model(
                solicitud, copia, None, True
            ),
            PermissionDenied,
        ),
    )

    copia = deepcopy(regla)

    copia.tipo = ReglaDeteccion.Tipo.FUERZA_BRUTA

    verificar(
        'Tipo de regla protegido',
        rechaza(
            lambda: administrador_reglas.save_model(
                solicitud, copia, None, True
            ),
            PermissionDenied,
        ),
    )

    verificar(
        'Eliminacion directa desde Admin prohibida',
        rechaza(
            lambda: administrador_reglas.delete_model(
                solicitud, regla
            ),
            PermissionDenied,
        ),
    )

    print('\n=== AUDITORIA ADMINISTRATIVA ===')

    ultimo_id = (
        EventoAuditoria.objects
        .order_by('-id')
        .values_list('id', flat=True)
        .first()
        or 0
    )

    eventos = EventoAuditoria.objects.filter(
        id__gt=ultimo_id,
        modulo='monitoreo',
        direccion_ip='192.0.2.195',
        usuario=administrador,
        recurso=f'regla:{regla.codigo}',
    )

    umbral_original = regla.umbral

    regla.umbral = (
        umbral_original + 1
        if umbral_original < 10000
        else umbral_original - 1
    )

    nuevo_umbral = regla.umbral

    administrador_reglas.save_model(
        solicitud,
        regla,
        None,
        True,
    )

    regla.refresh_from_db()

    verificar(
        'Modificacion de umbral guardada',
        regla.umbral == nuevo_umbral,
    )

    evento = eventos.filter(
        accion='MODIFICACION_REGLA'
    ).first()

    verificar(
        'Evento de modificacion registrado',
        evento is not None,
    )

    if evento:

        verificar(
            'Auditoria identifica al administrador',
            evento.usuario_id == administrador.pk,
        )

        verificar(
            'Auditoria conserva umbral anterior',
            evento.detalles.get(
                'estado_anterior', {}
            ).get('umbral') == umbral_original,
        )

        verificar(
            'Auditoria conserva umbral nuevo',
            evento.detalles.get(
                'estado_nuevo', {}
            ).get('umbral') == nuevo_umbral,
        )

        verificar(
            'Auditoria identifica la regla',
            evento.detalles.get(
                'codigo_regla'
            ) == regla.codigo,
        )

    cantidad = eventos.count()

    administrador_reglas.save_model(
        solicitud,
        regla,
        None,
        True,
    )

    verificar(
        'Guardado sin cambios no genera auditoria',
        eventos.count() == cantidad,
    )

    regla.activa = True

    administrador_reglas.save_model(
        solicitud,
        regla,
        None,
        True,
    )

    verificar(
        'Activacion registrada',
        eventos.filter(
            accion='ACTIVACION_REGLA'
        ).exists(),
    )

    regla.activa = False

    administrador_reglas.save_model(
        solicitud,
        regla,
        None,
        True,
    )

    verificar(
        'Desactivacion registrada',
        eventos.filter(
            accion='DESACTIVACION_REGLA'
        ).exists(),
    )

    print('\n=== REVERSIÓN TRANSACCIONAL ===')

    cantidad = eventos.count()

    umbral_guardado = regla.umbral

    regla.umbral = (
        umbral_guardado + 1
        if umbral_guardado < 10000
        else umbral_guardado - 1
    )

    with patch(
        'monitoreo.admin.registrar_evento_administrativo',
        side_effect=ErrorAuditoriaObligatoria(
            'Fallo simulado'
        ),
    ):

        verificar(
            'Fallo de auditoria impide modificacion',
            rechaza(
                lambda: administrador_reglas.save_model(
                    solicitud,
                    regla,
                    None,
                    True,
                ),
                ErrorAuditoriaObligatoria,
            ),
        )

    regla.refresh_from_db()

    verificar(
        'Umbral restaurado tras fallo de auditoria',
        regla.umbral == umbral_guardado,
    )

    verificar(
        'No existen eventos adicionales tras el fallo',
        eventos.count() == cantidad,
    )

    print('\n=== INDICADORES DE AUDITORIA ===')

    indicadores = calcular_indicadores(eventos)

    verificar(
        'Operaciones de monitoreo contabilizadas',
        indicadores['operaciones_monitoreo'] == 3,
    )

    verificar(
        'Operaciones de reglas contabilizadas',
        indicadores['operaciones_reglas'] == 3,
    )

    verificar(
        'Operaciones administrativas contabilizadas',
        indicadores['operaciones_administrativas'] == 3,
    )

    verificar(
        'Sin operaciones de gestion de alertas',
        indicadores['operaciones_alertas'] == 0,
    )

    return regla_original, ultimo_id, administrador.pk


print('=' * 65)
print('PRUEBA INTEGRAL DE ADMINISTRACION DE REGLAS')
print('=' * 65)

with transaction.atomic():

    original, ultimo_id, administrador_id = ejecutar_pruebas()

    transaction.set_rollback(True)


restaurada = ReglaDeteccion.objects.get(
    pk=original.pk
)

print('\n=== CONSERVACION DE DATOS ORIGINALES ===')

verificar(
    'Configuracion original conservada',
    restaurada.umbral == original.umbral
    and restaurada.activa == original.activa
    and restaurada.notificar == original.notificar
    and restaurada.configuracion == original.configuracion,
)

verificar(
    'Eventos temporales revertidos',
    not EventoAuditoria.objects.filter(
        id__gt=ultimo_id,
        modulo='monitoreo',
        direccion_ip='192.0.2.195',
        usuario_id=administrador_id,
        recurso=f'regla:{original.codigo}',
    ).exists(),
)

total = len(resultados)

exitosas = sum(resultados)

fallidas = total - exitosas

porcentaje = exitosas * 100 / total if total else 0

print('\n' + '=' * 65)
print('RESULTADO FINAL DE LA PRUEBA INTEGRAL')
print('=' * 65)

print(f'Total de pruebas: {total}')
print(f'Pruebas exitosas: {exitosas}')
print(f'Pruebas fallidas: {fallidas}')
print(f'Porcentaje de exito: {porcentaje:.2f}%')

if fallidas == 0:

    print('\nADMINISTRACION DE REGLAS VALIDADA.')

else:

    print('\nEXISTEN PRUEBAS PENDIENTES DE CORRECCION.')

print('=' * 65)

if fallidas:
    raise SystemExit(1)