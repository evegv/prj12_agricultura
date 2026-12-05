import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { BarChart3, Copy, Download, FolderOpen, GitCompare } from 'lucide-react'
import { api, downloadBlob } from '../../lib/api'
import {
  Badge,
  Callout,
  Card,
  EmptyState,
  PageHeader,
  SectionTitle,
  Select,
  Spinner,
  useToast,
} from '../../components/ui'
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

export default function Experiments() {
  const toast = useToast()
  const [items, setItems] = useState([])
  const [models, setModels] = useState([])
  const [status, setStatus] = useState('')
  const [model, setModel] = useState('')
  const [loading, setLoading] = useState(true)
  const [selected, setSelected] = useState([])
  const [comparison, setComparison] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [list, catalog] = await Promise.all([
        api.get('/training/experiments', { page_size: 100, status: status || undefined, model_code: model || undefined }),
        api.get('/training/catalog'),
      ])
      setItems(list.items)
      setModels(catalog.models)
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar el repositorio')
    } finally {
      setLoading(false)
    }
  }, [status, model, toast])

  useEffect(() => { load() }, [load])

  const toggle = (id) => {
    setSelected((current) => {
      if (current.includes(id)) return current.filter((item) => item !== id)
      if (current.length >= 6) {
        toast.info('Puede comparar hasta 6 experimentos')
        return current
      }
      return [...current, id]
    })
  }

  const compare = async () => {
    try {
      const data = await api.get('/training/compare', { ids: selected.join(',') })
      setComparison(data)
    } catch (err) {
      toast.error(err.detail || 'No se pudo comparar')
    }
  }

  const duplicate = async (id) => {
    try {
      const created = await api.post(`/training/experiments/${id}/duplicate`, {})
      toast.success(`Duplicado como ${created.code}`)
      await load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo duplicar')
    }
  }

  const download = async (item, format) => {
    try {
      const blob = await api.blob(`/training/experiments/${item.id}/report?format=${format}`)
      await downloadBlob(blob, `${item.code}.${format}`)
      toast.success('Reporte descargado')
    } catch (err) {
      toast.error(err.detail || 'No se pudo descargar el reporte')
    }
  }

  const completed = items.filter((item) => item.status === 'completado')

  return (
    <div>
      <PageHeader
        icon={FolderOpen}
        title="Repositorio de experimentos"
        subtitle="Módulo 08 · Historial reproducible de entrenamientos: comparación por resultados externos, duplicación de configuraciones y descarga de reportes."
        actions={
          <>
            <button className="btn-ghost" onClick={load}><Spinner className={loading ? '' : 'hidden'} /> Actualizar</button>
            <button className="btn-primary" onClick={compare} disabled={selected.length < 2}>
              <GitCompare className="h-4 w-4" /> Comparar ({selected.length})
            </button>
          </>
        }
      />

      <div className="mb-4 grid gap-3 sm:grid-cols-3">
        <Card className="p-3">
          <p className="text-[11px] uppercase tracking-wide text-slate-500">Experimentos registrados</p>
          <p className="text-2xl font-bold text-brand-900">{formatNumber(items.length)}</p>
        </Card>
        <Card className="p-3">
          <p className="text-[11px] uppercase tracking-wide text-slate-500">Completados</p>
          <p className="text-2xl font-bold text-brand-900">{formatNumber(completed.length)}</p>
        </Card>
        <Card className="p-3">
          <p className="text-[11px] uppercase tracking-wide text-slate-500">Modelos evaluados</p>
          <p className="text-2xl font-bold text-brand-900">{formatNumber(new Set(completed.map((item) => item.model_code)).size)}</p>
        </Card>
      </div>

      <Card className="mb-4">
        <div className="grid gap-3 md:grid-cols-3">
          <div>
            <span className="label">Estado</span>
            <Select
              value={status}
              onChange={setStatus}
              options={Object.keys(STATUS_TONE).map((value) => ({ value, label: value.replace(/_/g, ' ') }))}
              placeholder="Todos"
            />
          </div>
          <div>
            <span className="label">Modelo</span>
            <Select
              value={model}
              onChange={setModel}
              options={models.map((item) => ({ value: item.code, label: item.name }))}
              placeholder="Todos"
            />
          </div>
          <div className="flex items-end text-[11px] text-slate-500">
            La comparación utiliza exclusivamente las métricas externas agregadas de cada experimento.
          </div>
        </div>
      </Card>

      {loading ? (
        <div className="flex items-center justify-center gap-2 py-16 text-sm text-slate-500"><Spinner /> Cargando experimentos…</div>
      ) : !items.length ? (
        <EmptyState message="No hay experimentos registrados" hint="Lance un entrenamiento desde la vista de configuración." />
      ) : (
        <Card className="p-0">
          <div className="overflow-x-auto">
            <table className="min-w-full text-[11px]">
              <thead className="bg-brand-50/70">
                <tr>
                  <th className="th w-8" />
                  <th className="th">Código</th>
                  <th className="th">Nombre</th>
                  <th className="th">Modelo</th>
                  <th className="th">Estado</th>
                  <th className="th text-right">F1 macro</th>
                  <th className="th text-right">Accuracy</th>
                  <th className="th text-right">Folds</th>
                  <th className="th text-right">Duración</th>
                  <th className="th" />
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.id} className="border-t border-slate-100">
                    <td className="td">
                      <input type="checkbox" checked={selected.includes(item.id)} onChange={() => toggle(item.id)} />
                    </td>
                    <td className="td font-mono">{item.code}</td>
                    <td className="td max-w-[220px] truncate" title={item.name}>{item.name}</td>
                    <td className="td">{item.model_name}</td>
                    <td className="td"><Badge tone={STATUS_TONE[item.status] || 'slate'}>{item.status_label}</Badge></td>
                    <td className="td text-right tabular-nums">
                      {item.metrics_agg?.metrics?.f1_macro?.mean != null
                        ? `${item.metrics_agg.metrics.f1_macro.mean.toFixed(4)} ± ${item.metrics_agg.metrics.f1_macro.std.toFixed(4)}`
                        : '—'}
                    </td>
                    <td className="td text-right tabular-nums">
                      {item.metrics_agg?.metrics?.accuracy?.mean != null ? item.metrics_agg.metrics.accuracy.mean.toFixed(4) : '—'}
                    </td>
                    <td className="td text-right tabular-nums">{item.fold_results?.length || 0}/5</td>
                    <td className="td text-right tabular-nums">{item.duration_s ? `${Math.round(item.duration_s)} s` : '—'}</td>
                    <td className="td">
                      <div className="flex justify-end gap-2">
                        <Link className="text-brand-700 hover:underline" to={`/entrenamiento/${item.id}`} title="Abrir">
                          <BarChart3 className="h-3.5 w-3.5" />
                        </Link>
                        <button className="text-slate-500 hover:text-brand-700" onClick={() => duplicate(item.id)} title="Duplicar">
                          <Copy className="h-3.5 w-3.5" />
                        </button>
                        <button className="text-slate-500 hover:text-brand-700" onClick={() => download(item, 'pdf')} title="Reporte PDF">
                          <Download className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {comparison ? (
        <Card className="mt-4">
          <SectionTitle hint={comparison.note}>Comparación de arquitecturas</SectionTitle>
          <div className="overflow-x-auto">
            <table className="min-w-full text-[11px]">
              <thead className="bg-slate-50">
                <tr>
                  <th className="th">Experimento</th>
                  <th className="th">Modelo</th>
                  <th className="th">Estado</th>
                  <th className="th text-right">F1 macro</th>
                  <th className="th text-right">Accuracy</th>
                  <th className="th text-right">Balanced acc.</th>
                  <th className="th text-right">ROC-AUC</th>
                  <th className="th text-right">Folds</th>
                  <th className="th text-right">Duración</th>
                </tr>
              </thead>
              <tbody>
                {comparison.items.map((item) => (
                  <tr key={item.id} className="border-t border-slate-100">
                    <td className="td font-mono">{item.code}</td>
                    <td className="td">{item.model_name}</td>
                    <td className="td"><Badge tone={STATUS_TONE[item.status] || 'slate'}>{item.status}</Badge></td>
                    <td className="td text-right tabular-nums">
                      {item.f1_macro != null ? `${item.f1_macro.toFixed(4)} ± ${(item.f1_macro_std || 0).toFixed(4)}` : '—'}
                    </td>
                    <td className="td text-right tabular-nums">{item.accuracy != null ? item.accuracy.toFixed(4) : '—'}</td>
                    <td className="td text-right tabular-nums">{item.balanced_accuracy != null ? item.balanced_accuracy.toFixed(4) : '—'}</td>
                    <td className="td text-right tabular-nums">{item.roc_auc_ovr != null ? item.roc_auc_ovr.toFixed(4) : '—'}</td>
                    <td className="td text-right tabular-nums">{item.folds}</td>
                    <td className="td text-right tabular-nums">{item.duration_s ? `${Math.round(item.duration_s)} s` : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {comparison.conclusion ? (
            <Callout tone="info" title="Conclusión automática">{comparison.conclusion}</Callout>
          ) : (
            <Callout tone="warning" title="Sin conclusiones">
              No hay suficientes experimentos con evaluación externa para emitir una conclusión.
            </Callout>
          )}
        </Card>
      ) : null}

      <Callout tone="warning" title="Trazabilidad">
        Duplicar un experimento crea una copia con la misma configuración y una nueva ejecución: los resultados anteriores
        nunca se sobrescriben. Cada experimento conserva su configuración, entorno, semilla y checkpoints.
      </Callout>
    </div>
  )
}
