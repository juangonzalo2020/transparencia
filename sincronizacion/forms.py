import base64
import binascii
import json
import re
import time

from django import forms


class SincronizacionSITPRECOForm(forms.Form):

    token = forms.CharField(

        label="Bearer Token SITPRECO",

        max_length=16384,

        widget=forms.PasswordInput(

            render_value=False,

            attrs={

                "placeholder": "Introduzca el token vigente",

                "autocomplete": "off",

                "spellcheck": "false",

                "class": "campo-token",

            }
        ),

        error_messages={

            "required": "Debe introducir el token de SITPRECO.",

            "max_length": "El token tiene una longitud incorrecta.",

        }
    )

    permitir_diferencia_publicos = forms.BooleanField(

        label=(
            "Autorizar la diferencia del contador "
            "compatible con las relaciones de roles"
        ),

        required=False,

        initial=False,

    )

    # ======================================
    # VALIDAR TOKEN
    # ======================================

    def clean_token(self):

        token = self.cleaned_data["token"].strip()

        if token.lower().startswith("bearer "):

            token = token[7:].strip()

        if not re.fullmatch(
            r"[A-Za-z0-9_-]+\."
            r"[A-Za-z0-9_-]+\."
            r"[A-Za-z0-9_-]+",
            token
        ):

            raise forms.ValidationError(
                "El formato del token JWT no es válido."
            )

        # ==================================
        # LEER FECHA DE VENCIMIENTO
        # ==================================

        try:

            payload = token.split(".")[1]

            payload += "=" * (
                -len(payload) % 4
            )

            contenido = base64.urlsafe_b64decode(
                payload
            )

            datos = json.loads(
                contenido.decode("utf-8")
            )

            exp = datos.get("exp")

            if type(exp) is not int:

                raise ValueError()

        except (
            ValueError,
            AttributeError,
            TypeError,
            UnicodeError,
            binascii.Error
        ):

            raise forms.ValidationError(
                "No se pudo verificar "
                "el vencimiento del token."
            )

        # ==================================
        # VERIFICAR VIGENCIA
        # ==================================

        tiempo_restante = exp - time.time()

        if tiempo_restante <= 0:

            raise forms.ValidationError(
                "El token ha vencido. "
                "Obtenga uno nuevo desde SITPRECO."
            )

        if tiempo_restante < 300:

            raise forms.ValidationError(
                "El token tiene menos de cinco minutos "
                "de vigencia. Obtenga uno nuevo."
            )

        return token


class SincronizacionTransparenciaForm(SincronizacionSITPRECOForm):
    modulos = forms.MultipleChoiceField(
        label="Módulos a actualizar",
        choices=[
            ("funcionarios", "Funcionarios públicos, financieros y catálogo de entidades"),
            ("denuncias", "Denuncias SITPRECO: estadísticas y seguimiento"),
        ],
        initial=["funcionarios", "denuncias"],
        widget=forms.CheckboxSelectMultiple,
        required=True,
    )

    def clean(self):
        datos = super().clean()
        if datos.get("permitir_diferencia_publicos") and (
            "funcionarios" not in datos.get("modulos", [])
        ):
            self.add_error(
                "permitir_diferencia_publicos",
                "Esta autorización solo corresponde al módulo de funcionarios."
            )
        return datos


class SincronizacionAdministrativaForm(SincronizacionSITPRECOForm):
    permitir_diferencia_publicos = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["token"].label = "Bearer Token SITPRECO Administración"
