import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { BarChart3, FileSpreadsheet, FileText, Images, Table as TableIcon } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../../lib/api'
import {
  Badge,
  Callout,
  Card,
  EmptyState,
  PageHeader,
  SectionTitle,
  Spinner,
  Stat,
  useToast,
} from '../../components/ui'

const SERIES = ['#1a3d2b', '#2d6a4f', '#58a377', '#8bc3a0', '#c97b4a', '#d69e2e']
const TOOLTIP = { contentStyle: { borderRadius: 10, border: '1px solid #d8e2dc', fontSize: 12 } }

export default function ReportsDashboard() {
  const toast = useToast()
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      setData(await api.get('/reports-center/dashboard'))
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar el dashboard')
    } finally {
      setLoading(false)
    }
  }, [toast])

  useEffect(() => { load() }, [load])

  if (loading && !data) {
    return <div className="flex items-center justify-center gap-2 py-20 text-sm text-slate-500"><Spinner /> Cargando dashboard…</div>
  }
  if (!data) return <EmptyState message="Sin datos de reportes" />

  const kpis = data.kpis
  const chart = (data.by_type || []).map((row) => ({ tipo: row.label, informes: row.reports }))

  return (
    <div>
      <PageHeader
        icon={BarChart3}
        title="Dashboard de reportes"
        subtitle="Módulos 09 y 13 · Gestión, trazabilidad, control de versiones y estado de revisión de los informes."
        actions={
          <>
            <Link className="btn-ghost" to="/informes"><FileText className="h-4 w-4" /> Nuevo reporte</Link>
            <button className="btn-ghost" onClick={load}>Actualizar</button>
          </>
        }
      />

      <div className="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <Stat label="Reportes" value={kpis.reports} hint={`${kpis.approved} aprobados`} />
        <Stat label="PDF" value={kpis.pdf} tone="brand" />
        <Stat label="Word" value={kpis.docx} tone="sky" />
        <Stat label="Excel" value={kpis.xlsx} tone="violet" />
        <Stat label="Pendientes de revisión" value={kpis.pending_review} tone={kpis.pending_review ? 'amber' : 'brand'} />
        <Stat label="Tablas generadas" value={kpis.tables} />
        <Stat label="Figuras" value={kpis.figures} hint={`${kpis.figures_600} a 600 DPI`} />
        <Stat label="Interpretaciones" value={kpis.interpretations} />
        <Stat label="Secciones editadas" value={kpis.edited_sections} />
        <Stat label="Plantillas" value={(data.templates || []).length} />
      </div>

      <div className="mb-4 grid gap-4 lg:grid-cols-2">
        <Card>
          <SectionTitle hint="Distribución por tipo de plantilla.">Reportes por tipo</SectionTitle>
          {chart.length ? (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chart} margin={{ top: 8, right: 12, bottom: 24, left: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                  <XAxis dataKey="tipo" tick={{ fontSize: 9 }} interval={0} angle={-12} textAnchor="end" height={50} />
                  <YAxis tick={{ fontSize: 10 }} allowDecimals={false} />
                  <Tooltip {...TOOLTIP} />
                  <Bar dataKey="informes" name="Informes" radius={[6, 6, 0, 0]}>
                    {chart.map((row, index) => <Cell key={row.tipo} fill={SERIES[index % SERIES.length]} />)}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : <p className="text-xs text-slate-500">Sin reportes generados.</p>}
        </Card>

        <Card>
          <SectionTitle hint="Cada plantilla define secciones y configuración por defecto.">Plantillas disponibles</SectionTitle>
          <div className="space-y-2">
            {(data.templates || []).map((template) => (
              <div key={template.code} className="rounded-lg border border-slate-200 p-2">
                <div className="flex items-center justify-between gap-2">
                  <p className="text-xs font-semibold text-brand-900">{template.name}</p>
                  <Badge tone="slate">{template.report_type}</Badge>
                </div>
                <p className="mt-1 text-[10px] text-slate-600">{template.description}</p>
                <p className="mt-1 text-[10px] text-slate-500">Secciones: {template.sections.length}</p>
              </div>
            ))}
          </div>
        </Card>
      </div>

      <Card className="mb-4">
        <SectionTitle hint="Los más recientes del módulo.">Últimos reportes</SectionTitle>
        {data.latest.length ? (
          <table className="min-w-full text-[11px]">
            <thead className="bg-slate-50">
              <tr>
                <th className="th">Código</th><th className="th">Título</th><th className="th">Tipo</th>
                <th className="th text-right">Tablas</th><th className="th text-right">Figuras</th>
                <th className="th">Estado</th><th className="th text-right">v</th><th className="th" />
              </tr>
            </thead>
            <tbody>
              {data.latest.map((row) => (
                <tr key={row.id} className="border-t border-slate-100">
                  <td className="td font-mono">{row.code}</td>
                  <td className="td max-w-[280px] truncate">{row.title}</td>
                  <td className="td">{row.type_label}</td>
                  <td className="td text-right tabular-nums">{row.tables}</td>
                  <td className="td text-right tabular-nums">{row.figures}</td>
                  <td className="td"><Badge tone={row.status === 'aprobado' ? 'green' : row.status === 'revision' ? 'amber' : 'slate'}>{row.status}</Badge></td>
                  <td className="td text-right tabular-nums">{row.version}</td>
                  <td className="td text-right"><Link className="font-semibold text-brand-700 hover:underline" to={`/informes/${row.id}`}>Abrir</Link></td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : <p className="text-xs text-slate-500">Sin reportes.</p>}
      </Card>

      <div className="mb-4 grid gap-4 lg:grid-cols-2">
        <Card>
          <SectionTitle>Interpretación automática</SectionTitle>
          <div className="space-y-2">
            {data.interpretations.map((item) => (
              <div key={item.id} className="rounded-lg border border-slate-200 p-2.5">
                <p className="text-xs font-bold text-brand-900">{item.id}. {item.title}</p>
                <p className="mt-1 text-[11px] leading-relaxed text-slate-700">{item.text}</p>
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <SectionTitle>Limitaciones declaradas</SectionTitle>
          <ul className="list-disc space-y-1 pl-5 text-[11px] leading-relaxed text-slate-700">
            {data.limitations.map((item) => <li key={item}>{item}</li>)}
          </ul>
          <Callout tone="warning" title="Control de calidad">
            Antes de exportar, el sistema verifica que toda tabla tenga fuente, que toda figura tenga título
            y resolución, que las interpretaciones estén sustentadas y que las conclusiones se limiten a los
            datos disponibles.
          </Callout>
        </Card>
      </div>

      <Card>
        <SectionTitle>Resumen de artefactos</SectionTitle>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <div className="rounded-lg border border-slate-200 p-3 text-[11px] text-slate-700">
            <p className="flex items-center gap-1 font-semibold text-brand-900"><FileText className="h-3.5 w-3.5" /> Documentos</p>
            <p className="mt-1">{kpis.pdf} PDF · {kpis.docx} Word · {kpis.xlsx} Excel</p>
          </div>
          <div className="rounded-lg border border-slate-200 p-3 text-[11px] text-slate-700">
            <p className="flex items-center gap-1 font-semibold text-brand-900"><Images className="h-3.5 w-3.5" /> Figuras</p>
            <p className="mt-1">{kpis.figures} total · {kpis.figures_600} a 600 DPI</p>
          </div>
          <div className="rounded-lg border border-slate-200 p-3 text-[11px] text-slate-700">
            <p className="flex items-center gap-1 font-semibold text-brand-900"><TableIcon className="h-3.5 w-3.5" /> Tablas</p>
            <p className="mt-1">{kpis.tables} con metadatos e interpretación</p>
          </div>
          <div className="rounded-lg border border-slate-200 p-3 text-[11px] text-slate-700">
            <p className="flex items-center gap-1 font-semibold text-brand-900"><FileSpreadsheet className="h-3.5 w-3.5" /> Revisión</p>
            <p className="mt-1">{kpis.edited_sections} secciones editadas · {kpis.approved} aprobados</p>
          </div>
        </div>
      </Card>
    </div>
  )
}
