param(

    [switch]$SoloNotificaciones,

    [switch]$ComprimirNotificaciones

)

$ErrorActionPreference = "Stop"


# ==========================================
# CONFIGURACION GENERAL
# ==========================================

$Proyecto = Split-Path -Parent $PSScriptRoot

$Python = Join-Path $Proyecto "venv\Scripts\python.exe"

$Manage = Join-Path $Proyecto "manage.py"

$DirectorioLogs = Join-Path $Proyecto "logs"

$ArchivoLog = Join-Path $DirectorioLogs "mantenimiento_seguridad.log"

$DirectorioArchivo = Join-Path $DirectorioLogs "notificaciones_archivadas"

$TamanoMaximo = 5MB

$DiasRetencion = 90

$DiasCompresion = 7

$CodigoSalida = 0

$ErrorNotificaciones = $false


# ==========================================
# CREAR DIRECTORIO DE LOGS
# ==========================================

New-Item -ItemType Directory -Path $DirectorioLogs -Force | Out-Null


# ==========================================
# FUNCION DE REGISTRO DE LOGS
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
# ROTACION AUTOMATICA DE LOGS
# ==========================================

function Rotar-Logs {

    if (Test-Path -LiteralPath $ArchivoLog) {

        $Archivo = Get-Item -LiteralPath $ArchivoLog

        if ($Archivo.Length -ge $TamanoMaximo) {

            $FechaHistorico = Get-Date -Format "yyyyMMdd_HHmmss_fff"

            $NombreHistorico = "mantenimiento_seguridad_$FechaHistorico.log"

            Rename-Item -LiteralPath $ArchivoLog -NewName $NombreHistorico -ErrorAction Stop

            Escribir-Log "Rotacion de log realizada."

            Escribir-Log "Archivo historico: $NombreHistorico"

        }

    }

}


# ==========================================
# LIMPIEZA EXISTENTE DE LOGS HISTORICOS
# ==========================================

function Limpiar-LogsAntiguos {

    $FechaLimite = (Get-Date).AddDays(-$DiasRetencion)

    $ArchivosAntiguos = @(

        Get-ChildItem -Path $DirectorioLogs -Filter "mantenimiento_seguridad_*.log" -File |

        Where-Object {

            $_.Name -match '^mantenimiento_seguridad_\d{8}_\d{6}_\d{3}\.log$' -and

            $_.LastWriteTime -lt $FechaLimite

        }

    )

    $CantidadEliminados = 0

    foreach ($Archivo in $ArchivosAntiguos) {

        Remove-Item -LiteralPath $Archivo.FullName -ErrorAction Stop

        $CantidadEliminados++

        Escribir-Log "Log historico eliminado: $($Archivo.Name)"

    }

    Escribir-Log "Logs historicos eliminados: $CantidadEliminados"

}


# ==========================================
# VALIDAR FECHA DEL LOG DE NOTIFICACIONES
# ==========================================

function Obtener-FechaLogNotificacion {

    param(
        [string]$Nombre
    )

    if ($Nombre -match '^notificaciones_(\d{8})\.(log|zip)$') {

        $TextoFecha = $Matches[1]

    }

    else {

        return $null

    }

    $Fecha = [datetime]::MinValue

    $Valida = [datetime]::TryParseExact(

        $TextoFecha,

        "yyyyMMdd",

        [Globalization.CultureInfo]::InvariantCulture,

        [Globalization.DateTimeStyles]::None,

        [ref]$Fecha

    )

    if ($Valida) {

        return $Fecha.Date

    }

    return $null

}


# ==========================================
# VERIFICAR INTEGRIDAD DEL ARCHIVO ZIP
# ==========================================

function Verificar-ZipNotificacion {

    param(

        [string]$RutaZip,

        [string]$Nombre,

        [string]$HashEsperado

    )

    $Zip = [IO.Compression.ZipFile]::OpenRead($RutaZip)

    try {

        if ($Zip.Entries.Count -ne 1) {

            throw "El ZIP no contiene exactamente un registro."

        }

        $Entrada = $Zip.Entries[0]

        if ($Entrada.FullName -cne $Nombre) {

            throw "El nombre del registro comprimido no coincide."

        }

        $Flujo = $Entrada.Open()

        try {

            $HashReal = (

                Get-FileHash -InputStream $Flujo -Algorithm SHA256

            ).Hash

        }

        finally {

            $Flujo.Dispose()

        }

        if ($HashReal -ne $HashEsperado) {

            throw "Error de integridad SHA256 del ZIP."

        }

    }

    finally {

        $Zip.Dispose()

    }

}


# ==========================================
# COMPRIMIR LOG DE NOTIFICACIONES
# SIN ELIMINAR EL ARCHIVO ORIGINAL
# ==========================================

