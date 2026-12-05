# Inicia la plataforma SYMOS (API + frontend compilado) en el puerto 8000.
#
# Uso:  powershell -ExecutionPolicy Bypass -File scripts\run_backend.ps1 [-Port 8000]

param(
    [int]$Port = 8000,
    [string]$BindHost = '127.0.0.1'
)

$ErrorActionPreference = 'Stop'

# Resuelve Python y las rutas del proyecto (ver scripts\_env.ps1).
. (Join-Path $PSScriptRoot '_env.ps1')

$python = $env:SYMOS_PYTHON
$backend = $SymosBackend

Push-Location $backend
try {
    Write-Host "SYMOS escuchando en http://${BindHost}:$Port  (API: /api/docs)"
    & $python -m uvicorn app.main:app --host $BindHost --port $Port --log-level info
} finally {
    Pop-Location
}
