
import json

from uuid import uuid4
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.db import transaction, DatabaseError
from django.test import RequestFactory

from auditoria.models import EventoAuditoria

from auditoria.servicios import (
    ErrorAuditoriaObligatoria,
    limpiar_detalles,
    limpiar_estado,
    obtener_estado,
    obtener_cambios,
    registrar_evento,
    registrar_evento_administrativo,
)


# ==========================================
# CONFIGURACION GENERAL
# ==========================================

Usuario = get_user_model()

IDENTIFICADOR = uuid4().hex[:12]

PASSWORD = uuid4().hex + '!Aa9'

IP_PRUEBA = '192.0.2.200'

superadas = 0

fallidas = []


# ==========================================
# FUNCIONES AUXILIARES
# ==========================================

def verificar(condicion, mensaje):

    global superadas

    if condicion:

        superadas += 1

        print(f'[OK] {mensaje}')

    else:

        fallidas.append(mensaje)

        print(f'[ERROR] {mensaje}')


def seccion(numero, titulo):

    print('\n' + '=' * 65)

    print(f'{numero}. {titulo}')

    print('=' * 65)


def crear_solicitud(usuario):

    request = RequestFactory().post(
        '/admin/usuarios/usuario/',
        REMOTE_ADDR=IP_PRUEBA,
        HTTP_USER_AGENT='Prueba Auditoria Institucional',
    )

    request.user = usuario

    return request


# ==========================================
# VALIDACIONES PREVIAS
# ==========================================

if not settings.DEBUG:

    raise RuntimeError(
        'Ejecutar solamente en el entorno local.'
    )


usuarios_originales = Usuario.objects.count()

eventos_originales = EventoAuditoria.objects.count()


print('\n' + '=' * 65)

print('PRUEBAS DEL SERVICIO DE AUDITORIA ADMINISTRATIVA')

print('=' * 65)


# ==========================================
# 1. CATALOGO DE EVENTOS
# ==========================================

seccion(1, 'CATALOGO DE EVENTOS')

verificar(
    len(EventoAuditoria.Accion.choices) == 27,
    'Existen 27 tipos de eventos.',
)

eventos_requeridos = [
    'CREACION_USUARIO',
    'MODIFICACION_USUARIO',
    'ACTIVACION_USUARIO',
    'DESACTIVACION_USUARIO',
    'ELIMINACION_USUARIO',
    'CAMBIO_ROL',
    'RESTABLECIMIENTO_PASSWORD',
    'ASIGNACION_PERMISO',
    'CAMBIO_PERMISOS',
    'REVOCACION_PERMISO',
    'ELIMINACION_PERMISO',
    'CREACION_DASHBOARD',
    'MODIFICACION_DASHBOARD',
    'ACTIVACION_DASHBOARD',
    'DESACTIVACION_DASHBOARD',
    'ELIMINACION_DASHBOARD',
]

for accion in eventos_requeridos:

    verificar(
        accion in EventoAuditoria.Accion.values,
        f'Evento disponible: {accion}.',
    )


# ==========================================
# 2. FILTRADO DE INFORMACION SENSIBLE
# ==========================================

seccion(2, 'FILTRADO DE INFORMACION SENSIBLE')

datos = {
    'usuario_id': 100,
    'motivo': 'PRUEBA_ADMINISTRATIVA',
    'password': 'SECRETO_PASSWORD',
    'token': 'SECRETO_TOKEN',
    'captcha': 'SECRETO_CAPTCHA',
    'secret_key': 'SECRETO_CLAVE',
    'estado_anterior': {
        'rol': 'OPERADOR',
        'password': 'SECRETO_HASH',
        'api_key': 'SECRETO_API',
    },
    'estado_nuevo': {
        'rol': 'ADMINISTRADOR',
        'is_active': True,
        'refresh_token': 'SECRETO_REFRESH',
    },
}

limpios = limpiar_detalles(datos)

serializado = json.dumps(limpios)

verificar(
    limpios['usuario_id'] == 100,
    'Identificador autorizado conservado.',
)

verificar(
    limpios['motivo'] == 'PRUEBA_ADMINISTRATIVA',
    'Motivo autorizado conservado.',
)

verificar(
    'SECRETO_' not in serializado,
    'Valores sensibles de prueba excluidos.',
)

