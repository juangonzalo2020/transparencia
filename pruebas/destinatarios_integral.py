import uuid

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connection, transaction
from django.test import RequestFactory

from auditoria.models import EventoAuditoria
from monitoreo.models import (
    DestinatarioNotificacion,
    Criticidad,
)


Usuario = get_user_model()

correctas = 0
fallidas = 0

identificador = uuid.uuid4().hex[:10]

correo_prueba = f"prueba.{identificador}@example.invalid"
correo_nuevo = f"nuevo.{identificador}@example.invalid"


def verificar(nombre, condicion):
    global correctas, fallidas

    if condicion:
        correctas += 1
        print(f"[OK] {nombre}")
    else:
        fallidas += 1
        print(f"[ERROR] {nombre}")


def esperar_validacion(nombre, funcion):
    try:
        with transaction.atomic():
            funcion()

    except ValidationError:
        verificar(nombre, True)

    else:
        verificar(nombre, False)


print("=" * 70)
print("PRUEBA INTEGRAL DE DESTINATARIOS DE NOTIFICACIONES")
print("=" * 70)

total_inicial = DestinatarioNotificacion.objects.count()

try:

    with transaction.atomic():

        administrador = Usuario.objects.create(
            username=f"admin_test_{identificador}",
            first_name="Administrador",
            last_name="Prueba",
            rol="ADMINISTRADOR",
            is_active=True,
            is_staff=True,
            is_superuser=True,
            debe_cambiar_password=False,
        )

        operador = Usuario.objects.create(
            username=f"operador_test_{identificador}",
            rol="OPERADOR",
            is_active=True,
            is_staff=False,
            is_superuser=False,
            debe_cambiar_password=False,
        )

        factory = RequestFactory()

        request = factory.post(
            "/admin/monitoreo/destinatarionotificacion/",
            REMOTE_ADDR="127.0.0.1",
        )

        request.user = administrador

        request_operador = factory.get(
            "/admin/monitoreo/destinatarionotificacion/"
        )

        request_operador.user = operador

        administrador_modelo = admin.site._registry[
            DestinatarioNotificacion
        ]

        print("\n1. PERMISOS ADMINISTRATIVOS")

        verificar(
            "Administrador puede consultar",
            administrador_modelo.has_view_permission(request),
        )

        verificar(
            "Administrador puede registrar",
            administrador_modelo.has_add_permission(request),
        )

        verificar(
            "Administrador puede modificar",
            administrador_modelo.has_change_permission(request),
        )

        verificar(
            "Administrador no puede eliminar",
            not administrador_modelo.has_delete_permission(request),
        )

        verificar(
            "Operador no puede consultar",
            not administrador_modelo.has_view_permission(
                request_operador
            ),
        )

        verificar(
            "Operador no puede registrar",
            not administrador_modelo.has_add_permission(
                request_operador
            ),
        )

        verificar(
            "Operador no puede modificar",
            not administrador_modelo.has_change_permission(
                request_operador
            ),
        )

        administrador.debe_cambiar_password = True

        verificar(
            "Cambio de password pendiente bloquea acceso",
            not administrador_modelo.has_view_permission(request),
        )

        administrador.debe_cambiar_password = False

        print("\n2. REGISTRO DE DESTINATARIOS")

        destinatario = DestinatarioNotificacion(
            nombre_completo="Destinatario ficticio",
            correo=correo_prueba.upper(),
            cargo="Cargo de prueba",
            unidad="Unidad de prueba",
            recibir_criticas=True,
            recibir_altas=True,
            recibir_medias=False,
            recibir_bajas=False,
            activo=True,
        )

        administrador_modelo.save_model(
            request,
            destinatario,
            None,
            False,
        )

        destinatario.refresh_from_db()

        verificar(
            "Destinatario registrado",
            destinatario.pk is not None,
        )

        verificar(
            "Correo normalizado a minusculas",
            destinatario.correo == correo_prueba,
        )

        verificar(
            "Nuevo destinatario permanece inactivo",
            not destinatario.activo,
        )

        verificar(
            "Funcionario registrador identificado",
            destinatario.registrado_por_id == administrador.pk,
        )

        verificar(
            "Destinatario inactivo no acepta alertas",
            not destinatario.acepta_criticidad(Criticidad.CRITICA),
        )

        print("\n3. VALIDACIONES")

        def crear_duplicado():

            DestinatarioNotificacion.objects.create(
                nombre_completo="Duplicado",
                correo=correo_prueba.upper(),
                registrado_por=administrador,
            )

        esperar_validacion(
            "Correo duplicado rechazado",
            crear_duplicado,
        )

        def crear_correo_invalido():

            DestinatarioNotificacion.objects.create(
                nombre_completo="Correo invalido",
                correo="correo-invalido",
                registrado_por=administrador,
            )

        esperar_validacion(
            "Correo invalido rechazado",
            crear_correo_invalido,
        )

        def crear_nombre_vacio():

            DestinatarioNotificacion.objects.create(
                nombre_completo="   ",
                correo=f"vacio.{identificador}@example.invalid",
                registrado_por=administrador,
            )

        esperar_validacion(
            "Nombre vacio rechazado",
            crear_nombre_vacio,
        )

        def crear_sin_criticidad():

            DestinatarioNotificacion.objects.create(
                nombre_completo="Sin criticidad",
                correo=f"nivel.{identificador}@example.invalid",
                recibir_criticas=False,
                recibir_altas=False,
                recibir_medias=False,
                recibir_bajas=False,
                activo=True,
                registrado_por=administrador,
            )

        esperar_validacion(
            "Activacion sin criticidades rechazada",
            crear_sin_criticidad,
        )

        print("\n4. ACTIVACION Y CRITICIDADES")

        destinatario.activo = True

        administrador_modelo.save_model(
            request,
            destinatario,
            None,
            True,
        )

        destinatario.refresh_from_db()

        verificar(
            "Destinatario activado",
            destinatario.activo,
        )

        verificar(
            "Acepta alertas criticas",
            destinatario.acepta_criticidad(Criticidad.CRITICA),
        )

        verificar(
            "Acepta alertas altas",
            destinatario.acepta_criticidad(Criticidad.ALTA),
        )

        verificar(
            "No acepta alertas medias",
            not destinatario.acepta_criticidad(Criticidad.MEDIA),
        )

        verificar(
            "No acepta alertas bajas",
            not destinatario.acepta_criticidad(Criticidad.BAJA),
        )

        verificar(
            "Criticidad desconocida rechazada",
            not destinatario.acepta_criticidad("DESCONOCIDA"),
        )

        print("\n5. MODIFICACION DE PREFERENCIAS")

        destinatario.recibir_medias = True

        administrador_modelo.save_model(
            request,
            destinatario,
            None,
            True,
        )

        destinatario.refresh_from_db()

        verificar(
            "Preferencias actualizadas",
            destinatario.recibir_medias,
        )

        verificar(
            "Acepta alertas medias despues del cambio",
            destinatario.acepta_criticidad(Criticidad.MEDIA),
        )

        verificar(
            "Conserva estado activo",
            destinatario.activo,
        )

        print("\n6. CAMBIO DE CORREO ELECTRONICO")

        destinatario.correo = correo_nuevo

        administrador_modelo.save_model(
            request,
            destinatario,
            None,
            True,
        )

        destinatario.refresh_from_db()

        verificar(
            "Nuevo correo almacenado",
            destinatario.correo == correo_nuevo,
        )

        verificar(
            "Cambio de correo desactiva destinatario",
            not destinatario.activo,
        )

        verificar(
            "Destinatario desactivado no acepta alertas",
            not destinatario.acepta_criticidad(Criticidad.CRITICA),
        )

        verificar(
            "Registrador original conservado",
            destinatario.registrado_por_id == administrador.pk,
        )

        print("\n7. AUDITORIA DE OPERACIONES")

        eventos = EventoAuditoria.objects.filter(
            modulo="monitoreo",
            recurso=f"destinatario:{destinatario.pk}",
        )

        acciones = [
            "CREACION_DESTINATARIO",
            "MODIFICACION_DESTINATARIO",
            "ACTIVACION_DESTINATARIO",
            "DESACTIVACION_DESTINATARIO",
        ]

        for accion in acciones:

            verificar(
                f"Auditoria registrada: {accion}",
                eventos.filter(accion=accion).exists(),
            )

        verificar(
            "Eventos asociados al administrador",
            eventos.exists()
            and not eventos.exclude(
                usuario_id=administrador.pk
            ).exists(),
        )

        verificar(
            "Eventos registrados como exitosos",
            eventos.exists()
            and not eventos.exclude(
                resultado="EXITOSO"
            ).exists(),
        )

        informacion_auditoria = " ".join(
            str(evento.detalles) + " " + evento.descripcion
            for evento in eventos
        ).lower()

        verificar(
            "Auditoria no expone correo original",
            correo_prueba not in informacion_auditoria,
        )

        verificar(
            "Auditoria no expone correo modificado",
            correo_nuevo not in informacion_auditoria,
        )

        print("\n8. PROTECCION POSTGRESQL")

        with connection.cursor() as cursor:

            cursor.execute(
                """
                SELECT
                    current_user,
                    has_table_privilege(
                        current_user,
                        'plataforma.monitoreo_destinatarios',
                        'SELECT'
                    ),
                    has_table_privilege(
                        current_user,
                        'plataforma.monitoreo_destinatarios',
                        'INSERT'
                    ),
                    has_table_privilege(
                        current_user,
                        'plataforma.monitoreo_destinatarios',
                        'UPDATE'
                    ),
                    has_table_privilege(
                        current_user,
                        'plataforma.monitoreo_destinatarios',
                        'DELETE'
                    ),
                    has_table_privilege(
                        current_user,
                        'plataforma.monitoreo_destinatarios',
                        'TRUNCATE'
                    ),
                    has_schema_privilege(
                        current_user,
                        'plataforma',
                        'CREATE'
                    )
                """
            )

            permisos = cursor.fetchone()

        verificar(
            "Conexion mediante app_bi",
            permisos[0] == "app_bi",
        )

        verificar(
            "Permiso SELECT habilitado",
            permisos[1],
        )

        verificar(
            "Permiso INSERT habilitado",
            permisos[2],
        )

        verificar(
            "Permiso UPDATE habilitado",
            permisos[3],
        )

        verificar(
            "Permiso DELETE denegado",
            not permisos[4],
        )

        verificar(
            "Permiso TRUNCATE denegado",
            not permisos[5],
        )

        verificar(
            "Creacion de objetos en esquema denegada",
            not permisos[6],
        )

        transaction.set_rollback(True)

except Exception as error:

    fallidas += 1

    print("\n[ERROR INESPERADO]")
    print(type(error).__name__)
    print(str(error))

    import traceback

    traceback.print_exc()


print("\n9. VERIFICACION DE LIMPIEZA")

verificar(
    "Destinatarios ficticios revertidos",
    not DestinatarioNotificacion.objects.filter(
        correo__in=[correo_prueba, correo_nuevo]
    ).exists(),
)

verificar(
    "Cantidad original de destinatarios conservada",
    DestinatarioNotificacion.objects.count() == total_inicial,
)

verificar(
    "Usuarios ficticios revertidos",
    not Usuario.objects.filter(
        username__in=[
            f"admin_test_{identificador}",
            f"operador_test_{identificador}",
        ]
    ).exists(),
)

print("\n" + "=" * 70)
print("RESULTADO FINAL")
print("=" * 70)

print(f"Pruebas correctas: {correctas}")
print(f"Pruebas fallidas: {fallidas}")
print(f"Total de pruebas: {correctas + fallidas}")

if fallidas == 0:

    print("ESTADO: SATISFACTORIO")

else:

    print("ESTADO: REQUIERE CORRECCIONES")

print("=" * 70)

if fallidas:
    raise SystemExit(1)