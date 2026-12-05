# Lanza el cliente Streamlit del motor SYMOS (PRJ-12).
#
# Uso:
#   powershell -ExecutionPolicy Bypass -File scripts\run_streamlit.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\run_streamlit.ps1 -Port 8502
#
# Requisitos:
#   - El backend del motor debe estar escuchando (por defecto http://127.0.0.1:8000).
#     Arranquelo antes con: scripts\start_platform.ps1
#   - Streamlit esta instalado en .pylibs (junto al resto de dependencias).
#
# El script solo inicia Streamlit: no modifica el motor, la base de datos ni el
# frontend React. Streamlit consume la API FastAPI existente.

param(
    [int]$Port = 8501,
    [string]$ApiUrl = 'http://127.0.0.1:8000/api',
    [switch]$Headless
)

$ErrorActionPreference = 'Stop'

# Resuelve Python y rutas del proyecto (ver scripts\_env.ps1).
. (Join-Path $PSScriptRoot '_env.ps1')

$python = $env:SYMOS_PYTHON
$appFile = Join-Path $SymosRoot 'streamlit_app.py'

if (-not (Test-Path -LiteralPath $appFile)) {
    throw "No se encontro streamlit_app.py en $SymosRoot"
}

# Comprueba que el interprete resuelto puede importar Streamlit desde .pylibs.
$probe = 'import streamlit; print(streamlit.__version__)'
$ErrorActionPreference = 'Continue'
$version = & $python -c $probe 2>&1
$probeExit = $LASTEXITCODE
$ErrorActionPreference = 'Stop'
if ($probeExit -ne 0) {
    throw @"
Streamlit no esta disponible en el interprete resuelto:
    $python

Detalle:
$version

Instalelo en .pylibs con:
    & "$python" -m pip install streamlit --target "$SymosLibs"
"@
}
Write-Host "Streamlit $version · Python $python"
Write-Host "Aplicacion: $appFile"
Write-Host "API configurada: $ApiUrl"

# Comprueba el backend antes de abrir la interfaz; no es bloqueante.
try {
    $health = Invoke-RestMethod -Uri $ApiUrl.Replace('/api', '/api/health') -TimeoutSec 5
    Write-Host "Backend: $($health.status) · BD conectada: $($health.database.connected)"
} catch {
    Write-Warning "No se pudo consultar el backend en $ApiUrl. Streamlit arrancara igual, pero el login fallara hasta que el backend este activo."
}

$env:SYMOS_API_URL = $ApiUrl

# Streamlit deduce el modo desarrollo cuando el paquete no esta en site-packages
# (aqui vive en .pylibs). Sin esto, rechaza --server.port y --server.address.
$env:STREAMLIT_GLOBAL_DEVELOPMENT_MODE = 'false'

$args = @(
    '-m', 'streamlit', 'run', $appFile,
    '--server.address', '127.0.0.1',
    '--server.port', "$Port",
    '--browser.gatherUsageStats', 'false'
)
if ($Headless) { $args += '--server.headless', 'true' }

Write-Host "Abra http://127.0.0.1:$Port en el navegador. Ctrl+C detiene el cliente."
& $python @args
