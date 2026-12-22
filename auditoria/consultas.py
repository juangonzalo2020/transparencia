from datetime import datetime, timedelta
from ipaddress import ip_address
from uuid import UUID

from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.utils import timezone
from django.utils.dateparse import parse_date

from auditoria.models import EventoAuditoria


# ==========================================
# CONFIGURACION
# ==========================================

DIAS_PERIODO_PREDETERMINADO = 30


ACCIONES_EXPORTACION = (
    EventoAuditoria.Accion.EXPORTACION_PDF,
    EventoAuditoria.Accion.EXPORTACION_EXCEL,
    EventoAuditoria.Accion.EXPORTACION_CSV,
)


# ==========================================
# ACCIONES DE MONITOREO DE SEGURIDAD
# ==========================================

ACCIONES_MONITOREO_REGLAS = (

    EventoAuditoria.Accion.MODIFICACION_REGLA,

    EventoAuditoria.Accion.ACTIVACION_REGLA,

    EventoAuditoria.Accion.DESACTIVACION_REGLA,

    EventoAuditoria.Accion.ACTIVACION_NOTIFICACION,

    EventoAuditoria.Accion.DESACTIVACION_NOTIFICACION,

)


ACCIONES_MONITOREO_ALERTAS = (

    EventoAuditoria.Accion.ASIGNACION_ALERTA,

    EventoAuditoria.Accion.CAMBIO_ESTADO_ALERTA,

    EventoAuditoria.Accion.CAMBIO_CRITICIDAD_ALERTA,

    EventoAuditoria.Accion.OBSERVACION_ALERTA,

)


ACCIONES_MONITOREO = (

    ACCIONES_MONITOREO_REGLAS

    + ACCIONES_MONITOREO_ALERTAS

)


# ==========================================
# ACCIONES ADMINISTRATIVAS
# ==========================================

ACCIONES_ADMINISTRATIVAS = (

    # Administracion de usuarios
    EventoAuditoria.Accion.CREACION_USUARIO,
    EventoAuditoria.Accion.MODIFICACION_USUARIO,
    EventoAuditoria.Accion.ACTIVACION_USUARIO,
    EventoAuditoria.Accion.DESACTIVACION_USUARIO,
    EventoAuditoria.Accion.ELIMINACION_USUARIO,
    EventoAuditoria.Accion.CAMBIO_ROL,
    EventoAuditoria.Accion.RESTABLECIMIENTO_PASSWORD,

    # Administracion de permisos
    EventoAuditoria.Accion.CAMBIO_PERMISOS,
    EventoAuditoria.Accion.ASIGNACION_PERMISO,
    EventoAuditoria.Accion.REVOCACION_PERMISO,
    EventoAuditoria.Accion.ELIMINACION_PERMISO,

    # Administracion de dashboards
    EventoAuditoria.Accion.CREACION_DASHBOARD,
    EventoAuditoria.Accion.MODIFICACION_DASHBOARD,
    EventoAuditoria.Accion.ACTIVACION_DASHBOARD,
    EventoAuditoria.Accion.DESACTIVACION_DASHBOARD,
    EventoAuditoria.Accion.ELIMINACION_DASHBOARD,

) + ACCIONES_MONITOREO


# ==========================================
# VALIDACION DE FILTROS
# ==========================================

def obtener_texto(parametros, campo, longitud=200):

    return str(
        parametros.get(campo, '') or ''
    ).strip()[:longitud]


def interpretar_fecha(valor):

    try:
        return parse_date(valor)

    except (ValueError, TypeError, OverflowError):
        return None


def obtener_filtros(parametros):

    hoy = timezone.localdate()

    fecha_predeterminada = hoy - timedelta(
        days=DIAS_PERIODO_PREDETERMINADO - 1
    )

    errores = []

    desde_texto = obtener_texto(
        parametros, 'fecha_desde', 10
    )

    hasta_texto = obtener_texto(
        parametros, 'fecha_hasta', 10
    )

    fecha_desde = interpretar_fecha(desde_texto)
    fecha_hasta = interpretar_fecha(hasta_texto)

    if desde_texto and fecha_desde is None:
        errores.append('La fecha inicial no es válida.')

    if hasta_texto and fecha_hasta is None:
        errores.append('La fecha final no es válida.')

    fecha_desde = fecha_desde or fecha_predeterminada
    fecha_hasta = fecha_hasta or hoy

    if fecha_desde > fecha_hasta:
        errores.append(
            'La fecha inicial no puede ser posterior '
            'a la fecha final.'
        )

    if fecha_hasta > hoy or fecha_desde > hoy:
        errores.append(
            'No se permiten fechas futuras.'
        )

    usuario = obtener_texto(
        parametros, 'usuario', 150
    )

    accion = obtener_texto(
        parametros, 'accion', 40
    )

    resultado = obtener_texto(
        parametros, 'resultado', 15
    )

    modulo = obtener_texto(
        parametros, 'modulo', 100
    )

    rol = obtener_texto(
        parametros, 'rol', 30
    )

    direccion_ip = obtener_texto(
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

            )

    if accion and accion not in EventoAuditoria.Accion.values:

        errores.append('La acción seleccionada no es válida.')

    if resultado and resultado not in EventoAuditoria.Resultado.values:

        errores.append('El resultado seleccionado no es válido.')

    if direccion_ip:

        try:

            ip = ip_address(direccion_ip)

            if getattr(ip, 'ipv4_mapped', None):
                ip = ip.ipv4_mapped

            direccion_ip = str(ip)

        except ValueError:

            errores.append(
                'La dirección IP ingresada no es válida.'
            )

    return {
        'fecha_desde': fecha_desde,
        'fecha_hasta': fecha_hasta,
        'usuario': usuario,
        'accion': accion,
        'resultado': resultado,
        'modulo': modulo,
        'rol': rol,
        'direccion_ip': direccion_ip,
        'codigo_reporte': codigo_reporte,
        'errores': errores,
    }


