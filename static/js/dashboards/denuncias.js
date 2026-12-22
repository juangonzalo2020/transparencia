"use strict";

document.addEventListener("DOMContentLoaded", function () {

    const dashboard = document.querySelector(".db-denuncias");

    const elementoDatos = document.getElementById(
        "datos-graficos-denuncias"
    );

    if (!dashboard || !elementoDatos) {
        return;
    }

    const botones = Array.from(
        dashboard.querySelectorAll("[data-panel]")
    );

    const paneles = Array.from(
        dashboard.querySelectorAll(".db-panel")
    );

    const formulario = document.getElementById(
        "formulario-denuncias"
    );

    const estadoCarga = document.getElementById(
        "estado-carga"
    );

    let datos = {};

    let panelActual = "resumen";

    let enviando = false;


    // ==========================================
    // CARGAR DATOS JSON
    // ==========================================

    try {

        datos = JSON.parse(elementoDatos.textContent);

    } catch (error) {

        console.error(
            "No fue posible interpretar los gráficos.",
            error
        );

        return;

    }


    // ==========================================
    // CONFIGURACION GENERAL DE PLOTLY
    // ==========================================

    const configuracion = {

        responsive: true,

        displaylogo: false,

        displayModeBar: true,

        scrollZoom: false,

        modeBarButtonsToRemove: [
            "toImage",
            "sendDataToCloud"
        ]

    };


    // ==========================================
    // MENSAJE DE ERROR
    // ==========================================

    function mostrarError(contenedor) {

        contenedor.textContent =
            "No fue posible cargar este gráfico.";

        contenedor.classList.add(
            "db-error-grafico"
        );

    }


    // ==========================================
    // RENDERIZAR GRAFICO
    // ==========================================

    async function renderizarGrafico(contenedor) {

        const nombre = contenedor.dataset.grafico;

        if (contenedor.dataset.renderizado === "true") {

            if (
                window.Plotly &&
                contenedor.classList.contains("js-plotly-plot")
            ) {

                try {

                    await Plotly.Plots.resize(contenedor);

                } catch (error) {

                    console.error(
                        "Error al ajustar gráfico:",
                        nombre,
                        error
                    );

                }

            }

            return;

        }

        if (contenedor.dataset.procesando === "true") {

            return;

        }

        if (!window.Plotly || !datos[nombre]) {

            mostrarError(contenedor);

            return;

        }

        contenedor.dataset.procesando = "true";

        try {

            await Plotly.newPlot(

                contenedor,

                datos[nombre].data,

                datos[nombre].layout,

                configuracion

            );

            contenedor.dataset.renderizado = "true";

        } catch (error) {

            mostrarError(contenedor);

            console.error(
                "Error al renderizar gráfico:",
                nombre,
                error
            );

        } finally {

            contenedor.dataset.procesando = "false";

        }

    }


    // ==========================================
    // RENDERIZAR PANEL VISIBLE
    // ==========================================

    function renderizarPanel(panel) {

        if (!panel || panel.hidden) {

            return;

        }

        panel.querySelectorAll("[data-grafico]")

            .forEach(function (contenedor) {

                renderizarGrafico(contenedor);

            });

    }


    // ==========================================
    // ACTIVAR PESTAÑA
    // ==========================================

    function activarPanel(nombre, actualizarHash = true) {

        const destino = paneles.find(

            function (panel) {

                return panel.id === nombre;

            }

        );

        if (!destino) {

            return;

        }

        panelActual = nombre;

        paneles.forEach(function (panel) {

            panel.hidden = panel !== destino;

        });

        botones.forEach(function (boton) {

            const seleccionado =
                boton.dataset.panel === nombre;

            boton.setAttribute(
                "aria-selected",
                seleccionado ? "true" : "false"
            );

            boton.tabIndex = seleccionado ? 0 : -1;

        });

        if (actualizarHash) {

            history.replaceState(

                null,

                "",

                location.pathname +
                location.search +
                "#" + nombre

            );

        }

        requestAnimationFrame(function () {

            renderizarPanel(destino);

        });

    }


    // ==========================================
    // EVENTOS DE PESTAÑAS
    // ==========================================

    botones.forEach(function (boton, indice) {

        boton.addEventListener("click", function () {

            activarPanel(boton.dataset.panel);

        });

        boton.addEventListener("keydown", function (evento) {

            let siguiente;

            switch (evento.key) {

                case "ArrowRight":

                    siguiente =
                        (indice + 1) % botones.length;

                    break;

                case "ArrowLeft":

                    siguiente =
                        (indice - 1 + botones.length)
                        % botones.length;

                    break;

                case "Home":

                    siguiente = 0;

                    break;

                case "End":

                    siguiente = botones.length - 1;

                    break;

                default:

                    return;

            }

            evento.preventDefault();

            const nuevoBoton = botones[siguiente];

            activarPanel(nuevoBoton.dataset.panel);

            nuevoBoton.focus();

        });

    });
    // ==========================================
    // MOSTRAR INDICADOR DE CARGA
    // ==========================================

    function mostrarCarga() {

        if (estadoCarga) {

            estadoCarga.hidden = false;

        }

        if (formulario) {

            formulario.setAttribute(
                "aria-busy",
                "true"
            );

        }

    }


    // ==========================================
    // OCULTAR INDICADOR DE CARGA
    // ==========================================

    function ocultarCarga() {

        if (estadoCarga) {

            estadoCarga.hidden = true;

        }

        if (formulario) {

            formulario.removeAttribute(
                "aria-busy"
            );

        }

        enviando = false;

    }


    // ==========================================
    // ACTUALIZACION AUTOMATICA DE FILTROS
    // ==========================================

    if (formulario) {

        formulario.addEventListener(
            "submit",
            function (evento) {

                evento.preventDefault();

                if (enviando) {

                    return;

                }

                enviando = true;

                formulario.action =

                    location.pathname

                    + "#"

                    + panelActual;

                mostrarCarga();

                // Permitir que el navegador muestre
                // el indicador antes de enviar la consulta.

                requestAnimationFrame(function () {

                    requestAnimationFrame(function () {

                        HTMLFormElement.prototype.submit.call(
                            formulario
                        );

                    });

                });

            }
        );

        formulario.querySelectorAll("select")

            .forEach(function (select) {

                select.addEventListener(
                    "change",
                    function () {

                        if (!enviando) {

                            formulario.requestSubmit();

                        }

                    }
                );

            });

    }


    // ==========================================
    // LIMPIAR FILTROS CON INDICADOR DE CARGA
    // ==========================================

    const botonLimpiar = document.getElementById(
        "limpiar-filtros"
    );

    if (botonLimpiar) {

        botonLimpiar.addEventListener(
            "click",
            function (evento) {

                if (
                    evento.ctrlKey ||
                    evento.metaKey ||
                    evento.shiftKey ||
                    evento.altKey
                ) {

                    return;

                }

                evento.preventDefault();

                if (enviando) {

                    return;

                }

                enviando = true;

                mostrarCarga();

                const destino = new URL(

                    botonLimpiar.href,

                    window.location.href

                );

                destino.hash = panelActual;

                requestAnimationFrame(function () {

                    requestAnimationFrame(function () {

                        window.location.assign(
                            destino.href
                        );

                    });

                });

            }
        );

    }


    // ==========================================
    // RESTAURAR ESTADO AL REGRESAR A LA PAGINA
    // ==========================================

    window.addEventListener(
        "pageshow",
        function () {

            ocultarCarga();

        }
    );
    // ==========================================
    // PESTAÑA INICIAL
    // ==========================================

    const inicial = location.hash.replace("#", "");

    const existePanel = paneles.some(function (panel) {

        return panel.id === inicial;

    });

    activarPanel(

        existePanel ? inicial : "resumen",

        false

    );

});