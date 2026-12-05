import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  ArrowLeft,
  BarChart3,
  Download,
  FlaskConical,
  Grid3x3,
  Lightbulb,
  LineChart as LineChartIcon,
  Save,
  ScanEye,
  Sparkles,
  Target,
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api, downloadBlob } from '../../lib/api'
import {
  Badge,
  Callout,
  Card,
  EmptyState,
  Field,
  Modal,
  PageHeader,
  SectionTitle,
  Select,
  Spinner,
  Stat,
  Tabs,
  useToast,
} from '../../components/ui'
import { formatNumber } from '../fase1/shared'

const SERIES = ['#1a3d2b', '#2d6a4f', '#58a377', '#8bc3a0', '#c97b4a', '#d69e2e', '#2b6cb0', '#6b7280']
const TOOLTIP = { contentStyle: { borderRadius: 10, border: '1px solid #d8e2dc', fontSize: 12 } }

const CORE_METRICS = [
  ['accuracy', 'Accuracy'],
  ['precision_macro', 'Precisión macro'],
  ['recall_macro', 'Recall macro'],
  ['f1_macro', 'F1 macro'],
  ['balanced_accuracy', 'Balanced accuracy'],
  ['roc_auc_ovr', 'ROC-AUC'],
  ['pr_auc_macro', 'PR-AUC'],
  ['kappa', "Cohen's kappa"],
  ['mcc', 'MCC'],
  ['log_loss', 'Log loss'],
  ['brier', 'Brier'],
  ['specificity', 'Especificidad'],
]

const WEIGHT_FIELDS = [
  ['f1_macro', 'F1 macro'],
  ['balanced_accuracy', 'Balanced accuracy'],
  ['roc_auc_ovr', 'ROC-AUC'],
  ['pr_auc_macro', 'PR-AUC'],
  ['stability', 'Estabilidad'],
  ['speed', 'Velocidad'],
  ['size', 'Tamaño'],
  ['interpretability', 'Interpretabilidad'],
]

