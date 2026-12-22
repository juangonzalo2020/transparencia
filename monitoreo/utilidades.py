import hashlib
import json
import unicodedata

from datetime import datetime
from ipaddress import ip_address

from django.utils import timezone

from monitoreo.constantes import (
    MAXIMO_LONGITUD_NOMBRE_USUARIO,
    VENTANA_MAXIMA_MINUTOS,
)


# ==========================================
# NORMALIZACION DE TEXTOS
# ==========================================

def limpiar_texto(valor, longitud=250):

    if valor is None:
        return ''

    texto = str(valor)

    texto = unicodedata.normalize('NFC', texto)

    texto = ''.join(
        caracter
        for caracter in texto
        if not unicodedata.category(
            caracter
        ).startswith('C')
    )

    texto = ' '.join(texto.split())

    return texto[:longitud]


# ==========================================
# NORMALIZACION DE USUARIOS
# ==========================================

def normalizar_usuario(valor):

    return limpiar_texto(
        valor,
        MAXIMO_LONGITUD_NOMBRE_USUARIO
    ).casefold()


# ==========================================
# NORMALIZACION DE DIRECCIONES IP
# ==========================================

def normalizar_ip(valor):

    if not valor:
        return None

    try:

        direccion = ip_address(
            str(valor).strip()
        )

        if (
            direccion.version == 6
            and direccion.ipv4_mapped
        ):

            direccion = direccion.ipv4_mapped

        return str(direccion)

    except (ValueError, TypeError):

        return None


# ==========================================
# NORMALIZACION DE IDENTIFICADORES
# ==========================================

def normalizar_id(valor):

    if isinstance(valor, bool):
        return None

    if not isinstance(valor, (str, int)):
        return None

    try:

        identificador = int(valor)

        if 0 < identificador <= 9223372036854775807:
            return identificador

    except (ValueError, TypeError, OverflowError):

        pass

    return None


# ==========================================
# NORMALIZACION DE FECHAS
# ==========================================

def normalizar_fecha(valor):

    if not isinstance(valor, datetime):

        raise ValueError(
            'La fecha debe ser de tipo datetime.'
        )

    if timezone.is_naive(valor):

        raise ValueError(
            'La fecha debe incluir zona horaria.'
        )

    from datetime import timezone as zona_utc

    return valor.astimezone(
        zona_utc.utc
    ).isoformat(timespec='microseconds')


# ==========================================
# GENERACION DE HASH SHA-256
# ==========================================

def generar_hash(datos):

    contenido = json.dumps(
        datos,
        ensure_ascii=False,
        sort_keys=True,
        separators=(',', ':'),
        allow_nan=False,
    )

    return hashlib.sha256(
        contenido.encode('utf-8')
    ).hexdigest()


# ==========================================
# GENERACION DE CLAVES DE AGRUPACION
# ==========================================

def generar_clave_agrupacion(
    codigo_regla,
    **componentes
):

    codigo = limpiar_texto(
        codigo_regla,
        100
    )

    if not codigo:

        raise ValueError(
            'El código de regla es obligatorio.'
        )

    if not componentes:

        raise ValueError(
            'Se requieren componentes de agrupación.'
        )

    datos = {
        'version': 1,
        'regla': codigo,
        'componentes': componentes,
    }

    return generar_hash(datos)


# ==========================================
# GENERACION DE HUELLAS DE ALERTAS
# ==========================================

def generar_huella_alerta(
    codigo_regla,
    clave_agrupacion,
    evento_disparador_id
):

    evento_id = normalizar_id(
        evento_disparador_id
    )

    if evento_id is None:

        raise ValueError(
            'Identificador de evento inválido.'
        )

    datos = {
        'version': 1,
        'regla': codigo_regla,
        'agrupacion': clave_agrupacion,
        'evento_disparador_id': evento_id,
    }

    return generar_hash(datos)


# ==========================================
# GENERACION DE CLAVES DE NOTIFICACION
# ==========================================

def generar_clave_notificacion(
    alerta_id,
    destinatario,
    tipo='CREACION'
):

    identificador = normalizar_id(
        alerta_id
    )

    if identificador is None:

        raise ValueError(
            'Identificador de alerta inválido.'
        )

    correo = str(
        destinatario or ''
    ).strip()

    if not correo or len(correo) > 254:

        raise ValueError(
            'Destinatario inválido.'
        )

    datos = {
        'version': 1,
        'alerta_id': identificador,
        'destinatario': correo,
        'tipo': limpiar_texto(tipo, 50),
    }

    return generar_hash(datos)


# ==========================================
# OBTENER DETALLES DE EVENTOS
# ==========================================

def obtener_detalles_evento(evento):

    detalles = getattr(
        evento,
        'detalles',
        {}
    )

    if not isinstance(detalles, dict):
        return {}

    return detalles


# ==========================================
# OBTENER MOTIVO DE UN EVENTO
# ==========================================

def obtener_motivo_evento(evento):

    detalles = obtener_detalles_evento(
        evento
    )

    return limpiar_texto(
        detalles.get('motivo'),
        200
    ).upper()


# ==========================================
# OBTENER CAMBIOS DE ESTADO AUDITADOS
# ==========================================

def obtener_estados_evento(evento):

    detalles = obtener_detalles_evento(
        evento
    )

    anterior = detalles.get(
        'estado_anterior',
        {}
    )

    nuevo = detalles.get(
        'estado_nuevo',
        {}
    )

    if not isinstance(anterior, dict):
        anterior = {}

    if not isinstance(nuevo, dict):
        nuevo = {}

    return anterior, nuevo


# ==========================================
# VALIDACION DE VENTANAS TEMPORALES
# ==========================================

def validar_ventana_minutos(valor):

    if type(valor) is not int:

        raise ValueError(
            'La ventana debe ser un número entero.'
        )

    if not 1 <= valor <= VENTANA_MAXIMA_MINUTOS:

        raise ValueError(
            'Ventana temporal fuera del rango permitido.'
        )

    return valor


# ==========================================
# VALIDACION DE UMBRALES
# ==========================================

def validar_umbral(valor):

    if type(valor) is not int:

        raise ValueError(
            'El umbral debe ser un número entero.'
        )

    if not 1 <= valor <= 2147483647:

        raise ValueError(
            'Umbral fuera del rango permitido.'
        )

    return valor


# ==========================================
# IDENTIFICACION SEGURA DE ERRORES
# ==========================================

def obtener_error_seguro(error):

    return limpiar_texto(
        type(error).__name__,
        250
    )