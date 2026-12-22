
(function () {

    "use strict";

    function mostrarError(mensaje) {

        const elemento = document.getElementById(
            "auditoria-error-graficos"
        );

        if (elemento) {

            elemento.textContent = mensaje;

            elemento.hidden = false;

        }

    }


    async function inicializarGraficos() {

        const elementoDatos = document.getElementById(
            "datos-graficos-auditoria"
        );

        const contenedorPrincipal = document.getElementById(
            "grafico-actividad-diaria"
        );

        if (!elementoDatos || !contenedorPrincipal) {

            return;

        }

        if (typeof window.Plotly === "undefined") {

            mostrarError(
                "No fue posible cargar la biblioteca de gráficos."
            );

            return;

        }

        let graficos;

        try {

            graficos = JSON.parse(
                elementoDatos.textContent
            );

        } catch (error) {

            mostrarError(
                "No fue posible interpretar los datos estadísticos."
            );

            return;

        }

        const contenedores = {

            actividad_diaria: "grafico-actividad-diaria",

            resultados: "grafico-resultados",

            acciones: "grafico-acciones",

            modulos: "grafico-modulos",

            exportaciones: "grafico-exportaciones",

            usuarios: "grafico-usuarios"

        };

        const configuracion = {

            responsive: true,

            displaylogo: false,

            displayModeBar: true,

            scrollZoom: false,

            modeBarButtonsToRemove: [

                "lasso2d",

                "select2d"

            ],

            toImageButtonOptions: {

                format: "png",

                filename: "auditoria_plataforma_bi",

                scale: 2

            }

        };

        const tareas = Object.entries(
            contenedores
        ).map(async function ([nombre, id]) {

            const contenedor = document.getElementById(id);

            const figura = graficos[nombre];

            if (!contenedor || !figura) {

                return;

            }

            try {

                await window.Plotly.newPlot(

                    contenedor,

                    figura.data || [],

                    figura.layout || {},

                    configuracion

                );

            } catch (error) {

                contenedor.textContent =
                    "No fue posible mostrar este gráfico.";

                mostrarError(
                    "Uno o más gráficos no pudieron cargarse."
                );

            }

        });

        await Promise.allSettled(tareas);

    }


    if (document.readyState === "loading") {

        document.addEventListener(

            "DOMContentLoaded",

            inicializarGraficos,

            { once: true }

        );

    } else {

        inicializarGraficos();

    }

})();