verificar(
    limpios['estado_anterior'] == {
        'rol': 'OPERADOR'
    },
    'Estado anterior correctamente filtrado.',
)

verificar(
    limpios['estado_nuevo'] == {
        'rol': 'ADMINISTRADOR',
        'is_active': True,
    },
    'Estado nuevo correctamente filtrado.',
)

verificar(
    limpiar_detalles(None) == {},
    'Detalles nulos controlados.',
)

verificar(
    limpiar_detalles('texto') == {},
    'Detalles invalidos controlados.',
)


# ==========================================
# 3. GRUPOS Y PRIVILEGIOS
# ==========================================

seccion(3, 'GRUPOS Y PRIVILEGIOS')

estado = limpiar_estado({
    'groups': [5, 2, 5, 1],
    'user_permissions': [9, 3, 9],
    'is_staff': True,
    'is_superuser': False,
})

verificar(
    estado['groups'] == [1, 2, 5],
    'Grupos ordenados y sin duplicados.',
)

verificar(
    estado['user_permissions'] == [3, 9],
    'Permisos ordenados y sin duplicados.',
)

verificar(
    estado['is_staff'] is True,
    'Privilegio administrativo conservado.',
)

verificar(
    estado['is_superuser'] is False,
    'Estado superusuario conservado.',
)

verificar(
    'groups' not in limpiar_estado({
        'groups': ['grupo_invalido']
    }),
    'Grupos con valores invalidos rechazados.',
)

verificar(
    'user_permissions' not in limpiar_estado({
        'user_permissions': [-1, 0]
    }),
    'Identificadores invalidos rechazados.',
)

verificar(
    'groups' not in limpiar_estado({
        'groups': [True, False]
    }),
    'Booleanos rechazados como identificadores.',
)


# ==========================================
# 4. DETECCION DE CAMBIOS
# ==========================================

seccion(4, 'DETECCION DE CAMBIOS')

cambios = obtener_cambios(
    {
        'rol': 'OPERADOR',
        'is_active': True,
        'unidad': 'SISTEMAS',
    },
    {
        'rol': 'ADMINISTRADOR',
        'is_active': True,
        'unidad': 'SISTEMAS',
    },
)

verificar(
    cambios['estado_anterior'] == {
        'rol': 'OPERADOR'
    },
    'Rol anterior identificado.',
)

verificar(
    cambios['estado_nuevo'] == {
        'rol': 'ADMINISTRADOR'
    },
    'Rol nuevo identificado.',
)

verificar(
    'unidad' not in cambios['estado_nuevo'],
    'Campos sin cambios excluidos.',
)

cambios_permisos = obtener_cambios(
    {
        'puede_visualizar': True,
        'puede_exportar': False,
    },
    {
        'puede_visualizar': True,
        'puede_exportar': True,
    },
)

verificar(
    cambios_permisos['estado_anterior'] == {
        'puede_exportar': False
    },
    'Permiso anterior identificado.',
)

verificar(
    cambios_permisos['estado_nuevo'] == {
        'puede_exportar': True
    },
    'Permiso nuevo identificado.',
)

verificar(
    obtener_cambios(
        {'activo': True},
        {'activo': True},
    ) == {
        'estado_anterior': {},
        'estado_nuevo': {},
    },
    'Estados identicos no generan diferencias.',
)


# ==========================================
# 5. TRANSACCION OBLIGATORIA
# ==========================================

seccion(5, 'TRANSACCION OBLIGATORIA')

rechazado = False

try:

    registrar_evento_administrativo(
        request=crear_solicitud(AnonymousUser()),
        accion=EventoAuditoria.Accion.CAMBIO_ROL,
        modulo='usuarios',
        recurso='administracion',
        descripcion='Prueba sin transaccion.',
    )

except ErrorAuditoriaObligatoria:

    rechazado = True

verificar(
    rechazado,
    'Auditoria administrativa fuera de transaccion rechazada.',
)


# ==========================================
# TRANSACCION GENERAL DE PRUEBAS
# ==========================================

