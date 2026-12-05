# Levanta la plataforma SYMOS completa: PostgreSQL (si está caído) y el servidor
# (API + SPA) en el puerto indicado.
#
# Uso:
#   powershell -ExecutionPolicy Bypass -File scripts\start_platform.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\start_platform.ps1 -Port 8001
#
# Los dos procesos se crean con Win32_Process, es decir, desacoplados de la consola
# que ejecuta este script: siguen en marcha cuando esa consola (o la sesión del
# agente) termina. La salida del servidor se escribe en logs\server.log.
#
# Este equipo no tiene PostgreSQL instalado como servicio: es una build portable en
# %TEMP%\pg16. Si el motor no está escuchando, este script lo arranca con pg_ctl y
# su registro queda en %TEMP%\pg16\startup.log.

param(
    [int]$Port = 8000,
    [string]$PgHome = ''
)

$ErrorActionPreference = 'Stop'

# Resuelve Python y las rutas del proyecto (ver scripts\_env.ps1).
. (Join-Path $PSScriptRoot '_env.ps1')

$python = $env:SYMOS_PYTHON

function Test-PortListening {
    param([int]$LocalPort)
    return [bool](Get-NetTCPConnection -LocalPort $LocalPort -State Listen -ErrorAction SilentlyContinue)
}

function Start-Detached {
    param(
        [string]$FilePath,
        [string[]]$ArgumentList,
        [string]$WorkingDirectory
    )
    $commandLine = ((@($FilePath) + $ArgumentList) | ForEach-Object { '"' + $_ + '"' }) -join ' '
    $result = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
        CommandLine      = $commandLine
        CurrentDirectory = $WorkingDirectory
    }
    if ($result.ReturnValue -ne 0) {
        throw "No se pudo crear el proceso (Win32_Process devolvió $($result.ReturnValue)): $commandLine"
    }
    return [int]$result.ProcessId
}

function Find-PgHome {
    param([string]$Explicit)
    $candidates = @()
    if ($Explicit) { $candidates += $Explicit }
    if ($env:SYMOS_PG_HOME) { $candidates += $env:SYMOS_PG_HOME }
    if ($env:TEMP) { $candidates += (Join-Path $env:TEMP 'pg16') }
    if ($env:LOCALAPPDATA) { $candidates += (Join-Path $env:LOCALAPPDATA 'pg16') }
    $candidates += 'C:\Program Files\PostgreSQL\16'
    foreach ($candidate in $candidates) {
        if (-not $candidate) { continue }
        foreach ($bin in @((Join-Path $candidate 'pgsql\bin'), (Join-Path $candidate 'bin'))) {
            if (Test-Path -LiteralPath (Join-Path $bin 'pg_ctl.exe')) {
                return @{ Home = $candidate; Bin = $bin }
            }
        }
    }
    return $null
}

function Wait-Until {
    param([scriptblock]$Condition, [int]$TimeoutSeconds, [string]$Description)
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        if (& $Condition) { return $true }
        Start-Sleep -Milliseconds 700
    }
    throw "Tiempo de espera agotado esperando: $Description"
}

# --- PostgreSQL -----------------------------------------------------------
if (Test-PortListening -LocalPort 5432) {
    Write-Host 'PostgreSQL: ya estaba escuchando en 5432.'
} else {
    $pg = Find-PgHome -Explicit $PgHome
    if (-not $pg) {
        throw 'No se encontró pg_ctl.exe. Indique la instalación con -PgHome o $env:SYMOS_PG_HOME.'
    }
    $data = Join-Path $pg.Home 'data'
    if (-not (Test-Path -LiteralPath (Join-Path $data 'PG_VERSION'))) {
        $data = Join-Path $pg.Home 'pgsql\data'
    }
    if (-not (Test-Path -LiteralPath (Join-Path $data 'PG_VERSION'))) {
        throw "No se encontró el directorio de datos de PostgreSQL junto a $($pg.Home)."
    }
    $log = Join-Path $pg.Home 'startup.log'
    Write-Host "PostgreSQL: arrancando $($pg.Bin)\pg_ctl.exe -D $data"
    $pidPg = Start-Detached -FilePath (Join-Path $pg.Bin 'pg_ctl.exe') `
        -ArgumentList @('-D', $data, '-l', $log, 'start') -WorkingDirectory $pg.Bin
    Write-Host "   pid $pidPg"
    if (-not (Wait-Until -Condition { Test-PortListening -LocalPort 5432 } -TimeoutSeconds 60 -Description 'PostgreSQL en 5432')) {
        throw 'PostgreSQL no respondió.'
    }
    Write-Host 'PostgreSQL: escuchando en 5432.'
}

# --- Servidor (API + SPA) -------------------------------------------------
if (Test-PortListening -LocalPort $Port) {
    Write-Host "SYMOS: ya estaba escuchando en $Port."
} else {
    $serve = Join-Path $PSScriptRoot 'serve.py'
    Write-Host "SYMOS: arrancando $python $serve $Port"
    $pidApp = Start-Detached -FilePath $python -ArgumentList @($serve, "$Port") -WorkingDirectory $SymosRoot
    Write-Host "   pid $pidApp"
    if (-not (Wait-Until -Condition { Test-PortListening -LocalPort $Port } -TimeoutSeconds 90 -Description "SYMOS en $Port")) {
        throw "El servidor no abrió el puerto $Port. Revise logs\server.log."
    }
    Write-Host "SYMOS: escuchando en $Port."
}

# --- Comprobación funcional ----------------------------------------------
Start-Sleep -Milliseconds 800
$health = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/health" -TimeoutSec 15
Write-Host ''
Write-Host "Aplicación:   http://127.0.0.1:$Port"
Write-Host "API (OpenAPI): http://127.0.0.1:$Port/api/docs"
Write-Host "Estado:       $($health.status) · base de datos conectada: $($health.database.connected) · modelo: $($health.ml_model)"
