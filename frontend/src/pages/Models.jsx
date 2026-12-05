import { useCallback, useEffect, useState } from 'react'
import { Brain, FlaskConical, Play, RefreshCw, TrendingUp } from 'lucide-react'
import { api } from '../lib/api'
import { formatNumber, percent } from '../lib/format'
import { useAuth } from '../lib/auth'
import {
  Badge,
  Callout,
  Card,
  FigureCard,
  PageHeader,
  SectionTitle,
  Spinner,
  Stat,
  StatusBadge,
  Tabs,
  useToast,
} from '../components/ui'

export default function Models() {
  const { hasPermission } = useAuth()
  const toast = useToast()
  const canTrain = hasPermission('ml:train')
  const canMaintain = hasPermission('maintenance:run')
  const [summary, setSummary] = useState(null)
  const [eda, setEda] = useState(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [tab, setTab] = useState('modelos')
  const [maintenance, setMaintenance] = useState(null)
  const [maintenanceResult, setMaintenanceResult] = useState(null)
  const [runningMaintenance, setRunningMaintenance] = useState(false)

  const loadMaintenance = useCallback(async () => {
    try {
      setMaintenance(await api.get('/maintenance/status'))
    } catch {
      setMaintenance(null)
    }
  }, [])

  const runMaintenance = async () => {
    setRunningMaintenance(true)
    try {
      const result = await api.post('/maintenance/run?stale_days=90&limit=200')
      setMaintenanceResult(result)
      toast.success(
        `Mantenimiento: ${result.plots_evaluated} lotes reevaluados, ${result.alerts_created} alertas nuevas, ${result.alerts_closed} cerradas`,
      )
      await loadMaintenance()
      load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo ejecutar el mantenimiento')
    } finally {
      setRunningMaintenance(false)
    }
  }

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [summaryData, edaData] = await Promise.all([
        api.get('/ml/summary'),
        api.get('/ml/eda').catch(() => null),
      ])
      setSummary(summaryData)
      setEda(edaData)
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar la información de modelos')
    } finally {
      setLoading(false)
    }
  }, [toast])

  useEffect(() => {
    load()
    loadMaintenance()
  }, [load, loadMaintenance])

  const train = async () => {
    setBusy(true)
    try {
      await api.post('/ml/train')
      toast.success('Entrenamiento iniciado en segundo plano. Recargue en unos minutos.')
    } catch (err) {
      toast.error(err.detail || 'No se pudo iniciar el entrenamiento')
    } finally {
      setBusy(false)
    }
  }

  if (loading && !summary) {
    return (
      <div className="flex items-center justify-center gap-2 py-24 text-sm text-slate-500">
        <Spinner /> Cargando modelos y métricas…
      </div>
    )
  }

  if (!summary?.available) {
    return (
      <div>
        <PageHeader icon={Brain} title="Modelos de inteligencia artificial" />
        <Card>
          <Callout tone="warning" title="No hay modelo activo">
            Ejecute el entrenamiento desde la API (<code>POST /api/ml/train</code>) o con
            <code> python -m app.ml.train</code>.
          </Callout>
        </Card>
      </div>
    )
  }

  const metrics = summary.selected_metrics || {}
  const models = summary.models || []

  return (
    <div>
      <PageHeader
        icon={Brain}
        title="Modelos de inteligencia artificial"
        subtitle="Cinco modelos evaluados con validación cruzada, métricas múltiples, pruebas estadísticas e interpretabilidad. Métricas demostrativas sobre etiquetas sintéticas."
        actions={
          canTrain ? (
            <button onClick={train} disabled={busy} className="btn-primary">
              {busy ? <Spinner className="text-white" /> : <Play className="h-4 w-4" />} Reentrenar modelos
            </button>
          ) : (
            <button onClick={load} className="btn-ghost">
              <RefreshCw className="h-4 w-4" /> Actualizar
            </button>
          )
        }
      />

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <Stat label="Accuracy" value={formatNumber(metrics.accuracy, 3)} icon={TrendingUp} />
        <Stat label="Precision" value={formatNumber(metrics.precision, 3)} />
        <Stat label="Recall" value={formatNumber(metrics.recall, 3)} />
        <Stat label="Specificity" value={formatNumber(metrics.specificity, 3)} />
        <Stat label="F1-score" value={formatNumber(metrics.f1, 3)} tone="brand" />
        <Stat label="ROC-AUC" value={formatNumber(metrics.roc_auc, 3)} tone="sky" />
      </div>

      <Tabs
        active={tab}
        onChange={setTab}
        tabs={[
          { value: 'modelos', label: 'Comparación de modelos' },
          { value: 'figuras', label: `Figuras (${(summary.figures || []).length})` },
          { value: 'eda', label: 'Análisis exploratorio' },
          { value: 'operacion', label: 'Operación y monitoreo' },
          { value: 'metodo', label: 'Metodología y limitaciones' },
        ]}
      />

      {tab === 'modelos' ? (
        <div className="space-y-4">
          <Card>
            <SectionTitle hint="Modelo integrado al servicio de predicción">
              Modelo seleccionado
            </SectionTitle>
            <div className="flex flex-wrap items-center gap-3">
              <Badge tone="green" className="px-3 py-1 text-sm">
                {summary.selected}
              </Badge>
              <Badge tone="slate">versión {summary.version}</Badge>
              <Badge tone="blue">objetivo: {summary.target}</Badge>
              <span className="text-xs text-slate-500">
                entrenado {summary.trained_at ? new Date(summary.trained_at).toLocaleString('es-PE') : '—'}
              </span>
            </div>
            <div className="mt-3 grid gap-2 text-xs sm:grid-cols-3">
              <div className="rounded-lg bg-slate-50 px-3 py-2">
                <p className="text-[10px] uppercase tracking-wide text-slate-400">Registros</p>
                <p className="font-semibold text-slate-800">{summary.dataset?.rows}</p>
              </div>
              <div className="rounded-lg bg-slate-50 px-3 py-2">
                <p className="text-[10px] uppercase tracking-wide text-slate-400">Variables</p>
                <p className="font-semibold text-slate-800">{summary.dataset?.features}</p>
              </div>
              <div className="rounded-lg bg-slate-50 px-3 py-2">
                <p className="text-[10px] uppercase tracking-wide text-slate-400">Tasa de positivos</p>
                <p className="font-semibold text-slate-800">
                  {percent((summary.dataset?.class_balance?.tasa_positivos || 0) * 100, 1)}
                </p>
              </div>
            </div>
          </Card>

          <Card>
            <SectionTitle hint="Orden por índice multicriterio (no solo accuracy)">
              Tabla comparativa de los cinco modelos
            </SectionTitle>
            <div className="table-wrap">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead className="bg-brand-50/70">
                  <tr>
                    {['Modelo', 'Familia', 'Acc.', 'Prec.', 'Recall', 'Espec.', 'F1', 'AUC', 'F1 CV', 'Tiempo', 'Índice'].map((header) => (
                      <th key={header} className="th">
                        {header}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {models.map((model) => (
                    <tr key={model.key} className={model.is_selected ? 'bg-brand-50/60' : 'bg-white'}>
                      <td className="td font-semibold text-brand-900">
                        {model.name}
                        {model.is_selected ? <Badge tone="green" className="ml-2">seleccionado</Badge> : null}
                      </td>
                      <td className="td text-xs capitalize">{model.family}</td>
                      <td className="td text-right tabular-nums">{formatNumber(model.metrics.accuracy, 3)}</td>
                      <td className="td text-right tabular-nums">{formatNumber(model.metrics.precision, 3)}</td>
                      <td className="td text-right tabular-nums">{formatNumber(model.metrics.recall, 3)}</td>
                      <td className="td text-right tabular-nums">{formatNumber(model.metrics.specificity, 3)}</td>
                      <td className="td text-right font-semibold tabular-nums">{formatNumber(model.metrics.f1, 3)}</td>
                      <td className="td text-right tabular-nums">{formatNumber(model.metrics.roc_auc, 3)}</td>
                      <td className="td text-right tabular-nums">
                        {formatNumber(model.cv_f1_mean, 3)} ± {formatNumber(model.cv_f1_std, 3)}
                      </td>
                      <td className="td text-right tabular-nums">{formatNumber(model.seconds, 1)} s</td>
                      <td className="td text-right font-bold tabular-nums">{formatNumber(model.selection_score, 4)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-3 text-[11px] leading-relaxed text-slate-500">
              {summary.selection?.criterion}
            </p>
          </Card>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <SectionTitle hint="Diseño de comparación sobre resultados emparejados">
                Validación estadística
              </SectionTitle>
              <ul className="space-y-2 text-xs text-slate-700">
                <li className="rounded-lg bg-slate-50 px-3 py-2">
                  <strong>Friedman</strong> sobre F1 de 5 particiones:{' '}
                  <span className="font-mono">
                    p = {summary.selection?.friedman_p_value ?? 'no calculable'}
                  </span>
                </li>
                {(summary.selection?.post_hoc || []).map((item) => (
                  <li key={item.comparison} className="rounded-lg bg-slate-50 px-3 py-2">
                    <strong>Wilcoxon</strong> · {item.comparison}: p ={' '}
                    <span className="font-mono">{item.p_value}</span>
                  </li>
                ))}
                <li className="rounded-lg bg-slate-50 px-3 py-2">
                  <strong>McNemar</strong> (dos mejores): b ={' '}
                  {summary.selection?.mcnemar_top2?.b}, c = {summary.selection?.mcnemar_top2?.c}, p ={' '}
                  <span className="font-mono">{summary.selection?.mcnemar_top2?.p_value}</span>
                </li>
              </ul>
              <p className="mt-2 text-[11px] text-slate-500">
                Las pruebas se aplican solo cuando el diseño lo justifica; los valores p deben
                interpretarse con cautela por el tamaño muestral reducido de los datos semilla.
              </p>
            </Card>

            <Card>
              <SectionTitle hint="Falsos positivos y negativos por modelo">
                Errores y utilidad operativa
              </SectionTitle>
              <table className="min-w-full text-sm">
                <thead>
                  <tr>
                    <th className="th">Modelo</th>
                    <th className="th text-right">Falsos positivos</th>
                    <th className="th text-right">Falsos negativos</th>
                    <th className="th text-right">IC95 F1</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {models.map((model) => (
                    <tr key={model.key}>
                      <td className="td text-xs">{model.name}</td>
                      <td className="td text-right tabular-nums">{model.false_positives}</td>
                      <td className="td text-right tabular-nums">{model.false_negatives}</td>
                      <td className="td text-right font-mono text-[11px]">
                        [{model.ci?.f1_ci95?.join(', ')}]
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="mt-2 text-[11px] leading-relaxed text-slate-500">
                En este problema los falsos negativos son más costosos: un registro inconsistente no
                detectado pasa la verificación. Por eso el índice pondera recall además de F1 y AUC.
              </p>
            </Card>
          </div>
        </div>
      ) : null}

      {tab === 'figuras' ? (
        <div className="grid gap-4 md:grid-cols-2">
          {(summary.figures || []).map((figure) => (
            <FigureCard key={figure.id} figure={figure} source="SYMOS · entrenamiento sobre datos demostrativos" />
          ))}
          {!(summary.figures || []).length ? (
            <Card>
              <p className="text-sm text-slate-500">No hay figuras registradas. Ejecute el entrenamiento.</p>
            </Card>
          ) : null}
        </div>
      ) : null}

      {tab === 'eda' ? (
        <Card>
          <SectionTitle hint={eda ? `${eda.rows} lotes · ${eda.features} variables` : ''}>
            Estadística descriptiva de las variables
          </SectionTitle>
          {eda ? (
            <>
              <div className="max-h-[28rem] overflow-auto">
                <table className="min-w-full text-xs">
                  <thead className="sticky top-0 bg-brand-50">
                    <tr>
                      <th className="th">Variable</th>
                      <th className="th text-right">Media</th>
                      <th className="th text-right">Desv.</th>
                      <th className="th text-right">Mín.</th>
                      <th className="th text-right">Máx.</th>
                      <th className="th text-right">Faltantes</th>
                      <th className="th text-right">Atípicos (IQR)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {Object.entries(eda.statistics).map(([name, stats]) => (
                      <tr key={name}>
                        <td className="td text-[11px]">{eda.feature_metadata?.[name]?.label || name}</td>
                        <td className="td text-right tabular-nums">{formatNumber(stats.mean, 2)}</td>
                        <td className="td text-right tabular-nums">{formatNumber(stats.std, 2)}</td>
                        <td className="td text-right tabular-nums">{formatNumber(stats.min, 2)}</td>
                        <td className="td text-right tabular-nums">{formatNumber(stats.max, 2)}</td>
                        <td className="td text-right tabular-nums">{stats.missing}</td>
                        <td className="td text-right tabular-nums">{stats.outliers_iqr}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="mt-4">
                <SectionTitle hint="Frecuencia de reglas deterministas de auditoría">Banderas de consistencia</SectionTitle>
                <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                  {Object.entries(eda.rule_flag_frequency).map(([flag, count]) => (
                    <li key={flag} className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-1.5 text-xs">
                      <span className="text-slate-600">{flag.replaceAll('_', ' ')}</span>
                      <span className="font-semibold tabular-nums text-brand-800">{count}</span>
                    </li>
                  ))}
                </ul>
              </div>
              <div className="mt-3">
                <Callout tone="info">{eda.note}</Callout>
              </div>
            </>
          ) : (
            <p className="text-sm text-slate-500">EDA no disponible.</p>
          )}
        </Card>
      ) : null}

      {tab === 'operacion' ? (
        <div className="space-y-4">
          <Card>
            <SectionTitle hint="Estado de actualización de los datos derivados">
              Monitoreo del modelo y de las evaluaciones
            </SectionTitle>
            {maintenance ? (
              <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
                <Stat label="Lotes registrados" value={formatNumber(maintenance.plots_total)} />
                <Stat label="Lotes evaluados" value={formatNumber(maintenance.plots_evaluated)} tone="brand" />
                <Stat label="Sin evaluación" value={formatNumber(maintenance.plots_without_assessment)} tone="amber" />
                <Stat label="Antigüedad media" value={`${formatNumber(maintenance.average_age_days, 1)} días`} />
                <Stat
                  label="Evaluación más antigua"
                  value={maintenance.oldest_assessment_days === null ? '—' : `${maintenance.oldest_assessment_days} días`}
                  tone="red"
                />
                <Stat label="Alertas abiertas" value={formatNumber(maintenance.open_alerts)} tone="amber" />
              </div>
            ) : (
              <p className="text-sm text-slate-500">No se pudo obtener el estado de mantenimiento.</p>
            )}

            <div className="mt-4 flex flex-wrap items-center gap-2">
              <button
                onClick={runMaintenance}
                disabled={runningMaintenance || !canMaintain}
                className="btn-primary"
                title={canMaintain ? 'Recalcula trazabilidad, reevalúa lotes vencidos y actualiza alertas' : 'Requiere permiso de mantenimiento'}
              >
                {runningMaintenance ? <Spinner className="text-white" /> : <RefreshCw className="h-4 w-4" />}
                Ejecutar mantenimiento ahora
              </button>
              <span className="text-[11px] text-slate-500">
                Recomendado cada 90 días ({maintenance?.recommended_review_days || 90} días de vigencia).
              </span>
            </div>

            {maintenanceResult ? (
              <div className="mt-3 rounded-lg bg-brand-50 px-3 py-2 text-xs text-brand-900">
                <p>
                  <strong>Trazabilidad recalculada:</strong> {maintenanceResult.traceability_updated} lotes ·
                  <strong> reevaluados:</strong> {maintenanceResult.plots_evaluated} ·
                  <strong> alertas nuevas:</strong> {maintenanceResult.alerts_created} ·
                  <strong> alertas cerradas:</strong> {maintenanceResult.alerts_closed} ·
                  <strong> duración:</strong> {maintenanceResult.details?.duration_seconds}s
                </p>
                <p className="mt-1 text-[11px] text-brand-800">
                  Ejecutado {new Date(maintenanceResult.finished_at).toLocaleString('es-PE')}
                </p>
              </div>
            ) : null}
          </Card>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <SectionTitle hint="Qué hace el mantenimiento">Actualización de datos derivados</SectionTitle>
              <ol className="list-decimal space-y-1.5 pl-5 text-sm text-slate-700">
                <li>Recalcula el estado de trazabilidad de todos los lotes.</li>
                <li>Reevalúa los lotes cuya última evaluación de riesgo supera la vigencia (90 días).</li>
                <li>Genera alertas nuevas sin duplicar las que siguen abiertas.</li>
                <li>Cierra las alertas de riesgo que la evaluación más reciente ya no sostiene.</li>
                <li>Registra el resultado en la bitácora de auditoría.</li>
              </ol>
            </Card>
            <Card>
              <SectionTitle hint="Automatización sugerida">Programación y respaldo</SectionTitle>
              <p className="text-sm leading-relaxed text-slate-700">
                El mantenimiento puede programarse con el Programador de tareas de Windows llamando a
                <code className="mx-1 rounded bg-slate-100 px-1">scripts\maintenance.ps1</code>, y el
                respaldo de base y artefactos con
                <code className="mx-1 rounded bg-slate-100 px-1">scripts\backup.ps1</code>.
              </p>
              <div className="mt-3">
                <Callout tone="info" title="Monitoreo">
                  <code>GET /api/health</code> informa el estado de la base y del modelo activo;
                  <code> GET /api/audit/verify</code> comprueba la integridad de la bitácora.
                </Callout>
              </div>
            </Card>
          </div>
        </div>
      ) : null}

      {tab === 'metodo' ? (
        <div className="space-y-4">
          <Card>
            <SectionTitle>Metodología aplicada (CRISP-DM)</SectionTitle>
            <ol className="list-decimal space-y-2 pl-5 text-sm leading-relaxed text-slate-700">
              <li>
                <strong>Comprensión del negocio:</strong> detección de inconsistencias de trazabilidad
                y estimación de riesgo ambiental en cadenas agroproductivas (PRJ-12).
              </li>
              <li>
                <strong>Comprensión de los datos:</strong> EDA con estadística descriptiva,
                distribuciones, faltantes, atípicos por IQR y correlaciones de Spearman.
              </li>
              <li>
                <strong>Preparación:</strong> un único constructor de características compartido entre
                entrenamiento y servicio (evita fuga de información y training/serving skew), imputación
                por mediana y escalado solo donde corresponde.
              </li>
              <li>
                <strong>Modelado:</strong> Random Forest, XGBoost, Isolation Forest y dos híbridos
                (RF + score de anomalías; XGBoost + variables geoespaciales derivadas), con búsqueda
                aleatoria de hiperparámetros y validación cruzada estratificada de 5 particiones.
              </li>
              <li>
                <strong>Evaluación:</strong> matriz de confusión, accuracy, precisión, recall,
                especificidad, F1, ROC-AUC y precisión media; intervalos bootstrap; McNemar; Friedman
                y post hoc de Wilcoxon sobre F1 de las particiones.
              </li>
              <li>
                <strong>Despliegue:</strong> el modelo seleccionado se serializa con su versión,
                fecha de entrenamiento, métricas y dataset, y se sirve desde la API con explicaciones
                locales por registro.
              </li>
            </ol>
          </Card>

          <Card>
            <SectionTitle>Selección del modelo</SectionTitle>
            <p className="text-sm leading-relaxed text-slate-700">{summary.selection?.criterion}</p>
            <ul className="mt-2 space-y-1 text-sm text-slate-700">
              {(summary.selection?.ranking || []).map((item) => (
                <li key={item.key} className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-1.5">
                  <span>{item.label}</span>
                  <span className="font-mono text-xs">{formatNumber(item.selection_score, 4)}</span>
                </li>
              ))}
            </ul>
          </Card>

          <Callout tone="warning" title="Limitaciones declaradas">
            {summary.limitations}
          </Callout>
          <Callout tone="info" title="Sobre las etiquetas">
            {summary.dataset?.label_generation}
          </Callout>
        </div>
      ) : null}
    </div>
  )
}