with transaction.atomic():

    try:

        administrador = Usuario.objects.create_user(
            username=f'prueba_admin_{IDENTIFICADOR}',
            password=PASSWORD,
            rol=Usuario.Rol.ADMINISTRADOR,
            is_staff=True,
            is_active=True,
            debe_cambiar_password=False,
        )

        afectado = Usuario.objects.create_user(
            username=f'prueba_operador_{IDENTIFICADOR}',
            password=PASSWORD,
            rol=Usuario.Rol.OPERADOR,
            is_active=True,
            debe_cambiar_password=False,
        )

        request = crear_solicitud(administrador)


        # ==================================
        # 6. AUDITORIA CONVENCIONAL
        # ==================================

        seccion(6, 'AUDITORIA CONVENCIONAL')

        evento = registrar_evento(
            accion=EventoAuditoria.Accion.ACCESO_DASHBOARD,
            request=request,
            modulo='dashboards',
            recurso='seguimiento-institucional',
            descripcion='Prueba convencional.',
            detalles={
                'gestion': 2026,
                'cantidad_registros': 10,
            },
            cantidad_registros=10,
            codigo_http=200,
        )

        verificar(
            evento is not None,
            'Auditoria convencional registrada.',
        )

        if evento is not None:

            verificar(
                evento.usuario_id == administrador.pk,
                'Responsable convencional identificado.',
            )

            verificar(
                evento.codigo_http == 200,
                'Codigo HTTP conservado.',
            )

            verificar(
                evento.cantidad_registros == 10,
                'Cantidad de registros conservada.',
            )

            verificar(
                evento.detalles.get('gestion') == 2026,
                'Compatibilidad con filtros existentes.',
            )


        # ==================================
        # 7. AUDITORIA ADMINISTRATIVA EXITOSA
        # ==================================

        seccion(7, 'AUDITORIA ADMINISTRATIVA EXITOSA')

        campos = [
            'id',
            'username',
            'rol',
            'is_active',
            'is_staff',
            'is_superuser',
            'debe_cambiar_password',
            'groups',
            'user_permissions',
            'password',
        ]

        with transaction.atomic():

            anterior = obtener_estado(
                afectado,
                campos,
            )

            verificar(
                'password' not in anterior,
                'Hash excluido de la captura del objeto.',
            )

            afectado.rol = Usuario.Rol.ADMINISTRADOR

            afectado.save(
                update_fields=['rol']
            )

            nuevo = obtener_estado(
                afectado,
                campos,
            )

            evento = registrar_evento_administrativo(
                request=request,
                accion=EventoAuditoria.Accion.CAMBIO_ROL,
                modulo='usuarios',
                recurso='administracion',
                descripcion='Cambio de rol de prueba.',
                detalles={
                    'usuario_id': afectado.pk,
                    'usuario_afectado': afectado.username,
                    'operacion': 'MODIFICACION',
                },
                estado_anterior=anterior,
                estado_nuevo=nuevo,
            )

        evento.refresh_from_db()

        afectado.refresh_from_db()

        verificar(
            afectado.rol == Usuario.Rol.ADMINISTRADOR,
            'Cambio administrativo conservado.',
        )

        verificar(
            evento.usuario_id == administrador.pk,
            'Administrador responsable identificado.',
        )

        verificar(
            evento.detalles['usuario_id'] == afectado.pk,
            'Usuario afectado identificado.',
        )

        verificar(
            evento.detalles['estado_anterior'] == {
                'rol': 'OPERADOR'
            },
            'Rol anterior almacenado correctamente.',
        )

        verificar(
            evento.detalles['estado_nuevo'] == {
                'rol': 'ADMINISTRADOR'
            },
            'Rol nuevo almacenado correctamente.',
        )

        verificar(
            evento.resultado
            == EventoAuditoria.Resultado.EXITOSO,
            'Resultado exitoso almacenado.',
        )

        verificar(
            evento.direccion_ip == IP_PRUEBA,
            'Direccion IP registrada.',
        )

        verificar(
            evento.metodo_http == 'POST',
            'Metodo HTTP registrado.',
        )

        verificar(
            evento.ruta == '/admin/usuarios/usuario/',
            'Ruta administrativa registrada.',
        )

        verificar(
            PASSWORD not in json.dumps(evento.detalles),
            'Password de prueba no almacenado.',
        )

        verificar(
            afectado.password not in json.dumps(evento.detalles),
            'Hash de password no almacenado.',
        )


        # ==================================
        # 8. RESPONSABLE OBLIGATORIO
        # ==================================

        seccion(8, 'RESPONSABLE OBLIGATORIO')

        cantidad_antes = EventoAuditoria.objects.count()

        rechazado = False

        try:

            with transaction.atomic():

                registrar_evento_administrativo(
                    request=crear_solicitud(
                        AnonymousUser()
                    ),
                    accion=EventoAuditoria.Accion.CAMBIO_ROL,
                    modulo='usuarios',
                    recurso='administracion',
                    descripcion='Prueba sin responsable.',
                )

        except ErrorAuditoriaObligatoria:

            rechazado = True

        verificar(
            rechazado,
            'Operacion sin responsable rechazada.',
        )

        verificar(
            EventoAuditoria.objects.count() == cantidad_antes,
            'No se almaceno evento administrativo invalido.',
        )


        # ==================================
        # 9. ACCION INVALIDA
        # ==================================

        seccion(9, 'ACCION INVALIDA')

        evento_invalido = registrar_evento(
            accion='EVENTO_INEXISTENTE',
            request=request,
        )

        verificar(
            evento_invalido is None,
            'Accion convencional invalida controlada.',
        )

        rechazado = False

        try:

            with transaction.atomic():

                registrar_evento_administrativo(
                    request=request,
                    accion='EVENTO_INEXISTENTE',
                    modulo='usuarios',
                    recurso='administracion',
                    descripcion='Prueba de accion invalida.',
                )

        except ErrorAuditoriaObligatoria:

            rechazado = True

        verificar(
            rechazado,
            'Accion administrativa invalida rechazada.',
        )


        # ==================================
        # 10. POLITICA FAIL-OPEN
        # ==================================

        seccion(10, 'POLITICA FAIL-OPEN')

        cantidad_antes = EventoAuditoria.objects.count()

        with patch(
            'auditoria.servicios.EventoAuditoria.objects.create',
            side_effect=DatabaseError(
                'Fallo simulado de auditoria'
            ),
        ):

            resultado = registrar_evento(
                accion=EventoAuditoria.Accion.ACCESO_DASHBOARD,
                request=request,
                modulo='dashboards',
                recurso='seguimiento-institucional',
            )

        verificar(
            resultado is None,
            'Fallo convencional controlado sin excepcion.',
        )

        verificar(
            EventoAuditoria.objects.count() == cantidad_antes,
            'No se creo evento durante el fallo simulado.',
        )

        verificar(
            Usuario.objects.filter(
                pk=administrador.pk
            ).exists(),
            'Conexion y transaccion siguen disponibles.',
        )


        # ==================================
        # 11. POLITICA FAIL-CLOSED
        # ==================================

        seccion(11, 'POLITICA FAIL-CLOSED')

        afectado.refresh_from_db()

        rol_original = afectado.rol

        cantidad_antes = EventoAuditoria.objects.count()

        revertido = False

        try:

            with transaction.atomic():

                anterior = obtener_estado(
                    afectado,
                    ['rol'],
                )

                afectado.rol = Usuario.Rol.OPERADOR

                afectado.save(
                    update_fields=['rol']
                )

                verificar(
                    Usuario.objects.get(
                        pk=afectado.pk
                    ).rol == Usuario.Rol.OPERADOR,
                    'Cambio temporal ejecutado.',
                )

                with patch(
                    'auditoria.servicios.EventoAuditoria.objects.create',
                    side_effect=DatabaseError(
                        'Fallo simulado obligatorio'
                    ),
                ):

                    registrar_evento_administrativo(
                        request=request,
                        accion=EventoAuditoria.Accion.CAMBIO_ROL,
                        modulo='usuarios',
                        recurso='administracion',
                        descripcion='Prueba de rollback.',
                        detalles={
                            'usuario_id': afectado.pk,
                        },
                        estado_anterior=anterior,
                        estado_nuevo=obtener_estado(
                            afectado,
                            ['rol'],
                        ),
                    )

        except ErrorAuditoriaObligatoria:

            revertido = True

        afectado.refresh_from_db()

        verificar(
            revertido,
            'Excepcion obligatoria propagada.',
        )

        verificar(
            afectado.rol == rol_original,
            'Rol original restaurado mediante rollback.',
        )

        verificar(
            EventoAuditoria.objects.count() == cantidad_antes,
            'No quedaron eventos parciales.',
        )


        # ==================================
        # 12. REVERSIÓN DE OPERACIONES MULTIPLES
        # ==================================

        seccion(12, 'REVERSIÓN DE OPERACIONES MULTIPLES')

        cantidad_antes = EventoAuditoria.objects.count()

        estado_original = afectado.is_active

        revertido = False

        try:

            with transaction.atomic():

                afectado.is_active = False

                afectado.save(
                    update_fields=['is_active']
                )

                registrar_evento_administrativo(
                    request=request,
                    accion=EventoAuditoria.Accion.DESACTIVACION_USUARIO,
                    modulo='usuarios',
                    recurso='administracion',
                    descripcion='Primera operacion temporal.',
                    detalles={
                        'usuario_id': afectado.pk,
                    },
                    estado_anterior={
                        'is_active': estado_original,
                    },
                    estado_nuevo={
                        'is_active': False,
                    },
                )

                with patch(
                    'auditoria.servicios.EventoAuditoria.objects.create',
                    side_effect=DatabaseError(
                        'Segundo registro fallido'
                    ),
                ):

                    registrar_evento_administrativo(
                        request=request,
                        accion=EventoAuditoria.Accion.MODIFICACION_USUARIO,
                        modulo='usuarios',
                        recurso='administracion',
                        descripcion='Segunda operacion temporal.',
                    )

        except ErrorAuditoriaObligatoria:

            revertido = True

        afectado.refresh_from_db()

        verificar(
            revertido,
            'Fallo de segunda auditoria detectado.',
        )

        verificar(
            afectado.is_active == estado_original,
            'Estado del usuario restaurado.',
        )

        verificar(
            EventoAuditoria.objects.count() == cantidad_antes,
            'Primera auditoria tambien revertida.',
        )


        # ==================================
        # 13. RECUPERACION DEL SERVICIO
        # ==================================

        seccion(13, 'RECUPERACION DEL SERVICIO')

        evento = registrar_evento_administrativo(
            request=request,
            accion=EventoAuditoria.Accion.MODIFICACION_USUARIO,
            modulo='usuarios',
            recurso='administracion',
            descripcion='Prueba posterior al fallo.',
            detalles={
                'usuario_id': afectado.pk,
                'motivo': 'RECUPERACION_SERVICIO',
            },
        )

        verificar(
            evento is not None,
            'Servicio operativo despues de los fallos.',
        )

        verificar(
            EventoAuditoria.objects.filter(
                pk=evento.pk
            ).exists(),
            'Nuevo evento almacenado correctamente.',
        )


    finally:

        # Revertir todos los registros temporales.

        transaction.set_rollback(True)


