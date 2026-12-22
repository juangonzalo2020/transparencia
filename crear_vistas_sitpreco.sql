BEGIN;

-- ===============================================
-- VISTA GENERAL DE FUNCIONARIOS
-- ===============================================

CREATE OR REPLACE VIEW sitpreco.v_funcionarios AS

WITH roles_usuario AS (

    SELECT
        ur.id_usuario,

        STRING_AGG(
            DISTINCT r.nombre,
            ', ' ORDER BY r.nombre
        ) AS roles,

        BOOL_OR(
            UPPER(TRIM(r.nombre)) = 'PERSONAL'
        ) AS es_personal,

        BOOL_OR(
            UPPER(TRIM(r.nombre)) = 'OPERADOR UT'
        ) AS es_operador_ut

    FROM sitpreco.usuario_roles ur

    INNER JOIN sitpreco.roles r
        ON r.id = ur.id_rol

    GROUP BY ur.id_usuario

)

SELECT

    u.id AS id_funcionario,

    u.id_entidad,

    e.codigo AS codigo_entidad,
    e.nombre AS nombre_entidad,
    e.sigla,
    e.tipo_entidad,

    u.nombres,
    u.primer_apellido,
    u.segundo_apellido,

    CONCAT_WS(
        ' ',
        u.nombres,
        u.primer_apellido,
        u.segundo_apellido
    ) AS nombre_completo,

    u.cargo,
    u.estado,
    u.es_usuario_financiero,

    ru.roles,
    ru.es_personal,
    ru.es_operador_ut,

    u.fecha_registro

FROM sitpreco.usuarios u

INNER JOIN roles_usuario ru
    ON ru.id_usuario = u.id

LEFT JOIN sitpreco.entidades e
    ON e.id = u.id_entidad

WHERE
    ru.es_personal = TRUE
    OR ru.es_operador_ut = TRUE;


-- ===============================================
-- VISTA DE FUNCIONARIOS POR ENTIDAD
-- ===============================================

CREATE OR REPLACE VIEW
    sitpreco.v_funcionarios_entidad AS

SELECT

    id_entidad,
    codigo_entidad,
    nombre_entidad,
    sigla,
    tipo_entidad,

    COUNT(*) AS total_funcionarios,

    COUNT(*) FILTER (
        WHERE estado = 'ACTIVO'
    ) AS activos,

    COUNT(*) FILTER (
        WHERE estado = 'INACTIVO'
    ) AS inactivos,

    COUNT(*) FILTER (
        WHERE estado IS NULL
        OR estado NOT IN ('ACTIVO', 'INACTIVO')
    ) AS otros_estados,

    COUNT(*) FILTER (
        WHERE es_usuario_financiero = TRUE
    ) AS financieros,

    COUNT(*) FILTER (
        WHERE es_usuario_financiero = FALSE
    ) AS no_financieros,

    ROUND(

        COUNT(*) FILTER (
            WHERE estado = 'ACTIVO'
        ) * 100.0 / NULLIF(COUNT(*), 0),

        2

    ) AS porcentaje_activos

FROM sitpreco.v_funcionarios

GROUP BY
    id_entidad,
    codigo_entidad,
    nombre_entidad,
    sigla,
    tipo_entidad;


-- ===============================================
-- VISTA DE DATOS COMPLETOS DEL FUNCIONARIO
-- ===============================================

CREATE OR REPLACE VIEW
    sitpreco.v_funcionario_detalle AS

SELECT

    f.*,

    u.tipo_documento,
    u.numero_documento,
    u.fecha_nacimiento,

    u.correo_electronico,
    u.celular,
    u.telefono,

    u.usuario,
    u.id_cargo,
    u.id_usuario_admin,
    u.foto,
    u.grupos,

    e.direccion AS direccion_entidad,

    e.correo_electronico AS correo_entidad,

    e.telefono AS telefono_entidad,

    e.pagina_web AS pagina_web_entidad,

    u.fecha_importacion

FROM sitpreco.v_funcionarios f

INNER JOIN sitpreco.usuarios u
    ON u.id = f.id_funcionario

LEFT JOIN sitpreco.entidades e
    ON e.id = f.id_entidad;

COMMIT;