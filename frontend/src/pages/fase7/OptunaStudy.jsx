import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  ArrowLeft,
  BarChart3,
  Download,
  Pause,
  Play,
  RefreshCw,
  ScrollText,
  Settings2,
  Table as TableIcon,
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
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

const SERIES = ['#1a3d2b', '#2d6a4f', '#58a377', '#8bc3a0', '#c97b4a', '#d69e2e', '#2b6cb0', '#6b7280']
const TOOLTIP = { contentStyle: { borderRadius: 10, border: '1px solid #d8e2dc', fontSize: 12 } }
const STATE_TONE = { COMPLETE: 'green', RUNNING: 'amber', PRUNED: 'blue', FAIL: 'red', WAITING: 'slate' }

export default function OptunaStudy() {
  const { id } = useParams()
  const toast = useToast()
  const [tab, setTab] = useState('monitoreo')
  const [study, setStudy] = useState(null)
  const [trials, setTrials] = useState(null)
  const [plots, setPlots] = useState(null)
  const [logs, setLogs] = useState([])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [filter, setFilter] = useState({ state: '', search: '', sort: 'number', order: 'desc', page: 1 })
  const [live, setLive] = useState(false)
  const [trialDetail, setTrialDetail] = useState(null)
  const [note, setNote] = useState('')
  const [xParam, setXParam] = useState('')
  const [yParam, setYParam] = useState('')

  const loadStudy = useCallback(async () => {
    try {
      const data = await api.get(`/optuna/studies/${id}`)
      setStudy(data)
      setLogs(data.logs || [])
      if (!xParam && data.parameters?.length) {
        const numeric = data.parameters.filter((param) => ['float', 'int', 'log_float', 'log_int'].includes(param.param_type))
        if (numeric[0]) setXParam(numeric[0].name)
        if (numeric[1]) setYParam(numeric[1].name)
      }
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar el estudio')
    }
  }, [id, toast, xParam])

  const loadTrials = useCallback(async () => {
    try {
      const data = await api.get(`/optuna/studies/${id}/trials`, {
        state: filter.state || undefined,
        search: filter.search || undefined,
        sort: filter.sort,
        order: filter.order,
        page: filter.page,
        page_size: 10,
      })
      setTrials(data)
    } catch (err) {
      toast.error(err.detail || 'No se pudieron cargar los trials')
    }
  }, [id, filter, toast])

  const loadPlots = useCallback(async () => {
    try {
      const data = await api.get(`/optuna/studies/${id}/plots`, { x_param: xParam || undefined, y_param: yParam || undefined })
      setPlots(data)
    } catch (err) {
      toast.error(err.detail || 'No se pudieron calcular las visualizaciones')
    }
  }, [id, xParam, yParam, toast])

  useEffect(() => {
    setLoading(true)
    Promise.all([loadStudy(), loadTrials()]).finally(() => setLoading(false))
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { loadTrials() }, [loadTrials])
  useEffect(() => { if (tab === 'resultados') loadPlots() }, [tab, loadPlots])

  useEffect(() => {
    if (!study) return
    // EventSource no existe en todos los entornos (por ejemplo, jsdom); sin SSE se usa el refresco manual.
    if (typeof EventSource === 'undefined') {
      setLive(false)
      return undefined
    }
    const token = window.localStorage.getItem('symos_token') || ''
    const source = new EventSource(`${window.location.origin}/api/optuna/studies/${id}/stream?token=${encodeURIComponent(token)}`)
    source.onopen = () => setLive(true)
    source.onerror = () => { setLive(false); source.close() }
    source.onmessage = (event) => {
      const data = JSON.parse(event.data)
      setStudy((current) => (current ? { ...current, ...data } : current))
      if (data.status && data.status !== 'ejecutando') {
        setLive(false)
        source.close()
        loadStudy()
        loadTrials()
      }
    }
    return () => source.close()
  }, [id, study?.id]) // eslint-disable-line react-hooks/exhaustive-deps

  const start = async () => {
    setBusy(true)
    try {
      await api.post(`/optuna/studies/${id}/optimize`, {})
      toast.success('Optimización iniciada')
      await loadStudy()
    } catch (err) {
      toast.error(err.detail || 'No se pudo iniciar')
    } finally {
      setBusy(false)
    }
  }

  const stop = async () => {
    setBusy(true)
    try {
      const result = await api.post(`/optuna/studies/${id}/stop`, {})
      toast.info(result.note || 'Detención solicitada')
      await loadStudy()
    } catch (err) {
      toast.error(err.detail || 'No se pudo detener')
    } finally {
      setBusy(false)
    }
  }

  const exportFile = async (format) => {
    try {
      const blob = await api.blob(`/optuna/studies/${id}/export?format=${format}`)
      await downloadBlob(blob, `${study.code}.${format}`)
      toast.success(`Exportación ${format.toUpperCase()} descargada`)
    } catch (err) {
      toast.error(err.detail || 'No se pudo exportar')
    }
  }

  const openTrial = async (number) => {
    try {
      const data = await api.get(`/optuna/studies/${id}/trials/${number}`)
      setTrialDetail(data)
      setNote(data.note || '')
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar el trial')
    }
  }

  const saveNote = async () => {
    try {
      await api.post(`/optuna/studies/${id}/trials/${trialDetail.number}/note`, { note })
      toast.success('Anotación guardada')
      setTrialDetail({ ...trialDetail, note })
    } catch (err) {
      toast.error(err.detail || 'No se pudo guardar la nota')
    }
  }

  const historyData = useMemo(() => plots?.history?.series || [], [plots])
  const parallelData = useMemo(() => plots?.parallel?.rows || [], [plots])

  if (loading && !study) {
    return <div className="flex items-center justify-center gap-2 py-20 text-sm text-slate-500"><Spinner /> Cargando estudio…</div>
  }
  if (!study) return <EmptyState message="Estudio no encontrado" />

  const stats = plots?.statistics || study.statistics
  const numericParams = (study.parameters || []).filter((param) => ['float', 'int', 'log_float', 'log_int'].includes(param.param_type))

  return (
    <div>
      <PageHeader
        icon={BarChart3}
        title={`${study.code} · ${study.name}`}
        subtitle={`${study.objective_code} · ${study.model_code} · ${study.metric} (${study.direction}) · sampler ${study.sampler} · ${study.trials_done}/${study.max_trials} trials`}
        actions={
          <>
            <Link className="btn-ghost" to="/optuna"><ArrowLeft className="h-4 w-4" /> Volver</Link>
            <button className="btn-ghost" onClick={() => { loadStudy(); loadTrials() }}><RefreshCw className="h-4 w-4" /> Actualizar</button>
            {study.status === 'ejecutando' || live ? (
              <button className="btn-primary" onClick={stop} disabled={busy}><Pause className="h-4 w-4" /> Detener</button>
            ) : (
              <button className="btn-primary" onClick={start} disabled={busy}><Play className="h-4 w-4" /> Iniciar optimización</button>
            )}
          </>
        }
      />

      <div className="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <Stat label="Estado" value={study.status} tone={study.status === 'completado' ? 'brand' : 'amber'} hint={live ? 'en vivo' : 'sin conexión SSE'} />
        <Stat label="Trials completados" value={`${study.trials_done}/${study.max_trials}`} hint={`${study.trials_pruned} pruned · ${study.trials_failed} fallidos`} />
        <Stat label="Mejor valor" value={study.best_value ?? '—'} hint={study.best_trial != null ? `trial ${study.best_trial}` : ''} tone="brand" />
        <Stat label="Progreso" value={`${Math.round((study.progress || 0) * 100)} %`} />
        <Stat label="Tiempo" value={study.elapsed_s ? `${study.elapsed_s} s` : '—'} />
      </div>

      <Tabs
        tabs={[
          { value: 'monitoreo', label: 'Monitoreo' },
          { value: 'resultados', label: 'Resultados' },
          { value: 'configuracion', label: 'Configuración' },
        ]}
        active={tab}
        onChange={setTab}
      />

      {tab === 'monitoreo' ? (
        <div className="space-y-4">
          <Card>
            <SectionTitle hint="Actualización automática mediante Server-Sent Events cuando el estudio se ejecuta.">
              <span className="inline-flex items-center gap-1"><TableIcon className="h-4 w-4" /> Trials ({trials?.total ?? 0})</span>
            </SectionTitle>
            <div className="mb-2 grid gap-2 md:grid-cols-4">
              <Field label="Estado">
                <Select
                  value={filter.state}
                  onChange={(value) => setFilter({ ...filter, state: value, page: 1 })}
                  options={[{ value: '', label: 'Todos' }, ...(trials?.states || []).map((state) => ({ value: state, label: state }))]}
                />
              </Field>
              <Field label="Buscar"><input className="input" value={filter.search} onChange={(event) => setFilter({ ...filter, search: event.target.value, page: 1 })} /></Field>
              <Field label="Ordenar por">
                <Select
                  value={filter.sort}
                  onChange={(value) => setFilter({ ...filter, sort: value })}
                  options={[{ value: 'number', label: 'Número de trial' }, { value: 'value', label: 'Valor objetivo' }, { value: 'duration', label: 'Duración' }]}
                />
              </Field>
              <Field label="Sentido">
                <Select
                  value={filter.order}
                  onChange={(value) => setFilter({ ...filter, order: value })}
                  options={[{ value: 'desc', label: 'Descendente' }, { value: 'asc', label: 'Ascendente' }]}
                />
              </Field>
            </div>
            {!trials?.items?.length ? (
              <p className="py-4 text-center text-[11px] text-slate-500">Sin trials. Inicie la optimización.</p>
            ) : (
              <table className="min-w-full text-[11px]">
                <thead className="bg-slate-50">
                  <tr>
                    <th className="th text-right">Trial</th><th className="th">Estado</th>
                    <th className="th text-right">Valor</th><th className="th">Hiperparámetros</th>
                    <th className="th text-right">Duración</th><th className="th">Inicio</th><th className="th" />
                  </tr>
                </thead>
                <tbody>
                  {trials.items.map((row) => (
                    <tr key={row.number} className="border-t border-slate-100">
                      <td className="td text-right tabular-nums">{row.number}</td>
                      <td className="td"><Badge tone={STATE_TONE[row.state] || 'slate'}>{row.state}</Badge></td>
                      <td className="td text-right tabular-nums">{row.value ?? '—'}</td>
                      <td className="td max-w-[280px] truncate font-mono text-[10px]">
                        {Object.entries(row.params || {}).map(([key, value]) => `${key}=${value}`).join(' · ')}
                      </td>
                      <td className="td text-right tabular-nums">{row.duration_s ?? '—'}</td>
                      <td className="td whitespace-nowrap">{String(row.started_at || '').slice(11, 19)}</td>
                      <td className="td text-right"><button className="font-semibold text-brand-700 hover:underline" onClick={() => openTrial(row.number)}>Ver</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            <div className="mt-2 flex items-center justify-between text-[11px] text-slate-500">
              <span>{trials?.note}</span>
              <div className="flex gap-2">
                <button className="btn-ghost" disabled={(trials?.page || 1) <= 1} onClick={() => setFilter({ ...filter, page: filter.page - 1 })}>Anterior</button>
                <span>Página {trials?.page} de {Math.max(1, Math.ceil((trials?.total || 0) / (trials?.page_size || 10)))}</span>
                <button className="btn-ghost" disabled={(trials?.page || 1) * (trials?.page_size || 10) >= (trials?.total || 0)} onClick={() => setFilter({ ...filter, page: filter.page + 1 })}>Siguiente</button>
              </div>
            </div>
          </Card>

          <Card>
            <SectionTitle><span className="inline-flex items-center gap-1"><ScrollText className="h-4 w-4" /> Registro de eventos</span></SectionTitle>
            <div className="max-h-56 space-y-0.5 overflow-auto font-mono text-[10px]">
              {logs.length ? logs.map((row, index) => (
                <p key={index} className={row.level === 'ERROR' ? 'text-red-700' : row.level === 'WARNING' ? 'text-amber-700' : 'text-slate-600'}>
                  {String(row.created_at || '').slice(11, 19)} [{row.level}] {row.message}
                </p>
              )) : <p className="text-slate-500">Sin eventos registrados.</p>}
            </div>
          </Card>

          {study.error_message ? <Callout tone="danger" title="Error de ejecución">{study.error_message}</Callout> : null}
        </div>
      ) : null}

      {tab === 'resultados' ? (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Stat label="Mejor valor" value={stats?.best_value ?? '—'} tone="brand" />
            <Stat label="Peor valor" value={stats?.worst_value ?? '—'} />
            <Stat label="Media" value={stats?.mean ?? '—'} hint={`mediana ${stats?.median ?? '—'}`} />
            <Stat label="Desviación estándar" value={stats?.std ?? '—'} />
            <Stat label="Completados" value={stats?.complete ?? 0} />
            <Stat label="Descartados (pruned)" value={stats?.pruned ?? 0} tone="sky" />
            <Stat label="Fallidos" value={stats?.failed ?? 0} tone={stats?.failed ? 'amber' : 'brand'} />
            <Stat label="Tiempo medio por trial" value={stats?.mean_duration_s ? `${stats.mean_duration_s} s` : '—'} />
          </div>

          <Card>
            <SectionTitle hint="Evolución del objetivo y mejor valor acumulado.">Historia de optimización</SectionTitle>
            {plots?.history?.available ? (
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={historyData} margin={{ top: 8, right: 12, bottom: 18, left: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                    <XAxis dataKey="trial" tick={{ fontSize: 10 }} label={{ value: 'Trial', position: 'insideBottom', offset: -8, fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 10 }} />
                    <Tooltip {...TOOLTIP} />
                    <Line type="monotone" dataKey="value" name="Valor" stroke="#8bc3a0" strokeWidth={1.4} dot={{ r: 2 }} />
                    <Line type="stepAfter" dataKey="best" name="Mejor acumulado" stroke="#c97b4a" strokeWidth={1.8} dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            ) : <p className="text-[11px] text-slate-500">{plots?.history?.reason}</p>}
          </Card>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <SectionTitle hint="Método: reducción media de impureza de Optuna.">Importancia de hiperparámetros</SectionTitle>
              {plots?.importance?.available ? (
                <>
                  <div className="h-56">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={plots.importance.items} layout="vertical" margin={{ top: 8, right: 16, bottom: 8, left: 40 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                        <XAxis type="number" tick={{ fontSize: 10 }} />
                        <YAxis type="category" dataKey="param" tick={{ fontSize: 10 }} width={110} />
                        <Tooltip {...TOOLTIP} />
                        <Bar dataKey="importance" fill="#2d6a4f" radius={[0, 5, 5, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                  <p className="mt-1 text-[10px] text-slate-500">{plots.importance.note}</p>
                </>
              ) : <p className="text-[11px] text-slate-500">{plots?.importance?.reason}</p>}
            </Card>

            <Card>
              <SectionTitle hint="Distribución acumulada de los valores objetivo.">EDF</SectionTitle>
              {plots?.edf?.available ? (
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={plots.edf.points} margin={{ top: 8, right: 12, bottom: 18, left: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                      <XAxis dataKey="value" tick={{ fontSize: 10 }} />
                      <YAxis tick={{ fontSize: 10 }} domain={[0, 1]} />
                      <Tooltip {...TOOLTIP} />
                      <Line type="stepAfter" dataKey="fraction" name="Proporción" stroke="#1a3d2b" strokeWidth={1.6} dot={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              ) : <p className="text-[11px] text-slate-500">{plots?.edf?.reason}</p>}
            </Card>
          </div>

          <Card>
            <SectionTitle hint="Cada línea es un trial; el color indica el valor objetivo.">Coordenadas paralelas</SectionTitle>
            {plots?.parallel?.available ? (
              <div className="overflow-x-auto">
                <table className="min-w-full text-[10px]">
                  <thead className="bg-slate-50">
                    <tr><th className="th">Trial</th>{plots.parallel.params.map((name) => <th key={name} className="th">{name}</th>)}<th className="th text-right">Valor</th></tr>
                  </thead>
                  <tbody>
                    {parallelData.slice(0, 20).map((row) => (
                      <tr key={row.trial} className="border-t border-slate-100">
                        <td className="td">{row.trial}</td>
                        {plots.parallel.params.map((name) => <td key={name} className="td tabular-nums">{row[name] ?? '—'}</td>)}
                        <td className="td text-right tabular-nums font-semibold">{row.value}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <p className="text-[11px] text-slate-500">{plots?.parallel?.reason}</p>}
          </Card>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <SectionTitle hint="Dispersión de un hiperparámetro frente al objetivo.">Dispersión y contorno</SectionTitle>
              <div className="mb-2 grid gap-2 md:grid-cols-2">
                <Field label="Parámetro X">
                  <Select value={xParam} onChange={setXParam} options={numericParams.map((param) => ({ value: param.name, label: param.name }))} />
                </Field>
                <Field label="Parámetro Y">
                  <Select value={yParam} onChange={setYParam} options={[{ value: '', label: '—' }, ...numericParams.map((param) => ({ value: param.name, label: param.name }))]} />
                </Field>
              </div>
              {plots?.scatter?.available ? (
                <div className="h-52">
                  <ResponsiveContainer width="100%" height="100%">
                    <ScatterChart margin={{ top: 8, right: 12, bottom: 18, left: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                      <XAxis type="number" dataKey="param" name={plots.scatter.param} tick={{ fontSize: 10 }} />
                      <YAxis type="number" dataKey="value" name="Objetivo" tick={{ fontSize: 10 }} />
                      <ZAxis range={[30, 30]} />
                      <Tooltip {...TOOLTIP} />
                      <Scatter data={plots.scatter.points} fill="#2d6a4f" />
                    </ScatterChart>
                  </ResponsiveContainer>
                </div>
              ) : <p className="text-[11px] text-slate-500">{plots?.scatter?.reason}</p>}
              {plots?.contour?.available ? (
                <div className="mt-3 overflow-x-auto">
                  <table className="text-[9px]">
                    <tbody>
                      {plots.contour.grid.map((row, rowIndex) => (
                        <tr key={rowIndex}>
                          {row.map((value, columnIndex) => (
                            <td
                              key={columnIndex}
                              className="h-6 w-8 border border-white text-center"
                              style={{ backgroundColor: value == null ? '#f8fafc' : `rgba(45,106,79,${Math.min(0.9, 0.15 + Math.abs(value) * 0.6)})` }}
                              title={`${plots.contour.x_param} ${plots.contour.x_edges[columnIndex]} · ${plots.contour.y_param} ${plots.contour.y_edges[rowIndex]} → ${value}`}
                            >
                              {value == null ? '' : Number(value).toFixed(2)}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <p className="mt-1 text-[10px] text-slate-500">{plots.contour.note}</p>
                </div>
              ) : <p className="mt-2 text-[11px] text-slate-500">{plots?.contour?.reason}</p>}
            </Card>

            <Card>
              <SectionTitle hint="Ordenado por el valor objetivo en la dirección del estudio.">Mejores configuraciones</SectionTitle>
              {plots?.ranking?.available ? (
                <table className="min-w-full text-[11px]">
                  <thead className="bg-slate-50">
                    <tr><th className="th text-right">#</th><th className="th text-right">Trial</th><th className="th text-right">Valor</th><th className="th">Hiperparámetros</th></tr>
                  </thead>
                  <tbody>
                    {plots.ranking.rows.map((row) => (
                      <tr key={row.trial} className="border-t border-slate-100">
                        <td className="td text-right">{row.rank}</td>
                        <td className="td text-right">{row.trial}</td>
                        <td className="td text-right tabular-nums">{row.value}</td>
                        <td className="td font-mono text-[10px]">{Object.entries(row.params).map(([key, value]) => `${key}=${value}`).join(' · ')}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : <p className="text-[11px] text-slate-500">{plots?.ranking?.reason}</p>}
            </Card>
          </div>

          <Card>
            <SectionTitle>Exportación</SectionTitle>
            <div className="flex flex-wrap gap-2">
              {['csv', 'xlsx', 'json', 'png', 'svg', 'pdf'].map((format) => (
                <button key={format} className="btn-ghost" onClick={() => exportFile(format)}>
                  <Download className="h-4 w-4" /> {format.toUpperCase()}
                </button>
              ))}
            </div>
            <p className="mt-2 text-[10px] text-slate-500">
              CSV y Excel con los trials; JSON con la configuración completa; PNG y SVG con los gráficos;
              PDF con el resumen del estudio y sus limitaciones.
            </p>
          </Card>
        </div>
      ) : null}

      {tab === 'configuracion' ? (
        <div className="space-y-4">
          <Card>
            <SectionTitle><span className="inline-flex items-center gap-1"><Settings2 className="h-4 w-4" /> Configuración del estudio</span></SectionTitle>
            <div className="grid gap-1 text-[11px] text-slate-700 sm:grid-cols-2">
              <p><strong>Objetivo:</strong> {study.objective_code}</p>
              <p><strong>Modelo:</strong> {study.model_code}</p>
              <p><strong>Dataset:</strong> {study.dataset_id}</p>
              <p><strong>Métrica:</strong> {study.metric} ({study.direction})</p>
              <p><strong>Sampler:</strong> {study.sampler} {JSON.stringify(study.sampler_params)}</p>
              <p><strong>Pruner:</strong> {study.pruner} {JSON.stringify(study.pruner_params)}</p>
              <p><strong>Semilla:</strong> {study.seed}</p>
              <p><strong>Trials:</strong> {study.max_trials}</p>
              <p><strong>Validación:</strong> {JSON.stringify(study.validation)}</p>
              <p><strong>Entorno:</strong> {JSON.stringify(study.environment)}</p>
            </div>
          </Card>
          <Card>
            <SectionTitle>Espacio de búsqueda</SectionTitle>
            <table className="min-w-full text-[11px]">
              <thead className="bg-slate-50">
                <tr><th className="th">Parámetro</th><th className="th">Tipo</th><th className="th">Rango / opciones</th><th className="th">Condición</th></tr>
              </thead>
              <tbody>
                {(study.parameters || []).map((param) => (
                  <tr key={param.name} className="border-t border-slate-100">
                    <td className="td font-mono">{param.name}</td>
                    <td className="td">{param.param_type}</td>
                    <td className="td">{param.choices?.length ? param.choices.join(', ') : `${param.low} – ${param.high}`}</td>
                    <td className="td">{param.condition_param ? `${param.condition_param} = ${param.condition_value}` : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
          <Callout tone="info" title="Trazabilidad">
            El estudio conserva modelo, dataset, métrica, sampler, pruner, semilla, espacio de búsqueda,
            protocolo de validación, resultados individuales, mejor trial y versiones de librerías. La
            reproducibilidad no es absoluta: también influyen el hardware y el paralelismo.
          </Callout>
        </div>
      ) : null}

      <Modal open={Boolean(trialDetail)} onClose={() => setTrialDetail(null)} title={trialDetail ? `Trial ${trialDetail.number} · ${trialDetail.state}` : ''} size="lg">
        {trialDetail ? (
          <div className="space-y-2 text-[11px] text-slate-700">
            <p><strong>Valor objetivo:</strong> {trialDetail.value ?? '—'} · <strong>Duración:</strong> {trialDetail.duration ?? '—'} s</p>
            <p><strong>Inicio:</strong> {String(trialDetail.started_at || '').replace('T', ' ').slice(0, 19)}</p>
            <div>
              <p className="font-semibold">Hiperparámetros</p>
              <div className="grid gap-1 sm:grid-cols-2">
                {Object.entries(trialDetail.params || {}).map(([key, value]) => (
                  <p key={key}><span className="font-mono">{key}</span> = {String(value)}</p>
                ))}
              </div>
            </div>
            {trialDetail.intermediate?.length ? (
              <div>
                <p className="font-semibold">Valores intermedios</p>
                <p className="font-mono text-[10px]">{trialDetail.intermediate.map((row) => `${row.step}:${row.value}`).join(' · ')}</p>
              </div>
            ) : null}
            <Field label="Anotación del trial">
              <textarea className="input min-h-16" value={note} onChange={(event) => setNote(event.target.value)} />
            </Field>
            <div className="flex justify-end gap-2">
              <button className="btn-ghost" onClick={() => setTrialDetail(null)}>Cerrar</button>
              <button className="btn-primary" onClick={saveNote}>Guardar anotación</button>
            </div>
          </div>
        ) : null}
      </Modal>
    </div>
  )
}
