from io import BytesIO
from math import ceil
from uuid import uuid4
from xml.sax.saxutils import escape

from django.conf import settings
from django.contrib.staticfiles import finders
from django.http import (
    HttpResponse,
    HttpResponseBadRequest,
    HttpResponseForbidden,
)
from django.utils import timezone

from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from openpyxl import Workbook
from openpyxl.drawing.image import Image as ImagenExcel
from openpyxl.styles import (
    Font,
    PatternFill,
    Alignment,
    Border,
    Side,
)
from openpyxl.utils import get_column_letter
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    LongTable,
    TableStyle,
)

from dashboards.decorators import dashboard_requerido
from dashboards.models import Dashboard

from dashboards.permisos import (
    puede_ver_contactos_dashboard,
    puede_exportar_dashboard,
)

from auditoria.models import EventoAuditoria

from auditoria.servicios import (
    registrar_evento,
    ErrorAuditoriaObligatoria,
)

from .consultas import (
    obtener_indicadores,
    obtener_funcionarios,
    obtener_entidad_seleccionada,
)

from .views import (
    obtener_filtros,
    obtener_roles_disponibles,
)


# ==========================================
# CONFIGURACION GENERAL
# ==========================================

DORADO = "B8A15A"

OSCURO = "303030"

BLANCO = "FFFFFF"

VERDE = "16836B"

ROJO = "C62828"

MAXIMO_EXCEL = None

# Limite fisico de una hoja de Excel, descontando encabezado y pie.
MAXIMO_FILAS_EXCEL = 1048567

MAXIMO_PDF = 1000

TAMANO_LOTE = 5000


CONFIGURACION = {

    "publicos": {

        "codigo": "funcionarios-publicos",

        "titulo": "FUNCIONARIOS PÚBLICOS",

    },

    "financieros": {

        "codigo": "funcionarios-financieros",

        "titulo": "FUNCIONARIOS FINANCIEROS",

    },

}


# ==========================================
# FECHA DE GENERACION
# ==========================================

def obtener_fecha():

    fecha = timezone.now()

    if timezone.is_aware(fecha):

        fecha = timezone.localtime(fecha)

    return fecha


# ==========================================
# LOGOTIPO INSTITUCIONAL
# ==========================================

def obtener_logo():

    ruta = getattr(

        settings,

        "FUNCIONARIOS_LOGO_STATIC",

        "img/logo.png",

    )

    if not ruta:

        return None

    return finders.find(ruta)


# ==========================================
# LIMPIEZA DE TEXTO
# ==========================================

def texto(valor):

    if valor is None:

        return ""

    if isinstance(valor, (list, tuple)):

        valor = ", ".join(

            str(elemento)

            for elemento in valor

        )

    return ILLEGAL_CHARACTERS_RE.sub(

        "",

        str(valor)

    )


# ==========================================
# DEFINICION DE COLUMNAS
# ==========================================

def obtener_columnas(
    incluir_contactos,
    incluir_departamento=False
):

    columnas = [

        ("numero", "N.º", 7),

        ("nombre_completo", "Nombre completo", 42),

        (
            "usuario" if incluir_contactos
            else "usuario_restringido",
            "Usuario",
            18
        ),

        ("nombre_entidad", "Entidad", 55),

    ]

    if incluir_departamento:

        columnas.append(
            ("departamento", "Departamento", 30)
        )

    columnas.append(
        ("cargo", "Cargo", 40)
    )

    if incluir_contactos:

        columnas.extend([

            ("celular", "Celular", 18),

            (
                "correo_electronico",
                "Correo electrónico",
                36
            ),

        ])

    columnas.extend([

        ("roles", "Roles", 34),

        ("estado", "Estado", 14),

    ])

    return columnas
# ==========================================
# OBTENER TODOS LOS REGISTROS FILTRADOS
# ==========================================
def obtener_registros_exportacion(
    tipo,
    filtros,
    incluir_contactos,
    total
):

    registros = []

    identificadores = set()

    total_paginas = ceil(
        total / TAMANO_LOTE
    )

    for pagina in range(
        1,
        total_paginas + 1
    ):

        lote = obtener_funcionarios(
            tipo=tipo,
            pagina=pagina,
            limite=TAMANO_LOTE,
            incluir_contactos=incluir_contactos,
            para_exportacion=True,
            **filtros
        )

        for funcionario in lote:

            identificador = funcionario[
                "id_funcionario"
            ]

            if identificador in identificadores:

                raise ValueError(
                    "Se detectaron registros repetidos."
                )

            identificadores.add(
                identificador
            )

            registros.append(
                funcionario
            )

    if len(registros) != total:

        raise ValueError(
            "La cantidad de registros cambió durante la consulta."
        )

    return registros


