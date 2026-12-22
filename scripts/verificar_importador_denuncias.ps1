$ErrorActionPreference = "Stop"

# ==========================================
# CONFIGURACION GENERAL
# ==========================================

$Proyecto = Split-Path -Parent $PSScriptRoot

$Python = Join-Path $Proyecto "venv\Scripts\python.exe"

$Manage = Join-Path $Proyecto "manage.py"

$UsuarioAnterior = $env:DB_USER

$PasswordAnterior = $env:DB_PASSWORD


# ==========================================
# SOLICITAR CREDENCIALES
# ==========================================

$Credencial = Get-Credential `
    -UserName "importador_denuncias" `
    -Message "Ingrese la contraseña PostgreSQL del importador de denuncias"

if ($null -eq $Credencial) {

    throw "Verificacion cancelada."

}

if ($Credencial.UserName -cne "importador_denuncias") {

    throw "Usuario PostgreSQL incorrecto."

}


# ==========================================
# VERIFICAR IMPORTADOR
# ==========================================

try {

    Set-Location -LiteralPath $Proyecto

    $env:DB_USER = $Credencial.UserName

    $env:DB_PASSWORD = $Credencial.GetNetworkCredential().Password

    Write-Host ""

    Write-Host "VERIFICANDO IMPORTADOR DE DENUNCIAS" -ForegroundColor Cyan

    & $Python $Manage procesar_importaciones_denuncias

    if ($LASTEXITCODE -ne 0) {

        throw "No fue posible verificar el importador."

    }

    Write-Host ""

    Write-Host "VERIFICACION SATISFACTORIA" -ForegroundColor Green

}
finally {

    $env:DB_USER = $UsuarioAnterior

    $env:DB_PASSWORD = $PasswordAnterior

    Remove-Variable Credencial -ErrorAction SilentlyContinue

    Remove-Variable PasswordAnterior -ErrorAction SilentlyContinue

    Write-Host ""

    Write-Host "Variables de entorno originales restauradas." -ForegroundColor Green

}