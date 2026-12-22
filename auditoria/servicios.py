import logging
from ipaddress import ip_address

from django.db import transaction

from .models import EventoAuditoria


logger = logging.getLogger(__name__)


# ==========================================
# EXCEPCION DE AUDITORIA OBLIGATORIA
# ==========================================

class ErrorAuditoriaObligatoria(Exception):
    pass


# ==========================================
# PARAMETROS AUTORIZADOS PARA AUDITORIA
# ==========================================

CAMPOS_DETALLES_PERMITIDOS = {

    # Consultas y exportaciones
    'dashboard',
    'gestion',
    'tipo',
    'entidad_id',
    'etapa',
    'estado',
    'formato',
    'cantidad_registros',
    'codigo_reporte',
    'incluye_contactos',

    # Identificadores
    'usuario_id',
    'dashboard_id',
    'permiso_id',

    # Informacion administrativa
    'motivo',
    'operacion',
    'modelo',
    'usuario_afectado',
    'permiso_visualizar',
    'permiso_exportar',
    'permiso_contactos',

    # Monitoreo de seguridad
    'regla_id',
    'codigo_regla',
    'tipo_regla',
    'alerta_id',
    'codigo_alerta',
    'responsable_id',
    'usuario_afectado_id',
    'criticidad',
    'umbral',
    'ventana_minutos',
    'intervalo_repeticion_minutos',
    'cantidad_eventos',
    'cantidad_evidencias',
    'actuacion_id',
    'configuracion_modificada',
    'descripcion_modificada',
    # Destinatarios de notificaciones
    'destinatario_id',
    'correo_modificado',
    'nombre_modificado',
    'cargo_modificado',
    'unidad_modificada',

}


# ==========================================
# CAMPOS AUTORIZADOS PARA ESTADOS
# ANTERIORES Y NUEVOS
# ==========================================

CAMPOS_ESTADO_PERMITIDOS = {

    # Usuarios
    'id',
    'username',
    'first_name',
    'last_name',
    'rol',
    'cargo',
    'unidad',
    'is_active',
    'is_staff',
    'is_superuser',
    'debe_cambiar_password',
    'groups',
    'user_permissions',

    # Dashboards
    'codigo',
    'nombre',
    'categoria',
    'orden',
    'activo',
    'icono',

    # Permisos
    'usuario_id',
    'dashboard_id',
    'puede_visualizar',
    'puede_exportar',
    'puede_ver_contactos',
    'asignado_por_id',

    # Reglas de monitoreo
    'tipo',
    'criticidad',
    'umbral',
    'ventana_minutos',
    'intervalo_repeticion_minutos',
    'activa',
    'notificar',

    # Alertas de seguridad
    'regla_id',
    'estado',
    'responsable_id',
    'usuario_afectado_id',
    'cantidad_eventos',
    'cantidad_registros',
    # Destinatarios de notificaciones
    'recibir_criticas',
    'recibir_altas',
    'recibir_medias',
    'recibir_bajas',
    'registrado_por_id',

}


# ==========================================
# OBTENER DIRECCION IP
# ==========================================

def obtener_direccion_ip(request):

    if request is None:
        return None

    direccion = request.META.get(
        'REMOTE_ADDR'
    )

    if not direccion:
        return None

    try:

        ip = ip_address(direccion)

        if getattr(ip, 'ipv4_mapped', None):
            ip = ip.ipv4_mapped

        return str(ip)

    except ValueError:
        return None


# ==========================================
# LIMPIAR TEXTO
# ==========================================

def limpiar_texto(valor, longitud):

    if valor is None:
        return ''

    return (
        str(valor)
        .replace('\r', ' ')
        .replace('\n', ' ')
        .replace('\x00', '')
        [:longitud]
    )


# ==========================================
# LIMPIAR VALORES INDIVIDUALES
# ==========================================

def limpiar_valor(valor):

    if isinstance(valor, str):

        return limpiar_texto(
            valor,
            200
        )

    if valor is None:

        return None

    if isinstance(valor, (bool, int)):

        return valor

    raise ValueError(
        'Tipo de dato no autorizado para auditoría.'
    )


# ==========================================
# LIMPIAR ESTADOS ADMINISTRATIVOS
# ==========================================

