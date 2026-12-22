
import json

from uuid import uuid4
from unittest.mock import patch

from django.conf import settings
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import PermissionDenied
from django.db import transaction, DatabaseError
from django.test import RequestFactory

from auditoria.models import EventoAuditoria

from auditoria.servicios import (
    ErrorAuditoriaObligatoria,
)


# ==========================================
# CONFIGURACION GENERAL
# ==========================================

Usuario = get_user_model()

IDENTIFICADOR = uuid4().hex[:12]

PASSWORD = uuid4().hex + '!Aa9'

PASSWORD_NUEVO = uuid4().hex + '!Bb8'

IP_PRUEBA = '192.0.2.210'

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
        HTTP_USER_AGENT='Prueba Administrativa BI',
    )

    request.user = usuario

    return request


def obtener_eventos(usuario, accion=None):

    eventos = EventoAuditoria.objects.filter(
        modulo='usuarios',
        detalles__usuario_id=usuario.pk,
    )

    if accion is not None:

        eventos = eventos.filter(
            accion=accion
        )

    return eventos


def ultimo_evento(usuario, accion):

    return obtener_eventos(
        usuario,
        accion,
    ).order_by('-pk').first()


# ==========================================
# FORMULARIO AUXILIAR
# ==========================================

class FormularioPrueba:

    def __init__(
        self,
        instancia,
        grupos=None,
        permisos=None,
    ):

        self.instance = instancia

        self.grupos = grupos

        self.permisos = permisos

    def save_m2m(self):

        if self.grupos is not None:

            self.instance.groups.set(
                self.grupos
            )

        if self.permisos is not None:

            self.instance.user_permissions.set(
                self.permisos
            )


# ==========================================
# SIMULAR GUARDADO ADMINISTRATIVO
# ==========================================

def guardar_usuario(
    administrador,
    usuario,
    change=True,
    grupos=None,
    permisos=None,
):

    request = crear_solicitud(
        administrador
    )

    formulario = FormularioPrueba(
        usuario,
        grupos=grupos,
        permisos=permisos,
    )

    with transaction.atomic():

        administrador_modelo.save_model(
            request,
            usuario,
            formulario,
            change,
        )

        administrador_modelo.save_related(
            request,
            formulario,
            [],
            change,
        )

    usuario.refresh_from_db()

    return usuario


# ==========================================
# VALIDACIONES PREVIAS
# ==========================================

if not settings.DEBUG:

    raise RuntimeError(
        'Ejecutar solamente en el entorno local.'
    )


# Cargar las rutas y el administrador.

from django.urls import get_resolver

get_resolver().url_patterns


administrador_modelo = admin.site._registry.get(
    Usuario
)

if administrador_modelo is None:

    raise RuntimeError(
        'El modelo Usuario no esta registrado.'
    )


MODELOS_CONTROLADOS = [
    Usuario,
    EventoAuditoria,
    Group,
    Permission,
]

cantidades_originales = {
    modelo._meta.label: modelo.objects.count()
    for modelo in MODELOS_CONTROLADOS
}


print('\n' + '=' * 65)

print('PRUEBAS DE AUDITORIA ADMINISTRATIVA DE USUARIOS')

print('PLATAFORMA BI INSTITUCIONAL')

print('=' * 65)


# ==========================================
# TRANSACCION GENERAL DE PRUEBAS
# ==========================================

