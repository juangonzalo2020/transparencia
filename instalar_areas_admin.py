#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Integra el catálogo de áreas administrativas sin cambiar las denuncias."""
import argparse
from datetime import datetime
from getpass import getpass
import os
from pathlib import Path
import shutil
import sys
from uuid import UUID

URL = "https://sitpreco.s2plus.admin.transparencia.gob.bo/backend/api/system/areas"
TABLA = "sitpreco.areas_admin"
HELPER = Path("dashboards/modulos/denuncias_admin/parametros_admin.py")
PLANTILLA = Path("templates/dashboards/denuncias_admin/detalle_modal.html")
CAMPOS = ("id_area_registradora", "id_area_actual_asignada")
NUEVOS = ("area_registradora_nombre", "area_asignada_nombre")
FUNCION = '''

def enriquecer_areas_admin(general):
    campos = {
        "id_area_registradora": "area_registradora_nombre",
        "id_area_actual_asignada": "area_asignada_nombre",
    }
    ids = {uuid_valido(general.get(campo)) for campo in campos}
    ids.discard(None)
    catalogo = {}
    if ids:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT id, nombre FROM sitpreco.areas_admin WHERE id = ANY(%s::uuid[])",
                [list(ids)],
            )
            catalogo = {uuid_valido(i): n for i, n in cursor.fetchall()}
    for campo, destino in campos.items():
        valor = general.get(campo)
        general[destino] = (
            catalogo.get(uuid_valido(valor), "Área no identificada")
            if valor else "—"
        )
'''


def exigir(valor, mensaje):
    if not valor:
        raise RuntimeError(mensaje)


def iniciar(admin=False):
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    from django.conf import settings
    lectura = settings.DATABASES["default"]["USER"]
    escritura = settings.DATABASES["denuncias_sync"]["USER"]
    exigir(lectura and escritura and lectura != escritura and
           "postgres" not in (lectura, escritura), "Roles de aplicacion no diferenciados.")
    if admin:
        settings.DATABASES["default"]["USER"] = "postgres"
        settings.DATABASES["default"]["PASSWORD"] = getpass("Password de PostgreSQL: ")
    import django
    django.setup()
    return lectura, escritura


def crear():
    lectura, escritura = iniciar(True)
    from django.db import connection, transaction
    from psycopg import sql
    with transaction.atomic():
        with connection.cursor() as c:
            c.execute("SELECT current_database(), current_user")
            exigir(c.fetchone() == ("dashboard_db", "postgres"), "Conexion incorrecta.")
            c.execute("SELECT to_regclass(%s)", [TABLA])
            exigir(c.fetchone()[0] is None, "El catalogo ya existe. No se sobrescribe.")
            c.execute("""CREATE TABLE sitpreco.areas_admin (
                id uuid PRIMARY KEY,
                nombre text NOT NULL CHECK (btrim(nombre) <> ''),
                sigla text,
                estado text,
                fecha_actualizacion timestamptz NOT NULL DEFAULT now()
            )""")
            c.execute("REVOKE ALL ON sitpreco.areas_admin FROM PUBLIC")
            c.execute(sql.SQL("GRANT SELECT ON sitpreco.areas_admin TO {}").format(sql.Identifier(lectura)))
            c.execute(sql.SQL("GRANT SELECT,INSERT,UPDATE ON sitpreco.areas_admin TO {}").format(sql.Identifier(escritura)))
    print("CATALOGO CREADO:", TABLA)


def texto(valor):
    if valor is None:
        return None
    exigir(isinstance(valor, str), "Campo de area no valido.")
    return " ".join(valor.split()) or None


def preparar(registro):
    exigir(isinstance(registro, dict), "Area no valida.")
    i = UUID(str(registro["id"]))
    nombre = texto(registro.get("nombre"))
    exigir(bool(nombre), "Area sin nombre.")
    return (i,nombre,texto(registro.get("sigla")),texto(registro.get("estado")))


