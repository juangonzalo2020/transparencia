
import json

from uuid import uuid4

from django.conf import settings
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import (
    Permission,
    AnonymousUser,
)
from django.contrib.admin.models import LogEntry
from django.contrib.sessions.models import Session
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.test import (
    Client,
    RequestFactory,
    override_settings,
)
from django.urls import reverse, get_resolver

from auditoria.models import EventoAuditoria
from auditoria.servicios import registrar_evento


# ==========================================
# CONFIGURACION GENERAL
# ==========================================

Usuario = get_user_model()
Accion = EventoAuditoria.Accion
Resultado = EventoAuditoria.Resultado

IDENTIFICADOR = uuid4().hex[:12]
PASSWORD = uuid4().hex + '!Aa9'
IP_PRUEBA = '192.0.2.253'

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


def exigir(condicion, mensaje):

    verificar(condicion, mensaje)

    if not condicion:

        raise RuntimeError(mensaje)


def seccion(numero, titulo):

    print('\n' + '=' * 70)
    print(f'{numero}. {titulo}')
    print('=' * 70)


def solicitud(usuario):

    request = RequestFactory().post(
        '/admin/auditoria/eventoauditoria/',
        REMOTE_ADDR=IP_PRUEBA,
        HTTP_USER_AGENT='Prueba Proteccion Auditoria BI',
    )

    request.user = usuario

    return request


def crear_cliente(usuario):

    cliente = Client(
        enforce_csrf_checks=True,
        raise_request_exception=False,
        REMOTE_ADDR=IP_PRUEBA,
    )

    cliente.force_login(
        usuario,
        backend='django.contrib.auth.backends.ModelBackend',
    )

    return cliente


def estado_evento(evento):

    return EventoAuditoria.objects.filter(
        pk=evento.pk
    ).values().get()


def comprobar_bloqueo(funcion, mensaje):

    rechazado = False

    try:

        with transaction.atomic():

            funcion()

    except PermissionDenied:

        rechazado = True

    verificar(
        rechazado,
        mensaje,
    )


# ==========================================
# VALIDACIONES PREVIAS
# ==========================================

if not settings.DEBUG:

    raise RuntimeError(
        'Ejecutar solamente en el entorno local.'
    )


get_resolver().url_patterns

admin_auditoria = admin.site._registry.get(
    EventoAuditoria
)

if admin_auditoria is None:

    raise RuntimeError(
        'EventoAuditoria no registrado en Django Admin.'
    )


MODELOS_CONTROLADOS = (
    Usuario,
    EventoAuditoria,
    Session,
    LogEntry,
)

registros_originales = {
    modelo._meta.label: list(
        modelo.objects.order_by('pk').values()
    )
    for modelo in MODELOS_CONTROLADOS
}


print('\n' + '=' * 70)
print('PRUEBAS DE PROTECCION DE REGISTROS DE AUDITORIA')
print('PLATAFORMA BI INSTITUCIONAL')
print('=' * 70)


# ==========================================
# ENTORNO TEMPORAL
# ==========================================

