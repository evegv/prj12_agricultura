import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { BarChart3, Download, Eye, GitCompare, Layers, ScanEye, Sparkles } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, downloadBlob } from '../../lib/api'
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

const SERIES = ['#1a3d2b', '#2d6a4f', '#58a377', '#8bc3a0', '#c97b4a', '#d69e2e']
const TOOLTIP = { contentStyle: { borderRadius: 10, border: '1px solid #d8e2dc', fontSize: 12 } }

export default function XaiDashboard() {
  const toast = useToast()
  const [dashboard, setDashboard] = useState(null)
  const [comparisons, setComparisons] = useState([])
  const [models, setModels] = useState([])
  const [experimentId, setExperimentId] = useState('')
  const [analysis, setAnalysis] = useState(null)
  const [loading, setLoading] = useState(true)
  const [analysing, setAnalysing] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [dash, comps, catalog] = await Promise.all([
        api.get('/xai/dashboard'),
        api.get('/xai/comparisons', { page_size: 12 }),
        api.get('/xai/catalog'),
      ])
      setDashboard(dash)
      setComparisons(comps.items)
      setModels(catalog.models)
      const withExplanations = catalog.models.filter((item) => item.explanations > 0)
      if (withExplanations.length) setExperimentId((current) => current || withExplanations[0].experiment_id)
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar el dashboard XAI')
    } finally {
      setLoading(false)
    }
  }, [toast])

  useEffect(() => { load() }, [load])

  const analyse = useCallback(async () => {
    if (!experimentId) return
    setAnalysing(true)
    try {
      const data = await api.get(`/xai/global/${experimentId}`)
      setAnalysis(data)
    } catch (err) {
      setAnalysis(null)
      toast.error(err.detail || 'No hay explicaciones para analizar')
    } finally {
      setAnalysing(false)
    }
  }, [experimentId, toast])

  useEffect(() => { if (experimentId) analyse() }, [experimentId, analyse])

  const download = async (scope, target, format) => {
    try {
      const query = `scope=${scope}&format=${format}` + (target ? `&target_id=${target}` : '')
      const blob = await api.blob(`/xai/reports?${query}`)
      await downloadBlob(blob, `xai-${scope}.${format}`)
      toast.success(`Reporte ${scope} ${format.toUpperCase()} descargado`)
    } catch (err) {
      toast.error(err.detail || 'No se pudo generar el reporte')
    }
  }

  if (loading && !dashboard) {
    return <div className="flex items-center justify-center gap-2 py-20 text-sm text-slate-500"><Spinner /> Cargando dashboard…</div>
  }
  if (!dashboard) return <EmptyState message="Sin datos de explicabilidad" />

  const kpis = dashboard.kpis
  const chart = (analysis?.categories || []).map((row) => ({
    categoria: row.category,
    consistencia: row.consistency ?? 0,
    concentracion: row.concentration ?? 0,
  }))

  return (
    <div>
      <PageHeader
        icon={ScanEye}
        title="Dashboard de explicabilidad"
        subtitle="Módulos 06 a 09 · Calidad de las explicaciones, comparación entre modelos, interpretabilidad global y reportes."
        actions={
          <>
            <Link className="btn-ghost" to="/xai"><Sparkles className="h-4 w-4" /> Generar</Link>
            <button className="btn-ghost" onClick={load}>Actualizar</button>
            <button className="btn-primary" onClick={() => download('consolidated', null, 'pdf')}>
              <Download className="h-4 w-4" /> Informe consolidado
            </button>
          </>
        }
      />

      <div className="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label="Explicaciones" value={kpis.explanations} hint={`${kpis.models} modelos · ${kpis.categories} categorías`} />
        <Stat label="Fidelidad media" value={kpis.mean_faithfulness ?? '—'} tone={kpis.mean_faithfulness > 0 ? 'brand' : 'amber'} hint="inserción − borrado" />
        <Stat label="Estabilidad media" value={kpis.mean_stability ?? '—'} hint="Spearman" />
        <Stat label="Comparaciones" value={kpis.comparisons} hint={`similitud media ${kpis.mean_similarity ?? '—'}`} />
        <Stat label="Cobertura de referencia" value={`${(kpis.coverage * 100).toFixed(1)} %`} hint={`${kpis.with_reference} con IoU/Dice`} />
        <Stat label="Dispersión media (Gini)" value={kpis.mean_sparsity ?? '—'} />
        <Stat label="Máscaras de referencia" value={kpis.reference_masks} />
        <Stat label="Estado" value={kpis.explanations ? 'con datos' : 'sin datos'} tone={kpis.explanations ? 'brand' : 'amber'} />
      </div>

      <div className="mb-4 grid gap-4 lg:grid-cols-2">
        <Card>
          <SectionTitle hint="Fidelidad media por método registrado.">Métodos utilizados</SectionTitle>
          {dashboard.by_method.length ? (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={dashboard.by_method} margin={{ top: 8, right: 12, bottom: 24, left: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                  <XAxis dataKey="method_label" tick={{ fontSize: 9 }} interval={0} angle={-12} textAnchor="end" height={50} />
                  <YAxis tick={{ fontSize: 10 }} />
                  <Tooltip {...TOOLTIP} />
                  <Bar dataKey="mean_faithfulness" name="Fidelidad media" radius={[6, 6, 0, 0]}>
                    {dashboard.by_method.map((row, index) => (
                      <Cell key={row.method} fill={row.mean_faithfulness >= 0 ? SERIES[1] : SERIES[4]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : <p className="text-xs text-slate-500">Sin métodos registrados.</p>}
          <table className="mt-2 min-w-full text-[11px]">
            <thead className="bg-slate-50">
              <tr><th className="th">Método</th><th className="th text-right">Explicaciones</th><th className="th text-right">Fidelidad media</th></tr>
            </thead>
            <tbody>
              {dashboard.by_method.map((row) => (
                <tr key={row.method} className="border-t border-slate-100">
                  <td className="td">{row.method_label}</td>
                  <td className="td text-right tabular-nums">{row.explanations}</td>
                  <td className="td text-right tabular-nums">{row.mean_faithfulness ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>

        <Card>
          <SectionTitle hint="Solo se calcula con dos o más explicaciones por categoría.">Consistencia por categoría</SectionTitle>
          {chart.length ? (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chart} margin={{ top: 8, right: 12, bottom: 24, left: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                  <XAxis dataKey="categoria" tick={{ fontSize: 9 }} interval={0} angle={-12} textAnchor="end" height={48} />
                  <YAxis tick={{ fontSize: 10 }} />
                  <Tooltip {...TOOLTIP} />
                  <Bar dataKey="consistencia" name="Consistencia (Pearson)" radius={[6, 6, 0, 0]}>
                    {chart.map((row, index) => (
                      <Cell key={row.categoria} fill={SERIES[index % SERIES.length]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : <p className="text-xs text-slate-500">Genere explicaciones para ver la consistencia.</p>}
        </Card>
      </div>

      <Card className="mb-4">
        <SectionTitle hint="Mapa medio por categoría, consistencia y región del pico.">
          <span className="inline-flex items-center gap-1"><Layers className="h-4 w-4" /> Interpretabilidad global</span>
        </SectionTitle>
        <div className="mb-3 flex flex-wrap items-end gap-3">
          <div className="min-w-[260px]">
            <Field label="Experimento">
              <Select
                value={experimentId}
                onChange={setExperimentId}
                options={models.map((item) => ({ value: item.experiment_id, label: `${item.model_name} · ${item.experiment_id}` }))}
              />
            </Field>
          </div>
          <button className="btn-ghost mb-0.5" onClick={analyse} disabled={analysing}>
            {analysing ? <Spinner /> : <BarChart3 className="h-4 w-4" />} Recalcular
          </button>
          <button className="btn-ghost mb-0.5" onClick={() => download('category', experimentId, 'pdf')} disabled={!experimentId}>
            <Download className="h-4 w-4" /> PDF por categoría
          </button>
        </div>

        {analysis ? (
          <>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
              {analysis.categories.map((row) => (
                <figure key={row.category} className="overflow-hidden rounded-xl border border-slate-200">
                  <img src={row.mean_map_path} alt={row.category} className="h-32 w-full object-cover" />
                  <figcaption className="space-y-0.5 p-2 text-[10px] text-slate-600">
                    <p className="text-[11px] font-semibold text-brand-900">{row.category}</p>
                    <p>n = {row.explanations} · pico {row.peak_region}</p>
                    <p>consistencia {row.consistency ?? '—'} · Gini {row.concentration}</p>
                  </figcaption>
                </figure>
              ))}
            </div>
            <Callout tone="info" title="Lectura">{analysis.interpretation}</Callout>
            <ul className="mt-2 list-disc pl-5 text-[11px] text-slate-600">
              {analysis.notes.map((note) => <li key={note}>{note}</li>)}
            </ul>
          </>
        ) : (
          <p className="text-xs text-slate-500">Sin explicaciones para este experimento.</p>
        )}
      </Card>

      <div className="mb-4 grid gap-4 lg:grid-cols-2">
        <Card>
          <SectionTitle hint="Correlación, SSIM, IoU y coseno entre explicaciones de distintos modelos.">
            <span className="inline-flex items-center gap-1"><GitCompare className="h-4 w-4" /> Comparaciones</span>
          </SectionTitle>
          {comparisons.length ? (
            <div className="space-y-2">
              {comparisons.map((row) => (
                <div key={row.id} className="flex gap-3 rounded-lg border border-slate-200 p-2">
                  {row.panel_path ? <img src={row.panel_path} alt={row.image_uid} className="h-16 w-40 rounded object-cover" /> : null}
                  <div className="min-w-0 flex-1 text-[10px] text-slate-600">
                    <p className="font-mono">{row.image_uid}</p>
                    <p>experimentos {row.experiment_a} vs {row.experiment_b}</p>
                    <p>Pearson {row.pearson} · SSIM {row.ssim} · IoU {row.iou}</p>
                  </div>
                </div>
              ))}
            </div>
          ) : <p className="text-xs text-slate-500">Sin comparaciones registradas.</p>}
        </Card>

        <Card>
          <SectionTitle hint="Las más recientes del módulo.">Últimas explicaciones</SectionTitle>
          {dashboard.latest.length ? (
            <div className="grid grid-cols-2 gap-2">
              {dashboard.latest.map((row) => (
                <Link key={row.id} to={`/xai/${row.id}`} className="overflow-hidden rounded-lg border border-slate-200 hover:border-brand-400">
                  <img src={row.overlay_path} alt={row.image_uid} className="h-20 w-full object-cover" />
                  <div className="p-1.5 text-[10px] text-slate-600">
                    <p className="truncate font-mono">{row.image_uid}</p>
                    <p className="truncate">{row.real_class} → {row.predicted_class}</p>
                  </div>
                </Link>
              ))}
            </div>
          ) : <p className="text-xs text-slate-500">Sin explicaciones.</p>}
        </Card>
      </div>

      <Card className="mb-4">
        <SectionTitle>Interpretación automática</SectionTitle>
        <div className="space-y-2">
          {dashboard.interpretations.map((item) => (
            <div key={item.id} className="rounded-lg border border-slate-200 p-2.5">
              <p className="text-xs font-bold text-brand-900">{item.id}. {item.title}</p>
              <p className="mt-1 text-[11px] leading-relaxed text-slate-700">{item.text}</p>
            </div>
          ))}
        </div>
      </Card>

      <Card>
        <SectionTitle>Reportes y limitaciones</SectionTitle>
        <div className="flex flex-wrap gap-2">
          <button className="btn-ghost" onClick={() => download('consolidated', null, 'pdf')}><Download className="h-4 w-4" /> PDF</button>
          <button className="btn-ghost" onClick={() => download('consolidated', null, 'xlsx')}><Download className="h-4 w-4" /> Excel</button>
          <button className="btn-ghost" onClick={() => download('consolidated', null, 'csv')}><Download className="h-4 w-4" /> CSV</button>
          <button className="btn-ghost" onClick={() => download('consolidated', null, 'json')}><Download className="h-4 w-4" /> JSON</button>
        </div>
        <ul className="mt-3 list-disc space-y-1 pl-5 text-[11px] leading-relaxed text-slate-700">
          {dashboard.limitations.map((item) => <li key={item}>{item}</li>)}
        </ul>
      </Card>
    </div>
  )
}