with transaction.atomic():

    try:

        # ==================================
        # USUARIOS TEMPORALES
        # ==================================

        administrador = Usuario.objects.create_superuser(
            username=f'prueba_super_{IDENTIFICADOR}',
            email='',
            password=PASSWORD,
            rol=Usuario.Rol.ADMINISTRADOR,
            debe_cambiar_password=False,
        )

        administrador_delegado = (
            Usuario.objects.create_user(
                username=f'prueba_delegado_{IDENTIFICADOR}',
                password=PASSWORD,
                rol=Usuario.Rol.ADMINISTRADOR,
                is_staff=True,
                is_superuser=False,
                is_active=True,
                debe_cambiar_password=False,
            )
        )

        request_admin = crear_solicitud(
            administrador
        )

        request_delegado = crear_solicitud(
            administrador_delegado
        )


        # ==================================
        # 1. AUTORIZACION ADMINISTRATIVA
        # ==================================

        seccion(1, 'AUTORIZACION ADMINISTRATIVA')

        verificar(
            administrador_modelo.has_add_permission(
                request_admin
            ),
            'Superusuario autorizado para crear usuarios.',
        )

        verificar(
            administrador_modelo.has_change_permission(
                request_admin
            ),
            'Superusuario autorizado para modificar usuarios.',
        )

        verificar(
            not administrador_modelo.has_add_permission(
                request_delegado
            ),
            'Administrador delegado no puede crear usuarios.',
        )

        verificar(
            not administrador_modelo.has_change_permission(
                request_delegado
            ),
            'Administrador delegado no puede modificar usuarios.',
        )

        verificar(
            not administrador_modelo.has_delete_permission(
                request_admin
            ),
            'Eliminacion fisica deshabilitada.',
        )


        # ==================================
        # 2. CREACION DE USUARIO
        # ==================================

        seccion(2, 'CREACION DE USUARIO')

        afectado = Usuario(
            username=f'prueba_usuario_{IDENTIFICADOR}',
            first_name='Usuario',
            last_name='Temporal',
            rol=Usuario.Rol.OPERADOR,
            cargo='Analista',
            unidad='Unidad de Prueba',
            is_active=True,
            debe_cambiar_password=False,
        )

        afectado.set_password(
            PASSWORD
        )

        guardar_usuario(
            administrador,
            afectado,
            change=False,
        )

        verificar(
            afectado.pk is not None,
            'Usuario temporal creado.',
        )

        verificar(
            afectado.debe_cambiar_password,
            'Cambio obligatorio de password activado.',
        )

        evento = ultimo_evento(
            afectado,
            EventoAuditoria.Accion.CREACION_USUARIO,
        )

        verificar(
            evento is not None,
            'Evento CREACION_USUARIO registrado.',
        )

        if evento is not None:

            verificar(
                evento.usuario_id == administrador.pk,
                'Administrador responsable identificado.',
            )

            verificar(
                evento.detalles['usuario_id'] == afectado.pk,
                'Usuario afectado identificado.',
            )

            verificar(
                evento.detalles['estado_nuevo']['rol']
                == Usuario.Rol.OPERADOR,
                'Rol inicial almacenado.',
            )

            verificar(
                evento.detalles['estado_nuevo'][
                    'debe_cambiar_password'
                ] is True,
                'Politica de password registrada.',
            )

            verificar(
                evento.direccion_ip == IP_PRUEBA,
                'Direccion IP registrada.',
            )


        # ==================================
        # 3. MODIFICACION DE DATOS
        # ==================================

        seccion(3, 'MODIFICACION DE DATOS')

        afectado.cargo = 'Profesional de Prueba'

        afectado.unidad = 'Unidad de Sistemas'

        guardar_usuario(
            administrador,
            afectado,
        )

        evento = ultimo_evento(
            afectado,
            EventoAuditoria.Accion.MODIFICACION_USUARIO,
        )

        verificar(
            evento is not None,
            'Evento MODIFICACION_USUARIO registrado.',
        )

        if evento is not None:

            verificar(
                evento.detalles['estado_anterior']['cargo']
                == 'Analista',
                'Cargo anterior registrado.',
            )

            verificar(
                evento.detalles['estado_nuevo']['cargo']
                == 'Profesional de Prueba',
                'Cargo nuevo registrado.',
            )

            verificar(
                evento.detalles['estado_anterior']['unidad']
                == 'Unidad de Prueba',
                'Unidad anterior registrada.',
            )

            verificar(
                evento.detalles['estado_nuevo']['unidad']
                == 'Unidad de Sistemas',
                'Unidad nueva registrada.',
            )


        # ==================================
        # 4. DESACTIVACION
        # ==================================

        seccion(4, 'DESACTIVACION DE USUARIO')

        afectado.is_active = False

        guardar_usuario(
            administrador,
            afectado,
        )

        verificar(
            not afectado.is_active,
            'Usuario desactivado.',
        )

        evento = ultimo_evento(
            afectado,
            EventoAuditoria.Accion.DESACTIVACION_USUARIO,
        )

        verificar(
            evento is not None,
            'Evento DESACTIVACION_USUARIO registrado.',
        )

        if evento is not None:

            verificar(
                evento.detalles['estado_anterior']
                == {'is_active': True},
                'Estado activo anterior registrado.',
            )

            verificar(
                evento.detalles['estado_nuevo']
                == {'is_active': False},
                'Estado inactivo nuevo registrado.',
            )


        # ==================================
        # 5. ACTIVACION
        # ==================================

        seccion(5, 'ACTIVACION DE USUARIO')

        afectado.is_active = True

        guardar_usuario(
            administrador,
            afectado,
        )

        verificar(
            afectado.is_active,
            'Usuario activado.',
        )

        evento = ultimo_evento(
            afectado,
            EventoAuditoria.Accion.ACTIVACION_USUARIO,
        )

        verificar(
            evento is not None,
            'Evento ACTIVACION_USUARIO registrado.',
        )

        if evento is not None:

            verificar(
                evento.detalles['estado_anterior']
                == {'is_active': False},
                'Estado inactivo anterior registrado.',
            )

            verificar(
                evento.detalles['estado_nuevo']
                == {'is_active': True},
                'Estado activo nuevo registrado.',
            )


        # ==================================
        # 6. CAMBIO DE ROL
        # ==================================

        seccion(6, 'CAMBIO DE ROL')

        afectado.rol = Usuario.Rol.ADMINISTRADOR

        guardar_usuario(
            administrador,
            afectado,
        )

        verificar(
            afectado.rol == Usuario.Rol.ADMINISTRADOR,
            'Nuevo rol almacenado.',
        )

        evento = ultimo_evento(
            afectado,
            EventoAuditoria.Accion.CAMBIO_ROL,
        )

        verificar(
            evento is not None,
            'Evento CAMBIO_ROL registrado.',
        )

        if evento is not None:

            verificar(
                evento.detalles['estado_anterior']
                == {'rol': 'OPERADOR'},
                'Rol anterior correcto.',
            )

            verificar(
                evento.detalles['estado_nuevo']
                == {'rol': 'ADMINISTRADOR'},
                'Rol nuevo correcto.',
            )


        # ==================================
        # 7. CAMBIO DE PRIVILEGIOS
        # ==================================

        seccion(7, 'CAMBIO DE PRIVILEGIOS')

        afectado.is_staff = True

        guardar_usuario(
            administrador,
            afectado,
        )

        evento = ultimo_evento(
            afectado,
            EventoAuditoria.Accion.CAMBIO_PERMISOS,
        )

        verificar(
            evento is not None,
            'Evento CAMBIO_PERMISOS registrado.',
        )

        if evento is not None:

            verificar(
                evento.detalles['estado_anterior'][
                    'is_staff'
                ] is False,
                'Privilegio anterior registrado.',
            )

            verificar(
                evento.detalles['estado_nuevo'][
                    'is_staff'
                ] is True,
                'Privilegio nuevo registrado.',
            )


        # ==================================
        # 8. GRUPOS Y PERMISOS DJANGO
        # ==================================

        seccion(8, 'GRUPOS Y PERMISOS DJANGO')

        grupo = Group.objects.create(
            name=f'prueba_grupo_{IDENTIFICADOR}'
        )

        permiso = Permission.objects.filter(
            codename='view_usuario',
            content_type__app_label='usuarios',
        ).first()

        if permiso is None:

            raise RuntimeError(
                'No se encontro el permiso view_usuario.'
            )

        guardar_usuario(
            administrador,
            afectado,
            grupos=[grupo.pk],
            permisos=[permiso.pk],
        )

        evento = ultimo_evento(
            afectado,
            EventoAuditoria.Accion.CAMBIO_PERMISOS,
        )

        verificar(
            afectado.groups.filter(
                pk=grupo.pk
            ).exists(),
            'Grupo asignado correctamente.',
        )

        verificar(
            afectado.user_permissions.filter(
                pk=permiso.pk
            ).exists(),
            'Permiso individual asignado.',
        )

        verificar(
            evento.detalles['estado_anterior']['groups']
            == [],
            'Grupos anteriores registrados.',
        )

        verificar(
            evento.detalles['estado_nuevo']['groups']
            == [grupo.pk],
            'Nuevo grupo registrado.',
        )

        verificar(
            evento.detalles['estado_nuevo'][
                'user_permissions'
            ] == [permiso.pk],
            'Nuevo permiso individual registrado.',
        )


        # ==================================
        # 9. RESTABLECIMIENTO DE PASSWORD
        # ==================================

        seccion(9, 'RESTABLECIMIENTO DE PASSWORD')

        # Preparar un estado temporal que simula
        # un usuario que ya cambio su password.

        Usuario.objects.filter(
            pk=afectado.pk
        ).update(
            debe_cambiar_password=False
        )

        afectado.refresh_from_db()

        hash_anterior = afectado.password

        afectado.set_password(
            PASSWORD_NUEVO
        )

        guardar_usuario(
            administrador,
            afectado,
        )

        verificar(
            afectado.check_password(
                PASSWORD_NUEVO
            ),
            'Nuevo password valido.',
        )

        verificar(
            not afectado.check_password(
                PASSWORD
            ),
            'Password anterior invalidado.',
        )

        verificar(
            afectado.debe_cambiar_password,
            'Cambio obligatorio reactivado.',
        )

        evento = ultimo_evento(
            afectado,
            EventoAuditoria.Accion.RESTABLECIMIENTO_PASSWORD,
        )

        verificar(
            evento is not None,
            'Evento RESTABLECIMIENTO_PASSWORD registrado.',
        )

        if evento is not None:

            verificar(
                evento.detalles['estado_anterior']
                == {'debe_cambiar_password': False},
                'Estado anterior de seguridad registrado.',
            )

            verificar(
                evento.detalles['estado_nuevo']
                == {'debe_cambiar_password': True},
                'Estado nuevo de seguridad registrado.',
            )


        # ==================================
        # 10. CAMBIO DE CORREO
        # ==================================

        seccion(10, 'CAMBIO DE CORREO')

        correo_prueba = (
            f'{IDENTIFICADOR}@example.invalid'
        )

        afectado.email = correo_prueba

        guardar_usuario(
            administrador,
            afectado,
        )

        evento = ultimo_evento(
            afectado,
            EventoAuditoria.Accion.MODIFICACION_USUARIO,
        )

        verificar(
            afectado.email == correo_prueba,
            'Correo actualizado.',
        )

        verificar(
            evento.detalles.get('motivo')
            == 'INCLUYE_CAMBIO_EMAIL',
            'Cambio de correo auditado.',
        )

        verificar(
            correo_prueba not in json.dumps(
                evento.detalles
            ),
            'Valor del correo excluido de auditoria.',
        )


        # ==================================
        # 11. GUARDADO SIN CAMBIOS
        # ==================================

        seccion(11, 'GUARDADO SIN CAMBIOS')

        cantidad_antes = obtener_eventos(
            afectado
        ).count()

        guardar_usuario(
            administrador,
            afectado,
        )

        verificar(
            obtener_eventos(afectado).count()
            == cantidad_antes,
            'No se generaron eventos innecesarios.',
        )


        # ==================================
        # 12. ELIMINACION NO AUTORIZADA
        # ==================================

        seccion(12, 'ELIMINACION NO AUTORIZADA')

        rechazado = False

        try:

            administrador_modelo.delete_model(
                request_admin,
                afectado,
            )

        except PermissionDenied:

            rechazado = True

        verificar(
            rechazado,
            'Eliminacion individual rechazada.',
        )

        rechazado = False

        try:

            administrador_modelo.delete_queryset(
                request_admin,
                Usuario.objects.filter(
                    pk=afectado.pk
                ),
            )

        except PermissionDenied:

            rechazado = True

        verificar(
            rechazado,
            'Eliminacion masiva rechazada.',
        )

        verificar(
            Usuario.objects.filter(
                pk=afectado.pk
            ).exists(),
            'Usuario conservado.',
        )


        # ==================================
        # 13. ADMINISTRADOR NO AUTORIZADO
        # ==================================

        seccion(13, 'ADMINISTRADOR NO AUTORIZADO')

        cargo_original = afectado.cargo

        afectado.cargo = 'Cambio no autorizado'

        rechazado = False

        try:

            guardar_usuario(
                administrador_delegado,
                afectado,
            )

        except PermissionDenied:

            rechazado = True

        afectado.refresh_from_db()

        verificar(
            rechazado,
            'Modificacion por delegado rechazada.',
        )

        verificar(
            afectado.cargo == cargo_original,
            'Cargo original conservado.',
        )


        # ==================================
        # 14. FALLO DE AUDITORIA
        # ==================================

        seccion(14, 'FALLO DE AUDITORIA Y ROLLBACK')

        rol_original = afectado.rol

        estado_original = afectado.is_active

        cargo_original = afectado.cargo

        cantidad_antes = obtener_eventos(
            afectado
        ).count()

        afectado.rol = Usuario.Rol.OPERADOR

        afectado.is_active = False

        afectado.cargo = 'Cambio temporal'

        revertido = False

        try:

            with patch(
                'auditoria.servicios.EventoAuditoria.objects.create',
                side_effect=DatabaseError(
                    'Fallo simulado de auditoria'
                ),
            ):

                guardar_usuario(
                    administrador,
                    afectado,
                )

        except ErrorAuditoriaObligatoria:

            revertido = True

        afectado.refresh_from_db()

        verificar(
            revertido,
            'Excepcion obligatoria detectada.',
        )

        verificar(
            afectado.rol == rol_original,
            'Rol original restaurado.',
        )

        verificar(
            afectado.is_active == estado_original,
            'Estado original restaurado.',
        )

        verificar(
            afectado.cargo == cargo_original,
            'Cargo original restaurado.',
        )

        verificar(
            obtener_eventos(afectado).count()
            == cantidad_antes,
            'No quedaron eventos parciales.',
        )


        # ==================================
        # 15. ROLLBACK DE GRUPOS Y PERMISOS
        # ==================================

        seccion(15, 'ROLLBACK DE GRUPOS Y PERMISOS')

        grupos_originales = list(
            afectado.groups.values_list(
                'pk',
                flat=True,
            )
        )

        permisos_originales = list(
            afectado.user_permissions.values_list(
                'pk',
                flat=True,
            )
        )

        revertido = False

        try:

            with patch(
                'auditoria.servicios.EventoAuditoria.objects.create',
                side_effect=DatabaseError(
                    'Fallo simulado de privilegios'
                ),
            ):

                guardar_usuario(
                    administrador,
                    afectado,
                    grupos=[],
                    permisos=[],
                )

        except ErrorAuditoriaObligatoria:

            revertido = True

        afectado.refresh_from_db()

        verificar(
            revertido,
            'Fallo de auditoria de privilegios detectado.',
        )

        verificar(
            sorted(
                afectado.groups.values_list(
                    'pk',
                    flat=True,
                )
            ) == sorted(grupos_originales),
            'Grupos originales restaurados.',
        )

        verificar(
            sorted(
                afectado.user_permissions.values_list(
                    'pk',
                    flat=True,
                )
            ) == sorted(permisos_originales),
            'Permisos originales restaurados.',
        )


        # ==================================
        # 16. ROLLBACK DE CREACION
        # ==================================

        seccion(16, 'ROLLBACK DE CREACION')

        nombre_temporal = (
            f'prueba_fallida_{IDENTIFICADOR}'
        )

        usuario_fallido = Usuario(
            username=nombre_temporal,
            rol=Usuario.Rol.OPERADOR,
            is_active=True,
        )

        usuario_fallido.set_password(
            PASSWORD
        )

        revertido = False

        try:

            with patch(
                'auditoria.servicios.EventoAuditoria.objects.create',
                side_effect=DatabaseError(
                    'Fallo simulado de creacion'
                ),
            ):

                guardar_usuario(
                    administrador,
                    usuario_fallido,
                    change=False,
                )

        except ErrorAuditoriaObligatoria:

            revertido = True

        verificar(
            revertido,
            'Fallo de creacion detectado.',
        )

        verificar(
            not Usuario.objects.filter(
                username=nombre_temporal
            ).exists(),
            'Creacion de usuario revertida.',
        )


        # ==================================
        # 17. INFORMACION SENSIBLE
        # ==================================

        seccion(17, 'INFORMACION SENSIBLE')

        registros = list(
            obtener_eventos(
                afectado
            ).values(
                'descripcion',
                'detalles',
                'recurso',
                'ruta',
                'nombre_usuario',
                'nombre_completo',
                'agente_usuario',
            )
        )

        contenido = json.dumps(
            registros,
            ensure_ascii=False,
        )

        secretos = [
            PASSWORD,
            PASSWORD_NUEVO,
            hash_anterior,
            afectado.password,
        ]

        for numero, secreto in enumerate(
            secretos,
            1,
        ):

            verificar(
                secreto not in contenido,
                f'Dato sensible {numero} excluido.',
            )

        verificar(
            '"password"' not in contenido,
            'Campo password excluido.',
        )

        verificar(
            '"token"' not in contenido,
            'Campo token excluido.',
        )


        # ==================================
        # 18. RECUPERACION DEL SERVICIO
        # ==================================

        seccion(18, 'RECUPERACION DEL SERVICIO')

        afectado.cargo = 'Cargo de Recuperacion'

        guardar_usuario(
            administrador,
            afectado,
        )

        verificar(
            afectado.cargo == 'Cargo de Recuperacion',
            'Servicio administrativo operativo.',
        )

        evento = ultimo_evento(
            afectado,
            EventoAuditoria.Accion.MODIFICACION_USUARIO,
        )

        verificar(
            evento.detalles['estado_nuevo']['cargo']
            == 'Cargo de Recuperacion',
            'Auditoria operativa despues de los fallos.',
        )


        print(
            '\nEventos administrativos temporales:',
            obtener_eventos(afectado).count()
        )


    finally:

        # Revertir todos los registros temporales.

        transaction.set_rollback(True)


