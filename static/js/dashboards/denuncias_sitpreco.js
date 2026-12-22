document.addEventListener("DOMContentLoaded", function () {

    "use strict";

    const formulario = document.getElementById(
        "formulario-denuncias"
    );

    const espera = document.getElementById(
        "espera-denuncias"
    );

    const buscar = document.getElementById(
        "buscar-entidad"
    );

    const entidad = document.getElementById(
        "entidad-seleccionada"
    );

    const sugerencias = document.getElementById(
        "sugerencias-entidades"
    );

    const ayuda = document.getElementById(
        "ayuda-entidad"
    );

    let temporizador = null;

    let controlador = null;

    let entidadesValidas = new Set();

    let enviando = false;


    // ======================================
    // INDICADOR DE ESPERA
    // ======================================

    function mostrarEspera() {

        if (espera) {

            espera.hidden = false;

        }

        if (formulario) {

            formulario.setAttribute(
                "aria-busy",
                "true"
            );

        }

    }


    window.addEventListener("pageshow", function () {

        enviando = false;

        if (espera) {

            espera.hidden = true;

        }

        if (formulario) {

            formulario.removeAttribute(
                "aria-busy"
            );

        }

    });


    // ======================================
    // AUTOCOMPLETAR ENTIDADES
    // ======================================

    async function autocompletar(termino) {

        if (controlador) {

            controlador.abort();

        }

        controlador = new AbortController();

        const solicitud = controlador;

        try {

            ayuda.textContent = "Buscando entidades...";

            const url = new URL(

                formulario.dataset.autocompleteUrl,

                window.location.origin

            );

            const parametros = new URLSearchParams(
                new FormData(formulario)
            );

            parametros.delete(entidad.name);

            parametros.set("q", termino);

            url.search = parametros.toString();

            const respuesta = await fetch(url, {

                method: "GET",

                credentials: "same-origin",

                cache: "no-store",

                signal: solicitud.signal,

                headers: {

                    "Accept": "application/json"

                }

            });

            if (!respuesta.ok) {

                throw new Error(
                    "Consulta no disponible."
                );

            }

            const datos = await respuesta.json();

            if (

                solicitud.signal.aborted

                || buscar.value.trim() !== termino

            ) {

                return;

            }

            sugerencias.replaceChildren();

            entidadesValidas.clear();

            for (const resultado of datos.resultados) {

                if (typeof resultado.entidad !== "string") {

                    continue;

                }

                const opcion = document.createElement(
                    "option"
                );

                opcion.value = resultado.entidad;

                opcion.label = (

                    resultado.cantidad

                    + " denuncias"

                );

                sugerencias.appendChild(opcion);

                entidadesValidas.add(
                    resultado.entidad
                );

            }

            ayuda.textContent = (

                entidadesValidas.size

                ? "Seleccione una entidad de la lista."

                : "No se encontraron entidades."

            );

        } catch (error) {

            if (error.name !== "AbortError") {

                ayuda.textContent = (

                    "No se pudo consultar las entidades."

                );

            }

        }

    }


    if (

        formulario

        && buscar

        && entidad

        && sugerencias

        && ayuda

    ) {

        buscar.addEventListener("input", function () {

            clearTimeout(temporizador);

            if (controlador) {

                controlador.abort();

            }

            const termino = buscar.value.trim();


            // Si eligio una sugerencia.

            if (entidadesValidas.has(termino)) {

                entidad.value = termino;

                ayuda.textContent = "Entidad seleccionada.";

                formulario.requestSubmit();

                return;

            }


            // Preparar una nueva busqueda.

            entidad.value = "";

            entidadesValidas.clear();

            sugerencias.replaceChildren();

            if (termino.length < 2) {

                ayuda.textContent = (

                    "Escriba al menos dos caracteres."

                );

                return;

            }

            temporizador = setTimeout(function () {

                autocompletar(termino);

            }, 350);

        });


        buscar.addEventListener("change", function () {

            const valor = buscar.value.trim();

            if (!valor) {

                entidad.value = "";

                formulario.requestSubmit();

                return;

            }

            if (entidadesValidas.has(valor)) {

                entidad.value = valor;

                formulario.requestSubmit();

            }

        });


        // ==================================
        // FILTROS AUTOMATICOS
        // ==================================

        document.querySelectorAll(

            ".filtro-automatico"

        ).forEach(function (filtro) {

            filtro.addEventListener("change", function () {

                buscar.value = entidad.value;

                formulario.requestSubmit();

            });

        });


        formulario.addEventListener("submit", function (evento) {

            if (enviando) {

                evento.preventDefault();

                return;

            }

            const valor = buscar.value.trim();

            if (valor && valor !== entidad.value) {

                if (entidadesValidas.has(valor)) {

                    entidad.value = valor;

                } else {

                    evento.preventDefault();

                    ayuda.textContent = (

                        "Debe seleccionar una entidad de la lista."

                    );

                    buscar.focus();

                    return;

                }

            }

            enviando = true;

            mostrarEspera();

        });

    }


    // ======================================
    // GENERAR GRAFICOS
    // ======================================

    const datosGraficos = document.getElementById(

        "datos-graficos-denuncias"

    );

    if (!datosGraficos) {

        return;

    }

    if (typeof Plotly === "undefined") {

        document.querySelectorAll(

            ".denuncias-plot"

        ).forEach(function (elemento) {

            elemento.textContent = (

                "No se pudo cargar la biblioteca de gráficos."

            );

        });

        return;

    }

    let graficos;

    try {

        graficos = JSON.parse(
            datosGraficos.textContent
        );

    } catch (error) {

        return;

    }

    const configuracion = {

        responsive: true,

        displaylogo: false,

        modeBarButtonsToRemove: [
            "toImage"
        ],

    };

    Object.entries(graficos).forEach(

        function ([nombre, figura]) {

            const elemento = document.getElementById(

                "grafico-" + nombre

            );

            if (!elemento) {

                return;

            }

            const layout = Object.assign(

                {},

                figura.layout,

                {

                    autosize: true,

                    separators: ",."

                }

            );

            delete layout.width;

            Plotly.newPlot(

                elemento,

                figura.data,

                layout,

                configuracion

            ).catch(function () {

                elemento.textContent = (

                    "No se pudo generar este gráfico."

                );

            });

        }

    );

});
document.addEventListener("DOMContentLoaded", function () {
    const espera = document.getElementById("espera-denuncias");
    const form = document.getElementById("formulario-denuncias");
    document.querySelectorAll(".denuncias-pestanas a, .denuncias-paginacion a").forEach(a => {
        a.addEventListener("click", e => {
            if (!e.defaultPrevented && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey && e.button === 0) {
                if (espera) espera.hidden = false;
            }
        });
    });
    document.querySelectorAll("[data-detalle]").forEach(b => {
        b.addEventListener("click", () => {
            const dialogo = document.getElementById(b.dataset.detalle);
            if (dialogo && typeof dialogo.showModal === "function") dialogo.showModal();
        });
    });
    if (form) {
        const desde = document.getElementById("fecha-desde");
        const hasta = document.getElementById("fecha-hasta");
        const validar = () => {
            hasta.setCustomValidity(desde.value && hasta.value && desde.value > hasta.value
                ? "La fecha final no puede ser anterior a la inicial." : "");
        };
        desde.addEventListener("input", validar);
        hasta.addEventListener("input", validar);
        validar();
    }
});

