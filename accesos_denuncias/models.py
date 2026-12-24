from django.conf import settings
from django.db import models


# ==========================================
# PERMISOS DE DENUNCIAS ADMINISTRATIVAS
# ==========================================

class AccesoDenunciasAdmin(models.Model):

    class Alcance(models.TextChoices):

        NACIONAL = (
            "NACIONAL",
            "Todas las entidades"
        )

        ENTIDADES = (
            "ENTIDADES",
            "Entidades asignadas"
        )


    usuario = models.OneToOneField(

        settings.AUTH_USER_MODEL,

        on_delete=models.CASCADE,

        related_name="acceso_denuncias_admin",

        verbose_name="Usuario",

    )


    alcance = models.CharField(

        max_length=20,

        choices=Alcance.choices,

        default=Alcance.ENTIDADES,

        verbose_name="Alcance de consulta",

    )


    puede_ver_detalle = models.BooleanField(

        default=False,

        verbose_name="Puede ver detalle de denuncia",

    )


    puede_ver_participantes = models.BooleanField(

        default=False,

        verbose_name="Puede ver participantes",

    )


    puede_ver_documentos = models.BooleanField(

        default=False,

        verbose_name="Puede ver documentos de identidad",

    )


    puede_ver_contactos = models.BooleanField(

        default=False,

        verbose_name="Puede ver datos de contacto",

    )


    puede_ver_reservadas = models.BooleanField(
        default=False,
        verbose_name="Puede realizar consultas integrales",
        help_text="Incluye registros reservados, anónimos y eliminados dentro del alcance autorizado.",
    )


    puede_ver_responsables = models.BooleanField(

        default=False,

        verbose_name="Puede ver funcionarios responsables",

    )


    activo = models.BooleanField(

        default=False,

        verbose_name="Acceso activo",

    )


    asignado_por = models.ForeignKey(

        settings.AUTH_USER_MODEL,

        on_delete=models.SET_NULL,

        null=True,

        blank=True,

        related_name="accesos_denuncias_asignados",

        verbose_name="Asignado por",

    )


    fecha_asignacion = models.DateTimeField(

        auto_now_add=True

    )


    fecha_actualizacion = models.DateTimeField(

        auto_now=True

    )


    class Meta:

        db_table = "accesos_denuncias_admin"

        verbose_name = "Acceso a denuncias administrativas"

        verbose_name_plural = "Accesos a denuncias administrativas"

        ordering = ["usuario__username"]

        constraints = [

            models.CheckConstraint(
                condition=(
                    models.Q(puede_ver_reservadas=False)
                    | models.Q(puede_ver_detalle=True)
                ),
                name="da_integral_requiere_detalle",
            ),

            # VALIDAR ALCANCE

            models.CheckConstraint(

                condition=models.Q(

                    alcance__in=[
                        "NACIONAL",
                        "ENTIDADES"
                    ]

                ),

                name="da_alcance_valido",

            ),

            # PARTICIPANTES REQUIERE DETALLE

            models.CheckConstraint(

                condition=(

                    models.Q(
                        puede_ver_participantes=False
                    )

                    |

                    models.Q(
                        puede_ver_detalle=True
                    )

                ),

                name="da_participantes_requiere_detalle",

            ),

            # DOCUMENTOS REQUIERE PARTICIPANTES

            models.CheckConstraint(

                condition=(

                    models.Q(
                        puede_ver_documentos=False
                    )

                    |

                    models.Q(
                        puede_ver_participantes=True
                    )

                ),

                name="da_documentos_requiere_participantes",

            ),

            # CONTACTOS REQUIERE PARTICIPANTES

            models.CheckConstraint(

                condition=(

                    models.Q(
                        puede_ver_contactos=False
                    )

                    |

                    models.Q(
                        puede_ver_participantes=True
                    )

                ),

                name="da_contactos_requiere_participantes",

            ),

            # RESPONSABLES REQUIERE DETALLE

            models.CheckConstraint(

                condition=(

                    models.Q(
                        puede_ver_responsables=False
                    )

                    |

                    models.Q(
                        puede_ver_detalle=True
                    )

                ),

                name="da_responsables_requiere_detalle",

            ),

        ]


    def __str__(self):

        return (

            f"{self.usuario.username} - "

            f"{self.get_alcance_display()}"

        )


# ==========================================
# ENTIDADES ASIGNADAS POR OPERADOR
# ==========================================

class EntidadAccesoDenuncias(models.Model):

    acceso = models.ForeignKey(

        AccesoDenunciasAdmin,

        on_delete=models.CASCADE,

        related_name="entidades_asignadas",

        verbose_name="Acceso",

    )


    entidad_id = models.UUIDField(

        verbose_name="Identificador de entidad",

        db_index=True,

    )


    activo = models.BooleanField(

        default=True,

        verbose_name="Entidad autorizada",

    )


    fecha_asignacion = models.DateTimeField(

        auto_now_add=True

    )


    fecha_actualizacion = models.DateTimeField(

        auto_now=True

    )


    class Meta:

        db_table = "accesos_denuncias_entidades"

        verbose_name = "Entidad autorizada"

        verbose_name_plural = "Entidades autorizadas"

        ordering = ["entidad_id"]

        constraints = [

            models.UniqueConstraint(

                fields=[
                    "acceso",
                    "entidad_id"
                ],

                name="da_entidad_acceso_unico",

            ),

        ]


    def __str__(self):

        return (

            f"{self.acceso.usuario.username} - "

            f"{self.entidad_id}"

        )