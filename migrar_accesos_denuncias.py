import os
from getpass import getpass

os.environ.setdefault(
    "DJANGO_SETTINGS_MODULE",
    "config.settings"
)

from django.conf import settings


# ==========================================
# CONFIGURACION TEMPORAL DE POSTGRESQL
# ==========================================

settings.DATABASES["default"]["USER"] = "postgres"

settings.DATABASES["default"]["PASSWORD"] = getpass(

    "Contraseña del usuario postgres: "

)


import django

django.setup()


from django.db import connection
from django.core.management import call_command


# ==========================================
# VERIFICAR BASE DE DATOS Y USUARIO
# ==========================================

try:

    with connection.cursor() as cursor:

        cursor.execute("""

            SELECT

                current_database(),

                current_user,

                current_schema()

        """)

        base_datos, usuario, esquema = cursor.fetchone()


    print("=" * 60)

    print("BASE DE DATOS:", base_datos)

    print("USUARIO:", usuario)

    print("ESQUEMA:", esquema)

    print("=" * 60)


    if base_datos != "dashboard_db":

        raise RuntimeError(
            "Base de datos incorrecta."
        )


    if usuario != "postgres":

        raise RuntimeError(
            "Usuario de migracion incorrecto."
        )


    if esquema != "plataforma":

        raise RuntimeError(
            "Esquema de PostgreSQL incorrecto."
        )


    # ======================================
    # MOSTRAR PLAN DE MIGRACION
    # ======================================

    call_command(

        "migrate",

        "accesos_denuncias",

        plan=True

    )


    confirmacion = input(

        "¿Aplicar el plan de migracion? (SI/NO): "

    ).strip().upper()


    if confirmacion != "SI":

        print("MIGRACION CANCELADA.")

    else:

        # ==================================
        # EJECUTAR MIGRACION
        # ==================================

        call_command(

            "migrate",

            "accesos_denuncias",

            interactive=False

        )


        print("=" * 60)

        print("MIGRACION FINALIZADA CORRECTAMENTE")

        print("=" * 60)


finally:

    connection.close()