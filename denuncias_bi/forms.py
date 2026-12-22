from pathlib import Path

from django import forms

from denuncias_bi.models import ImportacionDenuncia


# ==========================================================
# LIMITES DE CARGA
# ==========================================================

MAXIMO_ARCHIVO = 30 * 1024 * 1024


# ==========================================================
# FORMULARIO DE IMPORTACION
# ==========================================================

class ImportacionDenunciaForm(forms.Form):

    archivo = forms.FileField(

        label='Archivo Excel',

        max_length=255,

        required=True,

        widget=forms.ClearableFileInput(

            attrs={

                'accept': '.xlsx',

                'class': 'archivo-excel',

            }

        ),

        help_text=(

            'Seleccione un archivo XLSX. '

            'Tamaño máximo: 30 MB.'

        ),

    )


    zona_horaria = forms.ChoiceField(

        label='Zona horaria del archivo',

        choices=ImportacionDenuncia.ZonaHoraria.choices,

        initial=ImportacionDenuncia.ZonaHoraria.BOLIVIA,

        required=True,

    )


    # ======================================================
    # VALIDAR ARCHIVO
    # ======================================================

    def clean_archivo(self):

        archivo = self.cleaned_data['archivo']

        extension = Path(
            archivo.name
        ).suffix.lower()

        if extension != '.xlsx':

            raise forms.ValidationError(

                'Solo se permiten archivos Excel XLSX.'

            )

        if archivo.size <= 0:

            raise forms.ValidationError(

                'El archivo está vacío.'

            )

        if archivo.size > MAXIMO_ARCHIVO:

            raise forms.ValidationError(

                'El archivo supera el tamaño máximo de 30 MB.'

            )

        return archivo