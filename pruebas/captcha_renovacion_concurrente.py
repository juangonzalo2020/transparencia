
import os
import sys

from pathlib import Path
from threading import Barrier
from concurrent.futures import ThreadPoolExecutor


# ==========================================
# CONFIGURACION DJANGO
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(BASE_DIR))

os.environ.setdefault(
    'DJANGO_SETTINGS_MODULE',
    'config.settings'
)

import django

django.setup()


from django.test import RequestFactory, Client

from django.contrib.sessions.middleware import (
    SessionMiddleware,
)

from django.contrib.sessions.models import Session

from django.db import (
    close_old_connections,
    connections,
)

from captcha.models import CaptchaStore

from usuarios.models import ControlSolicitud

from usuarios.captcha_seguro import (
    generar_captcha_seguro,
    obtener_clave_original,
    reemplazar_captcha_seguro,
    validar_captcha_seguro,
)


# ==========================================
# CONFIGURACION DE PRUEBAS
# ==========================================

TOTAL_HILOS = 20

IP_PRUEBA = '192.0.2.130'

resultados = []

claves_prueba = set()

sesiones_prueba = set()


# ==========================================
# FUNCIONES AUXILIARES
# ==========================================

def crear_solicitud():

    request = RequestFactory().get(
        '/',
        REMOTE_ADDR=IP_PRUEBA
    )

    middleware = SessionMiddleware(
        lambda request: None
    )

    middleware.process_request(request)

    return request


def verificar(nombre, condicion):

    correcto = bool(condicion)

    resultados.append(correcto)

    estado = 'CORRECTO' if correcto else 'ERROR'

    print(f'[{estado}] {nombre}')


# ==========================================
# PRUEBA 1: RENOVACION CONCURRENTE
# ==========================================

def prueba_renovacion():

    print()

    print('=' * 65)

    print('PRUEBA 1: RENOVACION CONCURRENTE')

    print('=' * 65)

    request = crear_solicitud()

    token = generar_captcha_seguro(request)

    clave = obtener_clave_original(
        request,
        token
    )

    claves_prueba.add(clave)

    request.session.save()

    session_key = request.session.session_key

    sesiones_prueba.add(session_key)

    barrera = Barrier(TOTAL_HILOS)

    def renovar(numero):

        close_old_connections()

        try:

            solicitud = crear_solicitud()

            solicitud.session = type(
                request.session
            )(
                session_key=session_key
            )

            # Cargar la sesion antes de sincronizar.

            solicitud.session.items()

            barrera.wait(timeout=60)

            datos = reemplazar_captcha_seguro(
                solicitud,
                token
            )

            return numero, datos

        finally:

            connections.close_all()

    with ThreadPoolExecutor(
        max_workers=TOTAL_HILOS
    ) as ejecutor:

        respuestas = list(
            ejecutor.map(
                renovar,
                range(1, TOTAL_HILOS + 1)
            )
        )

    exitosas = []

    rechazadas = 0

    for numero, datos in respuestas:

        if datos is not None:

            exitosas.append(datos)

            nueva_clave = obtener_clave_original(
                request,
                datos['key']
            )

            claves_prueba.add(nueva_clave)

            estado = 'PERMITIDA'

        else:

            rechazadas += 1

            estado = 'RECHAZADA'

        print(
            f'Solicitud {numero:02d}: {estado}'
        )

    print()

    print(f'Exitosas: {len(exitosas)}')

    print(f'Rechazadas: {rechazadas}')

    verificar(
        'Una sola renovacion permitida',
        len(exitosas) == 1
    )

    verificar(
        'Diecinueve renovaciones rechazadas',
        rechazadas == TOTAL_HILOS - 1
    )

    verificar(
        'CAPTCHA anterior eliminado',
        not CaptchaStore.objects.filter(
            hashkey=clave
        ).exists()
    )

    if len(exitosas) == 1:

        nuevo_token = exitosas[0]['key']

        nueva_clave = obtener_clave_original(
            request,
            nuevo_token
        )

        captcha = CaptchaStore.objects.filter(
            hashkey=nueva_clave
        ).first()

        verificar(
            'Nuevo CAPTCHA almacenado',
            captcha is not None
        )

        if captcha is not None:

            verificar(
                'Nuevo CAPTCHA funcional',
                validar_captcha_seguro(
                    request,
                    nuevo_token,
                    captcha.response
                )
            )

            verificar(
                'Nuevo CAPTCHA consumido',
                not CaptchaStore.objects.filter(
                    hashkey=nueva_clave
                ).exists()
            )

        else:

            verificar(
                'Nuevo CAPTCHA funcional',
                False
            )

            verificar(
                'Nuevo CAPTCHA consumido',
                False
            )

    else:

        verificar(
            'Nuevo CAPTCHA almacenado',
            False
        )

        verificar(
            'Nuevo CAPTCHA funcional',
            False
        )

        verificar(
            'Nuevo CAPTCHA consumido',
            False
        )


