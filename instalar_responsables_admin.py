#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Catálogo mínimo de responsables SITPRECO ADMIN; no modifica denuncias."""
import argparse
from collections import Counter
from datetime import datetime
from getpass import getpass
from math import ceil
import os
from pathlib import Path
import shutil
import sys
import time
from uuid import UUID

URL = "https://sitpreco.s2plus.admin.transparencia.gob.bo/backend/api/system/usuarios"
SCHEMA = "sitpreco_admin_privado"
TABLE = SCHEMA + ".usuarios_responsables_admin"
SYNC = "denuncias_sync"
CONSULTA = Path("dashboards/modulos/denuncias_admin/consultas_restringidas.py")
PLANTILLA = Path("templates/dashboards/denuncias_admin/detalle_modal.html")
VISTAS = {
    "denuncias_detalle": ("v_responsables_ficha", "v_responsables_ficha_nombres"),
    "denuncias_integral": ("v_responsables_ficha_integral", "v_responsables_ficha_integral_nombres"),
}
CAMPOS = ("id_usuario_actual_asignado", "user_created", "user_updated")
COLUMNAS = ("nombre_asignado", "nombre_creador", "nombre_actualizador")


def exigir(ok, mensaje):
    if not ok:
        raise RuntimeError(mensaje)


def iniciar(admin=False):
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    from django.conf import settings
    roles = {k: settings.DATABASES[k]["USER"] for k in (SYNC, *VISTAS)}
    exigir(len(set(roles.values())) == 3, "Se esperaban tres roles diferenciados.")
    exigir("postgres" not in roles.values(), "Roles de aplicacion incorrectos.")
    if admin:
        settings.DATABASES["default"]["USER"] = "postgres"
        settings.DATABASES["default"]["PASSWORD"] = getpass("Password de PostgreSQL: ")
    import django
    django.setup()
    return roles


def crear():
    roles = iniciar(admin=True)
    from django.db import connection, transaction
    from psycopg import sql
    with transaction.atomic():
        with connection.cursor() as c:
            c.execute("SELECT current_database(),current_user")
            exigir(c.fetchone() == ("dashboard_db", "postgres"), "Conexion incorrecta.")
            c.execute("SELECT to_regclass(%s)", [TABLE])
            exigir(c.fetchone()[0] is None, "El catalogo ya existe; no se sobrescribira.")
            c.execute(f"""CREATE TABLE {TABLE} (
                id uuid PRIMARY KEY,
                nombre_completo text NOT NULL CHECK (btrim(nombre_completo) <> ''),
                usuario text,
                cargo text,
                estado text,
                fecha_actualizacion timestamptz NOT NULL DEFAULT now()
            )""")
            c.execute(f"REVOKE ALL ON {TABLE} FROM PUBLIC")
            c.execute(sql.SQL("GRANT SELECT, INSERT, UPDATE ON {} TO {}").format(
                sql.Identifier(SCHEMA, "usuarios_responsables_admin"), sql.Identifier(roles[SYNC])))
            for alias, (origen, destino) in VISTAS.items():
                c.execute("SELECT to_regclass(%s), to_regclass(%s)",
                          [SCHEMA+"."+origen, SCHEMA+"."+destino])
                original, nuevo = c.fetchone()
                exigir(original is not None and nuevo is None, "Vista no compatible: "+origen)
                # Las filas provienen exclusivamente de la vista previamente autorizada.
                # No se amplía su alcance ni se cambia la vista original.
                c.execute(sql.SQL("""
                    CREATE VIEW {} WITH (security_barrier=true) AS
                    SELECT r.id_denuncia, r.id_usuario_actual_asignado, r.user_created, r.user_updated,
                           a.nombre_completo AS nombre_asignado,
                           b.nombre_completo AS nombre_creador,
                           d.nombre_completo AS nombre_actualizador
                    FROM {} r
                    LEFT JOIN {} a ON a.id = r.id_usuario_actual_asignado
                    LEFT JOIN {} b ON b.id = r.user_created
                    LEFT JOIN {} d ON d.id = r.user_updated
                """).format(sql.Identifier(SCHEMA,destino),sql.Identifier(SCHEMA,origen),
                    *[sql.Identifier(SCHEMA,"usuarios_responsables_admin")]*3))
                objeto = sql.Identifier(SCHEMA,destino)
                c.execute(sql.SQL("REVOKE ALL ON {} FROM PUBLIC").format(objeto))
                c.execute(sql.SQL("GRANT SELECT ON {} TO {}").format(objeto,sql.Identifier(roles[alias])))
                c.execute(sql.SQL("SELECT (SELECT COUNT(*) FROM {})=(SELECT COUNT(*) FROM {})").format(
                    objeto,sql.Identifier(SCHEMA,origen)))
                exigir(c.fetchone()[0], "La vista no conserva las filas.")
                c.execute("SELECT has_table_privilege(%s,%s,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE')",
                          [roles[alias],TABLE])
                exigir(not c.fetchone()[0], "Un rol de lectura tiene acceso directo al catalogo.")
                print("VISTA VALIDADA:", destino)
            for alias, (_, destino) in VISTAS.items():
                otro = "denuncias_integral" if alias == "denuncias_detalle" else "denuncias_detalle"
                c.execute("SELECT has_table_privilege(%s,%s,'SELECT')",[roles[otro],SCHEMA+"."+destino])
                exigir(not c.fetchone()[0], "Permiso cruzado inesperado.")
    print("CATALOGO Y VISTAS CREADOS. Vistas originales intactas.")