function Comprimir-LogNotificacion {

    param(
        [IO.FileInfo]$Archivo
    )

    $Destino = Join-Path $DirectorioArchivo (

        [IO.Path]::GetFileNameWithoutExtension(
            $Archivo.Name
        ) + ".zip"

    )

    $HashOriginal = (

        Get-FileHash -LiteralPath $Archivo.FullName -Algorithm SHA256

    ).Hash


    # ======================================
    # VERIFICAR SI EXISTE UNA COPIA PREVIA
    # ======================================

    if (Test-Path -LiteralPath $Destino) {

        $Existente = Get-Item -LiteralPath $Destino -Force

        if (

            $Existente.PSIsContainer -or

            ($Existente.Attributes -band [IO.FileAttributes]::ReparsePoint)

        ) {

            throw "Destino de archivo no permitido."

        }

        Verificar-ZipNotificacion $Destino $Archivo.Name $HashOriginal

        Escribir-Log "ZIP existente verificado: $($Archivo.Name)"

        return

    }


    # ======================================
    # CREAR ARCHIVO TEMPORAL EXCLUSIVO
    # ======================================

    $Temporal = Join-Path $DirectorioArchivo (

        "temporal_" + [guid]::NewGuid().ToString("N") + ".zip"

    )

    try {

        Compress-Archive -LiteralPath $Archivo.FullName -DestinationPath $Temporal -CompressionLevel Optimal -ErrorAction Stop


        # Verificar integridad del archivo comprimido.

        Verificar-ZipNotificacion $Temporal $Archivo.Name $HashOriginal


        # Confirmar que el original no fue modificado.

        $HashActual = (

            Get-FileHash -LiteralPath $Archivo.FullName -Algorithm SHA256

        ).Hash

        if ($HashOriginal -ne $HashActual) {

            throw "El registro original cambio durante la compresion."

        }


        # Publicar el ZIP sin reemplazar archivos existentes.

        [IO.File]::Move($Temporal, $Destino)

        Escribir-Log "ZIP creado y verificado: $($Archivo.Name)"

        Escribir-Log "Registro original conservado."

    }

    finally {

        # Eliminar exclusivamente el ZIP temporal
        # generado durante esta ejecucion.

        if (Test-Path -LiteralPath $Temporal -PathType Leaf) {

            Remove-Item -LiteralPath $Temporal -ErrorAction Stop

        }

    }

}


# ==========================================
# ADMINISTRAR LOGS DE NOTIFICACIONES
# ==========================================

function Administrar-LogsNotificaciones {

    param(
        [switch]$Comprimir
    )

    $Hoy = (Get-Date).Date

    $LimiteCompresion = $Hoy.AddDays(-$DiasCompresion)

    $LimiteRetencion = $Hoy.AddDays(-$DiasRetencion)

    $Modo = if ($Comprimir) {

        "COMPRESION SIN ELIMINACION"

    }

    else {

        "SIMULACION"

    }

    Escribir-Log "Gestion de logs de notificaciones: $Modo"

    Escribir-Log "Compresion propuesta: $DiasCompresion dias"

    Escribir-Log "Retencion propuesta: $DiasRetencion dias"


    # ======================================
    # PREPARAR ENTORNO DE COMPRESION
    # ======================================

    if ($Comprimir) {

        Add-Type -AssemblyName System.IO.Compression

        Add-Type -AssemblyName System.IO.Compression.FileSystem

        New-Item -ItemType Directory -Path $DirectorioArchivo -Force | Out-Null

        $Carpeta = Get-Item -LiteralPath $DirectorioArchivo -Force

        if ($Carpeta.Attributes -band [IO.FileAttributes]::ReparsePoint) {

            throw "El directorio de archivo no puede ser un enlace."

        }

    }


    # ======================================
    # CONTADORES
    # ======================================

    $Total = 0

    $Candidatos = 0

    $FueraRetencion = 0

    $CopiasVerificadas = 0


    # ======================================
    # IDENTIFICAR LOGS DE NOTIFICACIONES
    # ======================================

    foreach ($Archivo in (Get-ChildItem -LiteralPath $DirectorioLogs -Filter "notificaciones_*.log" -File)) {


        # Excluir enlaces y puntos de redireccionamiento.

        if ($Archivo.Attributes -band [IO.FileAttributes]::ReparsePoint) {

            continue

        }


        # Validar fecha contenida en el nombre.

        $Fecha = Obtener-FechaLogNotificacion $Archivo.Name

        if ($null -eq $Fecha) {

            continue

        }

        $Total++


        # ==================================
        # PROTEGER EL REGISTRO DEL DIA
        # ==================================

        if ($Fecha -ge $Hoy -or $Archivo.LastWriteTime -ge $Hoy) {

            continue

        }


        # ==================================
        # IDENTIFICAR LOGS FUERA DE RETENCION
        # ==================================

        if ($Fecha -lt $LimiteRetencion -and $Archivo.LastWriteTime -lt $LimiteRetencion) {

            $FueraRetencion++

            Escribir-Log "Candidato a revision de retencion: $($Archivo.Name)"

        }


        # ==================================
        # IDENTIFICAR LOGS PARA COMPRESION
        # ==================================

        if ($Fecha -lt $LimiteCompresion -and $Archivo.LastWriteTime -lt $LimiteCompresion) {

            $Candidatos++

            if ($Comprimir) {

                Comprimir-LogNotificacion $Archivo

                $CopiasVerificadas++

            }

            else {

                Escribir-Log "Candidato a compresion: $($Archivo.Name)"

            }

        }

    }


    # ======================================
    # RESUMEN DE RESULTADOS
    # ======================================

    Escribir-Log "Logs validos: $Total"

    Escribir-Log "Candidatos a compresion: $Candidatos"

    Escribir-Log "Copias ZIP verificadas: $CopiasVerificadas"

    Escribir-Log "Logs fuera de retencion: $FueraRetencion"

    Escribir-Log "Logs de notificaciones eliminados: 0"

}


