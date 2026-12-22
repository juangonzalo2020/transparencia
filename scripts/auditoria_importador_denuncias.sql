BEGIN;

-- ==========================================
-- PERMISOS DEL PROPIETARIO DE AUDITORIA
-- ==========================================

GRANT USAGE ON SCHEMA plataforma
TO propietario_auditoria;


-- ==========================================
-- FUNCION DE AUDITORIA DEL IMPORTADOR
-- ==========================================

CREATE OR REPLACE FUNCTION
plataforma.auditar_ejecucion_importacion_denuncia()

RETURNS trigger

LANGUAGE plpgsql

SECURITY DEFINER

SET search_path = pg_catalog, pg_temp

AS $$

DECLARE

    v_resultado varchar(15);

    v_descripcion text;

    v_cantidad integer;

BEGIN

    -- VERIFICAR ORIGEN DEL TRIGGER

    IF TG_TABLE_SCHEMA <> 'plataforma'
       OR TG_TABLE_NAME <> 'bi_denuncias_importaciones'
       OR TG_OP <> 'UPDATE'
    THEN

        RAISE EXCEPTION
            'Origen de auditoria no autorizado.';

    END IF;


    -- VERIFICAR USUARIO DEL PROCESO

    IF SESSION_USER <> 'importador_denuncias'
    THEN

        RAISE EXCEPTION
            'Usuario de importacion no autorizado.';

    END IF;


    -- VERIFICAR TRANSICION

    IF OLD.estado <> 'PROCESANDO'
    THEN

        RAISE EXCEPTION
            'Estado anterior de importacion incorrecto.';

    END IF;


    -- ======================================
    -- IMPORTACION SATISFACTORIA
    -- ======================================

    IF NEW.estado = 'APLICADA'
    THEN

        v_resultado := 'EXITOSO';

        v_descripcion :=
            'Importacion automatica de denuncias '
            'completada correctamente.';

        IF jsonb_typeof(
            NEW.resumen_aplicacion -> 'registros_validos'
        ) IS DISTINCT FROM 'number'
        THEN

            RAISE EXCEPTION
                'Cantidad de registros invalidada.';

        END IF;

        IF (
            NEW.resumen_aplicacion ->> 'registros_validos'
        ) !~ '^[0-9]+$'
        THEN

            RAISE EXCEPTION
                'Cantidad de registros incorrecta.';

        END IF;

        v_cantidad := (
            NEW.resumen_aplicacion ->> 'registros_validos'
        )::integer;


    -- ======================================
    -- IMPORTACION FALLIDA
    -- ======================================

    ELSIF NEW.estado = 'FALLIDA'
    THEN

        v_resultado := 'FALLIDO';

        v_descripcion :=
            'El procesamiento automatico de la '
            'importacion de denuncias finalizo con error.';

        v_cantidad := NULL;

    ELSE

        RAISE EXCEPTION
            'Estado final de importacion incorrecto.';

    END IF;


    -- ======================================
    -- REGISTRAR EVENTO DE AUDITORIA
    -- ======================================

    INSERT INTO plataforma.auditoria_eventos (

        usuario_id,

        nombre_usuario,

        nombre_completo,

        rol_usuario,

        accion,

        resultado,

        modulo,

        recurso,

        descripcion,

        detalles,

        cantidad_registros,

        direccion_ip,

        agente_usuario,

        metodo_http,

        ruta,

        codigo_http,

        fecha_evento

    )

    VALUES (

        NULL,

        'importador_denuncias',

        'Servicio automatico de importacion',

        '',

        'EJECUCION_IMPORTACION',

        v_resultado,

        'denuncias_bi',

        'importacion_denuncias:' || NEW.codigo::text,

        v_descripcion,

        jsonb_build_object(

            'dashboard',
            'seguimiento-denuncias',

            'importacion',
            NEW.codigo::text,

            'confirmado_por_id',
            NEW.confirmado_por_id,

            'estado',
            NEW.estado,

            'cantidad_registros',
            v_cantidad

        ),

        v_cantidad,

        NULL,

        '',

        '',

        '',

        NULL,

        clock_timestamp()

    );

    RETURN NEW;

END;

$$;


-- ==========================================
-- PROTEGER FUNCION
-- ==========================================

ALTER FUNCTION
plataforma.auditar_ejecucion_importacion_denuncia()

OWNER TO propietario_auditoria;


REVOKE ALL ON FUNCTION
plataforma.auditar_ejecucion_importacion_denuncia()

FROM PUBLIC;


REVOKE ALL ON FUNCTION
plataforma.auditar_ejecucion_importacion_denuncia()

FROM app_bi;


REVOKE ALL ON FUNCTION
plataforma.auditar_ejecucion_importacion_denuncia()

FROM importador_denuncias;


-- ==========================================
-- CREAR TRIGGER DE AUDITORIA
-- ==========================================

DROP TRIGGER IF EXISTS
trg_auditar_ejecucion_importacion_denuncia

ON plataforma.bi_denuncias_importaciones;


CREATE TRIGGER
trg_auditar_ejecucion_importacion_denuncia

AFTER UPDATE OF estado

ON plataforma.bi_denuncias_importaciones

FOR EACH ROW

WHEN (

    OLD.estado = 'PROCESANDO'

    AND NEW.estado IN (
        'APLICADA',
        'FALLIDA'
    )

)

EXECUTE FUNCTION
plataforma.auditar_ejecucion_importacion_denuncia();


COMMIT;


-- ==========================================
-- VERIFICACION DE TRIGGERS
-- ==========================================

SELECT

    tgname AS trigger,

    tgenabled AS habilitado

FROM pg_trigger

WHERE tgrelid =
    'plataforma.bi_denuncias_importaciones'::regclass

AND NOT tgisinternal;


-- ==========================================
-- VERIFICACION DE PERMISOS
-- ==========================================

SELECT

    has_table_privilege(
        'importador_denuncias',
        'plataforma.auditoria_eventos',
        'INSERT'
    ) AS insercion_directa,

    has_table_privilege(
        'importador_denuncias',
        'plataforma.auditoria_eventos',
        'UPDATE'
    ) AS modificacion_directa,

    has_table_privilege(
        'importador_denuncias',
        'plataforma.auditoria_eventos',
        'DELETE'
    ) AS eliminacion_directa,

    has_function_privilege(
        'importador_denuncias',
        'plataforma.auditar_ejecucion_importacion_denuncia()',
        'EXECUTE'
    ) AS ejecucion_directa;