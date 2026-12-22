$ErrorActionPreference = "Stop"

# ==========================================
# CONFIGURACION DEL ENTORNO AISLADO
# ==========================================

$Proyecto = Split-Path -Parent $PSScriptRoot

$Original = Join-Path $Proyecto "scripts\mantenimiento_seguridad.ps1"

$Raiz = Join-Path $PSScriptRoot (

    "rotacion_notificaciones_" +

    [guid]::NewGuid().ToString("N")

)

$ScriptsPrueba = Join-Path $Raiz "scripts"

$LogsPrueba = Join-Path $Raiz "logs"

$ArchivoPrueba = Join-Path $LogsPrueba "notificaciones_archivadas"

$Copia = Join-Path $ScriptsPrueba "mantenimiento_seguridad.ps1"

$PowerShell = Join-Path $env:WINDIR "System32\WindowsPowerShell\v1.0\powershell.exe"

$Correctas = 0

$Fallidas = 0

$Codigo = 0


# ==========================================
# FUNCION DE VERIFICACION
# ==========================================

function Comprobar {

    param(

        [bool]$Condicion,

        [string]$Mensaje

    )

    if (-not $Condicion) {

        throw "PRUEBA FALLIDA: $Mensaje"

    }

    $script:Correctas++

    Write-Host "[OK] $Mensaje"

}


# ==========================================
# CREAR LOG FICTICIO
# ==========================================

function Crear-LogPrueba {

    param(

        [int]$Dias,

        [bool]$ModificadoHoy = $false

    )

    $Fecha = (Get-Date).Date.AddDays(-$Dias)

    $Nombre = "notificaciones_{0}.log" -f $Fecha.ToString("yyyyMMdd")

    $Ruta = Join-Path $LogsPrueba $Nombre

    Set-Content -LiteralPath $Ruta -Value "REGISTRO FICTICIO: $Dias dias" -Encoding UTF8

    if (-not $ModificadoHoy) {

        (Get-Item -LiteralPath $Ruta).LastWriteTime = $Fecha.AddHours(12)

    }

    return $Ruta

}


# ==========================================
# EJECUTAR MANTENIMIENTO AISLADO
# ==========================================

function Ejecutar-Prueba {

    param(
        [switch]$Comprimir
    )

    $Argumentos = @(

        "-NoProfile",

        "-NonInteractive",

        "-ExecutionPolicy",

        "RemoteSigned",

        "-File",

        $Copia,

        "-SoloNotificaciones"

    )

    if ($Comprimir) {

        $Argumentos += "-ComprimirNotificaciones"

    }

    $Salida = & $PowerShell @Argumentos 2>&1

    $Resultado = $LASTEXITCODE

    return [PSCustomObject]@{

        Codigo = $Resultado

        Texto = ($Salida -join "`n")

    }

}


# ==========================================
# CALCULAR HASH DE ARCHIVO
# ==========================================

function Hash-Archivo {

    param(
        [string]$Ruta
    )

    return (

        Get-FileHash -LiteralPath $Ruta -Algorithm SHA256

    ).Hash

}


# ==========================================
# CALCULAR HASH DEL CONTENIDO ZIP
# ==========================================

function Hash-ContenidoZip {

    param(

        [string]$Ruta,

        [string]$Nombre

    )

    $Zip = [IO.Compression.ZipFile]::OpenRead(
        $Ruta
    )

    try {

        if (

            $Zip.Entries.Count -ne 1 -or

            $Zip.Entries[0].FullName -cne $Nombre

        ) {

            throw "Estructura de ZIP incorrecta."

        }

        $Flujo = $Zip.Entries[0].Open()

        try {

            return (

                Get-FileHash -InputStream $Flujo -Algorithm SHA256

            ).Hash

        }

        finally {

            $Flujo.Dispose()

        }

    }

    finally {

        $Zip.Dispose()

    }

}


# ==========================================
# EJECUCION DE PRUEBAS
# ==========================================

