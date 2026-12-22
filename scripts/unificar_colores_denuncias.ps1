$ErrorActionPreference = "Stop"

$Proyecto = Split-Path -Parent $PSScriptRoot

Set-Location -LiteralPath $Proyecto

$UTF8 = New-Object System.Text.UTF8Encoding($false)

$Fecha = Get-Date -Format "yyyyMMdd_HHmmss"

$Python = Join-Path $Proyecto "venv\Scripts\python.exe"


# ==========================================
# ARCHIVOS A MODIFICAR
# ==========================================

$CSS = Join-Path $Proyecto "static\css\dashboards\denuncias.css"

$Graficos = Join-Path $Proyecto "denuncias_bi\graficos.py"

$Mapas = Join-Path $Proyecto "denuncias_bi\mapas.py"

$Archivos = @(
    $CSS,
    $Graficos,
    $Mapas
)

$Respaldos = @{}


# ==========================================
# VERIFICAR ARCHIVOS
# ==========================================

foreach ($Archivo in $Archivos) {

    if (-not (Test-Path -LiteralPath $Archivo)) {

        throw "No se encontro: $Archivo"

    }

}


# ==========================================
# COPIAS DE SEGURIDAD
# ==========================================

foreach ($Archivo in $Archivos) {

    $Respaldo = "$Archivo.pre_colores_$Fecha.bak"

    Copy-Item -LiteralPath $Archivo -Destination $Respaldo

    $Respaldos[$Archivo] = $Respaldo

    Write-Host "Respaldo creado: $Respaldo" -ForegroundColor Green

}


