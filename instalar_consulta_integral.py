#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Instalador de consulta integral de denuncias administrativas.
No modifica denuncias originales ni las vistas restringidas.
Ejecutar desde la raiz de plataforma_bi con el venv activo.
"""
import argparse
import ast
from datetime import datetime
from getpass import getpass
from pathlib import Path
import os
import re
import shutil
import sys

ROL = "app_bi_denuncias_integral"
ESQUEMA = "sitpreco_admin_privado"
MARCAS = {
    "v_denuncias_texto_autorizado": "v_denuncias_texto_integral",
    "v_denuncias_ficha": "v_denuncias_ficha_integral",
    "v_participantes_busqueda": "v_participantes_busqueda_integral",
    "v_participantes_ficha": "v_participantes_ficha_integral",
    "v_actos_ficha": "v_actos_ficha_integral",
    "v_presuntos_hechos_ficha": "v_presuntos_hechos_ficha_integral",
    "v_responsables_ficha": "v_responsables_ficha_integral",
}
VISTAS = {
    "v_denuncias_texto_integral": """
      SELECT d.id_denuncia, d.denominacion, d.hecho_denunciado
      FROM sitpreco_admin_privado.denuncias_detalle d
      JOIN sitpreco.denuncias_administrativas a ON a.id=d.id_denuncia
    """,
    "v_denuncias_ficha_integral": """
      SELECT d.id_denuncia, d.denominacion, d.hecho_denunciado,
             d.justificacion_siiarbe, d.hecho_generador_siiarbe,
             d.codigo_denuncia_linea
      FROM sitpreco_admin_privado.denuncias_detalle d
      JOIN sitpreco_admin_privado.v_denuncias_texto_integral t
        ON t.id_denuncia=d.id_denuncia
    """,
    "v_participantes_busqueda_integral": """
      SELECT p.id, p.id_denuncia, p.nombres, p.apellidos,
             TRIM(concat_ws(' ', p.nombres, p.apellidos)) AS nombre_completo
      FROM sitpreco_admin_privado.participantes p
      JOIN sitpreco_admin_privado.v_denuncias_texto_integral t
        ON t.id_denuncia=p.id_denuncia
    """,
    "v_participantes_ficha_integral": """
      SELECT p.id, p.id_denuncia, p.nombres, p.apellidos,
             p.numero_documento, p.telefono, p.celular,
             p.correo_electronico, p.direccion, p.cargo,
             p.calidad_persona, p.id_tipo_participante, p.id_entidad,
             e.nombre AS entidad
      FROM sitpreco_admin_privado.participantes p
      JOIN sitpreco_admin_privado.v_participantes_busqueda_integral b
        ON b.id_denuncia=p.id_denuncia AND b.id=p.id
      LEFT JOIN sitpreco.entidades_admin e ON e.id=p.id_entidad
    """,
    "v_actos_ficha_integral": """
      SELECT a.id, a.id_denuncia, a.id_acto, a.created_at, a.updated_at
      FROM sitpreco_admin_privado.actos a
      JOIN sitpreco_admin_privado.v_denuncias_texto_integral t
        ON t.id_denuncia=a.id_denuncia
    """,
    "v_presuntos_hechos_ficha_integral": """
      SELECT p.id_denuncia, p.orden, p.datos
      FROM sitpreco_admin_privado.presuntos_hechos p
      JOIN sitpreco_admin_privado.v_denuncias_texto_integral t
        ON t.id_denuncia=p.id_denuncia
    """,
    "v_responsables_ficha_integral": """
      SELECT d.id_denuncia, d.id_usuario_actual_asignado,
             d.user_created, d.user_updated
      FROM sitpreco_admin_privado.denuncias_detalle d
      JOIN sitpreco_admin_privado.v_denuncias_texto_integral t
        ON t.id_denuncia=d.id_denuncia
    """,
}
PRIVADAS = (
    "denuncias_detalle", "participantes", "actos", "presuntos_hechos"
)


def exigir(condicion, mensaje):
    if not condicion:
        raise RuntimeError(mensaje)


def sustituir(s, a, b, cantidad=1):
    exigir(s.count(a) == cantidad, "Version no compatible: " + a[:100])
    return s.replace(a, b)


def editar_modelos(s):
    # Solo el primer activo pertenece al modelo de permisos.
    objetivo = "    puede_ver_responsables = models.BooleanField("
    exigir(s.count(objetivo) == 1, "Modelo de permisos no compatible.")
    s = s.replace(objetivo, """    puede_ver_reservadas = models.BooleanField(
        default=False,
        verbose_name="Puede realizar consultas integrales",
        help_text="Incluye registros reservados, anónimos y eliminados dentro del alcance autorizado.",
    )


