import logging

from django.contrib import messages
from django.db import transaction
from django.http import Http404, HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect
from django.urls import path
from django.utils import timezone

from auditoria.models import EventoAuditoria

from .models import ImportacionDenuncia

from .carga_archivos import (
    obtener_ruta_importacion,
    calcular_hash_archivo,
)


logger = logging.getLogger(__name__)


class AdminAccionesImportacionesMixin:

    # ==========================================
    # RUTAS ADMINISTRATIVAS
    # ==========================================

    def get_urls(self):

        urls = [

            path(
                '<uuid:codigo>/confirmar/',
                self.admin_site.admin_view(
                    self.confirmar_importacion
                ),
                name='denuncias_bi_importaciondenuncia_confirmar',
            ),

            path(
                '<uuid:codigo>/cancelar/',
                self.admin_site.admin_view(
                    self.cancelar_importacion
                ),
                name='denuncias_bi_importaciondenuncia_cancelar',
            ),

        ]

        return urls + super().get_urls()


    # ==========================================
    # REDIRECCION A RESULTADOS
    # ==========================================

    def volver_revision(self, codigo):

        return redirect(
            'admin:denuncias_bi_importaciondenuncia_revision',
            codigo=codigo,
        )


    # ==========================================
    # CONFIRMACION DE IMPORTACION
    # ==========================================

    def confirmar_importacion(self, request, codigo):

        self.verificar_acceso(request)

        if request.method != 'POST':

            return HttpResponseNotAllowed(['POST'])

        if request.POST.get('confirmacion') != 'SI':

            self.message_user(
                request,
                'Debe confirmar expresamente la importacion.',
                level=messages.WARNING,
            )

            return self.volver_revision(codigo)

        try:

            with transaction.atomic():

                importacion = get_object_or_404(

                    ImportacionDenuncia.objects.select_for_update(),

                    codigo=codigo,

                )

                # VERIFICAR ESTADO ACTUAL

                if importacion.estado != (
                    ImportacionDenuncia.Estado.VALIDADA
                ):

                    self.message_user(
                        request,
                        'La importacion no puede ser confirmada '
                        'en su estado actual.',
                        level=messages.WARNING,
                    )

                    return self.volver_revision(codigo)

                # VERIFICAR VALIDACION PREVIA

                if not importacion.resumen_validacion:

                    self.message_user(
                        request,
                        'No existe un resultado de validacion.',
                        level=messages.ERROR,
                    )

                    return self.volver_revision(codigo)

                # VERIFICAR INTEGRIDAD DEL ARCHIVO

                ruta = obtener_ruta_importacion(
                    importacion.codigo
                )

                if not ruta.is_file():

                    self.message_user(
                        request,
                        'El archivo original no esta disponible.',
                        level=messages.ERROR,
                    )

                    return self.volver_revision(codigo)

                if calcular_hash_archivo(ruta) != importacion.sha256:

                    self.message_user(
                        request,
                        'El archivo fue modificado despues de '
                        'su validacion. Debe cancelar la importacion.',
                        level=messages.ERROR,
                    )

                    return self.volver_revision(codigo)

                # REGISTRAR CONFIRMACION

                importacion.estado = (
                    ImportacionDenuncia.Estado.SOLICITADA
                )

                importacion.confirmado_por = request.user

                importacion.fecha_confirmacion = timezone.now()

                importacion.save(

                    update_fields=[

                        'estado',

                        'confirmado_por',

                        'fecha_confirmacion',

                        'fecha_actualizacion',

                    ]

                )

                # AUDITORIA OBLIGATORIA

                self.auditar_importacion(

                    request=request,

                    importacion=importacion,

                    accion=(
                        EventoAuditoria.Accion.CONFIRMACION_IMPORTACION
                    ),

                    resultado=(
                        EventoAuditoria.Resultado.EXITOSO
                    ),

                    descripcion=(
                        'Importacion de denuncias confirmada '
                        'por un administrador.'
                    ),

                    cantidad=importacion.resumen_validacion.get(
                        'registros_validos',
                        0,
                    ),

                )

        except Http404:

            raise

        except Exception as error:

            logger.error(
                'Error confirmando importacion %s: %s',
                codigo,
                type(error).__name__,
            )

            self.message_user(
                request,
                'No fue posible confirmar la importacion.',
                level=messages.ERROR,
            )

        else:

            self.message_user(

                request,

                'Importacion confirmada correctamente. '
                'Pendiente de procesamiento.',

                level=messages.SUCCESS,

            )

        return self.volver_revision(codigo)


    # ==========================================
    # CANCELACION DE IMPORTACION
    # ==========================================

    def cancelar_importacion(self, request, codigo):

        self.verificar_acceso(request)

        if request.method != 'POST':

            return HttpResponseNotAllowed(['POST'])

        if request.POST.get('cancelacion') != 'SI':

            self.message_user(
                request,
                'Debe confirmar expresamente la cancelacion.',
                level=messages.WARNING,
            )

            return self.volver_revision(codigo)

        try:

            with transaction.atomic():

                importacion = get_object_or_404(

                    ImportacionDenuncia.objects.select_for_update(),

                    codigo=codigo,

                )

                estados_permitidos = (

                    ImportacionDenuncia.Estado.RECIBIDA,

                    ImportacionDenuncia.Estado.VALIDADA,

                    ImportacionDenuncia.Estado.SOLICITADA,

                )

                if importacion.estado not in estados_permitidos:

                    self.message_user(
                        request,
                        'La importacion no puede ser cancelada '
                        'en su estado actual.',
                        level=messages.WARNING,
                    )

                    return self.volver_revision(codigo)

                importacion.estado = (
                    ImportacionDenuncia.Estado.CANCELADA
                )

                importacion.save(

                    update_fields=[

                        'estado',

                        'fecha_actualizacion',

                    ]

                )

                # AUDITORIA OBLIGATORIA

                self.auditar_importacion(

                    request=request,

                    importacion=importacion,

                    accion=(
                        EventoAuditoria.Accion.CANCELACION_IMPORTACION
                    ),

                    resultado=(
                        EventoAuditoria.Resultado.EXITOSO
                    ),

                    descripcion=(
                        'Importacion de denuncias cancelada '
                        'por un administrador.'
                    ),

                )

        except Http404:

            raise

        except Exception as error:

            logger.error(
                'Error cancelando importacion %s: %s',
                codigo,
                type(error).__name__,
            )

            self.message_user(
                request,
                'No fue posible cancelar la importacion.',
                level=messages.ERROR,
            )

        else:

            self.message_user(
                request,
                'Importacion cancelada correctamente.',
                level=messages.SUCCESS,
            )

        return self.volver_revision(codigo)