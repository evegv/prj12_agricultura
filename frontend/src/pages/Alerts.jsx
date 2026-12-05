import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { AlertTriangle, Sparkles } from 'lucide-react'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import {
  Badge,
  Callout,
  Card,
  DataTable,
  ExportButton,
  Modal,
  PageHeader,
  Pagination,
  RiskBadge,
  SectionTitle,
  Spinner,
  useToast,
} from '../components/ui'

const SEVERITY_TONE = { baja: 'green', media: 'amber', alta: 'red', critica: 'purple' }
const SEVERITY_LABEL = { baja: 'Baja', media: 'Media', alta: 'Alta', critica: 'Crítica' }
const TYPE_LABEL = {
  inconsistencia_trazabilidad: 'Inconsistencia de trazabilidad',
  riesgo_ambiental: 'Riesgo ambiental',
  anomalia_registro: 'Anomalía de registro',
  documento_invalido: 'Documento inválido',
  geolocalizacion: 'Inconsistencia geográfica',
}

export default function Alerts() {
  const { hasPermission } = useAuth()
  const toast = useToast()
  const canWrite = hasPermission('alerts:write')

  const [rows, setRows] = useState([])
  const [total, setTotal] = useState(0)
  const [pages, setPages] = useState(1)
  const [page, setPage] = useState(1)
  const [severity, setSeverity] = useState('')
  const [status, setStatus] = useState('')
  const [alertType, setAlertType] = useState('')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [detail, setDetail] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const response = await api.get('/alerts', {
        page,
        page_size: 15,
        severity: severity || undefined,
        status: status || undefined,
        alert_type: alertType || undefined,
      })
      setRows(response.items)
      setTotal(response.total)
      setPages(response.pages)
    } catch (err) {
      toast.error(err.detail || 'No se pudieron cargar las alertas')
    } finally {
      setLoading(false)
    }
  }, [page, severity, status, alertType, toast])

  useEffect(() => {
    load()
  }, [load])

  const generate = async () => {
    setBusy(true)
    try {
      const result = await api.post('/alerts/generate?limit=200')
      toast.success(`${result.created} alertas nuevas generadas`)
      load()
    } catch (err) {
      toast.error(err.detail || 'No se pudieron generar alertas')
    } finally {
      setBusy(false)
    }
  }

  const updateStatus = async (row, newStatus) => {
    try {
      await api.patch(`/alerts/${row.id}`, { status: newStatus })
      toast.success('Estado actualizado')
      load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo actualizar la alerta')
    }
  }

  const columns = [
    {
      key: 'plot_code',
      header: 'Lote',
      render: (row) =>
        row.plot_id ? (
          <Link to={`/lotes/${row.plot_id}`} className="font-mono text-xs font-bold text-brand-800 hover:underline">
            {row.plot_code}
          </Link>
        ) : (
          '—'
        ),
    },
    { key: 'alert_type', header: 'Tipo', render: (row) => <Badge tone="blue">{TYPE_LABEL[row.alert_type] || row.alert_type}</Badge> },
    {
      key: 'severity',
      header: 'Severidad',
      render: (row) => <Badge tone={SEVERITY_TONE[row.severity]}>{SEVERITY_LABEL[row.severity] || row.severity}</Badge>,
    },
    {
      key: 'title',
      header: 'Alerta',
      render: (row) => (
        <button onClick={() => setDetail(row)} className="max-w-md truncate text-left text-sm font-medium text-slate-800 hover:underline">
          {row.title}
        </button>
      ),
    },
    { key: 'model_name', header: 'Origen', render: (row) => <span className="text-[11px] text-slate-500">{row.model_name}</span> },
    {
      key: 'created_at',
      header: 'Fecha',
      render: (row) => <span className="text-xs">{new Date(row.created_at).toLocaleDateString('es-PE')}</span>,
    },
    {
      key: 'status',
      header: 'Estado',
      render: (row) =>
        canWrite ? (
          <select
            value={row.status}
            onChange={(event) => updateStatus(row, event.target.value)}
            className="rounded-md border border-slate-200 px-1.5 py-1 text-[11px]"
          >
            {['abierta', 'en_revision', 'resuelta', 'descartada'].map((option) => (
              <option key={option}>{option}</option>
            ))}
          </select>
        ) : (
          <Badge tone="slate">{row.status}</Badge>
        ),
    },
  ]

  return (
    <div>
      <PageHeader
        icon={AlertTriangle}
        title="Alertas generadas por IA"
        subtitle="Señales de inconsistencia de trazabilidad, riesgo ambiental, documentación y geolocalización, con su evidencia y estado de revisión."
        actions={
          <>
            <ExportButton kind="alertas_ia" filters={{ status: status || undefined }} />
            {canWrite ? (
              <button onClick={generate} disabled={busy} className="btn-primary">
                {busy ? <Spinner className="text-white" /> : <Sparkles className="h-4 w-4" />} Generar alertas
              </button>
            ) : null}
          </>
        }
      />

      <Card>
        <div className="mb-4 flex flex-wrap items-center gap-2">
          <select value={severity} onChange={(event) => { setPage(1); setSeverity(event.target.value) }} className="input w-40">
            <option value="">Toda severidad</option>
            {Object.entries(SEVERITY_LABEL).map(([code, label]) => (
              <option key={code} value={code}>
                {label}
              </option>
            ))}
          </select>
          <select value={status} onChange={(event) => { setPage(1); setStatus(event.target.value) }} className="input w-40">
            <option value="">Todo estado</option>
            {['abierta', 'en_revision', 'resuelta', 'descartada'].map((option) => (
              <option key={option}>{option}</option>
            ))}
          </select>
          <select value={alertType} onChange={(event) => { setPage(1); setAlertType(event.target.value) }} className="input w-60">
            <option value="">Todos los tipos</option>
            {Object.entries(TYPE_LABEL).map(([code, label]) => (
              <option key={code} value={code}>
                {label}
              </option>
            ))}
          </select>
          <Badge tone="green">{total} alertas</Badge>
        </div>
        <DataTable columns={columns} rows={rows} loading={loading} empty="No hay alertas registradas" />
        <Pagination page={page} pages={pages} total={total} pageSize={15} onChange={setPage} />
      </Card>

      <div className="mt-4">
        <Callout tone="info" title="Cómo se generan">
          Las alertas se derivan de las evaluaciones de riesgo vigentes y de reglas deterministas de
          auditoría. Se evita duplicar alertas abiertas del mismo tipo para un lote.
        </Callout>
      </div>

      <Modal open={Boolean(detail)} onClose={() => setDetail(null)} title={detail?.title} size="lg">
        {detail ? (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={SEVERITY_TONE[detail.severity]}>{SEVERITY_LABEL[detail.severity]}</Badge>
              <Badge tone="blue">{TYPE_LABEL[detail.alert_type] || detail.alert_type}</Badge>
              {detail.plot_code ? <Badge tone="slate">Lote {detail.plot_code}</Badge> : null}
              <Badge tone="slate">{detail.status}</Badge>
              {detail.score ? <Badge tone="purple">puntaje {detail.score.toFixed(1)}</Badge> : null}
            </div>
            <p className="text-sm leading-relaxed text-slate-700">{detail.description}</p>
            <div>
              <SectionTitle hint="Datos que sustentan la alerta">Evidencia</SectionTitle>
              <pre className="max-h-72 overflow-auto rounded-lg bg-slate-900 p-3 text-[11px] leading-relaxed text-slate-100">
                {JSON.stringify(detail.evidence, null, 2)}
              </pre>
            </div>
            <div className="flex flex-wrap gap-2">
              {detail.plot_id ? (
                <Link to={`/lotes/${detail.plot_id}`} className="btn-ghost">
                  Abrir ficha del lote
                </Link>
              ) : null}
              {detail.risk_level ? <RiskBadge level={detail.risk_level} /> : null}
            </div>
          </div>
        ) : null}
      </Modal>
    </div>
  )
}