""" + objetivo, 1)
    objetivo = "            # VALIDAR ALCANCE"
    return sustituir(s, objetivo, """            models.CheckConstraint(
                condition=(
                    models.Q(puede_ver_reservadas=False)
                    | models.Q(puede_ver_detalle=True)
                ),
                name="da_integral_requiere_detalle",
            ),

""" + objetivo)


def editar_permisos(s):
    s = sustituir(s, "    puede_ver_responsables: bool",
                   "    puede_ver_responsables: bool\n\n    puede_ver_reservadas: bool = False")
    return sustituir(s,
        "        puede_ver_responsables=acceso.puede_ver_responsables,",
        """        puede_ver_responsables=acceso.puede_ver_responsables,

        puede_ver_reservadas=(
            acceso.puede_ver_reservadas and acceso.puede_ver_detalle
        ),""")


def editar_admin(s):
    s = sustituir(s, "from django.contrib import admin",
                   "from django.contrib import admin, forms")
    posicion = "@admin.register(AccesoDenunciasAdmin)"
    s = sustituir(s, posicion, '''class AccesoDenunciasIntegralForm(AccesoDenunciasAdminForm):
    class Meta(AccesoDenunciasAdminForm.Meta):
        campos_base = getattr(AccesoDenunciasAdminForm.Meta, "fields", None)
        fields = (
            tuple(campos_base) + ("puede_ver_reservadas",)
            if isinstance(campos_base, (tuple, list))
            and "puede_ver_reservadas" not in campos_base
            else campos_base
        )

    def clean(self):
        datos = super().clean()
        if datos is None:
            datos = self.cleaned_data
        if datos.get("puede_ver_reservadas") and not datos.get("puede_ver_detalle"):
            self.add_error("puede_ver_reservadas", "Requiere permiso de detalle.")
        return datos


''' + posicion)
    s = sustituir(s, "    form = AccesoDenunciasAdminForm",
                   "    form = AccesoDenunciasIntegralForm")
    s, n = re.subn(r'(?m)^( +)"puede_ver_responsables",\s*$', 
          lambda m: m[1]+'"puede_ver_responsables",\n\n'+m[1]+'"puede_ver_reservadas",\n',s)
    exigir(n == 3, "Configuracion de admin no compatible.")
    s = sustituir(s, '"el acceso a identidades reservadas."',
        '"el acceso a identidades reservadas. La consulta integral requiere autorización explícita."')
    s = sustituir(s, 'f"| Activo: {acceso.activo}"',
        'f"| Activo: {acceso.activo} | Integral: {acceso.puede_ver_reservadas}"')
    return sustituir(s,'"permiso_contactos": acceso.puede_ver_contactos,',
        '"permiso_contactos": acceso.puede_ver_contactos,\n\n                    "permiso_integral": acceso.puede_ver_reservadas,')


def editar_consultas(s):
    arbol = ast.parse(s)
    esperados = {"obtener_listado_restringido": 2, "buscar_participantes": 1,
                 "obtener_ficha_denuncia": 6}
    inserciones = []
    lineas = s.splitlines(keepends=True)
    posiciones = [0]
    for linea in lineas:
        posiciones.append(posiciones[-1] + len(linea))
    for func in arbol.body:
        if not isinstance(func, ast.FunctionDef):
            continue
        llamadas = [n for n in ast.walk(func)
                    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                    and n.func.id == "ejecutar_consulta_restringida"]
        exigir(len(llamadas) == esperados.get(func.name,0),
               "Llamadas de consulta distintas en " + func.name)
        for n in llamadas:
            exigir(len(n.args)==2 and not n.keywords, "Firma de consulta distinta.")
            # Insertar antes de la linea de cierre, conservando la indentacion.
            cierre = n.end_lineno - 1
            linea = lineas[cierre]
            exigir(linea.lstrip().startswith(")"), "Cierre de consulta no compatible.")
            indent = linea[:len(linea)-len(linea.lstrip())] + "    "
            anterior = posiciones[cierre]
            # Insertar coma despues del ultimo argumento, si no existe.
            ultimo = n.args[-1]
            linea_arg = lineas[ultimo.end_lineno-1]
            pos_arg = posiciones[ultimo.end_lineno-1] + len(
                linea_arg.encode("utf-8")[:ultimo.end_col_offset].decode("utf-8")
            )
            exigir(not s[pos_arg:anterior].strip() or s[pos_arg:anterior].strip()==",",
                   "Argumento final no compatible.")
            if s[pos_arg:anterior].strip() != ",":
                inserciones.append((pos_arg, ","))
            inserciones.append((anterior, indent+"perfil=perfil,\n"))
    exigir(len([x for x in inserciones if "perfil=" in x[1]])==9,
           "No se localizaron las nueve consultas.")
    for i, texto in sorted(inserciones, reverse=True):
        s = s[:i]+texto+s[i:]
    a = "def ejecutar_consulta_restringida(sql, parametros):\n\n    with connections[CONEXION].cursor() as cursor:"
    b = """def ejecutar_consulta_restringida(sql, parametros, *, perfil=None):

    conexion = CONEXION

    if (
        isinstance(perfil, PerfilAccesoDenuncias)
        and perfil.puede_ver_detalle
        and perfil.puede_ver_reservadas
    ):
        if "denuncias_integral" not in connections:
            raise PermissionDenied("Consulta integral no configurada.")
        conexion = "denuncias_integral"
        # Solo se sustituyen nombres de vistas constantes, nunca parámetros.
        vistas = """ + repr(MARCAS) + """
        for restringida, integral in vistas.items():
            sql = sql.replace(
                "sitpreco_admin_privado." + restringida,
                "sitpreco_admin_privado." + integral,
            )

    with connections[conexion].cursor() as cursor:"""
    return sustituir(s,a,b)


def editar_settings(s):
    exigir("SITPRECO_INTEGRAL_DB_PASSWORD" not in s and
           "denuncias_integral" not in s, "Configuracion integral ya existente.")
    return s.rstrip()+'''

# === Conexion exclusiva de lectura integral de denuncias ===
import os as _os_integral
from copy import deepcopy as _copiar_integral

_password_integral = _os_integral.environ.get("SITPRECO_INTEGRAL_DB_PASSWORD", "")
if _password_integral:
    DATABASES["denuncias_integral"] = _copiar_integral(DATABASES["denuncias_detalle"])
    DATABASES["denuncias_integral"].update({
        "USER": "app_bi_denuncias_integral",
        "PASSWORD": _password_integral,
        "CONN_MAX_AGE": 0,
    })
    DATABASES["denuncias_integral"].get("OPTIONS", {}).pop("assume_role", None)
del _password_integral
'''


EDICIONES = {
    "accesos_denuncias/models.py": editar_modelos,
    "accesos_denuncias/permisos.py": editar_permisos,
    "accesos_denuncias/admin.py": editar_admin,
    "dashboards/modulos/denuncias_admin/consultas_restringidas.py": editar_consultas,
    "config/settings.py": editar_settings,
}


def editar_codigo(aplicar):
    cambios = {}
    for nombre, editor in EDICIONES.items():
        ruta = Path(nombre)
        exigir(ruta.is_file(), "Falta " + nombre)
        original = ruta.read_text(encoding="utf-8-sig")
        nuevo = editor(original)
        compile(nuevo, nombre, "exec")
        cambios[nombre] = nuevo
        print("VERSION COMPATIBLE:", nombre)
    if not aplicar:
        print("VERIFICACION CORRECTA. No se modificaron archivos ni PostgreSQL.")
        return
    respaldo = Path.home() / "Respaldos_Codigo_PlataformaBI" / (
        "consulta_integral_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    )
    respaldo.mkdir(parents=True,exist_ok=False)
    for nombre in cambios:
        destino = respaldo / nombre
        destino.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(nombre,destino)
    escritos = []
    try:
        for nombre, nuevo in cambios.items():
            escritos.append(nombre)
            Path(nombre).write_text(nuevo,encoding="utf-8")
    except Exception:
        for nombre in escritos:
            shutil.copy2(respaldo/nombre,nombre)
        raise
    print("CODIGO ACTUALIZADO. RESPALDO:",respaldo)
    print("No se modifico PostgreSQL.")


def preparar_django(admin=False):
    os.environ.setdefault("DJANGO_SETTINGS_MODULE","config.settings")
    from django.conf import settings
    roles_anteriores = [
        settings.DATABASES["default"]["USER"],
        settings.DATABASES["denuncias_detalle"]["USER"],
    ]
    if admin:
        settings.DATABASES["default"]["USER"] = "postgres"
        settings.DATABASES["default"]["PASSWORD"] = getpass("Password de PostgreSQL: ")
    import django
    django.setup()
    return roles_anteriores


def crear_vistas():
    roles = preparar_django(admin=True)
    from django.db import connection, transaction
    from psycopg import sql
    backups = {}
    with transaction.atomic():
        with connection.cursor() as c:
            c.execute("SELECT current_database(), current_user")
            exigir(c.fetchone()==("dashboard_db","postgres"), "Conexion administrativa incorrecta.")
            c.execute("SELECT 1 FROM pg_roles WHERE rolname=%s",[ROL])
            exigir(c.fetchone() is None, "El rol integral ya existe. No se sobrescribira.")
            for vieja in MARCAS:
                c.execute("SELECT pg_get_viewdef(%s::regclass,true)",[ESQUEMA+"."+vieja])
                backups[vieja] = c.fetchone()[0]
            for nueva in VISTAS:
                c.execute("SELECT to_regclass(%s)",[ESQUEMA+"."+nueva])
                exigir(c.fetchone()[0] is None, "Vista integral ya existente: "+nueva)

            respaldo = Path.home() / "Respaldos_Codigo_PlataformaBI" / (
                "vistas_denuncias_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            )
            respaldo.mkdir(parents=True,exist_ok=False)
            (respaldo/"vistas_originales.sql").write_text(
                "\n\n".join("CREATE OR REPLACE VIEW "+ESQUEMA+"."+k+" AS\n"+v.rstrip(";")+";" for k,v in backups.items()),
                encoding="utf-8"
            )
            c.execute(sql.SQL("CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS PASSWORD NULL").format(sql.Identifier(ROL)))
            c.execute(sql.SQL("GRANT CONNECT ON DATABASE dashboard_db TO {}").format(sql.Identifier(ROL)))
            c.execute(sql.SQL("GRANT USAGE ON SCHEMA sitpreco, sitpreco_admin_privado TO {}").format(sql.Identifier(ROL)))
            c.execute(sql.SQL("GRANT SELECT ON sitpreco.v_denuncias_administrativas TO {}").format(sql.Identifier(ROL)))
            for nombre, consulta in VISTAS.items():
                objeto = sql.Identifier(ESQUEMA,nombre)
                # Las vistas tienen propietario administrativo, sin conceder
                # acceso directo a tablas ni privilegios de escritura al login.
                c.execute(sql.SQL("CREATE VIEW {} WITH (security_barrier=true) AS ").format(objeto)+sql.SQL(consulta))
                c.execute(sql.SQL("REVOKE ALL ON {} FROM PUBLIC").format(objeto))
                c.execute(sql.SQL("GRANT SELECT ON {} TO {}").format(objeto,sql.Identifier(ROL)))
                for rol in set(roles):
                    c.execute("SELECT has_table_privilege(%s,%s,%s)",[rol,ESQUEMA+"."+nombre,"SELECT"])
                    exigir(not c.fetchone()[0], "El rol ordinario tiene acceso integral por privilegios heredados. Cancelado.")
                c.execute("SELECT has_table_privilege(%s,%s,%s)",[ROL,ESQUEMA+"."+nombre,"INSERT,UPDATE,DELETE,TRUNCATE"])
                exigir(not c.fetchone()[0],"Privilegios de escritura inesperados.")
            for tabla in PRIVADAS:
                c.execute("SELECT has_table_privilege(%s,%s,%s)",
                          [ROL,ESQUEMA+"."+tabla,"SELECT,INSERT,UPDATE,DELETE,TRUNCATE"])
                exigir(not c.fetchone()[0],"El nuevo rol tiene acceso directo a tablas. Cancelado.")
            c.execute("SELECT has_schema_privilege(%s,%s,%s)",[ROL,ESQUEMA,"CREATE"])
            exigir(not c.fetchone()[0],"El nuevo rol tiene permiso CREATE en el esquema privado.")
            c.execute(sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(ROL)))
            c.execute("SELECT current_user")
            exigir(c.fetchone()[0]==ROL,"No se pudo validar el rol.")
            for nombre in VISTAS:
                c.execute(sql.SQL("SELECT COUNT(*) FROM {}").format(sql.Identifier(ESQUEMA,nombre)))
                print("VISTA VALIDADA:",nombre,c.fetchone()[0])
            c.execute("RESET ROLE")
            c.execute("SELECT COUNT(*) FROM sitpreco.denuncias_administrativas WHERE deleted_at IS NOT NULL")
            eliminadas_origen = c.fetchone()[0]
            c.execute("SELECT COUNT(*) FROM sitpreco.v_denuncias_administrativas WHERE deleted_at IS NOT NULL")
            eliminadas_vista = c.fetchone()[0]
            print("ELIMINADAS EN TABLA / VISTA GENERAL:",eliminadas_origen,eliminadas_vista)
            if eliminadas_origen != eliminadas_vista:
                print("AVISO: La vista general excluye registros eliminados; revisar el listado.")
    print("VISTAS Y ROL CREADOS. RESPALDO:",respaldo)
    print("Defina la contrasena del rol mediante psql \\password.")
    print("No se modificaron registros ni vistas originales.")


def verificar_conexion():
    preparar_django()
    from django.db import connections
    exigir("denuncias_integral" in connections,
           "Falta SITPRECO_INTEGRAL_DB_PASSWORD en el entorno de Django.")
    with connections["denuncias_integral"].cursor() as c:
        c.execute("SELECT current_database(),current_user")
        exigir(c.fetchone()==("dashboard_db",ROL),"Conexion integral incorrecta.")
        c.execute("SELECT COUNT(*) FROM sitpreco_admin_privado.v_denuncias_texto_integral WHERE id_denuncia=%s",
                  ["fffa283f-be1f-410a-b55b-4bd6d4cbd550"])
        print("DENUNCIA DE PRUEBA VISIBLE EN VISTA INTEGRAL:",c.fetchone()[0])
        for tabla in PRIVADAS:
            c.execute("SELECT has_table_privilege(current_user,%s,%s)",
                      [ESQUEMA+"."+tabla,"SELECT,INSERT,UPDATE,DELETE,TRUNCATE"])
            exigir(not c.fetchone()[0],"Permiso inesperado sobre tabla privada.")
    print("CONEXION INTEGRAL VERIFICADA. No se consultaron textos ni identidades.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    grupo = parser.add_mutually_exclusive_group(required=True)
    grupo.add_argument("--verificar",action="store_true")
    grupo.add_argument("--aplicar",action="store_true")
    grupo.add_argument("--crear-vistas",action="store_true")
    grupo.add_argument("--verificar-conexion",action="store_true")
    args = parser.parse_args()
    exigir(Path("manage.py").is_file(),"Ejecute desde la raiz de plataforma_bi.")
    if args.verificar or args.aplicar:
        editar_codigo(args.aplicar)
    elif args.crear_vistas:
        crear_vistas()
    else:
        verificar_conexion()


if __name__=="__main__":
    try:
        main()
    except RuntimeError as error:
        print("CANCELADO:",error)
        sys.exit(1)
    except Exception as error:
        # No imprimir DSN, contrasenas ni resultados privados de la base.
        print("ERROR:",type(error).__name__)
        print("Revise la conexion, permisos y versiones. No reintente si se desconoce el estado.")
        sys.exit(1)
