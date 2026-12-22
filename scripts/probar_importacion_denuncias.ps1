param(

    [Parameter(Mandatory=$true)]
    [Guid]$Codigo

)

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
# CREDENCIALES DEL IMPORTADOR
# ==========================================

$Credencial = Get-Credential `
    -UserName "importador_denuncias" `
    -Message "Credenciales PostgreSQL del importador"

if ($null -eq $Credencial) {

    throw "Proceso cancelado."

}

if ($Credencial.UserName -cne "importador_denuncias") {

    throw "Usuario incorrecto."

}


# ==========================================
# PROCESAMIENTO CONTROLADO
# ==========================================

try {

    Set-Location -LiteralPath $Proyecto

    $env:DB_USER = $Credencial.UserName

    $env:DB_PASSWORD = $Credencial.GetNetworkCredential().Password

    Write-Host ""

    Write-Host "1. Verificando conexion..." -ForegroundColor Cyan

    & $Python $Manage procesar_importaciones_denuncias --codigo $Codigo

    if ($LASTEXITCODE -ne 0) {

        throw "Conexion incorrecta."

    }

    Write-Host ""

    Write-Host "2. Verificando simulacion aprobada..." -ForegroundColor Cyan

    & $Python $Manage shell -c "import sys; from denuncias_bi.models import ImportacionDenuncia; i=ImportacionDenuncia.objects.get(codigo='$Codigo'); r=i.resumen_validacion; print('ESTADO:',i.estado); print('RESUMEN:',r); correcto=i.estado=='SOLICITADA' and r.get('registros_validos')==18565 and r.get('nuevos')==0 and r.get('actualizados')==0 and r.get('sin_cambios')==18565 and r.get('eliminados')==0; sys.exit(0 if correcto else 1)"

    if ($LASTEXITCODE -ne 0) {

        throw "La importacion no cumple las condiciones de la prueba."

    }

    Write-Host ""

    Write-Host "3. Condiciones de prueba verificadas." -ForegroundColor Green

    $Confirmacion = Read-Host "Escriba SI para ejecutar la importacion controlada"

    if ($Confirmacion -cne "SI") {

        throw "Importacion cancelada."

    }

    Write-Host ""

    Write-Host "4. Ejecutando motor de importaciones..." -ForegroundColor Cyan

    & $Python $Manage procesar_importaciones_denuncias --ejecutar --codigo $Codigo

    if ($LASTEXITCODE -ne 0) {

        throw "La importacion no pudo completarse."

    }

    Write-Host ""

    Write-Host "5. Verificando estado final..." -ForegroundColor Cyan

    & $Python $Manage shell -c "import sys; from denuncias_bi.models import ImportacionDenuncia; i=ImportacionDenuncia.objects.get(codigo='$Codigo'); print('ESTADO:',i.estado); print('RESULTADO:',i.resumen_aplicacion); sys.exit(0 if i.estado=='APLICADA' else 1)"

    if ($LASTEXITCODE -ne 0) {

        throw "El estado final de la importacion no es correcto."

    }

    Write-Host ""

    Write-Host "PRUEBA CONTROLADA COMPLETADA" -ForegroundColor Green

}
finally {

    $env:DB_USER = $UsuarioAnterior

    $env:DB_PASSWORD = $PasswordAnterior

    Remove-Variable Credencial -ErrorAction SilentlyContinue

    Remove-Variable PasswordAnterior -ErrorAction SilentlyContinue

    Write-Host ""

    Write-Host "Credenciales originales restauradas." -ForegroundColor Green

}