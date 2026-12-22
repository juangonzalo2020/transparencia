
import os
import sys

from pathlib import Path
from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier


# ==========================================
# CONFIGURACION DEL ENTORNO DJANGO
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(BASE_DIR))

os.environ.setdefault(
    'DJANGO_SETTINGS_MODULE',
    'config.settings'
)

import django

django.setup()


from django.test import RequestFactory

from django.contrib.sessions.middleware import (
    SessionMiddleware,
)

from django.db import (
    close_old_connections,
    connections,
)

from django.utils import timezone

from captcha.models import CaptchaStore

from usuarios.captcha_seguro import (
    generar_captcha_seguro,
    validar_captcha_seguro,
    invalidar_captcha,
    CLAVE_SESION,
)


# ==========================================
# CONFIGURACION DE PRUEBAS
# ==========================================

TOTAL_HILOS = 10

resultados = []

claves_prueba = set()

sesiones_prueba = set()


# ==========================================
# FUNCIONES AUXILIARES
# ==========================================

def crear_solicitud():

    request = RequestFactory().get('/')

    middleware = SessionMiddleware(
        lambda request: None
    )

    middleware.process_request(request)

    return request


def generar_codigo(request):

    clave = generar_captcha_seguro(request)

    claves_prueba.add(clave)

    respuesta = CaptchaStore.objects.get(
        hashkey=clave
    ).response

    return clave, respuesta


def verificar(nombre, condicion):

    correcto = bool(condicion)

    resultados.append(correcto)

    estado = 'CORRECTO' if correcto else 'ERROR'

    print(f'[{estado}] {nombre}')


# ==========================================
# PRUEBA 1: CAPTCHA CORRECTO
# ==========================================

def prueba_correcto():

    request = crear_solicitud()

    clave, respuesta = generar_codigo(request)

    verificar(
        'CAPTCHA correcto',
        validar_captcha_seguro(
            request,
            clave,
            respuesta
        )
    )


# ==========================================
# PRUEBA 2: CAPTCHA INCORRECTO
# ==========================================

def prueba_incorrecto():

    request = crear_solicitud()

    clave, respuesta = generar_codigo(request)

    resultado = validar_captcha_seguro(
        request,
        clave,
        'RESPUESTA_INCORRECTA'
    )

    verificar(
        'CAPTCHA incorrecto rechazado',
        not resultado
    )

    verificar(
        'CAPTCHA incorrecto invalidado',
        not CaptchaStore.objects.filter(
            hashkey=clave
        ).exists()
    )


# ==========================================
# PRUEBA 3: CAPTCHA EXPIRADO
# ==========================================

def prueba_expirado():

    request = crear_solicitud()

    clave, respuesta = generar_codigo(request)

    CaptchaStore.objects.filter(
        hashkey=clave
    ).update(
        expiration=timezone.now() - timedelta(
            minutes=1
        )
    )

    verificar(
        'CAPTCHA expirado rechazado',
        not validar_captcha_seguro(
            request,
            clave,
            respuesta
        )
    )


# ==========================================
# PRUEBA 4: REUTILIZACION
# ==========================================

def prueba_reutilizacion():

    request = crear_solicitud()

    clave, respuesta = generar_codigo(request)

    primer_uso = validar_captcha_seguro(
        request,
        clave,
        respuesta
    )

    segundo_uso = validar_captcha_seguro(
        request,
        clave,
        respuesta
    )

    verificar(
        'Primer uso permitido',
        primer_uso
    )

    verificar(
        'Segundo uso rechazado',
        not segundo_uso
    )


# ==========================================
# PRUEBA 5: AISLAMIENTO ENTRE SESIONES
# ==========================================

def prueba_sesiones():

    propietario = crear_solicitud()

    otra_sesion = crear_solicitud()

    clave, respuesta = generar_codigo(
        propietario
    )

    verificar(
        'Validacion desde otra sesion rechazada',
        not validar_captcha_seguro(
            otra_sesion,
            clave,
            respuesta
        )
    )

    verificar(
        'Invalidacion desde otra sesion rechazada',
        not invalidar_captcha(
            otra_sesion,
            clave
        )
    )

    verificar(
        'Sesion propietaria autorizada',
        validar_captcha_seguro(
            propietario,
            clave,
            respuesta
        )
    )


