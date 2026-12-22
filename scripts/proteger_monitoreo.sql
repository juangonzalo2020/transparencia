<CodeBlock language="sql">
\set ON_ERROR_STOP on


BEGIN;

-- ==========================================
-- CREAR PROPIETARIO INDEPENDIENTE
-- ==========================================

DO $$
BEGIN

IF NOT EXISTS (
SELECT 1
FROM pg_roles
WHERE rolname = 'propietario_monitoreo'
) THEN

CREATE ROLE propietario_monitoreo
NOLOGIN
NOSUPERUSER
NOCREATEDB
NOCREATEROLE
NOINHERIT
NOREPLICATION
NOBYPASSRLS;

END IF;

END
$$;

-- ==========================================
-- PERMISOS SOBRE EL ESQUEMA
-- ==========================================

GRANT USAGE, CREATE
ON SCHEMA plataforma
TO propietario_monitoreo;

-- ==========================================
-- TRANSFERIR PROPIEDAD DE LAS TABLAS
-- ==========================================

ALTER TABLE plataforma.monitoreo_reglas
OWNER TO propietario_monitoreo;

ALTER TABLE plataforma.monitoreo_alertas
OWNER TO propietario_monitoreo;

ALTER TABLE plataforma.monitoreo_alerta_eventos
OWNER TO propietario_monitoreo;

ALTER TABLE plataforma.monitoreo_actuaciones
OWNER TO propietario_monitoreo;

ALTER TABLE plataforma.monitoreo_notificaciones
OWNER TO propietario_monitoreo;

ALTER TABLE plataforma.monitoreo_control
OWNER TO propietario_monitoreo;

-- ==========================================
-- RETIRAR PRIVILEGIOS GENERALES
-- ==========================================

REVOKE ALL PRIVILEGES ON TABLE
plataforma.monitoreo_reglas,
plataforma.monitoreo_alertas,
plataforma.monitoreo_alerta_eventos,
plataforma.monitoreo_actuaciones,
plataforma.monitoreo_notificaciones,
plataforma.monitoreo_control
FROM PUBLIC, app_bi;

-- ==========================================
-- TABLAS OPERATIVAS
-- ==========================================

GRANT SELECT, INSERT, UPDATE ON TABLE
plataforma.monitoreo_reglas,
plataforma.monitoreo_alertas,
plataforma.monitoreo_notificaciones,
plataforma.monitoreo_control
TO app_bi;

-- ==========================================
-- HISTORIAL Y EVIDENCIAS INMUTABLES
-- ==========================================

GRANT SELECT, INSERT ON TABLE
plataforma.monitoreo_alerta_eventos,
plataforma.monitoreo_actuaciones
TO app_bi;

-- ==========================================
-- PROTEGER SECUENCIAS
-- ==========================================

DO $$
DECLARE

tabla text;
secuencia regclass;

BEGIN

FOREACH tabla IN ARRAY ARRAY[
'monitoreo_reglas',
'monitoreo_alertas',
'monitoreo_alerta_eventos',
'monitoreo_actuaciones',
'monitoreo_notificaciones',
'monitoreo_control'
]

LOOP

secuencia := pg_get_serial_sequence(
format('plataforma.%I', tabla),
'id'
)::regclass;

IF secuencia IS NULL THEN

RAISE EXCEPTION
'No se encontro secuencia para %', tabla;

END IF;

EXECUTE format(
'ALTER SEQUENCE %s OWNER TO propietario_monitoreo',
secuencia
);

EXECUTE format(
'REVOKE ALL PRIVILEGES ON SEQUENCE %s FROM PUBLIC, app_bi',
secuencia
);

EXECUTE format(
'GRANT USAGE ON SEQUENCE %s TO app_bi',
secuencia
);

END LOOP;

END
$$;

-- ==========================================
-- PRESERVAR RESTRICCIONES DDL
-- ==========================================

REVOKE CREATE ON SCHEMA plataforma
FROM app_bi, PUBLIC;

-- ==========================================
-- VALIDAR PRIVILEGIOS CRITICOS
-- ==========================================

DO $$
BEGIN

IF has_schema_privilege(
'app_bi', 'plataforma', 'CREATE'
) THEN

RAISE EXCEPTION
'app_bi conserva permisos de creacion';

END IF;

IF has_table_privilege(
'app_bi',
'plataforma.auditoria_eventos',
'UPDATE'
) OR has_table_privilege(
'app_bi',
'plataforma.auditoria_eventos',
'DELETE'
) OR has_table_privilege(
'app_bi',
'plataforma.auditoria_eventos',
'TRUNCATE'
) THEN

RAISE EXCEPTION
'Se detectaron privilegios indebidos sobre auditoria';

END IF;

END
$$;

COMMIT;

-- ==========================================
-- MOSTRAR RESULTADOS
-- ==========================================

SELECT

tablename AS tabla,

tableowner AS propietario,

has_table_privilege(
'app_bi',
format('%I.%I', schemaname, tablename),
'SELECT'
) AS lectura,

has_table_privilege(
'app_bi',
format('%I.%I', schemaname, tablename),
'INSERT'
) AS insercion,

has_table_privilege(
'app_bi',
format('%I.%I', schemaname, tablename),
'UPDATE'
) AS modificacion,

has_table_privilege(
'app_bi',
format('%I.%I', schemaname, tablename),
'DELETE'
) AS eliminacion,

has_table_privilege(
'app_bi',
format('%I.%I', schemaname, tablename),
'TRUNCATE'
) AS truncado

FROM pg_tables

WHERE schemaname = 'plataforma'

AND tablename IN (
'monitoreo_reglas',
'monitoreo_alertas',
'monitoreo_alerta_eventos',
'monitoreo_actuaciones',
'monitoreo_notificaciones',
'monitoreo_control'
)

ORDER BY tablename;
</CodeBlock>