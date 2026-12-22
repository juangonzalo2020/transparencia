// ==========================================
// PLATAFORMA BI INSTITUCIONAL
// FILTROS DE SELECCION MULTIPLE
// ==========================================

document.addEventListener("DOMContentLoaded", function () {

    "use strict";

    const formulario = document.getElementById(
        "formulario-denuncias"
    );

    if (!formulario) return;

    const limite = 500;


    // ======================================
    // NORMALIZAR TEXTO
    // ======================================

    function normalizar(texto) {

        return String(texto || "")
            .normalize("NFD")
            .replace(/[\u0300-\u036f]/g, "")
            .toLowerCase()
            .trim()
            .replace(/\s+/g, " ");

    }


    // ======================================
    // CREAR ELEMENTOS
    // ======================================

    function crearElemento(etiqueta, clase, texto) {

        const elemento = document.createElement(etiqueta);

        if (clase) {

            elemento.className = clase;

        }

        if (texto !== undefined) {

            elemento.textContent = texto;

        }

        return elemento;

    }


    function crearBoton(clase, texto) {

        const boton = crearElemento(
            "button",
            clase,
            texto
        );

        boton.type = "button";

        return boton;

    }


    // ======================================
    // CREAR SELECTOR MULTIPLE
    // ======================================

    function crearMultiseleccion(select) {

        const campo = select.closest(".db-campo");

        if (!campo || select.disabled) return;

        const etiqueta = campo.querySelector("label");

        const nombre = etiqueta
            ? etiqueta.textContent.trim()
            : select.name;


        // OBTENER OPCIONES ORIGINALES

        const opciones = Array.from(select.options)

            .filter(opcion =>
                opcion.value !== "" &&
                !opcion.disabled
            )

            .map(opcion => ({

                valor: opcion.value,

                texto: opcion.textContent.trim(),

                normalizado: normalizar(
                    opcion.textContent
                )

            }));


        // CONTENEDOR PRINCIPAL

        const contenedor = crearElemento(
            "div",
            "db-multi"
        );


        // BOTON DESPLEGABLE

        const boton = crearBoton(
            "db-multi-boton",
            "Todos"
        );

        boton.id = select.id + "-multi";

        boton.setAttribute(
            "aria-expanded",
            "false"
        );


        // PANEL DE OPCIONES

        const panel = crearElemento(
            "div",
            "db-multi-panel"
        );

        panel.id = boton.id + "-panel";

        panel.setAttribute("role", "group");

        panel.setAttribute("aria-label", nombre);

        panel.hidden = true;

        boton.setAttribute(
            "aria-controls",
            panel.id
        );


        // BUSCADOR INTERNO

        const buscar = crearElemento(
            "input",
            "db-multi-buscador"
        );

        buscar.type = "search";

        buscar.placeholder = "Buscar opción...";

        buscar.autocomplete = "off";

        buscar.spellcheck = false;

        buscar.setAttribute(
            "aria-label",
            "Buscar " + nombre
        );


        // LISTA DE OPCIONES

        const lista = crearElemento(
            "div",
            "db-multi-lista"
        );


        // INFORMACION DE SELECCION

        const estado = crearElemento(
            "div",
            "db-multi-estado"
        );

        estado.setAttribute("role", "status");

        estado.setAttribute("aria-live", "polite");


        // BOTONES DE ACCION

        const acciones = crearElemento(
            "div",
            "db-multi-acciones"
        );

        const limpiar = crearBoton(
            "db-multi-limpiar",
            "Limpiar selección"
        );

        const listo = crearBoton(
            "db-multi-listo",
            "Listo"
        );

        acciones.append(
            limpiar,
            listo
        );

        panel.append(
            buscar,
            lista,
            estado,
            acciones
        );

        contenedor.append(
            boton,
            panel
        );


        // CONSERVAR SELECT ORIGINAL

        select.insertAdjacentElement(
            "afterend",
            contenedor
        );

        select.hidden = true;

        if (etiqueta) {

            etiqueta.htmlFor = boton.id;

        }


        // ESTADO INTERNO

        let pendientes = new Set();

        let coincidencias = 0;

        let salidaTab = false;


        // ==================================
        // OBTENER SELECCION ACTUAL
        // ==================================

        function seleccionActual() {

            return new Set(

                Array.from(select.selectedOptions)

                    .map(opcion => opcion.value)

                    .filter(Boolean)

            );

        }


        // ==================================
        // VERIFICAR ESTADO DE CARGA
        // ==================================

        function ocupado() {

            return formulario.getAttribute(
                "aria-busy"
            ) === "true";

        }


        // ==================================
        // SINCRONIZAR BOTON PRINCIPAL
        // ==================================

        function sincronizar() {

            pendientes = seleccionActual();

            const seleccionadas = opciones.filter(

                opcion => pendientes.has(opcion.valor)

            );

            const cantidad = seleccionadas.length;

            boton.textContent = cantidad === 0

                ? "Todos"

                : cantidad === 1

                    ? seleccionadas[0].texto

                    : cantidad + " seleccionados";


            boton.title = cantidad

                ? seleccionadas.map(
                    opcion => opcion.texto
                ).join("\n")

                : "Todos";


            boton.setAttribute(

                "aria-label",

                nombre + ": " + boton.textContent

            );

        }


        // ==================================
        // ACTUALIZAR CONTADOR
        // ==================================

        function actualizarEstado() {

            estado.textContent =

                pendientes.size +

                " seleccionados · " +

                coincidencias +

                " opciones disponibles";

            limpiar.disabled = pendientes.size === 0;

        }


        // ==================================
        // MOSTRAR OPCIONES
        // ==================================

        function mostrarOpciones() {

            const palabras = normalizar(
                buscar.value
            ).split(" ").filter(Boolean);


            const encontradas = opciones.filter(

                opcion => palabras.every(

                    palabra =>

                        opcion.normalizado.includes(
                            palabra
                        )

                )

            );


            coincidencias = encontradas.length;

            lista.replaceChildren();


            if (!coincidencias) {

                lista.appendChild(

                    crearElemento(

                        "div",

                        "db-multi-vacio",

                        "No existen coincidencias."

                    )

                );

            }


            encontradas.forEach(function (opcion) {

                const fila = crearElemento(

                    "label",

                    "db-multi-opcion"

                );


                const casilla = crearElemento("input");

                casilla.type = "checkbox";

                casilla.checked = pendientes.has(
                    opcion.valor
                );


                casilla.addEventListener(

                    "change",

                    function () {

                        if (casilla.checked) {

                            if (pendientes.size >= limite) {

                                casilla.checked = false;

                                estado.textContent =

                                    "Máximo de " +

                                    limite +

                                    " opciones por filtro.";

                                return;

                            }

                            pendientes.add(
                                opcion.valor
                            );

                        } else {

                            pendientes.delete(
                                opcion.valor
                            );

                        }

                        actualizarEstado();

                    }

                );


                const texto = crearElemento(

                    "span",

                    "",

                    opcion.texto

                );


                fila.append(
                    casilla,
                    texto
                );

                lista.appendChild(fila);

            });


            actualizarEstado();

        }


        // ==================================
        // ABRIR DESPLEGABLE
        // ==================================

        function abrir() {

            if (ocupado()) return;

            pendientes = seleccionActual();

            buscar.value = "";

            mostrarOpciones();

            panel.hidden = false;

            boton.setAttribute(
                "aria-expanded",
                "true"
            );

            buscar.focus();

        }


        // ==================================
        // CERRAR Y APLICAR SELECCION
        // ==================================

        function cerrar(aplicar, devolverFoco) {

            if (panel.hidden) return false;

            const anterior = seleccionActual();


            const cambio = aplicar && !ocupado() && (

                anterior.size !== pendientes.size ||

                Array.from(pendientes).some(

                    valor => !anterior.has(valor)

                )

            );


            panel.hidden = true;

            boton.setAttribute(

                "aria-expanded",

                "false"

            );

            salidaTab = false;


            if (cambio) {

                Array.from(select.options).forEach(

                    function (opcion) {

                        opcion.selected =

                            pendientes.has(opcion.value)

                            && !opcion.disabled;

                    }

                );

            }


            sincronizar();


            if (devolverFoco) {

                boton.focus();

            }


            // ACTIVAR FILTRADO AUTOMATICO

            if (cambio) {

                select.dispatchEvent(

                    new Event("change", {

                        bubbles: true

                    })

                );

            }


            return cambio;

        }


        // ==================================
        // EVENTOS DEL BOTON PRINCIPAL
        // ==================================

        boton.addEventListener(

            "click",

            function () {

                if (panel.hidden) {

                    abrir();

                } else {

                    cerrar(true, true);

                }

            }

        );


        // ==================================
        // BUSQUEDA AUTOMATICA
        // ==================================

        buscar.addEventListener(

            "input",

            mostrarOpciones

        );


        // ==================================
        // LIMPIAR SELECCION
        // ==================================

        limpiar.addEventListener(

            "click",

            function () {

                pendientes.clear();

                mostrarOpciones();

                buscar.focus();

            }

        );


        // ==================================
        // CONFIRMAR SELECCION
        // ==================================

        listo.addEventListener(

            "click",

            function () {

                cerrar(true, true);

            }

        );


        // ==================================
        // NAVEGACION MEDIANTE TECLADO
        // ==================================

        contenedor.addEventListener(

            "keydown",

            function (evento) {

                if (evento.isComposing || panel.hidden) {

                    return;

                }


                if (evento.key === "Escape") {

                    evento.preventDefault();

                    cerrar(false, true);

                } else if (

                    evento.key === "Enter" &&

                    evento.target === buscar

                ) {

                    evento.preventDefault();

                } else if (evento.key === "Tab") {

                    salidaTab = true;

                }

            }

        );


        contenedor.addEventListener(

            "focusin",

            function () {

                salidaTab = false;

            }

        );


        contenedor.addEventListener(

            "focusout",

            function (evento) {

                if (

                    salidaTab &&

                    evento.relatedTarget &&

                    !contenedor.contains(
                        evento.relatedTarget
                    )

                ) {

                    cerrar(true, false);

                }

            }

        );


        // ==================================
        // CERRAR AL PULSAR FUERA
        // ==================================

        document.addEventListener(

            "click",

            function (evento) {

                if (

                    panel.hidden ||

                    contenedor.contains(evento.target)

                ) {

                    return;

                }


                if (evento.target.closest("#limpiar-filtros")) {

                    cerrar(false, false);

                    return;

                }


                if (cerrar(true, false)) {

                    evento.preventDefault();

                    evento.stopImmediatePropagation();

                }

            },

            true

        );


        // ==================================
        // SINCRONIZAR CAMBIOS DEL SELECT
        // ==================================

        select.addEventListener(

            "change",

            function () {

                cerrar(false, false);

                sincronizar();

            }

        );


        // ==================================
        // RESTAURAR ESTADO DE LA PAGINA
        // ==================================

        window.addEventListener(

            "pageshow",

            function () {

                cerrar(false, false);

                sincronizar();

            }

        );


        sincronizar();

    }


    // ======================================
    // INICIALIZAR CAMPOS MULTIPLES
    // ======================================

    formulario.querySelectorAll(

        'select[multiple][data-multiseleccion="true"]'

    ).forEach(crearMultiseleccion);

});