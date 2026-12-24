
from pathlib import Path
from datetime import timedelta
import os

from dotenv import load_dotenv


# ==========================================
# PLATAFORMA BI INSTITUCIONAL
# CONFIGURACION GENERAL DJANGO
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

# Cargar variables de entorno
load_dotenv(BASE_DIR / '.env')


# ==========================================
# CONFIGURACION DEL ENTORNO
# ==========================================

SECRET_KEY = os.environ['DJANGO_SECRET_KEY']

DEBUG = os.getenv(
    'DJANGO_DEBUG',
    'False'
).lower() == 'true'

ALLOWED_HOSTS = [
    '127.0.0.1',
    'localhost',
    '172.18.217.72',
    'portal-estadistico.presidencia.gob.bo',
]

# ==========================================
# APLICACIONES INSTALADAS
# ==========================================

INSTALLED_APPS = [

    # Aplicaciones nativas de Django
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.humanize',
    'sincronizacion',
'denuncias_bi.apps.DenunciasBiConfig',
    # Aplicaciones de seguridad
    'captcha',
    'axes',
'monitoreo.apps.MonitoreoConfig',
    # Aplicaciones de la Plataforma BI
    'usuarios',
    'panel',
    'dashboards',
    'auditoria',
    'reportes',
'accesos_denuncias.apps.AccesosDenunciasConfig',

]


# ==========================================
# MIDDLEWARE
# ORDEN OPTIMIZADO DE SEGURIDAD
# ==========================================

MIDDLEWARE = [

    # Seguridad general HTTP
    'django.middleware.security.SecurityMiddleware',

    # Proteccion contra clickjacking
    'django.middleware.clickjacking.XFrameOptionsMiddleware',

    # Control temprano de solicitudes
    'usuarios.middleware.SeguridadSolicitudesMiddleware',

    # Gestion de sesiones
    'django.contrib.sessions.middleware.SessionMiddleware',

    # Procesamiento general
    'django.middleware.common.CommonMiddleware',

    # Proteccion CSRF
    'django.middleware.csrf.CsrfViewMiddleware',

    # Autenticacion de usuarios
    'django.contrib.auth.middleware.AuthenticationMiddleware',

    # Mensajes institucionales
    'django.contrib.messages.middleware.MessageMiddleware',

    # Proteccion contra fuerza bruta
    'axes.middleware.AxesMiddleware',

]

# ==========================================
# CONFIGURACION DE RUTAS
# ==========================================

ROOT_URLCONF = 'config.urls'

WSGI_APPLICATION = 'config.wsgi.application'


# ==========================================
# CONFIGURACION DE PLANTILLAS
# ==========================================

TEMPLATES = [
    {
        'BACKEND': (
            'django.template.backends.django.DjangoTemplates'
        ),

        'DIRS': [
            BASE_DIR / 'templates',
        ],

        'APP_DIRS': True,

        'OPTIONS': {

            'context_processors': [

                'django.template.context_processors.request',

                'django.contrib.auth.context_processors.auth',

                'django.contrib.messages.context_processors.messages',

            ],

        },
    },
]


# ==========================================
# BASE DE DATOS POSTGRESQL
# ==========================================

DATABASES = {

    'default': {

        'ENGINE': 'django.db.backends.postgresql',

        'NAME': os.getenv('DB_NAME'),

        'USER': os.getenv('DB_USER'),

        'PASSWORD': os.getenv('DB_PASSWORD'),

        'HOST': os.getenv(
            'DB_HOST',
            '127.0.0.1'
        ),

        'PORT': os.getenv(
            'DB_PORT',
            '5432'
        ),

        # Separacion de datos institucionales
        # y tablas propias de la plataforma.

        'OPTIONS': {

            'options': '-c search_path=plataforma,public',

        },

    }

}


# ==========================================
# MODELO PERSONALIZADO DE USUARIOS
# ==========================================

AUTH_USER_MODEL = 'usuarios.Usuario'


# ==========================================
# BACKENDS DE AUTENTICACION
# ==========================================

AUTHENTICATION_BACKENDS = [

    # Proteccion contra fuerza bruta
    'axes.backends.AxesStandaloneBackend',

    # Autenticacion nativa de Django
    'django.contrib.auth.backends.ModelBackend',

]


# ==========================================
# POLITICA DE CONTRASENAS
# ==========================================

