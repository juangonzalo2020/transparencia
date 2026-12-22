$ErrorActionPreference = "Stop"

$Proyecto = Split-Path -Parent $PSScriptRoot

Set-Location -LiteralPath $Proyecto


# ==========================================
# CONFIGURACION
# ==========================================

$Python = Join-Path $Proyecto "venv\Scripts\python.exe"

$PgBin = "C:\Program Files\PostgreSQL\19\bin"

$PgDump = Join-Path $PgBin "pg_dump.exe"

$PgRestore = Join-Path $PgBin "pg_restore.exe"

$Psql = Join-Path $PgBin "psql.exe"

$ArchivoSQL = Join-Path $PSScriptRoot "proteger_importaciones_denuncias.sql"

$DirectorioRespaldos = Join-Path $Proyecto "respaldos"

$Fecha = Get-Date -Format "yyyyMMdd_HHmmss"

$Respaldo = Join-Path $DirectorioRespaldos "dashboard_db_pre_importaciones_denuncias_$Fecha.backup"


# ==========================================
# CONSERVAR VARIABLES ORIGINALES
# ==========================================

$UsuarioAnterior = $env:DB_USER

$PasswordAnterior = $env:DB_PASSWORD

$PgPasswordAnterior = $env:PGPASSWORD


# ==========================================
# CREDENCIALES ADMINISTRATIVAS
# ==========================================

$Credencial = Get-Credential -UserName "postgres" -Message "Credenciales de PostgreSQL"

if ($null -eq $Credencial) {

    throw "Operacion cancelada."

}


try {

    $env:DB_USER = $Credencial.UserName

    $env:DB_PASSWORD = $Credencial.GetNetworkCredential().Password

    $env:PGPASSWORD = $env:DB_PASSWORD


    # ======================================
    # VERIFICAR CONEXION
    # ======================================

    Write-Host "`n1. Verificando conexion administrativa..." -ForegroundColor Cyan

    & $Python manage.py shell -c "from django.db import connection; c=connection.cursor(); c.execute('SELECT current_user,current_database(),current_schema()'); r=c.fetchone(); print(r); assert r == ('postgres','dashboard_db','plataforma'), 'Conexion incorrecta'"

    if ($LASTEXITCODE -ne 0) {

        throw "Conexion administrativa incorrecta."

    }


    # ======================================
    # VERIFICAR ARCHIVO SQL
    # ======================================

    if (-not (Test-Path -LiteralPath $ArchivoSQL)) {

        throw "No se encontro el archivo SQL."

    }


    # ======================================
    # PLAN DE MIGRACION
    # ======================================

    Write-Host "`n2. Revisando plan de migracion..." -ForegroundColor Cyan

    & $Python manage.py migrate denuncias_bi 0002 --plan

    if ($LASTEXITCODE -ne 0) {

        throw "No se pudo revisar el plan."

    }

    $Confirmacion = Read-Host "Escriba SI para respaldar y aplicar la migracion"

    if ($Confirmacion -cne "SI") {

        throw "Migracion cancelada."

    }


    # ======================================
    # RESPALDO POSTGRESQL
    # ======================================

    Write-Host "`n3. Generando respaldo..." -ForegroundColor Cyan

    New-Item -ItemType Directory -Path $DirectorioRespaldos -Force | Out-Null

    & $PgDump -h 127.0.0.1 -p 5432 -U postgres -w -Fc -f $Respaldo dashboard_db

    if ($LASTEXITCODE -ne 0) {

        throw "No se pudo generar el respaldo."

    }

    if (-not (Test-Path -LiteralPath $Respaldo)) {

        throw "Archivo de respaldo no encontrado."

    }

    if ((Get-Item -LiteralPath $Respaldo).Length -eq 0) {

        throw "El respaldo esta vacio."

    }

    & $PgRestore -l $Respaldo | Out-Null

    if ($LASTEXITCODE -ne 0) {

        throw "El respaldo no pudo ser verificado."

    }

    Write-Host "Catalogo del respaldo verificado." -ForegroundColor Green


    # ======================================
    # APLICAR MIGRACION
    # ======================================

    Write-Host "`n4. Aplicando migracion..." -ForegroundColor Cyan

    & $Python manage.py migrate denuncias_bi 0002

    if ($LASTEXITCODE -ne 0) {

        throw "No se pudo aplicar la migracion."

    }


    # ======================================
    # PROTEGER NUEVA TABLA
    # ======================================

    Write-Host "`n5. Configurando permisos..." -ForegroundColor Cyan

    & $Psql -X -h 127.0.0.1 -p 5432 -U postgres -w -d dashboard_db -v ON_ERROR_STOP=1 -f $ArchivoSQL

    if ($LASTEXITCODE -ne 0) {

        throw "No se pudo proteger la tabla."

    }


    # ======================================
    # RESULTADO
    # ======================================

    Write-Host "`nMIGRACION COMPLETADA CORRECTAMENTE" -ForegroundColor Green

    Get-Item -LiteralPath $Respaldo |
        Select-Object Name,Length

}
finally {

    $env:DB_USER = $UsuarioAnterior

    $env:DB_PASSWORD = $PasswordAnterior

    $env:PGPASSWORD = $PgPasswordAnterior

    Remove-Variable Credencial -ErrorAction SilentlyContinue

    Remove-Variable PasswordAnterior -ErrorAction SilentlyContinue

    Remove-Variable PgPasswordAnterior -ErrorAction SilentlyContinue

    Write-Host "`nVariables originales restauradas." -ForegroundColor Green

}