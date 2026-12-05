import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { AlertTriangle, CheckCircle2, Play, Scale, ShieldCheck } from 'lucide-react'
import { api } from '../../lib/api'
import {
  Badge,
  Callout,
  Card,
  EmptyState,
  Field,
  PageHeader,
  SectionTitle,
  Spinner,
  useToast,
} from '../../components/ui'
import { formatNumber } from '../fase1/shared'

export default function EvaluationHome() {
  const toast = useToast()
  const [candidates, setCandidates] = useState([])
  const [runs, setRuns] = useState([])
  const [selected, setSelected] = useState([])
  const [loading, setLoading] = useState(true)
  const [creating, setCreating] = useState(false)
  const [form, setForm] = useState({ name: '', description: '', alpha: 0.05, bootstrap: 1000 })
  const [audit, setAudit] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [candidateData, runData] = await Promise.all([
        api.get('/evaluation/candidates'),
        api.get('/evaluation/runs', { page_size: 20 }),
      ])
      setCandidates(candidateData.items)
      setRuns(runData.items)
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar el módulo de evaluación')
    } finally {
      setLoading(false)
    }
  }, [toast])

  useEffect(() => { load() }, [load])

  const toggle = (id) => {
    setSelected((current) => {
      if (current.includes(id)) return current.filter((item) => item !== id)
      if (current.length >= 5) {
        toast.info('Puede comparar hasta cinco experimentos')
        return current
      }
      return [...current, id]
    })
    setAudit(null)
  }

  const runAudit = async () => {
    try {
      const data = await api.post('/evaluation/audit', { experiment_ids: selected })
      setAudit(data)
      if (data.problems.length) toast.error('La comparación no es válida todavía')
      else toast.success('Los experimentos son comparables')
    } catch (err) {
      toast.error(err.detail || 'No se pudo auditar')
    }
  }

  const create = async () => {
    if (selected.length < 2) {
      toast.error('Seleccione al menos dos experimentos')
      return
    }
    setCreating(true)
    try {
      const evaluation = await api.post('/evaluation/runs', {
        experiment_ids: selected,
        name: form.name || undefined,
        description: form.description,
        alpha: Number(form.alpha),
        bootstrap: Number(form.bootstrap),
      })
      toast.success(`Evaluación ${evaluation.run.code} creada`)
      setSelected([])
      await load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo crear la evaluación')
    } finally {
      setCreating(false)
    }
  }

  const ready = candidates.filter((item) => item.ready)

  return (
    <div>
      <PageHeader
        icon={Scale}
        title="Evaluación y validación estadística"
        subtitle="Módulos 01 a 09 · Recuperación de experimentos de la Fase 2, métricas, matrices, curvas, pruebas estadísticas, XAI, ranking y reportes."
        actions={
          <>
            <button className="btn-ghost" onClick={load}>Actualizar</button>
            <button className="btn-primary" onClick={create} disabled={creating || selected.length < 2}>
              {creating ? <Spinner /> : <Play className="h-4 w-4" />} Evaluar {selected.length || ''} modelos
            </button>
          </>
        }
      />

      {loading && !candidates.length ? (
        <div className="flex items-center justify-center gap-2 py-20 text-sm text-slate-500"><Spinner /> Cargando experimentos…</div>
      ) : (
        <>
          <Card className="mb-4">
            <SectionTitle hint="Solo se listan experimentos completados con cinco folds externos, predicciones y checkpoints.">
              1 · Experimentos disponibles ({ready.length})
            </SectionTitle>
            {!ready.length ? (
              <EmptyState message="No hay experimentos evaluables" hint="Ejecute primero un entrenamiento en la Fase 2." />
            ) : (
              <div className="space-y-2">
                {ready.map((item) => (
                  <label
                    key={item.experiment_id}
                    className={`flex cursor-pointer items-start gap-3 rounded-xl border p-3 transition ${
                      selected.includes(item.experiment_id)
                        ? 'border-brand-500 bg-brand-50/60'
                        : 'border-slate-200 hover:border-brand-300'
                    }`}
                  >
                    <input
                      type="checkbox"
                      className="mt-1"
                      checked={selected.includes(item.experiment_id)}
                      onChange={() => toggle(item.experiment_id)}
                    />
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="text-sm font-semibold text-brand-900">{item.name}</p>
                        <Badge tone="blue">{item.model_name}</Badge>
                        <Badge tone="slate">{item.dataset_code}</Badge>
                        {item.evaluations ? <Badge tone="amber">{item.evaluations} evaluaciones previas</Badge> : null}
                      </div>
                      <p className="mt-1 text-[11px] text-slate-500">
                        {item.code} · {item.folds.length} folds externos · {formatNumber(item.predictions)} predicciones ·
                        {' '}{item.checkpoints} checkpoints · semilla {item.seed} · {item.duration_s ? `${Math.round(item.duration_s)} s` : '—'}
                      </p>
                    </div>
                  </label>
                ))}
              </div>
            )}

            {candidates.some((item) => !item.ready) ? (
              <div className="mt-3 space-y-1">
                {candidates.filter((item) => !item.ready).map((item) => (
                  <p key={item.experiment_id} className="text-[11px] text-amber-700">
                    <AlertTriangle className="mr-1 inline h-3 w-3" /> {item.code}: {item.problems.join(' ')}
                  </p>
                ))}
              </div>
            ) : null}
          </Card>

          <Card className="mb-4">
            <SectionTitle hint="La evaluación no reentrena, no reoptimiza y no modifica los checkpoints.">
              2 · Configuración de la evaluación
            </SectionTitle>
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
              <Field label="Nombre">
                <input className="input" value={form.name} placeholder="Evaluación comparativa de modelos" onChange={(event) => setForm({ ...form, name: event.target.value })} />
              </Field>
              <Field label="Nivel de significancia α" hint="Habitual 0,05">
                <input type="number" step="0.01" min="0.01" max="0.2" className="input" value={form.alpha} onChange={(event) => setForm({ ...form, alpha: event.target.value })} />
              </Field>
              <Field label="Réplicas bootstrap" hint="Intervalos de confianza">
                <input type="number" step="100" min="100" max="5000" className="input" value={form.bootstrap} onChange={(event) => setForm({ ...form, bootstrap: event.target.value })} />
              </Field>
              <div className="flex items-end gap-2">
                <button className="btn-ghost w-full justify-center" onClick={runAudit} disabled={selected.length < 2}>
                  <ShieldCheck className="h-4 w-4" /> Auditar selección
                </button>
              </div>
            </div>
            <div className="mt-3">
              <Field label="Descripción">
                <textarea className="input min-h-16" value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} />
              </Field>
            </div>

            {audit ? (
              <div className="mt-3 space-y-2">
                {audit.problems.map((problem) => (
                  <Callout key={problem} tone="danger" title="Bloqueo">{problem}</Callout>
                ))}
                {audit.warnings.map((warning) => (
                  <Callout key={warning} tone="warning" title="Advertencia">{warning}</Callout>
                ))}
                {!audit.problems.length && !audit.warnings.length ? (
                  <Callout tone="success" title="Comparación válida">
                    Los experimentos comparten dataset y particiones: las comparaciones pareadas son posibles.
                  </Callout>
                ) : null}
              </div>
            ) : null}
          </Card>

          <Card>
            <SectionTitle hint="Cada evaluación congela las predicciones externas usadas.">3 · Evaluaciones realizadas</SectionTitle>
            {!runs.length ? (
              <p className="text-xs text-slate-500">Todavía no hay evaluaciones.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="min-w-full text-[11px]">
                  <thead className="bg-slate-50">
                    <tr>
                      <th className="th">Código</th>
                      <th className="th">Nombre</th>
                      <th className="th">Dataset</th>
                      <th className="th text-right">Modelos</th>
                      <th className="th text-right">Predicciones</th>
                      <th className="th">Estado</th>
                      <th className="th">Fecha</th>
                      <th className="th" />
                    </tr>
                  </thead>
                  <tbody>
                    {runs.map((run) => (
                      <tr key={run.id} className="border-t border-slate-100">
                        <td className="td font-mono">{run.code}</td>
                        <td className="td max-w-[240px] truncate">{run.name}</td>
                        <td className="td">{run.dataset_code}</td>
                        <td className="td text-right tabular-nums">{run.experiments}</td>
                        <td className="td text-right tabular-nums">{formatNumber(run.predictions)}</td>
                        <td className="td">
                          <Badge tone={run.status === 'completado' ? 'green' : run.status === 'error' ? 'red' : 'amber'}>
                            {run.status}
                          </Badge>
                        </td>
                        <td className="td whitespace-nowrap">{String(run.created_at || '').slice(0, 10)}</td>
                        <td className="td text-right">
                          <Link className="font-semibold text-brand-700 hover:underline" to={`/evaluacion/${run.id}`}>
                            Abrir
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>

          <Callout tone="warning" title="Advertencia metodológica">
            Cinco folds externos no son cinco muestras independientes: los conjuntos de entrenamiento se
            superponen. La aplicación calcula las pruebas, pero advierte de su baja potencia y no declara
            superioridad sin evidencia. La evaluación no modifica los modelos ni permite reajustarlos.
          </Callout>
        </>
      )}
    </div>
  )
}
