import logging

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html
from .admin_acciones import AdminAccionesImportacionesMixin

from auditoria.models import EventoAuditoria
from auditoria.servicios import registrar_evento

from .models import ImportacionDenuncia
from .forms import ImportacionDenunciaForm

from .carga_archivos import (
    guardar_archivo_privado,
    obtener_ruta_importacion,
    calcular_hash_archivo,
    simular_archivo,
)


logger = logging.getLogger(__name__)


class AdminCargaImportacionesMixin(
    AdminAccionesImportacionesMixin
):

    # ==========================================
    # RUTAS ADMINISTRATIVAS
    # ==========================================

    def get_urls(self):

        urls = [

            path(
                'cargar/',
                self.admin_site.admin_view(
                    self.cargar_importacion
                ),
                name='denuncias_bi_importaciondenuncia_cargar',
            ),

            path(
                '<uuid:codigo>/revision/',
                self.admin_site.admin_view(
                    self.revisar_importacion
                ),
                name='denuncias_bi_importaciondenuncia_revision',
            ),

        ]

        return urls + super().get_urls()


    # ==========================================
    # CONTROL DE ACCESO
    # ==========================================

    def verificar_acceso(self, request):

        if not self.usuario_autorizado(request):

            raise PermissionDenied(
                'No tiene permisos para gestionar importaciones.'
            )


    # ==========================================
    # ENLACE DE REVISION
    # ==========================================

    def enlace_revision(self, obj):

        url = reverse(
            'admin:denuncias_bi_importaciondenuncia_revision',
            args=[obj.codigo],
        )

        return format_html(
            '<a href="{}">Ver resultados</a>',
            url,
        )

    enlace_revision.short_description = 'Resultados'


    # ==========================================
    # REGISTRO OBLIGATORIO DE AUDITORIA
    # ==========================================

    def auditar_importacion(
        self,
        request,
        importacion,
        accion,
        resultado,
        descripcion,
        cantidad=None,
    ):

        registrar_evento(

            accion=accion,

            resultado=resultado,

            request=request,

            modulo='denuncias_bi',

            recurso=(
                f'importacion_denuncias:{importacion.codigo}'
            ),

            descripcion=descripcion,

            detalles={
                'dashboard': 'seguimiento-denuncias',
            },

            cantidad_registros=cantidad,

            codigo_http=302,

            obligatorio=True,

        )


    # ==========================================
    # VALIDACION DEL ARCHIVO
    # ==========================================

    def validar_importacion(self, request, importacion):

        resumen = None

        error_validacion = False

        try:

            ruta = obtener_ruta_importacion(
                importacion.codigo
            )

            if calcular_hash_archivo(ruta) != importacion.sha256:

                raise ValueError(
                    'Integridad del archivo incorrecta.'
                )

            resumen = simular_archivo(
                ruta,
                importacion.zona_horaria,
            )

            if calcular_hash_archivo(ruta) != importacion.sha256:

                raise ValueError(
                    'El archivo cambio durante la validacion.'
                )

        except Exception as error:

            error_validacion = True

            logger.warning(
                'Error de validacion de importacion %s: %s',
                importacion.codigo,
                type(error).__name__,
            )

        with transaction.atomic():

            registro = (
                ImportacionDenuncia.objects
                .select_for_update()
                .get(pk=importacion.pk)
            )

            if registro.estado != ImportacionDenuncia.Estado.RECIBIDA:

                return registro

            if error_validacion:

                registro.estado = (
                    ImportacionDenuncia.Estado.FALLIDA
                )

                registro.mensaje_error = (
                    'No fue posible validar el archivo Excel. '
                    'Verifique su contenido y formato.'
                )

                registro.save(
                    update_fields=[
                        'estado',
                        'mensaje_error',
                        'fecha_actualizacion',
                    ]
                )

                self.auditar_importacion(

                    request=request,

                    importacion=registro,

                    accion=(
                        EventoAuditoria.Accion.VALIDACION_IMPORTACION
                    ),

                    resultado=(
                        EventoAuditoria.Resultado.FALLIDO
                    ),

                    descripcion=(
                        'Validacion de archivo de denuncias fallida.'
                    ),

                )

            else:

                registro.estado = (
                    ImportacionDenuncia.Estado.VALIDADA
                )

                registro.resumen_validacion = resumen

                registro.fecha_validacion = timezone.now()

                registro.save(
                    update_fields=[
                        'estado',
                        'resumen_validacion',
                        'fecha_validacion',
                        'fecha_actualizacion',
                    ]
                )

                self.auditar_importacion(

                    request=request,

                    importacion=registro,

                    accion=(
                        EventoAuditoria.Accion.VALIDACION_IMPORTACION
                    ),

                    resultado=(
                        EventoAuditoria.Resultado.EXITOSO
                    ),

                    descripcion=(
                        'Archivo de denuncias validado correctamente.'
                    ),

                    cantidad=resumen['registros_validos'],

                )

        return registro


    # ==========================================
    # CARGA DEL ARCHIVO EXCEL
    # ==========================================

    def cargar_importacion(self, request):

        self.verificar_acceso(request)

        if request.method not in ('GET', 'POST'):

            return HttpResponseNotAllowed(
                ['GET', 'POST']
            )

        if request.method == 'POST':

            formulario = ImportacionDenunciaForm(
                request.POST,
                request.FILES,
            )

            if formulario.is_valid():

                informacion = None

                try:

                    informacion = guardar_archivo_privado(
                        formulario.cleaned_data['archivo']
                    )

                    with transaction.atomic():

                        importacion = ImportacionDenuncia.objects.create(

                            codigo=informacion['codigo'],

                            nombre_archivo=informacion['nombre_archivo'],

                            sha256=informacion['sha256'],

                            tamano_bytes=informacion['tamano_bytes'],

                            zona_horaria=formulario.cleaned_data[
                                'zona_horaria'
                            ],

                            usuario=request.user,

                            estado=(
                                ImportacionDenuncia.Estado.RECIBIDA
                            ),

                        )

                        self.auditar_importacion(

                            request=request,

                            importacion=importacion,

                            accion=(
                                EventoAuditoria.Accion.CARGA_IMPORTACION
                            ),

                            resultado=(
                                EventoAuditoria.Resultado.EXITOSO
                            ),

                            descripcion=(
                                'Carga de archivo para importacion '
                                'de denuncias.'
                            ),

                        )

                except Exception as error:

                    logger.error(
                        'Error durante carga de importacion: %s',
                        type(error).__name__,
                    )

                    if informacion is not None:

                        try:

                            existe = ImportacionDenuncia.objects.filter(
                                codigo=informacion['codigo']
                            ).exists()

                            if not existe:

                                informacion['ruta'].unlink(
                                    missing_ok=True
                                )

                        except Exception as error_limpieza:

                            logger.error(
                                'No se pudo verificar o limpiar '
                                'el archivo privado: %s',
                                type(error_limpieza).__name__,
                            )

                    formulario.add_error(
                        None,
                        'No fue posible registrar la importacion.'
                    )

                else:

                    try:

                        importacion = self.validar_importacion(
                            request,
                            importacion,
                        )

                        if importacion.estado == (
                            ImportacionDenuncia.Estado.VALIDADA
                        ):

                            self.message_user(
                                request,
                                'Archivo validado correctamente.',
                                level=messages.SUCCESS,
                            )

                        else:

                            self.message_user(
                                request,
                                'El archivo no supero la validacion.',
                                level=messages.WARNING,
                            )

                    except Exception as error:

                        logger.error(
                            'Error registrando la validacion: %s',
                            type(error).__name__,
                        )

                        self.message_user(
                            request,
                            'No se pudo completar la validacion.',
                            level=messages.ERROR,
                        )

                    return redirect(
                        'admin:denuncias_bi_importaciondenuncia_revision',
                        codigo=importacion.codigo,
                    )

        else:

            formulario = ImportacionDenunciaForm()

        contexto = {

            **self.admin_site.each_context(request),

            'title': 'Cargar archivo de denuncias',

            'opts': self.model._meta,

            'formulario': formulario,

        }

        return TemplateResponse(

            request,

            'admin/denuncias_bi/importaciondenuncia/cargar.html',

            contexto,

        )


    # ==========================================
    # VISTA PREVIA DE RESULTADOS
    # ==========================================

    def revisar_importacion(self, request, codigo):

        self.verificar_acceso(request)

        if request.method != 'GET':

            return HttpResponseNotAllowed(['GET'])

        importacion = get_object_or_404(
            ImportacionDenuncia,
            codigo=codigo,
        )

        contexto = {

            **self.admin_site.each_context(request),

            'title': 'Resultados de la importacion',

            'opts': self.model._meta,

            'importacion': importacion,

            'resumen': importacion.resumen_validacion,

        }

        return TemplateResponse(

            request,

            'admin/denuncias_bi/importaciondenuncia/revision.html',

            contexto,

        )