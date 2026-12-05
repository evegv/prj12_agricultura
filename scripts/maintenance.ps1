# Mantenimiento programable de SYMOS (trazabilidad, reevaluación de riesgos y alertas).
#
# Uso manual:   powershell -ExecutionPolicy Bypass -File scripts\maintenance.ps1
# Programado:   Programador de tareas de Windows -> diario 02:00
#               Acción: powershell -ExecutionPolicy Bypass -File "<ruta del repo>\scripts\maintenance.ps1"

param(
    [int]$StaleDays = 90,
    [int]$Limit = 200
)

$ErrorActionPreference = 'Stop'

# Resuelve Python y las rutas del proyecto (ver scripts\_env.ps1).
. (Join-Path $PSScriptRoot '_env.ps1')

$python = $env:SYMOS_PYTHON
$backend = $SymosBackend

Push-Location $backend
try {
    & $python -m app.cli maintenance --stale-days $StaleDays --limit $Limit
    if ($LASTEXITCODE -ne 0) { throw "Mantenimiento falló con código $LASTEXITCODE" }
    & $python -m app.cli verify-audit
} finally {
    Pop-Location
}
