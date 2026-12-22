BEGIN;




-- ==========================================
-- TABLA DE ENTIDADES
-- ==========================================

CREATE TABLE IF NOT EXISTS sitpreco.entidades (

    id UUID PRIMARY KEY,
    codigo VARCHAR(50),
    nombre TEXT NOT NULL,
    sigla TEXT,
    descripcion TEXT,
    tipo_entidad VARCHAR(100),
    direccion TEXT,
    correo_electronico TEXT,
    telefono VARCHAR(100),
    pagina_web TEXT,
    estado VARCHAR(50),
    id_departamento UUID,
    id_entidad_padre UUID,
    nivel INTEGER,
    datos_adicionales JSONB

);


-- ==========================================
-- TABLA DE USUARIOS
-- ==========================================

CREATE TABLE IF NOT EXISTS sitpreco.usuarios (

    id UUID PRIMARY KEY,

    id_entidad UUID REFERENCES sitpreco.entidades(id),

    id_cargo UUID,
    id_usuario_admin UUID,

    nombres TEXT,
    primer_apellido TEXT,
    segundo_apellido TEXT,

    tipo_documento VARCHAR(50),
    numero_documento VARCHAR(100),

    fecha_nacimiento DATE,

    cargo TEXT,

    correo_electronico TEXT,
    celular VARCHAR(100),
    telefono VARCHAR(100),

    usuario VARCHAR(200),
    estado VARCHAR(50),

    es_usuario_financiero BOOLEAN NOT NULL,

    foto JSONB,
    grupos JSONB,

    fecha_registro TIMESTAMP,

    fecha_importacion TIMESTAMPTZ
        DEFAULT CURRENT_TIMESTAMP

);


-- ==========================================
-- TABLA DE ROLES
-- ==========================================

CREATE TABLE IF NOT EXISTS sitpreco.roles (

    id UUID PRIMARY KEY,
    id_entidad UUID,
    nombre TEXT NOT NULL,
    descripcion TEXT,
    estado VARCHAR(50),
    ciudadano BOOLEAN,
    datos_adicionales JSONB

);


-- ==========================================
-- RELACION ENTRE USUARIOS Y ROLES
-- ==========================================

CREATE TABLE IF NOT EXISTS sitpreco.usuario_roles (

    id_usuario UUID NOT NULL
        REFERENCES sitpreco.usuarios(id)
        ON DELETE CASCADE,

    id_rol UUID NOT NULL
        REFERENCES sitpreco.roles(id)
        ON DELETE CASCADE,

    PRIMARY KEY (id_usuario, id_rol)

);


-- ==========================================
-- INDICES PARA OPTIMIZAR LAS CONSULTAS
-- ==========================================

CREATE INDEX IF NOT EXISTS idx_sitpreco_entidad_nombre
ON sitpreco.entidades(nombre);

CREATE INDEX IF NOT EXISTS idx_sitpreco_entidad_codigo
ON sitpreco.entidades(codigo);

CREATE INDEX IF NOT EXISTS idx_sitpreco_usuario_entidad
ON sitpreco.usuarios(id_entidad);

CREATE INDEX IF NOT EXISTS idx_sitpreco_usuario_documento
ON sitpreco.usuarios(numero_documento);

CREATE INDEX IF NOT EXISTS idx_sitpreco_usuario_estado
ON sitpreco.usuarios(estado);

CREATE INDEX IF NOT EXISTS idx_sitpreco_usuario_financiero
ON sitpreco.usuarios(es_usuario_financiero);

CREATE INDEX IF NOT EXISTS idx_sitpreco_usuario_apellidos
ON sitpreco.usuarios(primer_apellido, segundo_apellido, nombres);

CREATE INDEX IF NOT EXISTS idx_sitpreco_rol_nombre
ON sitpreco.roles(nombre);

CREATE INDEX IF NOT EXISTS idx_sitpreco_usuario_roles_rol
ON sitpreco.usuario_roles(id_rol);

COMMIT;