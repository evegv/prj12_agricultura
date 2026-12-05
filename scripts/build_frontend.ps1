# Construye el frontend de SYMOS sin invocar scripts de pnpm.
#
# Motivo: el sandbox de este equipo deniega los procesos hijos con tuberías
# (spawn EPERM), que es el mecanismo que usan Vite y los scripts de pnpm. Aquí se
# invoca el binario nativo de esbuild y el CLI de Tailwind directamente.
#
# Uso:  powershell -ExecutionPolicy Bypass -File scripts/build_frontend.ps1
#       (o ejecutar el mismo comando desde la carpeta frontend)

$ErrorActionPreference = 'Stop'

# Resuelve Node.js y las rutas del proyecto (ver scripts\_env.ps1).
. (Join-Path $PSScriptRoot '_env.ps1')

$frontend = $SymosFrontend
$dist = Join-Path $frontend 'dist'
$assets = Join-Path $dist 'assets'

$node = $env:SYMOS_NODE
if (-not $node) {
    throw 'No se encontró Node.js. Instálelo o defina $env:SYMOS_NODE con la ruta al ejecutable.'
}

$esbuild = Join-Path $frontend 'node_modules\@esbuild\win32-x64\esbuild.exe'
$tailwind = Join-Path $frontend 'node_modules\tailwindcss\lib\cli.js'

New-Item -ItemType Directory -Force -Path $assets | Out-Null

Push-Location $frontend
try {
    Write-Host '== Tailwind CSS =='
    & $node $tailwind -i 'src/index.css' -o 'dist/assets/tailwind.css' --minify
    if ($LASTEXITCODE -ne 0) { throw "Tailwind falló con código $LASTEXITCODE" }

    Write-Host '== Bundle JS =='
    & $esbuild 'src/main.jsx' --bundle --minify --jsx=automatic --format=esm --target=es2020 `
        --outfile='dist/assets/bundle.js' --loader:.png=file --loader:.svg=file
    if ($LASTEXITCODE -ne 0) { throw "esbuild falló con código $LASTEXITCODE" }
} finally {
    Pop-Location
}

Copy-Item -LiteralPath (Join-Path $frontend 'index.html') -Destination (Join-Path $dist 'index.html') -Force
Copy-Item -LiteralPath (Join-Path $frontend 'public\favicon.svg') -Destination (Join-Path $dist 'favicon.svg') -Force

Write-Host '== Resultado =='
Get-ChildItem $dist -Recurse -File | Select-Object FullName, Length | Format-Table -AutoSize
