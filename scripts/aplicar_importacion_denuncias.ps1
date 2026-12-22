param(

    [Parameter(Mandatory=$true)]
    [Guid]$Codigo,

    [Parameter(Mandatory=$true)]
    [string]$Respaldo

)

$ErrorActionPreference = "Stop"

# ==========================================
# CONFIGURACION GENERAL
# ==========================================

$Proyecto = Split-Path -Parent $PSScriptRoot

$Python = Join-Path $Proyecto "venv\Scripts\python.exe"

$Manage = Join-Path $Proyecto "manage.py"

$PgRestore = "C:\Program Files\PostgreSQL\19\bin\pg_restore.exe"

$UsuarioAnterior = $env:DB_USER

$PasswordAnterior = $env:DB_PASSWORD


# ==========================================
# VERIFICAR RESPALDO
# ==========================================

Write-Host ""
Write-Host "1. Verificando respaldo PostgreSQL..." -ForegroundColor Cyan

if (-not (Test-Path -LiteralPath $Respaldo -PathType Leaf)) {

    throw "No se encontro el archivo de respaldo."

}

$Respaldo = (Resolve-Path -LiteralPath $Respaldo).Path

if ((Get-Item -LiteralPath $Respaldo).Length -le 0) {

    throw "El archivo de respaldo esta vacio."

}

& $PgRestore -l $Respaldo | Out-Null

if ($LASTEXITCODE -ne 0) {

    throw "No fue posible leer el catalogo del respaldo."

}

Write-Host "Respaldo verificado." -ForegroundColor Green


# ==========================================
# SOLICITAR CREDENCIALES
# ==========================================

$Credencial = Get-Credential `
    -UserName "importador_denuncias" `
    -Message "Credenciales PostgreSQL del importador"

if ($null -eq $Credencial) {

    throw "Proceso cancelado."

}

if ($Credencial.UserName -cne "importador_denuncias") {

    throw "Usuario PostgreSQL incorrecto."

}


# ==========================================
# PROCESAMIENTO
# ==========================================

try {

    Set-Location -LiteralPath $Proyecto

    $env:DB_USER = $Credencial.UserName

    $env:DB_PASSWORD = $Credencial.GetNetworkCredential().Password


    # ======================================
    # VERIFICAR CONEXION
    # ======================================

    Write-Host ""
    Write-Host "2. Verificando conexion del importador..." -ForegroundColor Cyan

    & $Python $Manage procesar_importaciones_denuncias --codigo $Codigo

    if ($LASTEXITCODE -ne 0) {

        throw "Conexion PostgreSQL no autorizada."

    }


    # ======================================
    # VERIFICAR CONDICIONES DE IMPORTACION
    # ======================================

    Write-Host ""
    Write-Host "3. Verificando resultados aprobados..." -ForegroundColor Cyan

    & $Python $Manage shell -c "import sys; from denuncias_bi.models import ImportacionDenuncia, RegistroDenuncia; i=ImportacionDenuncia.objects.filter(codigo='$Codigo').first(); pendientes=ImportacionDenuncia.objects.filter(estado='SOLICITADA').count(); total=RegistroDenuncia.objects.count(); esperado={'registros_validos':18567,'nuevos':2,'actualizados':21,'sin_cambios':18544,'eliminados':0}; correcto=i is not None and i.estado=='SOLICITADA' and i.resumen_validacion==esperado and pendientes==1 and total==18565; print('PENDIENTES:',pendientes); print('TOTAL ACTUAL:',total); print('RESUMEN:',i.resumen_validacion if i else None); sys.exit(0 if correcto else 1)"

    if ($LASTEXITCODE -ne 0) {

        throw "No se cumplen las condiciones de la actualizacion."

    }


    # ======================================
    # CONFIRMACION EXPRESA
    # ======================================

    Write-Host ""
    Write-Host "=============================================" -ForegroundColor Yellow
    Write-Host "ACTUALIZACION REAL DE DENUNCIAS" -ForegroundColor Yellow
    Write-Host "=============================================" -ForegroundColor Yellow

    Write-Host "Registros nuevos: 2"
    Write-Host "Registros actualizados: 21"
    Write-Host "Registros sin cambios: 18544"
    Write-Host "Registros eliminados: 0"
    Write-Host "Total esperado: 18567"

    $Confirmacion = Read-Host "Escriba APLICAR para actualizar PostgreSQL"

    if ($Confirmacion -cne "APLICAR") {

        throw "Actualizacion cancelada."

    }


    # ======================================
    # EJECUTAR IMPORTACION
    # ======================================

    Write-Host ""
    Write-Host "4. Ejecutando actualizacion..." -ForegroundColor Cyan

    & $Python $Manage procesar_importaciones_denuncias --ejecutar --codigo $Codigo

    if ($LASTEXITCODE -ne 0) {

        throw "La actualizacion no pudo completarse."

    }


    # ======================================
    # VERIFICAR RESULTADOS
    # ======================================

    Write-Host ""
    Write-Host "5. Verificando estado final..." -ForegroundColor Cyan

    & $Python $Manage shell -c "import sys; from denuncias_bi.models import ImportacionDenuncia, RegistroDenuncia; i=ImportacionDenuncia.objects.get(codigo='$Codigo'); total=RegistroDenuncia.objects.count(); r=i.resumen_aplicacion; print('ESTADO:',i.estado); print('RESULTADO:',r); print('TOTAL:',total); correcto=i.estado=='APLICADA' and total==18567 and r.get('nuevos')==2 and r.get('actualizados')==21 and r.get('sin_cambios')==18544 and r.get('eliminados')==0; sys.exit(0 if correcto else 1)"

    if ($LASTEXITCODE -ne 0) {

        throw "El resultado final requiere revision."

    }

    Write-Host ""
    Write-Host "ACTUALIZACION COMPLETADA CORRECTAMENTE" -ForegroundColor Green

}
finally {

    $env:DB_USER = $UsuarioAnterior

    $env:DB_PASSWORD = $PasswordAnterior

    Remove-Variable Credencial -ErrorAction SilentlyContinue

    Remove-Variable PasswordAnterior -ErrorAction SilentlyContinue

    Write-Host ""
    Write-Host "Credenciales originales restauradas." -ForegroundColor Green

}