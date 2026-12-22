
$ErrorActionPreference = "Stop"

$UsuarioAnterior = $env:DB_USER
$PasswordAnterior = $env:DB_PASSWORD

$Credencial = Get-Credential -UserName "postgres" -Message "Credenciales administrativas de PostgreSQL"

try {

    $env:DB_USER = $Credencial.UserName

    $env:DB_PASSWORD = $Credencial.GetNetworkCredential().Password

    Write-Host "`nVerificando conexion administrativa..." -ForegroundColor Cyan

    python manage.py shell -c "from django.db import connection; c=connection.cursor(); c.execute('SELECT current_user, current_database(), current_schema()'); r=c.fetchone(); print(r); assert r == ('postgres', 'dashboard_db', 'plataforma'), 'Conexion administrativa incorrecta'"

    if ($LASTEXITCODE -ne 0) {
        throw "No se pudo verificar la conexion administrativa."
    }

    Write-Host "`nRevisando plan de migracion..." -ForegroundColor Cyan

    python manage.py migrate monitoreo --plan

    if ($LASTEXITCODE -ne 0) {
        throw "No se pudo obtener el plan de migracion."
    }

    $Confirmacion = Read-Host "Escriba SI para aplicar la migracion"

    if ($Confirmacion -cne "SI") {
        throw "Migracion cancelada."
    }

    Write-Host "`nAplicando migracion de monitoreo..." -ForegroundColor Cyan

    python manage.py migrate monitoreo

    if ($LASTEXITCODE -ne 0) {
        throw "La migracion no pudo completarse."
    }

    Write-Host "`nMigracion aplicada correctamente." -ForegroundColor Green

}
finally {

    $env:DB_USER = $UsuarioAnterior

    $env:DB_PASSWORD = $PasswordAnterior

    Remove-Variable Credencial -ErrorAction SilentlyContinue

    Remove-Variable PasswordAnterior -ErrorAction SilentlyContinue

    Write-Host "`nVariables de entorno originales restauradas." -ForegroundColor Green

}