AUTH_PASSWORD_VALIDATORS = [

    # Evitar contrasenas similares a los
    # datos personales del usuario.

    {
        'NAME': (
            'django.contrib.auth.password_validation.'
            'UserAttributeSimilarityValidator'
        ),
    },

    # Longitud minima de 12 caracteres.

    {
        'NAME': (
            'django.contrib.auth.password_validation.'
            'MinimumLengthValidator'
        ),

        'OPTIONS': {
            'min_length': 12,
        },
    },

    # Evitar contrasenas comunes.

    {
        'NAME': (
            'django.contrib.auth.password_validation.'
            'CommonPasswordValidator'
        ),
    },

    # Evitar contrasenas exclusivamente numericas.

    {
        'NAME': (
            'django.contrib.auth.password_validation.'
            'NumericPasswordValidator'
        ),
    },

]


# ==========================================
# CONFIGURACION REGIONAL
# ==========================================

LANGUAGE_CODE = 'es-bo'

TIME_ZONE = 'America/La_Paz'

USE_I18N = True

USE_TZ = True


# ==========================================
# ARCHIVOS ESTATICOS
# ==========================================

STATIC_URL = '/static/'

STATICFILES_DIRS = [

    BASE_DIR / 'static',

]

STATIC_ROOT = BASE_DIR / 'staticfiles'


# ==========================================
# ARCHIVOS MULTIMEDIA
# ==========================================

MEDIA_URL = '/media/'

MEDIA_ROOT = BASE_DIR / 'media'


# ==========================================
# REDIRECCIONES DE AUTENTICACION
# ==========================================

LOGIN_URL = '/cuentas/login/'

LOGIN_REDIRECT_URL = '/panel/'

LOGOUT_REDIRECT_URL = '/cuentas/login/'


# ==========================================
# SEGURIDAD Y GESTION DE SESIONES
# ==========================================

# Almacenamiento de sesiones en PostgreSQL.

SESSION_ENGINE = (
    'django.contrib.sessions.backends.db'
)

# Duracion de sesion: 30 minutos.

SESSION_COOKIE_AGE = 1800

# Renovar la vigencia de la sesion
# en cada solicitud correspondiente.

SESSION_SAVE_EVERY_REQUEST = True

# Expirar la cookie al cerrar el navegador.

SESSION_EXPIRE_AT_BROWSER_CLOSE = True

# Impedir acceso a la cookie de sesion
# mediante JavaScript.

SESSION_COOKIE_HTTPONLY = True

# Proteccion de cookies entre sitios.

SESSION_COOKIE_SAMESITE = 'Lax'

# Cookies seguras cuando DEBUG es False.
# Requiere HTTPS en produccion.

SESSION_COOKIE_SECURE = not DEBUG


# ==========================================
# PROTECCION CSRF
# ==========================================

CSRF_COOKIE_SAMESITE = 'Lax'

CSRF_COOKIE_SECURE = not DEBUG

CSRF_COOKIE_HTTPONLY = False


# ==========================================
# ENCABEZADOS DE SEGURIDAD HTTP
# ==========================================

# Impedir interpretaciones incorrectas
# del tipo de contenido.

SECURE_CONTENT_TYPE_NOSNIFF = True

# Impedir que la plataforma sea incrustada
# dentro de marcos de otros sitios.

X_FRAME_OPTIONS = 'DENY'

# Restringir informacion de referencia
# hacia otros sitios.

SECURE_REFERRER_POLICY = 'same-origin'


# ==========================================
# CONFIGURACION HTTPS
# ENTORNO LOCAL DE DESARROLLO
# ==========================================

# Estos parametros seran revisados durante
# el despliegue institucional en produccion.

SECURE_SSL_REDIRECT = not DEBUG

SECURE_HSTS_SECONDS = 0

SECURE_HSTS_INCLUDE_SUBDOMAINS = False

SECURE_HSTS_PRELOAD = False


# ==========================================
# CAPTCHA DE SEGURIDAD INSTITUCIONAL
# ==========================================

CAPTCHA_CHALLENGE_FUNCT = (
    'captcha.helpers.random_char_challenge'
)

# Cantidad de caracteres.

CAPTCHA_LENGTH = 6

# Dimensiones de la imagen.

CAPTCHA_IMAGE_SIZE = (220, 65)

# Tamano de fuente.

CAPTCHA_FONT_SIZE = 36

# Colores institucionales.

CAPTCHA_BACKGROUND_COLOR = '#F7F5EF'

CAPTCHA_FOREGROUND_COLOR = '#303030'

# Vigencia del CAPTCHA: 5 minutos.

