$ErrorActionPreference = "Stop"

# ==========================================
# CONFIGURACION GENERAL
# ==========================================

$Proyecto = Split-Path -Parent $PSScriptRoot

$Python = Join-Path $Proyecto "venv\Scripts\python.exe"

$Manage = Join-Path $Proyecto "manage.py"

$DirectorioLogs = Join-Path $Proyecto "logs"

$FechaArchivo = Get-Date -Format "yyyyMMdd"

$ArchivoLog = Join-Path $DirectorioLogs "monitoreo_$FechaArchivo.log"

$CodigoSalida = 0

$EstadoMotor = ""

# ==========================================
# CREAR DIRECTORIO DE LOGS
# ==========================================

New-Item -ItemType Directory -Path $DirectorioLogs -Force | Out-Null

# ==========================================
# FUNCION DE REGISTRO
# ==========================================

function Escribir-Log {

    param(
        [string]$Mensaje
    )

    $Fecha = Get-Date -Format "yyyy-MM-dd HH:mm:ss"

    $Linea = "[$Fecha] $Mensaje"

    Add-Content -LiteralPath $ArchivoLog -Value $Linea -Encoding UTF8

    Write-Host $Linea

}

# ==========================================
# EJECUCION PRINCIPAL
# ==========================================

try {

    Set-Location -LiteralPath $Proyecto

    Escribir-Log "============================================================"

    Escribir-Log "PLATAFORMA BI INSTITUCIONAL"

    Escribir-Log "MOTOR AUTOMATICO DE MONITOREO"

    Escribir-Log "Inicio de ejecucion."

    # ======================================
    # VERIFICAR ENTORNO PYTHON
    # ======================================

    if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {

        throw "No se encontro Python del entorno virtual."

    }

    if (-not (Test-Path -LiteralPath $Manage -PathType Leaf)) {

        throw "No se encontro manage.py."

    }

    Escribir-Log "Entorno virtual verificado."

    # ======================================
    # CONFIGURACION DE CODIFICACION
    # ======================================

    $env:PYTHONIOENCODING = "utf-8"

    # ======================================
    # EJECUTAR MOTOR DE MONITOREO
    # ======================================

    Escribir-Log "Modo: PROCESAMIENTO AUTOMATICO"

    $ErrorActionPreference = "Continue"

    $Salida = @(
        & $Python $Manage ejecutar_monitoreo --no-color 2>&1
    )

    $CodigoSalida = $LASTEXITCODE

    $ErrorActionPreference = "Stop"

    # ======================================
    # REGISTRAR ESTADISTICAS PERMITIDAS
    # ======================================

    foreach ($Elemento in $Salida) {

        if ($Elemento -is [System.Management.Automation.ErrorRecord]) {

            continue

        }

        $Linea = ([string]$Elemento).Trim()

        if ($Linea -match '^Estado:\s*([A-Z_]+)$') {

            $EstadoMotor = $Matches[1]

            Escribir-Log "Estado: $EstadoMotor"

        }
        elseif ($Linea -match '^(Reglas activas|Reglas procesadas|Eventos consultados|Eventos procesados|Detecciones identificadas|Alertas creadas|Alertas actualizadas|Detecciones duplicadas|Detecciones omitidas|Errores):\s*[0-9]+$') {

            Escribir-Log $Linea

        }

    }

    # ======================================
    # COMPROBAR CODIGO DE SALIDA
    # ======================================

    if ($CodigoSalida -ne 0) {

        throw "El motor finalizo con errores."

    }

    # ======================================
    # EVALUAR ESTADO DEL MOTOR
    # ======================================

    switch ($EstadoMotor) {

        "EXITOSO" {

            Escribir-Log "Motor ejecutado correctamente."

        }

        "SIN_REGLAS_ACTIVAS" {

            Escribir-Log "No existen reglas activas."

            Escribir-Log "No se generaron alertas por deteccion."

        }

        "EJECUCION_EN_CURSO" {

            Escribir-Log "Existe otra ejecucion del motor."

            Escribir-Log "Procesamiento omitido."

        }

        default {

            throw "El motor devolvio un estado no reconocido."

        }

    }

    Escribir-Log "RESULTADO: $EstadoMotor"

}
catch {

    if ($CodigoSalida -eq 0) {

        $CodigoSalida = 1

    }

    Escribir-Log "ERROR: El procesamiento no pudo completarse."

    Escribir-Log "Revise el estado del motor y la configuracion local."

}
finally {

    Escribir-Log "Codigo de salida: $CodigoSalida"

    Escribir-Log "Fin de ejecucion."

    Escribir-Log "============================================================"

}

exit $CodigoSalida