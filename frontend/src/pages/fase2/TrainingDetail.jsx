import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  ArrowLeft,
  Ban,
  Download,
  Eye,
  FileText,
  Gauge,
  Lightbulb,
  RefreshCw,
  ScrollText,
  Sparkles,
} from 'lucide-react'
import { api, downloadBlob, getToken } from '../../lib/api'
import {
  Badge,
  Callout,
  Card,
  EmptyState,
  Field,
  PageHeader,
  SectionTitle,
  Select,
  Spinner,
  Stat,
  Tabs,
  useToast,
} from '../../components/ui'
import {
  CalibrationChart,
  ConfusionHeatmap,
  FoldBars,
  MetricComparison,
  OptunaChart,
  RocChart,
  TrainingCurves,
} from '../../components/fase2charts'
import { formatNumber } from '../fase1/shared'

const STATUS_TONE = {
  pendiente: 'slate',
  preparando_datos: 'blue',
  ejecutando_optimizacion: 'purple',
  entrenando_modelo: 'blue',
  evaluando_fold: 'amber',
  completado: 'green',
  cancelado: 'slate',
  error: 'red',
}

const METRIC_LABELS = {
  accuracy: 'Accuracy',
  precision_macro: 'Precision macro',
  recall_macro: 'Recall macro',
  f1_macro: 'F1 macro',
  f1_weighted: 'F1 weighted',
  balanced_accuracy: 'Balanced accuracy',
  roc_auc_ovr: 'ROC-AUC (OvR)',
  pr_auc: 'PR-AUC',
  sensitivity: 'Sensibilidad',
  specificity: 'Especificidad',
}

