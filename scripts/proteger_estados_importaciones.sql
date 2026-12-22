BEGIN;


-- ========================================================
-- FUNCION DE CONTROL DE ESTADOS
-- ========================================================

CREATE OR REPLACE FUNCTION
plataforma.controlar_estado_importacion_denuncia()

RETURNS trigger

LANGUAGE plpgsql

SECURITY INVOKER

SET search_path = pg_catalog, plataforma

AS $$

BEGIN

    -- ====================================================
    -- CONTROL DE NUEVAS IMPORTACIONES
    -- ====================================================

    IF TG_OP = 'INSERT' THEN

        IF current_user <> 'app_bi' THEN

            RAISE EXCEPTION
                'Usuario no autorizado para crear importaciones.'
                USING ERRCODE = '42501';

        END IF;


        IF NEW.estado <> 'RECIBIDA' THEN

            RAISE EXCEPTION
                'Una nueva importacion debe estar RECIBIDA.';

        END IF;


        IF NEW.sha256 !~ '^[0-9a-f]{64}$' THEN

            RAISE EXCEPTION
                'Hash SHA256 invalido.';

        END IF;


        IF NEW.confirmado_por_id IS NOT NULL

            OR NEW.fecha_confirmacion IS NOT NULL

            OR NEW.fecha_validacion IS NOT NULL

            OR NEW.fecha_inicio IS NOT NULL

            OR NEW.fecha_finalizacion IS NOT NULL

            OR NEW.resumen_validacion <> '{}'::jsonb

            OR NEW.resumen_aplicacion <> '{}'::jsonb

        THEN

            RAISE EXCEPTION
                'Estado inicial de importacion incoherente.';

        END IF;


        RETURN NEW;

    END IF;


    -- ====================================================
    -- PROTEGER IDENTIFICACION Y ARCHIVO ORIGINAL
    -- ====================================================

    IF NEW.codigo IS DISTINCT FROM OLD.codigo

        OR NEW.nombre_archivo IS DISTINCT FROM OLD.nombre_archivo

        OR NEW.sha256 IS DISTINCT FROM OLD.sha256

        OR NEW.tamano_bytes IS DISTINCT FROM OLD.tamano_bytes

        OR NEW.zona_horaria IS DISTINCT FROM OLD.zona_horaria

        OR NEW.usuario_id IS DISTINCT FROM OLD.usuario_id

        OR NEW.fecha_creacion IS DISTINCT FROM OLD.fecha_creacion

    THEN

        RAISE EXCEPTION
            'No se permite modificar la identificacion de la importacion.';

    END IF;


    -- ====================================================
    -- PROTEGER ESTADOS DEFINITIVOS
    -- ====================================================

    IF OLD.estado IN (

        'APLICADA',

        'FALLIDA',

        'CANCELADA'

    ) THEN

        RAISE EXCEPTION
            'La importacion se encuentra en un estado definitivo.';

    END IF;


    -- ====================================================
    -- CONTROL DE LA APLICACION WEB
    -- ====================================================

    IF current_user = 'app_bi' THEN


        IF NOT (

            (
                OLD.estado = 'RECIBIDA'

                AND NEW.estado IN (

                    'VALIDADA',

                    'FALLIDA',

                    'CANCELADA'

                )
            )

            OR

            (
                OLD.estado = 'VALIDADA'

                AND NEW.estado IN (

                    'SOLICITADA',

                    'FALLIDA',

                    'CANCELADA'

                )
            )

            OR

            (
                OLD.estado = 'SOLICITADA'

                AND NEW.estado = 'CANCELADA'
            )

        ) THEN

            RAISE EXCEPTION
                'Transicion no autorizada para app_bi.';

        END IF;


        -- REQUISITOS DE VALIDACION

        IF NEW.estado = 'VALIDADA' THEN

            IF NEW.fecha_validacion IS NULL

                OR NEW.resumen_validacion = '{}'::jsonb

                OR jsonb_typeof(
                    NEW.resumen_validacion
                ) <> 'object'

            THEN

                RAISE EXCEPTION
                    'La importacion no tiene una validacion registrada.';

            END IF;

        ELSE

            IF NEW.fecha_validacion IS DISTINCT FROM OLD.fecha_validacion

                OR NEW.resumen_validacion IS DISTINCT FROM OLD.resumen_validacion

            THEN

                RAISE EXCEPTION
                    'No se permite alterar el resultado de validacion.';

            END IF;

        END IF;


        -- REQUISITOS DE CONFIRMACION

        IF NEW.estado = 'SOLICITADA' THEN

            IF NEW.confirmado_por_id IS NULL

                OR NEW.fecha_confirmacion IS NULL

                OR NEW.fecha_validacion IS NULL

            THEN

                RAISE EXCEPTION
                    'La importacion requiere una confirmacion valida.';

            END IF;

        ELSE

            IF NEW.confirmado_por_id IS DISTINCT FROM OLD.confirmado_por_id

                OR NEW.fecha_confirmacion IS DISTINCT FROM OLD.fecha_confirmacion

            THEN

                RAISE EXCEPTION
                    'No se permite modificar la confirmacion.';

            END IF;

        END IF;


        -- IMPEDIR RESULTADOS DE EJECUCION DESDE LA WEB

        IF NEW.resumen_aplicacion IS DISTINCT FROM OLD.resumen_aplicacion

            OR NEW.fecha_inicio IS DISTINCT FROM OLD.fecha_inicio

            OR NEW.fecha_finalizacion IS DISTINCT FROM OLD.fecha_finalizacion

        THEN

            RAISE EXCEPTION
                'La aplicacion web no puede registrar la ejecucion.';

        END IF;


        RETURN NEW;


    -- ====================================================
    -- CONTROL DEL SERVICIO IMPORTADOR
    -- ====================================================

    ELSIF current_user = 'importador_denuncias' THEN


        IF NOT (

            (
                OLD.estado = 'SOLICITADA'

                AND NEW.estado = 'PROCESANDO'
            )

            OR

            (
                OLD.estado = 'PROCESANDO'

                AND NEW.estado IN (

                    'APLICADA',

                    'FALLIDA'

                )
            )

        ) THEN

            RAISE EXCEPTION
                'Transicion no autorizada para el importador.';

        END IF;


        -- CONSERVAR VALIDACION Y CONFIRMACION

        IF NEW.resumen_validacion IS DISTINCT FROM OLD.resumen_validacion

            OR NEW.fecha_validacion IS DISTINCT FROM OLD.fecha_validacion

            OR NEW.confirmado_por_id IS DISTINCT FROM OLD.confirmado_por_id

            OR NEW.fecha_confirmacion IS DISTINCT FROM OLD.fecha_confirmacion

        THEN

            RAISE EXCEPTION
                'El importador no puede alterar la autorizacion.';

        END IF;


        IF NEW.estado = 'PROCESANDO' THEN

            IF NEW.fecha_inicio IS NULL

                OR NEW.fecha_confirmacion IS NULL

                OR NEW.fecha_finalizacion IS NOT NULL

            THEN

                RAISE EXCEPTION
                    'Datos de inicio de procesamiento invalidos.';

            END IF;

        END IF;


        IF NEW.estado IN (

            'APLICADA',

            'FALLIDA'

        ) THEN

            IF NEW.fecha_inicio IS NULL

                OR NEW.fecha_finalizacion IS NULL

                OR NEW.fecha_finalizacion < NEW.fecha_inicio

                OR NEW.fecha_inicio IS DISTINCT FROM OLD.fecha_inicio

            THEN

                RAISE EXCEPTION
                    'Fechas de finalizacion invalidas.';

            END IF;

        END IF;


        IF NEW.estado = 'APLICADA' THEN

            IF NEW.resumen_aplicacion = '{}'::jsonb

                OR jsonb_typeof(
                    NEW.resumen_aplicacion
                ) <> 'object'

            THEN

                RAISE EXCEPTION
                    'La importacion aplicada requiere resultados.';

            END IF;

        END IF;


        RETURN NEW;

    END IF;


    RAISE EXCEPTION
        'Usuario no autorizado para modificar importaciones.'
        USING ERRCODE = '42501';

END;

$$;


-- ========================================================
-- PROTEGER FUNCION
-- ========================================================

ALTER FUNCTION
plataforma.controlar_estado_importacion_denuncia()

OWNER TO postgres;


REVOKE ALL

ON FUNCTION
plataforma.controlar_estado_importacion_denuncia()

FROM PUBLIC;


GRANT EXECUTE

ON FUNCTION
plataforma.controlar_estado_importacion_denuncia()

TO app_bi, importador_denuncias;


-- ========================================================
-- CREAR TRIGGER DE PROTECCION
-- ========================================================

DROP TRIGGER IF EXISTS
trg_control_estado_importacion_denuncia

ON plataforma.bi_denuncias_importaciones;


CREATE TRIGGER
trg_control_estado_importacion_denuncia

BEFORE INSERT OR UPDATE

ON plataforma.bi_denuncias_importaciones

FOR EACH ROW

EXECUTE FUNCTION
plataforma.controlar_estado_importacion_denuncia();


COMMIT;