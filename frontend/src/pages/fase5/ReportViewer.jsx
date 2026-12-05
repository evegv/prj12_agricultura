import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  ArrowLeft,
  CheckCircle2,
  Copy,
  Download,
  FileSpreadsheet,
  FileText,
  GitCompare,
  Image as ImageIcon,
  Pencil,
  RefreshCw,
  Save,
  ShieldCheck,
  Table as TableIcon,
} from 'lucide-react'
import { api, downloadBlob } from '../../lib/api'
import {
  Badge,
  Callout,
  Card,
  EmptyState,
  Modal,
  PageHeader,
  SectionTitle,
  Spinner,
  Stat,
  Tabs,
  useToast,
} from '../../components/ui'

const FORMAT_ICON = { pdf: FileText, docx: FileText, xlsx: FileSpreadsheet }

export default function ReportViewer() {
  const { id } = useParams()
  const toast = useToast()
  const [report, setReport] = useState(null)
  const [loading, setLoading] = useState(true)
  const [tab, setTab] = useState('contenido')
  const [editing, setEditing] = useState(null)
  const [draft, setDraft] = useState('')
  const [busy, setBusy] = useState(false)
  const [comparison, setComparison] = useState(null)
  const [compareForm, setCompareForm] = useState({ first: 1, second: 1 })

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const data = await api.get(`/reports-center/${id}`)
      setReport(data)
      const versions = data.versions || []
      if (versions.length > 1) {
        setCompareForm({ first: versions[0].version, second: versions[versions.length - 1].version })
      } else if (versions.length === 1) {
        setCompareForm({ first: versions[0].version, second: versions[0].version })
      }
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar el reporte')
    } finally {
      setLoading(false)
    }
  }, [id, toast])

  useEffect(() => { load() }, [load])

  const download = async (file) => {
    try {
      const blob = await api.blob(`/reports-center/${id}/files/${file.id}`)
      await downloadBlob(blob, `${report.code}_v${file.version}.${file.format}`)
      toast.success(`Descargado ${file.format.toUpperCase()}`)
    } catch (err) {
      toast.error(err.detail || 'No se pudo descargar')
    }
  }

  const saveSection = async () => {
    if (!editing) return
    setBusy(true)
    try {
      await api.request(`/reports-center/${id}/sections/${editing.code}`, { method: 'PATCH', body: { body: draft } })
      toast.success('Sección actualizada')
      setEditing(null)
      await load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo guardar')
    } finally {
      setBusy(false)
    }
  }

  const saveInterpretation = async (item) => {
    setBusy(true)
    try {
      await api.request(`/reports-center/${id}/interpretations/${item.id}`, { method: 'PATCH', body: { text: draft } })
      toast.success('Interpretación actualizada')
      setEditing(null)
      await load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo guardar')
    } finally {
      setBusy(false)
    }
  }

  const regenerate = async () => {
    setBusy(true)
    try {
      const data = await api.post(`/reports-center/${id}/regenerate`, { change_note: 'Regeneración manual' })
      toast.success(`Versión ${data.version} generada`)
      await load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo regenerar')
    } finally {
      setBusy(false)
    }
  }

  const duplicate = async () => {
    setBusy(true)
    try {
      const data = await api.post(`/reports-center/${id}/duplicate`, {})
      toast.success(`Copia ${data.code} creada`)
      window.location.href = `/informes/${data.id}`
    } catch (err) {
      toast.error(err.detail || 'No se pudo duplicar')
    } finally {
      setBusy(false)
    }
  }

  const approve = async () => {
    setBusy(true)
    try {
      await api.post(`/reports-center/${id}/approve`, { note: 'Aprobado desde la interfaz' })
      toast.success('Reporte aprobado')
      await load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo aprobar')
    } finally {
      setBusy(false)
    }
  }

  const compare = async () => {
    try {
      const data = await api.get(`/reports-center/${id}/versions/compare`, compareForm)
      setComparison(data)
    } catch (err) {
      toast.error(err.detail || 'No se pudieron comparar las versiones')
    }
  }

  if (loading && !report) {
    return <div className="flex items-center justify-center gap-2 py-20 text-sm text-slate-500"><Spinner /> Cargando reporte…</div>
  }
  if (!report) return <EmptyState message="Reporte no encontrado" />

  const integrity = report.integrity || {}

  return (
    <div>
      <PageHeader
        icon={FileText}
        title={`${report.code} · ${report.title}`}
        subtitle={`${report.type_label} · versión ${report.version} · fases ${report.phases.join(', ')} · ${report.tables_count} tablas · ${report.figures_count} figuras`}
        actions={
          <>
            <Link className="btn-ghost" to="/informes"><ArrowLeft className="h-4 w-4" /> Volver</Link>
            {report.files.map((file) => {
              const Icon = FORMAT_ICON[file.format] || FileText
              return (
                <button key={file.id} className="btn-ghost" onClick={() => download(file)}>
                  <Icon className="h-4 w-4" /> {file.format.toUpperCase()}
                </button>
              )
            })}
            <button className="btn-primary" onClick={approve} disabled={busy || report.status === 'aprobado'}>
              <CheckCircle2 className="h-4 w-4" /> Aprobar
            </button>
          </>
        }
      />

      <div className="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <Stat label="Estado" value={report.status} tone={report.status === 'aprobado' ? 'brand' : 'amber'} />
        <Stat label="Tablas" value={report.tables_count} />
        <Stat label="Figuras" value={report.figures_count} hint={`${report.config?.figure_dpi || 600} DPI`} />
        <Stat label="Interpretaciones" value={report.interpretations_count} />
        <Stat label="Integridad" value={integrity.blocking ? `${integrity.blocking} bloqueos` : 'sin bloqueos'} hint={`${integrity.warnings || 0} advertencias`} />
      </div>

      <Tabs
        tabs={[
          { value: 'contenido', label: 'Contenido' },
          { value: 'tablas', label: 'Tablas' },
          { value: 'figuras', label: 'Figuras' },
          { value: 'interpretaciones', label: 'Interpretaciones' },
          { value: 'versiones', label: 'Versiones e historial' },
        ]}
        active={tab}
        onChange={setTab}
      />

      {tab === 'contenido' ? (
        <div className="space-y-3">
          {report.sections.map((section) => {
            const tables = report.tables.filter((table) => table.section_id === section.id)
            const figures = report.figures.filter((figure) => figure.section_id === section.id)
            return (
              <Card key={section.code}>
                <div className="mb-2 flex items-start justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-bold text-brand-900">{section.position}. {section.title}</h3>
                    <Badge tone={section.review_status === 'aprobada' ? 'green' : section.review_status === 'editada' ? 'amber' : 'slate'}>
                      {section.review_status}
                    </Badge>
                  </div>
                  <button
                    className="btn-ghost"
                    onClick={() => { setEditing({ type: 'section', code: section.code, id: section.id }); setDraft(section.body_edited || section.body) }}
                  >
                    <Pencil className="h-3.5 w-3.5" /> Editar
                  </button>
                </div>
                <p className="whitespace-pre-line text-[11.5px] leading-relaxed text-slate-700">
                  {section.body_edited || section.body || '—'}
                </p>
                {tables.length ? (
                  <div className="mt-3 space-y-3">
                    {tables.map((table) => (
                      <div key={table.id} className="rounded-lg border border-slate-200 p-2">
                        <p className="text-[11px] font-semibold text-brand-900">Tabla {table.number}. {table.title}</p>
                        <div className="mt-1 overflow-x-auto">
                          <table className="min-w-full text-[10px]">
                            <thead className="bg-slate-50">
                              <tr>{table.headers.map((header) => <th key={header} className="th">{header}</th>)}</tr>
                            </thead>
                            <tbody>
                              {table.rows.map((row, index) => (
                                <tr key={index} className="border-t border-slate-100">
                                  {row.map((value, column) => <td key={column} className="td">{String(value)}</td>)}
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                        <p className="mt-1 text-[10px] text-slate-500">{table.description} · n = {table.sample_size} · {table.units}</p>
                        {table.interpretation ? <p className="mt-1 text-[11px] text-slate-700"><strong>Interpretación.</strong> {table.interpretation}</p> : null}
                      </div>
                    ))}
                  </div>
                ) : null}
                {figures.length ? (
                  <div className="mt-3 grid gap-2 sm:grid-cols-2">
                    {figures.map((figure) => (
                      <figure key={figure.id} className="rounded-lg border border-slate-200 p-2">
                        {figure.preview ? <img src={figure.preview} alt={figure.title} className="w-full rounded" /> : null}
                        <figcaption className="mt-1 text-[10px] text-slate-600">
                          <strong>Figura {figure.number}.</strong> {figure.title} · {figure.dpi} DPI
                        </figcaption>
                        {figure.interpretation ? <p className="mt-1 text-[10px] text-slate-700">{figure.interpretation}</p> : null}
                      </figure>
                    ))}
                  </div>
                ) : null}
              </Card>
            )
          })}
        </div>
      ) : null}

      {tab === 'tablas' ? (
        <div className="space-y-3">
          {report.tables.map((table) => (
            <Card key={table.id}>
              <SectionTitle hint={`${table.description} · n = ${table.sample_size}`}>
                <span className="inline-flex items-center gap-1"><TableIcon className="h-4 w-4" /> Tabla {table.number}. {table.title}</span>
              </SectionTitle>
              <div className="overflow-x-auto">
                <table className="min-w-full text-[10px]">
                  <thead className="bg-slate-50">
                    <tr>{table.headers.map((header) => <th key={header} className="th">{header}</th>)}</tr>
                  </thead>
                  <tbody>
                    {table.rows.map((row, index) => (
                      <tr key={index} className="border-t border-slate-100">
                        {row.map((value, column) => <td key={column} className="td">{String(value)}</td>)}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="mt-2 grid gap-1 text-[10px] text-slate-600 sm:grid-cols-2">
                <p><strong>Variables:</strong> {table.variables.join(', ')}</p>
                <p><strong>Unidad:</strong> {table.units}</p>
                <p><strong>Fuente:</strong> {table.source}</p>
                <p><strong>Procedimiento:</strong> {table.procedure}</p>
              </div>
              {table.notes ? <p className="mt-1 text-[10px] italic text-slate-500">Notas: {table.notes}</p> : null}
              {table.interpretation ? <p className="mt-2 rounded bg-brand-50/60 px-2 py-1 text-[11px] text-brand-900">{table.interpretation}</p> : null}
            </Card>
          ))}
        </div>
      ) : null}

      {tab === 'figuras' ? (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {report.figures.map((figure) => (
            <Card key={figure.id}>
              {figure.preview ? <img src={figure.preview} alt={figure.title} className="w-full rounded-lg border border-slate-200" /> : null}
              <p className="mt-2 text-xs font-semibold text-brand-900">Figura {figure.number}. {figure.title}</p>
              <p className="mt-1 text-[10px] text-slate-600">{figure.description}</p>
              <div className="mt-1 flex flex-wrap gap-1">
                <Badge tone={figure.dpi >= 600 ? 'green' : 'amber'}>{figure.dpi} DPI</Badge>
                <Badge tone="slate">{figure.width_px}×{figure.height_px} px</Badge>
                {figure.formats.map((fmt) => <Badge key={fmt} tone="blue">{fmt.toUpperCase()}</Badge>)}
              </div>
              <p className="mt-2 text-[10px] text-slate-500"><strong>Leyenda:</strong> {figure.legend}</p>
              <p className="mt-1 text-[10px] text-slate-500"><strong>Procedimiento:</strong> {figure.procedure}</p>
              {figure.interpretation ? <p className="mt-1 text-[10.5px] text-slate-700">{figure.interpretation}</p> : null}
              {figure.limitations ? <p className="mt-1 text-[10px] italic text-amber-700">{figure.limitations}</p> : null}
            </Card>
          ))}
        </div>
      ) : null}

      {tab === 'interpretaciones' ? (
        <div className="space-y-2">
          {report.interpretations.map((item) => (
            <Card key={item.id}>
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="text-xs font-bold text-brand-900">{item.target_code} · {item.kind}</p>
                  <div className="mt-1 flex gap-1">
                    <Badge tone="slate">{item.target_type}</Badge>
                    <Badge tone={item.review_status === 'aprobada' ? 'green' : item.review_status === 'editada' ? 'amber' : 'blue'}>
                      {item.review_status}
                    </Badge>
                    <Badge tone="slate">v{item.version}</Badge>
                  </div>
                </div>
                <button
                  className="btn-ghost"
                  onClick={() => { setEditing({ type: 'interpretation', id: item.id, code: item.target_code }); setDraft(item.text) }}
                >
                  <Pencil className="h-3.5 w-3.5" /> Editar
                </button>
              </div>
              <p className="mt-2 text-[11px] leading-relaxed text-slate-700">{item.text}</p>
              <p className="mt-1 text-[10px] text-slate-400">Método: {item.method}</p>
            </Card>
          ))}
        </div>
      ) : null}

      {tab === 'versiones' ? (
        <div className="space-y-3">
          <Card>
            <SectionTitle hint="Cada versión conserva sus archivos y su instantánea de configuración.">Versiones</SectionTitle>
            <table className="min-w-full text-[11px]">
              <thead className="bg-slate-50">
                <tr><th className="th text-right">Versión</th><th className="th text-right">Tablas</th><th className="th text-right">Figuras</th><th className="th text-right">Interpretaciones</th><th className="th">Nota</th><th className="th">Fecha</th></tr>
              </thead>
              <tbody>
                {report.versions.map((version) => (
                  <tr key={version.version} className="border-t border-slate-100">
                    <td className="td text-right tabular-nums">v{version.version}</td>
                    <td className="td text-right tabular-nums">{version.tables}</td>
                    <td className="td text-right tabular-nums">{version.figures}</td>
                    <td className="td text-right tabular-nums">{version.interpretations}</td>
                    <td className="td">{version.note}</td>
                    <td className="td whitespace-nowrap">{String(version.created_at || '').slice(0, 16).replace('T', ' ')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="mt-3 flex flex-wrap gap-2">
              <button className="btn-ghost" onClick={regenerate} disabled={busy}>
                {busy ? <Spinner /> : <RefreshCw className="h-4 w-4" />} Regenerar (nueva versión)
              </button>
              <button className="btn-ghost" onClick={duplicate} disabled={busy}>
                <Copy className="h-4 w-4" /> Duplicar
              </button>
              <button className="btn-ghost" onClick={compare} disabled={report.versions.length < 2}>
                <GitCompare className="h-4 w-4" /> Comparar v{compareForm.first} y v{compareForm.second}
              </button>
            </div>
            {comparison ? (
              <div className="mt-3 rounded-lg border border-slate-200 p-2">
                <p className="text-[11px] text-slate-700">{comparison.note}</p>
                <table className="mt-2 min-w-full text-[10px]">
                  <thead className="bg-slate-50">
                    <tr><th className="th">Formato</th><th className="th">SHA-256 v{comparison.first.version}</th><th className="th">SHA-256 v{comparison.second.version}</th><th className="th">Cambió</th></tr>
                  </thead>
                  <tbody>
                    {comparison.files.map((file) => (
                      <tr key={file.format} className="border-t border-slate-100">
                        <td className="td uppercase">{file.format}</td>
                        <td className="td font-mono text-[9px]">{(file.before_sha256 || '—').slice(0, 16)}</td>
                        <td className="td font-mono text-[9px]">{(file.after_sha256 || '—').slice(0, 16)}</td>
                        <td className="td">{file.changed ? 'sí' : 'no'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : null}
          </Card>

          <Card>
            <SectionTitle>Archivos e historial</SectionTitle>
            <div className="space-y-1">
              {report.files.map((file) => (
                <div key={file.id} className="flex items-center justify-between gap-2 rounded border border-slate-200 px-2 py-1 text-[11px]">
                  <span className="font-mono">{file.format.toUpperCase()} · v{file.version}</span>
                  <span className="text-slate-500">{(file.size / 1024).toFixed(0)} KB · SHA {(file.sha256 || '').slice(0, 12)}</span>
                  <button className="btn-ghost" onClick={() => download(file)}><Download className="h-3.5 w-3.5" /> Descargar</button>
                </div>
              ))}
            </div>
            <div className="mt-3 space-y-1 text-[10px] text-slate-500">
              {report.history.map((item, index) => (
                <p key={index}>{String(item.created_at || '').slice(0, 19).replace('T', ' ')} · {item.action} {item.format ? `(${item.format})` : ''} · {item.detail}</p>
              ))}
            </div>
          </Card>

          <Card>
            <SectionTitle><span className="inline-flex items-center gap-1"><ShieldCheck className="h-4 w-4" /> Integridad registrada</span></SectionTitle>
            <div className="space-y-1">
              {(integrity.checks || []).map((item) => (
                <p key={item.code} className={`text-[11px] ${item.status === 'ok' ? 'text-slate-600' : item.status === 'advertencia' ? 'text-amber-700' : 'text-red-700'}`}>
                  {item.code} · {item.name}: {item.detail}
                </p>
              ))}
            </div>
          </Card>
        </div>
      ) : null}

      <Modal
        open={Boolean(editing)}
        onClose={() => setEditing(null)}
        title={editing?.type === 'section' ? 'Editar sección' : 'Editar interpretación'}
        size="xl"
      >
        <textarea className="input min-h-64 font-mono text-[11px]" value={draft} onChange={(event) => setDraft(event.target.value)} />
        <div className="mt-3 flex justify-end gap-2">
          <button className="btn-ghost" onClick={() => setEditing(null)}>Cancelar</button>
          <button
            className="btn-primary"
            disabled={busy}
            onClick={() => {
              if (editing?.type === 'section') saveSection()
              else saveInterpretation(editing)
            }}
          >
            {busy ? <Spinner /> : <Save className="h-4 w-4" />} Guardar
          </button>
        </div>
      </Modal>
    </div>
  )
}