# ==========================================
# CONSULTA PRINCIPAL
# ==========================================

def consultar_eventos(filtros):

    queryset = EventoAuditoria.objects.all()

    if filtros.get('errores'):
        return queryset.none()

    zona_horaria = timezone.get_current_timezone()

    fecha_inicio = timezone.make_aware(
        datetime.combine(
            filtros['fecha_desde'],
            datetime.min.time()
        ),
        zona_horaria
    )

    fecha_fin = timezone.make_aware(
        datetime.combine(
            filtros['fecha_hasta'] + timedelta(days=1),
            datetime.min.time()
        ),
        zona_horaria
    )

    # ======================================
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

        )

    if filtros.get('usuario'):

        usuario = filtros['usuario']

        queryset = queryset.filter(
            Q(nombre_usuario__icontains=usuario)
            | Q(nombre_completo__icontains=usuario)
        )

    if filtros.get('accion'):

        queryset = queryset.filter(
            accion=filtros['accion']
        )

    if filtros.get('resultado'):

        queryset = queryset.filter(
            resultado=filtros['resultado']
        )

    if filtros.get('modulo'):

        queryset = queryset.filter(
            modulo=filtros['modulo']
        )

    if filtros.get('rol'):

        queryset = queryset.filter(
            rol_usuario=filtros['rol']
        )

    if filtros.get('direccion_ip'):

        queryset = queryset.filter(
            direccion_ip=filtros['direccion_ip']
        )

    return queryset.order_by(
        '-fecha_evento',
        '-id'
    )


# ==========================================
# INDICADORES PRINCIPALES
# ==========================================

def calcular_indicadores(queryset):

    exitoso = EventoAuditoria.Resultado.EXITOSO
    fallido = EventoAuditoria.Resultado.FALLIDO
    denegado = EventoAuditoria.Resultado.DENEGADO

    indicadores = queryset.aggregate(

        total_eventos=Count('id'),

        eventos_exitosos=Count(
            'id',
            filter=Q(resultado=exitoso)
        ),

        eventos_fallidos=Count(
            'id',
            filter=Q(resultado=fallido)
        ),

        eventos_denegados=Count(
            'id',
            filter=Q(resultado=denegado)
        ),

        accesos_exitosos=Count(
            'id',
            filter=Q(
                accion=EventoAuditoria.Accion.LOGIN_EXITOSO,
                resultado=exitoso
            )
        ),

        accesos_fallidos=Count(
            'id',
            filter=Q(
                accion=EventoAuditoria.Accion.LOGIN_FALLIDO,
                resultado=fallido
            )
        ),

        accesos_denegados=Count(
            'id',
            filter=Q(
                accion=EventoAuditoria.Accion.ACCESO_DENEGADO,
                resultado=denegado
            )
        ),

        exportaciones=Count(
            'id',
            filter=Q(
                accion__in=ACCIONES_EXPORTACION,
                resultado=exitoso
            )
        ),

        usuarios_activos=Count(
            'usuario_id',
            distinct=True
        ),

        operaciones_administrativas=Count(
            'id',
            filter=Q(
                accion__in=ACCIONES_ADMINISTRATIVAS,
                resultado=exitoso
            )
        ),

        cambios_password=Count(
            'id',
            filter=Q(
                accion=EventoAuditoria.Accion.CAMBIO_PASSWORD,
                resultado=exitoso
            )
        ),

        consultas_dashboards=Count(
            'id',
            filter=Q(
                accion__in=(
                    EventoAuditoria.Accion.ACCESO_DASHBOARD,
                    EventoAuditoria.Accion.CONSULTA_FILTROS,
                ),
                resultado=exitoso
            )
        ),

        cierres_sesion=Count(
            'id',
            filter=Q(
                accion=EventoAuditoria.Accion.LOGOUT,
                resultado=exitoso
            )
        ),

        # ==================================
        # INDICADORES DE MONITOREO
        # ==================================

        operaciones_monitoreo=Count(
            'id',
            filter=Q(
                accion__in=ACCIONES_MONITOREO,
                resultado=exitoso
            )
        ),

        operaciones_reglas=Count(
            'id',
            filter=Q(
                accion__in=ACCIONES_MONITOREO_REGLAS,
                resultado=exitoso
            )
        ),

        operaciones_alertas=Count(
            'id',
            filter=Q(
                accion__in=ACCIONES_MONITOREO_ALERTAS,
                resultado=exitoso
            )
        ),

    )

    total = indicadores['total_eventos']

    indicadores['porcentaje_exitosos'] = round(
        indicadores['eventos_exitosos'] * 100 / total,
        2
    ) if total else 0

    indicadores['porcentaje_fallidos'] = round(
        indicadores['eventos_fallidos'] * 100 / total,
        2
    ) if total else 0

    indicadores['porcentaje_denegados'] = round(
        indicadores['eventos_denegados'] * 100 / total,
        2
    ) if total else 0

    return indicadores