(function () {
    "use strict";
    function iniciar() {
        const contenedor = document.getElementById("mf-mapa");
        const selector = document.getElementById("filtro-departamento");
        const svg = document.getElementById("mf-svg");
        const estado = document.getElementById("mf-estado");
        const datos = document.getElementById("mf-datos-departamentos");
        if (!contenedor || !selector || !svg || !datos) return;

        const ns = "http://www.w3.org/2000/svg";
        const formato = new Intl.NumberFormat("es-BO");
        const nombres = {
            BENI: "Beni", CHUQUISACA: "Chuquisaca", COCHABAMBA: "Cochabamba",
            "LA PAZ": "La Paz", ORURO: "Oruro", PANDO: "Pando",
            POTOSI: "Potosí", "SANTA CRUZ": "Santa Cruz", TARIJA: "Tarija"
        };
        const centros = {
            BENI: [-65.1,-14.1], CHUQUISACA: [-64.55,-20.55],
            COCHABAMBA: [-65.6,-17.0], "LA PAZ": [-68.1,-15.65],
            ORURO: [-67.55,-18.75], PANDO: [-67.35,-11.0],
            POTOSI: [-66.5,-20.8], "SANTA CRUZ": [-61.55,-17.0],
            TARIJA: [-63.85,-21.65]
        };
        const cero = {cantidad:0,admitidas:0,pendientes:0,finalizadas:0};

        function normalizar(nombre) {
            const valor = String(nombre || "").normalize("NFD")
                .replace(/[\u0300-\u036f]/g,"").toUpperCase().trim()
                .replace(/\s+/g," ").replace(/^DEPARTAMENTO DE(L)? /,"");
            return valor === "EL BENI" ? "BENI" : valor;
        }

        function cantidad(valor) {
            const n = Number(valor);
            return Number.isFinite(n) && n >= 0 ? n : 0;
        }

        function mostrar(clave) {
            const fila = filas.get(clave);
            document.getElementById("mf-nombre").textContent = nombres[clave] || "Departamentos de Bolivia";
            document.getElementById("mf-ayuda").textContent = fila
                ? "Seleccione el departamento para consultar sus denuncias."
                : "No hay denuncias en este departamento con los filtros actuales.";
            const registro = fila || cero;
            for (const [id,campo] of [
                ["mf-total","cantidad"],["mf-entidades","admitidas"],
                ["mf-activos","pendientes"],["mf-inactivos","finalizadas"]
            ]) document.getElementById(id).textContent = formato.format(cantidad(registro[campo]));
        }

        function seleccionar(clave) {
            const opciones = Array.from(selector.options)
                .filter(o => normalizar(o.value) === clave);
            if (opciones.length !== 1) {
                estado.hidden = false;
                estado.textContent = "Seleccione el valor exacto en el filtro Departamento.";
                return;
            }
            const opcion = opciones[0];
            if (!opcion || opcion.disabled || selector.disabled) return;
            if (selector.value === opcion.value) return;
            selector.value = opcion.value;
            selector.dispatchEvent(new Event("change", {bubbles:true}));
        }

        function mercator(p) {
            const lon = Number(p[0]);
            const lat = Number(p[1]);
            if (!Number.isFinite(lon) || !Number.isFinite(lat) || Math.abs(lat) >= 90)
                throw new Error("Coordenadas geográficas no válidas.");
            return [lon*Math.PI/180, Math.log(Math.tan(Math.PI/4+lat*Math.PI/360))];
        }

        function color(n,max) {
            if (!n) return "#edf2f7";
            const t = Math.sqrt(n/max);
            const base=[239,230,195], alto=[128,105,47];
            return "rgb("+base.map((v,i)=>Math.round(v+(alto[i]-v)*t)).join(",")+")";
        }

        let filas;
        try {
            const registros = JSON.parse(datos.textContent);
            filas = new Map();
            for (const r of (Array.isArray(registros) ? registros : [])) {
                const clave = normalizar(r.departamento);
                const acumulado = filas.get(clave) || {...cero};
                for (const campo of Object.keys(cero)) acumulado[campo] += cantidad(r[campo]);
                filas.set(clave, acumulado);
            }
        } catch (error) {
            estado.textContent="No fue posible leer las estadísticas departamentales.";
            return;
        }

        document.getElementById("mf-limpiar").addEventListener("click",()=>seleccionar(""));
        if (selector.value && nombres[normalizar(selector.value)]) mostrar(normalizar(selector.value));

        fetch(contenedor.dataset.geojson,{credentials:"same-origin"})
            .then(r=>{
                if(!r.ok) throw new Error("HTTP "+r.status);
                return r.json();
            })
            .then(geo=>{
                if(geo.type!=="FeatureCollection" || !Array.isArray(geo.features))
                    throw new Error("GeoJSON inválido.");
                const regiones=geo.features.map(f=>{
                    const clave=normalizar(f.properties && f.properties.shapeName);
                    const g=f.geometry;
                    if (!nombres[clave] || !g || !["Polygon","MultiPolygon"].includes(g.type))
                        throw new Error("Departamento o geometría no reconocidos.");
                    return {clave,poligonos:(g.type==="Polygon"?[g.coordinates]:g.coordinates)
                        .map(pol=>pol.map(anillo=>anillo.map(mercator)))};
                });
                if(regiones.length!==9 || new Set(regiones.map(r=>r.clave)).size!==9)
                    throw new Error("El GeoJSON debe contener nueve departamentos únicos.");

                let xmin=Infinity,xmax=-Infinity,ymin=Infinity,ymax=-Infinity;
                regiones.forEach(r=>r.poligonos.forEach(p=>p.forEach(a=>a.forEach(([x,y])=>{
                    xmin=Math.min(xmin,x); xmax=Math.max(xmax,x);
                    ymin=Math.min(ymin,y); ymax=Math.max(ymax,y);
                }))));
                const escala=Math.min(550/(xmax-xmin),510/(ymax-ymin));
                if (!Number.isFinite(escala) || escala<=0) throw new Error("Límites geográficos inválidos.");
                const ox=(600-(xmax-xmin)*escala)/2;
                const oy=(560-(ymax-ymin)*escala)/2;
                function proyectar([x,y]) {
                    return [(ox+(x-xmin)*escala).toFixed(2),(oy+(ymax-y)*escala).toFixed(2)];
                }
                const max=Math.max(0,...regiones.map(r=>cantidad((filas.get(r.clave)||cero).cantidad)));
                const seleccion=normalizar(selector.value);
                const fragmento=document.createDocumentFragment();
                const etiquetas=document.createDocumentFragment();

                for (const r of regiones) {
                    const registro=filas.get(r.clave)||cero;
                    const n=cantidad(registro.cantidad);
                    const path=document.createElementNS(ns,"path");
                    const d=r.poligonos.map(p=>p.map(a=>a.map((v,i)=>
                        (i===0?"M":"L")+proyectar(v).join(",")).join(" ")+" Z").join(" ")).join(" ");
                    path.setAttribute("d",d);
                    path.setAttribute("fill-rule","evenodd");
                    path.setAttribute("fill",color(n,max));
                    path.setAttribute("tabindex","0");
                    path.setAttribute("role","button");
                    path.setAttribute("aria-label",nombres[r.clave]+", "+formato.format(n)+" denuncias");
                    path.setAttribute("aria-pressed",String(seleccion===r.clave));
                    if(seleccion===r.clave) path.classList.add("mf-seleccionado");
                    const title=document.createElementNS(ns,"title");
                    title.textContent=nombres[r.clave]+": "+formato.format(n)+" denuncias, "+
                        formato.format(cantidad(registro.admitidas))+" admitidas";
                    path.appendChild(title);
                    path.addEventListener("pointerenter",()=>mostrar(r.clave));
                    path.addEventListener("focus",()=>mostrar(r.clave));
                    path.addEventListener("click",()=>seleccionar(r.clave));
                    path.addEventListener("keydown",e=>{
                        if(e.key==="Enter"||e.key===" "){ e.preventDefault(); seleccionar(r.clave); }
                    });
                    fragmento.appendChild(path);

                    const [x,y]=proyectar(mercator(centros[r.clave]));
                    const etiqueta=document.createElementNS(ns,"text");
                    etiqueta.setAttribute("x",x);
                    etiqueta.setAttribute("y",y);
                    etiqueta.textContent=nombres[r.clave];
                    etiqueta.setAttribute("aria-hidden","true");
                    etiquetas.appendChild(etiqueta);
                }
                svg.replaceChildren(fragmento,etiquetas);
                document.getElementById("mf-maximo").textContent=formato.format(max);
                estado.hidden=true;
                svg.removeAttribute("hidden");
                document.getElementById("mf-leyenda").hidden=false;
            })
            .catch(()=>{
                estado.textContent="No fue posible cargar el mapa. Puede seguir usando el filtro Departamento.";
                svg.setAttribute("hidden","");
            });
    }
    if(document.readyState==="loading") document.addEventListener("DOMContentLoaded",iniciar,{once:true});
    else iniciar();
})();

