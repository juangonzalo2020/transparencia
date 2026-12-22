"""Exportación institucional de la consulta SITPRECO: Excel y PDF."""
import logging
import re
from io import BytesIO
from uuid import uuid4
from xml.sax.saxutils import escape

from django.contrib.staticfiles import finders
from django.http import HttpResponse, HttpResponseBadRequest
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from auditoria.models import EventoAuditoria
from auditoria.servicios import registrar_evento, ErrorAuditoriaObligatoria
from dashboards.decorators import dashboard_requerido

from .consultas import TABLA, COLUMNAS_LISTADO, construir_where, ejecutar_consulta
from .views import obtener_configuracion, aplicar_filtros

logger = logging.getLogger(__name__)

MAXIMO_PDF = 1000
# Excel admite 1.048.576 filas, reservar espacio para cabecera y pie.
MAXIMO_EXCEL = 1048560
AZUL = "#17365D"
DORADO = "#B8A15A"
TEXTO = "#303030"
CAMPOS = (
    ("codigo", "Código"),
    ("fecha_registro", "Fecha de registro"),
    ("fecha_derivacion", "Fecha de derivación"),
    ("fecha_recepcion", "Fecha de recepción"),
    ("nombre_area", "Área"),
    ("entidad_posible_hecho", "Entidad involucrada"),
    ("entidad_registradora", "Entidad registradora"),
    ("unidad", "Unidad"),
    ("departamento", "Departamento"),
    ("municipio", "Municipio"),
    ("recepcion", "Recepción"),
    ("presentacion", "Presentación"),
    ("posible_acto_corrupcion", "Posible acto de corrupción"),
    ("competencia", "Competencia"),
    ("estado_admision", "Estado de admisión"),
    ("tipo_proceso", "Tipo de proceso"),
    ("estado_flujo", "Estado del flujo"),
    ("estado", "Estado general"),
)
PDF_CAMPOS = (
    ("codigo", "Código", 77),
    ("fecha_registro", "Fecha de registro", 55),
    ("entidad_posible_hecho", "Entidad involucrada", 160),
    ("entidad_registradora", "Entidad registradora", 150),
    ("departamento", "Departamento", 71),
    ("estado", "Estado general", 75),
    ("estado_admision", "Admisión", 100),
    ("estado_flujo", "Flujo", 85),
)
FILTROS_ETIQUETAS = dict(CAMPOS, gestion="Gestión",
                         fecha_desde="Registro desde", fecha_hasta="Registro hasta")
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
    

def texto(valor):
    if valor is None:
        return ""
    if hasattr(valor, "strftime"):
        return valor.strftime("%d/%m/%Y")
    return CONTROL.sub("", str(valor))


def filtros_visibles(filtros):
    return [
        (FILTROS_ETIQUETAS.get(campo, campo),
         "Sin dato" if valor == "__SIN_DATO__" else texto(valor))
        for campo, valor in filtros.items()
    ] or [("Alcance", "Todas las denuncias del dashboard")]


def obtener_registros(filtros, limite):
    # Una sola consulta: el total exportado representa exactamente las filas leídas.
    where, parametros = construir_where(filtros)
    return ejecutar_consulta(
        f"""
        SELECT {", ".join(COLUMNAS_LISTADO)}
        FROM {TABLA}
        {where}
        ORDER BY fecha_registro DESC NULLS LAST, codigo ASC
        LIMIT %s
        """,
        parametros + [limite + 1],
    )


