from django import forms
from django.core.exceptions import ValidationError

from monitoreo.models import ReglaDeteccion
from monitoreo.validadores import validar_regla


class ReglaDeteccionAdminForm(forms.ModelForm):

    class Meta:

        model = ReglaDeteccion

        fields = (
            'nombre',
            'descripcion',
            'criticidad',
            'umbral',
            'ventana_minutos',
            'intervalo_repeticion_minutos',
            'configuracion',
            'activa',
            'notificar',
        )

        widgets = {

            'descripcion': forms.Textarea(
                attrs={'rows': 4}
            ),

            'configuracion': forms.Textarea(
                attrs={
                    'rows': 12,
                    'cols': 80,
                    'style': 'font-family: monospace;',
                    'spellcheck': 'false',
                }
            ),

        }

        help_texts = {

            'umbral': (
                'Cantidad mínima de eventos o registros '
                'necesarios para generar una detección.'
            ),

            'ventana_minutos': (
                'Periodo de evaluación de los eventos, '
                'expresado en minutos.'
            ),

            'intervalo_repeticion_minutos': (
                'Intervalo de repetición de alertas, '
                'expresado en minutos.'
            ),

            'configuracion': (
                'Parámetros JSON autorizados '
                'para el detector seleccionado.'
            ),

            'activa': (
                'Habilita la evaluación de esta regla '
                'durante la ejecución del motor.'
            ),

            'notificar': (
                'Habilita las notificaciones de seguridad '
                'cuando el servicio esté disponible.'
            ),

        }

    def clean(self):

        datos = super().clean()

        if self.errors:
            return datos

        regla = ReglaDeteccion(
            codigo=self.instance.codigo,
            tipo=self.instance.tipo,
        )

        for campo in self.Meta.fields:

            if campo in datos:

                setattr(
                    regla,
                    campo,
                    datos[campo],
                )

        try:

            validar_regla(regla)

        except ValidationError as error:

            for campo, mensajes in error.message_dict.items():

                self.add_error(
                    campo if campo in self.fields else None,
                    mensajes,
                )

        return datos