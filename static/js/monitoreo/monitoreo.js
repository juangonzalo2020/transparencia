"use strict";


// ==========================================
// PANEL CENTRALIZADO DE MONITOREO
// ==========================================

document.addEventListener("DOMContentLoaded", function () {

    const elementoDatos = document.getElementById(
        "datos-graficos-monitoreo"
    );

    const elementoError = document.getElementById(
        "monitoreo-error-graficos"
    );

    const contenedores = {

        evolucion: "grafico-evolucion",

        criticidad: "grafico-criticidad",

        estados: "grafico-estados",

        reglas: "grafico-reglas",

        usuarios: "grafico-usuarios",

        direcciones_ip: "grafico-direcciones-ip"

    };


    // ======================================
    // MOSTRAR MENSAJES DE ERROR
    // ======================================

    function mostrarError(mensaje) {

        if (!elementoError) {

            return;

        }

        elementoError.textContent = mensaje;

        elementoError.hidden = false;

    }


    // ======================================
    // VERIFICAR CONTENEDORES DISPONIBLES
    // ======================================

    const existenGraficos = Object.values(
        contenedores
    ).some(function (id) {

        return document.getElementById(id) !== null;

    });

    if (!existenGraficos) {

        return;

    }


    // ======================================
    // VERIFICAR PLOTLY
    // ======================================

    if (
        typeof window.Plotly === "undefined"
    ) {

        mostrarError(
            "No fue posible cargar la librería de gráficos."
        );

        return;

    }


    // ======================================
    // RECUPERAR DATOS JSON
    // ======================================

    if (!elementoDatos) {

        mostrarError(
            "No se encontraron los datos estadísticos."
        );

        return;

    }

    let datos;

    try {

        datos = JSON.parse(
            elementoDatos.textContent
        );

    } catch (error) {

        mostrarError(
            "No fue posible interpretar los datos estadísticos."
        );

        return;

    }

    if (
        !datos ||
        typeof datos !== "object" ||
        Array.isArray(datos)
    ) {

        mostrarError(
            "Los datos estadísticos no tienen un formato válido."
        );

        return;

    }


    // ======================================
    // CONFIGURACION GENERAL DE PLOTLY
    // ======================================

    const configuracion = {

        responsive: true,

        displaylogo: false,

        displayModeBar: true,

        scrollZoom: false,

        modeBarButtonsToRemove: [

            "toImage",

            "select2d",

            "lasso2d",

            "sendDataToCloud"

        ]

    };


    // ======================================
    // RENDERIZAR GRAFICOS
    // ======================================

    Object.entries(contenedores).forEach(

        function ([nombre, id]) {

            const contenedor = document.getElementById(
                id
            );

            if (!contenedor) {

                return;

            }

            const figura = datos[nombre];

            if (
                !figura ||
                !Array.isArray(figura.data)
            ) {

                mostrarError(
                    "Uno o más gráficos no tienen datos válidos."
                );

                return;

            }

            const layout = Object.assign(

                {},

                figura.layout || {},

                {

                    autosize: true

                }

            );

            delete layout.width;

            try {

                Promise.resolve(

                    window.Plotly.newPlot(

                        contenedor,

                        figura.data,

                        layout,

                        configuracion

                    )

                ).catch(function () {

                    mostrarError(
                        "No fue posible visualizar uno o más gráficos."
                    );

                });

            } catch (error) {

                mostrarError(
                    "No fue posible visualizar uno o más gráficos."
                );

            }

        }

    );

});