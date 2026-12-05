import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { BarChart3, FileText, Play, ShieldCheck, Sparkles } from 'lucide-react'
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
import { formatNumber } from '../fase1/shared'

const PHASE_OPTIONS = [
  { value: 1, label: 'Fase 1 · Datos' },
  { value: 2, label: 'Fase 2 · Entrenamiento' },
  { value: 3, label: 'Fase 3 · Evaluación' },
  { value: 4, label: 'Fase 4 · Explicabilidad' },
]

export default function ReportsHome() {
  const toast = useToast()
  const [catalog, setCatalog] = useState(null)
  const [reports, setReports] = useState([])
  const [loading, setLoading] = useState(true)
  const [check, setCheck] = useState(null)
  const [checking, setChecking] = useState(false)
  const [preview, setPreview] = useState(null)
  const [previewing, setPreviewing] = useState(false)
  const [generating, setGenerating] = useState(false)
  const [form, setForm] = useState({
    title: '',
    report_type: 'cientifico',
    phases: [1, 2, 3, 4],
    experiment_ids: [],
    dataset_ids: [],
    figure_dpi: 600,
    figure_formats: ['png', 'tiff', 'svg', 'pdf'],
    document_formats: ['pdf', 'docx', 'xlsx'],
    page_orientation: 'vertical',
    author: '',
    institution: '',
  })

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [catalogData, list] = await Promise.all([api.get('/reports-center/catalog'), api.get('/reports-center')])
      setCatalog(catalogData)
      setReports(list.items)
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar el módulo de reportes')
    } finally {
      setLoading(false)
    }
  }, [toast])

  useEffect(() => { load() }, [load])

  const togglePhase = (phase) => {
    setForm((current) => ({
      ...current,
      phases: current.phases.includes(phase) ? current.phases.filter((value) => value !== phase) : [...current.phases, phase].sort(),
    }))
    setCheck(null)
    setPreview(null)
  }

  const runCheck = async () => {
    setChecking(true)
    try {
      const result = await api.post('/reports-center/check', { phases: form.phases })
      setCheck(result)
      if (result.can_generate) toast.success('Integridad correcta')
      else toast.error('Hay bloqueos: no se pueden generar conclusiones')
    } catch (err) {
      toast.error(err.detail || 'No se pudo verificar la integridad')
    } finally {
      setChecking(false)
    }
  }

  const runPreview = async () => {
    setPreviewing(true)
    try {
      const result = await api.post('/reports-center/preview', { phases: form.phases, report_type: form.report_type })
      setPreview(result)
      toast.success(`${result.tables.length} tablas previstas`)
    } catch (err) {
      toast.error(err.detail || 'No se pudo generar la vista previa')
    } finally {
      setPreviewing(false)
    }
  }

  const generate = async () => {
    setGenerating(true)
    try {
      const report = await api.post('/reports-center', {
        ...form,
        title: form.title || undefined,
        author: form.author || undefined,
        institution: form.institution || undefined,
      })
      toast.success(`Reporte ${report.code} generado`)
      await load()
      window.location.href = `/informes/${report.id}`
    } catch (err) {
      toast.error(err.detail || 'No se pudo generar el reporte')
    } finally {
      setGenerating(false)
    }
  }

  const template = catalog?.templates?.find((item) => item.report_type === form.report_type)

  return (
    <div>
      <PageHeader
        icon={FileText}
        title="Generación de reportes científicos"
        subtitle="Módulos 01 a 08 · Integración de las cuatro fases, tablas interpretadas, figuras a 600 DPI y exportación PDF, Word y Excel."
        actions={
          <>
            <Link className="btn-ghost" to="/informes/panel"><BarChart3 className="h-4 w-4" /> Dashboard</Link>
            <button className="btn-ghost" onClick={load}>Actualizar</button>
          </>
        }
      />

      {loading && !catalog ? (
        <div className="flex items-center justify-center gap-2 py-20 text-sm text-slate-500"><Spinner /> Cargando catálogo…</div>
      ) : (
        <>
          <div className="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Stat label="Datasets" value={catalog?.counts?.datasets ?? 0} />
            <Stat label="Experimentos" value={catalog?.counts?.experiments ?? 0} />
            <Stat label="Evaluaciones" value={catalog?.counts?.evaluations ?? 0} />
            <Stat label="Explicaciones" value={catalog?.counts?.explanations ?? 0} />
          </div>

          <Card className="mb-4">
            <SectionTitle hint="La plantilla define qué secciones y qué tablas se incluyen.">
              1 · Plantilla y alcance
            </SectionTitle>
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
              <Field label="Tipo de informe">
                <Select
                  value={form.report_type}
                  onChange={(value) => setForm({ ...form, report_type: value })}
                  options={(catalog?.report_types || []).map((item) => ({ value: item.value, label: item.label }))}
                />
              </Field>
              <Field label="Título">
                <input className="input" value={form.title} placeholder="Título del informe" onChange={(event) => setForm({ ...form, title: event.target.value })} />
              </Field>
              <Field label="Autor">
                <input className="input" value={form.author} onChange={(event) => setForm({ ...form, author: event.target.value })} />
              </Field>
              <Field label="Institución">
                <input className="input" value={form.institution} onChange={(event) => setForm({ ...form, institution: event.target.value })} />
              </Field>
            </div>
            <div className="mt-3">
              <span className="label">Fases incluidas</span>
              <div className="flex flex-wrap gap-2">
                {PHASE_OPTIONS.map((option) => {
                  const available = catalog?.phases?.find((item) => item.value === option.value)?.available
                  const active = form.phases.includes(option.value)
                  return (
                    <button
                      key={option.value}
                      onClick={() => togglePhase(option.value)}
                      className={`rounded-lg border px-3 py-1.5 text-xs transition ${
                        active ? 'border-brand-500 bg-brand-50 text-brand-900' : 'border-slate-200 text-slate-600 hover:border-brand-300'
                      } ${available ? '' : 'opacity-50'}`}
                    >
                      {option.label}
                    </button>
                  )
                })}
              </div>
              {template ? (
                <p className="mt-2 text-[11px] text-slate-500">
                  Secciones previstas: {template.sections.join(' · ')}
                </p>
              ) : null}
            </div>
          </Card>

          <Card className="mb-4">
            <SectionTitle hint="Se guarda en cada figura y en el registro del reporte.">
              2 · Figuras y exportación
            </SectionTitle>
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
              <Field label="Resolución (DPI)" hint="Requisito: 600">
                <Select
                  value={form.figure_dpi}
                  onChange={(value) => setForm({ ...form, figure_dpi: Number(value) })}
                  options={[{ value: 600, label: '600 DPI (requerido)' }, { value: 300, label: '300 DPI' }, { value: 150, label: '150 DPI' }]}
                />
              </Field>
              <Field label="Orientación">
                <Select
                  value={form.page_orientation}
                  onChange={(value) => setForm({ ...form, page_orientation: value })}
                  options={[{ value: 'vertical', label: 'Vertical' }, { value: 'horizontal', label: 'Horizontal' }]}
                />
              </Field>
              <Field label="Formatos de figura">
                <div className="flex flex-wrap gap-2 pt-1">
                  {['png', 'tiff', 'svg', 'pdf'].map((fmt) => (
                    <label key={fmt} className="flex items-center gap-1 text-[11px] uppercase text-slate-600">
                      <input
                        type="checkbox"
                        checked={form.figure_formats.includes(fmt)}
                        onChange={(event) => setForm({
                          ...form,
                          figure_formats: event.target.checked
                            ? [...form.figure_formats, fmt]
                            : form.figure_formats.filter((value) => value !== fmt),
                        })}
                      />
                      {fmt}
                    </label>
                  ))}
                </div>
              </Field>
              <Field label="Documentos">
                <div className="flex flex-wrap gap-2 pt-1">
                  {['pdf', 'docx', 'xlsx'].map((fmt) => (
                    <label key={fmt} className="flex items-center gap-1 text-[11px] uppercase text-slate-600">
                      <input
                        type="checkbox"
                        checked={form.document_formats.includes(fmt)}
                        onChange={(event) => setForm({
                          ...form,
                          document_formats: event.target.checked
                            ? [...form.document_formats, fmt]
                            : form.document_formats.filter((value) => value !== fmt),
                        })}
                      />
                      {fmt}
                    </label>
                  ))}
                </div>
              </Field>
            </div>
            <div className="mt-3 flex flex-wrap gap-2">
              <button className="btn-ghost" onClick={runCheck} disabled={checking}>
                {checking ? <Spinner /> : <ShieldCheck className="h-4 w-4" />} Verificar integridad
              </button>
              <button className="btn-ghost" onClick={runPreview} disabled={previewing}>
                {previewing ? <Spinner /> : <Sparkles className="h-4 w-4" />} Vista previa
              </button>
              <button className="btn-primary" onClick={generate} disabled={generating || (check && !check.can_generate)}>
                {generating ? <Spinner /> : <Play className="h-4 w-4" />} Generar informe
              </button>
            </div>

            {check ? (
              <div className="mt-3 space-y-1">
                <Callout tone={check.can_generate ? 'success' : 'danger'} title={check.can_generate ? 'Integridad correcta' : 'Bloqueos detectados'}>
                  {check.message}
                </Callout>
                {check.integrity.checks.map((item) => (
                  <p key={item.code} className={`text-[11px] ${item.status === 'ok' ? 'text-slate-600' : item.status === 'advertencia' ? 'text-amber-700' : 'text-red-700'}`}>
                    {item.code} · {item.name}: {item.detail}
                  </p>
                ))}
              </div>
            ) : null}

            {preview ? (
              <div className="mt-3 rounded-lg border border-slate-200 p-3">
                <p className="text-xs font-semibold text-brand-900">Vista previa: {preview.tables.length} tablas y {preview.sections.length} secciones</p>
                <ul className="mt-1 list-disc pl-5 text-[11px] text-slate-600">
                  {preview.sections.map((section) => <li key={section.code}>{section.title}</li>)}
                </ul>
                <p className="mt-2 text-[11px] text-slate-500">
                  Tablas previstas: {preview.tables.map((table) => table.code).join(', ')}
                </p>
              </div>
            ) : null}
          </Card>

          <Card>
            <SectionTitle hint="Cada regeneración crea una versión nueva.">3 · Reportes generados</SectionTitle>
            {!reports.length ? (
              <EmptyState message="Todavía no hay reportes" hint="Configure el alcance y pulse Generar informe." />
            ) : (
              <div className="overflow-x-auto">
                <table className="min-w-full text-[11px]">
                  <thead className="bg-slate-50">
                    <tr>
                      <th className="th">Código</th>
                      <th className="th">Título</th>
                      <th className="th">Tipo</th>
                      <th className="th">Fases</th>
                      <th className="th text-right">Tablas</th>
                      <th className="th text-right">Figuras</th>
                      <th className="th">Estado</th>
                      <th className="th text-right">v</th>
                      <th className="th" />
                    </tr>
                  </thead>
                  <tbody>
                    {reports.map((report) => (
                      <tr key={report.id} className="border-t border-slate-100">
                        <td className="td font-mono">{report.code}</td>
                        <td className="td max-w-[260px] truncate">{report.title}</td>
                        <td className="td">{report.type_label}</td>
                        <td className="td">{report.phases.join(', ')}</td>
                        <td className="td text-right tabular-nums">{report.tables}</td>
                        <td className="td text-right tabular-nums">{report.figures}</td>
                        <td className="td"><Badge tone={report.status === 'aprobado' ? 'green' : report.status === 'revision' ? 'amber' : 'slate'}>{report.status}</Badge></td>
                        <td className="td text-right tabular-nums">{report.version}</td>
                        <td className="td text-right">
                          <Link className="font-semibold text-brand-700 hover:underline" to={`/informes/${report.id}`}>Abrir</Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>

          <Callout tone="warning" title="Trazabilidad">
            Un informe no se actualiza en silencio: si los resultados cambian, debe regenerarse y se
            crea una versión nueva. Las interpretaciones automáticas son revisables y el informe
            conserva el registro de integridad de los datos con los que se generó.
          </Callout>
        </>
      )}
    </div>
  )
}
