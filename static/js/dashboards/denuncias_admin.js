"use strict";

document.addEventListener("DOMContentLoaded", function () {

    const formulario = document.getElementById(
        "form-filtros-denuncias"
    );

    const cargando = document.getElementById(
        "da-cargando"
    );

    let procesando = false;


    // ==========================================
    // MOSTRAR ICONO DE ESPERA
    // ==========================================

    function mostrarEspera() {

        procesando = true;

        if (cargando) {

            cargando.hidden = false;

        }

        const dashboard = document.querySelector(
            ".da-dashboard"
        );

        if (dashboard) {

            dashboard.setAttribute(
                "aria-busy",
                "true"
            );

            dashboard.inert = true;

        }

    }


    function ocultarEspera() {

        procesando = false;

        if (cargando) {

            cargando.hidden = true;

        }

        const dashboard = document.querySelector(
            ".da-dashboard"
        );

        if (dashboard) {

            dashboard.removeAttribute("aria-busy");

            dashboard.inert = false;

        }

    }


    window.addEventListener("pageshow", ocultarEspera);


    // ==========================================
    // APLICAR FILTROS
    // ==========================================

    function aplicarFiltros() {

        if (!formulario || procesando) {

            return;

        }

        formulario.requestSubmit();

    }


    if (formulario) {

        formulario.addEventListener(
            "submit",
            function (evento) {

                if (procesando) {

                    evento.preventDefault();

                    return;

                }

                mostrarEspera();

            }
        );

    }


    // ==========================================
    // NORMALIZAR TEXTO
    // ==========================================

    function normalizarTexto(valor) {

        return String(valor || "")

            .normalize("NFD")

            .replace(/[\u0300-\u036f]/g, "")

            .toLowerCase()

            .trim();

    }


    // ==========================================
    // AUTOCOMPLETAR ENTIDADES
    // ==========================================

    function activarAutocompletar(select) {

        const entidades = Array.from(select.options)

            .filter(function (opcion) {

                return opcion.value !== "";

            })

            .map(function (opcion) {

                return {

                    id: opcion.value,

                    nombre: opcion.textContent.trim(),

                    codigo: opcion.dataset.codigo || "",

                };

            });


        const contenedor = document.createElement(
            "div"
        );

        contenedor.className = "da-autocompletar";


        const entrada = document.createElement(
            "input"
        );

        entrada.type = "search";

        entrada.id = select.id + "_buscador";

        entrada.placeholder = "Buscar entidad...";

        entrada.autocomplete = "off";

        entrada.setAttribute(
            "aria-autocomplete",
            "list"
        );

        entrada.setAttribute(
            "aria-expanded",
            "false"
        );


        const sugerencias = document.createElement(
            "div"
        );

        sugerencias.className = "da-sugerencias";

        sugerencias.id = select.id + "_sugerencias";

        sugerencias.hidden = true;

        entrada.setAttribute(
            "aria-controls",
            sugerencias.id
        );


        contenedor.appendChild(entrada);

        contenedor.appendChild(sugerencias);


        select.parentNode.insertBefore(
            contenedor,
            select
        );


        const etiqueta = document.querySelector(

            'label[for="' + select.id + '"]'

        );

        if (etiqueta) {

            etiqueta.htmlFor = entrada.id;

        }


        select.hidden = true;

        select.style.display = "none";


        let seleccion = entidades.find(

            function (entidad) {

                return entidad.id === select.value;

            }

        );


        if (seleccion) {

            entrada.value = seleccion.nombre;

        }


        let indiceActivo = -1;

        let botones = [];


        // CERRAR SUGERENCIAS

        function cerrarSugerencias() {

            sugerencias.hidden = true;

            entrada.setAttribute(
                "aria-expanded",
                "false"
            );

            indiceActivo = -1;

        }


        // SELECCIONAR ENTIDAD

        function seleccionarEntidad(entidad) {

            select.value = entidad.id;

            entrada.value = entidad.nombre;

            entrada.setCustomValidity("");

            seleccion = entidad;

            cerrarSugerencias();

            aplicarFiltros();

        }


        // BUSCAR COINCIDENCIAS

        function buscar() {

            const termino = normalizarTexto(
                entrada.value
            );

            sugerencias.replaceChildren();

            botones = [];

            indiceActivo = -1;


            if (termino.length < 2) {

                cerrarSugerencias();

                return;

            }


            const palabras = termino.split(/\s+/);


            const resultados = entidades.filter(

                function (entidad) {

                    const texto = normalizarTexto(

                        entidad.nombre + " " +
                        entidad.codigo

                    );

                    return palabras.every(

                        function (palabra) {

                            return texto.includes(palabra);

                        }

                    );

                }

            ).slice(0, 20);


            if (resultados.length === 0) {

                const aviso = document.createElement("div");

                aviso.className = "da-sugerencia-vacia";

                aviso.textContent = (
                    "No se encontraron entidades."
                );

                sugerencias.appendChild(aviso);

            }


            resultados.forEach(function (entidad) {

                const boton = document.createElement(
                    "button"
                );

                boton.type = "button";

                boton.className = "da-sugerencia";


                const nombre = document.createElement(
                    "strong"
                );

                nombre.textContent = entidad.nombre;

                boton.appendChild(nombre);


                if (entidad.codigo !== "") {

                    const codigo = document.createElement(
                        "small"
                    );

                    codigo.textContent = (
                        "Código: " + entidad.codigo
                    );

                    boton.appendChild(codigo);

                }


                boton.addEventListener(

                    "click",

                    function () {

                        seleccionarEntidad(entidad);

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


        // BUSCAR AL ESCRIBIR

        entrada.addEventListener(

            "input",

            function () {

                select.value = "";

                if (entrada.value.trim() === "") {

                    const teniaSeleccion = Boolean(seleccion);

                    seleccion = null;

                    entrada.setCustomValidity("");

                    cerrarSugerencias();

                    if (teniaSeleccion) {

                        aplicarFiltros();

                    }

                    return;

                }

                entrada.setCustomValidity(

                    "Seleccione una entidad de las sugerencias."

                );

                buscar();

            }

        );


        // NAVEGACION CON TECLADO

        entrada.addEventListener(

            "keydown",

            function (evento) {

                if (evento.key === "Escape") {

                    cerrarSugerencias();

                    return;

                }


                if (

                    evento.key === "ArrowDown" &&
                    botones.length

                ) {

                    evento.preventDefault();

                    indiceActivo = (

                        indiceActivo + 1

                    ) % botones.length;

                }

                else if (

                    evento.key === "ArrowUp" &&
                    botones.length

                ) {

                    evento.preventDefault();

                    indiceActivo = indiceActivo <= 0

                        ? botones.length - 1

                        : indiceActivo - 1;

                }

                else if (

                    evento.key === "Enter" &&
                    !sugerencias.hidden &&
                    botones.length

                ) {

                    evento.preventDefault();

                    const posicion = indiceActivo < 0

                        ? 0

                        : indiceActivo;

                    botones[posicion].click();

                    return;

                }

                else {

                    return;

                }


                botones.forEach(function (boton, i) {

                    boton.classList.toggle(

                        "activa",

                        i === indiceActivo

                    );

                });


                if (botones[indiceActivo]) {

                    botones[indiceActivo].scrollIntoView({

                        block: "nearest",

                        inline: "nearest",

                    });

                }

            }

        );


        // CERRAR AL HACER CLICK FUERA

        document.addEventListener(

            "click",

            function (evento) {

                if (!contenedor.contains(evento.target)) {

                    cerrarSugerencias();

                }

            }

        );

    }


    document.querySelectorAll(

        "select[data-entidad='true']"

    ).forEach(activarAutocompletar);


    // ==========================================
    // MUNICIPIOS POR DEPARTAMENTO
    // ==========================================

    const departamento = document.getElementById(
        "departamento_hecho"
    );

    const municipio = document.getElementById(
        "municipio"
    );


    if (departamento && municipio) {

        const municipios = Array.from(
            municipio.options
        ).map(function (opcion) {

            return opcion.cloneNode(true);

        });


        function actualizarMunicipios() {

            const seleccionado = municipio.value;

            const departamentoId = departamento.value;

            municipio.replaceChildren();


            municipios.forEach(function (opcion) {

                if (

                    opcion.value === "" ||

                    departamentoId === "" ||

                    opcion.dataset.departamento === departamentoId

                ) {

                    municipio.appendChild(
                        opcion.cloneNode(true)
                    );

                }

            });


            const existe = Array.from(
                municipio.options
            ).some(function (opcion) {

                return opcion.value === seleccionado;

            });


            municipio.value = existe

                ? seleccionado

                : "";

        }


        actualizarMunicipios();


        departamento.addEventListener(

            "change",

            function () {

                municipio.value = "";

                actualizarMunicipios();

            }

        );

    }


    // ==========================================
    // FILTROS AUTOMATICOS
    // ==========================================

    if (formulario) {

        formulario.addEventListener(

            "change",

            function (evento) {

                const campo = evento.target;

                if (

                    campo.matches("select") ||

                    campo.matches("input[type='date']")

                ) {

                    aplicarFiltros();

                }

            }

        );


        const codigo = document.getElementById(
            "codigo"
        );

        if (codigo) {

            codigo.addEventListener(

                "change",

                function () {

                    if (codigo.value.trim() === "") {

                        aplicarFiltros();

                    }

                }

            );

        }

    }


    // ==========================================
    // PAGINACION Y PESTAÑAS
    // ==========================================

    document.querySelectorAll(

        ".da-paginacion a, " +
        ".da-pestanas a, " +
        ".da-boton-secundario"

    ).forEach(function (enlace) {

        enlace.addEventListener(

            "click",

            function (evento) {

                if (

                    evento.button !== 0 ||

                    evento.ctrlKey ||

                    evento.metaKey ||

                    evento.shiftKey ||

                    evento.altKey

                ) {

                    return;

                }

                if (procesando) {

                    evento.preventDefault();

                    return;

                }

                mostrarEspera();

            }

        );

    });


    // ==========================================
    // CARGAR GRAFICOS PLOTLY
    // ==========================================

    const elementoDatos = document.getElementById(
        "datos-graficos-denuncias"
    );


    if (elementoDatos) {

        if (typeof Plotly === "undefined") {

            console.error(

                "No se pudo cargar la biblioteca Plotly."

            );

            document.querySelectorAll(
                ".da-grafico"
            ).forEach(function (elemento) {

                elemento.textContent = (
                    "No se pudieron cargar los gráficos."
                );

            });

            return;

        }


        let graficos;

        try {

            graficos = JSON.parse(
                elementoDatos.textContent
            );

        } catch (error) {

            console.error(

                "Error al interpretar los gráficos.",

                error

            );

            return;

        }


        const configuracion = {

            responsive: true,

            displaylogo: false,

            displayModeBar: true,

            scrollZoom: false,

            modeBarButtonsToRemove: [

                "toImage",

                "select2d",

                "lasso2d"

            ],

        };


        Object.entries(graficos).forEach(

            function ([nombre, grafico]) {

                const contenedor = document.getElementById(

                    "grafico-" + nombre

                );


                if (!contenedor) {

                    return;

                }


                Plotly.newPlot(

                    contenedor,

                    grafico.data || [],

                    grafico.layout || {},

                    configuracion

                ).catch(function (error) {

                    console.error(

                        "Error de gráfico:",

                        nombre,

                        error

                    );

                    contenedor.textContent = (

                        "No se pudo representar este gráfico."

                    );

                });

            }

        );

    }

});

// ==========================================
// AUTOCOMPLETAR PARTICIPANTES
// ==========================================

document.addEventListener("DOMContentLoaded", function () {

    const participante = document.getElementById(
        "participante"
    );

    const sugerencias = document.getElementById(
        "sugerencias-participantes"
    );

    const formulario = document.getElementById(
        "form-filtros-denuncias"
    );


    if (!participante || !sugerencias || !formulario) {

        return;

    }


    const csrf = formulario.querySelector(

        'input[name="csrfmiddlewaretoken"]'

    );


    if (!csrf) {

        console.error(

            "No se encontró el token CSRF."

        );

        return;

    }


    const endpoint = new URL(

        participante.dataset.url

        || participante.dataset.endpoint

        || "../autocompletar-participantes/",

        window.location.href

    );


    if (endpoint.origin !== window.location.origin) {

        console.error(

            "Endpoint de participantes incorrecto."

        );

        return;

    }


    let temporizador = null;

    let controlador = null;

    let botones = [];

    let indiceActivo = -1;

    let secuencia = 0;


    // ======================================
    // CERRAR SUGERENCIAS
    // ======================================

    function cerrarSugerencias() {

        sugerencias.hidden = true;

        participante.setAttribute(

            "aria-expanded",

            "false"

        );

        participante.removeAttribute(

            "aria-activedescendant"

        );

        indiceActivo = -1;

    }


    // ======================================
    // CANCELAR CONSULTA PENDIENTE
    // ======================================

    function cancelarConsulta() {

        clearTimeout(temporizador);

        temporizador = null;

        secuencia += 1;


        if (controlador) {

            controlador.abort();

            controlador = null;

        }

    }


    // ======================================
    // MOSTRAR MENSAJE
    // ======================================

    function mostrarMensaje(mensaje) {

        sugerencias.replaceChildren();

        botones = [];

        indiceActivo = -1;


        const aviso = document.createElement(
            "div"
        );

        aviso.className = "da-sugerencia-vacia";

        aviso.textContent = mensaje;

        sugerencias.appendChild(aviso);

        sugerencias.hidden = false;

        participante.setAttribute(

            "aria-expanded",

            "true"

        );

    }


    // ======================================
    // SELECCIONAR PARTICIPANTE
    // ======================================

    function seleccionarParticipante(nombre) {

        cancelarConsulta();

        participante.value = nombre;

        cerrarSugerencias();

        formulario.requestSubmit();

    }


    // ======================================
    // MOSTRAR RESULTADOS
    // ======================================

    function mostrarResultados(resultados) {

        sugerencias.replaceChildren();

        botones = [];

        indiceActivo = -1;

        participante.removeAttribute(

            "aria-activedescendant"

        );


        if (!Array.isArray(resultados)) {

            mostrarMensaje(

                "No se pudieron interpretar los resultados."

            );

            return;

        }


        resultados.slice(0, 15).forEach(

            function (item, posicion) {

                const nombre = typeof item === "string"

                    ? item

                    : item.nombre_completo || item.nombre;


                if (

                    typeof nombre !== "string"

                    || !nombre.trim()

                ) {

                    return;

                }


                const boton = document.createElement(
                    "button"
                );


                boton.type = "button";

                boton.className = "da-sugerencia";

                boton.id = (
                    "participante-opcion-" + posicion
                );

                boton.setAttribute(
                    "role",
                    "option"
                );

                boton.setAttribute(
                    "aria-selected",
                    "false"
                );

                boton.tabIndex = -1;


                const texto = document.createElement(
                    "strong"
                );

                texto.textContent = nombre;

                boton.appendChild(texto);


                boton.addEventListener(

                    "click",

                    function () {

                        seleccionarParticipante(nombre);

                    }

                );


                sugerencias.appendChild(boton);

                botones.push(boton);

            }

        );


        if (botones.length === 0) {

            mostrarMensaje(

                "No se encontraron participantes."

            );

            return;

        }


        sugerencias.hidden = false;

        participante.setAttribute(

            "aria-expanded",

            "true"

        );

    }


    // ======================================
    // CONSULTAR ENDPOINT
    // ======================================

    async function buscarParticipantes(termino) {

        cancelarConsulta();

        const peticionActual = secuencia;

        controlador = new AbortController();

        const signal = controlador.signal;


        mostrarMensaje(

            "Buscando participantes..."

        );


        try {

            const parametros = new URLSearchParams();

            parametros.set(

                "q",

                termino

            );


            // CONSERVAR FILTROS GENERALES

            const camposPermitidos = [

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


            const datosFormulario = new FormData(

                formulario

            );


            camposPermitidos.forEach(

                function (campo) {

                    const valor = datosFormulario.get(campo);

                    if (

                        typeof valor === "string"

                        && valor !== ""

                    ) {

                        parametros.set(

                            campo,

                            valor

                        );

                    }

                }

            );


            const respuesta = await fetch(

                endpoint.href,

                {

                    method: "POST",

                    credentials: "same-origin",

                    cache: "no-store",

                    signal: signal,

                    headers: {

                        "X-CSRFToken": csrf.value,

                        "Accept": "application/json",

                        "Content-Type":

                            "application/x-www-form-urlencoded",

                    },

                    body: parametros.toString(),

                }

            );


            if (peticionActual !== secuencia) {

                return;

            }


            if (respuesta.status === 403) {

                mostrarMensaje(

                    "No tiene autorización para esta consulta."

                );

                return;

            }


            if (respuesta.status === 429) {

                mostrarMensaje(

                    "Espere unos segundos antes de buscar nuevamente."

                );

                return;

            }


            if (!respuesta.ok) {

                throw new Error(

                    "HTTP " + respuesta.status

                );

            }


            const datos = await respuesta.json();


            if (peticionActual !== secuencia) {

                return;

            }


            mostrarResultados(

                datos.resultados || []

            );


        } catch (error) {

            if (

                error.name === "AbortError"

                || peticionActual !== secuencia

            ) {

                return;

            }


            console.error(

                "Error en autocompletado de participantes:",

                error.name

            );


            mostrarMensaje(

                "No se pudo completar la búsqueda."

            );

        }

    }


    // ======================================
    // BUSCAR AL ESCRIBIR
    // ======================================

    participante.addEventListener(

        "input",

        function () {

            cancelarConsulta();

            const termino = participante.value.trim();


            if (termino.length < 3) {

                cerrarSugerencias();

                return;

            }


            temporizador = setTimeout(

                function () {

                    buscarParticipantes(termino);

                },

                450

            );

        }

    );


    // ======================================
    // NAVEGACION CON TECLADO
    // ======================================

    participante.addEventListener(

        "keydown",

        function (evento) {

            if (evento.key === "Escape") {

                cancelarConsulta();

                cerrarSugerencias();

                return;

            }


            if (

                sugerencias.hidden

                || botones.length === 0

            ) {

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

            else if (

                evento.key === "Enter"

                && indiceActivo >= 0

            ) {

                evento.preventDefault();

                botones[indiceActivo].click();

                return;

            }

            else {

                return;

            }


            botones.forEach(

                function (boton, posicion) {

                    const activo = posicion === indiceActivo;

                    boton.classList.toggle(

                        "activa",

                        activo

                    );

                    boton.setAttribute(

                        "aria-selected",

                        String(activo)

                    );

                }

            );


            if (botones[indiceActivo]) {

                participante.setAttribute(

                    "aria-activedescendant",

                    botones[indiceActivo].id

                );

                botones[indiceActivo].scrollIntoView({

                    block: "nearest",

                    inline: "nearest",

                });

            }

        }

    );


    // ======================================
    // CERRAR AL HACER CLIC FUERA
    // ======================================

    document.addEventListener(

        "click",

        function (evento) {

            const contenedor = participante.closest(

                ".da-autocompletar"

            );


            if (

                contenedor

                && !contenedor.contains(evento.target)

            ) {

                cancelarConsulta();

                cerrarSugerencias();

            }

        }

    );


    // ======================================
    // CANCELAR AL ENVIAR EL FORMULARIO
    // ======================================

    formulario.addEventListener(

        "submit",

        function () {

            cancelarConsulta();

            cerrarSugerencias();

        }

    );

});

// ==========================================
// VENTANA EMERGENTE DE DENUNCIAS
// ==========================================

document.addEventListener("DOMContentLoaded", function () {

    const modal = document.getElementById(
        "modal-detalle-denuncia"
    );

    const contenido = document.getElementById(
        "contenido-detalle-denuncia"
    );

    const formulario = document.getElementById(
        "form-filtros-denuncias"
    );


    if (!modal || !contenido || !formulario) {

        return;

    }


    const csrf = formulario.querySelector(

        'input[name="csrfmiddlewaretoken"]'

    );


    if (!csrf) {

        return;

    }


    let controlador = null;


    // ======================================
    // CERRAR VENTANA
    // ======================================

    function cerrarModal() {

        if (modal.open) {

            modal.close();

        }

    }


    [
        "cerrar-detalle-denuncia",
        "cerrar-detalle-denuncia-pie"

    ].forEach(function (id) {

        const boton = document.getElementById(id);

        if (boton) {

            boton.addEventListener(

                "click",

                cerrarModal

            );

        }

    });


    modal.addEventListener("close", function () {

        if (controlador) {

            controlador.abort();

            controlador = null;

        }

        contenido.replaceChildren();

    });


    // ======================================
    // ABRIR FICHA DE DENUNCIA
    // ======================================

    document.addEventListener(

        "click",

        async function (evento) {

            const boton = evento.target.closest(

                ".da-boton-detalle"

            );


            if (!boton) {

                return;

            }


            if (controlador) {

                controlador.abort();

            }


            controlador = new AbortController();

            const signal = controlador.signal;


            const url = new URL(

                boton.dataset.url,

                window.location.href

            );


            if (url.origin !== window.location.origin) {

                return;

            }


            contenido.textContent = (

                "Cargando información de la denuncia..."

            );


            if (!modal.open) {

                modal.showModal();

            }


            try {

                const respuesta = await fetch(

                    url.href,

                    {

                        method: "POST",

                        credentials: "same-origin",

                        cache: "no-store",

                        signal: signal,

                        headers: {

                            "X-CSRFToken": csrf.value,

                            "Accept": "text/html",

                        },

                    }

                );


                if (

                    !respuesta.ok

                    || respuesta.redirected

                    || respuesta.headers.get(

                        "X-Detalle-Denuncia"

                    ) !== "1"

                ) {

                    contenido.textContent = (

                        "No se pudo consultar el detalle "

                        + "o no tiene autorización suficiente."

                    );

                    return;

                }


                const html = await respuesta.text();


                if (!signal.aborted && modal.open) {

                    // Fragmento HTML generado por Django
                    // con datos escapados en la plantilla.

                    contenido.innerHTML = html;

                    contenido.scrollTop = 0;

                }


            } catch (error) {

                if (error.name !== "AbortError") {

                    contenido.textContent = (

                        "Error al cargar la denuncia."

                    );

                }

            }

        }

    );

});