# ==========================================
# ACTIVIDAD POR FECHA
# ==========================================

def obtener_actividad_diaria(queryset):

    return list(
        queryset.order_by()
        .annotate(
            fecha=TruncDate(
                'fecha_evento',
                tzinfo=timezone.get_current_timezone()
            )
        )
        .values('fecha')
        .annotate(

            total=Count('id'),

            exitosos=Count(
                'id',
                filter=Q(
                    resultado=EventoAuditoria.Resultado.EXITOSO
                )
            ),

            fallidos=Count(
                'id',
                filter=Q(
                    resultado=EventoAuditoria.Resultado.FALLIDO
                )
            ),

            denegados=Count(
                'id',
                filter=Q(
                    resultado=EventoAuditoria.Resultado.DENEGADO
                )
            ),
        )
        .order_by('fecha')
    )


# ==========================================
# DISTRIBUCION POR ACCION
# ==========================================

def obtener_eventos_por_accion(queryset):

    etiquetas = dict(
        EventoAuditoria.Accion.choices
    )

    registros = list(
        queryset.order_by()
        .values('accion')
        .annotate(total=Count('id'))
        .order_by('-total', 'accion')
    )

    for registro in registros:

        registro['nombre'] = etiquetas.get(
            registro['accion'],
            registro['accion']
        )

    return registros


# ==========================================
# DISTRIBUCION POR RESULTADO
# ==========================================

def obtener_eventos_por_resultado(queryset):

    cantidades = dict(
        queryset.order_by()
        .values('resultado')
        .annotate(total=Count('id'))
        .values_list('resultado', 'total')
    )

    return [
        {
            'resultado': codigo,
            'nombre': nombre,
            'total': cantidades.get(codigo, 0),
        }
        for codigo, nombre
        in EventoAuditoria.Resultado.choices
    ]


# ==========================================
# DISTRIBUCION POR MODULO
# ==========================================

def obtener_eventos_por_modulo(queryset):

    return list(
        queryset.order_by()
        .values('modulo')
        .annotate(total=Count('id'))
        .order_by('-total', 'modulo')
    )


# ==========================================
# EXPORTACIONES POR FORMATO
# ==========================================

def obtener_exportaciones_por_formato(queryset):

    cantidades = dict(
        queryset.filter(
            accion__in=ACCIONES_EXPORTACION,
            resultado=EventoAuditoria.Resultado.EXITOSO
        )
        .order_by()
        .values('accion')
        .annotate(total=Count('id'))
        .values_list('accion', 'total')
    )

    formatos = (
        (
            EventoAuditoria.Accion.EXPORTACION_PDF,
            'PDF'
        ),
        (
            EventoAuditoria.Accion.EXPORTACION_EXCEL,
            'Excel'
        ),
        (
            EventoAuditoria.Accion.EXPORTACION_CSV,
            'CSV'
        ),
    )

    return [
        {
            'formato': nombre,
            'total': cantidades.get(accion, 0),
        }
        for accion, nombre in formatos
    ]


# ==========================================
# USUARIOS CON MAYOR ACTIVIDAD
# ==========================================

def obtener_usuarios_mayor_actividad(queryset, limite=10):

    limite = max(1, min(int(limite), 50))

    return list(
        queryset.filter(
            usuario_id__isnull=False
        )
        .order_by()
        .values(
            'usuario_id',
            'usuario__username'
        )
        .annotate(total=Count('id'))
        .order_by('-total', 'usuario_id')[:limite]
    )


# ==========================================
# CATALOGOS PARA FILTROS
# ==========================================

def obtener_catalogos():

    queryset = EventoAuditoria.objects.all()

    modulos = list(
        queryset.exclude(modulo='')
        .order_by('modulo')
        .values_list('modulo', flat=True)
        .distinct()
    )

    roles = list(
        queryset.exclude(rol_usuario='')
        .order_by('rol_usuario')
        .values_list('rol_usuario', flat=True)
        .distinct()
    )

    return {
        'acciones': EventoAuditoria.Accion.choices,
        'resultados': EventoAuditoria.Resultado.choices,
        'modulos': modulos,
        'roles': roles,
    }