CAPTCHA_TIMEOUT = 5

# Rotacion de caracteres.

CAPTCHA_LETTER_ROTATION = (-20, 20)

# Filtros de imagen.

CAPTCHA_FILTER_FUNCTIONS = (

    'captcha.helpers.post_smooth',

)

# Distorsion visual.

CAPTCHA_NOISE_FUNCTIONS = (

    'captcha.helpers.noise_arcs',

    'captcha.helpers.noise_dots',

)

# Deshabilitar el modo de pruebas.

CAPTCHA_TEST_MODE = False

# Generar un CAPTCHA independiente
# para cada nueva solicitud.

CAPTCHA_GET_FROM_POOL = False


# ==========================================
# PROTECCION CONTRA ATAQUES DE FUERZA BRUTA
# DJANGO AXES
# ==========================================

# Activar proteccion.

AXES_ENABLED = True

# Numero maximo de intentos fallidos.

AXES_FAILURE_LIMIT = 5

# Tiempo de bloqueo temporal.

AXES_COOLOFF_TIME = timedelta(minutes=15)

# Bloquear al alcanzar el limite.

AXES_LOCK_OUT_AT_FAILURE = True

# Identificar por combinacion de usuario e IP.

AXES_LOCKOUT_PARAMETERS = [

    ['username', 'ip_address'],

]

# No prolongar el bloqueo por nuevos
# intentos durante el periodo bloqueado.

AXES_RESET_COOL_OFF_ON_FAILURE_DURING_LOCKOUT = False

# Utilizar la politica de expiracion
# basada en el tiempo de bloqueo configurado.

AXES_USE_ATTEMPT_EXPIRATION = False

# Reiniciar contador despues de un
# inicio de sesion exitoso.

AXES_RESET_ON_SUCCESS = True

# Almacenamiento persistente en PostgreSQL.

AXES_HANDLER = (
    'axes.handlers.database.AxesDatabaseHandler'
)

# Campo utilizado para identificar al usuario.

AXES_USERNAME_FORM_FIELD = 'username'

# Codigo HTTP para solicitudes bloqueadas.

AXES_HTTP_RESPONSE_CODE = 429

# Mensaje institucional de bloqueo.

AXES_LOCKOUT_MESSAGE = (

    'Se ha superado el número máximo de intentos '

    'de inicio de sesión. Intente nuevamente '

    'después de 15 minutos.'

)


# ==========================================
# AXES - PROTECCION DE DATOS SENSIBLES
# ==========================================

AXES_SENSITIVE_PARAMETERS = [

    # Identificacion
    'username',
    'ip_address',

    # Contrasenas
    'password',
    'password1',
    'password2',
    'old_password',
    'new_password1',
    'new_password2',

    # CAPTCHA
    'captcha',
    'captcha_0',
    'captcha_1',
    'clave_anterior',

    # Proteccion CSRF
    'csrfmiddlewaretoken',
    'csrf_token',

    # Tokens de autenticacion
    'token',
    'access_token',
    'refresh_token',
    'authorization',

    # Sesiones y secretos
    'sessionid',
    'secret',
    'secret_key',
    'api_key',

]


# ==========================================
# CONFIGURACION DE CLAVES PRIMARIAS
# ==========================================

DEFAULT_AUTO_FIELD = (
    'django.db.models.BigAutoField'
)
# ==========================================
# CONFIGURACION SMTP INSTITUCIONAL
# ==========================================

EMAIL_BACKEND = (
    'django.core.mail.backends.smtp.EmailBackend'
)

EMAIL_HOST = os.getenv(
    'EMAIL_HOST',
    'smtp.gmail.com'
)

EMAIL_PORT = int(
    os.getenv('EMAIL_PORT', '587')
)

EMAIL_HOST_USER = os.getenv(
    'EMAIL_HOST_USER',
    ''
)

EMAIL_HOST_PASSWORD = os.getenv(
    'EMAIL_HOST_PASSWORD',
    ''
)

EMAIL_USE_TLS = os.getenv(
    'EMAIL_USE_TLS',
    'True'
).strip().lower() == 'true'

EMAIL_USE_SSL = os.getenv(
    'EMAIL_USE_SSL',
    'False'
).strip().lower() == 'true'

EMAIL_TIMEOUT = int(
    os.getenv('EMAIL_TIMEOUT', '15')
)

DEFAULT_FROM_EMAIL = os.getenv(
    'DEFAULT_FROM_EMAIL',
    EMAIL_HOST_USER
)

