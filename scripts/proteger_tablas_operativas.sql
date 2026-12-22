
BEGIN;

SET LOCAL lock_timeout = '10s';

-- Crear propietario independiente de tablas operativas
CREATE ROLE propietario_plataforma
    NOLOGIN
    NOSUPERUSER
    NOCREATEDB
    NOCREATEROLE
    NOINHERIT
    NOREPLICATION
    NOBYPASSRLS;

-- Permisos sobre el esquema
GRANT USAGE, CREATE ON SCHEMA plataforma
TO propietario_plataforma;

-- Transferir exclusivamente las tablas operativas
DO $$
DECLARE
    tabla RECORD;
BEGIN
    FOR tabla IN
        SELECT tablename
        FROM pg_tables
        WHERE schemaname = 'plataforma'
          AND tableowner = 'app_bi'
          AND tablename <> 'auditoria_eventos'
    LOOP

        EXECUTE format(
            'ALTER TABLE plataforma.%I OWNER TO propietario_plataforma',
            tabla.tablename
        );

        EXECUTE format(
            'REVOKE ALL PRIVILEGES ON TABLE plataforma.%I FROM PUBLIC, app_bi',
            tabla.tablename
        );

        EXECUTE format(
            'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE plataforma.%I TO app_bi',
            tabla.tablename
        );

        RAISE NOTICE 'Tabla protegida: %', tabla.tablename;

    END LOOP;
END $$;

-- Configurar las secuencias operativas
DO $$
DECLARE
    secuencia RECORD;
BEGIN
    FOR secuencia IN
        SELECT c.relname
        FROM pg_class c
        JOIN pg_namespace n
            ON n.oid = c.relnamespace
        WHERE n.nspname = 'plataforma'
          AND c.relkind = 'S'
          AND c.relowner = 'propietario_plataforma'::regrole
    LOOP

        EXECUTE format(
            'REVOKE ALL PRIVILEGES ON SEQUENCE plataforma.%I FROM PUBLIC, app_bi',
            secuencia.relname
        );

        EXECUTE format(
            'GRANT USAGE ON SEQUENCE plataforma.%I TO app_bi',
            secuencia.relname
        );

        RAISE NOTICE 'Secuencia protegida: %', secuencia.relname;

    END LOOP;
END $$;

-- Impedir la creacion de objetos por la cuenta operativa
REVOKE CREATE ON SCHEMA plataforma FROM PUBLIC, app_bi;

GRANT USAGE ON SCHEMA plataforma TO app_bi;

COMMIT;