# ==========================================
# GENERAR REPORTE EXCEL
# ==========================================

def generar_excel(
    titulo,
    registros,
    incluir_contactos,
    fecha,
    generado_por="",
    codigo_reporte=""
):

    import xlsxwriter

    incluir_departamento = bool(
        registros
        and "departamento" in registros[0]
    )

    columnas = obtener_columnas(
        incluir_contactos,
        incluir_departamento=incluir_departamento
    )

    cantidad_columnas = len(columnas)

    total_registros = len(registros)

    # Limite tecnico de una hoja Excel.
    # Se reservan filas para encabezado y auditoria.

    if total_registros > MAXIMO_FILAS_EXCEL:

        raise ValueError(
            "La cantidad de registros supera "
            "la capacidad de una hoja Excel."
        )

    archivo = BytesIO()

    with xlsxwriter.Workbook(
        archivo,
        {
            "constant_memory": True,
            "strings_to_formulas": False,
            "strings_to_urls": False,
        }
    ) as libro:

        hoja = libro.add_worksheet(
            "Funcionarios"
        )

        ultima_columna = cantidad_columnas - 1

        # ======================================
        # FORMATOS INSTITUCIONALES
        # ======================================

        formato_institucional = libro.add_format({
            "font_name": "Arial",
            "font_size": 11,
            "bold": True,
            "font_color": f"#{BLANCO}",
            "bg_color": f"#{OSCURO}",
            "align": "center",
            "valign": "vcenter",
        })

        formato_titulo = libro.add_format({
            "font_name": "Arial",
            "font_size": 14,
            "bold": True,
            "font_color": f"#{BLANCO}",
            "bg_color": f"#{OSCURO}",
            "align": "center",
            "valign": "vcenter",
        })

        formato_fecha = libro.add_format({
            "font_name": "Arial",
            "font_size": 11,
            "bold": True,
            "font_color": f"#{OSCURO}",
            "bg_color": "#F4F1E7",
            "align": "center",
            "valign": "vcenter",
        })

        formato_encabezado = libro.add_format({
            "font_name": "Arial",
            "font_size": 10,
            "bold": True,
            "font_color": f"#{BLANCO}",
            "bg_color": f"#{OSCURO}",
            "align": "center",
            "valign": "vcenter",
            "text_wrap": True,
            "bottom": 2,
            "bottom_color": f"#{DORADO}",
        })

        # ======================================
        # ENCABEZADOS INSTITUCIONALES
        # ======================================

        encabezados = [
            (
                "PRESIDENCIA DEL ESTADO "
                "PLURINACIONAL DE BOLIVIA",
                formato_institucional
            ),
            (
                "PLATAFORMA INSTITUCIONAL DE "
                "INTELIGENCIA DE NEGOCIOS",
                formato_institucional
            ),
            (
                titulo,
                formato_titulo
            ),
            (
                f"Fecha: {fecha:%d/%m/%Y %H:%M:%S}"
                f" | Total de registros: "
                f"{total_registros}",
                formato_fecha
            ),
        ]

        for fila, datos in enumerate(encabezados):

            contenido, formato = datos

            hoja.set_row(fila, 25)

            hoja.merge_range(
                fila,
                0,
                fila,
                ultima_columna,
                contenido,
                formato
            )

        # ======================================
        # LOGOTIPO INSTITUCIONAL
        # ======================================

        logo = obtener_logo()

        if logo:

            imagen = ImagenExcel(logo)

            escala = min(
                65 / imagen.width,
                65 / imagen.height
            )

            hoja.insert_image(
                "A1",
                str(logo),
                {
                    "x_scale": escala,
                    "y_scale": escala,
                    "x_offset": 4,
                    "y_offset": 4,
                }
            )

        # ======================================
        # ENCABEZADOS DE COLUMNAS
        # ======================================

        fila_encabezados = 5

        hoja.set_row(
            fila_encabezados,
            28
        )

        for indice, columna in enumerate(columnas):

            campo, encabezado, ancho = columna

            hoja.set_column(
                indice,
                indice,
                ancho
            )

            hoja.write_string(
                fila_encabezados,
                indice,
                encabezado,
                formato_encabezado
            )

        # ======================================
        # FORMATOS REUTILIZABLES
        # ======================================

        formatos = {}

        campos_centrados = {
            "numero",
            "usuario", "usuario_restringido",
            "celular",
            "estado",
        }

        def obtener_formato(campo, alternado, valor):

            color = OSCURO

            negrita = (
                campo == "nombre_completo"
            )

            if campo == "estado":

                negrita = True

                estado = valor.upper()

                if estado == "ACTIVO":
                    color = VERDE

                elif estado == "INACTIVO":
                    color = ROJO

            alineacion = (
                "center"
                if campo in campos_centrados
                else "left"
            )

            fondo = (
                "F5F5F5"
                if alternado
                else BLANCO
            )

            clave = (
                color,
                negrita,
                alineacion,
                fondo,
            )

            if clave not in formatos:

                formatos[clave] = libro.add_format({
                    "font_name": "Arial",
                    "font_size": 10,
                    "font_color": f"#{color}",
                    "bold": negrita,
                    "bg_color": f"#{fondo}",
                    "align": alineacion,
                    "valign": "vcenter",
                    "text_wrap": True,
                })

            return formatos[clave]

        # ======================================
        # ESCRITURA OPTIMIZADA DE REGISTROS
        # ======================================

        for numero, funcionario in enumerate(
            registros,
            start=1
        ):

            fila = fila_encabezados + numero

            alternado = numero % 2 == 0

            for indice, columna in enumerate(columnas):

                campo = columna[0]

                if campo == "numero":

                    formato = obtener_formato(
                        campo,
                        alternado,
                        str(numero)
                    )

                    hoja.write_number(
                        fila,
                        indice,
                        numero,
                        formato
                    )

                else:

                    valor = texto(
                        funcionario.get(campo)
                    )

                    formato = obtener_formato(
                        campo,
                        alternado,
                        valor
                    )

                    # Escribir como texto.
                    # Evita interpretacion de formulas
                    # y conserva ceros iniciales.

                    hoja.write_string(
                        fila,
                        indice,
                        valor,
                        formato
                    )

        # ======================================
        # CONFIGURACION DE LA HOJA
        # ======================================

        hoja.freeze_panes(6, 0)

        hoja.autofilter(
            fila_encabezados,
            0,
            fila_encabezados + total_registros,
            ultima_columna
        )

        hoja.hide_gridlines(2)

        hoja.repeat_rows(0, 5)

        hoja.set_landscape()

        hoja.set_paper(9)

        hoja.fit_to_pages(1, 0)

        hoja.center_horizontally()

        # ======================================
        # INFORMACION DE AUDITORIA
        # ======================================

        formato_auditoria = libro.add_format({
            "font_name": "Arial",
            "font_size": 8,
            "font_color": "#777777",
            "align": "left",
            "valign": "vcenter",
            "text_wrap": True,
        })

        formato_auditoria_borde = libro.add_format({
            "font_name": "Arial",
            "font_size": 8,
            "font_color": "#777777",
            "align": "left",
            "valign": "vcenter",
            "text_wrap": True,
            "top": 1,
            "top_color": f"#{DORADO}",
        })

        fila_informacion = (
            fila_encabezados
            + total_registros
            + 2
        )

        hoja.set_row(
            fila_informacion,
            20
        )

        hoja.merge_range(
            fila_informacion,
            0,
            fila_informacion,
            ultima_columna,
            (
                f"Generado por: {generado_por}"
                f" | {fecha:%d/%m/%Y %H:%M:%S}"
            ),
            formato_auditoria_borde
        )

        hoja.set_row(
            fila_informacion + 1,
            20
        )

        hoja.merge_range(
            fila_informacion + 1,
            0,
            fila_informacion + 1,
            ultima_columna,
            f"Codigo de seguimiento: {codigo_reporte}",
            formato_auditoria
        )

        # ======================================
        # PIE DE PAGINA PARA IMPRESION
        # ======================================

        usuario_impresion = generado_por

        if len(usuario_impresion) > 70:

            usuario_impresion = (
                usuario_impresion[:67] + "..."
            )

        usuario_impresion = (
            usuario_impresion.replace(
                "&",
                "&&"
            )
        )

        hoja.set_footer(
            f"&L&7Generado por: {usuario_impresion}"
            f" | {fecha:%d/%m/%Y %H:%M:%S}"
            f"\nCodigo: {codigo_reporte}"
            "&R&7Página &P de &N"
        )

    archivo.seek(0)

    return archivo.getvalue()


