
$ErrorActionPreference = "Stop"

# ==========================================
# CONFIGURACION DEL ENTORNO DE PRUEBAS
# ==========================================

$Proyecto = Split-Path -Parent $PSScriptRoot

$ScriptOriginal = Join-Path `
    $Proyecto "scripts\mantenimiento_seguridad.ps1"

$DirectorioPruebas = Join-Path `
    $PSScriptRoot "rotacion_logs"

$DirectorioLogs = Join-Path `
    $DirectorioPruebas ([guid]::NewGuid().ToString())

$ArchivoLog = Join-Path `
    $DirectorioLogs "mantenimiento_seguridad.log"

$TamanoMaximo = 5MB

$DiasRetencion = 90

$script:PruebasSuperadas = 0


# ==========================================
# FUNCION DE VERIFICACION
# ==========================================

function Verificar {

    param(
        [string]$Descripcion,
        [bool]$Condicion
    )

    if (-not $Condicion) {

        throw "PRUEBA FALLIDA: $Descripcion"
    }

    $script:PruebasSuperadas++

    Write-Host "[OK] $Descripcion" `
        -ForegroundColor Green
}


# ==========================================
# ENCABEZADO
# ==========================================

Write-Host ""

Write-Host "========================================"

Write-Host "PLATAFORMA BI INSTITUCIONAL"

Write-Host "PRUEBA CONTROLADA DE ROTACION DE LOGS"

Write-Host "========================================"

Write-Host ""


# ==========================================
# VALIDAR SCRIPT ORIGINAL
# ==========================================

Verificar `
    "Script original localizado" `
    (Test-Path -LiteralPath $ScriptOriginal)


# ==========================================
# ANALIZAR SCRIPT ORIGINAL SIN EJECUTARLO
# ==========================================

$Tokens = $null

$Errores = $null

$AST = [System.Management.Automation.Language.Parser]::ParseFile(
    $ScriptOriginal,
    [ref]$Tokens,
    [ref]$Errores
)

Verificar `
    "Script original sin errores de sintaxis" `
    ($Errores.Count -eq 0)


# ==========================================
# EXTRAER FUNCIONES ORIGINALES
# ==========================================

$FuncionesRequeridas = @(

    "Escribir-Log",

    "Rotar-Logs",

    "Limpiar-LogsAntiguos"

)

foreach ($Nombre in $FuncionesRequeridas) {

    $Funcion = $AST.Find({

        param($Nodo)

        $Nodo -is `
            [System.Management.Automation.Language.FunctionDefinitionAst] `
        -and $Nodo.Name -eq $Nombre

    }, $true)

    if ($null -eq $Funcion) {

        throw "No se encontro la funcion $Nombre"
    }

    $Bloque = [scriptblock]::Create(
        $Funcion.Extent.Text
    )

    . $Bloque

    Verificar `
        "Funcion original cargada: $Nombre" `
        ($null -ne (
            Get-Command $Nombre `
                -CommandType Function `
                -ErrorAction SilentlyContinue
        ))
}


# ==========================================
# CREAR DIRECTORIO AISLADO
# ==========================================

New-Item `
    -ItemType Directory `
    -Path $DirectorioLogs `
    -Force | Out-Null

Verificar `
    "Directorio aislado creado" `
    (Test-Path -LiteralPath $DirectorioLogs)


# ==========================================
# CREAR ARCHIVOS FICTICIOS
# ==========================================

[System.IO.File]::WriteAllBytes(
    $ArchivoLog,
    (New-Object byte[] (6MB))
)

$ArchivoAntiguo = Join-Path `
    $DirectorioLogs `
    "mantenimiento_seguridad_20260905_080000_000.log"

$ArchivoReciente = Join-Path `
    $DirectorioLogs `
    "mantenimiento_seguridad_20261114_080000_000.log"

$ArchivoControl = Join-Path `
    $DirectorioLogs `
    "archivo_control.log"


New-Item `
    -ItemType File `
    -Path $ArchivoAntiguo `
    -Force | Out-Null

New-Item `
    -ItemType File `
    -Path $ArchivoReciente `
    -Force | Out-Null

New-Item `
    -ItemType File `
    -Path $ArchivoControl `
    -Force | Out-Null


(Get-Item $ArchivoAntiguo).LastWriteTime = `
    (Get-Date).AddDays(-100)

(Get-Item $ArchivoReciente).LastWriteTime = `
    (Get-Date).AddDays(-30)

(Get-Item $ArchivoControl).LastWriteTime = `
    (Get-Date).AddDays(-120)


$HashOriginal = (
    Get-FileHash `
        -LiteralPath $ArchivoLog `
        -Algorithm SHA256
).Hash


Verificar `
    "Archivo ficticio de 6 MB creado" `
    ((Get-Item $ArchivoLog).Length -eq 6MB)


# ==========================================
# PRUEBA DE ROTACION
# ==========================================

Write-Host ""

Write-Host "EJECUTANDO ROTACION..."

Rotar-Logs


$ArchivosRotados = @(

    Get-ChildItem `
        -LiteralPath $DirectorioLogs `
        -File |

    Where-Object {

        $_.Name -match `
            '^mantenimiento_seguridad_\d{8}_\d{6}_\d{3}\.log$' `
        -and $_.Length -eq 6MB
    }
)


Verificar `
    "Archivo historico generado" `
    ($ArchivosRotados.Count -eq 1)


$ArchivoRotado = $ArchivosRotados[0]


Verificar `
    "Archivo historico conserva los 6 MB" `
    ($ArchivoRotado.Length -eq 6MB)


$HashRotado = (
    Get-FileHash `
        -LiteralPath $ArchivoRotado.FullName `
        -Algorithm SHA256
).Hash


Verificar `
    "Integridad SHA256 del archivo rotado" `
    ($HashOriginal -eq $HashRotado)


Verificar `
    "Nuevo archivo de log creado" `
    (Test-Path -LiteralPath $ArchivoLog)


Verificar `
    "Nuevo log inferior al limite de 5 MB" `
    ((Get-Item $ArchivoLog).Length -lt 5MB)


# ==========================================
# PRUEBA DE LIMPIEZA HISTORICA
# ==========================================

Write-Host ""

Write-Host "EJECUTANDO LIMPIEZA HISTORICA..."

Limpiar-LogsAntiguos


Verificar `
    "Archivo de 100 dias eliminado" `
    (-not (Test-Path -LiteralPath $ArchivoAntiguo))


Verificar `
    "Archivo de 30 dias conservado" `
    (Test-Path -LiteralPath $ArchivoReciente)


Verificar `
    "Archivo de control de 120 dias conservado" `
    (Test-Path -LiteralPath $ArchivoControl)


Verificar `
    "Archivo recien rotado conservado" `
    (Test-Path -LiteralPath $ArchivoRotado.FullName)


Verificar `
    "Archivo activo conservado" `
    (Test-Path -LiteralPath $ArchivoLog)


# ==========================================
# PRUEBA DE NO ROTACION INNECESARIA
# ==========================================

$CantidadAntes = @(

    Get-ChildItem `
        -LiteralPath $DirectorioLogs `
        -File

).Count


Rotar-Logs


$CantidadDespues = @(

    Get-ChildItem `
        -LiteralPath $DirectorioLogs `
        -File

).Count


Verificar `
    "No se rota un archivo inferior a 5 MB" `
    ($CantidadAntes -eq $CantidadDespues)


# ==========================================
# VERIFICAR REGISTRO DE OPERACIONES
# ==========================================

$ContenidoLog = Get-Content `
    -LiteralPath $ArchivoLog `
    -Raw


Verificar `
    "Operacion de rotacion registrada" `
    ($ContenidoLog -match "Rotacion de log realizada")


Verificar `
    "Operacion de limpieza registrada" `
    ($ContenidoLog -match "Logs antiguos eliminados: 1")


# ==========================================
# RESULTADOS FINALES
# ==========================================

Write-Host ""

Write-Host "ARCHIVOS RESULTANTES:"

Get-ChildItem `
    -LiteralPath $DirectorioLogs `
    -File |

Select-Object `
    Name,
    Length,
    LastWriteTime |

Format-Table -AutoSize


Write-Host ""

Write-Host "========================================"

Write-Host "RESULTADO FINAL"

Write-Host "========================================"

Write-Host "Pruebas superadas: $script:PruebasSuperadas"

Write-Host "TODAS LAS PRUEBAS SUPERADAS" `
    -ForegroundColor Green

Write-Host "Directorio de pruebas: $DirectorioLogs"

Write-Host "Bloque principal de mantenimiento: NO EJECUTADO"

Write-Host "Base de datos PostgreSQL: NO UTILIZADA"

Write-Host "========================================"

exit 0