# ==========================================
# 19. CONSERVACION DE REGISTROS
# ==========================================

seccion(19, 'CONSERVACION DE REGISTROS')

for modelo in MODELOS_CONTROLADOS:

    etiqueta = modelo._meta.label

    verificar(
        modelo.objects.count()
        == cantidades_originales[etiqueta],
        f'{etiqueta}: registros originales conservados.',
    )

verificar(
    not Usuario.objects.filter(
        username__endswith=IDENTIFICADOR
    ).exists(),
    'Usuarios temporales revertidos.',
)

verificar(
    not Group.objects.filter(
        name=f'prueba_grupo_{IDENTIFICADOR}'
    ).exists(),
    'Grupo temporal revertido.',
)


# ==========================================
# RESULTADO FINAL
# ==========================================

print('\n' + '=' * 65)

print('RESULTADO FINAL DE AUDITORIA DE USUARIOS')

print('=' * 65)

print(f'PRUEBAS SUPERADAS: {superadas}')

print(f'PRUEBAS FALLIDAS: {len(fallidas)}')

print(
    f'TOTAL DE PRUEBAS: '
    f'{superadas + len(fallidas)}'
)

if fallidas:

    print('\nRESULTADO: REQUIERE REVISION')

    for numero, mensaje in enumerate(
        fallidas,
        1,
    ):

        print(f'{numero}. {mensaje}')

    raise SystemExit(1)

else:

    print('\nRESULTADO: SATISFACTORIO')

    print('Registros temporales revertidos.')

print('=' * 65)
