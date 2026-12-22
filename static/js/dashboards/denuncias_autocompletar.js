// ==========================================
// AUTOCOMPLETADO DE FILTROS DE DENUNCIAS
// ==========================================

document.addEventListener("DOMContentLoaded", function () {

    "use strict";

    const formulario = document.getElementById(
        "formulario-denuncias"
    );

    if (!formulario) {
        return;
    }


    // ======================================
    // CAMPOS AUTOCOMPLETABLES
    // ======================================

    const campos = [

        "municipio",

        "entidad_posible_hecho",

        "entidad_registradora",

        "unidad",

        "unidad_destinataria"

    ];

    const limite = 30;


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
    // CREAR AUTOCOMPLETADO
    // ======================================

    function crearAutocompletado(select) {

        const campo = select.closest(".db-campo");

        if (!campo) {
            return;
        }

        const label = campo.querySelector("label");

        const nombre = label
            ? label.textContent.trim()
            : select.name;


        // ==================================
        // OBTENER OPCIONES DE DJANGO
        // ==================================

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


        // ==================================
        // CONTENEDOR
        // ==================================

        const contenedor = document.createElement("div");

        contenedor.className = "db-autocompletar";


        // ==================================
        // CAMPO DE BUSQUEDA
        // ==================================

        const input = document.createElement("input");

        input.type = "text";

        input.id = select.id + "-busqueda";

        input.className = "db-auto-input";

        input.placeholder = "Buscar...";

        input.autocomplete = "off";

        input.spellcheck = false;

        input.setAttribute(
            "role",
            "combobox"
        );

        input.setAttribute(
            "aria-autocomplete",
            "list"
        );

        input.setAttribute(
            "aria-haspopup",
            "listbox"
        );

        input.setAttribute(
            "aria-expanded",
            "false"
        );

        if (label) {

            label.htmlFor = input.id;

        } else {

            input.setAttribute(
                "aria-label",
                nombre
            );

        }


        // ==================================
        // BOTON LIMPIAR
        // ==================================

        const limpiar = document.createElement("button");

        limpiar.type = "button";

        limpiar.className = "db-auto-limpiar";

        limpiar.textContent = "\u00d7";

        limpiar.title = "Limpiar " + nombre;

        limpiar.setAttribute(
            "aria-label",
            limpiar.title
        );


        // ==================================
        // LISTADO DE RESULTADOS
        // ==================================

        const lista = document.createElement("div");

        lista.id = select.id + "-opciones";

        lista.className = "db-auto-lista";

        lista.setAttribute(
            "role",
            "listbox"
        );

        lista.setAttribute(
            "aria-label",
            nombre
        );

        lista.hidden = true;


        // ==================================
        // ESTADO DE RESULTADOS
        // ==================================

        const estado = document.createElement("div");

        estado.className = "db-auto-estado";

        estado.setAttribute(
            "role",
            "status"
        );

        estado.setAttribute(
            "aria-live",
            "polite"
        );

        estado.hidden = true;

        input.setAttribute(
            "aria-controls",
            lista.id
        );


        // ==================================
        // INTEGRAR ELEMENTOS
        // ==================================

        contenedor.append(
            input,
            limpiar,
            lista,
            estado
        );

        select.insertAdjacentElement(
            "afterend",
            contenedor
        );

        // Mantener el select original para
        // enviar los filtros a Django.

        select.hidden = true;

        let visibles = [];

        let activo = -1;


        // ==================================
        // SINCRONIZAR VALOR SELECCIONADO
        // ==================================

        function sincronizar() {

            const opcion = select.selectedOptions[0];

            input.value = select.value && opcion

                ? opcion.textContent.trim()

                : "";

            input.placeholder = "Todos — buscar";

            limpiar.hidden = (
                !select.value &&
                !input.value
            );

        }


        // ==================================
        // CERRAR LISTADO
        // ==================================

        function cerrar() {

            lista.hidden = true;

            estado.hidden = true;

            input.setAttribute(
                "aria-expanded",
                "false"
            );

            input.removeAttribute(
                "aria-activedescendant"
            );

            activo = -1;

            sincronizar();

        }


        // ==================================
        // SELECCIONAR OPCION
        // ==================================

        function seleccionar(opcion) {

            if (
                formulario.getAttribute("aria-busy")
                === "true"
            ) {

                return;

            }

            const anterior = select.value;

            select.value = opcion.valor;

            cerrar();

            if (select.value !== anterior) {

                // Activar el filtrado automático
                // que ya existe en denuncias.js.

                select.dispatchEvent(

                    new Event("change", {

                        bubbles: true

                    })

                );

            }

        }


        // ==================================
        // NAVEGACION CON TECLADO
        // ==================================

        function marcar(indice) {

            const elementos = Array.from(
                lista.children
            );

            if (!elementos.length) {
                return;
            }

            activo = Math.max(

                0,

                Math.min(
                    indice,
                    elementos.length - 1
                )

            );

            elementos.forEach((elemento, i) => {

                elemento.setAttribute(

                    "aria-selected",

                    String(i === activo)

                );

            });

            input.setAttribute(

                "aria-activedescendant",

                elementos[activo].id

            );

            elementos[activo].scrollIntoView({

                block: "nearest"

            });

        }


        // ==================================
        // MOSTRAR COINCIDENCIAS
        // ==================================

        function mostrar(consulta) {

            const termino = normalizar(consulta);

            const palabras = termino

                .split(" ")

                .filter(Boolean);

            const coincidencias = opciones.filter(

                opcion => palabras.every(

                    palabra => opcion.normalizado.includes(
                        palabra
                    )

                )

            );

            visibles = coincidencias.slice(
                0,
                limite
            );

            if (!termino) {

                visibles.unshift({

                    valor: "",

                    texto: "Todos"

                });

            }

            lista.replaceChildren();

            activo = -1;

            input.removeAttribute(
                "aria-activedescendant"
            );


            // GENERAR OPCIONES

            visibles.forEach((opcion, indice) => {

                const elemento = document.createElement("div");

                elemento.id = lista.id + "-" + indice;

                elemento.className = "db-auto-opcion";

                elemento.setAttribute(
                    "role",
                    "option"
                );

                elemento.setAttribute(
                    "aria-selected",
                    "false"
                );

                elemento.textContent = opcion.texto;

                elemento.addEventListener(

                    "mousedown",

                    function (evento) {

                        evento.preventDefault();

                    }

                );

                elemento.addEventListener(

                    "click",

                    function () {

                        seleccionar(opcion);

                    }

                );

                lista.appendChild(elemento);

            });


            // MOSTRAR RESULTADOS

            lista.hidden = false;

            input.setAttribute(
                "aria-expanded",
                "true"
            );

            if (
                coincidencias.length === 0 &&
                termino
            ) {

                estado.textContent =
                    "No existen coincidencias.";

            } else if (
                coincidencias.length > limite
            ) {

                estado.textContent =

                    "Mostrando " + limite

                    + " de " + coincidencias.length

                    + " resultados. Escriba para precisar.";

            } else {

                estado.textContent =

                    coincidencias.length

                    + " opciones disponibles.";

            }

            estado.hidden = false;

            limpiar.hidden = (

                !select.value &&

                !input.value

            );

        }


        // ==================================
        // EVENTOS DEL CAMPO DE BUSQUEDA
        // ==================================

        input.addEventListener(

            "focus",

            function () {

                input.select();

                mostrar("");

            }

        );

        input.addEventListener(

            "click",

            function () {

                if (lista.hidden) {

                    mostrar("");

                }

            }

        );

        input.addEventListener(

            "input",

            function () {

                mostrar(input.value);

            }

        );


        // ==================================
        // CONTROL DEL TECLADO
        // ==================================

        input.addEventListener(

            "keydown",

            function (evento) {

                if (evento.isComposing) {

                    return;

                }

                if (

                    evento.key === "ArrowDown" ||

                    evento.key === "ArrowUp"

                ) {

                    evento.preventDefault();

                    if (lista.hidden) {

                        mostrar("");

                    }

                    if (visibles.length) {

                        const siguiente =

                            evento.key === "ArrowDown"

                                ? activo + 1

                                : (

                                    activo < 0

                                        ? visibles.length - 1

                                        : activo - 1

                                );

                        marcar(siguiente);

                    }

                } else if (
                    evento.key === "Enter"
                ) {

                    evento.preventDefault();

                    if (
                        !lista.hidden &&
                        activo >= 0
                    ) {

                        seleccionar(visibles[activo]);

                    }

                } else if (
                    evento.key === "Escape"
                ) {

                    if (!lista.hidden) {

                        evento.preventDefault();

                        cerrar();

                    }

                } else if (
                    evento.key === "Tab"
                ) {

                    cerrar();

                }

            }

        );


        // ==================================
        // LIMPIAR CAMPO INDIVIDUAL
        // ==================================

        limpiar.addEventListener(

            "click",

            function () {

                seleccionar({

                    valor: "",

                    texto: "Todos"

                });

            }

        );


        // ==================================
        // CERRAR AL HACER CLIC FUERA
        // ==================================

        document.addEventListener(

            "pointerdown",

            function (evento) {

                if (

                    !contenedor.contains(evento.target) &&

                    !lista.hidden

                ) {

                    cerrar();

                }

            }

        );

        contenedor.addEventListener(

            "focusout",

            function (evento) {

                if (

                    evento.relatedTarget &&

                    !contenedor.contains(
                        evento.relatedTarget
                    )

                ) {

                    cerrar();

                }

            }

        );


        // ==================================
        // CONSERVAR ESTADO
        // ==================================

        select.addEventListener(

            "change",

            sincronizar

        );

        window.addEventListener(

            "pageshow",

            cerrar

        );

        sincronizar();

    }


    // ======================================
    // INICIALIZAR LOS CINCO CAMPOS
    // ======================================

    campos.forEach(function (nombre) {

        const select = formulario.querySelector(

            'select[name="' + nombre + '"]'

        );

        if (select && !select.multiple) {
    crearAutocompletado(select);
}

    });

});