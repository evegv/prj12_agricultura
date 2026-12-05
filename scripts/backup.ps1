# Respaldo de SYMOS: base de datos PostgreSQL + artefactos de IA + evidencias.
#
# Uso:  powershell -ExecutionPolicy Bypass -File scripts\backup.ps1 [-Keep 14]
# Salida: backups\symos-AAAAMMDD-HHMMSS\ (dump.sql, artefactos.zip, LEEME.txt)

param(
    [int]$Keep = 14
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$target = Join-Path $root "backups\symos-$stamp"
New-Item -ItemType Directory -Force -Path $target | Out-Null

$pgDump = 'C:\Program Files\PostgreSQL\16\bin\pg_dump.exe'
if (-not (Test-Path $pgDump)) {
    $pgDump = (Get-Command pg_dump -ErrorAction SilentlyContinue).Source
}
if (-not $pgDump) { throw 'No se encontró pg_dump. Ajuste la ruta en este script.' }

$dumpFile = Join-Path $target 'dump.sql'
Write-Host "== Base de datos -> $dumpFile =="
$env:PGPASSWORD = 'symos'
& $pgDump -w -h 127.0.0.1 -p 5432 -U symos -d symos --no-owner --no-privileges --file $dumpFile
if ($LASTEXITCODE -ne 0) { throw "pg_dump falló con código $LASTEXITCODE" }

Write-Host '== Artefactos de IA, reportes y evidencias =='
$zip = Join-Path $target 'artefactos.zip'
$items = @(
    (Join-Path $root 'backend\ml_artifacts'),
    (Join-Path $root 'backend\static\figures'),
    (Join-Path $root 'backend\static\reports'),
    (Join-Path $root 'backend\uploads')
) | Where-Object { Test-Path $_ }
Compress-Archive -Path $items -DestinationPath $zip -CompressionLevel Optimal

$readme = @"
Respaldo SYMOS generado el $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')

Contenido:
  - dump.sql        Volcado lógico de PostgreSQL (esquema + datos)
  - artefactos.zip  Modelo activo, métricas, figuras, reportes y evidencias

Restauración:
  1) Crear la base vacía:
     psql -U postgres -c "CREATE ROLE symos LOGIN PASSWORD 'symos' CREATEDB;"
     psql -U postgres -c "CREATE DATABASE symos OWNER symos ENCODING 'UTF8';"
  2) Restaurar el volcado:
     `$env:PGPASSWORD='symos'
     psql -U symos -h 127.0.0.1 -d symos -f dump.sql
  3) Descomprimir artefactos.zip sobre $root\backend (respetando las carpetas).
  4) Verificar:
     python -m app.cli status
     python -m app.cli verify-audit
"@
Set-Content -LiteralPath (Join-Path $target 'LEEME.txt') -Value $readme -Encoding UTF8

Write-Host '== Depuración de respaldos antiguos =='
Get-ChildItem (Join-Path $root 'backups') -Directory |
    Sort-Object Name -Descending |
    Select-Object -Skip $Keep |
    ForEach-Object { Remove-Item $_.FullName -Recurse -Force; Write-Host "eliminado $($_.Name)" }

$size = (Get-ChildItem $target -Recurse -File | Measure-Object Length -Sum).Sum / 1MB
Write-Host ("Respaldo listo en {0} ({1:N1} MB)" -f $target, $size)