# ==========================================
# GENERAR REPORTE PDF
# ==========================================

def generar_pdf(
    titulo,
    registros,
    incluir_contactos,
    fecha,
    generado_por="",
    codigo_reporte=""
):

    incluir_departamento = bool(
        registros
        and "departamento" in registros[0]
    )

    archivo = BytesIO()

    documento = SimpleDocTemplate(

        archivo,

        pagesize=landscape(A4),

        leftMargin=24,

        rightMargin=24,

        topMargin=90,

        bottomMargin=54,

        title=titulo,

        author="Plataforma Institucional BI",

        subject="Reporte de funcionarios",

    )

    columnas = obtener_columnas(
        incluir_contactos,
        incluir_departamento=incluir_departamento
    )

    # ======================================
    # ESTILOS DEL PDF
    # ======================================

    estilo_encabezado = ParagraphStyle(

        name="Encabezado",

        fontName="Helvetica-Bold",

        fontSize=7.5,

        leading=9,

        textColor=colors.white,

        alignment=1,

    )

    estilo_celda = ParagraphStyle(

        name="Celda",

        fontName="Helvetica",

        fontSize=7,

        leading=9,

        textColor=colors.HexColor(

            "#303030"

        ),

        splitLongWords=True,

    )

    estilo_nombre = ParagraphStyle(

        name="Nombre",

        parent=estilo_celda,

        fontName="Helvetica-Bold",

    )

    estilo_centrado = ParagraphStyle(

        name="Centrado",

        parent=estilo_celda,

        alignment=1,

    )

    estilo_activo = ParagraphStyle(

        name="Activo",

        parent=estilo_centrado,

        fontName="Helvetica-Bold",

        textColor=colors.HexColor(

            "#16836B"

        ),

    )

    estilo_inactivo = ParagraphStyle(

        name="Inactivo",

        parent=estilo_centrado,

        fontName="Helvetica-Bold",

        textColor=colors.HexColor(

            "#C62828"

        ),

    )

    contenido = []

    # ======================================
    # ENCABEZADO DE LA TABLA
    # ======================================

    datos = [

        [

            Paragraph(

                escape(columna[1]),

                estilo_encabezado

            )

            for columna in columnas

        ]

    ]

    # ======================================
    # REGISTROS DE FUNCIONARIOS
    # ======================================

    for numero, funcionario in enumerate(

        registros,

        start=1

    ):

        fila = []

        for columna in columnas:

            campo = columna[0]

            valor = (

                str(numero)

                if campo == "numero"

                else texto(

                    funcionario.get(campo)

                )

            )

            estilo = estilo_celda

            if campo == "nombre_completo":

                estilo = estilo_nombre

            elif campo in (

                "numero",

                "usuario", "usuario_restringido",

                "celular",

            ):

                estilo = estilo_centrado

            elif campo == "estado":

                if valor.upper() == "ACTIVO":

                    estilo = estilo_activo

                elif valor.upper() == "INACTIVO":

                    estilo = estilo_inactivo

                else:

                    estilo = estilo_centrado

            fila.append(

                Paragraph(

                    escape(valor or "—"),

                    estilo

                )

            )

        datos.append(fila)

    # ======================================
    # ANCHO DE COLUMNAS DEL PDF
    # ======================================

    if incluir_contactos:

        proporciones = [

            28,

            142,

            44,

            150,

            122,

            62,

            126,

            69,

            42,

        ]

    else:

        proporciones = [

            30,

            160,

            50,

            180,

            175,

            139,

            60,

        ]

    if incluir_departamento:

        # Departamento se inserta despues de Entidad.
        proporciones.insert(4, 95)

    suma = sum(proporciones)

    # La caja de contenido de ReportLab tiene padding lateral.
    ancho_disponible = documento.width - 12

    anchos = [

        ancho_disponible * proporcion / suma

        for proporcion in proporciones

    ]

    # ======================================
    # TABLA MULTIPAGINA
    # ======================================

    tabla = LongTable(

        datos,

        colWidths=anchos,

        repeatRows=1,

        splitByRow=1,

    )

    tabla.setStyle(

        TableStyle([

            (

                "BACKGROUND",

                (0, 0),

                (-1, 0),

                colors.HexColor("#303030"),

            ),

            (

                "LINEBELOW",

                (0, 0),

                (-1, 0),

                2,

                colors.HexColor("#B8A15A"),

            ),

            (

                "ROWBACKGROUNDS",

                (0, 1),

                (-1, -1),

                [

                    colors.white,

                    colors.HexColor("#F5F5F5"),

                ],

            ),

            (

                "VALIGN",

                (0, 0),

                (-1, -1),

                "MIDDLE",

            ),

            (

                "BOTTOMPADDING",

                (0, 0),

                (-1, -1),

                7,

            ),

            (

                "TOPPADDING",

                (0, 0),

                (-1, -1),

                7,

            ),

            (

                "GRID",

                (0, 1),

                (-1, -1),

                0.25,

                colors.HexColor("#DDDDDD"),

            ),

        ])

    )

    contenido.append(

        Spacer(1, 5)

    )

    contenido.append(tabla)

    logo = obtener_logo()

    # ======================================
    # ENCABEZADO Y PIE DE PAGINA
    # ======================================

    def encabezado_pie(canvas, doc):

        ancho, alto = landscape(A4)

        canvas.saveState()

        # ==================================
        # LOGOTIPO INSTITUCIONAL PDF
        # ==================================

        if logo:

            canvas.drawImage(

                logo,

                28,

                alto - 65,

                width=48,

                height=48,

                preserveAspectRatio=True,

                mask="auto",

            )

        # ==================================
        # ENCABEZADO INSTITUCIONAL
        # ==================================

        canvas.setFillColor(

            colors.HexColor("#303030")

        )

        canvas.setFont(

            "Helvetica-Bold",

            12

        )

        canvas.drawCentredString(

            ancho / 2,

            alto - 25,

            "PRESIDENCIA DEL ESTADO PLURINACIONAL DE BOLIVIA"

        )

        canvas.setFont(

            "Helvetica",

            9

        )

        canvas.drawCentredString(

            ancho / 2,

            alto - 39,

            "PLATAFORMA INSTITUCIONAL DE INTELIGENCIA DE NEGOCIOS"

        )

        canvas.setFont(

            "Helvetica-Bold",

            13

        )

        canvas.drawCentredString(

            ancho / 2,

            alto - 57,

            titulo

        )

        # ==================================
        # FECHA Y CANTIDAD DE REGISTROS
        # ==================================

        canvas.setFont(

            "Helvetica",

            8

        )

        canvas.drawCentredString(

            ancho / 2,

            alto - 70,

            (

                f"Generado: {fecha:%d/%m/%Y %H:%M:%S}"

                f" | Total de registros: {len(registros)}"

            )

        )

        # ==================================
        # LINEA INSTITUCIONAL SUPERIOR
        # ==================================

        canvas.setStrokeColor(

            colors.HexColor("#B8A15A")

        )

        canvas.setLineWidth(1.5)

        canvas.line(

            24,

            alto - 80,

            ancho - 24,

            alto - 80

        )

        # ==================================
        # PIE DE PAGINA CON TRAZABILIDAD
        # ==================================

        canvas.setStrokeColor(
            colors.HexColor("#B8A15A")
        )

        canvas.setLineWidth(0.7)

        canvas.line(
            24,
            42,
            ancho - 24,
            42
        )

        canvas.setFillColor(
            colors.HexColor("#777777")
        )

        canvas.setFont(
            "Helvetica",
            7
        )

        nombre_visible = generado_por

        texto_usuario = (
            f"Generado por: {nombre_visible}"
            f" | {fecha:%d/%m/%Y %H:%M:%S}"
        )

        # Evitar que un nombre excesivamente largo
        # sobrepase el ancho del documento.

        while (
            canvas.stringWidth(
                texto_usuario,
                "Helvetica",
                7
            ) > ancho - 48
            and len(nombre_visible) > 3
        ):

            nombre_visible = nombre_visible[:-1]

            texto_usuario = (
                f"Generado por: {nombre_visible}..."
                f" | {fecha:%d/%m/%Y %H:%M:%S}"
            )

        canvas.drawString(
            24,
            29,
            texto_usuario
        )

        canvas.drawString(
            24,
            17,
            f"Codigo de seguimiento: {codigo_reporte}"
        )

        canvas.drawRightString(
            ancho - 24,
            17,
            f"Pagina {doc.page}"
        )

        canvas.restoreState()

    # ======================================
    # CONSTRUIR DOCUMENTO
    # ======================================

    documento.build(

        contenido,

        onFirstPage=encabezado_pie,

        onLaterPages=encabezado_pie,

    )

    archivo.seek(0)

    return archivo.getvalue()


