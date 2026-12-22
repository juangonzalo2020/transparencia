BEGIN;

ALTER TABLE plataforma.bi_denuncias_importaciones
OWNER TO postgres;


-- RETIRAR PRIVILEGIOS GENERALES

REVOKE ALL PRIVILEGES
ON TABLE plataforma.bi_denuncias_importaciones
FROM PUBLIC, app_bi, importador_denuncias;


-- PERMISOS DE LA APLICACION WEB

GRANT SELECT, INSERT
ON TABLE plataforma.bi_denuncias_importaciones
TO app_bi;


GRANT UPDATE (

    estado,
    resumen_validacion,
    mensaje_error,
    fecha_validacion,
    fecha_confirmacion,
    confirmado_por_id,
    fecha_actualizacion

)
ON TABLE plataforma.bi_denuncias_importaciones
TO app_bi;


-- PERMISOS DEL SERVICIO IMPORTADOR

GRANT SELECT
ON TABLE plataforma.bi_denuncias_importaciones
TO importador_denuncias;


GRANT UPDATE (

    estado,
    resumen_aplicacion,
    mensaje_error,
    fecha_inicio,
    fecha_finalizacion,
    fecha_actualizacion

)
ON TABLE plataforma.bi_denuncias_importaciones
TO importador_denuncias;


-- PROTEGER SECUENCIA

REVOKE ALL PRIVILEGES
ON SEQUENCE plataforma.bi_denuncias_importaciones_id_seq
FROM PUBLIC, app_bi, importador_denuncias;


GRANT USAGE
ON SEQUENCE plataforma.bi_denuncias_importaciones_id_seq
TO app_bi;


COMMIT;