// SITPRECO_EXPORTACION_ESPERA_V2
document.addEventListener("DOMContentLoaded", function () {
    "use strict";

    const form = document.getElementById("form-exportacion-denuncias");
    const espera = document.getElementById("espera-denuncias");
    if (!form || !espera) return;

    const panel = document.querySelector(".denuncias-contenedor");
    const mensaje = espera.querySelector(".denuncias-carga-contenido strong");
    const detalle = espera.querySelector(".denuncias-carga-contenido p");
    const botones = Array.from(form.querySelectorAll('button[name="formato"]'));
    let descargando = false;

    form.addEventListener("submit", async function (evento) {
        const boton = evento.submitter || document.activeElement;
        const formato = boton && boton.name === "formato" ? boton.value : "";
        if (formato !== "excel" && formato !== "pdf") {
            evento.preventDefault();
            return;
        }
        evento.preventDefault();
        if (descargando || boton.disabled) return;
// VALIDAR LIMITE DE EXPORTACION PDF

if (formato === "pdf") {

    const total = Number(boton.dataset.total);

    const limite = Number(boton.dataset.limite || 1000);

    if (total > limite) {

        const formatoNumero = new Intl.NumberFormat("es-BO");

        alert(
            "LÍMITE DE EXPORTACIÓN PDF\n\n" +
            "La consulta contiene " +
            formatoNumero.format(total) +
            " registros.\n\n" +
            "El máximo permitido es de " +
            formatoNumero.format(limite) +
            " registros.\n\n" +
            "Seleccione filtros más específicos " +
            "o utilice la exportación en Excel."
        );

        return;

    }

}

        const datos = new FormData(form);
        datos.set("formato", formato);
        const accion = new URL(form.action, location.href);
        if (accion.origin !== location.origin) {
            window.alert("La ruta de exportación no es válida.");
            return;
        }
        const estados = botones.map(b => b.disabled);
        const msgAnterior = mensaje ? mensaje.textContent : "";
        const detalleAnterior = detalle ? detalle.textContent : "";
        const inertAnterior = panel ? panel.inert : false;
        descargando = true;
        botones.forEach(b => b.disabled = true);
        form.setAttribute("aria-busy", "true");
        if (panel) panel.inert = true;
        if (mensaje) mensaje.textContent = "Generando reporte " + formato.toUpperCase() + "...";
        if (detalle) detalle.textContent = "Espere mientras se consulta la información y se prepara la descarga.";
        espera.hidden = false;
        let error = "";

        try {
            const respuesta = await fetch(accion.href, {
                method: "POST",
                body: datos,
                credentials: "same-origin",
                cache: "no-store",
                redirect: "error",
            });

            if (!respuesta.ok) {
                if ([400, 409, 503].includes(respuesta.status)) {
                    const texto = (await respuesta.text()).trim();
                    // Los mensajes de validación son breves; no exponer páginas HTML de error.
                    error = texto && texto.length <= 300 && !/[<>]/.test(texto)
                        ? texto : "No fue posible generar el reporte. Verifique la consulta.";
                } else if (respuesta.status === 403 || respuesta.status === 401) {
                    error = "No tiene permiso para exportar o su sesión ha vencido.";
                } else {
                    error = "No fue posible generar el reporte (HTTP " + respuesta.status + ").";
                }
                return;
            }

            const mime = (respuesta.headers.get("Content-Type") || "").split(";")[0].trim().toLowerCase();
            const esperado = formato === "excel"
                ? "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" : "application/pdf";
            const disposicion = respuesta.headers.get("Content-Disposition") || "";
            if (mime !== esperado || !/^attachment\b/i.test(disposicion)) {
                error = "La respuesta del servidor no es un archivo válido. Compruebe su sesión.";
                return;
            }

            const archivo = await respuesta.blob();
            if (!archivo.size) {
                error = "El servidor devolvió un archivo vacío.";
                return;
            }
            const ext = formato === "excel" ? "xlsx" : "pdf";
            const match = /filename="?([a-zA-Z0-9_.-]+)"?/i.exec(disposicion);
            const nombre = match && match[1].toLowerCase().endsWith("." + ext)
                ? match[1] : "denuncias_sitpreco." + ext;
            const url = URL.createObjectURL(archivo);
            try {
                const enlace = document.createElement("a");
                enlace.href = url;
                enlace.download = nombre;
                document.body.appendChild(enlace);
                enlace.click();
                enlace.remove();
            } finally {
                setTimeout(() => URL.revokeObjectURL(url), 60000);
            }
        } catch (_) {
            error = "No fue posible completar la descarga. Verifique la conexión y la sesión.";
        } finally {
            espera.hidden = true;
            if (mensaje) mensaje.textContent = msgAnterior;
            if (detalle) detalle.textContent = detalleAnterior;
            if (panel) panel.inert = inertAnterior;
            form.removeAttribute("aria-busy");
            botones.forEach((b, i) => b.disabled = estados[i]);
            descargando = false;
            if (error) window.alert(error);
            if (!boton.disabled) boton.focus();
        }
    });
});
