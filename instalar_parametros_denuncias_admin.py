#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Catálogo de parámetros administrativos y etiquetas de la ficha SITPRECO.
No toca las denuncias originales ni las vistas de seguridad.
"""
import argparse
import ast
from collections import Counter
from datetime import datetime
from getpass import getpass
import os
from pathlib import Path
import shutil
import sys

TABLA = "sitpreco.catalogo_parametros_admin"
CONSULTA = "dashboards/modulos/denuncias_admin/consultas_restringidas.py"
PLANTILLA = "templates/dashboards/denuncias_admin/detalle_modal.html"
NUEVO = "dashboards/modulos/denuncias_admin/parametros_admin.py"

FILAS = [('7f295982-6e6c-4424-b1f5-26c2dd21d5f2',
  'TIPO_DOCUMENTO',
  'CIEXT',
  'CEDULA DE IDENTIDAD DE EXTRANJERO',
  None,
  'ACTIVO'),
 ('1d1866c6-4cc6-4957-a308-8638b8560355', 'TIPO_DOCUMENTO', 'CI', 'CEDULA DE IDENTIDAD', None, 'ACTIVO'),
 ('37f9091a-86ee-4431-97b5-4e97917d14c6', 'TIPO_DOCUMENTO', 'PAS', 'PASAPORTE', None, 'ACTIVO'),
 ('112e1cde-0ac1-465a-aa5e-64d7e2f6ae42',
  'TIPO_DOCUMENTO',
  'NIT',
  'NUMERO DE IDENTIFICACION TRIBUTARIO',
  None,
  'ACTIVO'),
 ('83cf2636-ce74-4ef4-ab17-04c68d8fd89c',
  'TIPO_DOCUMENTO',
  'NITE',
  'NUMERO DE IDENTIFICACION TRIBUTARIA EXTRANJERA',
  None,
  'ACTIVO'),
 ('0a6fd518-bbe1-4779-a410-d49122043b15', 'FORMA_PRESENTACION_DENUNCIA', 'FPD-v', 'VERBAL', None, 'ACTIVO'),
 ('0a6fd518-bbe1-4779-a410-d49122043b17', 'FORMA_PRESENTACION_DENUNCIA', 'FPD-E', 'ESCRITA', None, 'ACTIVO'),
 ('329f34a1-1604-481f-9e68-20d7cedc923d', 'FORMA_PRESENTACION_DENUNCIA', 'FPD-L', 'EN LINEA', None, 'ACTIVO'),
 ('0a6fd518-bbe1-4779-a410-d49122043b18', 'FORMA_RECEPCION_DENUNCIA', 'FRD-D', 'DENUNCIA', None, 'ACTIVO'),
 ('0a6fd518-bbe1-4779-a410-d49122043b19', 'FORMA_RECEPCION_DENUNCIA', 'FRD-O', 'DE OFICIO', None, 'ACTIVO'),
 ('329f34a1-1604-481f-9e68-20d7cedc924d', 'FORMA_RECEPCION_DENUNCIA', 'FRD-L', 'EN LINEA', None, 'ACTIVO'),
 ('fa7eaada-745b-4c4a-a493-12ee328bf695', 'TIPO_ENTIDAD', 'TE-1', 'CENTRAL', None, 'ACTIVO'),
 ('fa7eaada-745b-4c4a-a493-12ee328bf696', 'TIPO_ENTIDAD', 'TE-2', 'DEPARTAMENTAL', None, 'ACTIVO'),
 ('fa7eaada-745b-4c4a-a493-12ee328bf697', 'TIPO_ENTIDAD', 'TE-3', 'MUNICIPAL', None, 'ACTIVO'),
 ('fa7eaada-745b-4c4a-a493-12ee328bf698', 'TIPO_ENTIDAD', 'TE-4', 'DESCENTRALIZADA', None, 'ACTIVO'),
 ('fa7eaada-745b-4c4a-a493-12ee328bf699', 'TIPO_ENTIDAD', 'TE-5', 'INTITUCION ESTATAL', None, 'ACTIVO'),
 ('fa7eaada-745b-4c4a-a493-12ee328bf691', 'TIPO_ENTIDAD', 'TE-6', 'EMPRESA PUBLICA', None, 'ACTIVO'),
 ('fa7eaada-745b-4c4a-a493-12ee328bf692', 'TIPO_ENTIDAD', 'TE-7', 'EMPRESA MIXTA', None, 'ACTIVO'),
 ('fa7eaada-745b-4c4a-a493-12ee328bf369', 'TIPO_ENTIDAD', 'TE-8', 'UNIVERSIDAD', None, 'ACTIVO'),
 ('fa7eaada-745b-4c4a-a493-12ee328bf694', 'TIPO_ENTIDAD', 'TE-9', 'ETA', None, 'ACTIVO'),
 ('a044459d-ba7a-448c-acf5-dac8e2ffb388', 'TIPO_PARTICIPANTE', 'DNT', 'DENUNCIANTE', None, 'ACTIVO'),
 ('00f7ba7a-6954-4fa9-95dd-7a38e2409c5d', 'TIPO_PARTICIPANTE', 'DND', 'DENUNCIADO', None, 'ACTIVO'),
 ('0a6fd518-bbe1-4779-a410-d49122043b20', 'MONTO_DANO_ECONOMICO', 'MDE-1', 'MENOR A Bs. 3.000.000', None, 'ACTIVO'),
 ('0a6fd518-bbe1-4779-a410-d49122043b21',
  'MONTO_DANO_ECONOMICO',
  'MDE-2',
  'ENTRE Bs 3.000.000 y 7.000.000',
  None,
  'ACTIVO'),
 ('0a6fd518-bbe1-4779-a410-d49122043b22', 'MONTO_DANO_ECONOMICO', 'MDE-3', 'MAYOR A Bs 7.000.000', None, 'ACTIVO'),
 ('6e25c4bd-4a53-4a7b-92a3-356c220b1380',
  'TIPO_ACTO_CORRUPCION',
  'TAC-1',
  'GESTION DE DENUNCIAS POR POSIBLES ACTOS DE CORRUPCION AL INTERIOR DE SU ENTIDAD - UTLCC',
  None,
  'ACTIVO'),
 ('6e25c4bd-4a53-4a7b-92a3-356c220b1381',
  'TIPO_ACTO_CORRUPCION',
  'TAC-2',
  'NEGATIVA INJUSTIFICADA DE ACCESO A LA INFORMACIÓN - UTLCC',
  None,
  'ACTIVO'),
 ('6e25c4bd-4a53-4a7b-92a3-356c220b1382',
  'TIPO_ACTO_CORRUPCION',
  'TAC-3',
  'IRREGULARIDADES O FALSEDAD DE TÍTULOS, CERTIFICADOS ACADÉMICOS O PROFESIONALES - UTLCC',
  None,
  'ACTIVO'),
 ('6e25c4bd-4a53-4a7b-92a3-356c220b1383',
  'TIPO_ACTO_CORRUPCION',
  'TAC-4',
  'ACTOS DE CORRUPCIÓN EN PROCESOS DE CONTRATACIÓN EN CURSO - UTLCC',
  None,
  'ACTIVO'),
 ('6e25c4bd-4a53-4a7b-92a3-356c220b1384',
  'TIPO_ACTO_CORRUPCION',
  'TAC-5',
  'ACTO DE CORRUPCIÓN DE UNA MAE',
  None,
  'ACTIVO'),
 ('6e25c4bd-4a53-4a7b-92a3-356c220b1385',
  'TIPO_ACTO_CORRUPCION',
  'TAC-6',
  'ACTO DE CORRUPCIÓN DE UNA EX-MAE',
  None,
  'ACTIVO'),
 ('6e25c4bd-4a53-4a7b-92a3-356c220b1386',
  'TIPO_ACTO_CORRUPCION',
  'TAC-7',
  'ACTOS DE CORRUPCIÓN DE PERSONAL DE UNA UTLCC',
  None,
  'ACTIVO'),
 ('6e25c4bd-4a53-4a7b-92a3-356c220b1387',
  'TIPO_ACTO_CORRUPCION',
  'TAC-8',
  'POR ENRIQUECIMIENTO ILÍCITO Y LEGITIMACIÓN DE GANANCIAS ILÍCITAS',
  None,
  'ACTIVO'),
 ('6e25c4bd-4a53-4a7b-92a3-356c220b1388',
  'TIPO_ACTO_CORRUPCION',
  'TAC-9',
  'POR DAÑO ECONÓMICO AL ESTADO IGUAL O MAYOR A BS 7.000.000',
  None,
  'ACTIVO'),
 ('6e25c4bd-4a53-4a7b-92a3-356c220b1389',
  'TIPO_ACTO_CORRUPCION',
  'TAC-10',
  'A SOLICITUD DEL  PRESIDENTE DEL ESTADO PLURINACIONAL DE BOLIVIA',
  None,
  'ACTIVO'),
 ('6e25c4bd-4a53-4a7b-92a3-356c220b1390',
  'TIPO_ACTO_CORRUPCION',
  'TAC-11',
  'INVESTIGACION, SEGUIMIENTO Y MONITOREO DE HECHOS Y PROCESOS JUDICIALES CONTRA LA CORRUPCION Y FALTA DE '
  'TRANSPARENCIA',
  None,
  'ACTIVO'),
 ('c29b842f-9dba-4ca4-95e6-08aca34a2901', 'ESTADO_ADMISION', 'EA-1', 'PENDIENTE', None, 'INACTIVO'),
 ('c29b842f-9dba-4ca4-95e6-08aca34a2902', 'ESTADO_ADMISION', 'EA-1', 'ADMITIDO', None, 'ACTIVO'),
 ('c29b842f-9dba-4ca4-95e6-08aca34a2903', 'ESTADO_ADMISION', 'EA-1', 'RECHAZADO', None, 'ACTIVO'),
 ('c29b842f-9dba-4ca4-95e6-08aca34a2904', 'ESTADO_ADMISION', 'EA-1', 'PARA REMISION A OTRA ENTIDAD', None, 'ACTIVO'),
 ('c29b842f-9dba-4ca4-95e6-08aca34a2905', 'ESTADO_ADMISION', 'EA-1', 'ADMITIDO EN PARTE', None, 'ACTIVO'),
 ('c29b842f-9dba-4ca4-95e6-08aca34a2906',
  'ESTADO_ASIGNACION_DENUNCIA',
  'EAD-1',
  'ACTUALMENTE ASIGNADO',
  None,
  'ACTIVO'),
 ('c29b842f-9dba-4ca4-95e6-08aca34a2907',
  'ESTADO_ASIGNACION_DENUNCIA',
  'EAD-1',
  'REASIGNADO A OTRO USUARIO',
  None,
  'ACTIVO'),
 ('c29b842f-9dba-4ca4-95e6-08aca34a2917', 'ESTADO_DENUNCIA', 'ED-1', 'NUEVO', None, 'ACTIVO'),
 ('c29b842f-9dba-4ca4-95e6-08aca34a2908', 'ESTADO_DENUNCIA', 'ED-1', 'ABIERTO', None, 'ACTIVO'),
 ('c29b842f-9dba-4ca4-95e6-08aca34a2909', 'ESTADO_DENUNCIA', 'ED-1', 'CERRADO', None, 'ACTIVO'),
 ('c29b842f-9dba-4ca4-95e6-08aca34a2910', 'ESTADO_DENUNCIA', 'ED-1', 'ANULADO', None, 'ACTIVO'),
 ('c29b842f-9dba-4ca4-95e6-08aca34a2911', 'ESTADO_DENUNCIA', 'ED-1', 'ACUMULADO', None, 'ACTIVO'),
 ('c29b842f-9dba-4ca4-95e6-08aca34a2918', 'ESTADO_DENUNCIA', 'ED-1', 'ARCHIVADO', None, 'ACTIVO'),
 ('955b29b5-72fd-4357-b837-955ddcc222a1', 'ESTADO_INVESTIGACION', 'EI-1', 'INICIO DE INVESTIGACION', None, 'ACTIVO'),
 ('955b29b5-72fd-4357-b837-955ddcc222a2', 'ESTADO_INVESTIGACION', 'EI-2', 'PREPARACION DEL INFORME', None, 'ACTIVO'),
 ('955b29b5-72fd-4357-b837-955ddcc222a3', 'ESTADO_INVESTIGACION', 'EI-3', 'REVISION DEL INFORME', None, 'ACTIVO'),
 ('955b29b5-72fd-4357-b837-955ddcc222a4', 'ESTADO_INVESTIGACION', 'EI-4', 'APROBACION DEL INFORME', None, 'ACTIVO'),
 ('18699510-efe8-4d96-8fa1-d64cdc8e3eb7',
  'TIPO_ACTO_CORRUPCION',
  'TAC-7',
  'PRESUNTOS HECHOS DE CORRUPCIÓN POR UN SERVIDOR PÙBLICO',
  ' ',
  'ACTIVO'),
 ('e6bc781f-aa19-406c-a8d8-8d6655c29c1e',
  'SITUACION_JURIDICA_DENUNCIADO',
  'SJD-001',
  'Libertad Irrestricta (LI)',
  None,
  'ACTIVO'),
 ('cddb678f-3ac3-43b2-9e26-e8c693ff1dfc',
  'SITUACION_JURIDICA_DENUNCIADO',
  'SJD-002',
  'Detención Preventiva (DP)',
  None,
  'ACTIVO'),
 ('78050f02-4b35-4add-946c-fd24efa30b7f',
  'SITUACION_JURIDICA_DENUNCIADO',
  'SJD-003',
  'Detención Domiciliaria (DD)',
  None,
  'ACTIVO'),
 ('93416526-6130-4d55-8780-58cbe4dfb5ba',
  'SITUACION_JURIDICA_DENUNCIADO',
  'SJD-004',
  'DD con salida Laboral',
  None,
  'ACTIVO'),
 ('febba417-cdce-424b-8668-d5e85486f0cc',
  'SITUACION_JURIDICA_DENUNCIADO',
  'SJD-005',
  'DD sin salida Laboral',
  None,
  'ACTIVO'),
 ('d81db892-4fe9-441c-80af-01ec40a9fc8e',
  'SITUACION_JURIDICA_DENUNCIADO',
  'SJD-006',
  'sentencia condenatoria',
  None,
  'ACTIVO'),
 ('7236cfcc-2524-40ac-8af5-27c0e1e7dfcc',
  'SITUACION_JURIDICA_DENUNCIADO',
  'SJD-007',
  'sentencia absolutoria',
  None,
  'ACTIVO'),
 ('f2fe0575-735e-4d62-b124-a619baf64dc2',
  'TIPO_ACTO_CORRUPCION',
  'TAC-12',
  'OTROS - UTLCC',
  'TIPO_ACTO_CORRUPCION_OTROS_UTLCC',
  'ACTIVO')]

CODIGO_HELPER = '"""Etiquetas de los parametros de SITPRECO en fichas ya autorizadas."""\nfrom uuid import UUID\n\nfrom django.db import connection\n\n\nMAPA_GENERAL = {\n    "id_forma_recepcion": ("FORMA_RECEPCION_DENUNCIA", "forma_recepcion_nombre", None),\n    "id_forma_presentacion": ("FORMA_PRESENTACION_DENUNCIA", "forma_presentacion_nombre", None),\n    "id_estado": ("ESTADO_DENUNCIA", "estado_nombre_catalogo", "estado"),\n    "id_estado_admision": ("ESTADO_ADMISION", "estado_admision_nombre_catalogo", "estado_admision"),\n    "id_estado_investigacion": ("ESTADO_INVESTIGACION", "estado_investigacion_nombre_catalogo", "estado_investigacion"),\n}\nDENUNCIANTE = UUID("a044459d-ba7a-448c-acf5-dac8e2ffb388")\nDENUNCIADO = UUID("00f7ba7a-6954-4fa9-95dd-7a38e2409c5d")\n\n\ndef uuid_valido(valor):\n    try:\n        return UUID(str(valor))\n    except (ValueError, TypeError, AttributeError):\n        return None\n\n\ndef enriquecer_ficha_parametros(ficha):\n    # Se usa exclusivamente lo que ya devolvieron las consultas autorizadas.\n    # La consulta siguiente no accede a participantes ni denuncias.\n    general = ficha["general"]\n    participantes = ficha["participantes"]\n    actos = ficha["actos"]\n    ids = {\n        uuid_valido(general.get(campo)) or uuid_valido(general.get(respaldo))\n        for campo, (_, _, respaldo) in MAPA_GENERAL.items()\n    }\n    ids.update(uuid_valido(p.get("id_tipo_participante")) for p in participantes)\n    ids.update(uuid_valido(a.get("id_acto")) for a in actos)\n    ids.discard(None)\n    catalogo = {}\n    if ids:\n        with connection.cursor() as c:\n            c.execute(\n                "SELECT id, grupo, nombre FROM sitpreco.catalogo_parametros_admin "\n                "WHERE id = ANY(%s::uuid[])",\n                [list(ids)],\n            )\n            catalogo = {(uuid_valido(i), g): n for i, g, n in c.fetchall()}\n\n    def etiqueta(valor, grupo, respaldo=None):\n        nombre = catalogo.get((uuid_valido(valor), grupo))\n        if nombre:\n            return nombre\n        if respaldo and not uuid_valido(respaldo):\n            return respaldo\n        return "Parámetro no identificado" if valor or respaldo else "Sin información"\n\n    for campo, (grupo, destino, respaldo) in MAPA_GENERAL.items():\n        general[destino] = etiqueta(\n            general.get(campo) or (general.get(respaldo) if respaldo else None),\n            grupo, general.get(respaldo) if respaldo else None\n        )\n\n    grupos = [\n        {"titulo": "Denunciantes", "personas": []},\n        {"titulo": "Denunciados", "personas": []},\n        {"titulo": "Otros participantes / no clasificados", "personas": []},\n    ]\n    for persona in participantes:\n        valor = persona.get("id_tipo_participante")\n        persona["tipo_participante_nombre"] = etiqueta(valor, "TIPO_PARTICIPANTE")\n        identificador = uuid_valido(valor)\n        indice = 0 if identificador == DENUNCIANTE else 1 if identificador == DENUNCIADO else 2\n        grupos[indice]["personas"].append(persona)\n    ficha["grupos_participantes"] = [g for g in grupos if g["personas"]]\n    for acto in actos:\n        acto["tipo_acto_nombre"] = etiqueta(acto.get("id_acto"), "TIPO_ACTO_CORRUPCION")\n    return ficha\n'


def exigir(condicion, mensaje):
    if not condicion:
        raise RuntimeError(mensaje)


def cambiar(s, antes, despues, cantidad=1):
    exigir(s.count(antes)==cantidad, "Version no compatible: "+antes[:100])
    return s.replace(antes, despues)


def editar_consulta(s):
    exigir("enriquecer_ficha_parametros" not in s, "Consulta ya modificada.")
    arbol = ast.parse(s)
    funciones = [n for n in arbol.body if isinstance(n, ast.FunctionDef) and n.name=="obtener_ficha_denuncia"]
    exigir(len(funciones)==1, "No se encontro obtener_ficha_denuncia.")
    retornos = [n for n in ast.walk(funciones[0]) if isinstance(n, ast.Return)
                and isinstance(n.value,ast.Name) and n.value.id=="ficha"]
    exigir(len(retornos)==2, "Retornos distintos en la ficha.")
    # No se alteran consultas, perfiles, permisos, filtros ni conexiones existentes.
    s = cambiar(s, "from .consultas import (", "from .parametros_admin import enriquecer_ficha_parametros\n\nfrom .consultas import (")
    return cambiar(s,"return ficha","return enriquecer_ficha_parametros(ficha)",2)


def editar_plantilla(s):
    for campo,nuevo in (
        ("estado","estado_nombre_catalogo"),
        ("estado_admision","estado_admision_nombre_catalogo"),
        ("estado_investigacion","estado_investigacion_nombre_catalogo"),
        ("id_forma_recepcion","forma_recepcion_nombre"),
        ("id_forma_presentacion","forma_presentacion_nombre"),
    ):
        s=cambiar(s,"ficha.general."+campo+"|","ficha.general."+nuevo+"|")
    for a,b in (
        ("Identificador de forma de recepción","Forma de recepción"),
        ("Identificador de forma de presentación","Forma de presentación"),
        ("Identificador del tipo de participante","Tipo de participante"),
        ("persona.id_tipo_participante|","persona.tipo_participante_nombre|"),
        ("Identificador del acto","Tipo de acto"),
        ("acto.id_acto|","acto.tipo_acto_nombre|"),
    ):
        s=cambiar(s,a,b)
    s=cambiar(s,"{% for persona in ficha.participantes %}",
        """{% for grupo in ficha.grupos_participantes %}
                <h4 style="margin:16px 0 10px;color:#303030">
                    {{ grupo.titulo }} ({{ grupo.personas|length }})
                </h4>
                {% for persona in grupo.personas %}""")
    marca="            {% empty %}\n\n                <div class=\"da-ficha-texto\">\n\n                    No existen participantes disponibles"
    s=cambiar(s,marca,"                {% endfor %}\n\n"+marca)
    return s


def preparar_codigo(aplicar):
    exigir(not Path(NUEVO).exists(), "El modulo de parametros ya existe.")
    cambios = {}
    for nombre, editor in [(CONSULTA,editar_consulta),(PLANTILLA,editar_plantilla)]:
        ruta=Path(nombre)
        exigir(ruta.is_file(),"Falta "+nombre)
        cambios[nombre]=editor(ruta.read_text(encoding="utf-8-sig"))
        print("VERSION COMPATIBLE:",nombre)
    cambios[NUEVO]=CODIGO_HELPER
    for nombre,fuente in cambios.items():
        if nombre.endswith(".py"):
            compile(fuente,nombre,"exec")
    if not aplicar:
        print("VERIFICACION CORRECTA. Sin cambios en codigo ni base de datos.")
        return
    # No se toca el codigo si el catalogo no esta disponible.
    verificar_catalogo()
    respaldo=Path.home()/"Respaldos_Codigo_PlataformaBI"/(
        "parametros_admin_"+datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    )
    respaldo.mkdir(parents=True,exist_ok=False)
    for nombre in (CONSULTA,PLANTILLA):
        destino=respaldo/nombre
        destino.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(nombre,destino)
    escritos=[]
    try:
        for nombre,fuente in cambios.items():
            escritos.append(nombre)
            Path(nombre).write_text(fuente,encoding="utf-8")
    except Exception:
        for nombre in escritos:
            if (respaldo/nombre).is_file():
                shutil.copy2(respaldo/nombre,nombre)
            else:
                Path(nombre).unlink(missing_ok=True)
        raise
    print("CODIGO ACTUALIZADO. RESPALDO:",respaldo)


CAMPOS = [
    ("sitpreco","denuncias_administrativas","id_forma_recepcion","FORMA_RECEPCION_DENUNCIA"),
    ("sitpreco","denuncias_administrativas","id_forma_presentacion","FORMA_PRESENTACION_DENUNCIA"),
    ("sitpreco","denuncias_administrativas","id_estado","ESTADO_DENUNCIA"),
    ("sitpreco","denuncias_administrativas","id_estado_admision","ESTADO_ADMISION"),
    ("sitpreco","denuncias_administrativas","id_estado_investigacion","ESTADO_INVESTIGACION"),
    ("sitpreco_admin_privado","participantes","id_tipo_participante","TIPO_PARTICIPANTE"),
    ("sitpreco_admin_privado","actos","id_acto","TIPO_ACTO_CORRUPCION"),
]


def django_configurar(admin=False):
    os.environ.setdefault("DJANGO_SETTINGS_MODULE","config.settings")
    from django.conf import settings
    rol = settings.DATABASES["default"]["USER"]
    if admin:
        settings.DATABASES["default"]["USER"]="postgres"
        settings.DATABASES["default"]["PASSWORD"]=getpass("Password de PostgreSQL: ")
    import django
    django.setup()
    return rol


def importar_catalogo():
    rol=django_configurar(admin=True)
    from django.db import connection,transaction
    from psycopg import sql
    with transaction.atomic():
        with connection.cursor() as c:
            c.execute("SELECT current_database(),current_user")
            exigir(c.fetchone()==("dashboard_db","postgres"),"Conexion incorrecta.")
            c.execute("SELECT to_regclass(%s)",[TABLA])
            exigir(c.fetchone()[0] is None,"El catalogo ya existe; no se sobrescribira.")
            c.execute("""
                CREATE TABLE sitpreco.catalogo_parametros_admin (
                    id uuid PRIMARY KEY,
                    grupo text NOT NULL,
                    codigo text,
                    nombre text NOT NULL,
                    descripcion text,
                    estado text,
                    fecha_importacion timestamptz NOT NULL DEFAULT now()
                )
            """)
            c.executemany("""
                INSERT INTO sitpreco.catalogo_parametros_admin
                (id,grupo,codigo,nombre,descripcion,estado)
                VALUES (%s,%s,%s,%s,%s,%s)
            """,FILAS)
            c.execute("REVOKE ALL ON sitpreco.catalogo_parametros_admin FROM PUBLIC")
            c.execute(sql.SQL("GRANT SELECT ON sitpreco.catalogo_parametros_admin TO {}").format(sql.Identifier(rol)))
            c.execute("SELECT COUNT(*) FROM sitpreco.catalogo_parametros_admin")
            exigir(c.fetchone()[0]==len(FILAS),"Cantidad de parametros incorrecta.")
            c.execute("SELECT has_table_privilege(%s,%s,%s)",[rol,TABLA,"SELECT"])
            exigir(c.fetchone()[0],"La aplicacion no puede leer el catalogo.")
            # Solo conteos agregados; nunca se imprime informacion de denuncias o personas.
            print("COBERTURA DE PARAMETROS: TOTAL / CON ID / COINCIDENTES")
            for esquema,tabla,campo,grupo in CAMPOS:
                q=sql.SQL("""
                    SELECT COUNT(*),COUNT(t.{campo}),COUNT(p.id)
                    FROM {tabla} t
                    LEFT JOIN sitpreco.catalogo_parametros_admin p
                      ON p.id=t.{campo} AND p.grupo=%s
                """).format(tabla=sql.Identifier(esquema,tabla),campo=sql.Identifier(campo))
                c.execute(q,[grupo])
                total,con_id,coincidentes=c.fetchone()
                print(campo,total,con_id,coincidentes,"SIN COINCIDENCIA:",con_id-coincidentes)
    print("CATALOGO IMPORTADO:",len(FILAS),"PARAMETROS.")
    print("No se modificaron denuncias ni permisos de consulta integral.")


def verificar_catalogo():
    django_configurar()
    from django.db import connection
    with connection.cursor() as c:
        c.execute("SELECT current_database()")
        exigir(c.fetchone()[0]=="dashboard_db","Base incorrecta.")
        c.execute("SELECT grupo,COUNT(*) FROM sitpreco.catalogo_parametros_admin GROUP BY grupo")
        grupos=dict(c.fetchall())
        requeridos=Counter(row[1] for row in FILAS)
        exigir(all(grupos.get(k,0)>=n for k,n in requeridos.items()),"Catalogo incompleto.")
        c.execute("SELECT id,nombre FROM sitpreco.catalogo_parametros_admin WHERE grupo=%s",["TIPO_PARTICIPANTE"])
        valores={str(i):n for i,n in c.fetchall()}
        exigir(valores.get("a044459d-ba7a-448c-acf5-dac8e2ffb388")=="DENUNCIANTE"
                and valores.get("00f7ba7a-6954-4fa9-95dd-7a38e2409c5d")=="DENUNCIADO",
                "Tipos de participantes incorrectos.")
    print("CATALOGO LEGIBLE POR DJANGO. Grupos:",len(grupos),"Total:",sum(grupos.values()))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    opciones=parser.add_mutually_exclusive_group(required=True)
    opciones.add_argument("--verificar",action="store_true")
    opciones.add_argument("--importar",action="store_true")
    opciones.add_argument("--verificar-catalogo",action="store_true")
    opciones.add_argument("--aplicar",action="store_true")
    args=parser.parse_args()
    exigir(Path("manage.py").is_file(),"Ejecute desde la raiz de plataforma_bi.")
    if args.verificar:
        preparar_codigo(False)
    elif args.importar:
        importar_catalogo()
    elif args.verificar_catalogo:
        verificar_catalogo()
    else:
        preparar_codigo(True)
    return 0


if __name__=="__main__":
    try:
        sys.exit(main())
    except RuntimeError as error:
        print("CANCELADO:",error)
        sys.exit(1)
    except Exception as error:
        print("ERROR:",type(error).__name__)
        # No se imprimen contrasenas ni valores de denuncias.
        sys.exit(1)