try {

    # ======================================
    # PREPARAR DIRECTORIOS AISLADOS
    # ======================================

    New-Item -ItemType Directory -Path $Raiz -ErrorAction Stop | Out-Null

    New-Item -ItemType Directory -Path $ScriptsPrueba -ErrorAction Stop | Out-Null

    New-Item -ItemType Directory -Path $LogsPrueba -ErrorAction Stop | Out-Null

    Copy-Item -LiteralPath $Original -Destination $Copia -ErrorAction Stop


    # ======================================
    # CREAR REGISTROS FICTICIOS
    # ======================================

    $Hoy = Crear-LogPrueba 0

    $Reciente = Crear-LogPrueba 2

    $Antiguo = Crear-LogPrueba 8

    $Vencido = Crear-LogPrueba 91

    $Modificado = Crear-LogPrueba 12 -ModificadoHoy $true

    $Invalido = Join-Path $LogsPrueba "notificaciones_20261399.log"

    Set-Content -LiteralPath $Invalido -Value "FECHA INVALIDA FICTICIA" -Encoding UTF8

    $Iniciales = @(

        $Hoy,

        $Reciente,

        $Antiguo,

        $Vencido,

        $Modificado,

        $Invalido

    )

    $Hashes = @{}

    foreach ($Ruta in $Iniciales) {

        $Hashes[$Ruta] = Hash-Archivo $Ruta

    }

    Write-Host "Directorio de pruebas: $Raiz"


    # ======================================
    # PRUEBA DE SIMULACION
    # ======================================

    $R = Ejecutar-Prueba

    Comprobar ($R.Codigo -eq 0) "Simulacion exitosa"

    Comprobar ($R.Texto -match 'Logs validos: 5') "Fechas validas identificadas"

    Comprobar ($R.Texto -match 'Candidatos a compresion: 2') "Dos candidatos a compresion"

    Comprobar ($R.Texto -match 'Logs fuera de retencion: 1') "Un candidato fuera de retencion"

    Comprobar (-not (Test-Path -LiteralPath $ArchivoPrueba)) "Simulacion no crea archivos ZIP"


    # ======================================
    # PRUEBA DE COMPRESION
    # ======================================

    $R = Ejecutar-Prueba -Comprimir

    Comprobar ($R.Codigo -eq 0) "Compresion exitosa"

    Comprobar ($R.Texto -match 'Copias ZIP verificadas: 2') "Dos copias ZIP verificadas"

    Comprobar ($R.Texto -match 'Logs de notificaciones eliminados: 0') "Sin eliminacion de registros"

    $Zips = @(Get-ChildItem -LiteralPath $ArchivoPrueba -Filter "*.zip" -File)

    Comprobar ($Zips.Count -eq 2) "Se crearon exactamente dos archivos ZIP"


    # ======================================
    # VERIFICAR INTEGRIDAD SHA256
    # ======================================

    Add-Type -AssemblyName System.IO.Compression

    Add-Type -AssemblyName System.IO.Compression.FileSystem

    $HashesZip = @{}

    foreach ($Ruta in @($Antiguo, $Vencido)) {

        $Nombre = [IO.Path]::GetFileName($Ruta)

        $Zip = Join-Path $ArchivoPrueba (

            [IO.Path]::GetFileNameWithoutExtension($Ruta) + ".zip"

        )

        Comprobar (Test-Path -LiteralPath $Zip -PathType Leaf) "ZIP existente: $Nombre"

        Comprobar ((Hash-ContenidoZip $Zip $Nombre) -eq $Hashes[$Ruta]) "SHA256 coincide: $Nombre"

        $HashesZip[$Zip] = Hash-Archivo $Zip

    }


    # ======================================
    # VERIFICAR PROTECCION DE ORIGINALES
    # ======================================

    foreach ($Ruta in $Iniciales) {

        Comprobar (

            (Test-Path -LiteralPath $Ruta -PathType Leaf) -and

            ((Hash-Archivo $Ruta) -eq $Hashes[$Ruta])

        ) "Original protegido: $([IO.Path]::GetFileName($Ruta))"

    }


    # ======================================
    # PRUEBA DE SEGUNDA EJECUCION
    # ======================================

    $R = Ejecutar-Prueba -Comprimir

    Comprobar ($R.Codigo -eq 0) "Segunda ejecucion exitosa"

    Comprobar (@(Get-ChildItem -LiteralPath $ArchivoPrueba -Filter "*.zip" -File).Count -eq 2) "No duplica archivos ZIP"

    foreach ($Zip in $HashesZip.Keys) {

        Comprobar (

            (Hash-Archivo $Zip) -eq $HashesZip[$Zip]

        ) "ZIP conservado sin reemplazo: $([IO.Path]::GetFileName($Zip))"

    }


    # ======================================
    # ALTERACION INTENCIONAL DE UN LOG FICTICIO
    # ======================================

    Set-Content -LiteralPath $Antiguo -Value "CONTENIDO FICTICIO MODIFICADO" -Encoding UTF8

    (Get-Item -LiteralPath $Antiguo).LastWriteTime = (Get-Date).Date.AddDays(-8).AddHours(12)

    $HashAlterado = Hash-Archivo $Antiguo

    $R = Ejecutar-Prueba -Comprimir

    Comprobar ($R.Codigo -ne 0) "Detecta diferencia entre original ficticio y ZIP"

    Comprobar ($R.Texto -match 'Error de integridad SHA256 del ZIP') "Informa fallo de integridad"

    Comprobar ((Hash-Archivo $Antiguo) -eq $HashAlterado) "Conserva original modificado de prueba"

    foreach ($Zip in $HashesZip.Keys) {

        Comprobar (

            (Hash-Archivo $Zip) -eq $HashesZip[$Zip]

        ) "ZIP protegido ante inconsistencia: $([IO.Path]::GetFileName($Zip))"

    }

}


# ==========================================
# CONTROL DE ERRORES
# ==========================================

catch {

    $Fallidas++

    $Codigo = 1

    Write-Host "[ERROR] $($_.Exception.Message)" -ForegroundColor Red

}


# ==========================================
# RESULTADO FINAL
# ==========================================

finally {

    Write-Host "================================================================="

    Write-Host "RESULTADO DE PRUEBAS DE ROTACION DE NOTIFICACIONES"

    Write-Host "Pruebas correctas: $Correctas"

    Write-Host "Pruebas fallidas: $Fallidas"

    Write-Host "Total ejecutado: $($Correctas + $Fallidas)"

    Write-Host "RESULTADO: $(if ($Codigo -eq 0) {'SATISFACTORIO'} else {'REVISAR'})"

    Write-Host "Directorio de pruebas conservado: $Raiz"

    Write-Host "================================================================="

}

exit $Codigo