def limpiar_estado(estado):

    if not isinstance(estado, dict):
        return {}

    resultado = {}

    for clave, valor in estado.items():

        if clave not in CAMPOS_ESTADO_PERMITIDOS:
            continue

        # Grupos y permisos nativos de Django:
        # almacenar solamente identificadores.

        if clave in ('groups', 'user_permissions'):

            if not isinstance(valor, (list, tuple)):
                continue

            if not all(
                type(elemento) is int
                and elemento > 0
                for elemento in valor
            ):
                continue

            resultado[clave] = sorted(set(valor))

            continue

        try:

            resultado[clave] = limpiar_valor(
                valor
            )

        except ValueError:

            continue

    return resultado


# ==========================================
# FILTRAR DETALLES AUTORIZADOS
# ==========================================

def limpiar_detalles(detalles):

    if not isinstance(detalles, dict):
        return {}

    resultado = {}

    for clave, valor in detalles.items():

        # Estados administrativos controlados.

        if clave in (
            'estado_anterior',
            'estado_nuevo',
        ):

            if isinstance(valor, dict):

                resultado[clave] = limpiar_estado(
                    valor
                )

            continue

        # Campos autorizados.

        if clave not in CAMPOS_DETALLES_PERMITIDOS:
            continue

        # Indicadores de modificacion:
        # aceptar exclusivamente valores booleanos.

        if clave in (
            'configuracion_modificada',
            'descripcion_modificada',
            'correo_modificado',
            'nombre_modificado',
            'cargo_modificado',
            'unidad_modificada',
        ):

            if type(valor) is bool:

                resultado[clave] = valor

            continue

        try:

            resultado[clave] = limpiar_valor(
                valor
            )

        except ValueError:

            continue

    return resultado


# ==========================================
# OBTENER ESTADO DE UN OBJETO
# ==========================================

# ==========================================
# OBTENER ESTADO DE UN OBJETO
# ==========================================

def obtener_estado(objeto, campos):

    if objeto is None:
        return {}

    resultado = {}

    for campo in campos:

        if campo not in CAMPOS_ESTADO_PERMITIDOS:
            continue

        if campo in ('groups', 'user_permissions'):

            relacion = getattr(
                objeto,
                campo,
                None
            )

            if relacion is not None and objeto.pk:

                resultado[campo] = list(
                    relacion.values_list(
                        'pk',
                        flat=True
                    )
                )

            continue

        if hasattr(objeto, campo):

            resultado[campo] = getattr(
                objeto,
                campo
            )

    return limpiar_estado(resultado)


# ==========================================
# OBTENER VALORES MODIFICADOS
# ==========================================

def obtener_cambios(
    estado_anterior,
    estado_nuevo,
):

    anterior = limpiar_estado(
        estado_anterior
    )

    nuevo = limpiar_estado(
        estado_nuevo
    )

    claves = sorted(
        set(anterior) | set(nuevo)
    )

    cambios_anteriores = {}

    cambios_nuevos = {}

    for clave in claves:

        if (
            clave in anterior
            and clave in nuevo
            and anterior[clave] == nuevo[clave]
        ):
            continue

        if clave in anterior:

            cambios_anteriores[clave] = (
                anterior[clave]
            )

        if clave in nuevo:

            cambios_nuevos[clave] = (
                nuevo[clave]
            )

    return {
        'estado_anterior': cambios_anteriores,
        'estado_nuevo': cambios_nuevos,
    }


# ==========================================
# SERVICIO CENTRAL DE AUDITORIA
# ==========================================

