
import os
import sys

from pathlib import Path
from threading import Barrier, Lock
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser

BASE_DIR = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(BASE_DIR))

os.environ.setdefault(
    'DJANGO_SETTINGS_MODULE',
    'config.settings'
)

import django

django.setup()

from django.conf import settings
from django.test import Client
from django.db import close_old_connections, connections
from django.contrib.sessions.models import Session

from captcha.models import CaptchaStore
from usuarios.models import ControlSolicitud


IP_PRUEBA = '192.0.2.140'
TOTAL_SOLICITUDES = 20


class CaptchaParser(HTMLParser):

    token = None

    def handle_starttag(self, tag, attrs):

        atributos = dict(attrs)

        if (
            tag == 'input'
            and atributos.get('name') == 'captcha_0'
        ):
            self.token = atributos.get('value')


def main():

    claves = set()
    session_key = None
    bloqueo = Lock()

    ControlSolicitud.objects.filter(
        direccion_ip=IP_PRUEBA
    ).delete()

    try:

        cliente = Client(
            enforce_csrf_checks=True,
            HTTP_HOST='localhost',
            REMOTE_ADDR=IP_PRUEBA
        )

        pagina = cliente.get('/cuentas/login/')

        if pagina.status_code != 200:
            raise RuntimeError(
                f'Error al cargar formulario: '
                f'HTTP {pagina.status_code}'
            )

        session_key = cliente.session.session_key

        parser = CaptchaParser()

        parser.feed(
            pagina.content.decode('utf-8')
        )

        token = parser.token

        if not token:
            raise RuntimeError(
                'No se encontro el token CAPTCHA.'
            )

        clave_anterior = token.rsplit(':', 1)[0]

        claves.add(clave_anterior)

        cookies = {
            nombre: cookie.value
            for nombre, cookie in cliente.cookies.items()
        }

        csrf = cookies[settings.CSRF_COOKIE_NAME]

        barrera = Barrier(TOTAL_SOLICITUDES)

        def renovar(numero):

            close_old_connections()

            try:

                c = Client(
                    enforce_csrf_checks=True,
                    HTTP_HOST='localhost',
                    REMOTE_ADDR=IP_PRUEBA
                )

                # Asignacion correcta de cookies.

                for nombre, valor in cookies.items():
                    c.cookies[nombre] = valor

                barrera.wait(timeout=60)

                respuesta = c.post(
                    '/captcha/refresh/',
                    {
                        'clave_anterior': token
                    },
                    HTTP_X_CSRFTOKEN=csrf,
                    HTTP_X_REQUESTED_WITH='XMLHttpRequest'
                )

                if respuesta.status_code == 200:

                    nuevo_token = respuesta.json()['key']

                    nueva_clave = nuevo_token.rsplit(
                        ':', 1
                    )[0]

                    with bloqueo:
                        claves.add(nueva_clave)

                return (
                    numero,
                    respuesta.status_code
                )

            finally:

                connections.close_all()

        print('=' * 60)
        print('PLATAFORMA BI INSTITUCIONAL')
        print('PRUEBA HTTP CONCURRENTE CAPTCHA')
        print('=' * 60)

        with ThreadPoolExecutor(
            max_workers=TOTAL_SOLICITUDES
        ) as ejecutor:

            resultados = list(
                ejecutor.map(
                    renovar,
                    range(1, TOTAL_SOLICITUDES + 1)
                )
            )

        contador = Counter()

        for numero, codigo in resultados:

            contador[codigo] += 1

            print(
                f'Solicitud {numero:02d}: HTTP {codigo}'
            )

        print()
        print('=' * 60)
        print('RESULTADOS')
        print('=' * 60)

        print('HTTP 200:', contador[200])
        print('HTTP 409:', contador[409])
        print('HTTP 429:', contador[429])

        otros = sum(
            cantidad
            for codigo, cantidad in contador.items()
            if codigo not in (200, 409, 429)
        )

        print('Otros resultados:', otros)

        anterior_eliminado = (
            not CaptchaStore.objects.filter(
                hashkey=clave_anterior
            ).exists()
        )

        print(
            'CAPTCHA anterior eliminado:',
            anterior_eliminado
        )

        control = ControlSolicitud.objects.filter(
            direccion_ip=IP_PRUEBA,
            recurso=ControlSolicitud.Recurso.CAPTCHA_REFRESH
        ).first()

        contador_correcto = (
            control is not None
            and control.cantidad == 10
        )

        print(
            'Contador PostgreSQL correcto:',
            contador_correcto
        )

        correcto = (
            contador[200] == 1
            and contador[409] == 9
            and contador[429] == 10
            and otros == 0
            and anterior_eliminado
            and contador_correcto
        )

        print()
        print('=' * 60)

        print(
            'RESULTADO FINAL:',
            'CORRECTO' if correcto else 'ERROR'
        )

        print('=' * 60)

        return 0 if correcto else 1

    finally:

        CaptchaStore.objects.filter(
            hashkey__in=claves
        ).delete()

        if session_key:

            Session.objects.filter(
                session_key=session_key
            ).delete()

        ControlSolicitud.objects.filter(
            direccion_ip=IP_PRUEBA
        ).delete()

        connections.close_all()

        print('Registros de prueba eliminados.')


if __name__ == '__main__':

    sys.exit(main())