with override_settings(
    ALLOWED_HOSTS=list(settings.ALLOWED_HOSTS) + [
        'testserver'
    ],
):

    with transaction.atomic():

        try:

            # ==============================
            # 1. PREPARACION DEL ENTORNO
            # ==============================

            seccion(1, 'PREPARACION DEL ENTORNO')

            administrador = Usuario.objects.create_superuser(
                username=f'audit_admin_{IDENTIFICADOR}',
                email='',
                password=PASSWORD,
                rol=Usuario.Rol.ADMINISTRADOR,
                debe_cambiar_password=False,
            )

            delegado = Usuario.objects.create_user(
                username=f'audit_delegado_{IDENTIFICADOR}',
                password=PASSWORD,
                rol=Usuario.Rol.ADMINISTRADOR,
                is_staff=True,
                debe_cambiar_password=False,
            )

            operador = Usuario.objects.create_user(
                username=f'audit_operador_{IDENTIFICADOR}',
                password=PASSWORD,
                rol=Usuario.Rol.OPERADOR,
                debe_cambiar_password=False,
            )

            inactivo = Usuario.objects.create_superuser(
                username=f'audit_inactivo_{IDENTIFICADOR}',
                email='',
                password=PASSWORD,
                rol=Usuario.Rol.ADMINISTRADOR,
                is_active=False,
                debe_cambiar_password=False,
            )

            pendiente = Usuario.objects.create_superuser(
                username=f'audit_pendiente_{IDENTIFICADOR}',
                email='',
                password=PASSWORD,
                rol=Usuario.Rol.ADMINISTRADOR,
                debe_cambiar_password=True,
            )

            delegado.user_permissions.set(
                Permission.objects.filter(
                    content_type__app_label='auditoria',
                    content_type__model='eventoauditoria',
                )
            )

            request_admin = solicitud(administrador)
            request_delegado = solicitud(delegado)
            request_operador = solicitud(operador)
            request_inactivo = solicitud(inactivo)
            request_pendiente = solicitud(pendiente)
            request_anonimo = solicitud(AnonymousUser())

            verificar(
                administrador.is_superuser,
                'Superusuario temporal creado.',
            )

            verificar(
                delegado.is_staff
                and not delegado.is_superuser,
                'Administrador delegado temporal creado.',
            )


            # ==============================
            # 2. REGISTRO AUTOMATICO
            # ==============================

            seccion(2, 'REGISTRO AUTOMATICO DE AUDITORIA')

            evento = registrar_evento(
                request=request_admin,
                accion=Accion.ACCESO_DASHBOARD,
                resultado=Resultado.EXITOSO,
                modulo='pruebas',
                recurso=IDENTIFICADOR,
                descripcion='Evento temporal de seguridad.',
                detalles={
                    'motivo': 'PRUEBA_PROTECCION',
                },
                codigo_http=200,
            )

            exigir(
                evento is not None,
                'Registro automatico permitido.',
            )

            verificar(
                evento.usuario_id == administrador.pk,
                'Responsable registrado correctamente.',
            )

            verificar(
                evento.direccion_ip == IP_PRUEBA,
                'Direccion IP registrada.',
            )

            evento_original = estado_evento(evento)


            # ==============================
            # 3. AUTORIZACION SUPERUSUARIO
            # ==============================

            seccion(3, 'AUTORIZACION DEL SUPERUSUARIO')

            verificar(
                admin_auditoria.has_module_permission(
                    request_admin
                ),
                'Modulo visible para superusuario.',
            )

            verificar(
                admin_auditoria.has_view_permission(
                    request_admin,
                    evento,
                ),
                'Consulta de evento permitida.',
            )

            verificar(
                not admin_auditoria.has_add_permission(
                    request_admin
                ),
                'Creacion manual bloqueada.',
            )

            verificar(
                not admin_auditoria.has_change_permission(
                    request_admin,
                    evento,
                ),
                'Modificacion bloqueada.',
            )

            verificar(
                not admin_auditoria.has_delete_permission(
                    request_admin,
                    evento,
                ),
                'Eliminacion bloqueada.',
            )


            # ==============================
            # 4. USUARIOS NO AUTORIZADOS
            # ==============================

            seccion(4, 'USUARIOS NO AUTORIZADOS')

            solicitudes = (
                (request_delegado, 'Delegado'),
                (request_operador, 'Operador'),
                (request_inactivo, 'Inactivo'),
                (request_pendiente, 'Password pendiente'),
                (request_anonimo, 'Anonimo'),
            )

            for request, nombre in solicitudes:

                verificar(
                    not admin_auditoria.has_module_permission(
                        request
                    ),
                    f'{nombre}: modulo no autorizado.',
                )

                verificar(
                    not admin_auditoria.has_view_permission(
                        request,
                        evento,
                    ),
                    f'{nombre}: consulta bloqueada.',
                )

                verificar(
                    not admin_auditoria.has_add_permission(
                        request
                    ),
                    f'{nombre}: creacion bloqueada.',
                )

                verificar(
                    not admin_auditoria.has_change_permission(
                        request,
                        evento,
                    ),
                    f'{nombre}: modificacion bloqueada.',
                )

                verificar(
                    not admin_auditoria.has_delete_permission(
                        request,
                        evento,
                    ),
                    f'{nombre}: eliminacion bloqueada.',
                )


            # ==============================
            # 5. CAMPOS DE SOLO LECTURA
            # ==============================

            seccion(5, 'CAMPOS DE SOLO LECTURA')

            campos = set(
                admin_auditoria.get_readonly_fields(
                    request_admin,
                    evento,
                )
            )

            for campo in EventoAuditoria._meta.fields:

                verificar(
                    campo.name in campos,
                    f'Campo {campo.name} protegido.',
                )

            verificar(
                'detalles_formateados' in campos,
                'Detalles JSON protegidos.',
            )

            verificar(
                admin_auditoria.get_actions(
                    request_admin
                ) == {},
                'Acciones masivas deshabilitadas.',
            )


            # ==============================
            # 6. CREACION MANUAL
            # ==============================

            seccion(6, 'CREACION MANUAL BLOQUEADA')

            cantidad_antes = (
                EventoAuditoria.objects.count()
            )

            evento_manual = EventoAuditoria(
                accion=Accion.ACCESO_DASHBOARD,
                resultado=Resultado.EXITOSO,
                modulo='pruebas',
                descripcion='Evento manual no autorizado.',
            )

            comprobar_bloqueo(
                lambda: admin_auditoria.save_model(
                    request_admin,
                    evento_manual,
                    None,
                    False,
                ),
                'Creacion manual rechazada.',
            )

            verificar(
                EventoAuditoria.objects.count()
                == cantidad_antes,
                'Cantidad de eventos conservada.',
            )


            # ==============================
            # 7. MODIFICACION DIRECTA ADMIN
            # ==============================

            seccion(7, 'MODIFICACION BLOQUEADA')

            evento.descripcion = 'Registro manipulado'

            comprobar_bloqueo(
                lambda: admin_auditoria.save_model(
                    request_admin,
                    evento,
                    None,
                    True,
                ),
                'Modificacion administrativa rechazada.',
            )

            evento.refresh_from_db()

            verificar(
                estado_evento(evento) == evento_original,
                'Registro original intacto.',
            )


            # ==============================
            # 8. ELIMINACION INDIVIDUAL
            # ==============================

            seccion(8, 'ELIMINACION INDIVIDUAL')

            comprobar_bloqueo(
                lambda: admin_auditoria.delete_model(
                    request_admin,
                    evento,
                ),
                'Eliminacion individual rechazada.',
            )

            verificar(
                EventoAuditoria.objects.filter(
                    pk=evento.pk
                ).exists(),
                'Evento conservado.',
            )


            # ==============================
            # 9. ELIMINACION MASIVA
            # ==============================

            seccion(9, 'ELIMINACION MASIVA')

            comprobar_bloqueo(
                lambda: admin_auditoria.delete_queryset(
                    request_admin,
                    EventoAuditoria.objects.filter(
                        pk=evento.pk
                    ),
                ),
                'Eliminacion masiva rechazada.',
            )

            verificar(
                estado_evento(evento) == evento_original,
                'Registro original conservado.',
            )


            # ==============================
            # 10. PROTECCION HTML Y JSON
            # ==============================

            seccion(10, 'PROTECCION HTML Y JSON')

            contenido_malicioso = (
                '<script>alert("prueba")</script>'
            )

            evento_html = EventoAuditoria(
                detalles={
                    'motivo': contenido_malicioso,
                }
            )

            contenido = str(
                admin_auditoria.detalles_formateados(
                    evento_html
                )
            )

            verificar(
                '<script>' not in contenido,
                'Etiqueta script no ejecutable.',
            )

            verificar(
                '&lt;script&gt;' in contenido,
                'Contenido HTML escapado.',
            )

            verificar(
                '&lt;/script&gt;' in contenido,
                'Etiqueta de cierre escapada.',
            )

            verificar(
                '<pre' in contenido,
                'Formato JSON conservado.',
            )

            verificar(
                'Sin detalles adicionales.'
                in str(
                    admin_auditoria.detalles_formateados(
                        EventoAuditoria(detalles={})
                    )
                ),
                'Detalles vacios procesados correctamente.',
            )


            # ==============================
            # 11. PREPARAR CLIENTES HTTP
            # ==============================

            seccion(11, 'PREPARACION HTTP')

            cliente = crear_cliente(administrador)

            cliente_delegado = crear_cliente(delegado)

            cliente_operador = crear_cliente(operador)

            cliente_pendiente = crear_cliente(pendiente)

            cliente_inactivo = crear_cliente(inactivo)

            url_listado = reverse(
                'admin:auditoria_eventoauditoria_changelist'
            )

            url_crear = reverse(
                'admin:auditoria_eventoauditoria_add'
            )

            url_detalle = reverse(
                'admin:auditoria_eventoauditoria_change',
                args=[evento.pk],
            )

            url_eliminar = reverse(
                'admin:auditoria_eventoauditoria_delete',
                args=[evento.pk],
            )

            respuesta = cliente.get(url_listado)

            exigir(
                respuesta.status_code == 200,
                'Listado HTTP accesible.',
            )

            verificar(
                cliente.get(
                    url_detalle
                ).status_code == 200,
                'Detalle HTTP accesible.',
            )


            # ==============================
            # 12. BUSQUEDA Y FILTROS
            # ==============================

            seccion(12, 'BUSQUEDA Y FILTROS')

            respuesta = cliente.get(
                url_listado,
                {
                    'q': IDENTIFICADOR,
                },
            )

            exigir(
                respuesta.status_code == 200,
                'Busqueda HTTP exitosa.',
            )

            resultados = (
                respuesta.context_data['cl'].result_list
            )

            verificar(
                any(
                    registro.pk == evento.pk
                    for registro in resultados
                ),
                'Evento encontrado mediante busqueda.',
            )

            respuesta = cliente.get(
                url_listado,
                {
                    'resultado__exact': Resultado.EXITOSO,
                    'modulo': 'pruebas',
                },
            )

            exigir(
                respuesta.status_code == 200,
                'Filtros HTTP procesados.',
            )

            resultados = (
                respuesta.context_data['cl'].result_list
            )

            verificar(
                any(
                    registro.pk == evento.pk
                    for registro in resultados
                ),
                'Evento encontrado mediante filtros.',
            )

            verificar(
                all(
                    registro.resultado == Resultado.EXITOSO
                    and registro.modulo == 'pruebas'
                    for registro in resultados
                ),
                'Filtros aplicados correctamente.',
            )


            # ==============================
            # 13. ACCESO HTTP NO AUTORIZADO
            # ==============================

            seccion(13, 'ACCESO HTTP NO AUTORIZADO')

            for url in (
                url_listado,
                url_detalle,
            ):

                verificar(
                    cliente_delegado.get(
                        url
                    ).status_code == 403,
                    'Delegado bloqueado mediante HTTP.',
                )

                verificar(
                    cliente_operador.get(
                        url
                    ).status_code in (302, 403),
                    'Operador bloqueado mediante HTTP.',
                )

                verificar(
                    cliente_pendiente.get(
                        url
                    ).status_code in (302, 403),
                    'Password pendiente bloqueado.',
                )

                verificar(
                    cliente_inactivo.get(
                        url
                    ).status_code in (302, 403),
                    'Usuario inactivo bloqueado.',
                )

                verificar(
                    Client().get(
                        url
                    ).status_code == 302,
                    'Usuario anonimo redirigido.',
                )


            # ==============================
            # 14. CREACION HTTP
            # ==============================

            seccion(14, 'CREACION HTTP BLOQUEADA')

            respuesta = cliente.get(url_detalle)

            cookie = cliente.cookies.get(
                settings.CSRF_COOKIE_NAME
            )

            exigir(
                cookie is not None,
                'Cookie CSRF disponible.',
            )

            token = cookie.value

            cantidad_antes = (
                EventoAuditoria.objects.count()
            )

            verificar(
                cliente.get(
                    url_crear
                ).status_code == 403,
                'Formulario de creacion bloqueado.',
            )

            respuesta = cliente.post(
                url_crear,
                {
                    'accion': Accion.ACCESO_DASHBOARD,
                    'resultado': Resultado.EXITOSO,
                    'modulo': 'pruebas',
                    'descripcion': 'Evento manual',
                    'csrfmiddlewaretoken': token,
                    '_save': 'Guardar',
                },
            )

            verificar(
                respuesta.status_code == 403,
                'Creacion HTTP rechazada.',
            )

            verificar(
                EventoAuditoria.objects.count()
                == cantidad_antes,
                'No se creo evento manual.',
            )


            # ==============================
            # 15. MODIFICACION HTTP
            # ==============================

            seccion(15, 'MODIFICACION HTTP BLOQUEADA')

            respuesta = cliente.post(
                url_detalle,
                {
                    'descripcion': 'Registro alterado',
                    'resultado': Resultado.FALLIDO,
                    'csrfmiddlewaretoken': token,
                    '_save': 'Guardar',
                },
            )

            verificar(
                respuesta.status_code == 403,
                'Modificacion HTTP rechazada.',
            )

            verificar(
                estado_evento(evento) == evento_original,
                'Registro original intacto.',
            )


            # ==============================
            # 16. ELIMINACION HTTP
            # ==============================

            seccion(16, 'ELIMINACION HTTP BLOQUEADA')

            verificar(
                cliente.get(
                    url_eliminar
                ).status_code == 403,
                'Formulario de eliminacion bloqueado.',
            )

            respuesta = cliente.post(
                url_eliminar,
                {
                    'post': 'yes',
                    'csrfmiddlewaretoken': token,
                },
            )

            verificar(
                respuesta.status_code == 403,
                'Eliminacion HTTP rechazada.',
            )

            verificar(
                estado_evento(evento) == evento_original,
                'Evento original conservado.',
            )


            # ==============================
            # 17. ELIMINACION MASIVA HTTP
            # ==============================

            seccion(17, 'ELIMINACION MASIVA HTTP')

            respuesta = cliente.get(url_listado)

            exigir(
                respuesta.status_code == 200,
                'Listado disponible.',
            )

            verificar(
                respuesta.context_data.get(
                    'action_form'
                ) is None,
                'Formulario de acciones masivas ausente.',
            )

            respuesta = cliente.post(
                url_listado,
                {
                    'action': 'delete_selected',
                    '_selected_action': str(evento.pk),
                    'index': '0',
                    'post': 'yes',
                    'csrfmiddlewaretoken': token,
                },
            )

            verificar(
                respuesta.status_code in (200, 302, 403),
                'Solicitud procesada sin error interno.',
            )

            verificar(
                estado_evento(evento) == evento_original,
                'Eliminacion masiva impedida.',
            )


            # ==============================
            # 18. CONTINUIDAD DE AUDITORIA
            # ==============================

            seccion(18, 'CONTINUIDAD DE AUDITORIA')

            nuevo_evento = registrar_evento(
                request=request_admin,
                accion=Accion.CONSULTA_FILTROS,
                resultado=Resultado.EXITOSO,
                modulo='pruebas',
                recurso=IDENTIFICADOR,
                descripcion='Continuidad de auditoria.',
                detalles={
                    'motivo': 'PRUEBA_CONTINUIDAD',
                },
            )

            exigir(
                nuevo_evento is not None,
                'Registro automatico sigue disponible.',
            )

            verificar(
                nuevo_evento.pk != evento.pk,
                'Nuevo evento independiente.',
            )

            verificar(
                estado_evento(evento) == evento_original,
                'Evento anterior sin modificaciones.',
            )


            # ==============================
            # 19. INFORMACION SENSIBLE
            # ==============================

            seccion(19, 'INFORMACION SENSIBLE')

            contenido = json.dumps(
                list(
                    EventoAuditoria.objects.filter(
                        pk__in=[
                            evento.pk,
                            nuevo_evento.pk,
                        ]
                    ).values(
                        'detalles',
                        'descripcion',
                        'ruta',
                        'nombre_usuario',
                        'agente_usuario',
                    )
                ),
                ensure_ascii=False,
            )

            verificar(
                PASSWORD not in contenido,
                'Password excluido.',
            )

            verificar(
                administrador.password not in contenido,
                'Hash de password excluido.',
            )

            verificar(
                token not in contenido,
                'Token CSRF excluido.',
            )

            verificar(
                '"password"' not in contenido,
                'Campo password excluido.',
            )

            verificar(
                '"csrfmiddlewaretoken"' not in contenido,
                'Campo CSRF excluido.',
            )


        finally:

            # Revertir todos los registros temporales.

            transaction.set_rollback(True)


# ==========================================
# 20. CONSERVACION DE REGISTROS
# ==========================================

seccion(20, 'CONSERVACION DE REGISTROS')

for modelo in MODELOS_CONTROLADOS:

    etiqueta = modelo._meta.label

    actuales = list(
        modelo.objects.order_by('pk').values()
    )

    verificar(
        actuales == registros_originales[etiqueta],
        f'{etiqueta}: registros originales intactos.',
    )

    print(
        f'    Registros conservados: {len(actuales)}'
    )


verificar(
    not Usuario.objects.filter(
        username__endswith=IDENTIFICADOR
    ).exists(),
    'Usuarios temporales revertidos.',
)

verificar(
    not EventoAuditoria.objects.filter(
        recurso=IDENTIFICADOR
    ).exists(),
    'Eventos temporales revertidos.',
)


# ==========================================
# RESULTADO FINAL
# ==========================================

print('\n' + '=' * 70)

print('RESULTADO FINAL DE PROTECCION DE AUDITORIA')

print('=' * 70)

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
    print('Proteccion administrativa validada.')
    print('Registros temporales revertidos.')

print('=' * 70)