def generar_excel(titulo, registros, filtros, fecha, usuario, codigo):
    """Formato institucional, con escritura optimizada y datos como texto seguro."""
    import xlsxwriter
    from django.conf import settings

    columnas = (("numero", "N.º"),) + CAMPOS
    total = len(registros)
    if total > MAXIMO_EXCEL:
        raise ValueError("La cantidad de registros supera la capacidad de Excel.")

    archivo = BytesIO()
    with xlsxwriter.Workbook(archivo, {
        "constant_memory": True,
        "strings_to_formulas": False,
        "strings_to_urls": False,
    }) as libro:
        hoja = libro.add_worksheet("Denuncias")
        meta = libro.add_worksheet("Información")
        ultima = len(columnas) - 1
        oscuro, dorado = "#303030", "#B8A15A"
        base = {"font_name": "Arial", "valign": "vcenter"}
        institucional = libro.add_format({
            **base, "font_size": 11, "bold": True, "font_color": "#FFFFFF",
            "bg_color": oscuro, "align": "center",
        })
        titulo_fmt = libro.add_format({
            **base, "font_size": 14, "bold": True, "font_color": "#FFFFFF",
            "bg_color": oscuro, "align": "center",
        })
        fecha_fmt = libro.add_format({
            **base, "font_size": 11, "bold": True, "font_color": oscuro,
            "bg_color": "#F4F1E7", "align": "center",
        })
        encabezado = libro.add_format({
            **base, "font_size": 10, "bold": True, "font_color": "#FFFFFF",
            "bg_color": oscuro, "align": "center", "text_wrap": True,
            "bottom": 2, "bottom_color": dorado,
        })
        pie = libro.add_format({
            **base, "font_size": 8, "font_color": "#777777", "text_wrap": True,
        })
        pie_borde = libro.add_format({
            **base, "font_size": 8, "font_color": "#777777", "text_wrap": True,
            "top": 1, "top_color": dorado,
        })
        etiqueta_meta = libro.add_format({
            **base, "font_size": 10, "bold": True, "font_color": oscuro,
            "bg_color": "#F4F1E7", "text_wrap": True,
        })
        valor_meta = libro.add_format({
            **base, "font_size": 10, "text_wrap": True, "font_color": oscuro,
        })

        # Logotipo: la misma ruta configurable de los reportes de funcionarios.
        logo = None
        try:
            from PIL import Image
            ruta_logo = getattr(settings, "FUNCIONARIOS_LOGO_STATIC", "img/logo.png")
            logo = finders.find(ruta_logo) if ruta_logo else None
            if logo:
                with Image.open(logo) as imagen:
                    escala = min(65 / imagen.width, 65 / imagen.height)
        except Exception:
            logo = None
            logger.warning("Logo institucional no disponible para Excel SITPRECO.")

        titulos = [
            ("PRESIDENCIA DEL ESTADO PLURINACIONAL DE BOLIVIA", institucional),
            ("PLATAFORMA INSTITUCIONAL DE INTELIGENCIA DE NEGOCIOS", institucional),
            (texto(titulo).upper(), titulo_fmt),
            (f"Fecha: {fecha:%d/%m/%Y %H:%M:%S} | Total de registros: {total}", fecha_fmt),
        ]
        for fila, (valor, formato) in enumerate(titulos):
            hoja.set_row(fila, 25)
            # Reservar un área para el logo dentro de la franja oscura.
            if logo and fila < 3:
                hoja.merge_range(fila, 0, fila, 1, "", institucional)
                hoja.merge_range(fila, 2, fila, ultima, valor, formato)
            else:
                hoja.merge_range(fila, 0, fila, ultima, valor, formato)
        if logo:
            try:
                hoja.insert_image("A1", str(logo), {
                    "x_scale": escala, "y_scale": escala,
                    "x_offset": 4, "y_offset": 4, "object_position": 1,
                })
            except Exception:
                logger.warning("No fue posible insertar el logo en Excel SITPRECO.")

        anchos = {
            "numero": 7, "codigo": 28, "fecha_registro": 16,
            "fecha_derivacion": 16, "fecha_recepcion": 16,
            "nombre_area": 30, "entidad_posible_hecho": 55,
            "entidad_registradora": 55, "unidad": 32,
            "departamento": 22, "municipio": 24, "recepcion": 21,
            "presentacion": 22, "posible_acto_corrupcion": 42, "competencia": 15,
            "estado_admision": 32, "tipo_proceso": 28, "estado_flujo": 24, "estado": 30,
        }
        fila_encabezado = 5
        hoja.set_row(fila_encabezado, 28)
        for j, (campo, etiqueta) in enumerate(columnas):
            hoja.set_column(j, j, anchos.get(campo, 25))
            hoja.write_string(fila_encabezado, j, etiqueta, encabezado)

        cache = {}
        centrados = {
            "numero", "codigo", "fecha_registro", "fecha_derivacion",
            "fecha_recepcion", "competencia", "estado_admision", "estado_flujo", "estado",
        }
        estados = {
            "ADMITIDO": "#16836B", "FINALIZADO": "#16836B",
            "RECHAZADO": "#C62828", "CANCELADO": "#C62828",
            "PENDIENTE": "#B86A0C", "ADMITIDO EN PARTE": "#8F793C",
        }

        def formato_celda(campo, alterno, valor, es_fecha):
            es_estado = campo in ("estado", "estado_admision", "estado_flujo")
            color = estados.get(texto(valor).strip().upper(), oscuro) if es_estado else oscuro
            clave = (alterno, campo in centrados, es_estado or campo == "codigo", color, es_fecha)
            if clave not in cache:
                atributos = {
                    **base, "font_size": 10, "bg_color": "#F5F5F5" if alterno else "#FFFFFF",
                    "font_color": color, "bold": clave[2],
                    "align": "center" if clave[1] else "left", "text_wrap": True,
                    "bottom": 1, "bottom_color": "#E5E5E5",
                }
                if es_fecha:
                    atributos["num_format"] = "dd/mm/yyyy"
                cache[clave] = libro.add_format(atributos)
            return cache[clave]

        for numero, registro in enumerate(registros, start=1):
            fila = fila_encabezado + numero
            alterno = numero % 2 == 0
            # Aumentar altura según el texto más largo, sin cortar el diseño general.
            lineas = 1
            for j, (campo, _) in enumerate(columnas):
                valor = numero if campo == "numero" else registro.get(campo)
                es_fecha = campo.startswith("fecha_") and hasattr(valor, "year")
                fmt = formato_celda(campo, alterno, valor, es_fecha)
                if campo == "numero":
                    hoja.write_number(fila, j, numero, fmt)
                elif es_fecha:
                    hoja.write_datetime(fila, j, valor, fmt)
                else:
                    s = texto(valor)
                    hoja.write_string(fila, j, s, fmt)
                    ancho_col = max(5, anchos.get(campo, 25) - 3)
                    lineas = max(lineas, sum(max(1, (len(t) + ancho_col - 1) // ancho_col)
                                              for t in s.splitlines()) or 1)
            hoja.set_row(fila, min(120, max(23, 13 * lineas + 7)))

        hoja.freeze_panes(6, 2)
        hoja.autofilter(fila_encabezado, 0, fila_encabezado + total, ultima)
        hoja.hide_gridlines(2)
        hoja.repeat_rows(0, 5)
        hoja.set_landscape()
        hoja.set_paper(9)
        hoja.fit_to_pages(1, 0)
        hoja.center_horizontally()

        fila_pie = fila_encabezado + total + 2
        hoja.set_row(fila_pie, 20)
        hoja.merge_range(fila_pie, 0, fila_pie, ultima,
                         f"Generado por: {usuario} | {fecha:%d/%m/%Y %H:%M:%S %Z}", pie_borde)
        hoja.set_row(fila_pie + 1, 20)
        hoja.merge_range(fila_pie + 1, 0, fila_pie + 1, ultima,
                         f"Código de seguimiento: {codigo}", pie)
        usuario_impresion = " ".join(usuario.split())[:70].replace("&", "&&")
        hoja.set_footer(f"&L&7Generado por: {usuario_impresion}"
                       f" | {fecha:%d/%m/%Y %H:%M:%S}\nCódigo: {codigo}"
                       "&R&7Página &P de &N")

        # Hoja complementaria: conserva los filtros exactos de la consulta.
        meta.set_column(0, 0, 31)
        meta.set_column(1, 1, 95)
        meta.hide_gridlines(2)
        meta.set_row(0, 28)
        meta.merge_range(0, 0, 0, 1, "INFORMACIÓN DE LA EXPORTACIÓN", encabezado)
        datos_meta = [
            ("Reporte", titulo), ("Registros", str(total)),
            ("Fuente", "SITPRECO · reporte de denuncias"),
            *filtros_visibles(filtros),
            ("Generado por", usuario),
            ("Fecha y hora", fecha.strftime("%d/%m/%Y %H:%M:%S %Z")),
            ("Código de seguimiento", codigo),
        ]
        for i, (etiqueta, valor) in enumerate(datos_meta, 2):
            meta.set_row(i, 25)
            meta.write_string(i, 0, texto(etiqueta), etiqueta_meta)
            meta.write_string(i, 1, texto(valor), valor_meta)

    return archivo.getvalue()


def generar_pdf(titulo, registros, filtros, fecha, usuario, codigo):
    """Reporte PDF con el mismo estilo institucional de funcionarios."""
    from django.conf import settings
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, LongTable, TableStyle,
    )
    from reportlab.lib.utils import ImageReader

    if len(registros) > MAXIMO_PDF:
        raise ValueError("La cantidad de registros supera el límite del PDF.")

    archivo = BytesIO()
    ancho, alto = landscape(A4)
    oscuro = colors.HexColor("#303030")
    dorado = colors.HexColor("#B8A15A")
    gris = colors.HexColor("#777777")
    documento = SimpleDocTemplate(
        archivo, pagesize=(ancho, alto),
        leftMargin=24, rightMargin=24, topMargin=90, bottomMargin=54,
        title=texto(titulo).upper(),
        author="Plataforma Institucional BI",
        subject="Reporte de denuncias SITPRECO",
    )
    encabezado = ParagraphStyle(
        "EncabezadoSITPRECO", fontName="Helvetica-Bold", fontSize=7.5,
        leading=9, textColor=colors.white, alignment=1, splitLongWords=True,
    )
    celda = ParagraphStyle(
        "CeldaSITPRECO", fontName="Helvetica", fontSize=7, leading=9,
        textColor=oscuro, splitLongWords=True,
    )
    centrado = ParagraphStyle("CentradoSITPRECO", parent=celda, alignment=1)
    negrita = ParagraphStyle("CodigoSITPRECO", parent=centrado, fontName="Helvetica-Bold")
    nota = ParagraphStyle(
        "NotaSITPRECO", parent=celda, fontSize=8, leading=10, textColor=gris,
        spaceAfter=3,
    )
    estados = {
        "ADMITIDO": "#16836B", "FINALIZADO": "#16836B",
        "RECHAZADO": "#C62828", "CANCELADO": "#C62828",
        "PENDIENTE": "#B86A0C", "ADMITIDO EN PARTE": "#8F793C",
    }
    estilos_estado = {
        estado: ParagraphStyle(
            "EstadoSITPRECO" + str(i), parent=centrado,
            fontName="Helvetica-Bold", textColor=colors.HexColor(color),
        )
        for i, (estado, color) in enumerate(estados.items())
    }
    def parrafo(valor, estilo=celda, maximo=None):
        s = texto(valor)
        if maximo is not None and len(s) > maximo:
            s = s[:maximo - 1] + "…"
        # No interpretar etiquetas de origen ni permitir HTML en celdas.
        return Paragraph(escape(s or "—"), estilo)

    # Las mismas columnas principales del PDF anterior, más numeración.
    columnas = (("numero", "N.º", 27),) + PDF_CAMPOS
    filas = [[parrafo(etiqueta, encabezado) for _, etiqueta, _ in columnas]]
    for numero, registro in enumerate(registros, start=1):
        fila = []
        for campo, _, _ in columnas:
            valor = numero if campo == "numero" else registro.get(campo)
            estilo = celda
            if campo == "codigo":
                estilo = negrita
            elif campo in ("numero", "fecha_registro", "departamento"):
                estilo = centrado
            elif campo in ("estado", "estado_admision", "estado_flujo"):
                estilo = estilos_estado.get(texto(valor).strip().upper(), centrado)
            fila.append(parrafo(valor, estilo, maximo=200))
        filas.append(fila)

    # Ajustar al ancho útil real del frame (12 puntos de padding interno).
    suma = sum(p for _, _, p in columnas)
    espacio = documento.width - 12
    anchos = [espacio * p / suma for _, _, p in columnas]
    tabla = LongTable(
        filas, colWidths=anchos, repeatRows=1, splitByRow=1, hAlign="CENTER",
    )
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), oscuro),
        ("LINEBELOW", (0, 0), (-1, 0), 2, dorado),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
            colors.white, colors.HexColor("#F5F5F5"),
        ]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("GRID", (0, 1), (-1, -1), .25, colors.HexColor("#DDDDDD")),
    ]))
    contenido = [
        parrafo("Filtros: " + " | ".join(
            f"{k}: {v}" for k, v in filtros_visibles(filtros)
        ), nota),
        parrafo("PDF: columnas principales; los textos mayores a 200 caracteres se abrevian. "
                "El Excel contiene todos los campos.", nota),
        Spacer(1, 5),
        tabla,
    ]

    # Usar la misma configuración de logotipo que Excel y funcionarios.
    logo = None
    try:
        ruta = getattr(settings, "FUNCIONARIOS_LOGO_STATIC", "img/logo.png")
        encontrado = finders.find(ruta) if ruta else None
        if encontrado:
            logo = ImageReader(encontrado)
            logo.getSize()  # valida antes de comenzar a generar páginas
    except Exception:
        logger.warning("Logo institucional no disponible para PDF SITPRECO.")
        logo = None

    def encabezado_pie(canvas, doc):
        canvas.saveState()
        # Encabezado institucional idéntico en todas las páginas.
        if logo:
            canvas.drawImage(logo, 28, alto - 65, width=48, height=48,
                             preserveAspectRatio=True, mask="auto")
        canvas.setFillColor(oscuro)
        canvas.setFont("Helvetica-Bold", 12)
        canvas.drawCentredString(ancho / 2, alto - 25,
            "PRESIDENCIA DEL ESTADO PLURINACIONAL DE BOLIVIA")
        canvas.setFont("Helvetica", 9)
        canvas.drawCentredString(ancho / 2, alto - 39,
            "PLATAFORMA INSTITUCIONAL DE INTELIGENCIA DE NEGOCIOS")
        titulo_visible = " ".join(texto(titulo).upper().split())
        tam = 13
        while tam > 8 and canvas.stringWidth(titulo_visible, "Helvetica-Bold", tam) > ancho - 180:
            tam -= 1
        canvas.setFont("Helvetica-Bold", tam)
        canvas.drawCentredString(ancho / 2, alto - 57, titulo_visible)
        canvas.setFont("Helvetica", 8)
        canvas.drawCentredString(ancho / 2, alto - 70,
            f"Generado: {fecha:%d/%m/%Y %H:%M:%S} | Total de registros: {len(registros)}")
        canvas.setStrokeColor(dorado)
        canvas.setLineWidth(1.5)
        canvas.line(24, alto - 80, ancho - 24, alto - 80)

        # Trazabilidad discreta y repetida en cada página.
        canvas.setStrokeColor(dorado)
        canvas.setLineWidth(.7)
        canvas.line(24, 42, ancho - 24, 42)
        canvas.setFillColor(gris)
        canvas.setFont("Helvetica", 7)
        nombre = " ".join(texto(usuario).split())
        prefijo = "Generado por: "
        sufijo = f" | {fecha:%d/%m/%Y %H:%M:%S %Z}"
        visible = nombre
        while len(visible) > 3 and canvas.stringWidth(
            prefijo + visible + sufijo, "Helvetica", 7
        ) > ancho - 52:
            visible = visible[:-1]
        if visible != nombre:
            visible += "..."
        canvas.drawString(24, 29, prefijo + visible + sufijo)
        canvas.drawString(24, 17, f"Código de seguimiento: {codigo}")
        canvas.drawRightString(ancho - 24, 17, f"Página {doc.page}")
        canvas.restoreState()

    documento.build(contenido, onFirstPage=encabezado_pie, onLaterPages=encabezado_pie)
    return archivo.getvalue()


