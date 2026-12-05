import { useCallback, useEffect, useMemo, useState } from 'react'
import { Download, FileBarChart2, FileSpreadsheet, FileText, Play } from 'lucide-react'
import { api, downloadBlob } from '../lib/api'
import { useAuth } from '../lib/auth'
import {
  Badge,
  Callout,
  Card,
  DataTable,
  Field,
  PageHeader,
  Pagination,
  SectionTitle,
  Spinner,
  useToast,
} from '../components/ui'

const FORMAT_ICON = { pdf: FileText, docx: FileText, xlsx: FileSpreadsheet }

export default function Reports() {
  const { hasPermission } = useAuth()
  const toast = useToast()
  const canGenerate = hasPermission('reports:generate')

  const [types, setTypes] = useState([])
  const [history, setHistory] = useState([])
  const [total, setTotal] = useState(0)
  const [pages, setPages] = useState(1)
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [kind, setKind] = useState('ejecutivo')
  const [fmt, setFmt] = useState('pdf')
  const [filters, setFilters] = useState({ department: '', crop: '', date_from: '', date_to: '', risk_level: '', period_a: '', period_b: '' })

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [typeData, columns] = await Promise.all([api.get('/reports/types'), api.get('/reports', { page, page_size: 10 })])
      setTypes(typeData)
      setHistory(columns.items)
      setTotal(columns.total)
      setPages(columns.pages)
    } catch (err) {
      toast.error(err.detail || 'No se pudieron cargar los reportes')
    } finally {
      setLoading(false)
    }
  }, [page, toast])

  useEffect(() => {
    load()
  }, [load])

  const generate = async () => {
    setBusy(true)
    try {
      const cleanFilters = Object.fromEntries(Object.entries(filters).filter(([, value]) => value))
      const result = await api.post('/reports', { kind, fmt, filters: cleanFilters })
      toast.success(`Reporte generado: ${result.title}`)
      const blob = await api.blob(`/reports/${result.id}/download`)
      await downloadBlob(blob, `${result.kind}.${result.fmt}`)
      load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo generar el reporte')
    } finally {
      setBusy(false)
    }
  }

  const download = async (row) => {
    try {
      const blob = await api.blob(`/reports/${row.id}/download`)
      await downloadBlob(blob, `${row.kind}-${row.id}.${row.fmt}`)
    } catch (err) {
      toast.error(err.detail || 'No se pudo descargar el reporte')
    }
  }

  const grouped = useMemo(() => {
    const groups = {}
    types.forEach((type) => {
      groups[type.scope] = groups[type.scope] || []
      groups[type.scope].push(type)
    })
    return groups
  }, [types])

  const columns = [
    { key: 'title', header: 'Reporte', render: (row) => <span className="font-semibold text-brand-900">{row.title}</span> },
    { key: 'kind', header: 'Tipo', render: (row) => <Badge tone="slate">{row.kind}</Badge> },
    { key: 'fmt', header: 'Formato', render: (row) => <Badge tone="blue">{row.fmt}</Badge> },
    {
      key: 'created_at',
      header: 'Generado',
      render: (row) => new Date(row.created_at).toLocaleString('es-PE'),
    },
    {
      key: 'actions',
      header: '',
      align: 'right',
      render: (row) => (
        <button onClick={() => download(row)} className="rounded-md p-1.5 text-slate-500 hover:bg-brand-50 hover:text-brand-800" title="Descargar">
          <Download className="h-4 w-4" />
        </button>
      ),
    },
  ]

  return (
    <div>
      <PageHeader
        icon={FileBarChart2}
        title="Reportes"
        subtitle="Doce reportes operacionales, ambientales, de auditoría y gerenciales, exportables a PDF, Word y Excel con título, fecha, filtros, tablas, figuras, fuentes e interpretación."
      />

      <div className="grid gap-4 lg:grid-cols-[360px_1fr]">
        <Card>
          <SectionTitle hint="Seleccione tipo, formato y filtros">Generar reporte</SectionTitle>
          <div className="space-y-3">
            <Field label="Tipo de reporte">
              <select value={kind} onChange={(event) => setKind(event.target.value)} className="input">
                {Object.entries(grouped).map(([scope, items]) => (
                  <optgroup key={scope} label={scope}>
                    {items.map((item) => (
                      <option key={item.code} value={item.code}>
                        {item.label}
                      </option>
                    ))}
                  </optgroup>
                ))}
              </select>
            </Field>
            <Field label="Formato">
              <div className="grid grid-cols-3 gap-2">
                {['pdf', 'docx', 'xlsx'].map((format) => {
                  const Icon = FORMAT_ICON[format]
                  return (
                    <button
                      key={format}
                      onClick={() => setFmt(format)}
                      className={`flex flex-col items-center gap-1 rounded-lg border px-2 py-2 text-xs font-semibold transition ${
                        fmt === format
                          ? 'border-brand-600 bg-brand-50 text-brand-800'
                          : 'border-slate-200 text-slate-600 hover:bg-slate-50'
                      }`}
                    >
                      <Icon className="h-4 w-4" />
                      {format.toUpperCase()}
                    </button>
                  )
                })}
              </div>
            </Field>
            <div className="grid grid-cols-2 gap-2">
              <Field label="Departamento">
                <input value={filters.department} onChange={(event) => setFilters({ ...filters, department: event.target.value })} className="input" placeholder="Todos" />
              </Field>
              <Field label="Cultivo">
                <input value={filters.crop} onChange={(event) => setFilters({ ...filters, crop: event.target.value })} className="input" placeholder="Todos" />
              </Field>
              <Field label="Desde">
                <input type="date" value={filters.date_from} onChange={(event) => setFilters({ ...filters, date_from: event.target.value })} className="input" />
              </Field>
              <Field label="Hasta">
                <input type="date" value={filters.date_to} onChange={(event) => setFilters({ ...filters, date_to: event.target.value })} className="input" />
              </Field>
            </div>
            {kind === 'riesgos' ? (
              <Field label="Nivel de riesgo">
                <select value={filters.risk_level} onChange={(event) => setFilters({ ...filters, risk_level: event.target.value })} className="input">
                  <option value="">Todos</option>
                  {['bajo', 'medio', 'alto', 'critico'].map((level) => (
                    <option key={level} value={level}>
                      {level}
                    </option>
                  ))}
                </select>
              </Field>
            ) : null}
            {kind === 'comparativo' ? (
              <div className="grid grid-cols-2 gap-2">
                <Field label="Periodo A">
                  <input type="date" value={filters.period_a} onChange={(event) => setFilters({ ...filters, period_a: event.target.value })} className="input" />
                </Field>
                <Field label="Periodo B">
                  <input type="date" value={filters.period_b} onChange={(event) => setFilters({ ...filters, period_b: event.target.value })} className="input" />
                </Field>
              </div>
            ) : null}
            <button onClick={generate} disabled={!canGenerate || busy} className="btn-primary w-full">
              {busy ? <Spinner className="text-white" /> : <Play className="h-4 w-4" />} Generar y descargar
            </button>
            {!canGenerate ? (
              <p className="text-[11px] text-slate-500">Su rol no permite generar reportes (solo consulta).</p>
            ) : null}
          </div>
        </Card>

        <div className="space-y-4">
          <Card>
            <SectionTitle hint="Cada reporte incluye tablas numeradas, fuentes e interpretación">
              Reportes generados
            </SectionTitle>
            <DataTable columns={columns} rows={history} loading={loading} empty="Aún no se han generado reportes" />
            <Pagination page={page} pages={pages} total={total} pageSize={10} onChange={setPage} />
          </Card>

          <Callout tone="info" title="Contenido de cada reporte">
            Título y fecha de generación, filtros aplicados, tablas con numeración, unidad y fuente,
            figuras cuando corresponda, fuentes de información e interpretación contextualizada. El
            documento declara expresamente que los datos son demostrativos.
          </Callout>
        </div>
      </div>
    </div>
  )
}
