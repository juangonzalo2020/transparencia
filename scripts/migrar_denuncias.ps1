$ErrorActionPreference = "Stop"

# ==========================================
# CONFIGURACION GENERAL
# ==========================================

$Proyecto = Split-Path -Parent $PSScriptRoot

$Python = Join-Path $Proyecto "venv\Scripts\python.exe"

$PostgreSQL = "C:\Program Files\PostgreSQL\19\bin"

$PgDump = Join-Path $PostgreSQL "pg_dump.exe"

$PgRestore = Join-Path $PostgreSQL "pg_restore.exe"

$Psql = Join-Path $PostgreSQL "psql.exe"

$DirectorioRespaldos = Join-Path $Proyecto "respaldos"

$Fecha = Get-Date -Format "yyyyMMdd_HHmmss"

$Respaldo = Join-Path $DirectorioRespaldos "dashboard_db_pre_denuncias_$Fecha.backup"

# ==========================================
# CONSERVAR VARIABLES ORIGINALES
# ==========================================

$UsuarioAnterior = $env:DB_USER

$PasswordAnterior = $env:DB_PASSWORD

$PgPasswordAnterior = $env:PGPASSWORD

# ==========================================
# SOLICITAR CREDENCIALES
# ==========================================

$Credencial = Get-Credential -UserName "postgres" -Message "Credenciales administrativas de PostgreSQL"

if ($null -eq $Credencial) {

    throw "Migracion cancelada."

}

try {

    Set-Location -LiteralPath $Proyecto

    $env:DB_USER = $Credencial.UserName

    $env:DB_PASSWORD = $Credencial.GetNetworkCredential().Password

    $env:PGPASSWORD = $env:DB_PASSWORD

    # ======================================
    # VERIFICAR CONEXION ADMINISTRATIVA
    # ======================================

    Write-Host "`n1. Verificando conexion administrativa..." -ForegroundColor Cyan

    & $Python manage.py shell -c "from django.db import connection; c=connection.cursor(); c.execute('SELECT current_user,current_database(),current_schema()'); r=c.fetchone(); print(r); assert r==('postgres','dashboard_db','plataforma'), 'Conexion incorrecta'"

    if ($LASTEXITCODE -ne 0) {

        throw "Conexion administrativa incorrecta."

    }

    # ======================================
    # REVISAR EL PLAN
    # ======================================

    Write-Host "`n2. Revisando plan de migracion..." -ForegroundColor Cyan

    & $Python manage.py migrate denuncias_bi --plan

    if ($LASTEXITCODE -ne 0) {

        throw "No se pudo obtener el plan."

    }

    $Confirmacion = Read-Host "Escriba SI para respaldar y aplicar la migracion"

    if ($Confirmacion -cne "SI") {

        throw "Migracion cancelada."

    }

    # ======================================
    # CREAR RESPALDO
    # ======================================

    Write-Host "`n3. Generando respaldo..." -ForegroundColor Cyan

    New-Item -ItemType Directory -Path $DirectorioRespaldos -Force | Out-Null

    & $PgDump -h 127.0.0.1 -p 5432 -U postgres -w -F c -f $Respaldo dashboard_db

    if ($LASTEXITCODE -ne 0) {

        throw "No se pudo generar el respaldo."

    }

    if ((Get-Item -LiteralPath $Respaldo).Length -le 0) {

        throw "El respaldo esta vacio."

    }

    # ======================================
    # VERIFICAR RESPALDO
    # ======================================

    Write-Host "`n4. Verificando respaldo..." -ForegroundColor Cyan

    & $PgRestore -l $Respaldo | Out-Null

    if ($LASTEXITCODE -ne 0) {

        throw "El respaldo no pudo verificarse."

    }

    Write-Host "Respaldo generado correctamente." -ForegroundColor Green

    # ======================================
    # APLICAR MIGRACION
    # ======================================

    Write-Host "`n5. Aplicando migracion de denuncias..." -ForegroundColor Cyan

    & $Python manage.py migrate denuncias_bi 0001

    if ($LASTEXITCODE -ne 0) {

        throw "La migracion no pudo completarse."

    }

    # ======================================
    # PROTEGER NUEVA TABLA
    # ======================================

    Write-Host "`n6. Configurando permisos de PostgreSQL..." -ForegroundColor Cyan

    $SQL = "BEGIN; REVOKE ALL PRIVILEGES ON TABLE plataforma.bi_denuncias_registros FROM PUBLIC, app_bi; GRANT SELECT ON TABLE plataforma.bi_denuncias_registros TO app_bi; REVOKE ALL PRIVILEGES ON SEQUENCE plataforma.bi_denuncias_registros_id_seq FROM PUBLIC, app_bi; COMMIT;"

    & $Psql -X -h 127.0.0.1 -p 5432 -U postgres -w -d dashboard_db -v ON_ERROR_STOP=1 -c $SQL

    if ($LASTEXITCODE -ne 0) {

        throw "No se pudieron configurar los permisos."

    }

    Write-Host "`nMigracion completada correctamente." -ForegroundColor Green

    Get-Item -LiteralPath $Respaldo |
        Select-Object Name, Length

}
finally {

    $env:DB_USER = $UsuarioAnterior

    $env:DB_PASSWORD = $PasswordAnterior

    $env:PGPASSWORD = $PgPasswordAnterior

    Remove-Variable Credencial -ErrorAction SilentlyContinue

    Remove-Variable PasswordAnterior -ErrorAction SilentlyContinue

    Remove-Variable PgPasswordAnterior -ErrorAction SilentlyContinue

    Write-Host "`nVariables de entorno originales restauradas." -ForegroundColor Green

}