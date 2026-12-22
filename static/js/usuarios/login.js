
document.addEventListener('DOMContentLoaded', function () {

    const contenedor = document.querySelector(
        '.captcha-contenedor'
    );

    const boton = document.getElementById(
        'renovar-captcha'
    );

    const mensaje = document.getElementById(
        'captcha-mensaje'
    );

    if (!contenedor || !boton) {
        return;
    }

    const formulario = contenedor.closest('form');

    const imagen = contenedor.querySelector(
        'img.captcha'
    );

    const clave = document.getElementById(
        'id_captcha_0'
    );

    const respuesta = document.getElementById(
        'id_captcha_1'
    );

    if (!formulario || !imagen || !clave || !respuesta) {
        return;
    }

    const csrf = formulario.querySelector(
        'input[name="csrfmiddlewaretoken"]'
    );

    const botonesIngreso = formulario.querySelectorAll(
        'button[type="submit"], input[type="submit"]'
    );

    let renovando = false;

    let codigoDisponible = true;


    // ======================================
    // MOSTRAR MENSAJES
    // ======================================

    function mostrarMensaje(texto, error = false) {

        if (!mensaje) {
            return;
        }

        mensaje.textContent = texto;

        mensaje.classList.toggle(
            'captcha-mensaje-error',
            error
        );

    }


    // ======================================
    // CONTROLAR BOTONES DE INGRESO
    // ======================================

    function actualizarBotonesIngreso() {

        botonesIngreso.forEach(function (elemento) {

            elemento.disabled = (
                renovando || !codigoDisponible
            );

        });

    }


    // ======================================
    // IMPEDIR ENVIO DURANTE LA RENOVACION
    // ======================================

    formulario.addEventListener('submit', function (evento) {

        if (renovando || !codigoDisponible) {

            evento.preventDefault();

            mostrarMensaje(

                renovando

                    ? 'Espere mientras se genera el código.'

                    : 'Debe generar un nuevo código de seguridad.',

                true

            );

        }

    });


    // ======================================
    // RENOVACION SEGURA DEL CAPTCHA
    // ======================================

    async function renovarCaptcha(evento) {

        evento.preventDefault();

        if (renovando) {
            return;
        }

        if (!csrf || !csrf.value) {

            mostrarMensaje(

                'No se pudo verificar la seguridad de la sesión. ' +
                'Recargue la página.',

                true

            );

            return;

        }

        renovando = true;

        boton.disabled = true;

        actualizarBotonesIngreso();

        const textoOriginal = boton.textContent;

        boton.textContent = 'Generando código...';

        mostrarMensaje('');

        try {

            const parametros = new URLSearchParams();

            parametros.set(
                'clave_anterior',
                clave.value
            );

            const resultado = await fetch(

                boton.dataset.url,

                {

                    method: 'POST',

                    credentials: 'same-origin',

                    cache: 'no-store',

                    headers: {

                        'X-CSRFToken': csrf.value,

                        'X-Requested-With':
                            'XMLHttpRequest',

                        'Content-Type':
                            'application/x-www-form-urlencoded;charset=UTF-8',

                        'Accept':
                            'application/json',

                    },

                    body: parametros.toString(),

                }

            );


            // ==============================
            // LIMITE DE SOLICITUDES
            // ==============================

            if (resultado.status === 429) {

                const espera = Number(

                    resultado.headers.get(
                        'Retry-After'
                    )

                );

                const textoEspera = (

                    Number.isFinite(espera) && espera > 0

                        ? `Intente nuevamente en ${espera} segundos.`

                        : 'Intente nuevamente más tarde.'

                );

                mostrarMensaje(

                    'Ha superado el límite de renovaciones. ' +
                    textoEspera,

                    true

                );

                return;

            }
// ======================================
// CAPTCHA ANTERIOR INVALIDADO
// ======================================

if (resultado.status === 409) {

    codigoDisponible = false;

    respuesta.value = '';

    mostrarMensaje(

        'El código anterior ya no es válido. ' +
        'Recargue la página para continuar.',

        true

    );

    return;

}

            // ==============================
            // PROTECCION CSRF
            // ==============================

            if (resultado.status === 403) {

                mostrarMensaje(

                    'No se pudo verificar la sesión. ' +
                    'Recargue la página e intente nuevamente.',

                    true

                );

                return;

            }


            // ==============================
            // VERIFICAR RESPUESTA
            // ==============================

            if (!resultado.ok) {

                throw new Error(

                    'No se pudo renovar el CAPTCHA.'

                );

            }

            // El servidor puede haber invalidado
            // el CAPTCHA anterior.

            codigoDisponible = false;

            const datos = await resultado.json();

            if (!datos.key || !datos.image_url) {

                throw new Error(

                    'Respuesta CAPTCHA incorrecta.'

                );

            }

            const urlImagen = new URL(

                datos.image_url,

                window.location.origin

            );

            if (urlImagen.origin !== window.location.origin) {

                throw new Error(

                    'Origen de imagen no autorizado.'

                );

            }


            // ==============================
            // ACTUALIZAR CLAVE
            // ==============================

            clave.value = datos.key;

            respuesta.value = '';


            // ==============================
            // CARGAR NUEVA IMAGEN
            // ==============================

            const nuevaImagen = new Image();

            await new Promise(function (resolve, reject) {

                nuevaImagen.onload = resolve;

                nuevaImagen.onerror = reject;

                nuevaImagen.src = urlImagen.href;

            });

            imagen.src = urlImagen.href;

            if (imagen.hasAttribute('srcset')) {

                imagen.removeAttribute('srcset');

            }

            codigoDisponible = true;


            // ==============================
            // LIMPIAR ERRORES ANTERIORES
            // ==============================

            contenedor.querySelectorAll(
                '.errorlist'
            ).forEach(function (elemento) {

                elemento.remove();

            });

            respuesta.removeAttribute(
                'aria-invalid'
            );

            mostrarMensaje(

                'Nuevo código generado correctamente.'

            );

            respuesta.focus();

        } catch (error) {

            // Ante un error de comunicacion no podemos
            // garantizar que el codigo anterior siga vigente.

            codigoDisponible = false;

            respuesta.value = '';

            mostrarMensaje(

                'No se pudo completar la renovación. ' +
                'Genere nuevamente el código o recargue la página.',

                true

            );

        } finally {

            renovando = false;

            boton.disabled = false;

            boton.textContent = textoOriginal;

            actualizarBotonesIngreso();

        }

    }


    // ======================================
    // EVENTO DE RENOVACION
    // ======================================

    boton.addEventListener(

        'click',

        renovarCaptcha

    );

});
