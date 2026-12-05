import { useCallback, useEffect, useState } from 'react'
import { Activity, ShieldCheck } from 'lucide-react'
import { api } from '../lib/api'
import { formatNumber } from '../lib/format'
import {
  Badge,
  Callout,
  Card,
  DataTable,
  ExportButton,
  PageHeader,
  Pagination,
  SectionTitle,
  Spinner,
  Stat,
  StatusBadge,
  useToast,
} from '../components/ui'

export default function Audit() {
  const toast = useToast()
  const [rows, setRows] = useState([])
  const [total, setTotal] = useState(0)
  const [pages, setPages] = useState(1)
  const [page, setPage] = useState(1)
  const [stats, setStats] = useState(null)
  const [verification, setVerification] = useState(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [module, setModule] = useState('')
  const [operation, setOperation] = useState('')
  const [query, setQuery] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [response, statsData] = await Promise.all([
        api.get('/audit', {
          page,
          page_size: 20,
          module: module || undefined,
          operation_type: operation || undefined,
          q: query || undefined,
        }),
        api.get('/audit/stats'),
      ])
      setRows(response.items)
      setTotal(response.total)
      setPages(response.pages)
      setStats(statsData)
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar la bitácora')
    } finally {
      setLoading(false)
    }
  }, [page, module, operation, query, toast])

  useEffect(() => {
    const timer = setTimeout(load, query ? 350 : 0)
    return () => clearTimeout(timer)
  }, [load, query])

  const verify = async () => {
    setBusy(true)
    try {
      const result = await api.get('/audit/verify')
      setVerification(result)
      if (result.valid) toast.success(`Cadena íntegra: ${result.total} registros verificados`)
      else toast.error('La cadena presenta inconsistencias')
    } catch (err) {
      toast.error(err.detail || 'No se pudo verificar la cadena')
    } finally {
      setBusy(false)
    }
  }

  const columns = [
    {
      key: 'occurred_at',
      header: 'Fecha y hora',
      render: (row) => <span className="text-xs">{new Date(row.occurred_at).toLocaleString('es-PE')}</span>,
    },
    { key: 'user_email', header: 'Usuario', render: (row) => <span className="text-xs">{row.user_email || 'anónimo'}</span> },
    { key: 'module', header: 'Módulo', render: (row) => <Badge tone="slate">{row.module}</Badge> },
    { key: 'action', header: 'Acción', render: (row) => <span className="text-xs">{row.action}</span> },
    { key: 'operation_type', header: 'Operación' },
    { key: 'entity_id', header: 'Registro', render: (row) => <span className="text-xs">{row.entity || '—'}/{row.entity_id || '—'}</span> },
    { key: 'ip_address', header: 'IP', render: (row) => <span className="font-mono text-[11px]">{row.ip_address || '—'}</span> },
    { key: 'result', header: 'Resultado', render: (row) => <StatusBadge value={row.result} /> },
    {
      key: 'hash',
      header: 'Hash',
      render: (row) => (
        <span className="font-mono text-[10px] text-slate-400" title={`prev: ${row.prev_hash}`}>
          {row.record_hash.slice(0, 10)}…
        </span>
      ),
    },
  ]

  return (
    <div>
      <PageHeader
        icon={Activity}
        title="Auditoría y bitácora"
        subtitle="Registro automático de accesos y operaciones con usuario, fecha, IP, módulo, acción y resultado. Cada registro se encadena por hash para detectar alteraciones."
        actions={
          <>
            <ExportButton kind="auditoria" />
            <button onClick={verify} disabled={busy} className="btn-primary">
              {busy ? <Spinner className="text-white" /> : <ShieldCheck className="h-4 w-4" />} Verificar integridad
            </button>
          </>
        }
      />

      {stats ? (
        <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-4">
          <Stat label="Registros totales" value={formatNumber(stats.total)} icon={Activity} />
          <Stat label="Eventos fallidos" value={formatNumber(stats.failures)} tone="red" />
          <Stat label="Módulos con actividad" value={formatNumber(stats.by_module.length)} />
          <Stat
            label="Operación más frecuente"
            value={stats.by_operation[0]?.operation || '—'}
            hint={`${formatNumber(stats.by_operation[0]?.count || 0)} registros`}
          />
        </div>
      ) : null}

      {verification ? (
        <div className="mb-4">
          <Callout tone={verification.valid ? 'success' : 'danger'} title={verification.valid ? 'Cadena íntegra' : 'Cadena alterada'}>
            {verification.total} registros verificados. {verification.valid
              ? 'Todos los hashes y enlaces previos son consistentes: no se detectaron modificaciones.'
              : `Se detectaron ${verification.broken.length} inconsistencias: ${verification.broken
                  .map((item) => `#${item.id} (${item.issue})`)
                  .join(', ')}`}
          </Callout>
        </div>
      ) : null}

      <Card>
        <div className="mb-4 flex flex-wrap items-center gap-2">
          <input
            value={query}
            onChange={(event) => {
              setPage(1)
              setQuery(event.target.value)
            }}
            placeholder="Buscar por acción o detalle…"
            className="input w-64"
          />
          <select value={module} onChange={(event) => { setPage(1); setModule(event.target.value) }} className="input w-48">
            <option value="">Todos los módulos</option>
            {(stats?.by_module || []).map((item) => (
              <option key={item.module} value={item.module}>
                {item.module}
              </option>
            ))}
          </select>
          <select value={operation} onChange={(event) => { setPage(1); setOperation(event.target.value) }} className="input w-44">
            <option value="">Toda operación</option>
            {['login', 'logout', 'consulta', 'creacion', 'modificacion', 'eliminacion'].map((option) => (
              <option key={option} value={option}>
                {option}
              </option>
            ))}
          </select>
          <Badge tone="green">{formatNumber(total)} registros</Badge>
        </div>
        <DataTable columns={columns} rows={rows} loading={loading} empty="No hay registros de auditoría" />
        <Pagination page={page} pages={pages} total={total} pageSize={20} onChange={setPage} />
      </Card>

      <div className="mt-4 grid gap-3 md:grid-cols-2">
        <Card>
          <SectionTitle hint="Distribución por módulo">Actividad por módulo</SectionTitle>
          <ul className="space-y-1.5">
            {(stats?.by_module || []).slice(0, 8).map((item) => {
              const max = Math.max(...(stats?.by_module || []).map((row) => row.count), 1)
              return (
                <li key={item.module} className="flex items-center gap-2 text-xs">
                  <span className="w-36 truncate text-slate-600">{item.module}</span>
                  <div className="h-2 flex-1 overflow-hidden rounded-full bg-slate-100">
                    <div className="h-full rounded-full bg-brand-400" style={{ width: `${(item.count / max) * 100}%` }} />
                  </div>
                  <span className="w-10 text-right tabular-nums text-slate-500">{item.count}</span>
                </li>
              )
            })}
          </ul>
        </Card>
        <Card>
          <SectionTitle hint="Protección contra modificaciones">Cómo se protege la bitácora</SectionTitle>
          <p className="text-sm leading-relaxed text-slate-700">
            Cada registro incluye el hash del registro anterior y un hash calculado sobre sus propios
            campos. Si alguien modifica o elimina un registro intermedio, la verificación recalcula la
            cadena y reporta el primer punto de ruptura. La escritura se serializa con un bloqueo de
            asesoría en PostgreSQL para evitar bifurcaciones.
          </p>
        </Card>
      </div>
    </div>
  )
}