def sincronizar_areas_admin(token, permitir_parcial=False):
    """Puede llamarse con el token ya disponible desde un sincronizador Django."""
    import requests
    from django.db import connections, transaction
    db = connections["denuncias_sync"]
    def referencias(cursor):
        resultado = {}
        for campo in CAMPOS:
            cursor.execute(f"SELECT {campo},COUNT(*) FROM sitpreco.denuncias_administrativas "
                           f"WHERE {campo} IS NOT NULL GROUP BY 1")
            resultado[campo] = {UUID(str(i)):n for i,n in cursor.fetchall()}
        return resultado
    with db.cursor() as c:
        c.execute("SELECT current_database(),current_user")
        exigir(c.fetchone()==("dashboard_db",db.settings_dict["USER"]), "Conexion incorrecta.")
        c.execute(f"SELECT id FROM {TABLA}")
        historicas = {UUID(str(x[0])) for x in c.fetchall()}
        refs = referencias(c)
    objetivos = set().union(*(set(x) for x in refs.values()))
    catalogo = {}
    with requests.Session() as s:
        s.headers.update({"Authorization":f"Bearer {token}", "Accept":"application/json"})
        pagina=1
        total=None
        while True:
            r=s.get(URL,params={"limit":50,"page":pagina},
                    timeout=90,allow_redirects=False)
            exigir(r.status_code==200, f"Error HTTP catalogo: {r.status_code}")
            datos=r.json()["datos"]
            n=int(datos["count"]); filas=datos["rows"]
            exigir(n>0 and isinstance(filas,list) and bool(filas),"Catalogo vacio o incorrecto.")
            if total is None:
                total=n
            exigir(n==total,"El total cambio durante la descarga.")
            for fila in filas:
                v=preparar(fila)
                exigir(v[0] not in catalogo,"Area repetida.")
                catalogo[v[0]]=v
            exigir(len(catalogo)<=total,"Cantidad supera el total informado.")
            print("PAGINA:",pagina,"AREAS ACUMULADAS:",len(catalogo),flush=True)
            if len(catalogo)==total:
                break
            # Pagina corta antes del total: no se considera una carga completa.
            exigir(pagina < (total+49)//50,"Descarga general incompleta.")
            pagina+=1
        print("AREAS API:",total)
        for i in sorted(objetivos-set(catalogo),key=str):
            r=s.get(f"{URL}/{i}",timeout=60,allow_redirects=False)
            if r.status_code in (404,410) or (r.status_code==400 and permitir_parcial):
                print("CONSULTA INDIVIDUAL NO DISPONIBLE: HTTP",r.status_code)
                continue
            exigir(r.status_code==200,f"Error HTTP individual: {r.status_code}")
            v=preparar(r.json()["datos"])
            exigir(v[0]==i,"UUID individual incorrecto.")
            catalogo[i]=v
    with transaction.atomic(using="denuncias_sync"):
        with db.cursor() as c:
            # El mismo bloqueo que utiliza la importacion de denuncias.
            c.execute("SELECT pg_try_advisory_xact_lock(hashtext(%s)::bigint)",["sitpreco.denuncias_administrativas"])
            exigir(c.fetchone()[0],"Sincronizacion de denuncias en curso.")
            c.execute("SELECT pg_try_advisory_xact_lock(hashtext(%s)::bigint)",[TABLA])
            exigir(c.fetchone()[0],"Actualizacion de areas en curso.")
            exigir(referencias(c)==refs,"Las denuncias cambiaron durante la descarga.")
            c.execute(f"SELECT id FROM {TABLA}")
            historicas = {UUID(str(x[0])) for x in c.fetchall()}
            disponibles=historicas|set(catalogo)
            faltantes=objetivos-disponibles
            for campo, conteos in refs.items():
                total_refs=sum(conteos.values())
                reconocidos=sum(n for i,n in conteos.items() if i in disponibles)
                print(campo,"REGISTRADOS:",total_refs,"IDENTIFICADOS:",reconocidos,
                      "SIN IDENTIFICAR:",total_refs-reconocidos)
            print("AREAS DISTINTAS PENDIENTES:",len(faltantes))
            exigir(not faltantes or permitir_parcial,
                   "Hay areas no identificadas. No se modifico PostgreSQL.")
            c.executemany(f"""INSERT INTO {TABLA} (id,nombre,sigla,estado)
                VALUES (%s,%s,%s,%s)
                ON CONFLICT (id) DO UPDATE SET nombre=EXCLUDED.nombre,
                  sigla=EXCLUDED.sigla,estado=EXCLUDED.estado,fecha_actualizacion=now()
            """,list(catalogo.values()))
    print("AREAS ACTUALIZADAS:",len(catalogo))
    print("No se eliminaron areas historicas ni se modificaron denuncias.")
    return {"actualizadas":len(catalogo),"faltantes":len(faltantes)}


def cambios_codigo():
    s=HELPER.read_text(encoding="utf-8-sig")
    exigir("def enriquecer_ficha_parametros(ficha):" in s and "def uuid_valido(" in s,
           "Modulo de parametros no compatible.")
    exigir("enriquecer_areas_admin" not in s,"Areas ya incorporadas.")
    exigir(s.count("    return ficha")==1,"Retorno de ficha no compatible.")
    s=s.replace("    return ficha","    enriquecer_areas_admin(general)\n    return ficha")+FUNCION
    compile(s,str(HELPER),"exec")
    t=PLANTILLA.read_text(encoding="utf-8-sig")
    for campo,nuevo,antes,despues in zip(CAMPOS,NUEVOS,
            ("Identificador de área registradora","Identificador de área asignada"),
            ("Área registradora","Área asignada")):
        a="ficha.general."+campo+"|"; b="ficha.general."+nuevo+"|"
        exigir(t.count(a)==1 and t.count(antes)==1,"Plantilla no compatible: "+campo)
        t=t.replace(a,b).replace(antes,despues)
    return {HELPER:s,PLANTILLA:t}


def aplicar():
    cambios=cambios_codigo()
    iniciar()
    from django.db import connection
    from django.template import engines
    engines["django"].from_string(cambios[PLANTILLA])
    with connection.cursor() as c:
        c.execute("SELECT current_database()")
        exigir(c.fetchone()[0]=="dashboard_db","Base incorrecta.")
        c.execute(f"SELECT COUNT(*) FROM {TABLA}")
        exigir(c.fetchone()[0]>0,"Catalogo vacio.")
    respaldo=Path.home()/"Respaldos_Codigo_PlataformaBI"/("areas_admin_"+datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
    for p in cambios:
        d=respaldo/p; d.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(p,d)
    try:
        for p,s in cambios.items():
            p.write_text(s,encoding="utf-8")
    except Exception:
        for p in cambios:
            shutil.copy2(respaldo/p,p)
        raise
    print("CODIGO ACTUALIZADO. RESPALDO:",respaldo)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    modos=parser.add_mutually_exclusive_group(required=True)
    for modo in ("verificar","crear","sincronizar","aplicar"):
        modos.add_argument("--"+modo,action="store_true")
    parser.add_argument("--permitir-parcial",action="store_true")
    parser.add_argument("--token-stdin",action="store_true")
    args=parser.parse_args()
    exigir(Path("manage.py").is_file(),"Ejecute desde la raiz de plataforma_bi.")
    if args.verificar:
        cambios_codigo()
        print("VERSION COMPATIBLE. Sin cambios.")
    elif args.crear:
        crear()
    elif args.aplicar:
        aplicar()
    else:
        iniciar()
        token=(sys.stdin.readline(16385) if args.token_stdin else getpass("Bearer Token SITPRECO ADMIN: ")).strip()
        if token.lower().startswith("bearer "):
            token=token[7:].strip()
        exigir(token and len(token)<=16384 and not any(x.isspace() for x in token),"Token incorrecto.")
        sincronizar_areas_admin(token,args.permitir_parcial)


if __name__=="__main__":
    try:
        main()
    except RuntimeError as e:
        print("CANCELADO:",e)
        sys.exit(1)
    except Exception as e:
        print("ERROR:",type(e).__name__)
        sys.exit(1)
