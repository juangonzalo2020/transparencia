import uuid

from types import SimpleNamespace

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.utils import timezone

from monitoreo.models import Criticidad, EstadoAlerta
from monitoreo.plantillas_correo import renderizar_correo_alerta


# Datos exclusivamente ficticios.

alerta = SimpleNamespace(
    codigo=uuid.uuid4(),
    criticidad=Criticidad.ALTA,
    estado=EstadoAlerta.NUEVA,
    fecha_deteccion=timezone.now(),
)


# Generar contenido institucional.

correo = renderizar_correo_alerta(alerta)

print("ASUNTO:", correo.asunto)
print("URL:", correo.url_alerta)


# Preparar correo de prueba.

mensaje = EmailMultiAlternatives(
    subject=f"[PRUEBA FICTICIA] {correo.asunto}",
    body=correo.contenido_texto,
    from_email=settings.DEFAULT_FROM_EMAIL,
    to=["jgrodrigueza2016@gmail.com"],
)

mensaje.attach_alternative(
    correo.contenido_html,
    "text/html",
)


# Envio manual de prueba.

resultado = mensaje.send(fail_silently=False)

print("CORREOS ENVIADOS:", resultado)