
BEGIN;

-- Limitar la espera por bloqueos
SET LOCAL lock_timeout = '10s';

-- Crear un rol exclusivo para la propiedad de auditoria
CREATE ROLE propietario_auditoria
    NOLOGIN
    NOSUPERUSER
    NOCREATEDB
    NOCREATEROLE
    NOINHERIT
    NOREPLICATION
    NOBYPASSRLS;

-- Proteger el esquema contra su eliminacion
ALTER SCHEMA plataforma OWNER TO postgres;

-- Mantener el acceso operativo de Django
GRANT USAGE, CREATE ON SCHEMA plataforma TO app_bi;

-- Permitir que el nuevo propietario posea objetos
-- dentro del esquema
GRANT USAGE, CREATE ON SCHEMA plataforma
TO propietario_auditoria;

-- Transferir la propiedad de la tabla
ALTER TABLE plataforma.auditoria_eventos
OWNER TO propietario_auditoria;

-- Retirar los privilegios anteriores
REVOKE ALL PRIVILEGES
ON TABLE plataforma.auditoria_eventos
FROM PUBLIC, app_bi;

-- Permitir exclusivamente consulta e insercion
GRANT SELECT, INSERT
ON TABLE plataforma.auditoria_eventos
TO app_bi;

-- Proteger la secuencia asociada
REVOKE ALL PRIVILEGES
ON SEQUENCE plataforma.auditoria_eventos_id_seq
FROM PUBLIC, app_bi;

-- Permitir la generacion de identificadores
GRANT USAGE
ON SEQUENCE plataforma.auditoria_eventos_id_seq
TO app_bi;

COMMIT;
