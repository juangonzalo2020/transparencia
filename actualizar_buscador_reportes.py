
from pathlib import Path
from datetime import datetime
import ast
import shutil


# ==========================================
# ARCHIVOS A MODIFICAR
# ==========================================

archivos = {

    "consultas": Path(
        "auditoria/consultas.py"
    ),

    "views": Path(
        "auditoria/views.py"
    ),

    "plantilla": Path(
        "templates/auditoria/inicio.html"
    ),

}

contenido = {

    nombre: ruta.read_text(
        encoding="utf-8-sig"
    )

    for nombre, ruta in archivos.items()

}


# ==========================================
# REEMPLAZO SEGURO
# ==========================================

def reemplazar(
    texto,
    anterior,
    nuevo,
    descripcion
):

    import re

    cantidad = texto.count(anterior)

    if cantidad == 1:

        return texto.replace(
            anterior,
            nuevo,
            1
        )

    if descripcion == "Informacion del periodo consultado":

        patron = (
            r'<div class="auditoria-periodo">'
            r'[\s\S]*?</div>'
        )

        coincidencias = list(
            re.finditer(patron, texto)
        )

        if len(coincidencias) != 1:

            raise RuntimeError(
                "No se encontro un periodo de auditoria unico."
            )

        reemplazo = (
            '<div class="auditoria-periodo">\n'
            + nuevo
            + '\n    </div>'
        )

        return re.sub(
            patron,
            lambda coincidencia: reemplazo,
            texto,
            count=1
        )

    raise RuntimeError(
        f"No se encontro el bloque: {descripcion}"
    )

# ==========================================
# 1. CONSULTAS.PY
# ==========================================

contenido["consultas"] = reemplazar(

    contenido["consultas"],

    "from ipaddress import ip_address",

    """from ipaddress import ip_address
from uuid import UUID""",

    "Importacion UUID"

)


# ==========================================
# VALIDACION DEL CODIGO
# ==========================================

contenido["consultas"] = reemplazar(

    contenido["consultas"],

    """    direccion_ip = obtener_texto(
        parametros, 'direccion_ip', 45
    )""",

    """    direccion_ip = obtener_texto(
        parametros, 'direccion_ip', 45
    )

    # ======================================
    # CODIGO DE SEGUIMIENTO DEL REPORTE
    # ======================================

    codigo_reporte = obtener_texto(

        parametros,

        'codigo_reporte',

        100

    ).upper()

    if codigo_reporte:

        try:

            if not codigo_reporte.startswith("REP-"):

                raise ValueError()

            identificador = UUID(
                codigo_reporte[4:]
            )

            codigo_normalizado = (
                "REP-" + str(identificador).upper()
            )

            if codigo_reporte != codigo_normalizado:

                raise ValueError()

            codigo_reporte = codigo_normalizado

        except (ValueError, TypeError):

            errores.append(

                'El codigo de seguimiento no es valido.'

            )""",

    "Validacion codigo de reporte"

)


# ==========================================
# INCORPORAR CODIGO EN FILTROS
# ==========================================

contenido["consultas"] = reemplazar(

    contenido["consultas"],

    """        'direccion_ip': direccion_ip,
        'errores': errores,""",

    """        'direccion_ip': direccion_ip,
        'codigo_reporte': codigo_reporte,
        'errores': errores,""",

    "Incorporacion del filtro"

)


# ==========================================
# BUSCAR REPORTE EN AUDITORIA
# ==========================================

contenido["consultas"] = reemplazar(

    contenido["consultas"],

    """    queryset = queryset.filter(
        fecha_evento__gte=fecha_inicio,
        fecha_evento__lt=fecha_fin
    )""",

    """    # ======================================
    # BUSQUEDA EXACTA DE REPORTES
    # ======================================

    if filtros.get('codigo_reporte'):

        codigo_reporte = filtros[
            'codigo_reporte'
        ]

        queryset = queryset.filter(

            accion__in=(

                EventoAuditoria.Accion.EXPORTACION_EXCEL,

                EventoAuditoria.Accion.EXPORTACION_PDF,

            ),

            descripcion__endswith=(
                " | " + codigo_reporte
            ),

        )

    else:

        queryset = queryset.filter(

            fecha_evento__gte=fecha_inicio,

            fecha_evento__lt=fecha_fin

        )""",

    "Busqueda exacta en auditoria"

)


