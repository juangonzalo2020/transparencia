
from django.db import connection, transaction, DatabaseError
from auditoria.models import EventoAuditoria
from auditoria.servicios import registrar_evento


correctas = 0
fallidas = 0


def verificar(nombre, condicion):
    global correctas, fallidas

    if condicion:
        correctas += 1
        print(f"[OK] {nombre}")
    else:
        fallidas += 1
        print(f"[ERROR] {nombre}")


def verificar_bloqueo(nombre, sql):
    try:
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute(sql)

            transaction.set_rollback(True)

    except DatabaseError as error:
        causa = error.__cause__
        codigo = getattr(causa, "sqlstate", None)

        verificar(nombre, codigo == "42501")

        if codigo != "42501":
            print(f"       Codigo SQL: {codigo}")

    else:
        verificar(nombre, False)


print("=" * 65)
print("PRUEBA INTEGRAL DE PROTECCION DE AUDITORIA")
print("=" * 65)


with transaction.atomic():

    with connection.cursor() as cursor:
        cursor.execute("SELECT current_user")
        usuario = cursor.fetchone()[0]

    verificar(
        "Conexion mediante app_bi",
        usuario == "app_bi"
    )

    if usuario != "app_bi":
        raise RuntimeError("Cuenta de prueba incorrecta")

    # Registro temporal mediante el servicio de auditoria
    evento = registrar_evento(
        accion=EventoAuditoria.Accion.ACCESO_DASHBOARD,
        resultado=EventoAuditoria.Resultado.EXITOSO,
        modulo="pruebas",
        recurso="proteccion_postgresql",
        descripcion="Evento temporal de verificacion"
    )

    verificar(
        "Insercion mediante servicio de auditoria",
        evento is not None and evento.pk is not None
    )

    if evento is None:
        raise RuntimeError("No se pudo insertar el evento")

    evento_id = int(evento.pk)

    verificar(
        "Consulta del evento registrado",
        EventoAuditoria.objects.filter(pk=evento_id).exists()
    )

    verificar_bloqueo(
        "Bloqueo UPDATE directo",
        f"""
        UPDATE plataforma.auditoria_eventos
        SET descripcion = 'MODIFICACION DE PRUEBA'
        WHERE id = {evento_id}
        """
    )

    verificar_bloqueo(
        "Bloqueo DELETE directo",
        f"""
        DELETE FROM plataforma.auditoria_eventos
        WHERE id = {evento_id}
        """
    )

    verificar_bloqueo(
        "Bloqueo TRUNCATE",
        "TRUNCATE TABLE plataforma.auditoria_eventos"
    )

    verificar_bloqueo(
        "Bloqueo ALTER TABLE",
        """
        ALTER TABLE plataforma.auditoria_eventos
        ADD COLUMN prueba_temporal INTEGER
        """
    )

    verificar_bloqueo(
        "Bloqueo DROP TABLE",
        "DROP TABLE plataforma.auditoria_eventos"
    )

    verificar_bloqueo(
        "Bloqueo DROP SCHEMA CASCADE",
        "DROP SCHEMA plataforma CASCADE"
    )

    verificar_bloqueo(
        "Bloqueo modificacion de secuencia",
        """
        ALTER SEQUENCE plataforma.auditoria_eventos_id_seq
        RESTART WITH 1
        """
    )

    verificar_bloqueo(
        "Bloqueo cambio de propietario",
        """
        ALTER TABLE plataforma.auditoria_eventos
        OWNER TO app_bi
        """
    )

    evento.refresh_from_db()

    verificar(
        "Integridad del evento original",
        evento.descripcion == "Evento temporal de verificacion"
    )

    # Revisar dependencias de claves foraneas
    print()
    print("DEPENDENCIAS DE AUDITORIA:")

    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT
                conname,
                confrelid::regclass::text,
                pg_get_constraintdef(oid)
            FROM pg_constraint
            WHERE conrelid =
                'plataforma.auditoria_eventos'::regclass
            AND contype = 'f'
        """)

        for dependencia in cursor.fetchall():
            print(dependencia)

    # Revertir todos los cambios temporales
    transaction.set_rollback(True)


verificar(
    "Reversion del evento temporal",
    not EventoAuditoria.objects.filter(pk=evento_id).exists()
)


print()
print("=" * 65)
print(f"PRUEBAS CORRECTAS: {correctas}")
print(f"PRUEBAS FALLIDAS:  {fallidas}")
print(f"TOTAL DE PRUEBAS:  {correctas + fallidas}")
print("=" * 65)

if fallidas == 0:
    print("RESULTADO: PROTECCION DIRECTA SATISFACTORIA")
else:
    print("RESULTADO: SE REQUIERE REVISION")