def texto(v):
    if v is None:
        return None
    exigir(isinstance(v, str), "Campo de texto inesperado.")
    return " ".join(v.split()) or None


def preparar(registro):
    identificador = UUID(str(registro["id"]))
    persona = registro.get("persona") or {}
    exigir(isinstance(persona, dict), "Persona no valida.")
    nombre = " ".join(x for x in (
        texto(persona.get("nombres")), texto(persona.get("primerApellido")),
        texto(persona.get("segundoApellido"))) if x)
    if not nombre:
        return identificador, None
    return identificador, (identificador,nombre,texto(registro.get("usuario")),
        texto(registro.get("cargo")),texto(registro.get("estado")))


def recuperar(token, permitir_parcial=False, limite=1000):
    """Descarga general y consulta individual sólo para responsables ausentes."""
    import requests
    from django.db import connections, transaction
    db = connections[SYNC]
    referencias = {}
    with db.cursor() as c:
        c.execute("SELECT current_database(),current_user")
        exigir(c.fetchone() == ("dashboard_db", db.settings_dict["USER"]), "Conexion incorrecta.")
        c.execute(f"SELECT id FROM {TABLE} LIMIT 0")
        for campo in CAMPOS:
            c.execute(f"SELECT {campo}, COUNT(*) FROM {SCHEMA}.denuncias_detalle WHERE {campo} IS NOT NULL GROUP BY 1")
            referencias[campo] = {UUID(str(i)):n for i,n in c.fetchall()}
    objetivos = set().union(*(set(v) for v in referencias.values()))
    exigir(bool(objetivos), "No hay responsables registrados.")
    print("UUID DE RESPONSABLES DISTINTOS:",len(objetivos))
    encontrados = {}
    vistos = set()
    total = None
    pagina = 1
    with requests.Session() as sesion:
        sesion.headers.update({"Authorization":f"Bearer {token}","Accept":"application/json"})
        while True:
            r = sesion.get(URL,params={"limit":limite,"page":pagina,"order":"-createdAt"},
                           timeout=180,allow_redirects=False)
            exigir(r.status_code == 200, f"Error HTTP en listado: {r.status_code}")
            datos = r.json()["datos"]
            n = int(datos["count"]); registros = datos["rows"]
            exigir(isinstance(registros,list),"Formato inesperado.")
            if total is None:
                total = n
                exigir(total>0,"Catalogo vacio.")
                paginas = ceil(total/limite)
                exigir(total <= limite or len(registros)>=limite/2,"Limite de API inesperado.")
            exigir(n==total,"El total cambio durante la descarga.")
            exigir(bool(registros),"Pagina vacia.")
            for registro in registros:
                i = UUID(str(registro["id"]))
                exigir(i not in vistos,"UUID repetido; descarga cancelada.")
                vistos.add(i)
                if i in objetivos:
                    _, fila = preparar(registro)
                    if fila:
                        encontrados[i] = fila
            exigir(len(vistos)<=total,"Descarga supera el total.")
            if pagina % 10 == 0 or pagina == paginas:
                print(f"LISTADO: {pagina}/{paginas} | UUID: {len(vistos)} | RESPONSABLES: {len(encontrados)}",flush=True)
            if pagina >= paginas:
                break
            pagina += 1
        print("TOTAL API:",total,"UUID DESCARGADOS:",len(vistos),"DIFERENCIA:",total-len(vistos))
        faltan = sorted(objetivos-set(encontrados),key=str)
        print("CONSULTAS INDIVIDUALES NECESARIAS:",len(faltan),flush=True)
        estados = Counter()
        for j,i in enumerate(faltan,1):
            r = sesion.get(f"{URL}/{i}",timeout=60,allow_redirects=False)
            # No se intenta eludir autorizaciones ni límites del servidor.
            if r.status_code in (404,410) or (r.status_code == 400 and permitir_parcial):
                estados[r.status_code] += 1
            else:
                exigir(r.status_code == 200, f"Error HTTP individual: {r.status_code}")
                registro = r.json()["datos"]
                recibido,fila = preparar(registro)
                exigir(recibido==i,"UUID individual no coincide.")
                if fila:
                    encontrados[i]=fila
                    estados["recuperados"]+=1
                else:
                    estados["sin_nombre"]+=1
            time.sleep(0.15)
            if j%25==0 or j==len(faltan):
                print(f"INDIVIDUALES: {j}/{len(faltan)}",flush=True)
        print("RESULTADO INDIVIDUAL:",dict(estados))
    exigir(bool(encontrados),"No se recuperaron responsables.")
    with transaction.atomic(using=SYNC):
        with db.cursor() as c:
            c.execute("SELECT pg_try_advisory_xact_lock(hashtext(%s)::bigint)",[TABLE])
            exigir(c.fetchone()[0],"Existe otra actualizacion de responsables.")
            c.execute("SELECT pg_try_advisory_xact_lock(hashtext(%s)::bigint)",
                      ["sitpreco.denuncias_administrativas"])
            exigir(c.fetchone()[0],"Existe una sincronizacion de denuncias en curso.")
            # Revalidar el universo de referencias para detectar una carga concurrente.
            for campo in CAMPOS:
                c.execute(f"SELECT {campo}, COUNT(*) FROM {SCHEMA}.denuncias_detalle WHERE {campo} IS NOT NULL GROUP BY 1")
                exigir({UUID(str(i)):n for i,n in c.fetchall()}==referencias[campo],
                       "Las denuncias cambiaron durante la descarga. Repita despues de sincronizar.")
            c.execute(f"SELECT id FROM {TABLE}")
            existentes = {UUID(str(r[0])) for r in c.fetchall()}
            disponibles = existentes | set(encontrados)
            faltantes = objetivos-disponibles
            for campo, conteos in referencias.items():
                total_refs=sum(conteos.values())
                con_nombre=sum(n for i,n in conteos.items() if i in disponibles)
                print(campo, "REGISTRADOS:",total_refs,"IDENTIFICADOS:",con_nombre,
                      "SIN IDENTIFICAR:",total_refs-con_nombre)
            print("RESPONSABLES DISTINTOS NO IDENTIFICADOS:",len(faltantes))
            exigir(not faltantes or permitir_parcial,
                   "Cobertura parcial. No se modifico PostgreSQL; use --permitir-parcial solo si acepta los faltantes.")
            c.executemany(f"""INSERT INTO {TABLE}
                (id,nombre_completo,usuario,cargo,estado) VALUES (%s,%s,%s,%s,%s)
                ON CONFLICT (id) DO UPDATE SET
                  nombre_completo=EXCLUDED.nombre_completo,usuario=EXCLUDED.usuario,
                  cargo=EXCLUDED.cargo,estado=EXCLUDED.estado,fecha_actualizacion=now()
                """, list(encontrados.values()))
    print("RESPONSABLES ACTUALIZADOS:",len(encontrados))
    print("No se eliminaron usuarios historicos. No se almacenaron documentos ni contactos.")
    return {"actualizados":len(encontrados),"faltantes":len(faltantes),
            "listado_api":total,"listado_recibidos":len(vistos)}


