$ErrorActionPreference = "Stop"

$UsuarioAnterior = $env:DB_USER
$PasswordAnterior = $env:DB_PASSWORD
$PGPasswordAnterior = $env:PGPASSWORD

$PgDump = "C:\Program Files\PostgreSQL\19\bin\pg_dump.exe"
$PgRestore = "C:\Program Files\PostgreSQL\19\bin\pg_restore.exe"
$Psql = "C:\Program Files\PostgreSQL\19\bin\psql.exe"

$Fecha = Get-Date -Format "yyyyMMdd_HHmmss"

$CarpetaRespaldo = Join-Path (Get-Location) "respaldos"

$ArchivoRespaldo = Join-Path $CarpetaRespaldo "dashboard_db_pre_destinatarios_$Fecha.backup"

$Credencial = Get-Credential -UserName "postgres" -Message "Credenciales administrativas de PostgreSQL"

try {

    $env:DB_USER = $Credencial.UserName
    $env:DB_PASSWORD = $Credencial.GetNetworkCredential().Password
    $env:PGPASSWORD = $env:DB_PASSWORD

    Write-Host "`n1. Verificando conexion administrativa..." -ForegroundColor Cyan

    python manage.py shell -c "from django.db import connection; c=connection.cursor(); c.execute('SELECT current_user, current_database(), current_schema()'); r=c.fetchone(); print(r); assert r == ('postgres', 'dashboard_db', 'plataforma'), 'Conexion administrativa incorrecta'"

    if ($LASTEXITCODE -ne 0) {
        throw "Conexion administrativa incorrecta."
    }

    Write-Host "`n2. Revisando migraciones pendientes..." -ForegroundColor Cyan

    python manage.py migrate --plan

    if ($LASTEXITCODE -ne 0) {
        throw "No se pudo obtener el plan."
    }

    $Confirmacion = Read-Host "Escriba SI para respaldar y aplicar las migraciones indicadas"

    if ($Confirmacion -cne "SI") {
        throw "Operacion cancelada."
    }

    Write-Host "`n3. Generando respaldo de PostgreSQL..." -ForegroundColor Cyan

    New-Item -ItemType Directory -Path $CarpetaRespaldo -Force | Out-Null

    & $PgDump -h 127.0.0.1 -p 5432 -U postgres -w -F c -f $ArchivoRespaldo dashboard_db

    if ($LASTEXITCODE -ne 0) {
        throw "No se pudo generar el respaldo."
    }

    if (!(Test-Path $ArchivoRespaldo)) {
        throw "El archivo de respaldo no existe."
    }

    & $PgRestore --list $ArchivoRespaldo | Out-Null

    if ($LASTEXITCODE -ne 0) {
        throw "No se pudo leer el respaldo generado."
    }

    Get-Item $ArchivoRespaldo | Select-Object Name, Length

    Write-Host "`nRespaldo generado correctamente." -ForegroundColor Green

    Write-Host "`n4. Aplicando migracion de auditoria..." -ForegroundColor Cyan

    python manage.py migrate auditoria 0005

    if ($LASTEXITCODE -ne 0) {
        throw "Error en la migracion de auditoria."
    }

    Write-Host "`n5. Aplicando migracion de monitoreo..." -ForegroundColor Cyan

    python manage.py migrate monitoreo 0002

    if ($LASTEXITCODE -ne 0) {
        throw "Error en la migracion de monitoreo."
    }

    Write-Host "`n6. Protegiendo tabla de destinatarios..." -ForegroundColor Cyan

    $SQL = @'
BEGIN;

ALTER TABLE plataforma.monitoreo_destinatarios
OWNER TO propietario_monitoreo;

REVOKE ALL PRIVILEGES
ON TABLE plataforma.monitoreo_destinatarios
FROM PUBLIC, app_bi;

GRANT SELECT, INSERT, UPDATE
ON TABLE plataforma.monitoreo_destinatarios
TO app_bi;

DO $bloque$
DECLARE
    secuencia regclass;
BEGIN
    secuencia := pg_get_serial_sequence(
        'plataforma.monitoreo_destinatarios',
        'id'
    )::regclass;

    IF secuencia IS NULL THEN
        RAISE EXCEPTION 'Secuencia no encontrada';
    END IF;

    EXECUTE format(
        'REVOKE ALL PRIVILEGES ON SEQUENCE %s FROM PUBLIC, app_bi',
        secuencia
    );

    EXECUTE format(
        'GRANT USAGE ON SEQUENCE %s TO app_bi',
        secuencia
    );
END
$bloque$;

COMMIT;
'@

    & $Psql -h 127.0.0.1 -p 5432 -U postgres -w -d dashboard_db -v ON_ERROR_STOP=1 -c $SQL

    if ($LASTEXITCODE -ne 0) {
        throw "No se pudo proteger la tabla."
    }

    Write-Host "`n7. Verificando permisos efectivos..." -ForegroundColor Cyan

    $SQLVerificacion = @'
SELECT
    has_table_privilege(
        'app_bi',
        'plataforma.monitoreo_destinatarios',
        'SELECT'
    ) AS lectura,

    has_table_privilege(
        'app_bi',
        'plataforma.monitoreo_destinatarios',
        'INSERT'
    ) AS insercion,

    has_table_privilege(
        'app_bi',
        'plataforma.monitoreo_destinatarios',
        'UPDATE'
    ) AS modificacion,

    has_table_privilege(
        'app_bi',
        'plataforma.monitoreo_destinatarios',
        'DELETE'
    ) AS eliminacion,

    has_table_privilege(
        'app_bi',
        'plataforma.monitoreo_destinatarios',
        'TRUNCATE'
    ) AS truncado;
'@

    & $Psql -h 127.0.0.1 -p 5432 -U postgres -w -d dashboard_db -v ON_ERROR_STOP=1 -c $SQLVerificacion

    if ($LASTEXITCODE -ne 0) {
        throw "No se pudieron consultar los permisos."
    }

    Write-Host "`nMigraciones y configuracion de permisos completadas." -ForegroundColor Green

}
finally {

    $env:DB_USER = $UsuarioAnterior
    $env:DB_PASSWORD = $PasswordAnterior
    $env:PGPASSWORD = $PGPasswordAnterior

    Remove-Variable Credencial -ErrorAction SilentlyContinue
    Remove-Variable PasswordAnterior -ErrorAction SilentlyContinue
    Remove-Variable PGPasswordAnterior -ErrorAction SilentlyContinue

    Write-Host "`nVariables de entorno originales restauradas." -ForegroundColor Green

}