export default function EvaluationDetail() {
  const { id } = useParams()
  const toast = useToast()
  const [tab, setTab] = useState('resumen')
  const [dashboard, setDashboard] = useState(null)
  const [results, setResults] = useState(null)
  const [statistics, setStatistics] = useState(null)
  const [loading, setLoading] = useState(true)
  const [modelIndex, setModelIndex] = useState(0)
  const [normalized, setNormalized] = useState(false)
  const [cell, setCell] = useState(null)
  const [errors, setErrors] = useState(null)
  const [weights, setWeights] = useState(Object.fromEntries(WEIGHT_FIELDS.map(([key]) => [key, key === 'f1_macro' ? 0.3 : 0.1])))
  const [ranking, setRanking] = useState(null)
  const [explanations, setExplanations] = useState([])
  const [explainForm, setExplainForm] = useState({ experiment_id: '', image_uid: '', method: 'grad_cam' })
  const [explaining, setExplaining] = useState(false)
  const [explanation, setExplanation] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [dash, res, stats] = await Promise.all([
        api.get(`/evaluation/runs/${id}`),
        api.get(`/evaluation/runs/${id}/results`),
        api.get(`/evaluation/runs/${id}/statistics`),
      ])
      setDashboard(dash)
      setResults(res)
      setStatistics(stats)
      setRanking(dash.ranking)
      if (dash.table.length) {
        setExplainForm((current) => ({
          ...current,
          experiment_id: current.experiment_id || dash.table[0].experiment_id,
        }))
      }
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar la evaluación')
    } finally {
      setLoading(false)
    }
  }, [id, toast])

  useEffect(() => { load() }, [load])

  const loadExplanations = async () => {
    try {
      const data = await api.get(`/evaluation/runs/${id}/explanations`)
      setExplanations(data.items)
    } catch (err) {
      toast.error(err.detail || 'No se pudieron cargar las explicaciones')
    }
  }

  useEffect(() => {
    if (tab === 'xai') loadExplanations()
  }, [tab]) // eslint-disable-line react-hooks/exhaustive-deps

  const model = results?.models?.[modelIndex] || null
  const labels = results?.classes || []

  const openCell = async (real, predicted) => {
    if (!model) return
    setCell({ real, predicted })
    setErrors(null)
    try {
      const data = await api.get(`/evaluation/runs/${id}/errors`, {
        experiment_id: model.experiment_id,
        real,
        predicted,
        limit: 60,
      })
      setErrors(data)
    } catch (err) {
      toast.error(err.detail || 'No se pudieron cargar los errores')
    }
  }

  const recalcRanking = async () => {
    try {
      const data = await api.get(`/evaluation/runs/${id}/ranking`, Object.fromEntries(
        WEIGHT_FIELDS.map(([key]) => [
          key === 'f1_macro' ? 'w_f1'
            : key === 'balanced_accuracy' ? 'w_balanced'
            : key === 'roc_auc_ovr' ? 'w_auc'
            : key === 'pr_auc_macro' ? 'w_pr'
            : key === 'stability' ? 'w_stability'
            : key === 'speed' ? 'w_speed'
            : key === 'size' ? 'w_size' : 'w_interp',
          weights[key],
        ]),
      ))
      setRanking(data.items.map((item) => ({ ...item, justification: '', conditions: '', statistical_evidence: '' })))
      toast.success('Ranking recalculado con las ponderaciones indicadas')
    } catch (err) {
      toast.error(err.detail || 'No se pudo recalcular')
    }
  }

  const saveSelection = async () => {
    try {
      const data = await api.post(`/evaluation/runs/${id}/select`, { weights })
      setDashboard(data)
      setRanking(data.ranking)
      toast.success('Modelo recomendado guardado')
    } catch (err) {
      toast.error(err.detail || 'No se pudo guardar la selección')
    }
  }

  const runExplain = async () => {
    setExplaining(true)
    try {
      const data = await api.post(`/evaluation/runs/${id}/explain`, {
        experiment_id: Number(explainForm.experiment_id),
        image_uid: explainForm.image_uid || null,
        method: explainForm.method,
      })
      setExplanation(data)
      toast.success('Explicación generada')
      await loadExplanations()
    } catch (err) {
      toast.error(err.detail || 'No se pudo generar la explicación')
    } finally {
      setExplaining(false)
    }
  }

  const download = async (format) => {
    try {
      const blob = await api.blob(`/evaluation/runs/${id}/report?format=${format}`)
      await downloadBlob(blob, `evaluacion-${id}.${format}`)
      toast.success(`Reporte ${format.toUpperCase()} descargado`)
    } catch (err) {
      toast.error(err.detail || 'No se pudo generar el reporte')
    }
  }

  const rocChart = useMemo(() => {
    if (!model || tab !== 'curvas') return []
    const curves = model.roc.filter((item) => item.scope === 'pooled')
    const points = 40
    const data = []
    for (let index = 0; index <= points; index += 1) {
      const x = index / points
      const row = { fpr: Number(x.toFixed(3)) }
      curves.forEach((curve) => {
        const position = Math.min(curve.fpr.length - 1, Math.round(x * (curve.fpr.length - 1)))
        row[curve.class_name] = curve.tpr[position]
      })
      data.push(row)
    }
    return { data, curves }
  }, [model, tab])

  const prChart = useMemo(() => {
    if (!model || tab !== 'curvas') return []
    const curves = model.pr.filter((item) => item.scope === 'pooled')
    return { curves }
  }, [model, tab])

  if (loading && !dashboard) {
    return <div className="flex items-center justify-center gap-2 py-20 text-sm text-slate-500"><Spinner /> Calculando evaluación…</div>
  }
  if (!dashboard) {
    return <EmptyState message="Evaluación no encontrada" />
  }

  const run = dashboard.run
  const kpis = dashboard.kpis

  return (
    <div>
      <PageHeader
        icon={FlaskConical}
        title={`${run.code} · evaluación comparativa`}
        subtitle={`${run.name} · dataset ${run.dataset_code} (v${run.dataset_version}) · ${kpis.models} modelos · ${formatNumber(kpis.predictions)} predicciones externas`}
        actions={
          <>
            <Link className="btn-ghost" to="/evaluacion"><ArrowLeft className="h-4 w-4" /> Volver</Link>
            <button className="btn-ghost" onClick={() => download('csv')}><Download className="h-4 w-4" /> CSV</button>
            <button className="btn-ghost" onClick={() => download('xlsx')}><Download className="h-4 w-4" /> Excel</button>
            <button className="btn-ghost" onClick={() => download('json')}><Download className="h-4 w-4" /> JSON</button>
            <button className="btn-primary" onClick={() => download('pdf')}><Download className="h-4 w-4" /> PDF</button>
          </>
        }
      />

      <Tabs
        tabs={[
          { value: 'resumen', label: 'Resumen' },
          { value: 'metricas', label: 'Métricas' },
          { value: 'matrices', label: 'Matrices y errores' },
          { value: 'curvas', label: 'ROC y PR' },
          { value: 'estadistica', label: 'Estadística' },
          { value: 'xai', label: 'Explicabilidad' },
          { value: 'informe', label: 'Informe' },
        ]}
        active={tab}
        onChange={setTab}
      />

      {tab === 'resumen' ? (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Stat label="Modelos evaluados" value={kpis.models} icon={Target} />
            <Stat label="Predicciones externas" value={formatNumber(kpis.predictions)} hint={`${kpis.classes} clases`} />
            <Stat label="F1 macro promedio" value={kpis.mean_f1_macro ?? '—'} tone="brand" />
            <Stat label="Balanced accuracy media" value={kpis.mean_balanced_accuracy ?? '—'} tone="sky" />
            <Stat label="Mejor F1 macro" value={kpis.best_model?.f1_macro ?? '—'} hint={kpis.best_model?.label} tone="violet" />
            <Stat label="Menor variabilidad" value={kpis.lowest_variability?.std ?? '—'} hint={kpis.lowest_variability?.label} />
            <Stat label="Inferencia media" value={kpis.mean_inference_ms ? `${kpis.mean_inference_ms} ms` : '—'} />
            <Stat label="Pruebas estadísticas" value={kpis.statistical_tests} tone="amber" />
          </div>

          <Card>
            <SectionTitle hint="Métricas sobre predicciones concatenadas y, por separado, media ± desviación entre los cinco folds.">
              Tabla comparativa general
            </SectionTitle>
            <div className="overflow-x-auto">
              <table className="min-w-full text-[11px]">
                <thead className="bg-slate-50">
                  <tr>
                    <th className="th">Modelo</th>
                    <th className="th text-right">Accuracy</th>
                    <th className="th text-right">Precisión macro</th>
                    <th className="th text-right">Recall macro</th>
                    <th className="th text-right">F1 macro</th>
                    <th className="th text-right">F1 macro (media ± desv.)</th>
                    <th className="th text-right">Balanced acc.</th>
                    <th className="th text-right">ROC-AUC</th>
                    <th className="th text-right">PR-AUC</th>
                    <th className="th text-right">Kappa</th>
                    <th className="th text-right">MCC</th>
                    <th className="th text-right">ms/img</th>
                  </tr>
                </thead>
                <tbody>
                  {dashboard.table.map((row) => (
                    <tr key={row.experiment_id} className="border-t border-slate-100">
                      <td className="td font-medium text-slate-800">{row.label}</td>
                      <td className="td text-right tabular-nums">{row.accuracy?.toFixed(4)}</td>
                      <td className="td text-right tabular-nums">{row.precision_macro?.toFixed(4)}</td>
                      <td className="td text-right tabular-nums">{row.recall_macro?.toFixed(4)}</td>
                      <td className="td text-right tabular-nums">{row.f1_macro_pooled?.toFixed(4)}</td>
                      <td className="td text-right tabular-nums">
                        {row.f1_macro_mean?.toFixed(4)} ± {(row.f1_macro_std ?? 0).toFixed(4)}
                      </td>
                      <td className="td text-right tabular-nums">{row.balanced_accuracy?.toFixed(4)}</td>
                      <td className="td text-right tabular-nums">{row.roc_auc_ovr?.toFixed(4) ?? '—'}</td>
                      <td className="td text-right tabular-nums">{row.pr_auc?.toFixed(4) ?? '—'}</td>
                      <td className="td text-right tabular-nums">{row.kappa?.toFixed(4) ?? '—'}</td>
                      <td className="td text-right tabular-nums">{row.mcc?.toFixed(4) ?? '—'}</td>
                      <td className="td text-right tabular-nums">{row.inference_ms?.toFixed(1)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <SectionTitle hint="Cada criterio se normaliza entre los modelos y se pondera; no incorpora la evidencia estadística.">
                Ranking multicriterio
              </SectionTitle>
              <div className="mb-3 grid grid-cols-2 gap-2">
                {WEIGHT_FIELDS.map(([key, label]) => (
                  <label key={key} className="text-[11px] text-slate-600">
                    <span className="flex justify-between"><span>{label}</span><span className="tabular-nums">{Number(weights[key]).toFixed(2)}</span></span>
                    <input
                      type="range"
                      min="0"
                      max="1"
                      step="0.05"
                      value={weights[key]}
                      onChange={(event) => setWeights({ ...weights, [key]: Number(event.target.value) })}
                      className="w-full"
                    />
                  </label>
                ))}
              </div>
              <div className="flex gap-2">
                <button className="btn-ghost flex-1 justify-center" onClick={recalcRanking}><BarChart3 className="h-4 w-4" /> Recalcular</button>
                <button className="btn-primary flex-1 justify-center" onClick={saveSelection}><Save className="h-4 w-4" /> Guardar recomendación</button>
              </div>
              <table className="mt-3 min-w-full text-[11px]">
                <thead className="bg-slate-50">
                  <tr>
                    <th className="th">#</th>
                    <th className="th">Modelo</th>
                    <th className="th text-right">Puntuación</th>
                    <th className="th">Recomendado</th>
                  </tr>
                </thead>
                <tbody>
                  {(ranking || []).map((row) => {
                    const label = dashboard.table.find((item) => item.experiment_id === row.experiment_id)?.label || row.experiment_id
                    return (
                      <tr key={row.experiment_id} className="border-t border-slate-100">
                        <td className="td">{row.rank}</td>
                        <td className="td">{label}</td>
                        <td className="td text-right tabular-nums">{Number(row.score).toFixed(4)}</td>
                        <td className="td">{row.recommended ? <Badge tone="green">sí</Badge> : <Badge tone="slate">no</Badge>}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
              {ranking?.[0]?.justification ? (
                <Callout tone="success" title="Justificación">{ranking[0].justification}</Callout>
              ) : null}
            </Card>

            <Card>
              <SectionTitle hint="Generadas solo con los números de esta evaluación.">
                <span className="inline-flex items-center gap-1"><Lightbulb className="h-4 w-4" /> Interpretación automática</span>
              </SectionTitle>
              <div className="space-y-2">
                {dashboard.interpretations.map((item) => (
                  <div key={item.id} className="rounded-lg border border-slate-200 p-2.5">
                    <p className="text-xs font-bold text-brand-900">{item.id}. {item.title}</p>
                    <p className="mt-1 text-[11px] leading-relaxed text-slate-700">{item.text}</p>
                  </div>
                ))}
              </div>
            </Card>
          </div>

          <Card>
            <SectionTitle>Limitaciones del diseño</SectionTitle>
            <ul className="list-disc space-y-1 pl-5 text-[11px] leading-relaxed text-slate-700">
              {dashboard.limitations.map((item) => <li key={item}>{item}</li>)}
            </ul>
          </Card>
        </div>
      ) : null}

      {tab === 'metricas' && model ? (
        <div className="space-y-4">
          <Card>
            <div className="flex flex-wrap items-end gap-3">
              <div className="min-w-[260px]">
                <span className="label">Modelo</span>
                <Select
                  value={modelIndex}
                  onChange={(value) => setModelIndex(Number(value))}
                  options={results.models.map((item, index) => ({ value: index, label: item.label }))}
                />
              </div>
              <span className="pb-2 text-[11px] text-slate-500">
                {formatNumber(model.predictions)} predicciones · {model.folds} folds · {formatNumber(model.n_params)} parámetros ·
                {' '}{model.checkpoint_size_mb} MB · {model.inference_ms} ms/imagen
              </span>
            </div>
          </Card>

          <Card>
            <SectionTitle hint="Predicciones externas concatenadas (una por imagen).">Métricas globales</SectionTitle>
            <div className="grid gap-2 sm:grid-cols-3 lg:grid-cols-4">
              {CORE_METRICS.map(([key, label]) => (
                <div key={key} className="rounded-lg border border-slate-200 p-2">
                  <p className="text-[10px] uppercase tracking-wide text-slate-500">{label}</p>
                  <p className="text-sm font-bold tabular-nums text-brand-900">
                    {model.metrics_pooled[key] != null ? Number(model.metrics_pooled[key]).toFixed(4) : '—'}
                  </p>
                </div>
              ))}
            </div>
          </Card>

          <Card>
            <SectionTitle hint="Permite identificar las clases con mayor dificultad.">Resultados por clase</SectionTitle>
            <table className="min-w-full text-[11px]">
              <thead className="bg-slate-50">
                <tr>
                  <th className="th">Clase</th>
                  <th className="th text-right">Precisión</th>
                  <th className="th text-right">Recall</th>
                  <th className="th text-right">F1</th>
                  <th className="th text-right">Soporte</th>
                  <th className="th text-right">Especificidad</th>
                </tr>
              </thead>
              <tbody>
                {model.classes.map((row) => (
                  <tr key={row.class_name} className="border-t border-slate-100">
                    <td className="td font-medium text-slate-800">{row.class_name}</td>
                    <td className="td text-right tabular-nums">{Number(row.precision).toFixed(4)}</td>
                    <td className="td text-right tabular-nums">{Number(row.recall).toFixed(4)}</td>
                    <td className="td text-right tabular-nums">{Number(row.f1).toFixed(4)}</td>
                    <td className="td text-right tabular-nums">{row.support}</td>
                    <td className="td text-right tabular-nums">{Number(row.specificity).toFixed(4)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>

          <Card>
            <SectionTitle hint="Cada fila es una evaluación externa independiente; media ± desviación al pie.">
              Resultados por fold externo
            </SectionTitle>
            <div className="overflow-x-auto">
              <table className="min-w-full text-[11px]">
                <thead className="bg-slate-50">
                  <tr>
                    <th className="th">Fold</th>
                    <th className="th text-right">n</th>
                    <th className="th text-right">Accuracy</th>
                    <th className="th text-right">F1 macro</th>
                    <th className="th text-right">Balanced acc.</th>
                    <th className="th text-right">ROC-AUC</th>
                    <th className="th text-right">PR-AUC</th>
                    <th className="th text-right">Kappa</th>
                    <th className="th text-right">MCC</th>
                  </tr>
                </thead>
                <tbody>
                  {model.metrics_folds.map((row) => (
                    <tr key={row.fold} className="border-t border-slate-100">
                      <td className="td">Outer {row.fold}</td>
                      <td className="td text-right tabular-nums">{row.n}</td>
                      <td className="td text-right tabular-nums">{row.metrics.accuracy?.toFixed(4)}</td>
                      <td className="td text-right tabular-nums">{row.metrics.f1_macro?.toFixed(4)}</td>
                      <td className="td text-right tabular-nums">{row.metrics.balanced_accuracy?.toFixed(4)}</td>
                      <td className="td text-right tabular-nums">{row.metrics.roc_auc_ovr?.toFixed(4) ?? '—'}</td>
                      <td className="td text-right tabular-nums">{row.metrics.pr_auc_macro?.toFixed(4) ?? '—'}</td>
                      <td className="td text-right tabular-nums">{row.metrics.kappa?.toFixed(4) ?? '—'}</td>
                      <td className="td text-right tabular-nums">{row.metrics.mcc?.toFixed(4) ?? '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="mt-2">
              {(model.ci || []).map((row) => (
                <p key={`${row.metric}-${row.scope}`} className="text-[11px] text-slate-600">
                  <span className="font-semibold">{row.metric}</span> ({row.scope === 'pooled' ? 'predicciones' : 'entre folds'}):
                  {' '}{Number(row.mean).toFixed(4)} · IC 95 % [{Number(row.lower).toFixed(4)}, {Number(row.upper).toFixed(4)}] · {row.method}
                </p>
              ))}
            </div>
          </Card>
        </div>
      ) : null}

      {tab === 'matrices' && model ? (
        <div className="space-y-4">
          <Card>
            <div className="flex flex-wrap items-center gap-3">
              <div className="min-w-[260px]">
                <span className="label">Modelo</span>
                <Select value={modelIndex} onChange={(value) => setModelIndex(Number(value))} options={results.models.map((item, index) => ({ value: index, label: item.label }))} />
              </div>
              <label className="flex items-center gap-2 pb-2 text-xs text-slate-700">
                <input type="checkbox" checked={normalized} onChange={(event) => setNormalized(event.target.checked)} />
                Normalizada por clase real
              </label>
              <span className="pb-2 text-[11px] text-slate-500">Pulse una celda para inspeccionar esos casos.</span>
            </div>
          </Card>

          {(() => {
            const pooled = model.confusion.find((item) => item.scope === 'pooled')
            if (!pooled) return null
            const matrix = normalized ? pooled.normalized : pooled.matrix
            const max = Math.max(...pooled.matrix.flat(), 1)
            return (
              <Card>
                <SectionTitle hint={`${pooled.totals.n} predicciones · ${pooled.totals.correct} aciertos · ${pooled.totals.errors} errores`}>
                  Matriz de confusión
                </SectionTitle>
                <div className="overflow-x-auto">
                  <table className="text-[11px]">
                    <thead>
                      <tr>
                        <th className="p-1" />
                        {pooled.labels.map((label) => <th key={label} className="p-1 text-center font-semibold text-slate-600">{label}</th>)}
                      </tr>
                    </thead>
                    <tbody>
                      {matrix.map((row, rowIndex) => (
                        <tr key={pooled.labels[rowIndex]}>
                          <th className="p-1 pr-2 text-right font-semibold text-slate-600">{pooled.labels[rowIndex]}</th>
                          {row.map((value, columnIndex) => {
                            const isDiagonal = rowIndex === columnIndex
                            return (
                              <td key={`${rowIndex}-${columnIndex}`} className="p-0.5">
                                <button
                                  onClick={() => openCell(pooled.labels[rowIndex], pooled.labels[columnIndex])}
                                  className="grid h-10 w-16 place-items-center rounded tabular-nums transition hover:ring-2 hover:ring-brand-500"
                                  style={{
                                    backgroundColor: isDiagonal
                                      ? `rgba(45, 106, 79, ${0.15 + 0.7 * (pooled.matrix[rowIndex][columnIndex] / max)})`
                                      : pooled.matrix[rowIndex][columnIndex]
                                        ? `rgba(201, 123, 74, ${0.2 + 0.6 * (pooled.matrix[rowIndex][columnIndex] / max)})`
                                        : '#f8fafc',
                                    color: !normalized && pooled.matrix[rowIndex][columnIndex] / max > 0.6 ? 'white' : '#1f2937',
                                  }}
                                  title={`${pooled.labels[rowIndex]} → ${pooled.labels[columnIndex]}`}
                                >
                                  {normalized ? Number(value).toFixed(2) : value}
                                </button>
                              </td>
                            )
                          })}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <p className="mt-2 text-[11px] text-slate-500">
                  Diagonal: aciertos. Fuera de la diagonal: errores de clasificación (falsos positivos y negativos por clase).
                </p>
              </Card>
            )
          })()}
        </div>
      ) : null}

      {tab === 'curvas' && model && rocChart.data ? (
        <div className="space-y-4">
          <Card>
            <div className="min-w-[280px]">
              <span className="label">Modelo</span>
              <Select value={modelIndex} onChange={(value) => setModelIndex(Number(value))} options={results.models.map((item, index) => ({ value: index, label: item.label }))} />
            </div>
            <p className="mt-2 text-[11px] text-slate-500">
              Curvas calculadas con las probabilidades de las predicciones externas concatenadas (no con las etiquetas finales).
              AUC macro: {model.metrics_pooled.roc_auc_ovr?.toFixed(4) ?? '—'} · PR-AUC macro: {model.metrics_pooled.pr_auc_macro?.toFixed(4) ?? '—'}
            </p>
          </Card>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <SectionTitle hint="Línea diagonal: clasificador aleatorio.">Curvas ROC (one-vs-rest)</SectionTitle>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={rocChart.data} margin={{ top: 6, right: 12, bottom: 18, left: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                    <XAxis dataKey="fpr" tick={{ fontSize: 10 }} label={{ value: 'Falsos positivos', position: 'insideBottom', offset: -10, fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 10 }} />
                    <Tooltip {...TOOLTIP} />
                    <Legend verticalAlign="top" height={24} iconSize={8} wrapperStyle={{ fontSize: 10 }} />
                    {(rocChart.curves || []).map((curve, index) => (
                      <Line key={curve.class_name} type="monotone" dataKey={curve.class_name} name={`${curve.class_name} (AUC ${curve.auc})`} stroke={SERIES[index % SERIES.length]} dot={false} strokeWidth={1.6} />
                    ))}
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card>
              <SectionTitle hint="Línea punteada: prevalencia de la clase (azar).">Curvas Precision-Recall</SectionTitle>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={prChart.curves?.length ? prChart.curves[0].recall.map((value, index) => {
                    const row = { recall: value }
                    prChart.curves.forEach((curve) => { row[curve.class_name] = curve.precision[index] })
                    return row
                  }) : []} margin={{ top: 6, right: 12, bottom: 18, left: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                    <XAxis dataKey="recall" tick={{ fontSize: 10 }} label={{ value: 'Recall', position: 'insideBottom', offset: -10, fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 10 }} />
                    <Tooltip {...TOOLTIP} />
                    <Legend verticalAlign="top" height={24} iconSize={8} wrapperStyle={{ fontSize: 10 }} />
                    {(prChart.curves || []).map((curve, index) => (
                      <Line key={curve.class_name} type="monotone" dataKey={curve.class_name} name={`${curve.class_name} (AP ${curve.ap})`} stroke={SERIES[index % SERIES.length]} dot={false} strokeWidth={1.6} />
                    ))}
                  </LineChart>
                </ResponsiveContainer>
              </div>
              <div className="mt-2 space-y-0.5">
                {(prChart.curves || []).map((curve) => (
                  <p key={curve.class_name} className="text-[10px] text-slate-600">
                    {curve.class_name}: AP {curve.ap} · prevalencia {curve.baseline}
                  </p>
                ))}
              </div>
            </Card>
          </div>
        </div>
      ) : null}

      {tab === 'estadistica' && statistics ? (
        <div className="space-y-4">
          <Card>
            <SectionTitle hint={`α = ${statistics.hypotheses.alpha} · contraste bilateral`}>Hipótesis</SectionTitle>
            <div className="grid gap-2 md:grid-cols-2">
              <Callout tone="info" title="H0">{statistics.hypotheses.h0}</Callout>
              <Callout tone="info" title="H1">{statistics.hypotheses.h1}</Callout>
            </div>
          </Card>

          <Card>
            <SectionTitle hint="Correcciones aplicadas: Holm (principal), Bonferroni y Benjamini-Hochberg en cada prueba pareada.">
              Pruebas ejecutadas
            </SectionTitle>
            <div className="overflow-x-auto">
              <table className="min-w-full text-[11px]">
                <thead className="bg-slate-50">
                  <tr>
                    <th className="th">Prueba</th>
                    <th className="th">Tipo</th>
                    <th className="th">Métrica</th>
                    <th className="th text-right">Estadístico</th>
                    <th className="th text-right">gl</th>
                    <th className="th text-right">p</th>
                    <th className="th text-right">p ajustado</th>
                    <th className="th">Decisión</th>
                    <th className="th text-right">Efecto</th>
                  </tr>
                </thead>
                <tbody>
                  {statistics.tests.map((test, index) => (
                    <tr key={index} className="border-t border-slate-100">
                      <td className="td font-medium">{test.test_name}</td>
                      <td className="td">{test.kind}</td>
                      <td className="td">{test.metric}</td>
                      <td className="td text-right tabular-nums">{test.statistic != null ? Number(test.statistic).toFixed(4) : '—'}</td>
                      <td className="td text-right tabular-nums">{test.df ?? '—'}</td>
                      <td className="td text-right tabular-nums">{test.p_value != null ? Number(test.p_value).toFixed(4) : '—'}</td>
                      <td className="td text-right tabular-nums">{test.p_adjusted != null ? Number(test.p_adjusted).toFixed(4) : '—'}</td>
                      <td className="td">{test.decision}</td>
                      <td className="td text-right tabular-nums">{test.effect_size != null ? Number(test.effect_size).toFixed(4) : '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          <div className="grid gap-4 lg:grid-cols-2">
            {statistics.tests.filter((test) => test.interpretation).map((test, index) => (
              <Card key={index}>
                <p className="text-xs font-bold text-brand-900">{test.test_name} · {test.metric}</p>
                <p className="mt-1 text-[11px] leading-relaxed text-slate-700">{test.interpretation}</p>
              </Card>
            ))}
          </div>

          <Card>
            <SectionTitle>Advertencias metodológicas</SectionTitle>
            <ul className="list-disc space-y-1 pl-5 text-[11px] leading-relaxed text-slate-700">
              {statistics.caveats.map((item) => <li key={item}>{item}</li>)}
            </ul>
          </Card>
        </div>
      ) : null}

      {tab === 'xai' ? (
        <div className="space-y-4">
          <Callout tone="warning" title="Qué muestra la explicación">
            Los mapas señalan regiones asociadas a la respuesta del modelo; no demuestran causalidad ni verifican
            un fenómeno ambiental.
          </Callout>
          <Card>
            <SectionTitle hint="Se usa el checkpoint del fold al que pertenece la predicción.">Generar explicación</SectionTitle>
            <div className="grid gap-3 md:grid-cols-4">
              <Field label="Modelo">
                <Select
                  value={explainForm.experiment_id}
                  onChange={(value) => setExplainForm({ ...explainForm, experiment_id: value, image_uid: '' })}
                  options={results.models.map((item) => ({ value: item.experiment_id, label: item.label }))}
                />
              </Field>
              <Field label="Método">
                <Select
                  value={explainForm.method}
                  onChange={(value) => setExplainForm({ ...explainForm, method: value })}
                  options={[
                    { value: 'grad_cam', label: 'Grad-CAM' },
                    { value: 'integrated_gradients', label: 'Integrated Gradients' },
                  ]}
                />
              </Field>
              <Field label="Imagen (opcional)" hint="Vacío = la de menor confianza">
                <input className="input" value={explainForm.image_uid} placeholder="IMG-…" onChange={(event) => setExplainForm({ ...explainForm, image_uid: event.target.value })} />
              </Field>
              <div className="flex items-end">
                <button className="btn-primary w-full justify-center" onClick={runExplain} disabled={explaining}>
                  {explaining ? <Spinner /> : <Sparkles className="h-4 w-4" />} Explicar
                </button>
              </div>
            </div>

            {explanation ? (
              <div className="mt-4 space-y-3">
                <div className="grid gap-3 lg:grid-cols-3">
                  <figure className="rounded-xl border border-slate-200 p-2">
                    <img src={explanation.original_path} alt="original" className="w-full rounded-lg" />
                    <figcaption className="mt-1 text-center text-[11px] text-slate-500">Original</figcaption>
                  </figure>
                  <figure className="rounded-xl border border-slate-200 p-2">
                    <img src={explanation.heatmap_path} alt="mapa" className="w-full rounded-lg" />
                    <figcaption className="mt-1 text-center text-[11px] text-slate-500">Mapa de activación</figcaption>
                  </figure>
                  <figure className="rounded-xl border border-slate-200 p-2">
                    <img src={explanation.overlay_path} alt="superposición" className="w-full rounded-lg" />
                    <figcaption className="mt-1 text-center text-[11px] text-slate-500">Superposición</figcaption>
                  </figure>
                </div>
                <p className="text-[11px] text-slate-700">
                  Real: <strong>{explanation.real_label}</strong> · Predicción: <strong>{explanation.predicted_label}</strong> ·
                  Confianza: <strong>{(explanation.confidence * 100).toFixed(1)} %</strong> · Fold {explanation.fold} ·
                  Método {explanation.method === 'grad_cam' ? 'Grad-CAM' : 'Integrated Gradients'}
                </p>
                <p className="rounded-lg bg-brand-50/70 px-3 py-2 text-[11px] leading-relaxed text-brand-900">{explanation.interpretation}</p>
                <div className="flex flex-wrap gap-1.5">
                  {(explanation.regions || []).map((region) => (
                    <Badge key={region.region} tone="slate">{region.region}: {(region.share * 100).toFixed(1)} %</Badge>
                  ))}
                </div>
                {(explanation.warnings || []).map((warning) => (
                  <Callout key={warning} tone="warning">{warning}</Callout>
                ))}
              </div>
            ) : null}
          </Card>

          <Card>
            <SectionTitle hint="Explicaciones guardadas en esta evaluación.">Explicaciones registradas ({explanations.length})</SectionTitle>
            {explanations.length ? (
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {explanations.map((item) => (
                  <figure key={item.id} className="overflow-hidden rounded-xl border border-slate-200">
                    <img src={item.overlay_path} alt={item.image_uid} className="h-32 w-full object-cover" />
                    <figcaption className="p-2 text-[10px] text-slate-600">
                      <p className="font-mono">{item.image_uid}</p>
                      <p>{item.method} · {item.real_label} → {item.predicted_label}</p>
                      <p>confianza {(item.confidence * 100).toFixed(1)} %</p>
                    </figcaption>
                  </figure>
                ))}
              </div>
            ) : (
              <p className="text-xs text-slate-500">Aún no hay explicaciones.</p>
            )}
          </Card>
        </div>
      ) : null}

      {tab === 'informe' ? (
        <div className="space-y-4">
          <Card>
            <SectionTitle hint="El PDF incluye tablas, figuras, interpretaciones, pruebas, limitaciones y recomendaciones.">
              Reportes científicos
            </SectionTitle>
            <div className="flex flex-wrap gap-2">
              <button className="btn-ghost" onClick={() => download('pdf')}><Download className="h-4 w-4" /> PDF</button>
              <button className="btn-ghost" onClick={() => download('xlsx')}><Download className="h-4 w-4" /> Excel</button>
              <button className="btn-ghost" onClick={() => download('csv')}><Download className="h-4 w-4" /> CSV</button>
              <button className="btn-ghost" onClick={() => download('json')}><Download className="h-4 w-4" /> JSON</button>
            </div>
            <ol className="mt-3 grid list-decimal gap-1 pl-5 text-[11px] text-slate-700 md:grid-cols-2">
              {['Identificación del experimento', 'Objetivo y descripción del dataset', 'Modelos evaluados',
                'Metodología experimental', 'Métricas por modelo', 'Resultados por clase', 'Matrices de confusión',
                'Curvas ROC y Precision-Recall', 'Pruebas estadísticas', 'Intervalos de confianza', 'Análisis de errores',
                'Interpretabilidad y explicabilidad', 'Comparación de modelos', 'Modelo recomendado', 'Limitaciones',
                'Conclusiones y recomendaciones'].map((section) => <li key={section}>{section}</li>)}
            </ol>
          </Card>

          <Card>
            <SectionTitle hint="Diferencia explícita entre tipos de conclusión.">Conclusiones</SectionTitle>
            <div className="space-y-2 text-[11px] leading-relaxed text-slate-700">
              <p><strong>Resultados descriptivos.</strong> {dashboard.interpretations[0]?.text}</p>
              <p><strong>Evidencia estadística.</strong> {statistics.tests.filter((test) => test.kind === 'mcnemar').map((test) => test.interpretation).join(' ') || 'Sin pruebas de McNemar.'}</p>
              <p><strong>Interpretabilidad (XAI).</strong> Se registraron {explanations.length || kpis.explanations} explicaciones; describen el comportamiento del modelo, no relaciones causales.</p>
              <p><strong>Recomendación técnica.</strong> {dashboard.ranking[0]?.conditions}</p>
            </div>
          </Card>
        </div>
      ) : null}

      <Modal open={Boolean(cell)} onClose={() => setCell(null)} title={cell ? `${cell.real} → ${cell.predicted}` : ''} size="xl">
        {!errors ? (
          <div className="flex items-center gap-2 py-6 text-sm text-slate-500"><Spinner /> Cargando casos…</div>
        ) : !errors.items.length ? (
          <p className="py-6 text-center text-sm text-slate-500">No hay casos en esta celda.</p>
        ) : (
          <>
            <p className="mb-2 text-[11px] text-slate-500">{errors.total} casos · {errors.note}</p>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {errors.items.map((item) => (
                <figure key={`${item.image_uid}-${item.fold}`} className="overflow-hidden rounded-xl border border-slate-200">
                  <img src={item.thumbnail_path || item.stored_path} alt={item.image_uid} className="h-28 w-full object-cover" />
                  <figcaption className="space-y-0.5 p-2 text-[10px] text-slate-600">
                    <p className="font-mono">{item.image_uid}</p>
                    <p>Fold {item.fold} · real {item.real} → pred {item.predicted}</p>
                    <p>confianza {(item.confidence * 100).toFixed(1)} %</p>
                  </figcaption>
                </figure>
              ))}
            </div>
          </>
        )}
      </Modal>
    </div>
  )
}
