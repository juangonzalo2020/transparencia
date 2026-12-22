document.addEventListener('DOMContentLoaded', function () {

    'use strict';

    const indicador = document.getElementById(
        'bi-procesamiento-automatico'
    );

    if (!indicador) {
        return;
    }

    const INTERVALO_ACTUALIZACION = 8000;

    let enviandoFormulario = false;

    document.querySelectorAll(
        '.bi-importacion form'
    ).forEach(function (formulario) {

        formulario.addEventListener(
            'submit',
            function () {

                enviandoFormulario = true;

            }
        );

    });

    function actualizarEstado() {

        const formularioActivo = document.activeElement
            && document.activeElement.closest(
                '.bi-importacion form'
            );

        const confirmacionMarcada = document.querySelector(
            '.bi-importacion input[type="checkbox"]:checked'
        );

        if (
            document.hidden
            || enviandoFormulario
            || formularioActivo
            || confirmacionMarcada
        ) {

            window.setTimeout(
                actualizarEstado,
                INTERVALO_ACTUALIZACION
            );

            return;

        }

        window.location.reload();

    }

    window.setTimeout(
        actualizarEstado,
        INTERVALO_ACTUALIZACION
    );

});