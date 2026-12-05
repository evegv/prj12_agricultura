import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Activity, AlertTriangle, ShieldCheck, Sparkles, ThumbsDown, ThumbsUp } from 'lucide-react'
import { api } from '../lib/api'
import { formatNumber, percent } from '../lib/format'
import { useAuth } from '../lib/auth'
import {
  Badge,
  Callout,
  Card,
  DataTable,
  ExportButton,
  Field,
  Modal,
  PageHeader,
  Pagination,
  RiskBadge,
  SectionTitle,
  Spinner,
  Stat,
  StatusBadge,
  useToast,
} from '../components/ui'

export default function Risks() {
  const { hasPermission } = useAuth()
  const toast = useToast()
  const canWrite = hasPermission('risks:write')
  const canReview = hasPermission('risks:review')

  const [rows, setRows] = useState([])
  const [summary, setSummary] = useState(null)
  const [levels, setLevels] = useState(null)
  const [total, setTotal] = useState(0)
  const [pages, setPages] = useState(1)
  const [page, setPage] = useState(1)
  const [level, setLevel] = useState('')
  const [status, setStatus] = useState('')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [detail, setDetail] = useState(null)
  const [review, setReview] = useState(null)
  const [note, setNote] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [response, summaryData] = await Promise.all([
        api.get('/risks', { page, page_size: 15, risk_level: level || undefined, status: status || undefined }),
        api.get('/risks/summary'),
      ])
      setRows(response.items)
      setTotal(response.total)
      setPages(response.pages)
      setSummary(summaryData)
      if (!levels) {
        const levelData = await api.get('/risks/levels')
        setLevels(levelData)
      }
    } catch (err) {
      toast.error(err.detail || 'No se pudieron cargar las evaluaciones')
    } finally {
      setLoading(false)
    }
  }, [page, level, status, levels, toast])

  useEffect(() => {
    load()
  }, [load])

  const evaluateBatch = async () => {
    setBusy(true)
    try {
      const result = await api.post('/risks/evaluate-batch?limit=80&only_pending=true')
      toast.success(`${result.evaluated} lotes evaluados (${result.errors} errores)`)
      load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo ejecutar la evaluación masiva')
    } finally {
      setBusy(false)
    }
  }

  const submitReview = async () => {
    try {
      await api.post(`/risks/${review.id}/review`, {
        status: review.status,
        reviewer_note: note || null,
      })
      toast.success('Revisión registrada')
      setReview(null)
      setNote('')
      load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo registrar la revisión')
    }
  }

  const columns = [
    {
      key: 'plot_code',
      header: 'Lote',
      render: (row) => (
        <Link to={`/lotes/${row.plot_id}`} className="font-mono text-xs font-bold text-brand-800 hover:underline">
          {row.plot_code}
        </Link>
      ),
    },
    { key: 'risk_level', header: 'Nivel', render: (row) => <RiskBadge level={row.risk_level} /> },
    {
      key: 'risk_score',
      header: 'Puntaje',
      align: 'right',
      render: (row) => <span className="font-semibold tabular-nums">{formatNumber(row.risk_score, 1)}</span>,
    },
    { key: 'confidence', header: 'Confianza', align: 'right', render: (row) => percent(row.confidence * 100, 0) },
    { key: 'model_name', header: 'Modelo', render: (row) => <span className="text-xs">{row.model_name}</span> },
    {
      key: 'assessed_at',
      header: 'Evaluado',
      render: (row) => <span className="text-xs">{new Date(row.assessed_at).toLocaleDateString('es-PE')}</span>,
    },
    { key: 'status', header: 'Estado', render: (row) => <StatusBadge value={row.status} /> },
    {
      key: 'actions',
      header: '',
      align: 'right',
      render: (row) => (
        <div className="flex justify-end gap-1">
          <button
            onClick={() => setDetail(row)}
            className="rounded-md px-2 py-1 text-[11px] font-semibold text-brand-700 hover:bg-brand-50"
          >
            ver
          </button>
          {canReview && row.status === 'pendiente_revision' ? (
            <>
              <button
                onClick={() => {
                  setReview({ ...row, status: 'confirmado' })
                  setNote('')
                }}
                className="rounded-md p-1.5 text-brand-700 hover:bg-brand-50"
                title="Confirmar riesgo"
              >
                <ThumbsUp className="h-4 w-4" />
              </button>
              <button
                onClick={() => {
                  setReview({ ...row, status: 'descartado' })
                  setNote('')
                }}
                className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100"
                title="Descartar alerta"
              >
                <ThumbsDown className="h-4 w-4" />
              </button>
            </>
          ) : null}
        </div>
      ),
    },
  ]

  return (
    <div>
      <PageHeader
        icon={ShieldCheck}
        title="Evaluación de riesgos ambientales"
        subtitle="Integra geolocalización, pérdida de cobertura forestal y proximidad a áreas protegidas con la probabilidad de inconsistencia de trazabilidad."
        actions={
          <>
            <ExportButton kind="riesgos" filters={{ risk_level: level || undefined }} />
            {canWrite ? (
              <button onClick={evaluateBatch} disabled={busy} className="btn-primary">
                {busy ? <Spinner className="text-white" /> : <Sparkles className="h-4 w-4" />} Evaluar lotes pendientes
              </button>
            ) : null}
          </>
        }
      />

      {summary ? (
        <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-5">
          <Stat label="Lotes evaluados" value={formatNumber(summary.evaluated_plots)} icon={Activity} />
          <Stat label="Riesgo bajo" value={formatNumber(summary.by_level.bajo)} tone="brand" />
          <Stat label="Riesgo medio" value={formatNumber(summary.by_level.medio)} tone="amber" />
          <Stat label="Riesgo alto" value={formatNumber(summary.by_level.alto)} tone="red" />
          <Stat label="Riesgo crítico" value={formatNumber(summary.by_level.critico)} tone="violet" />
        </div>
      ) : null}

      <Card>
        <div className="mb-4 flex flex-wrap items-center gap-2">
          <select value={level} onChange={(event) => { setPage(1); setLevel(event.target.value) }} className="input w-40">
            <option value="">Todos los niveles</option>
            {(levels?.levels || []).map((item) => (
              <option key={item.code} value={item.code}>
                {item.label}
              </option>
            ))}
          </select>
          <select value={status} onChange={(event) => { setPage(1); setStatus(event.target.value) }} className="input w-52">
            <option value="">Todos los estados</option>
            <option value="pendiente_revision">Pendiente de revisión</option>
            <option value="confirmado">Confirmado</option>
            <option value="descartado">Descartado</option>
          </select>
          <Badge tone="green">{formatNumber(total)} evaluaciones</Badge>
          {summary ? (
            <Badge tone="amber">{formatNumber(summary.pending_review)} pendientes de revisión humana</Badge>
          ) : null}
        </div>
        <DataTable columns={columns} rows={rows} loading={loading} empty="No hay evaluaciones registradas" />
        <Pagination page={page} pages={pages} total={total} pageSize={15} onChange={setPage} />
      </Card>

      <div className="mt-4">
        <Callout tone="warning" title="Principio de revisión humana">
          Una evaluación de riesgo no acredita por sí sola una infracción ambiental. Todos los
          resultados quedan en estado «pendiente de revisión» hasta que un auditor o analista
          ambiental documente su decisión.
        </Callout>
      </div>

      <Modal open={Boolean(detail)} onClose={() => setDetail(null)} title={`Evaluación · ${detail?.plot_code || ''}`} size="lg">
        {detail ? (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-3">
              <RiskBadge level={detail.risk_level} />
              <span className="text-sm font-semibold text-brand-900">
                Puntaje {formatNumber(detail.risk_score, 1)}/100
              </span>
              <Badge tone="slate">confianza {percent(detail.confidence * 100, 0)}</Badge>
              <Badge tone="blue">
                {detail.model_name} v{detail.model_version}
              </Badge>
            </div>

            <div>
              <SectionTitle hint="Contribución de cada factor al puntaje final">Factores explicados</SectionTitle>
              <ul className="space-y-2">
                {(detail.factors?.items || []).map((factor) => (
                  <li key={factor.code} className="rounded-lg border border-slate-200 px-3 py-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-semibold text-slate-800">{factor.label}</span>
                      <span className={`font-mono text-xs ${factor.contribution > 0 ? 'text-red-600' : 'text-brand-600'}`}>
                        {factor.contribution > 0 ? '+' : ''}
                        {formatNumber(factor.contribution, 3)}
                      </span>
                    </div>
                    <p className="mt-0.5 text-[11px] text-slate-500">{factor.explanation}</p>
                  </li>
                ))}
              </ul>
            </div>

            <div>
              <SectionTitle hint="Datos territoriales utilizados">Evidencia</SectionTitle>
              <div className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-3">
                {Object.entries(detail.evidence || {})
                  .filter(([key]) => key !== 'sources' && key !== 'generated_at')
                  .map(([key, value]) => (
                    <div key={key} className="rounded-lg bg-slate-50 px-2.5 py-1.5">
                      <p className="text-[10px] uppercase tracking-wide text-slate-400">{key.replaceAll('_', ' ')}</p>
                      <p className="font-semibold text-slate-800">{String(value)}</p>
                    </div>
                  ))}
              </div>
              <ul className="mt-2 list-disc pl-5 text-[11px] text-slate-500">
                {(detail.evidence?.sources || []).map((source) => (
                  <li key={source}>{source}</li>
                ))}
              </ul>
            </div>
          </div>
        ) : null}
      </Modal>

      <Modal
        open={Boolean(review)}
        onClose={() => setReview(null)}
        title={review?.status === 'confirmado' ? 'Confirmar riesgo' : 'Descartar alerta'}
        footer={
          <>
            <button className="btn-ghost" onClick={() => setReview(null)}>
              Cancelar
            </button>
            <button className="btn-primary" onClick={submitReview}>
              Registrar revisión
            </button>
          </>
        }
      >
        <p className="mb-3 text-sm text-slate-600">
          La decisión queda registrada en la bitácora con su usuario, fecha y nota.
        </p>
        <Field label="Nota de revisión" hint="Recomendado: describa la verificación realizada">
          <textarea rows={4} value={note} onChange={(event) => setNote(event.target.value)} className="input" />
        </Field>
        {review?.risk_level === 'critico' ? (
          <div className="mt-3">
            <Callout tone="warning">
              Este caso es de nivel crítico. Confirme que revisó la evidencia documental y
              territorial antes de marcarlo como confirmado.
            </Callout>
          </div>
        ) : null}
      </Modal>
    </div>
  )
}