# ==========================================
# 2. VIEWS.PY
# ==========================================

# Conservar codigo en los filtros,
# paginacion y consultas del historial.

contenido["views"] = reemplazar(

    contenido["views"],

    """    'rol',
    'direccion_ip',
)""",

    """    'rol',
    'direccion_ip',
    'codigo_reporte',
)""",

    "Filtros persistentes de auditoria"

)


# ==========================================
# 3. PLANTILLA DE AUDITORIA
# ==========================================

contenido["plantilla"] = reemplazar(

    contenido["plantilla"],

    """                <div class="auditoria-campo">

                    <label for="rol">Rol</label>""",

    """                <div class="auditoria-campo">

                    <label for="codigo_reporte">
                        C&oacute;digo de seguimiento
                    </label>

                    <input type="text"
                           id="codigo_reporte"
                           name="codigo_reporte"
                           maxlength="40"
                           value="{{ filtros.codigo_reporte }}"
                           placeholder="REP-..."
                           autocomplete="off">

                    <small>
                        Busca en todo el historial de reportes.
                    </small>

                </div>

                <div class="auditoria-campo">

                    <label for="rol">Rol</label>""",

    "Campo de busqueda en la plantilla"

)


# ==========================================
# MOSTRAR PERIODO DE CONSULTA
# ==========================================

contenido["plantilla"] = reemplazar(

    contenido["plantilla"],

    """        Periodo consultado:
        <strong>
            {{ filtros.fecha_desde|date:"d/m/Y" }}
            al
            {{ filtros.fecha_hasta|date:"d/m/Y" }}
        </strong>""",

    """        {% if filtros.codigo_reporte %}

            C&oacute;digo de reporte:

            <strong>
                {{ filtros.codigo_reporte }}
            </strong>

            <span>
                (B&uacute;squeda en todo el historial)
            </span>

        {% else %}

            Periodo consultado:

            <strong>
                {{ filtros.fecha_desde|date:"d/m/Y" }}
                al
                {{ filtros.fecha_hasta|date:"d/m/Y" }}
            </strong>

        {% endif %}""",

    "Informacion del periodo consultado"

)


# ==========================================
# 4. VERIFICAR SINTAXIS PYTHON
# ==========================================

for nombre in (
    "consultas",
    "views"
):

    ast.parse(

        contenido[nombre],

        filename=str(archivos[nombre])

    )

    print(

        f"SINTAXIS CORRECTA: {archivos[nombre]}"

    )


# ==========================================
# 5. CREAR COPIAS DE RESPALDO
# ==========================================

respaldo = Path(

    "respaldos_buscador_reportes"

) / datetime.now().strftime(

    "%Y%m%d_%H%M%S"

)

for ruta in archivos.values():

    destino = respaldo / ruta

    destino.parent.mkdir(

        parents=True,

        exist_ok=True

    )

    shutil.copy2(

        ruta,

        destino

    )


# ==========================================
# 6. GUARDAR ARCHIVOS
# ==========================================

try:

    for nombre, ruta in archivos.items():

        ruta.write_text(

            contenido[nombre],

            encoding="utf-8"

        )

        print(

            f"ACTUALIZADO: {ruta}"

        )

except Exception:

    for ruta in archivos.values():

        shutil.copy2(

            respaldo / ruta,

            ruta

        )

    raise


print()

print("=" * 60)

print("BUSCADOR DE REPORTES INCORPORADO CORRECTAMENTE")

print(f"RESPALDO: {respaldo}")

print("=" * 60)