# ==========================================
# PRUEBA 6: INVALIDACION
# ==========================================

def prueba_invalidacion():

    request = crear_solicitud()

    clave, respuesta = generar_codigo(request)

    invalidado = invalidar_captcha(
        request,
        clave
    )

    verificar(
        'Invalidacion del CAPTCHA anterior',
        invalidado
    )

    verificar(
        'CAPTCHA invalidado no reutilizable',
        not validar_captcha_seguro(
            request,
            clave,
            respuesta
        )
    )


# ==========================================
# PRUEBA 7: VALIDACION CONCURRENTE
# ==========================================

def prueba_concurrencia():

    request = crear_solicitud()

    clave, respuesta = generar_codigo(request)

    request.session.save()

    session_key = request.session.session_key

    sesiones_prueba.add(session_key)

    barrera = Barrier(TOTAL_HILOS)

    def validar_simultaneamente(numero):

        close_old_connections()

        try:

            solicitud = crear_solicitud()

            # Cada hilo carga independientemente
            # la misma sesion desde PostgreSQL.

            solicitud.session = type(
                request.session
            )(
                session_key=session_key
            )

            claves = solicitud.session.get(
                CLAVE_SESION,
                []
            )

            # Sincronizar todos los hilos antes
            # de intentar consumir el CAPTCHA.

            barrera.wait(timeout=30)

            permitido = validar_captcha_seguro(
                solicitud,
                clave,
                respuesta
            )

            return numero, permitido

        finally:

            connections.close_all()

    print()

    print('Ejecutando validaciones simultaneas...')

    with ThreadPoolExecutor(
        max_workers=TOTAL_HILOS
    ) as ejecutor:

        respuestas = list(
            ejecutor.map(
                validar_simultaneamente,
                range(1, TOTAL_HILOS + 1)
            )
        )

    permitidos = 0

    rechazados = 0

    for numero, permitido in respuestas:

        estado = (
            'PERMITIDO'
            if permitido
            else 'RECHAZADO'
        )

        print(
            f'Solicitud {numero:02d}: {estado}'
        )

        if permitido:

            permitidos += 1

        else:

            rechazados += 1

    print()

    print(f'Permitidos: {permitidos}')

    print(f'Rechazados: {rechazados}')

    verificar(
        'Solamente una validacion permitida',
        permitidos == 1
    )

    verificar(
        'Las restantes validaciones rechazadas',
        rechazados == TOTAL_HILOS - 1
    )

    verificar(
        'CAPTCHA eliminado de PostgreSQL',
        not CaptchaStore.objects.filter(
            hashkey=clave
        ).exists()
    )


# ==========================================
# EJECUCION PRINCIPAL
# ==========================================

def main():

    print('=' * 65)

    print('PLATAFORMA BI INSTITUCIONAL')

    print('PRUEBAS DE SEGURIDAD CAPTCHA')

    print('=' * 65)

    try:

        prueba_correcto()

        prueba_incorrecto()

        prueba_expirado()

        prueba_reutilizacion()

        prueba_sesiones()

        prueba_invalidacion()

        prueba_concurrencia()

        correctas = sum(resultados)

        total = len(resultados)

        print()

        print('=' * 65)

        print('RESULTADO FINAL')

        print('=' * 65)

        print(f'Pruebas ejecutadas: {total}')

        print(f'Pruebas correctas: {correctas}')

        print(f'Pruebas fallidas: {total - correctas}')

        print(
            f'Cumplimiento: '
            f'{correctas / total * 100:.2f}%'
        )

        return 0 if correctas == total else 1

    finally:

        # Eliminar exclusivamente los registros
        # generados por estas pruebas.

        CaptchaStore.objects.filter(
            hashkey__in=claves_prueba
        ).delete()

        from django.contrib.sessions.models import Session

        Session.objects.filter(
            session_key__in=sesiones_prueba
        ).delete()

        connections.close_all()

        print()

        print('Registros de prueba eliminados.')


if __name__ == '__main__':

    sys.exit(main())
