param(

    [switch]$Ejecutar,

    [ValidateRange(1, 50)]
    [int]$Limite = 50

)

$ErrorActionPreference = "Stop"

# ==========================================
# CONFIGURACION DE RUTAS
# ==========================================

$Proyecto = Split-Path -Parent $PSScriptRoot

$Python = Join-Path $Proyecto "venv\Scripts\python.exe"

$Manage = Join-Path $Proyecto "manage.py"

$DirectorioLogs = Join-Path $Proyecto "logs"

$ArchivoLog = Join-Path $DirectorioLogs (
    "notificaciones_{0}.log" -f (
        Get-Date -Format "yyyyMMdd"
    )
)

# ==========================================
# REGISTRO DE EJECUCIONES
# ==========================================

function Escribir-Registro {

    param(
        [string]$Mensaje
    )

    $Linea = "[{0}] {1}" -f (

        Get-Date -Format "yyyy-MM-dd HH:mm:ss"

    ), $Mensaje

    Add-Content `
        -LiteralPath $ArchivoLog `
        -Value $Linea `
        -Encoding UTF8

    Write-Host $Linea

}

# ==========================================
# VARIABLES DE CONTROL
# ==========================================

$Codigo = 1

$UbicacionCambiada = $false

try {

    # ======================================
    # PREPARAR DIRECTORIO DE LOGS
    # ======================================

    New-Item `
        -ItemType Directory `
        -Path $DirectorioLogs `
        -Force | Out-Null

    # ======================================
    # VERIFICAR ARCHIVOS REQUERIDOS
    # ======================================

    if (
        -not (
            Test-Path `
                -LiteralPath $Python `
                -PathType Leaf
        )
    ) {

        throw "Python del entorno virtual no encontrado."

    }

    if (
        -not (
            Test-Path `
                -LiteralPath $Manage `
                -PathType Leaf
        )
    ) {

        throw "manage.py no encontrado."

    }

    Push-Location -LiteralPath $Proyecto

    $UbicacionCambiada = $true

    # ======================================
    # CONSTRUIR ARGUMENTOS
    # ======================================

    $Argumentos = @(

        $Manage,

        "procesar_notificaciones",

        "--limite",

        "$Limite"

    )

    if ($Ejecutar) {

        $Argumentos += "--ejecutar"

        Escribir-Registro "Inicio: EJECUCION"

    }

    else {

        Escribir-Registro "Inicio: VERIFICACION"

    }

    # ======================================
    # EJECUTAR EL COMANDO DE DJANGO
    # ======================================

    $PreferenciaAnterior = $ErrorActionPreference

    try {

        $ErrorActionPreference = "Continue"

        $global:LASTEXITCODE = 1

        $Salida = & $Python @Argumentos 2>&1

        $Codigo = $LASTEXITCODE

    }

    finally {

        $ErrorActionPreference = $PreferenciaAnterior

    }

    # ======================================
    # REGISTRAR INFORMACION PERMITIDA
    # ======================================

    foreach ($Elemento in $Salida) {

        $Texto = ([string]$Elemento).Trim()

        if (

            $Texto -match '^(Limite por lote|Consultadas|Enviadas|Fallidas|Canceladas|Omitidas|Reprogramadas|Recuperadas|Errores): [0-9]+$' -or

            $Texto -match '^Envio autorizado: (SI|NO)$' -or

            $Texto -match '^Modo: (VERIFICACION|EJECUCION)$' -or

            $Texto -match '^RESULTADO: (ENVIO_DESHABILITADO|COMPLETADO_CON_NOTIFICACIONES_PARA_REVISION|EXITOSO)$' -or

            $Texto -eq 'Verificacion completada. No se procesaron notificaciones.'

        ) {

            Escribir-Registro $Texto

        }

    }

    Escribir-Registro "Codigo de salida: $Codigo"

}

catch {

    $Codigo = 1

    $Tipo = $_.Exception.GetType().Name

    try {

        Escribir-Registro "Error de ejecucion: $Tipo"

    }

    catch {

        Write-Error `
            -Message "No fue posible ejecutar o registrar el proceso." `
            -ErrorAction Continue

    }

}

finally {

    if ($UbicacionCambiada) {

        Pop-Location

    }

}

exit $Codigo