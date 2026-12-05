# Resolvedor de intérpretes de SYMOS.
#
# Se importa por dot-sourcing desde el resto de scripts del proyecto:
#
#     . (Join-Path $PSScriptRoot '_env.ps1')
#
# Deja disponibles estas variables:
#
#     $SymosRoot      raíz del repositorio
#     $SymosBackend   carpeta backend
#     $SymosLibs      dependencias de Python instaladas en el workspace (.pylibs)
#     $SymosFrontend  carpeta frontend
#     $env:SYMOS_PYTHON   intérprete de Python 3.12 validado
#     $env:SYMOS_NODE     ejecutable de Node.js validado
#
# Por qué existe: las dependencias se instalaron como wheels cp312 en .pylibs, así
# que un Python de otra versión falla al importarlas, y las rutas absolutas de un
# equipo concreto no son reproducibles. En su lugar se prueban candidatos en orden
# y se usa el primero que resuelve las importaciones reales del proyecto.
#
# Para imponer un intérprete concreto antes de llamar a cualquier script:
#
#     $env:SYMOS_PYTHON = 'C:\ruta\a\python.exe'
#     $env:SYMOS_NODE   = 'C:\ruta\a\node.exe'

$SymosRoot = Split-Path -Parent $PSScriptRoot
$SymosBackend = Join-Path $SymosRoot 'backend'
$SymosLibs = Join-Path $SymosRoot '.pylibs'
$SymosFrontend = Join-Path $SymosRoot 'frontend'

$env:PYTHONPATH = "$SymosLibs;$SymosBackend"
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
$env:MPLBACKEND = 'Agg'

function Get-SymosPythonCandidate {
    $candidates = @()
    if ($env:SYMOS_PYTHON) { $candidates += $env:SYMOS_PYTHON }
    if ($env:DSH_HOME) {
        $candidates += (Join-Path $env:DSH_HOME 'dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe')
    }
    if ($env:USERPROFILE) {
        $candidates += (Join-Path $env:USERPROFILE '.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe')
    }
    foreach ($base in @($env:LOCALAPPDATA, $env:ProgramFiles, ${env:ProgramFiles(x86)})) {
        if ($base) { $candidates += (Join-Path $base 'Programs\Python\Python312\python.exe') }
    }
    $onPath = Get-Command python -ErrorAction SilentlyContinue
    if ($onPath) { $candidates += $onPath.Source }
    return $candidates | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -Unique
}

function Resolve-SymosPython {
    if ($env:SYMOS_PYTHON -and (Test-Path -LiteralPath $env:SYMOS_PYTHON)) { return $env:SYMOS_PYTHON }

    # El intérprete debe ser 3.12 y poder importar las dependencias del proyecto.
    # La comprobación no imprime nada: se decide por el código de salida.
    $probe = 'import sys; assert sys.version_info[:2] == (3, 12), sys.version; import numpy, pandas, fastapi, sqlalchemy'
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        foreach ($candidate in Get-SymosPythonCandidate) {
            $null = & $candidate -c $probe 2>&1
            if ($LASTEXITCODE -eq 0) { return $candidate }
        }
    } finally {
        $ErrorActionPreference = $previous
    }
    throw @"
No se encontró un intérprete de Python 3.12 con las dependencias del proyecto.

Instale las dependencias con:
    python tools\install_wheels.py --target .pylibs

o indique el intérprete de forma explícita:
    `$env:SYMOS_PYTHON = 'C:\ruta\a\python.exe'

Candidatos probados:
$((Get-SymosPythonCandidate) -join "`n")
"@
}

function Resolve-SymosNode {
    if ($env:SYMOS_NODE -and (Test-Path -LiteralPath $env:SYMOS_NODE)) { return $env:SYMOS_NODE }

    $candidates = @()
    if ($env:DSH_HOME) {
        $candidates += (Join-Path $env:DSH_HOME 'dsh-runtimes\dsh-primary-runtime\dependencies\node\bin\node.exe')
    }
    if ($env:USERPROFILE) {
        $candidates += (Join-Path $env:USERPROFILE '.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\node\bin\node.exe')
    }
    $onPath = Get-Command node -ErrorAction SilentlyContinue
    if ($onPath) { $candidates += $onPath.Source }

    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path -LiteralPath $candidate)) { return $candidate }
    }
    # No es un error aquí: Node.js solo lo necesitan el build del frontend y las
    # verificaciones de render. Cada script que lo use lo exige por su cuenta.
    return $null
}

$env:SYMOS_PYTHON = Resolve-SymosPython
$SymosNodePath = Resolve-SymosNode
if ($SymosNodePath) { $env:SYMOS_NODE = $SymosNodePath }