# ==========================================
# PRUEBA 2: LIMITACION HTTP CONCURRENTE
# ==========================================

def prueba_limitador():

    print()

    print('=' * 65)

    print('PRUEBA 2: LIMITACION HTTP POR IP')

    print('=' * 65)

    ControlSolicitud.objects.filter(
        direccion_ip=IP_PRUEBA
    ).delete()

    barrera = Barrier(TOTAL_HILOS)

    def enviar_solicitud(numero):

        close_old_connections()

        try:

            cliente = Client(
                HTTP_HOST='localhost',
                REMOTE_ADDR=IP_PRUEBA
            )

            barrera.wait(timeout=60)

            # GET no genera nuevos CAPTCHA.
            # Permite probar el middleware HTTP
            # sin crear registros innecesarios.

            respuesta = cliente.get(
                '/captcha/refresh/'
            )

            return (
                numero,
                respuesta.status_code,
                respuesta.headers.get(
                    'Retry-After'
                )
            )

        finally:

            connections.close_all()

    with ThreadPoolExecutor(
        max_workers=TOTAL_HILOS
    ) as ejecutor:

        respuestas = list(
            ejecutor.map(
                enviar_solicitud,
                range(1, TOTAL_HILOS + 1)
            )
        )

    permitidas = 0

    bloqueadas = 0

    otros = 0

    cabeceras_validas = True

    for numero, codigo, espera in respuestas:

        print(
            f'Solicitud {numero:02d}: '
            f'HTTP {codigo}'
        )

        if codigo == 405:

            permitidas += 1

        elif codigo == 429:

            bloqueadas += 1

            if not espera or not espera.isdigit():

                cabeceras_validas = False

            elif int(espera) <= 0:

                cabeceras_validas = False

        else:

            otros += 1

    print()

    print(f'Permitidas: {permitidas}')

    print(f'Bloqueadas: {bloqueadas}')

    print(f'Otros resultados: {otros}')

    verificar(
        'Diez solicitudes superan el limitador',
        permitidas == 10
    )

    verificar(
        'Diez solicitudes bloqueadas HTTP 429',
        bloqueadas == 10
    )

    verificar(
        'Sin respuestas inesperadas',
        otros == 0
    )

    verificar(
        'Cabecera Retry-After correcta',
        bloqueadas > 0 and cabeceras_validas
    )

    control = ControlSolicitud.objects.filter(

        direccion_ip=IP_PRUEBA,

        recurso=(
            ControlSolicitud.Recurso.CAPTCHA_REFRESH
        )

    ).first()

    verificar(
        'Contador PostgreSQL igual a diez',
        control is not None
        and control.cantidad == 10
    )


# ==========================================
# EJECUCION PRINCIPAL
# ==========================================

def main():

    print('=' * 65)

    print('PLATAFORMA BI INSTITUCIONAL')

    print('PRUEBAS CONCURRENTES DE SEGURIDAD')

    print('=' * 65)

    try:

        prueba_renovacion()

        prueba_limitador()

        total = len(resultados)

        correctas = sum(resultados)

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

        CaptchaStore.objects.filter(
            hashkey__in=claves_prueba
        ).delete()

        Session.objects.filter(
            session_key__in=sesiones_prueba
        ).delete()

        ControlSolicitud.objects.filter(
            direccion_ip=IP_PRUEBA
        ).delete()

        connections.close_all()

        print()

        print('Registros de prueba eliminados.')


if __name__ == '__main__':

    sys.exit(main())
