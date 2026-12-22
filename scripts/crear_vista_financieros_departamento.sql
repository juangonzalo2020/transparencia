BEGIN;

CREATE OR REPLACE VIEW sitpreco.v_funcionarios_financieros_departamento AS

SELECT
    f.*,
    e.id_departamento,
    COALESCE(
        NULLIF(TRIM(e.nombre_departamento), ''),
        'SIN DEPARTAMENTO REGISTRADO'
    ) AS departamento,
    COALESCE(
        NULLIF(TRIM(e.nivel_organizacion), ''),
        'SIN CLASIFICACION'
    ) AS nivel_organizacion

FROM sitpreco.v_funcionarios_financieros f

LEFT JOIN sitpreco.catalogo_entidades_funcionarios e

    ON e.id = f.id_entidad
    AND e.vigente = TRUE
    AND e.tipo_entidad = 'ENTIDAD_FINANCIERA';

GRANT SELECT
ON sitpreco.v_funcionarios_financieros_departamento
TO app_bi;

COMMIT;