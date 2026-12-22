from django import forms

from django.contrib.admin.widgets import (
    FilteredSelectMultiple
)

from django.db import connection

from .models import AccesoDenunciasAdmin


# ==========================================
# CATALOGO DE ENTIDADES SITPRECO
# ==========================================

def obtener_entidades_catalogo():

    with connection.cursor() as cursor:

        cursor.execute("""

            SELECT

                id,

                codigo,

                nombre

            FROM sitpreco.entidades_admin

            ORDER BY nombre, codigo, id

        """)

        resultado = cursor.fetchall()

    entidades = []

    for entidad_id, codigo, nombre in resultado:

        if codigo is not None:

            etiqueta = f"{codigo} - {nombre}"

        else:

            etiqueta = nombre

        entidades.append((

            str(entidad_id),

            etiqueta,

        ))

    return entidades


# ==========================================
# FORMULARIO DE ACCESOS
# ==========================================

class AccesoDenunciasAdminForm(forms.ModelForm):

    entidades = forms.MultipleChoiceField(

        label="Entidades autorizadas",

        required=False,

        choices=[],

        widget=FilteredSelectMultiple(

            "Entidades",

            is_stacked=False

        ),

        help_text=(

            "Seleccione las entidades a las que "

            "podrá acceder el operador cuando el "

            "alcance sea por entidades asignadas."

        ),

    )


    class Meta:

        model = AccesoDenunciasAdmin

        fields = (

            "usuario",

            "alcance",

            "activo",

            "puede_ver_detalle",

            "puede_ver_participantes",

            "puede_ver_documentos",

            "puede_ver_contactos",

            "puede_ver_responsables",

        )


    def __init__(self, *args, **kwargs):

        super().__init__(*args, **kwargs)

        self.fields["entidades"].choices = (

            obtener_entidades_catalogo()

        )

        if self.instance.pk:

            self.fields["entidades"].initial = [

                str(entidad_id)

                for entidad_id in

                self.instance.entidades_asignadas.filter(

                    activo=True

                ).values_list(

                    "entidad_id",

                    flat=True

                )

            ]


    # ======================================
    # VALIDAR CONFIGURACION DE ACCESO
    # ======================================

    def clean(self):

        datos = super().clean()

        alcance = datos.get("alcance")

        activo = datos.get("activo")

        entidades = datos.get("entidades") or []

        detalle = datos.get(

            "puede_ver_detalle"

        )

        participantes = datos.get(

            "puede_ver_participantes"

        )

        documentos = datos.get(

            "puede_ver_documentos"

        )

        contactos = datos.get(

            "puede_ver_contactos"

        )

        responsables = datos.get(

            "puede_ver_responsables"

        )


        # ACCESO POR ENTIDADES

        if (

            activo

            and alcance == AccesoDenunciasAdmin.Alcance.ENTIDADES

            and not entidades

        ):

            self.add_error(

                "entidades",

                "Debe seleccionar al menos una entidad."

            )


        # ACCESO NACIONAL

        if alcance == AccesoDenunciasAdmin.Alcance.NACIONAL:

            datos["entidades"] = []


        # PARTICIPANTES

        if participantes and not detalle:

            self.add_error(

                "puede_ver_participantes",

                "Debe habilitar primero el permiso de detalle."

            )


        # DOCUMENTOS

        if documentos and not participantes:

            self.add_error(

                "puede_ver_documentos",

                "Debe habilitar el permiso de participantes."

            )


        # CONTACTOS

        if contactos and not participantes:

            self.add_error(

                "puede_ver_contactos",

                "Debe habilitar el permiso de participantes."

            )


        # RESPONSABLES

        if responsables and not detalle:

            self.add_error(

                "puede_ver_responsables",

                "Debe habilitar primero el permiso de detalle."

            )


        return datos