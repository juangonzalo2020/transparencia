// ==========================================
// PLATAFORMA BI INSTITUCIONAL
// INDICADOR DE CARGA PARA EXPORTACIONES
// ==========================================

document.addEventListener("DOMContentLoaded", function () {

    "use strict";

    const formulario = document.getElementById(
        "formulario-denuncias"
    );

    const dashboard = document.querySelector(
        ".db-denuncias"
    );

    if (!dashboard) return;


    // ======================================
    // FORMATOS AUTORIZADOS
    // ======================================

    const formatos = {

        pdf: {
            nombre: "PDF",
            extension: "pdf"
        },

        excel: {
            nombre: "Excel",
            extension: "xlsx"
        },

        csv: {
            nombre: "CSV",
            extension: "csv"
        }

    };


    // ======================================
    // CREAR VENTANA MODAL DE CARGA
    // ======================================

    const modal = document.createElement("dialog");

    modal.className =
        "db-cargando-contenido db-exportando-dialog";

    modal.setAttribute(
        "aria-labelledby",
        "db-exportando-titulo"
    );

    modal.setAttribute(
        "aria-describedby",
        "db-exportando-mensaje"
    );


    // ICONO ANIMADO

    const spinner = document.createElement("div");

    spinner.className = "db-spinner";

    spinner.setAttribute(
        "aria-hidden",
        "true"
    );


    // TITULO

    const titulo = document.createElement("h3");

    titulo.id = "db-exportando-titulo";

    titulo.textContent = "Generando reporte";


    // MENSAJE DE ESTADO

    const mensaje = document.createElement("p");

    mensaje.id = "db-exportando-mensaje";

    mensaje.setAttribute(
        "aria-live",
        "polite"
    );


    // MENSAJE INFERIOR

    const nota = document.createElement("small");

    nota.textContent =
        "Por favor, espere. La descarga comenzará automáticamente.";


    // INCORPORAR ELEMENTOS

    modal.append(
        spinner,
        titulo,
        mensaje,
        nota
    );

    document.body.appendChild(modal);


    // ======================================
    // ESTADO DE EXPORTACION
    // ======================================

    let exportando = false;


    // IMPEDIR CIERRE MEDIANTE ESCAPE

    modal.addEventListener(

        "cancel",

        function (evento) {

            evento.preventDefault();

        }

    );


    // ======================================
    // OBTENER NOMBRE DEL ARCHIVO
    // ======================================

    function obtenerNombre(respuesta, extension) {

        const cabecera = respuesta.headers.get(
            "Content-Disposition"
        ) || "";

        let nombre = "";


        // NOMBRES CODIFICADOS EN UTF-8

        const extendido = cabecera.match(
            /filename\*\s*=\s*UTF-8''([^;]+)/i
        );

        if (extendido) {

            try {

                nombre = decodeURIComponent(
                    extendido[1].trim()
                );

            } catch (_) {

                nombre = "";

            }

        }


        // NOMBRE CONVENCIONAL

        if (!nombre) {

            const normal = cabecera.match(
                /filename\s*=\s*(?:"([^"]+)"|([^;]+))/i
            );

            if (normal) {

                nombre = normal[1] || normal[2];

            }

        }


        // LIMPIAR NOMBRE DEL ARCHIVO

        nombre = nombre.trim()

            .replace(/[\\/:*?"<>|\x00-\x1f\x7f]/g, "_")

            .replace(/^[. ]+|[. ]+$/g, "");


        // NOMBRE ALTERNATIVO

        if (

            !nombre.toLowerCase().endsWith(
                "." + extension
            )

        ) {

            nombre = "reporte_denuncias." + extension;

        }

        return nombre;

    }


    // ======================================
    // PROCESAR DESCARGA
    // ======================================

    async function descargar(enlace, formato) {

        const url = new URL(

            enlace.href,

            location.href

        );


        // VALIDAR ORIGEN DE LA DESCARGA

        if (url.origin !== location.origin) {

            alert(
                "No se pudo validar la dirección del reporte."
            );

            return;

        }


        exportando = true;


        // CONTROL DE TIEMPO DE ESPERA

        const controlador = new AbortController();

        const temporizador = setTimeout(

            () => controlador.abort(),

            300000

        );


        let error = "";


        try {

            // MOSTRAR INDICADOR Y BLOQUEAR PANTALLA

            mensaje.textContent =

                "Preparando el reporte en formato " +

                formato.nombre +

                "...";

            modal.showModal();


            // SOLICITAR REPORTE AL SERVIDOR

            const respuesta = await fetch(

                url.href,

                {

                    method: "GET",

                    credentials: "same-origin",

                    redirect: "error",

                    cache: "no-store",

                    signal: controlador.signal

                }

            );


            // VALIDAR PERMISOS

            if (

                respuesta.status === 401 ||

                respuesta.status === 403

            ) {

                throw new Error(

                    "No tiene autorización para descargar " +

                    "el reporte o su sesión ha expirado."

                );

            }


            // VERIFICAR RESPUESTA HTTP

            if (!respuesta.ok) {

                throw new Error(

                    "El servidor no pudo generar el reporte. " +

                    "HTTP " + respuesta.status

                );

            }


            // VERIFICAR TIPO DE RESPUESTA

            const disposicion = respuesta.headers.get(

                "Content-Disposition"

            ) || "";


            const tipo = respuesta.headers.get(

                "Content-Type"

            ) || "";


            if (

                !/^attachment\b/i.test(
                    disposicion.trim()
                )

                ||

                /text\/html|application\/json/i.test(tipo)

            ) {

                throw new Error(

                    "El servidor no devolvió un archivo válido."

                );

            }


            // RECIBIR ARCHIVO COMPLETO

            mensaje.textContent =

                "Recibiendo archivo " +

                formato.nombre +

                "...";


            const archivo = await respuesta.blob();


            if (!archivo.size) {

                throw new Error(

                    "El reporte recibido está vacío."

                );

            }


            // CREAR DESCARGA EN EL NAVEGADOR

            const objetoUrl = URL.createObjectURL(
                archivo
            );

            const descarga = document.createElement("a");

            descarga.href = objetoUrl;

            descarga.download = obtenerNombre(

                respuesta,

                formato.extension

            );

            descarga.hidden = true;

            document.body.appendChild(descarga);


            try {

                descarga.click();

            } finally {

                descarga.remove();


                // LIBERAR MEMORIA

                setTimeout(

                    () => URL.revokeObjectURL(objetoUrl),

                    60000

                );

            }


        } catch (e) {

            // CONTROL DE ERRORES

            if (e.name === "AbortError") {

                error =

                    "La descarga superó el tiempo de espera " +

                    "de cinco minutos. Intente nuevamente.";

            } else if (e instanceof TypeError) {

                error =

                    "No se pudo completar la descarga. " +

                    "Verifique su conexión y sesión.";

            } else {

                error = e.message ||

                    "No fue posible descargar el reporte.";

            }


            console.error(

                "Error al descargar reporte:",

                e

            );


        } finally {

            // DESBLOQUEAR PANTALLA

            clearTimeout(temporizador);


            if (modal.open) {

                modal.close();

            }


            exportando = false;


            // RESTAURAR FOCO

            if (enlace.isConnected) {

                enlace.focus({

                    preventScroll: true

                });

            }

        }


        // MOSTRAR ERROR DESPUES DE DESBLOQUEAR

        if (error) {

            alert(error);

        }

    }


    // ======================================
    // CONTROLAR BOTONES DE EXPORTACION
    // ======================================

    dashboard.addEventListener(

        "click",

        function (evento) {

            const enlace = evento.target.closest(

                "a[data-exportacion]"

            );


            if (

                !enlace ||

                !dashboard.contains(enlace)

            ) {

                return;

            }


            const formato = formatos[

                enlace.dataset.exportacion

            ];


            if (!formato) {

                return;

            }


            evento.preventDefault();


            // IMPEDIR OPERACIONES SIMULTANEAS

            if (

                exportando ||

                (

                    formulario &&

                    formulario.getAttribute(
                        "aria-busy"
                    ) === "true"

                )

            ) {

                return;

            }


            descargar(

                enlace,

                formato

            );

        }

    );

});