# ==========================================
# EJECUCION DEL MANTENIMIENTO
# ==========================================

try {

    Set-Location -LiteralPath $Proyecto


    # ======================================
    # MODO AISLADO DE NOTIFICACIONES
    # ======================================

    if ($SoloNotificaciones -or $ComprimirNotificaciones) {

        # No ejecutar limpieza general.
        # No ejecutar mantenimiento de Django Axes.

        Administrar-LogsNotificaciones -Comprimir:$ComprimirNotificaciones

        Escribir-Log "Gestion aislada completada."

    }

    else {


        # ==================================
        # ROTACION DE LOGS DE MANTENIMIENTO
        # ==================================

        Rotar-Logs

        Escribir-Log "============================================================"

        Escribir-Log "PLATAFORMA BI INSTITUCIONAL"

        Escribir-Log "MANTENIMIENTO AUTOMATICO DE SEGURIDAD"

        Escribir-Log "============================================================"

        Escribir-Log "Inicio del mantenimiento."

        Escribir-Log "Directorio del proyecto: $Proyecto"

        Escribir-Log "Rotacion de logs: 5 MB"

        Escribir-Log "Retencion de logs: $DiasRetencion dias"


        # ==================================
        # VERIFICAR ENTORNO PYTHON
        # ==================================

        if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {

            throw "No se encontro el ejecutable de Python: $Python"

        }

        Escribir-Log "Entorno virtual Python verificado."


        # ==================================
        # VERIFICAR ARCHIVO MANAGE.PY
        # ==================================

        if (-not (Test-Path -LiteralPath $Manage -PathType Leaf)) {

            throw "No se encontro el archivo manage.py: $Manage"

        }

        Escribir-Log "Archivo manage.py verificado."


        # ==================================
        # LIMPIEZA EXISTENTE DE LOGS
        # ==================================

        Escribir-Log "Verificando logs historicos."

        Limpiar-LogsAntiguos


        # ==================================
        # COMPRESION AUTOMATICA
        # DE LOGS DE NOTIFICACIONES
        # ==================================

        try {

            Administrar-LogsNotificaciones -Comprimir

        }

        catch {

            $ErrorNotificaciones = $true

            Escribir-Log "ERROR EN COMPRESION DE NOTIFICACIONES."

            Escribir-Log $_.Exception.Message

        }


        # ==================================
        # CONFIGURACION DE CODIFICACION
        # ==================================

        $env:PYTHONIOENCODING = "utf-8"


        # ==================================
        # EJECUTAR MANTENIMIENTO DJANGO
        # ==================================

        Escribir-Log "Ejecutando limpieza de seguridad Django."

        Escribir-Log "Retencion Django Axes habilitada."

        $ErrorActionPreference = "Continue"

        & $Python $Manage limpiar_seguridad --incluir-axes --no-color 2>&1 |

            ForEach-Object {

                Escribir-Log "$_"

            }

        $CodigoSalida = $LASTEXITCODE

        $ErrorActionPreference = "Stop"


        # ==================================
        # VERIFICAR RESULTADO DE DJANGO
        # ==================================

        if ($CodigoSalida -ne 0) {

            throw "El mantenimiento Django finalizo con codigo $CodigoSalida."

        }

        Escribir-Log "Mantenimiento ejecutado correctamente."


        # ==================================
        # VERIFICAR ERRORES DE NOTIFICACIONES
        # ==================================

        if ($ErrorNotificaciones) {

            throw "Mantenimiento Django completado; error en compresion de notificaciones."

        }

    }

}


# ==========================================
# CONTROL DE ERRORES
# ==========================================

catch {

    $CodigoSalida = 1

    Escribir-Log "ERROR DURANTE EL MANTENIMIENTO."

    Escribir-Log $_.Exception.Message

}


# ==========================================
# FINALIZACION DEL MANTENIMIENTO
# ==========================================

finally {

    Escribir-Log "Codigo de salida: $CodigoSalida"

    Escribir-Log "Fin del mantenimiento automatico."

    Escribir-Log "============================================================"

}


exit $CodigoSalida