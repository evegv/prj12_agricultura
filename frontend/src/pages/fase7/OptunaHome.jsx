import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { FlaskConical, Play, Plus, Sliders, Trash2 } from 'lucide-react'
import { api } from '../../lib/api'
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
  useToast,
} from '../../components/ui'

const EMPTY_PARAM = { name: '', param_type: 'int', low: '', high: '', choices: '', condition_param: '', condition_value: '' }

export default function OptunaHome() {
  const toast = useToast()
  const [catalog, setCatalog] = useState(null)
  const [studies, setStudies] = useState([])
  const [loading, setLoading] = useState(true)
  const [creating, setCreating] = useState(false)
  const [params, setParams] = useState([])
  const [draft, setDraft] = useState({ ...EMPTY_PARAM })
  const [form, setForm] = useState({
    name: '',
    description: '',
    objective_code: 'sklearn_proxy',
    model_code: 'efficientnet_b0',
    dataset_id: '',
    metric: 'f1_macro',
    direction: 'maximize',
    max_trials: 20,
    timeout_s: '',
    seed: 42,
    sampler: 'tpe',
    pruner: 'median',
  })

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [catalogData, list] = await Promise.all([api.get('/optuna/catalog'), api.get('/optuna/studies', { page_size: 20 })])
      setCatalog(catalogData)
      setStudies(list.items)
      setForm((current) => ({
        ...current,
        dataset_id: current.dataset_id || (catalogData.datasets[0]?.id ?? ''),
      }))
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar el módulo Optuna')
    } finally {
      setLoading(false)
    }
  }, [toast])

  useEffect(() => { load() }, [load])

  const objective = catalog?.objectives?.find((item) => item.code === form.objective_code)
  const samplerInfo = catalog?.samplers?.find((item) => item.value === form.sampler)
  const prunerInfo = catalog?.pruners?.find((item) => item.value === form.pruner)

  const addParam = (preset = null) => {
    const source = preset || draft
    const name = (source.name || '').trim()
    if (!name) {
      toast.error('Indique el nombre del hiperparámetro')
      return
    }
    const param = {
      name,
      param_type: source.param_type,
      low: source.low === '' || source.low === undefined ? undefined : Number(source.low),
      high: source.high === '' || source.high === undefined ? undefined : Number(source.high),
      choices: source.param_type === 'categorical'
        ? String(source.choices || '').split(',').map((value) => value.trim()).filter(Boolean)
          .map((value) => (value !== '' && !Number.isNaN(Number(value)) ? Number(value) : value))
        : undefined,
      condition_param: source.condition_param || undefined,
      condition_value: source.condition_value || undefined,
    }
    setParams((current) => [...current.filter((item) => item.name !== name), param])
    setDraft({ ...EMPTY_PARAM })
  }

  const addSuggested = () => {
    (objective?.suggested_params || []).forEach((preset) => {
      setParams((current) => [...current.filter((item) => item.name !== preset.name), preset])
    })
    toast.success(`${objective?.suggested_params?.length || 0} parámetros sugeridos añadidos`)
  }

  const create = async () => {
    if (!form.name.trim()) {
      toast.error('Indique un nombre para el estudio')
      return
    }
    if (!params.length) {
      toast.error('Defina al menos un hiperparámetro')
      return
    }
    setCreating(true)
    try {
      const study = await api.post('/optuna/studies', {
        ...form,
        dataset_id: form.dataset_id ? Number(form.dataset_id) : undefined,
        max_trials: Number(form.max_trials),
        timeout_s: form.timeout_s ? Number(form.timeout_s) : undefined,
        search_space: params,
      })
      toast.success(`Estudio ${study.code} creado`)
      window.location.href = `/optuna/${study.id}`
    } catch (err) {
      toast.error(err.detail || 'No se pudo crear el estudio')
    } finally {
      setCreating(false)
    }
  }

  const removeStudy = async (id) => {
    try {
      await api.del(`/optuna/studies/${id}`)
      toast.success('Estudio eliminado')
      await load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo eliminar')
    }
  }

  return (
    <div>
      <PageHeader
        icon={FlaskConical}
        title="Optimización de hiperparámetros con Optuna"
        subtitle="Módulos 1 a 3 · Configure espacios de búsqueda, ejecute estudios reales y analice los resultados."
        actions={<button className="btn-ghost" onClick={load}>Actualizar</button>}
      />

      {loading && !catalog ? (
        <div className="flex items-center justify-center gap-2 py-20 text-sm text-slate-500"><Spinner /> Cargando…</div>
      ) : (
        <>
          <Card className="mb-4">
            <SectionTitle hint="Cada estudio queda registrado con su configuración completa y su usuario responsable.">
              1 · Nuevo estudio
            </SectionTitle>
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
              <Field label="Nombre del estudio">
                <input className="input" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} />
              </Field>
              <Field label="Función objetivo">
                <Select
                  value={form.objective_code}
                  onChange={(value) => setForm({ ...form, objective_code: value })}
                  options={(catalog?.objectives || []).map((item) => ({ value: item.code, label: item.name }))}
                />
              </Field>
              <Field label="Modelo">
                <Select
                  value={form.model_code}
                  onChange={(value) => setForm({ ...form, model_code: value })}
                  options={(catalog?.models || []).map((item) => ({ value: item.code, label: item.name }))}
                />
              </Field>
              <Field label="Dataset">
                <Select
                  value={form.dataset_id}
                  onChange={(value) => setForm({ ...form, dataset_id: value })}
                  options={(catalog?.datasets || []).map((item) => ({ value: item.id, label: `${item.code} v${item.version}` }))}
                />
              </Field>
              <Field label="Métrica objetivo">
                <Select
                  value={form.metric}
                  onChange={(value) => setForm({ ...form, metric: value })}
                  options={(catalog?.metrics || []).map((item) => ({ value: item.value, label: item.label }))}
                />
              </Field>
              <Field label="Dirección">
                <Select
                  value={form.direction}
                  onChange={(value) => setForm({ ...form, direction: value })}
                  options={[{ value: 'maximize', label: 'Maximizar' }, { value: 'minimize', label: 'Minimizar' }]}
                />
              </Field>
              <Field label="Máximo de trials"><input type="number" className="input" value={form.max_trials} onChange={(event) => setForm({ ...form, max_trials: event.target.value })} /></Field>
              <Field label="Semilla"><input type="number" className="input" value={form.seed} onChange={(event) => setForm({ ...form, seed: event.target.value })} /></Field>
              <Field label="Sampler">
                <Select
                  value={form.sampler}
                  onChange={(value) => setForm({ ...form, sampler: value })}
                  options={(catalog?.samplers || []).map((item) => ({ value: item.value, label: item.label }))}
                />
              </Field>
              <Field label="Pruner">
                <Select
                  value={form.pruner}
                  onChange={(value) => setForm({ ...form, pruner: value })}
                  options={(catalog?.pruners || []).map((item) => ({ value: item.value, label: item.label }))}
                />
              </Field>
              <Field label="Límite de tiempo (s)" hint="Opcional"><input type="number" className="input" value={form.timeout_s} onChange={(event) => setForm({ ...form, timeout_s: event.target.value })} /></Field>
              <Field label="Descripción"><input className="input" value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} /></Field>
            </div>
            {objective?.description ? <p className="mt-2 text-[11px] text-slate-600">{objective.description}</p> : null}
            {objective?.notes ? <Callout tone="info" title="Nota del objetivo">{objective.notes}</Callout> : null}
            {samplerInfo ? (
              <p className="mt-1 text-[11px] text-slate-600"><strong>{samplerInfo.label}:</strong> {samplerInfo.description} <em>{samplerInfo.recommendation}</em></p>
            ) : null}
            {prunerInfo ? (
              <p className="mt-1 text-[11px] text-slate-600"><strong>{prunerInfo.label}:</strong> {prunerInfo.description}</p>
            ) : null}
          </Card>

          <Card className="mb-4">
            <SectionTitle hint="Tipos admitidos: float, entero, categórico, logarítmico y condicional.">
              <span className="inline-flex items-center gap-1"><Sliders className="h-4 w-4" /> 2 · Espacio de búsqueda ({params.length})</span>
            </SectionTitle>
            <div className="grid gap-2 md:grid-cols-3 xl:grid-cols-6">
              <Field label="Nombre"><input className="input" value={draft.name} placeholder="learning_rate" onChange={(event) => setDraft({ ...draft, name: event.target.value })} /></Field>
              <Field label="Tipo">
                <Select
                  value={draft.param_type}
                  onChange={(value) => setDraft({ ...draft, param_type: value })}
                  options={(catalog?.param_types || []).map((item) => ({ value: item.value, label: item.label }))}
                />
              </Field>
              {draft.param_type === 'categorical' ? (
                <Field label="Opciones" hint="Separadas por coma"><input className="input" value={draft.choices} onChange={(event) => setDraft({ ...draft, choices: event.target.value })} /></Field>
              ) : (
                <>
                  <Field label="Mínimo"><input className="input" value={draft.low} onChange={(event) => setDraft({ ...draft, low: event.target.value })} /></Field>
                  <Field label="Máximo"><input className="input" value={draft.high} onChange={(event) => setDraft({ ...draft, high: event.target.value })} /></Field>
                </>
              )}
              <Field label="Condición (parámetro)"><input className="input" value={draft.condition_param} onChange={(event) => setDraft({ ...draft, condition_param: event.target.value })} /></Field>
              <div className="flex items-end gap-2">
                <button className="btn-ghost flex-1 justify-center" onClick={() => addParam()}><Plus className="h-4 w-4" /> Añadir</button>
              </div>
            </div>
            <div className="mt-2 flex flex-wrap gap-2">
              <button className="btn-ghost" onClick={addSuggested} disabled={!objective?.suggested_params?.length}>
                Usar parámetros sugeridos
              </button>
            </div>
            {params.length ? (
              <table className="mt-3 min-w-full text-[11px]">
                <thead className="bg-slate-50">
                  <tr><th className="th">Parámetro</th><th className="th">Tipo</th><th className="th">Rango / opciones</th><th className="th">Condición</th><th className="th" /></tr>
                </thead>
                <tbody>
                  {params.map((param) => (
                    <tr key={param.name} className="border-t border-slate-100">
                      <td className="td font-mono">{param.name}</td>
                      <td className="td">{param.param_type}</td>
                      <td className="td">{param.choices?.length ? param.choices.join(', ') : `${param.low} – ${param.high}`}</td>
                      <td className="td">{param.condition_param ? `${param.condition_param} = ${param.condition_value}` : '—'}</td>
                      <td className="td text-right">
                        <button className="text-red-600 hover:underline" onClick={() => setParams(params.filter((item) => item.name !== param.name))}>Quitar</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : <p className="mt-2 text-[11px] text-slate-500">Sin parámetros todavía.</p>}
            <div className="mt-3 flex justify-end">
              <button className="btn-primary" onClick={create} disabled={creating}>
                {creating ? <Spinner /> : <Play className="h-4 w-4" />} Crear estudio
              </button>
            </div>
          </Card>

          <Card>
            <SectionTitle hint="Abra un estudio para monitorear la ejecución y analizar resultados.">3 · Estudios ({studies.length})</SectionTitle>
            {!studies.length ? (
              <EmptyState message="Todavía no hay estudios" hint="Configure el espacio de búsqueda y cree el primero." />
            ) : (
              <table className="min-w-full text-[11px]">
                <thead className="bg-slate-50">
                  <tr>
                    <th className="th">Código</th><th className="th">Nombre</th><th className="th">Objetivo</th>
                    <th className="th">Sampler</th><th className="th text-right">Trials</th>
                    <th className="th text-right">Mejor</th><th className="th">Estado</th><th className="th" />
                  </tr>
                </thead>
                <tbody>
                  {studies.map((study) => (
                    <tr key={study.id} className="border-t border-slate-100">
                      <td className="td font-mono">{study.code}</td>
                      <td className="td max-w-[220px] truncate">{study.name}</td>
                      <td className="td">{study.objective_code}</td>
                      <td className="td">{study.sampler}</td>
                      <td className="td text-right tabular-nums">{study.trials_done}/{study.max_trials}</td>
                      <td className="td text-right tabular-nums">{study.best_value ?? '—'}</td>
                      <td className="td"><Badge tone={study.status === 'completado' ? 'green' : study.status === 'ejecutando' ? 'amber' : study.status === 'error' ? 'red' : 'slate'}>{study.status}</Badge></td>
                      <td className="td text-right whitespace-nowrap">
                        <Link className="mr-2 font-semibold text-brand-700 hover:underline" to={`/optuna/${study.id}`}>Abrir</Link>
                        <button className="text-red-600 hover:underline" onClick={() => removeStudy(study.id)}><Trash2 className="inline h-3 w-3" /></button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Card>

          <Callout tone="warning" title="SepARACIÓN DE COMPONENTES">
            Optuna solo optimiza parámetros de modelos y experimentos: no modifica productores, lotes,
            documentos ni eventos de trazabilidad. Los estudios viven en el esquema `optuna`, separados de
            las tablas operativas.
          </Callout>
        </>
      )}
    </div>
  )
}
