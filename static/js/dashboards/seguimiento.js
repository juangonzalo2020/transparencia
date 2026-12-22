
document.addEventListener('DOMContentLoaded', function () {

    // ==========================================
    // GRAFICOS DEL DASHBOARD
    // ==========================================

    const datos = JSON.parse(
        document.getElementById('datos-graficos').textContent
    );

    const contenedores = {
    avance_general: 'avance_general',
    cumplimiento: 'cumplimiento',
    porcentajes: 'porcentajes',
    distribucion: 'distribucion',
    por_tipo: 'por_tipo',
    historico: 'grafico_historico'
};

    const configuracion = {
        responsive: true,
        displaylogo: false,
        locale: 'es',
        modeBarButtonsToRemove: ['toImage']
    };

    function dibujarGraficos(panel) {

        Object.entries(contenedores).forEach(
            function ([nombre, id]) {

                const elemento = document.getElementById(id);

                if (
                    !elemento ||
                    !datos[nombre] ||
                    !panel.contains(elemento)
                ) {
                    return;
                }

                if (elemento.dataset.renderizado === 'true') {

                    Plotly.Plots.resize(elemento);

                } else if (
                    elemento.dataset.renderizando !== 'true'
                ) {

                    elemento.dataset.renderizando = 'true';

                    Plotly.newPlot(
                        elemento,
                        datos[nombre].data,
                        datos[nombre].layout,
                        configuracion
                    ).then(function () {

                        elemento.dataset.renderizado = 'true';

                    }).catch(function (error) {

                        console.error(error);

                    }).finally(function () {

                        elemento.dataset.renderizando = 'false';

                    });

                }

            }
        );

    }


    // ==========================================
    // CONTROL DE PESTANAS
    // ==========================================

    const botones = document.querySelectorAll('.pestana');

    const paneles = document.querySelectorAll(
        '.panel-pestana'
    );

    function activarPestana(nombre) {

        const panel = document.getElementById(nombre);

        if (
            !panel ||
            !panel.classList.contains('panel-pestana')
        ) {
            return;
        }

        botones.forEach(function (boton) {

            boton.classList.toggle(
                'activa',
                boton.dataset.pestana === nombre
            );

        });

        paneles.forEach(function (elemento) {

            elemento.hidden = elemento.id !== nombre;

        });

        sessionStorage.setItem(
            'seguimiento_pestana',
            nombre
        );

        requestAnimationFrame(function () {

            dibujarGraficos(panel);

        });

    }

    botones.forEach(function (boton) {

        boton.addEventListener('click', function () {

            activarPestana(boton.dataset.pestana);

        });

    });


    // ==========================================
    // ELEMENTOS DEL FORMULARIO
    // ==========================================

    const formulario = document.querySelector(
        '.filtros-dashboard'
    );

    const gestion = document.getElementById('gestion');

    const tipo = document.getElementById('tipo');

    const busqueda = document.getElementById('busqueda');

    const etapa = document.getElementById('etapa');

    const estado = document.getElementById('estado');

    const entidadId = document.getElementById('entidad_id');

    const sugerencias = document.getElementById(
        'sugerencias-entidades'
    );

    const contenedorBusqueda = document.getElementById(
        'contenedor-autocompletar'
    );

    const botonLimpiar = document.getElementById(
        'limpiar-busqueda'
    );

    let temporizador;

    let controlador = null;

    let numeroPeticion = 0;

    let resultados = [];

    let indiceActivo = -1;

    let actualizando = false;


    // ==========================================
    // CONTROL DE ESTADO
    // ==========================================

    function actualizarEstado() {

        estado.disabled = !etapa.value;

        if (!etapa.value) {

            estado.value = '';

        }

    }


    // ==========================================
    // CANCELAR PETICIONES
    // ==========================================

    function cancelarBusqueda() {

        clearTimeout(temporizador);

        numeroPeticion++;

        if (controlador) {

            controlador.abort();

            controlador = null;

        }

    }


    // ==========================================
    // CERRAR SUGERENCIAS
    // ==========================================

    function cerrarSugerencias() {

        cancelarBusqueda();

        resultados = [];

        indiceActivo = -1;

        if (sugerencias) {

            sugerencias.replaceChildren();

            sugerencias.hidden = true;

        }

        busqueda.setAttribute(
            'aria-expanded',
            'false'
        );

        busqueda.removeAttribute(
            'aria-activedescendant'
        );

    }


    // ==========================================
    // CONSERVAR POSICION DE LA PANTALLA
    // ==========================================

    function guardarPosicion() {

        const rectangulo = formulario.getBoundingClientRect();

        sessionStorage.setItem(
            'seguimiento_scroll',
            JSON.stringify({
                posicion: window.scrollY,
                formularioTop: rectangulo.top
            })
        );

    }

    function restaurarPosicion() {

        const guardado = sessionStorage.getItem(
            'seguimiento_scroll'
        );

        if (!guardado) {
            return;
        }

        sessionStorage.removeItem(
            'seguimiento_scroll'
        );

        try {

            const posicion = JSON.parse(guardado);

            requestAnimationFrame(function () {

                const rectangulo =
                    formulario.getBoundingClientRect();

                const destino =
                    window.scrollY +
                    rectangulo.top -
                    posicion.formularioTop;

                window.scrollTo({
                    top: Math.max(0, destino),
                    behavior: 'instant'
                });

            });

        } catch (error) {

            console.warn(
                'No se pudo restaurar la posicion.'
            );

        }

    }


    // ==========================================
    // APLICAR FILTROS
    // ==========================================

    function aplicarFiltros() {

        if (actualizando) {
            return;
        }

        cerrarSugerencias();

        actualizarEstado();

        formulario.requestSubmit();

    }

    formulario.addEventListener('submit', function (evento) {

        if (actualizando) {

            evento.preventDefault();

            return;

        }

        guardarPosicion();

        cerrarSugerencias();

        actualizarEstado();

        actualizando = true;

        document.body.style.cursor = 'wait';

    });


    // ==========================================
    // FILTROS AUTOMATICOS
    // ==========================================

    gestion.addEventListener(
        'change',
        aplicarFiltros
    );

    tipo.addEventListener('change', function () {

        busqueda.value = '';

        if (entidadId) {

            entidadId.value = '';

        }

        aplicarFiltros();

    });

    etapa.addEventListener(
        'change',
        aplicarFiltros
    );

    estado.addEventListener(
        'change',
        aplicarFiltros
    );


    // ==========================================
    // MENSAJES DEL AUTOCOMPLETADOR
    // ==========================================

    function mostrarMensaje(mensaje) {

        sugerencias.replaceChildren();

        resultados = [];

        indiceActivo = -1;

        busqueda.removeAttribute(
            'aria-activedescendant'
        );

        const elemento = document.createElement('div');

        elemento.className = 'autocompletar-mensaje';

        elemento.textContent = mensaje;

        elemento.setAttribute('role', 'status');

        sugerencias.appendChild(elemento);

        sugerencias.hidden = false;

        busqueda.setAttribute(
            'aria-expanded',
            'true'
        );

    }


    // ==========================================
    // SELECCIONAR ENTIDAD
    // ==========================================

    function seleccionarEntidad(entidad) {

        entidadId.value = entidad.id;

        busqueda.value = entidad.texto;

        cerrarSugerencias();

        aplicarFiltros();

    }


    // ==========================================
    // MOSTRAR SUGERENCIAS
    // ==========================================

    function mostrarResultados(entidades) {

        sugerencias.replaceChildren();

        resultados = entidades;

        indiceActivo = -1;

        busqueda.removeAttribute(
            'aria-activedescendant'
        );

        if (!entidades.length) {

            mostrarMensaje(
                'No se encontraron entidades.'
            );

            return;

        }

        entidades.forEach(function (entidad, indice) {

            const opcion = document.createElement('div');

            opcion.className = 'autocompletar-opcion';

            opcion.id = 'entidad-opcion-' + indice;

            opcion.setAttribute('role', 'option');

            opcion.setAttribute(
                'aria-selected',
                'false'
            );

            const codigo = document.createElement('span');

            codigo.className = 'autocompletar-codigo';

            codigo.textContent = entidad.codigo;

            const nombre = document.createElement('span');

            nombre.className = 'autocompletar-nombre';

            nombre.textContent = entidad.nombre;

            const categoria = document.createElement('span');

            categoria.className = 'autocompletar-tipo';

            categoria.textContent = entidad.tipo;

            opcion.appendChild(codigo);

            opcion.appendChild(nombre);

            opcion.appendChild(categoria);

            opcion.addEventListener(
                'mousedown',
                function (evento) {

                    evento.preventDefault();

                }
            );

            opcion.addEventListener('click', function () {

                seleccionarEntidad(entidad);

            });

            sugerencias.appendChild(opcion);

        });

        sugerencias.hidden = false;

        busqueda.setAttribute(
            'aria-expanded',
            'true'
        );

    }


    // ==========================================
    // CONSULTA AJAX
    // ==========================================

    async function consultarEntidades() {

        const termino = busqueda.value.trim();

        if (termino.length < 2) {

            cerrarSugerencias();

            return;

        }

        cancelarBusqueda();

        const peticionActual = numeroPeticion;

        controlador = new AbortController();

        const controladorActual = controlador;

        mostrarMensaje('Buscando entidades...');

        const parametros = new URLSearchParams({

            q: termino,

            gestion: gestion.value,

            tipo: tipo.value

        });

        const url = new URL(
            busqueda.dataset.url,
            window.location.href
        );

        url.search = parametros.toString();

        try {

            const respuesta = await fetch(url.toString(), {

                method: 'GET',

                credentials: 'same-origin',

                cache: 'no-store',

                signal: controladorActual.signal,

                headers: {
                    'Accept': 'application/json'
                }

            });

            if (respuesta.redirected || !respuesta.ok) {

                throw new Error(
                    'Error de acceso al servicio.'
                );

            }

            const datosRespuesta = await respuesta.json();

            if (peticionActual !== numeroPeticion) {
                return;
            }

            if (busqueda.value.trim() !== termino) {
                return;
            }

            if (!Array.isArray(datosRespuesta.resultados)) {

                throw new Error('Respuesta incorrecta.');

            }

            mostrarResultados(
                datosRespuesta.resultados
            );

        } catch (error) {

            if (
                error.name === 'AbortError' ||
                peticionActual !== numeroPeticion
            ) {
                return;
            }

            console.error(error);

            mostrarMensaje(
                'No fue posible consultar las entidades. ' +
                'Verifique su sesion.'
            );

        } finally {

            if (controlador === controladorActual) {

                controlador = null;

            }

        }

    }


    // ==========================================
    // NAVEGACION SIN MOVER LA PAGINA
    // ==========================================

    function actualizarOpcionActiva() {

        const opciones = sugerencias.querySelectorAll(
            '.autocompletar-opcion'
        );

        opciones.forEach(function (opcion, indice) {

            const activa = indice === indiceActivo;

            opcion.classList.toggle(
                'activa',
                activa
            );

            opcion.setAttribute(
                'aria-selected',
                activa ? 'true' : 'false'
            );

            if (activa) {

                busqueda.setAttribute(
                    'aria-activedescendant',
                    opcion.id
                );

                const listaRect =
                    sugerencias.getBoundingClientRect();

                const opcionRect =
                    opcion.getBoundingClientRect();

                if (opcionRect.bottom > listaRect.bottom) {

                    sugerencias.scrollTop +=
                        opcionRect.bottom - listaRect.bottom;

                } else if (
                    opcionRect.top < listaRect.top
                ) {

                    sugerencias.scrollTop -=
                        listaRect.top - opcionRect.top;

                }

            }

        });

    }


    // ==========================================
    // ACTIVAR AUTOCOMPLETADOR
    // ==========================================

    const autocompletarActivo = Boolean(

        entidadId &&
        sugerencias &&
        contenedorBusqueda &&
        busqueda.dataset.url

    );

    if (autocompletarActivo) {

        busqueda.setAttribute('autocomplete', 'off');

        busqueda.addEventListener('input', function () {

            entidadId.value = '';

            cerrarSugerencias();

            if (busqueda.value.trim().length < 2) {
                return;
            }

            // Consultar sin recargar la pagina.

            temporizador = setTimeout(
                consultarEntidades,
                300
            );

        });

        busqueda.addEventListener(
            'keydown',
            function (evento) {

                if (evento.isComposing) {
                    return;
                }

                if (evento.key === 'Escape') {

                    evento.preventDefault();

                    cerrarSugerencias();

                    return;

                }

                if (
                    evento.key === 'ArrowDown' &&
                    resultados.length
                ) {

                    evento.preventDefault();

                    indiceActivo =
                        (indiceActivo + 1) %
                        resultados.length;

                    actualizarOpcionActiva();

                    return;

                }

                if (
                    evento.key === 'ArrowUp' &&
                    resultados.length
                ) {

                    evento.preventDefault();

                    indiceActivo = indiceActivo <= 0
                        ? resultados.length - 1
                        : indiceActivo - 1;

                    actualizarOpcionActiva();

                    return;

                }

                if (evento.key === 'Enter') {

                    evento.preventDefault();

                    if (
                        indiceActivo >= 0 &&
                        resultados[indiceActivo]
                    ) {

                        seleccionarEntidad(
                            resultados[indiceActivo]
                        );

                    } else {

                        aplicarFiltros();

                    }

                }

            }
        );

        busqueda.addEventListener('focus', function () {

            if (
                !entidadId.value &&
                busqueda.value.trim().length >= 2
            ) {

                consultarEntidades();

            }

        });

        document.addEventListener('click', function (evento) {

            if (
                !contenedorBusqueda.contains(evento.target)
            ) {

                cerrarSugerencias();

            }

        });

        contenedorBusqueda.addEventListener(
            'focusout',
            function (evento) {

                if (
                    evento.relatedTarget &&
                    !contenedorBusqueda.contains(
                        evento.relatedTarget
                    )
                ) {

                    cerrarSugerencias();

                }

            }
        );

        if (botonLimpiar) {

            botonLimpiar.addEventListener(
                'click',
                function (evento) {

                    evento.preventDefault();

                    busqueda.value = '';

                    entidadId.value = '';

                    cerrarSugerencias();

                    aplicarFiltros();

                }
            );

        }

    } else {

        console.error(
            'No se encontraron los elementos ' +
            'HTML del autocompletador.'
        );

    }


    // ==========================================
    // BOTON APLICAR FILTROS
    // ==========================================

    const botonAplicar = formulario.querySelector(
        'button[type="submit"]'
    );

    if (botonAplicar && autocompletarActivo) {

        botonAplicar.hidden = true;

    }


    // ==========================================
    // INICIALIZACION
    // ==========================================

    actualizarEstado();

    const pestanaGuardada = sessionStorage.getItem(
        'seguimiento_pestana'
    );

    const pestanasValidas = [
        'resumen',
        'historico',
        'detalle',
        'reportes'
    ];

    activarPestana(
        pestanasValidas.includes(pestanaGuardada)
            ? pestanaGuardada
            : 'resumen'
    );


    // ==========================================
    // RESTAURAR POSICION AL CARGAR
    // ==========================================

    window.addEventListener('pageshow', function () {

        actualizando = false;

        document.body.style.cursor = '';

        cerrarSugerencias();

        restaurarPosicion();

    });

});