export default function TrainingDetail() {
  const { id } = useParams()
  const toast = useToast()
  const [tab, setTab] = useState('monitoreo')
  const [experiment, setExperiment] = useState(null)
  const [progress, setProgress] = useState(null)
  const [live, setLive] = useState({ folds: [], optuna: [] })
  const [results, setResults] = useState(null)
  const [logs, setLogs] = useState(null)
  const [loading, setLoading] = useState(true)
  const [loadingResults, setLoadingResults] = useState(false)
  const [explanations, setExplanations] = useState([])
  const [predictions, setPredictions] = useState([])
  const [explainForm, setExplainForm] = useState({ image_uid: '', outer_fold: '', method: 'grad_cam' })
  const [explaining, setExplaining] = useState(false)
  const [explanation, setExplanation] = useState(null)
  const [reporting, setReporting] = useState(false)
  const sourceRef = useRef(null)

  const loadCore = useCallback(async () => {
    try {
      const [detail, current] = await Promise.all([
        api.get(`/training/experiments/${id}`),
        api.get(`/training/experiments/${id}/progress`),
      ])
      setExperiment(detail)
      setProgress(current)
      const series = await api.get(`/training/experiments/${id}/metrics`)
      setLive(series)
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar el experimento')
    } finally {
      setLoading(false)
    }
  }, [id, toast])

  useEffect(() => { loadCore() }, [loadCore])

  // SSE para el progreso; si falla, se consulta cada 4 s.
  useEffect(() => {
    const token = getToken()
    if (!token) return undefined
    let source
    let timer
    try {
      source = new EventSource(`/api/training/experiments/${id}/stream?token=${encodeURIComponent(token)}`)
      sourceRef.current = source
      source.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data)
          setProgress(data)
          if (data.terminal) {
            source.close()
            loadCore()
          }
        } catch {
          /* mensaje no JSON */
        }
      }
      source.onerror = () => {
        source.close()
        timer = setInterval(loadCore, 4000)
      }
    } catch {
      timer = setInterval(loadCore, 4000)
    }
    return () => {
      source?.close()
      if (timer) clearInterval(timer)
    }
  }, [id, loadCore])

  useEffect(() => {
    if (tab === 'resultados' && !results) loadResults()
  }, [tab, results]) // eslint-disable-line react-hooks/exhaustive-deps

  const loadResults = async () => {
    setLoadingResults(true)
    try {
      const data = await api.get(`/training/experiments/${id}/results`)
      setResults(data)
    } catch (err) {
      toast.error(err.detail || 'No se pudieron calcular los resultados')
    } finally {
      setLoadingResults(false)
    }
  }

  const loadLogs = async () => {
    try {
      setLogs(await api.get(`/training/experiments/${id}/logs`, { limit: 200 }))
    } catch (err) {
      toast.error(err.detail || 'No se pudieron cargar los registros')
    }
  }

  const loadXai = async () => {
    try {
      const [expl, preds] = await Promise.all([
        api.get(`/training/experiments/${id}/explanations`),
        api.get(`/training/experiments/${id}/predictions`, { limit: 120 }),
      ])
      setExplanations(expl.items)
      setPredictions(preds.items)
      if (preds.items.length) {
        setExplainForm((current) => ({ ...current, image_uid: current.image_uid || preds.items[0].image_uid }))
      }
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar la explicabilidad')
    }
  }

  useEffect(() => {
    if (tab === 'explicabilidad') loadXai()
  }, [tab]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (tab === 'registros') loadLogs()
  }, [tab]) // eslint-disable-line react-hooks/exhaustive-deps

  const cancel = async () => {
    if (!window.confirm('¿Cancelar el entrenamiento en curso? Se conservarán los folds ya completados.')) return
    try {
      const response = await api.post(`/training/experiments/${id}/cancel`, {})
      toast.success(response.detail)
      await loadCore()
    } catch (err) {
      toast.error(err.detail || 'No se pudo cancelar')
    }
  }

  const duplicate = async () => {
    try {
      const created = await api.post(`/training/experiments/${id}/duplicate`, {})
      toast.success(`Experimento duplicado: ${created.code}`)
    } catch (err) {
      toast.error(err.detail || 'No se pudo duplicar')
    }
  }

  const downloadReport = async (format) => {
    setReporting(true)
    try {
      const blob = await api.blob(`/training/experiments/${id}/report?format=${format}`)
      await downloadBlob(blob, `experimento-${experiment?.code || id}.${format}`)
      toast.success('Reporte descargado')
    } catch (err) {
      toast.error(err.detail || 'No se pudo generar el reporte')
    } finally {
      setReporting(false)
    }
  }

  const runExplain = async () => {
    setExplaining(true)
    try {
      const payload = {
        image_uid: explainForm.image_uid || null,
        outer_fold: explainForm.outer_fold ? Number(explainForm.outer_fold) : null,
        method: explainForm.method,
      }
      const data = await api.post(`/training/experiments/${id}/explain`, payload)
      setExplanation(data)
      toast.success('Explicación generada')
      await loadXai()
    } catch (err) {
      toast.error(err.detail || 'No se pudo explicar la predicción')
    } finally {
      setExplaining(false)
    }
  }

  const foldsForChart = useMemo(
    () => (live.folds || []).map((fold) => ({
      fold: fold.fold,
      points: (fold.train || []).filter((point) => point.phase === 'retrain').map((point) => ({ epoch: point.epoch, loss: point.loss })),
    })).filter((fold) => fold.points.length),
    [live],
  )

  const innerCurves = useMemo(
    () => (live.folds || []).map((fold) => ({
      fold: fold.fold,
      points: (fold.val || []).map((point) => ({ epoch: point.epoch, loss: point.loss })),
    })).filter((fold) => fold.points.length),
    [live],
  )

  if (loading && !experiment) {
    return <div className="flex items-center justify-center gap-2 py-20 text-sm text-slate-500"><Spinner /> Cargando experimento…</div>
  }
  if (!experiment) {
    return <EmptyState message="Experimento no encontrado" hint="Verifique el identificador en el repositorio de experimentos." />
  }

  const current = progress || experiment
  const terminal = current.terminal ?? experiment.terminal

  return (
    <div>
      <PageHeader
        icon={Gauge}
        title={`${experiment.code} · ${experiment.model_name}`}
        subtitle={experiment.name}
        actions={
          <>
            <Link className="btn-ghost" to="/entrenamiento"><ArrowLeft className="h-4 w-4" /> Volver</Link>
            <button className="btn-ghost" onClick={duplicate}><RefreshCw className="h-4 w-4" /> Duplicar</button>
            {!terminal ? (
              <button className="btn-ghost text-red-700" onClick={cancel}><Ban className="h-4 w-4" /> Cancelar</button>
            ) : null}
            <button className="btn-ghost" disabled={reporting} onClick={() => downloadReport('pdf')}>
              {reporting ? <Spinner /> : <FileText className="h-4 w-4" />} PDF
            </button>
            <button className="btn-ghost" onClick={() => downloadReport('xlsx')}><Download className="h-4 w-4" /> Excel</button>
            <button className="btn-ghost" onClick={() => downloadReport('csv')}><Download className="h-4 w-4" /> CSV</button>
          </>
        }
      />

      <Card className="mb-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Badge tone={STATUS_TONE[current.status] || 'slate'}>{current.status_label || current.stage_detail}</Badge>
            <span className="text-xs text-slate-600">{current.stage_detail || '—'}</span>
          </div>
          <span className="text-xs text-slate-500">
            {current.elapsed_s ? `${formatNumber(current.elapsed_s)} s transcurridos` : ''}
            {current.remaining_s ? ` · ~${formatNumber(current.remaining_s)} s restantes` : ''}
          </span>
        </div>
        <div className="mt-2 h-2.5 overflow-hidden rounded-full bg-slate-200">
          <div
            className={`h-full rounded-full transition-all ${current.status === 'error' ? 'bg-red-500' : current.status === 'cancelado' ? 'bg-slate-400' : 'bg-brand-600'}`}
            style={{ width: `${Math.min(100, current.progress || 0)}%` }}
          />
        </div>
        <div className="mt-2 grid gap-2 text-[11px] text-slate-600 sm:grid-cols-4">
          <span>Fold externo <strong>{current.current_outer_fold || 0}/{current.total_outer_folds || experiment.total_outer_folds}</strong></span>
          <span>Trial <strong>{current.current_trial || 0}/{current.trials_per_fold || experiment.trials_per_fold}</strong></span>
          <span>Época <strong>{current.current_epoch || 0}</strong></span>
          <span>Progreso <strong>{(current.progress || 0).toFixed(1)} %</strong></span>
        </div>
        {current.error_message ? <Callout tone="danger" title="Error">{current.error_message}</Callout> : null}
      </Card>

      <Tabs
        tabs={[
          { value: 'monitoreo', label: 'Monitoreo' },
          { value: 'resultados', label: 'Resultados' },
          { value: 'explicabilidad', label: 'Explicabilidad' },
          { value: 'registros', label: 'Registros' },
        ]}
        active={tab}
        onChange={setTab}
      />

      {tab === 'monitoreo' ? (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Stat label="CPU del proceso" value={current.resources?.cpu_percent != null ? `${current.resources.cpu_percent} %` : '—'} hint="Muestreo cada 3 s" />
            <Stat label="RAM" value={current.resources?.ram_mb != null ? `${Math.round(current.resources.ram_mb)} MB` : '—'} tone="sky" />
            <Stat label="Mejor trial" value={current.best_trial?.value != null ? current.best_trial.value.toFixed(4) : '—'} hint={current.best_trial ? `Fold ${current.best_trial.fold} · trial ${current.best_trial.trial}` : 'Sin trials'} tone="violet" />
            <Stat label="Trials ejecutados" value={formatNumber(live.trials_total || 0)} tone="amber" />
          </div>

          <Callout tone="info" title="Métricas internas, no externas">
            Las curvas de esta pestaña corresponden a la optimización y al reentrenamiento. El rendimiento del modelo solo se
            mide en la pestaña Resultados, con la evaluación externa única de cada fold.
          </Callout>

          <div className="grid gap-4 lg:grid-cols-2">
            {innerCurves.length ? (
              <TrainingCurves
                series={innerCurves}
                title="Pérdida de validación interna"
                hint="Folds internos del fold externo en curso"
              />
            ) : null}
            {foldsForChart.length ? (
              <TrainingCurves series={foldsForChart} title="Pérdida de reentrenamiento" hint="Sobre todo outer_train" />
            ) : null}
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <SectionTitle hint="Un trial = una configuración evaluada en los tres folds internos.">Trials por fold</SectionTitle>
              {live.optuna?.length ? (
                <table className="min-w-full text-[11px]">
                  <thead className="bg-slate-50">
                    <tr>
                      <th className="th">Fold</th>
                      <th className="th">Trial</th>
                      <th className="th text-right">Valor interno</th>
                      <th className="th text-right">Mejor acumulado</th>
                      <th className="th">Estado</th>
                    </tr>
                  </thead>
                  <tbody>
                    {live.optuna.flatMap((fold) =>
                      fold.points.map((point) => (
                        <tr key={`${fold.fold}-${point.trial}`} className="border-t border-slate-100">
                          <td className="td">{fold.fold}</td>
                          <td className="td">{point.trial}</td>
                          <td className="td text-right tabular-nums">{point.value != null ? point.value.toFixed(4) : '—'}</td>
                          <td className="td text-right tabular-nums">{point.best != null ? point.best.toFixed(4) : '—'}</td>
                          <td className="td"><Badge tone={point.state === 'complete' ? 'green' : 'amber'}>{point.state}</Badge></td>
                        </tr>
                      )),
                    )}
                  </tbody>
                </table>
              ) : (
                <p className="text-xs text-slate-500">Todavía no hay trials registrados.</p>
              )}
            </Card>
            <Card>
              <SectionTitle hint="Últimas dos filas escritas por el motor.">Últimas métricas</SectionTitle>
              {current.last_metrics?.length ? (
                <table className="min-w-full text-[11px]">
                  <thead className="bg-slate-50">
                    <tr>
                      <th className="th">Fold</th>
                      <th className="th">Época</th>
                      <th className="th">Fase</th>
                      <th className="th">Split</th>
                      <th className="th text-right">Pérdida</th>
                      <th className="th text-right">Accuracy</th>
                      <th className="th text-right">F1 macro</th>
                    </tr>
                  </thead>
                  <tbody>
                    {current.last_metrics.map((row, index) => (
                      <tr key={index} className="border-t border-slate-100">
                        <td className="td">{row.outer_fold}</td>
                        <td className="td">{row.epoch}</td>
                        <td className="td">{row.phase}</td>
                        <td className="td">{row.split}</td>
                        <td className="td text-right tabular-nums">{row.loss}</td>
                        <td className="td text-right tabular-nums">{row.accuracy}</td>
                        <td className="td text-right tabular-nums">{row.f1_macro}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <p className="text-xs text-slate-500">Sin métricas todavía.</p>
              )}
            </Card>
          </div>
        </div>
      ) : null}

      {tab === 'resultados' ? (
        loadingResults ? (
          <div className="flex items-center justify-center gap-2 py-12 text-sm text-slate-500"><Spinner /> Calculando resultados y figuras…</div>
        ) : !results?.folds?.length ? (
          <EmptyState message="Todavía no hay evaluaciones externas" hint="Los resultados aparecen cuando el primer fold externo termina su evaluación única." />
        ) : (
          <div className="space-y-4">
            <Card>
              <SectionTitle hint="Cada fila es una evaluación externa independiente; la media y la desviación resumen los folds.">
                Resultados externos por fold
              </SectionTitle>
              <div className="overflow-x-auto">
                <table className="min-w-full text-[11px]">
                  <thead className="bg-slate-50">
                    <tr>
                      <th className="th">Fold</th>
                      {Object.keys(METRIC_LABELS).map((metric) => (
                        <th key={metric} className="th text-right">{METRIC_LABELS[metric]}</th>
                      ))}
                      <th className="th text-right">n</th>
                    </tr>
                  </thead>
                  <tbody>
                    {results.folds.map((fold) => (
                      <tr key={fold.fold} className="border-t border-slate-100">
                        <td className="td font-semibold">Outer {fold.fold}</td>
                        {Object.keys(METRIC_LABELS).map((metric) => (
                          <td key={metric} className="td text-right tabular-nums">
                            {fold.metrics[metric] != null ? Number(fold.metrics[metric]).toFixed(4) : '—'}
                          </td>
                        ))}
                        <td className="td text-right tabular-nums">{fold.n_samples}</td>
                      </tr>
                    ))}
                    <tr className="border-t-2 border-brand-200 bg-brand-50/50 font-semibold">
                      <td className="td">Media</td>
                      {Object.keys(METRIC_LABELS).map((metric) => (
                        <td key={metric} className="td text-right tabular-nums">
                          {results.aggregate[metric]?.mean != null ? results.aggregate[metric].mean.toFixed(4) : '—'}
                        </td>
                      ))}
                      <td className="td" />
                    </tr>
                    <tr className="bg-brand-50/30">
                      <td className="td">Desv. estándar</td>
                      {Object.keys(METRIC_LABELS).map((metric) => (
                        <td key={metric} className="td text-right tabular-nums">
                          {results.aggregate[metric]?.std != null ? results.aggregate[metric].std.toFixed(4) : '—'}
                        </td>
                      ))}
                      <td className="td" />
                    </tr>
                  </tbody>
                </table>
              </div>
            </Card>

            <div className="grid gap-4 lg:grid-cols-2">
              <FoldBars folds={results.folds} metric="f1_macro" />
              <MetricComparison
                values={Object.fromEntries(
                  Object.keys(METRIC_LABELS).map((metric) => [METRIC_LABELS[metric], results.aggregate[metric]?.mean]),
                )}
              />
              <RocChart roc={results.curves?.roc} />
              <CalibrationChart bins={results.curves?.calibration} />
              <OptunaChart series={results.optuna} />
              <ConfusionHeatmap matrix={results.confusion} classes={results.classes} />
            </div>

            {results.figures?.length ? (
              <Card>
                <SectionTitle hint="Cada figura incluye procedimiento, resultado observado e interpretación.">
                  Figuras del experimento
                </SectionTitle>
                <div className="grid gap-4 lg:grid-cols-2">
                  {results.figures.map((figure) => (
                    <figure key={figure.path} className="overflow-hidden rounded-xl border border-slate-200">
                      <img src={figure.path} alt={figure.title} className="w-full bg-white" />
                      <figcaption className="space-y-1 p-3 text-[11px] text-slate-600">
                        <p className="text-xs font-bold text-brand-900">{figure.title}</p>
                        <p>{figure.description}</p>
                        <p><span className="font-semibold">Variables:</span> {(figure.variables || []).join(', ')} · <span className="font-semibold">n:</span> {figure.observations}</p>
                        <p><span className="font-semibold">Procedimiento:</span> {figure.procedure}</p>
                        <p><span className="font-semibold">Resultado:</span> {figure.observed}</p>
                        <p className="text-brand-800"><span className="font-semibold">Interpretación:</span> {figure.interpretation}</p>
                        <p className="text-slate-500"><span className="font-semibold">Limitaciones:</span> {figure.limitations}</p>
                      </figcaption>
                    </figure>
                  ))}
                </div>
              </Card>
            ) : null}

            <Card>
              <SectionTitle hint="Generadas exclusivamente con los números del experimento.">
                <span className="inline-flex items-center gap-1"><Lightbulb className="h-4 w-4" /> Interpretación automática de resultados</span>
              </SectionTitle>
              <div className="space-y-3">
                {(results.interpretations || []).map((item) => (
                  <div key={item.id} className="rounded-xl border border-slate-200 p-3">
                    <p className="text-sm font-bold text-brand-900">{item.id}. {item.title}</p>
                    <p className="mt-1 text-sm leading-relaxed text-slate-700">{item.text}</p>
                  </div>
                ))}
              </div>
            </Card>

            <div className="grid gap-4 lg:grid-cols-2">
              <Card>
                <SectionTitle hint="Peores predicciones por confianza.">Falsos positivos y baja confianza</SectionTitle>
                <table className="min-w-full text-[11px]">
                  <thead className="bg-slate-50">
                    <tr>
                      <th className="th">Imagen</th>
                      <th className="th">Fold</th>
                      <th className="th">Real</th>
                      <th className="th">Predicho</th>
                      <th className="th text-right">Confianza</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(results.errors?.low_confidence || []).map((item) => (
                      <tr key={`${item.uid}-${item.fold}`} className="border-t border-slate-100">
                        <td className="td font-mono">{item.uid}</td>
                        <td className="td">{item.fold}</td>
                        <td className="td">{item.real}</td>
                        <td className="td">{item.predicted}</td>
                        <td className="td text-right tabular-nums">{(item.confidence * 100).toFixed(1)} %</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </Card>
              <Card>
                <SectionTitle hint="Checkpoint guardado por fold externo.">Checkpoints</SectionTitle>
                {results.checkpoints?.length ? (
                  <table className="min-w-full text-[11px]">
                    <thead className="bg-slate-50">
                      <tr>
                        <th className="th">Fold</th>
                        <th className="th text-right">Épocas</th>
                        <th className="th text-right">Tamaño</th>
                        <th className="th">SHA-256</th>
                        <th className="th" />
                      </tr>
                    </thead>
                    <tbody>
                      {results.checkpoints.map((item) => (
                        <tr key={item.fold} className="border-t border-slate-100">
                          <td className="td">{item.fold}</td>
                          <td className="td text-right tabular-nums">{item.epoch}</td>
                          <td className="td text-right tabular-nums">{(item.size_bytes / 1048576).toFixed(1)} MB</td>
                          <td className="td font-mono text-[10px]">{item.sha256?.slice(0, 16)}…</td>
                          <td className="td text-right">
                            <button
                              className="text-brand-700 hover:underline"
                              onClick={async () => {
                                const blob = await api.blob(`/training/experiments/${id}/checkpoints/${item.fold}`)
                                await downloadBlob(blob, `${experiment.code}_fold_${item.fold}.pt`)
                              }}
                            >
                              Descargar
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : (
                  <p className="text-xs text-slate-500">Sin checkpoints.</p>
                )}
              </Card>
            </div>
          </div>
        )
      ) : null}

      {tab === 'explicabilidad' ? (
        <div className="space-y-4">
          <Callout tone="warning" title="Qué muestra y qué no muestra el mapa">
            Grad-CAM e Integrated Gradients señalan las regiones que más influyen en la respuesta del modelo. No demuestran
            causalidad ni verifican la presencia de un fenómeno ambiental.
          </Callout>
          <Card>
            <SectionTitle hint="Se elige una predicción de un fold externo y se calcula el mapa con el checkpoint de ese fold.">
              Generar explicación
            </SectionTitle>
            <div className="grid gap-3 md:grid-cols-4">
              <Field label="Imagen">
                <Select
                  value={explainForm.image_uid}
                  onChange={(value) => setExplainForm({ ...explainForm, image_uid: value })}
                  options={predictions.slice(0, 80).map((item) => ({
                    value: item.image_uid,
                    label: `${item.image_uid} · real ${item.real}${item.correct ? '' : ' (error)'}`,
                  }))}
                  placeholder="Seleccione una imagen"
                />
              </Field>
              <Field label="Fold externo">
                <Select
                  value={explainForm.outer_fold}
                  onChange={(value) => setExplainForm({ ...explainForm, outer_fold: value })}
                  options={[...new Set(predictions.map((item) => item.fold))].map((fold) => ({ value: fold, label: `Fold ${fold}` }))}
                  placeholder="Último disponible"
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
              <div className="flex items-end">
                <button className="btn-primary w-full justify-center" onClick={runExplain} disabled={explaining || !predictions.length}>
                  {explaining ? <Spinner /> : <Sparkles className="h-4 w-4" />} Explicar
                </button>
              </div>
            </div>

            {explanation ? (
              <div className="mt-4 grid gap-3 lg:grid-cols-3">
                <figure className="rounded-xl border border-slate-200 p-2">
                  <img src={explanation.original_path} alt="original" className="w-full rounded-lg" />
                  <figcaption className="mt-1 text-center text-[11px] text-slate-500">Imagen original</figcaption>
                </figure>
                <figure className="rounded-xl border border-slate-200 p-2">
                  <img src={explanation.heatmap_path} alt="mapa" className="w-full rounded-lg" />
                  <figcaption className="mt-1 text-center text-[11px] text-slate-500">Mapa de activación</figcaption>
                </figure>
                <figure className="rounded-xl border border-slate-200 p-2">
                  <img src={explanation.overlay_path} alt="superposición" className="w-full rounded-lg" />
                  <figcaption className="mt-1 text-center text-[11px] text-slate-500">Superposición</figcaption>
                </figure>
                <div className="lg:col-span-3">
                  <div className="grid gap-2 text-[11px] text-slate-700 sm:grid-cols-4">
                    <span><strong>Clase real:</strong> {explanation.real_label}</span>
                    <span><strong>Predicción:</strong> {explanation.predicted_label}</span>
                    <span><strong>Confianza:</strong> {(explanation.confidence * 100).toFixed(1)} %</span>
                    <span><strong>Método:</strong> {explanation.method === 'grad_cam' ? 'Grad-CAM' : 'Integrated Gradients'}</span>
                  </div>
                  <p className="mt-2 rounded-lg bg-brand-50/70 px-3 py-2 text-[11px] leading-relaxed text-brand-900">
                    {explanation.interpretation}
                  </p>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {(explanation.top_regions || []).map((region) => (
                      <Badge key={region.region} tone="slate">{region.region}: {(region.share * 100).toFixed(1)} %</Badge>
                    ))}
                  </div>
                </div>
              </div>
            ) : null}
          </Card>

          <Card>
            <SectionTitle hint="Explicaciones guardadas en la base de datos.">
              Explicaciones registradas ({explanations.length})
            </SectionTitle>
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
              <p className="text-xs text-slate-500">Aún no hay explicaciones generadas.</p>
            )}
          </Card>

          <Card>
            <SectionTitle hint="Errores del modelo, candidatos a revisión.">Predicciones incorrectas en los folds externos</SectionTitle>
            <div className="overflow-x-auto">
              <table className="min-w-full text-[11px]">
                <thead className="bg-slate-50">
                  <tr>
                    <th className="th">Imagen</th>
                    <th className="th">Fold</th>
                    <th className="th">Real</th>
                    <th className="th">Predicho</th>
                    <th className="th text-right">Confianza</th>
                    <th className="th" />
                  </tr>
                </thead>
                <tbody>
                  {predictions.filter((item) => !item.correct).slice(0, 15).map((item) => (
                    <tr key={`${item.image_uid}-${item.fold}`} className="border-t border-slate-100">
                      <td className="td font-mono">{item.image_uid}</td>
                      <td className="td">{item.fold}</td>
                      <td className="td">{item.real}</td>
                      <td className="td">{item.predicted}</td>
                      <td className="td text-right tabular-nums">{(item.confidence * 100).toFixed(1)} %</td>
                      <td className="td text-right">
                        <button
                          className="inline-flex items-center gap-1 text-brand-700 hover:underline"
                          onClick={() => { setExplainForm({ ...explainForm, image_uid: item.image_uid, outer_fold: item.fold }); runExplain() }}
                        >
                          <Eye className="h-3 w-3" /> Explicar
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      ) : null}

      {tab === 'registros' ? (
        <Card>
          <SectionTitle hint="Mensajes del motor y cola del archivo de log.">
            <span className="inline-flex items-center gap-1"><ScrollText className="h-4 w-4" /> Registros</span>
          </SectionTitle>
          {!logs ? (
            <div className="flex items-center gap-2 py-6 text-sm text-slate-500"><Spinner /> Cargando…</div>
          ) : (
            <>
              <div className="max-h-80 overflow-y-auto rounded-lg border border-slate-200 bg-slate-950 p-3 font-mono text-[11px] text-slate-100">
                {(logs.items || []).map((item) => (
                  <div key={item.id} className={item.level === 'error' ? 'text-red-300' : item.level === 'warning' ? 'text-amber-300' : ''}>
                    <span className="text-slate-500">[{String(item.created_at || '').slice(11, 19)}] </span>
                    {item.message}
                  </div>
                ))}
                {!logs.items?.length ? <p className="text-slate-400">Sin mensajes registrados.</p> : null}
              </div>
              {logs.file_tail ? (
                <details className="mt-3">
                  <summary className="cursor-pointer text-xs font-semibold text-brand-800">Cola del archivo de log</summary>
                  <pre className="mt-2 max-h-60 overflow-auto rounded-lg bg-slate-50 p-3 text-[10px] text-slate-700">{logs.file_tail}</pre>
                </details>
              ) : null}
            </>
          )}
        </Card>
      ) : null}
    </div>
  )
}
