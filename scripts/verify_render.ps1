# Verifica el render de todos los módulos del SPA sin navegador y guarda la evidencia.
#
# Uso:
#   powershell -ExecutionPolicy Bypass -File scripts\verify_render.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\verify_render.ps1 -BaseUrl http://127.0.0.1:8001
#
# Cada módulo se abre con el bundle real (frontend\dist\assets\bundle.js) dentro de
# jsdom, autenticado con un token real obtenido de la API, y se comprueba que la
# vista monta su título. El resultado de cada módulo se guarda en
# docs\capturas\render\<módulo>.txt como evidencia reproducible.

param(
    [string]$BaseUrl = 'http://127.0.0.1:8000',
    [string]$OutDir = ''
)

$ErrorActionPreference = 'Stop'

# Resuelve Node.js y las rutas del proyecto (ver scripts\_env.ps1).
. (Join-Path $PSScriptRoot '_env.ps1')

$node = $env:SYMOS_NODE
if (-not $node) { throw 'No se encontró Node.js. Instálelo o defina $env:SYMOS_NODE.' }
if (-not $OutDir) { $OutDir = Join-Path $SymosRoot 'docs\capturas\render' }
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$consoleEncoding = [Console]::OutputEncoding
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
try {
    Write-Host "== Autenticación en $BaseUrl =="
    $body = @{ email = 'admin@symos.pe'; password = 'Symos.Admin2025' } | ConvertTo-Json
    $session = Invoke-RestMethod -Method Post -Uri "$BaseUrl/api/auth/login" -Body $body -ContentType 'application/json'
    $token = $session.access_token
    if (-not $token) { throw 'La autenticación no devolvió un token.' }
    Write-Host "   rol: $($session.user.role.code)"

    # El título esperado evita acentos para que la comprobación no dependa de la
    # codificación de la consola; el texto completo queda en el archivo de evidencia.
    $headers = @{ Authorization = "Bearer $token" }
    $xaiId = 1
    try {
        $xaiList = Invoke-RestMethod -Uri "$BaseUrl/api/xai/explanations?page_size=1" -Headers $headers
        if ($xaiList.items.Count -gt 0) { $xaiId = $xaiList.items[0].id }
    } catch {
        Write-Host "   aviso: no se pudo obtener una explicación XAI; se usará la ruta /xai" -ForegroundColor Yellow
    }

    $rptId = 0
    try {
        $rptList = Invoke-RestMethod -Uri "$BaseUrl/api/reports-center?page_size=1" -Headers $headers
        if ($rptList.items.Count -gt 0) { $rptId = $rptList.items[0].id }
    } catch {
        Write-Host "   aviso: no se pudo obtener un reporte; se usará la ruta /reportes" -ForegroundColor Yellow
    }

    $infId = 0
    try {
        $infList = Invoke-RestMethod -Uri "$BaseUrl/api/inference?page_size=1" -Headers $headers
        if ($infList.items.Count -gt 0) { $infId = $infList.items[0].id }
    } catch {
        Write-Host "   aviso: no se pudo obtener una inferencia; se usara la ruta /inferencia" -ForegroundColor Yellow
    }

    $optunaId = 0
    try {
        $optunaList = Invoke-RestMethod -Uri "$BaseUrl/api/optuna/studies?page_size=1" -Headers $headers
        if ($optunaList.items.Count -gt 0) { $optunaId = $optunaList.items[0].id }
    } catch {
        Write-Host "   aviso: no se pudo obtener un estudio; se usara la ruta /optuna" -ForegroundColor Yellow
    }

    $modules = @(
        @{ name = 'panel-principal';   route = '/';            expect = 'Panel principal' },
        @{ name = 'mapa';              route = '/mapa';        expect = 'Mapa geoespacial' },
        @{ name = 'productores';       route = '/productores'; expect = 'Productores' },
        @{ name = 'unidades';          route = '/unidades';    expect = 'Unidades productivas' },
        @{ name = 'lotes';             route = '/lotes';       expect = 'Lotes agr' },
        @{ name = 'trazabilidad';      route = '/trazabilidad'; expect = 'Trazabilidad de la cadena' },
        @{ name = 'documentos';        route = '/documentos';  expect = 'documental' },
        @{ name = 'riesgos';           route = '/riesgos';     expect = 'riesgos ambientales' },
        @{ name = 'alertas';           route = '/alertas';     expect = 'Alertas generadas por IA' },
        @{ name = 'modelos';           route = '/modelos';     expect = 'Modelos de inteligencia artificial' },
        @{ name = 'reportes';          route = '/reportes';    expect = 'Reportes' },
        @{ name = 'auditoria';         route = '/auditoria';   expect = 'Auditor' },
        @{ name = 'usuarios';          route = '/usuarios';    expect = 'Usuarios, roles y permisos' },
        @{ name = 'fuentes-de-datos';  route = '/datos';       expect = 'Fuentes de datos' },
        @{ name = 'fase1-explorador';  route = '/imagenes';    expect = 'Total de im' },
        @{ name = 'fase1-datasets';    route = '/imagenes/datasets';    expect = 'Importar im' },
        @{ name = 'fase1-metadatos';   route = '/imagenes/metadatos';   expect = 'Completitud' },
        @{ name = 'fase1-validacion';  route = '/imagenes/validacion';  expect = 'Registros evaluados' },
        @{ name = 'fase1-estadistica'; route = '/imagenes/estadistica'; expect = 'Registros analizados' },
        @{ name = 'prj12-fuentes-oficiales'; route = '/imagenes/datasets'; expect = 'FUENTES DE DATOS OFICIALES' },
        @{ name = 'fase2-entrenamiento'; route = '/entrenamiento';    expect = 'PyTorch' },
        @{ name = 'fase2-monitoreo';   route = '/entrenamiento/5';    expect = 'Fold externo' },
        @{ name = 'fase2-experimentos'; route = '/experimentos';      expect = 'Experimentos registrados' },
        @{ name = 'fase3-evaluacion';  route = '/evaluacion';         expect = 'Evaluación y validación estadística' },
        @{ name = 'fase3-detalle';     route = '/evaluacion/3';       expect = 'evaluación comparativa' },
        @{ name = 'fase4-explicabilidad'; route = '/xai';             expect = 'Explicabilidad e interpretabilidad' },
        @{ name = 'fase4-dashboard';   route = '/xai/panel';          expect = 'Dashboard de explicabilidad' },
        @{ name = 'fase4-visor';       route = "/xai/$xaiId";         expect = 'Grad-CAM++' },
        @{ name = 'fase5-reportes';    route = '/informes';            expect = 'reportes cient' },
        @{ name = 'fase5-dashboard';   route = '/informes/panel';      expect = 'Dashboard de reportes' },
        @{ name = 'fase5-informe';     route = "/informes/$rptId";     expect = 'Informe' },
        @{ name = 'fase6-inferencia';  route = '/inferencia';          expect = 'severidad' },
        @{ name = 'fase6-dashboard';   route = '/inferencia/panel';    expect = 'Dashboard de inferencia' },
        @{ name = 'fase6-ficha';       route = "/inferencia/$infId";   expect = 'Severidad' },
        @{ name = 'fase7-optuna';      route = '/optuna';             expect = 'Optuna' },
        @{ name = 'fase7-estudio';     route = "/optuna/$optunaId";    expect = 'Monitoreo' }
    )

    $check = Join-Path $SymosRoot 'frontend\checks\render_check.mjs'
    $failed = 0
    foreach ($module in $modules) {
        Write-Host "== $($module.name) ($($module.route)) =="
        $output = & $node $check "--route=$($module.route)" "--token=$token" "--expect=$($module.expect)" 2>&1
        $code = $LASTEXITCODE
        $target = Join-Path $OutDir "$($module.name).txt"
        $header = @(
            "Módulo: $($module.name)",
            "Ruta: $($module.route)",
            "Verificación: $($module.expect)",
            "Fecha: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')",
            "Comando: node frontend/checks/render_check.mjs --route=$($module.route) --expect=$($module.expect)",
            ''
        )
        Set-Content -LiteralPath $target -Value ($header + $output) -Encoding UTF8
        if ($code -ne 0) { $failed++ }
        Write-Host ("   {0} -> {1}" -f $(if ($code -eq 0) { 'OK' } else { 'FALLÓ' }), $target)
    }

    Write-Host ''
    Write-Host ("Módulos verificados: {0} · fallidos: {1}" -f $modules.Count, $failed)
    if ($failed -gt 0) { exit 1 }
}
finally {
    [Console]::OutputEncoding = $consoleEncoding
}
