# Prepara la base de datos de SYMOS: crea rol/base si faltan, siembra los datos
# semilla y entrena los cinco modelos de IA.
#
# Uso:  powershell -ExecutionPolicy Bypass -File scripts\init_db.ps1 [-Force]

param(
    [switch]$Force
)

$ErrorActionPreference = 'Stop'

# Resuelve Python y las rutas del proyecto (ver scripts\_env.ps1).
. (Join-Path $PSScriptRoot '_env.ps1')

$python = $env:SYMOS_PYTHON
$backend = $SymosBackend
$root = $SymosRoot

Push-Location $backend
try {
    Write-Host '== Rol y base de datos =='
    & $python (Join-Path $root 'tools\setup_pg.py')
    if ($LASTEXITCODE -ne 0) { throw "No se pudo preparar PostgreSQL (código $LASTEXITCODE)" }

    Write-Host '== Datos semilla =='
    if ($Force) { & $python -m app.seed_demo --force } else { & $python -m app.seed_demo }
    if ($LASTEXITCODE -ne 0) { throw "Falló el sembrado de datos (código $LASTEXITCODE)" }

    Write-Host '== Entrenamiento de modelos =='
    & $python -m app.ml.train
    if ($LASTEXITCODE -ne 0) { throw "Falló el entrenamiento (código $LASTEXITCODE)" }

    Write-Host ''
    Write-Host 'Listo. Inicie la plataforma con: powershell -ExecutionPolicy Bypass -File scripts\run_backend.ps1'
} finally {
    Pop-Location
}