def cambios_codigo():
    s = CONSULTA.read_text(encoding="utf-8-sig")
    a = "                user_updated\n\n            FROM\n\n                sitpreco_admin_privado.v_responsables_ficha\n"
    b = "                user_updated,\n                nombre_asignado,\n                nombre_creador,\n                nombre_actualizador\n            FROM\n                sitpreco_admin_privado.v_responsables_ficha_nombres\n"
    exigir(s.count(a)==1, "Consulta no compatible o ya actualizada.")
    # La sustitución de nombres de vistas para consulta integral sigue operativa:
    # v_responsables_ficha_nombres -> v_responsables_ficha_integral_nombres.
    exigir("'v_responsables_ficha': 'v_responsables_ficha_integral'" in s
           or '"v_responsables_ficha": "v_responsables_ficha_integral"' in s,
           "No se encontro el enrutamiento integral esperado.")
    s = s.replace(a,b)
    compile(s,str(CONSULTA),"exec")
    t = PLANTILLA.read_text(encoding="utf-8-sig")
    etiquetas = ("Identificador de usuario asignado","Identificador de usuario creador",
                 "Identificador de usuario que actualizó")
    nuevos = ("Funcionario asignado","Funcionario que registró","Funcionario que actualizó")
    for campo,col,antes,despues in zip(CAMPOS,COLUMNAS,etiquetas,nuevos):
        exigir(t.count(antes)==1,"Etiqueta no compatible.")
        t=t.replace(antes,despues)
        marca='{{ ficha.responsables.'+campo+'|default:"—" }}'
        reemplazo=('{% if ficha.responsables.'+campo+' %}'
            '{{ ficha.responsables.'+col+'|default:"Usuario no identificado" }}'
            '{% else %}—{% endif %}')
        exigir(t.count(marca)==1,"Campo de plantilla no compatible.")
        t=t.replace(marca,reemplazo)
    return {CONSULTA:s,PLANTILLA:t}


def aplicar():
    cambios=cambios_codigo()
    iniciar()
    from django.db import connections
    from django.template import engines
    engines["django"].from_string(cambios[PLANTILLA])
    for alias,(_,vista) in VISTAS.items():
        with connections[alias].cursor() as c:
            c.execute(f"SELECT nombre_asignado,nombre_creador,nombre_actualizador FROM {SCHEMA}.{vista} LIMIT 0")
    respaldo=Path.home()/"Respaldos_Codigo_PlataformaBI"/("responsables_admin_"+datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
    for p in cambios:
        destino=respaldo/p
        destino.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(p,destino)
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
    exigir(Path("manage.py").is_file(),"Ejecute desde la raiz del proyecto.")
    if args.verificar:
        cambios_codigo()
        print("VERSION COMPATIBLE. No se modifico codigo ni PostgreSQL.")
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
        recuperar(token,args.permitir_parcial)


if __name__=="__main__":
    try:
        main()
    except RuntimeError as e:
        print("CANCELADO:",e)
        sys.exit(1)
    except Exception as e:
        print("ERROR:",type(e).__name__)
        sys.exit(1)