try {

    # ======================================
    # ACTUALIZAR ESTILOS CSS
    # ======================================

    $Contenido = [System.IO.File]::ReadAllText($CSS)

    $ReemplazosCSS = [ordered]@{

        '--db-azul: #17365D;' = '--db-azul: var(--gris-oscuro);'

        '--db-azul-oscuro: #102844;' = '--db-azul-oscuro: var(--gris-negro);'

        '--db-dorado: #C5A059;' = '--db-dorado: var(--dorado);'

        '--db-verde: #16836B;' = '--db-verde: var(--verde);'

        '--db-rojo: #C62828;' = '--db-rojo: var(--rojo);'

        '--db-texto: #334155;' = '--db-texto: var(--texto);'

        '--db-borde: #DCE3EB;' = '--db-borde: var(--borde);'

        '--db-fondo: #F4F6F9;' = '--db-fondo: var(--fondo);'

        '--db-blanco: #FFFFFF;' = '--db-blanco: var(--blanco);'

        '#64748B' = '#666666'

        '#E8EFF7' = '#F3EEDD'

        '#B9CDE1' = '#BCA45E'

        '#F8FAFC' = '#F4F4F4'

        '#E4CA94' = '#BCA45E'

        '#FFF8E7' = '#F3EEDD'

        '#805B13' = '#80692F'

        'rgba(23, 54, 93, 0.05)' = 'rgba(48, 48, 48, 0.05)'

    }

    foreach ($Clave in $ReemplazosCSS.Keys) {

        $Contenido = $Contenido.Replace(

            $Clave,

            $ReemplazosCSS[$Clave]

        )

    }

    if (-not $Contenido.Contains("TIPOGRAFIA UNIFICADA")) {

        $Contenido += @'


/* ==========================================
   TIPOGRAFIA UNIFICADA
   ========================================== */

.db-denuncias,
.db-denuncias button,
.db-denuncias select,
.db-denuncias input,
.db-denuncias h2 {
    font-family: var(--fuente);
}

.db-encabezado h2 {
    color: var(--gris-oscuro);
    font-weight: 800;
}

.db-kpi {
    border-top-color: var(--dorado);
}

.db-kpi-verde {
    border-top-color: var(--verde);
}

.db-kpi-rojo {
    border-top-color: var(--rojo);
}

.db-pestanas button[aria-selected="true"] {
    background: var(--gris-oscuro);
    color: var(--blanco);
    border-bottom: 3px solid var(--dorado);
}

.db-boton {
    background: var(--gris-oscuro);
    border-color: var(--gris-oscuro);
}

.db-boton:hover {
    background: var(--gris-negro);
}

'@

    }

    [System.IO.File]::WriteAllText(

        $CSS,

        $Contenido,

        $UTF8

    )

    Write-Host "Estilos institucionales actualizados." -ForegroundColor Green


    # ======================================
    # ACTUALIZAR GRAFICOS PLOTLY
    # ======================================

    $Contenido = [System.IO.File]::ReadAllText($Graficos)

    $ReemplazosGraficos = [ordered]@{

        '#17365D' = '#303030'

        '#102844' = '#242424'

        '#547AA5' = '#80692F'

        '#C5A059' = '#BCA45E'

        '#C62828' = '#B91C1C'

        '#94A3B8' = '#666666'

        '#334155' = '#303030'

        '#E2E8F0' = '#E0E0E0'

        '#64748B' = '#666666'

        '#7C3AED' = '#E5D8B0'

        '#0891B2' = '#242424'

        'Arial, sans-serif' = 'Montserrat, Arial, sans-serif'

        'rgba(23,54,93,0.08)' = 'rgba(188,164,94,0.15)'

    }

    foreach ($Clave in $ReemplazosGraficos.Keys) {

        $Contenido = $Contenido.Replace(

            $Clave,

            $ReemplazosGraficos[$Clave]

        )

    }

    $NuevaPaleta = @'
COLORES = [
    '#BCA45E',
    '#303030',
    '#80692F',
    '#666666',
    '#E5D8B0',
    '#16836B',
    '#B91C1C',
    '#242424',
]
'@

    $Contenido = [regex]::Replace(

        $Contenido,

        '(?ms)^COLORES\s*=\s*\[.*?^\]',

        $NuevaPaleta

    )

    [System.IO.File]::WriteAllText(

        $Graficos,

        $Contenido,

        $UTF8

    )

    Write-Host "Paleta de graficos actualizada." -ForegroundColor Green


    # ======================================
    # ACTUALIZAR COLORES DEL MAPA DE BOLIVIA
    # ======================================

    $Contenido = [System.IO.File]::ReadAllText($Mapas)

    $ReemplazosMapa = [ordered]@{

        '#E8EFF7' = '#F3EEDD'

        '#B9CDE1' = '#E5D8B0'

        '#7198BC' = '#D2BD83'

        '#39658F' = '#BCA45E'

        '#17365D' = '#80692F'

        '#334155' = '#303030'

        '#64748B' = '#666666'

        'Arial, sans-serif' = 'Montserrat, Arial, sans-serif'

    }

    foreach ($Clave in $ReemplazosMapa.Keys) {

        $Contenido = $Contenido.Replace(

            $Clave,

            $ReemplazosMapa[$Clave]

        )

    }

    $Contenido = $Contenido.Replace(

        "'color': '#80692F',",

        "'color': '#303030',"

    )

    [System.IO.File]::WriteAllText(

        $Mapas,

        $Contenido,

        $UTF8

    )

    Write-Host "Colores del mapa actualizados." -ForegroundColor Green


    # ======================================
    # VERIFICACION DE SINTAXIS
    # ======================================

    & $Python -m py_compile $Graficos $Mapas

    if ($LASTEXITCODE -ne 0) {

        throw "Error de sintaxis Python."

    }

    & $Python manage.py check

    if ($LASTEXITCODE -ne 0) {

        throw "Error en la configuracion Django."

    }

    Write-Host ""

    Write-Host "==========================================" -ForegroundColor Green

    Write-Host "IDENTIDAD VISUAL UNIFICADA CORRECTAMENTE" -ForegroundColor Green

    Write-Host "==========================================" -ForegroundColor Green

}

catch {

    foreach ($Archivo in $Archivos) {

        Copy-Item `
            -LiteralPath $Respaldos[$Archivo] `
            -Destination $Archivo `
            -Force

    }

    Write-Host "Archivos originales restaurados." -ForegroundColor Yellow

    throw

}