def registrar_evento(
    *,
    accion,
    request=None,
    usuario=None,
    nombre_usuario='',
    resultado=EventoAuditoria.Resultado.EXITOSO,
    modulo='',
    recurso='',
    descripcion='',
    detalles=None,
    cantidad_registros=None,
    codigo_http=None,
    obligatorio=False,
):

    try:

        # VALIDAR ACCION Y RESULTADO

        if accion not in EventoAuditoria.Accion.values:

            raise ValueError(
                'Acción de auditoría no válida.'
            )

        if resultado not in EventoAuditoria.Resultado.values:

            raise ValueError(
                'Resultado de auditoría no válido.'
            )

        # IDENTIFICAR USUARIO RESPONSABLE

        if usuario is None and request is not None:

            usuario = getattr(
                request,
                'user',
                None
            )

        nombre_completo = ''

        rol_usuario = ''

        if (
            usuario is not None
            and getattr(
                usuario,
                'is_authenticated',
                False
            )
            and usuario.pk is not None
        ):

            nombre_usuario = usuario.get_username()

            nombre_completo = usuario.get_full_name()

            rol_usuario = getattr(
                usuario,
                'rol',
                ''
            )

        else:

            usuario = None

        # Las operaciones administrativas
        # obligatorias requieren un responsable.

        if obligatorio and usuario is None:

            raise ValueError(
                'No se identificó al responsable '
                'de la operación administrativa.'
            )

        # INFORMACION HTTP

        direccion_ip = obtener_direccion_ip(
            request
        )

        agente_usuario = ''

        metodo_http = ''

        ruta = ''

        if request is not None:

            agente_usuario = limpiar_texto(
                request.META.get(
                    'HTTP_USER_AGENT',
                    ''
                ),
                500
            )

            metodo_http = limpiar_texto(
                request.method,
                10
            )

            ruta = limpiar_texto(
                request.path,
                500
            )

        # VALIDAR CANTIDAD DE REGISTROS

        if cantidad_registros is not None:

            cantidad_registros = int(
                cantidad_registros
            )

            if not 0 <= cantidad_registros <= 2147483647:

                raise ValueError(
                    'Cantidad de registros no válida.'
                )

        # VALIDAR CODIGO HTTP

        if codigo_http is not None:

            codigo_http = int(
                codigo_http
            )

            if not 100 <= codigo_http <= 599:

                raise ValueError(
                    'Código HTTP no válido.'
                )

        # REGISTRAR EVENTO

        with transaction.atomic():

            evento = EventoAuditoria.objects.create(

                usuario=usuario,

                nombre_usuario=limpiar_texto(
                    nombre_usuario,
                    150
                ),

                nombre_completo=limpiar_texto(
                    nombre_completo,
                    300
                ),

                rol_usuario=limpiar_texto(
                    rol_usuario,
                    30
                ),

                accion=accion,

                resultado=resultado,

                modulo=limpiar_texto(
                    modulo,
                    100
                ),

                recurso=limpiar_texto(
                    recurso,
                    200
                ),

                descripcion=limpiar_texto(
                    descripcion,
                    2000
                ),

                detalles=limpiar_detalles(
                    detalles
                ),

                cantidad_registros=cantidad_registros,

                direccion_ip=direccion_ip,

                agente_usuario=agente_usuario,

                metodo_http=metodo_http,

                ruta=ruta,

                codigo_http=codigo_http,

            )

        return evento

    except Exception as error:

        logger.error(
            'No fue posible registrar el evento de '
            'auditoría. Tipo de error: %s',
            type(error).__name__
        )

        # Las operaciones criticas no deben
        # completarse si falla su auditoria.

        if obligatorio:

            from auditoria.fallos_independientes import registrar_fallo_auditoria
            registrar_fallo_auditoria(error)

            raise ErrorAuditoriaObligatoria(
                'No fue posible registrar la auditoría '
                'obligatoria de la operación.'
            ) from None

        # Compatibilidad con los servicios
        # existentes de auditoria.

        return None


# ==========================================
# AUDITORIA ADMINISTRATIVA OBLIGATORIA
# ==========================================

def registrar_evento_administrativo(
    *,
    request,
    accion,
    modulo,
    recurso,
    descripcion,
    detalles=None,
    estado_anterior=None,
    estado_nuevo=None,
):

    if not transaction.get_connection().in_atomic_block:

        raise ErrorAuditoriaObligatoria(
            'La operación administrativa debe '
            'ejecutarse dentro de una transacción.'
        )

    informacion = {}

    if isinstance(detalles, dict):

        informacion.update(detalles)

    if (
        estado_anterior is not None
        or estado_nuevo is not None
    ):

        informacion.update(
            obtener_cambios(
                estado_anterior or {},
                estado_nuevo or {},
            )
        )

    return registrar_evento(

        accion=accion,

        request=request,

        resultado=EventoAuditoria.Resultado.EXITOSO,

        modulo=modulo,

        recurso=recurso,

        descripcion=descripcion,

        detalles=informacion,

        obligatorio=True,

    )