# ==========================================
# 14. CONSERVACION DE REGISTROS
# ==========================================

seccion(14, 'CONSERVACION DE REGISTROS')

verificar(
    Usuario.objects.count() == usuarios_originales,
    'Cantidad original de usuarios conservada.',
)

verificar(
    EventoAuditoria.objects.count() == eventos_originales,
    'Cantidad original de eventos conservada.',
)

verificar(
    not Usuario.objects.filter(
        username=f'prueba_admin_{IDENTIFICADOR}'
    ).exists(),
    'Administrador temporal revertido.',
)

verificar(
    not Usuario.objects.filter(
        username=f'prueba_operador_{IDENTIFICADOR}'
    ).exists(),
    'Operador temporal revertido.',
)


# ==========================================
# RESULTADO FINAL
# ==========================================

print('\n' + '=' * 65)

print('RESULTADO FINAL DE AUDITORIA ADMINISTRATIVA')

print('=' * 65)

print(f'PRUEBAS SUPERADAS: {superadas}')

print(f'PRUEBAS FALLIDAS: {len(fallidas)}')

print(f'TOTAL DE PRUEBAS: {superadas + len(fallidas)}')

print(f'USUARIOS ORIGINALES: {usuarios_originales}')

print(f'EVENTOS ORIGINALES: {eventos_originales}')

if fallidas:

    print('\nRESULTADO: REQUIERE REVISION')

    for numero, mensaje in enumerate(fallidas, 1):

        print(f'{numero}. {mensaje}')

    raise SystemExit(1)

else:

    print('\nRESULTADO: SATISFACTORIO')

    print('Registros temporales revertidos.')

print('=' * 65)
