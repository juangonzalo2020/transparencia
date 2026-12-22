"use strict";

document.addEventListener("DOMContentLoaded", function () {

    const entrada = document.getElementById(
        "participante"
    );

    const sugerencias = document.getElementById(
        "sugerencias-participantes"
    );

    const formulario = document.getElementById(
        "form-filtros-denuncias"
    );


    if (!entrada || !sugerencias || !formulario) {

        return;

    }


    let temporizador = null;

    let controlador = null;

    let secuencia = 0;

    let botones = [];

    let indiceActivo = -1;


    // ==========================================
    // CERRAR SUGERENCIAS
    // ==========================================

    function cerrar() {

        sugerencias.hidden = true;

        entrada.setAttribute(
            "aria-expanded",
            "false"
        );

        entrada.removeAttribute(
            "aria-activedescendant"
        );

        indiceActivo = -1;

    }


    // ==========================================
    // CANCELAR CONSULTAS PENDIENTES
    // ==========================================

    function cancelar() {

        clearTimeout(temporizador);

        secuencia++;

        if (controlador) {

            controlador.abort();

            controlador = null;

        }

    }


    // ==========================================
    // MOSTRAR MENSAJE
    // ==========================================

    function mostrarMensaje(mensaje) {

        sugerencias.replaceChildren();

        botones = [];

        indiceActivo = -1;

        const elemento = document.createElement(
            "div"
        );

        elemento.className = "da-sugerencia-vacia";

        elemento.textContent = mensaje;

        sugerencias.appendChild(elemento);

        sugerencias.hidden = false;

        entrada.setAttribute(
            "aria-expanded",
            "true"
        );

    }


    // ==========================================
    // SELECCIONAR PARTICIPANTE
    // ==========================================

    function seleccionar(nombre) {

        cancelar();

        entrada.value = nombre;

        cerrar();

        formulario.requestSubmit();

    }


    // ==========================================
    // MOSTRAR RESULTADOS
    // ==========================================

    function mostrarResultados(resultados) {

        sugerencias.replaceChildren();

        botones = [];

        indiceActivo = -1;


        if (!resultados.length) {

            mostrarMensaje(

                "No se encontraron participantes."

            );

            return;

        }


        resultados.forEach(function (item, indice) {

            const boton = document.createElement(
                "button"
            );

            boton.type = "button";

            boton.id = "participante-opcion-" + indice;

            boton.className = "da-sugerencia";

            boton.setAttribute(
                "role",
                "option"
            );

            boton.setAttribute(
                "aria-selected",
                "false"
            );

            boton.textContent = item.nombre;


            boton.addEventListener(

                "click",

                function () {

                    seleccionar(item.nombre);

                }

            );


            sugerencias.appendChild(boton);

            botones.push(boton);

        });


        sugerencias.hidden = false;

        entrada.setAttribute(
            "aria-expanded",
            "true"
        );

    }


    // ==========================================
    // BUSCAR PARTICIPANTES
    // ==========================================

    async function buscar(termino, solicitud) {

        if (solicitud !== secuencia) {

            return;

        }


        const csrf = formulario.querySelector(

            'input[name="csrfmiddlewaretoken"]'

        );


        if (!csrf) {

            mostrarMensaje(

                "No se pudo validar la solicitud."

            );

            return;

        }


        controlador = new AbortController();

        mostrarMensaje(

            "Buscando participantes..."

        );


        const parametros = new URLSearchParams();

        parametros.set("q", termino);


        // CONSERVAR FILTROS GENERALES

        const campos = [

            "gestion",

            "codigo",

            "fecha_desde",

            "fecha_hasta",

            "entidad_registradora",

            "entidad_involucrada",

            "entidad_asignada",

            "departamento_registro",

            "departamento_hecho",

            "municipio",

            "estado",

            "estado_admision",

            "estado_investigacion",

            "anonimo",

            "cancelado",

            "eliminado",

        ];


        campos.forEach(function (campo) {

            const elemento = formulario.elements.namedItem(

                campo

            );

            if (elemento && elemento.value !== "") {

                parametros.set(

                    campo,

                    elemento.value

                );

            }

        });


        try {

            const respuesta = await fetch(

                entrada.dataset.url,

                {

                    method: "POST",

                    credentials: "same-origin",

                    signal: controlador.signal,

                    headers: {

                        "X-CSRFToken": csrf.value,

                        "Content-Type":

                            "application/x-www-form-urlencoded",

                    },

                    body: parametros.toString(),

                }

            );


            if (solicitud !== secuencia) {

                return;

            }


            if (!respuesta.ok) {

                mostrarMensaje(

                    respuesta.status === 403

                        ? "No tiene permiso para esta consulta."

                        : "No se pudo realizar la búsqueda."

                );

                return;

            }


            const datos = await respuesta.json();


            if (solicitud !== secuencia) {

                return;

            }


            mostrarResultados(

                datos.resultados || []

            );


        } catch (error) {

            if (error.name !== "AbortError" &&

                solicitud === secuencia) {

                mostrarMensaje(

                    "Error al consultar participantes."

                );

            }

        }

    }


    // ==========================================
    // BUSQUEDA AL ESCRIBIR
    // ==========================================

    entrada.addEventListener(

        "input",

        function () {

            cancelar();

            cerrar();

            const termino = entrada.value.trim();


            if (termino.length < 3) {

                return;

            }


            const solicitud = secuencia;


            temporizador = setTimeout(

                function () {

                    buscar(

                        termino,

                        solicitud

                    );

                },

                450

            );

        }

    );


    // ==========================================
    // NAVEGACION CON TECLADO
    // ==========================================

    entrada.addEventListener(

        "keydown",

        function (evento) {

            if (evento.key === "Escape") {

                cancelar();

                cerrar();

                return;

            }


            if (sugerencias.hidden || !botones.length) {

                return;

            }


            if (evento.key === "ArrowDown") {

                evento.preventDefault();

                indiceActivo = (

                    indiceActivo + 1

                ) % botones.length;

            }

            else if (evento.key === "ArrowUp") {

                evento.preventDefault();

                indiceActivo = indiceActivo <= 0

                    ? botones.length - 1

                    : indiceActivo - 1;

            }

            else if (evento.key === "Enter") {

                evento.preventDefault();

                const indice = indiceActivo < 0

                    ? 0

                    : indiceActivo;

                botones[indice].click();

                return;

            }

            else {

                return;

            }


            botones.forEach(function (boton, indice) {

                const activo = indice === indiceActivo;

                boton.classList.toggle(

                    "activa",

                    activo

                );

                boton.setAttribute(

                    "aria-selected",

                    String(activo)

                );

            });


            const botonActivo = botones[indiceActivo];


            if (botonActivo) {

                entrada.setAttribute(

                    "aria-activedescendant",

                    botonActivo.id

                );

                botonActivo.scrollIntoView({

                    block: "nearest",

                    inline: "nearest",

                });

            }

        }

    );


    // ==========================================
    // CERRAR AL HACER CLICK FUERA
    // ==========================================

    document.addEventListener(

        "click",

        function (evento) {

            if (

                evento.target !== entrada

                && !sugerencias.contains(evento.target)

            ) {

                cancelar();

                cerrar();

            }

        }

    );


    formulario.addEventListener(

        "submit",

        function () {

            cancelar();

            cerrar();

        }

    );

});