def exportar(request, tipo):
    configuracion = obtener_configuracion(tipo)
    formato = request.POST.get("formato", "")
    if formato not in ("excel", "pdf"):
        return HttpResponseBadRequest("Formato de exportación no permitido.")
    try:
        filtros = aplicar_filtros(request, configuracion)
    except ValueError:
        return HttpResponseBadRequest("Filtros incorrectos.")
    if not filtros:

        return HttpResponseBadRequest(
            "Debe seleccionar al menos un filtro para exportar."
        )

    maximo = MAXIMO_EXCEL if formato == "excel" else MAXIMO_PDF
    accion = (EventoAuditoria.Accion.EXPORTACION_EXCEL if formato == "excel"
              else EventoAuditoria.Accion.EXPORTACION_PDF)
    codigo = "REP-" + str(uuid4()).upper()
    try:
        registros = obtener_registros(filtros, maximo)
        if not registros:
            return HttpResponseBadRequest("No existen registros para exportar.")
        if len(registros) > maximo:
            return HttpResponseBadRequest(
                f"El reporte supera el máximo de {maximo:,} filas. Seleccione filtros más específicos."
            )
        fecha = timezone.now()
        if timezone.is_aware(fecha):
            fecha = timezone.localtime(fecha)
        username = request.user.get_username()
        nombre = request.user.get_full_name().strip()
        usuario = f"{nombre} ({username})" if nombre else username
        titulo = configuracion["titulo"]
        if formato == "excel":
            contenido = generar_excel(titulo, registros, filtros, fecha, usuario, codigo)
            extension = "xlsx"
            mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        else:
            contenido = generar_pdf(titulo, registros, filtros, fecha, usuario, codigo)
            extension = "pdf"
            mime = "application/pdf"
        detalles = {
            "dashboard": configuracion["codigo"],
            "tipo": tipo,
            "formato": formato,
            "codigo_reporte": codigo,
            "cantidad_registros": len(registros),
        }
        if filtros.get("gestion"):
            detalles["gestion"] = filtros["gestion"]
        # No registrar términos de búsqueda ni datos personales en detalles.
        registrar_evento(
            accion=accion, resultado=EventoAuditoria.Resultado.EXITOSO,
            request=request, modulo="dashboards", recurso=configuracion["codigo"],
            descripcion=f"Exportación de denuncias SITPRECO | {codigo}",
            detalles=detalles, cantidad_registros=len(registros), codigo_http=200,
            obligatorio=True,
        )
    except ErrorAuditoriaObligatoria:
        return HttpResponse("No fue posible registrar la auditoría de la exportación.", status=503)
    except Exception as error:
        logger.error("Error exportando denuncias SITPRECO: %s", type(error).__name__)
        registrar_evento(
            accion=accion, resultado=EventoAuditoria.Resultado.FALLIDO,
            request=request, modulo="dashboards", recurso=configuracion["codigo"],
            descripcion=f"Error generando reporte SITPRECO | {codigo}",
            detalles={"dashboard": configuracion["codigo"], "formato": formato},
            codigo_http=500,
        )
        return HttpResponse("No fue posible generar el reporte.", status=500)
    respuesta = HttpResponse(contenido, content_type=mime)
    respuesta["Content-Disposition"] = (
        f'attachment; filename="denuncias_sitpreco_{tipo}_{fecha:%Y%m%d_%H%M%S}.{extension}"'
    )
    respuesta["X-Content-Type-Options"] = "nosniff"
    respuesta["Cache-Control"] = "private, no-store, no-cache, max-age=0"
    return respuesta


@never_cache
@sensitive_post_parameters()
@require_POST
@csrf_protect
@dashboard_requerido("estadisticas-denuncias-sitpreco", exportar=True)
def exportar_estadisticas(request):
    return exportar(request, "estadisticas")


@never_cache
@sensitive_post_parameters()
@require_POST
@csrf_protect
@dashboard_requerido("seguimiento-denuncias-sitpreco", exportar=True)
def exportar_seguimiento(request):
    return exportar(request, "seguimiento")