# ==========================================
# PROCESAR SOLICITUD DE EXPORTACION
# ==========================================

def exportar_funcionarios(request, tipo):

    configuracion = CONFIGURACION[tipo]

    # ======================================
    # VERIFICAR PERMISOS
    # ======================================

    dashboard = Dashboard.objects.filter(

        codigo=configuracion["codigo"],

        activo=True,

    ).first()

    if (

        dashboard is None

        or not puede_exportar_dashboard(

            request.user,

            dashboard

        )

    ):

        return HttpResponseForbidden(

            "No tiene permiso para exportar este dashboard."

        )

    # ======================================
    # VALIDAR FORMATO
    # ======================================

    formato = request.POST.get(

        "formato",

        ""

    ).lower()

    if formato not in (

        "excel",

        "pdf",

    ):

        return HttpResponseBadRequest(

            "Formato de exportación no permitido."

        )

    # ======================================
    # VALIDAR CONSULTA PREVIA
    # ======================================

    if request.POST.get("consulta") != "1":

        return HttpResponseBadRequest(

            "Primero debe realizar una consulta."

        )

    filtros = obtener_filtros(

        request,

        tipo

    )

    # Evitar una exportacion mas amplia por un formulario antiguo
    # que no envie el nuevo filtro. Una seleccion vacia es valida.
    if tipo in ("publicos", "financieros") and "departamento" not in request.POST:

        return HttpResponseBadRequest(
            "Actualice el dashboard antes de exportar."
        )

    consulta_con_usuario = (

        request.POST.get("consulta_con_usuario") == "1"

    )

    if consulta_con_usuario != bool(

        filtros["usuario"]

    ):

        return HttpResponseBadRequest(

            "La consulta cambió. Actualice el dashboard."

        )

    # ======================================
    # VALIDAR ENTIDAD
    # ======================================

    if (

        request.POST.get("entidad_id")

        and not filtros["entidad_id"]

    ):

        return HttpResponseBadRequest(

            "Identificador de entidad incorrecto."

        )

    # ======================================
    # VALIDAR ESTADO
    # ======================================

    if (

        request.POST.get("estado")

        and not filtros["estado"]

    ):

        return HttpResponseBadRequest(

            "Estado incorrecto."

        )

    # ======================================
    # VALIDAR ROL
    # ======================================

    if filtros["rol"]:

        roles_disponibles = obtener_roles_disponibles(

            tipo

        )

        if filtros["rol"] not in roles_disponibles:

            return HttpResponseBadRequest(

                "El rol seleccionado no es válido."

            )

    # ======================================
    # VALIDAR ENTIDAD SELECCIONADA
    # ======================================

    if filtros["entidad_id"]:

        entidad = obtener_entidad_seleccionada(

            entidad_id=filtros["entidad_id"],

            tipo=tipo,

        )

        if not entidad:

            return HttpResponseBadRequest(

                "La entidad seleccionada no es válida."

            )

    # ======================================
    # RESTRINGIR EXPORTACION SIN FILTROS
    # ======================================

    if not any(filtros.values()):

        return HttpResponseBadRequest(

            "Debe seleccionar al menos un filtro."

        )

    # ======================================
    # PERMISOS DE CONTACTOS
    # ======================================

    incluir_contactos = puede_ver_contactos_dashboard(

        request.user,

        dashboard

    )

    # ======================================
    # OBTENER TOTAL DE REGISTROS
    # ======================================

    indicadores = obtener_indicadores(

        tipo,

        **filtros

    )

    total = int(

        indicadores.get(

            "total_funcionarios",

            0

        ) or 0

    )

    if total == 0:

        return HttpResponseBadRequest(

            "No existen registros para exportar."

        )

    # ======================================
    # CONTROL DEL LIMITE DE EXPORTACION
    # ======================================

    limite = (
        MAXIMO_EXCEL
        if formato == "excel"
        else MAXIMO_PDF
    )

    if limite is not None and total > limite:

        return HttpResponseBadRequest(
            f"La consulta contiene {total} registros. "
            f"El máximo permitido es {limite}. "
            "Seleccione filtros más específicos."
        )

    if formato == "excel" and total > MAXIMO_FILAS_EXCEL:

        return HttpResponseBadRequest(
            "La cantidad supera la capacidad de una hoja Excel. "
            "Seleccione filtros más específicos."
        )

    # ======================================
    # OBTENER REGISTROS
    # ======================================

    try:

        registros = obtener_registros_exportacion(

            tipo,

            filtros,

            incluir_contactos,

            total,

        )

    except ValueError:

        return HttpResponse(

            "Los resultados cambiaron durante la consulta. "

            "Actualice el dashboard e intente nuevamente.",

            status=409,

        )

    fecha = obtener_fecha()

    # ======================================
    # IDENTIFICACION DEL REPORTE
    # ======================================

    generado_por = (

        request.user.get_full_name().strip()

        or request.user.get_username()

    )

    generado_por = " ".join(
        texto(generado_por).split()
    )

    codigo_reporte = (

        "REP-" + str(uuid4()).upper()

    )

    nombre_base = (

        f"funcionarios_{tipo}_"

        f"{fecha:%Y%m%d_%H%M%S}"

    )

    # ======================================
    # EXPORTACION EXCEL
    # ======================================

    if formato == "excel":

        contenido = generar_excel(

            configuracion["titulo"],

            registros,

            incluir_contactos,

            fecha,

            generado_por=generado_por,

            codigo_reporte=codigo_reporte,

        )

        respuesta = HttpResponse(

            contenido,

            content_type=(

                "application/vnd.openxmlformats-"

                "officedocument.spreadsheetml.sheet"

            ),

        )

        nombre_archivo = (

            nombre_base + ".xlsx"

        )

        accion = (

            EventoAuditoria.Accion.EXPORTACION_EXCEL

        )

    # ======================================
    # EXPORTACION PDF
    # ======================================

    else:

        contenido = generar_pdf(

            configuracion["titulo"],

            registros,

            incluir_contactos,

            fecha,

            generado_por=generado_por,

            codigo_reporte=codigo_reporte,

        )

        respuesta = HttpResponse(

            contenido,

            content_type="application/pdf",

        )

        nombre_archivo = (

            nombre_base + ".pdf"

        )

        accion = (

            EventoAuditoria.Accion.EXPORTACION_PDF

        )

    # ======================================
    # CABECERAS DE DESCARGA
    # ======================================

    respuesta["Content-Disposition"] = (

        f'attachment; filename="{nombre_archivo}"'

    )

    respuesta["X-Content-Type-Options"] = "nosniff"

    respuesta["Cache-Control"] = (

        "private, no-store, no-cache, max-age=0"

    )

    # ======================================
    # REGISTRAR AUDITORIA OBLIGATORIA
    # ======================================

    try:

        registrar_evento(

            accion=accion,

            resultado=EventoAuditoria.Resultado.EXITOSO,

            request=request,

            modulo="dashboards",

            recurso=configuracion["codigo"],

            descripcion=(
                f"Exportación de funcionarios | {codigo_reporte}"
            ),

            detalles={

                "dashboard": configuracion["codigo"],

                "tipo": tipo,

                "formato": formato,

                "entidad_id": filtros["entidad_id"],

                "incluye_contactos": incluir_contactos,

                "codigo_reporte": codigo_reporte,

                "cantidad_registros": len(registros),

            },

            cantidad_registros=len(registros),

            codigo_http=200,

            obligatorio=True,

        )

    except ErrorAuditoriaObligatoria:

        return HttpResponse(

            "No fue posible registrar la auditoría de la exportación.",

            status=503,

        )

    return respuesta


# ==========================================
# EXPORTACION FUNCIONARIOS PUBLICOS
# ==========================================

@never_cache
@sensitive_post_parameters()
@require_POST
@csrf_protect
@dashboard_requerido("funcionarios-publicos")
def exportar_publicos(request):

    return exportar_funcionarios(

        request,

        "publicos"

    )


# ==========================================
# EXPORTACION FUNCIONARIOS FINANCIEROS
# ==========================================

@never_cache
@sensitive_post_parameters()
@require_POST
@csrf_protect
@dashboard_requerido("funcionarios-financieros")
def exportar_financieros(request):

    return exportar_funcionarios(

        request,

        "financieros"

    )
