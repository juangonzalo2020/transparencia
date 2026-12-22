import re
import unicodedata

from denuncias_bi.models import RegistroDenuncia


# ==========================================
# SEPARADORES DE ACTOS DE CORRUPCION
# ==========================================

PATRON_SEPARADOR = re.compile(
    r',(?!(?:'
    r'\s*SEGUIMIENTO Y MONITOREO DE HECHOS'
    r'|'
    r'\s*CERTIFICADOS ACADÉMICOS O PROFESIONALES'
    r'))\s*',
    re.IGNORECASE
)


# ==========================================
# NORMALIZAR DENOMINACIONES
# ==========================================

def normalizar_acto(valor):

    if valor is None:
        return ''

    texto = unicodedata.normalize(
        'NFC',
        str(valor)
    )

    texto = ' '.join(texto.split())

    return texto.strip().upper()


# ==========================================
# SEPARAR ACTOS INDIVIDUALES
# ==========================================

def separar_actos(valor):

    texto = normalizar_acto(valor)

    if not texto:
        return []

    partes = PATRON_SEPARADOR.split(texto)

    return list(dict.fromkeys(

        parte.strip()

        for parte in partes

        if parte.strip()

    ))


# ==========================================
# OBTENER MAPA DE CATEGORIAS
# ==========================================

def obtener_mapa_actos():

    valores = (

        RegistroDenuncia.objects

        .exclude(posible_acto_corrupcion='')

        .values_list(
            'posible_acto_corrupcion',
            flat=True
        )

        .order_by()

        .distinct()

    )

    mapa = {}

    for valor in valores:

        for acto in separar_actos(valor):

            mapa.setdefault(
                acto,
                set()
            ).add(valor)

    return mapa


# ==========================================
# CATALOGO DE ACTOS INDIVIDUALES
# ==========================================

def obtener_catalogo_actos():

    return sorted(
        obtener_mapa_actos().keys()
    )


# ==========================================
# OBTENER REGISTROS QUE CONTIENEN UN ACTO
# ==========================================

def obtener_valores_acto(valor):

    acto = normalizar_acto(valor)

    if not acto:
        return []

    mapa = obtener_mapa_actos()

    return sorted(
        mapa.get(acto, set())
    )


# ==========================================
# APLICAR FILTRO MULTIPLE
# ==========================================

def filtrar_por_acto(queryset, valor):

    valores = obtener_valores_acto(valor)

    if not valores:

        return queryset.none()

    return queryset.filter(

        posible_acto_corrupcion__in=valores

    )