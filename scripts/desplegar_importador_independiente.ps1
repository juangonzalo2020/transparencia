$ErrorActionPreference = "Stop"

$Proyecto = Split-Path -Parent $PSScriptRoot

$Raiz = "C:\ProgramData\PlataformaBI_Importador"

$Aplicacion = Join-Path $Raiz "aplicacion"

$Archivos = @(

    "usuarios\__init__.py",

    "usuarios\apps.py",

    "usuarios\models.py",

    "denuncias_bi\__init__.py",

    "denuncias_bi\apps.py",

    "denuncias_bi\models.py",

    "denuncias_bi\carga_archivos.py",

    "denuncias_bi\motor_importaciones.py",

    "denuncias_bi\management\__init__.py",

    "denuncias_bi\management\commands\__init__.py",

    "denuncias_bi\management\commands\importar_denuncias.py",

    "denuncias_bi\management\commands\procesar_importaciones_denuncias.py"

)

Write-Host ""
Write-Host "DESPLIEGUE DEL IMPORTADOR INDEPENDIENTE" -ForegroundColor Cyan

foreach ($Archivo in $Archivos) {

    $Origen = Join-Path $Proyecto $Archivo

    $Destino = Join-Path $Aplicacion $Archivo

    $Directorio = Split-Path -Parent $Destino

    if (-not (Test-Path -LiteralPath $Origen -PathType Leaf)) {

        throw "Archivo no encontrado: $Origen"

    }

    New-Item `
        -ItemType Directory `
        -Path $Directorio `
        -Force | Out-Null

    Copy-Item `
        -LiteralPath $Origen `
        -Destination $Destino `
        -Force

    Write-Host "Copiado: $Archivo" -ForegroundColor Green

}

Write-Host ""
Write-Host "DESPLIEGUE COMPLETADO" -ForegroundColor Green