SERVER_EMAIL = DEFAULT_FROM_EMAIL


# ==========================================
# NOTIFICACIONES DE MONITOREO Y SEGURIDAD
# ==========================================

MONITOREO_NOTIFICACIONES_HABILITADAS = os.getenv(
    'MONITOREO_NOTIFICACIONES_HABILITADAS',
    'False'
).strip().lower() == 'true'

MONITOREO_URL_BASE = os.getenv(
    'MONITOREO_URL_BASE',
    'https://portal-estadistico.presidencia.gob.bo'
).rstrip('/')


# ==========================================
# CONEXION RESTRINGIDA DE DENUNCIAS SITPRECO
# ==========================================

import os

from copy import deepcopy
from dotenv import dotenv_values


_config_detalle = dotenv_values(
    BASE_DIR / ".env"
)


_usuario_detalle = os.environ.get(

    "SITPRECO_DETALLE_DB_USER",

    _config_detalle.get(
        "SITPRECO_DETALLE_DB_USER"
    )

)


_password_detalle = os.environ.get(

    "SITPRECO_DETALLE_DB_PASSWORD",

    _config_detalle.get(
        "SITPRECO_DETALLE_DB_PASSWORD"
    )

)


if _usuario_detalle and _password_detalle:

    DATABASES["denuncias_detalle"] = deepcopy(

        DATABASES["default"]

    )

    DATABASES["denuncias_detalle"].update({

        "USER": _usuario_detalle,

        "PASSWORD": _password_detalle,

        "CONN_MAX_AGE": 0,

        "ATOMIC_REQUESTS": False,

    })

# ==========================================
# CONEXION DE SINCRONIZACION DENUNCIAS ADMIN
# ==========================================

import os

from copy import deepcopy
from dotenv import dotenv_values


_config_sync_denuncias = dotenv_values(
    BASE_DIR / ".env"
)


_usuario_sync_denuncias = os.environ.get(

    "SITPRECO_SYNC_DB_USER",

    _config_sync_denuncias.get(
        "SITPRECO_SYNC_DB_USER"
    )

)


_password_sync_denuncias = os.environ.get(

    "SITPRECO_SYNC_DB_PASSWORD",

    _config_sync_denuncias.get(
        "SITPRECO_SYNC_DB_PASSWORD"
    )

)


if _usuario_sync_denuncias and _password_sync_denuncias:

    DATABASES["denuncias_sync"] = deepcopy(

        DATABASES["default"]

    )

    DATABASES["denuncias_sync"].update({

        "USER": _usuario_sync_denuncias,

        "PASSWORD": _password_sync_denuncias,

        "CONN_MAX_AGE": 0,

        "ATOMIC_REQUESTS": False,

    })

# ==========================================
# CONEXION DE SINCRONIZACION DENUNCIAS ADMIN
# ==========================================

import os

from copy import deepcopy
from dotenv import dotenv_values


_config_sync_denuncias = dotenv_values(
    BASE_DIR / ".env"
)


_usuario_sync_denuncias = os.environ.get(

    "SITPRECO_SYNC_DB_USER",

    _config_sync_denuncias.get(
        "SITPRECO_SYNC_DB_USER"
    )

)


_password_sync_denuncias = os.environ.get(

    "SITPRECO_SYNC_DB_PASSWORD",

    _config_sync_denuncias.get(
        "SITPRECO_SYNC_DB_PASSWORD"
    )

)


if _usuario_sync_denuncias and _password_sync_denuncias:

    DATABASES["denuncias_sync"] = deepcopy(

        DATABASES["default"]

    )

    DATABASES["denuncias_sync"].update({

        "USER": _usuario_sync_denuncias,

        "PASSWORD": _password_sync_denuncias,

        "CONN_MAX_AGE": 0,

        "ATOMIC_REQUESTS": False,

    })

# === Conexion exclusiva de lectura integral de denuncias ===
import os as _os_integral
from copy import deepcopy as _copiar_integral

_password_integral = _os_integral.environ.get("SITPRECO_INTEGRAL_DB_PASSWORD", "")
if _password_integral:
    DATABASES["denuncias_integral"] = _copiar_integral(DATABASES["denuncias_detalle"])
    DATABASES["denuncias_integral"].update({
        "USER": "app_bi_denuncias_integral",
        "PASSWORD": _password_integral,
        "CONN_MAX_AGE": 0,
    })
    DATABASES["denuncias_integral"].get("OPTIONS", {}).pop("assume_role", None)
del _password_integral
