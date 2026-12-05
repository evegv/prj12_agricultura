import { useCallback, useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { CheckCircle2, Package, Plus } from 'lucide-react'
import { api } from '../lib/api'
import { formatDate, formatNumber } from '../lib/format'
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
  Spinner,
  useToast,
} from '../components/ui'

const EVENT_LABELS = {
  preparacion_terreno: 'Preparación del terreno',
  siembra: 'Siembra',
  aplicacion_insumos: 'Aplicación de insumos',
  mantenimiento: 'Mantenimiento',
  cosecha: 'Cosecha',
  almacenamiento: 'Almacenamiento',
  transporte: 'Transporte',
  comercializacion: 'Comercialización',
  transferencia: 'Transferencia de custodia',
}

const EMPTY = {
  plot_id: '',
  event_type: 'siembra',
  event_date: new Date().toISOString().slice(0, 10),
  responsible: '',
  location_name: '',
  latitude: '',
  longitude: '',
  description: '',
  quantity_kg: '',
  counterpart: '',
  document_ref: '',
  is_verified: false,
}

export default function Traceability() {
  const { hasPermission } = useAuth()
  const toast = useToast()
  const canWrite = hasPermission('events:write')
  const [searchParams] = useSearchParams()
  const plotFilter = searchParams.get('plot_id') || ''

  const [rows, setRows] = useState([])
  const [plots, setPlots] = useState([])
  const [total, setTotal] = useState(0)
  const [pages, setPages] = useState(1)
  const [page, setPage] = useState(1)
  const [eventType, setEventType] = useState('')
  const [verified, setVerified] = useState('')
  const [plotId, setPlotId] = useState(plotFilter)
  const [loading, setLoading] = useState(true)
  const [modal, setModal] = useState(false)
  const [form, setForm] = useState(EMPTY)
  const [saving, setSaving] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const response = await api.get('/events', {
        page,
        page_size: 15,
        event_type: eventType || undefined,
        is_verified: verified === '' ? undefined : verified === 'true',
        plot_id: plotId || undefined,
      })
      setRows(response.items)
      setTotal(response.total)
      setPages(response.pages)
    } catch (err) {
      toast.error(err.detail || 'No se pudieron cargar los eventos')
    } finally {
      setLoading(false)
    }
  }, [page, eventType, verified, plotId, toast])

  useEffect(() => {
    load()
  }, [load])

  useEffect(() => {
    api
      .get('/plots', { page_size: 200 })
      .then((response) => setPlots(response.items))
      .catch(() => setPlots([]))
  }, [])

  const submit = async (event) => {
    event.preventDefault()
    setSaving(true)
    try {
      await api.post('/events', {
        ...form,
        plot_id: Number(form.plot_id),
        latitude: form.latitude === '' ? null : Number(form.latitude),
        longitude: form.longitude === '' ? null : Number(form.longitude),
        quantity_kg: form.quantity_kg === '' ? null : Number(form.quantity_kg),
        location_name: form.location_name || null,
        description: form.description || null,
        counterpart: form.counterpart || null,
        document_ref: form.document_ref || null,
      })
      toast.success('Evento registrado y trazabilidad recalculada')
      setModal(false)
      load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo registrar el evento')
    } finally {
      setSaving(false)
    }
  }

  const verify = async (row) => {
    try {
      await api.post(`/events/${row.id}/verify`)
      toast.success('Evento verificado')
      load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo verificar el evento')
    }
  }

  const columns = [
    {
      key: 'event_date',
      header: 'Fecha',
      render: (row) => <span className="text-xs font-semibold text-slate-700">{formatDate(row.event_date)}</span>,
    },
    {
      key: 'plot_code',
      header: 'Lote',
      render: (row) => (
        <Link to={`/lotes/${row.plot_id}`} className="font-mono text-xs font-bold text-brand-800 hover:underline">
          {row.plot_code}
        </Link>
      ),
    },
    { key: 'event_type', header: 'Evento', render: (row) => <Badge tone="blue">{EVENT_LABELS[row.event_type] || row.event_type}</Badge> },
    { key: 'responsible', header: 'Responsable' },
    { key: 'location_name', header: 'Ubicación', render: (row) => row.location_name || '—' },
    { key: 'quantity_kg', header: 'Cantidad', align: 'right', render: (row) => (row.quantity_kg ? `${formatNumber(row.quantity_kg, 1)} kg` : '—') },
    { key: 'counterpart', header: 'Contraparte', render: (row) => row.counterpart || '—' },
    {
      key: 'is_verified',
      header: 'Verificación',
      render: (row) =>
        row.is_verified ? <Badge tone="green">verificado</Badge> : <Badge tone="amber">pendiente</Badge>,
    },
    ...(canWrite
      ? [
          {
            key: 'actions',
            header: '',
            align: 'right',
            render: (row) =>
              row.is_verified ? null : (
                <button
                  onClick={() => verify(row)}
                  className="rounded-md p-1.5 text-slate-500 hover:bg-brand-50 hover:text-brand-800"
                  title="Verificar evento"
                >
                  <CheckCircle2 className="h-4 w-4" />
                </button>
              ),
          },
        ]
      : []),
  ]

  return (
    <div>
      <PageHeader
        icon={Package}
        title="Trazabilidad de la cadena"
        subtitle="Eventos de preparación, siembra, insumos, mantenimiento, cosecha, almacenamiento, transporte, comercialización y transferencia de custodia."
        actions={
          <>
            <ExportButton kind="eventos" filters={{ plot_id: plotId || undefined }} />
            {canWrite ? (
              <button
                onClick={() => {
                  setForm({ ...EMPTY, plot_id: plotId || '' })
                  setModal(true)
                }}
                className="btn-primary"
              >
                <Plus className="h-4 w-4" /> Registrar evento
              </button>
            ) : null}
          </>
        }
      />

      <Card>
        <div className="mb-4 flex flex-wrap items-center gap-2">
          <select value={plotId} onChange={(event) => { setPage(1); setPlotId(event.target.value) }} className="input w-64">
            <option value="">Todos los lotes</option>
            {plots.map((plot) => (
              <option key={plot.id} value={plot.id}>
                {plot.code} · {plot.crop}
              </option>
            ))}
          </select>
          <select value={eventType} onChange={(event) => { setPage(1); setEventType(event.target.value) }} className="input w-56">
            <option value="">Todos los tipos</option>
            {Object.entries(EVENT_LABELS).map(([code, label]) => (
              <option key={code} value={code}>
                {label}
              </option>
            ))}
          </select>
          <select value={verified} onChange={(event) => { setPage(1); setVerified(event.target.value) }} className="input w-44">
            <option value="">Verificación: todas</option>
            <option value="true">Verificados</option>
            <option value="false">Sin verificar</option>
          </select>
          <Badge tone="green">{formatNumber(total)} eventos</Badge>
        </div>

        <DataTable columns={columns} rows={rows} loading={loading} empty="No hay eventos registrados" />
        <Pagination page={page} pages={pages} total={total} pageSize={15} onChange={setPage} />
      </Card>

      <div className="mt-4">
        <Callout tone="info" title="Regla de integridad">
          No se permiten dos eventos del mismo tipo en la misma fecha para un lote (restricción
          única en base de datos). Cada alta, modificación o baja recalcula el estado de
          trazabilidad del lote y queda registrada en la bitácora.
        </Callout>
      </div>

      <Modal
        open={modal}
        onClose={() => setModal(false)}
        title="Registrar evento de la cadena"
        size="lg"
        footer={
          <>
            <button className="btn-ghost" onClick={() => setModal(false)}>
              Cancelar
            </button>
            <button className="btn-primary" onClick={submit} disabled={saving}>
              {saving ? <Spinner className="text-white" /> : null} Guardar evento
            </button>
          </>
        }
      >
        <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2">
          <Field label="Lote" required>
            <select required value={form.plot_id} onChange={(event) => setForm({ ...form, plot_id: event.target.value })} className="input">
              <option value="">Seleccione un lote…</option>
              {plots.map((plot) => (
                <option key={plot.id} value={plot.id}>
                  {plot.code} · {plot.crop} · {plot.producer_name}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Tipo de evento" required>
            <select value={form.event_type} onChange={(event) => setForm({ ...form, event_type: event.target.value })} className="input">
              {Object.entries(EVENT_LABELS).map(([code, label]) => (
                <option key={code} value={code}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Fecha del evento" required>
            <input required type="date" value={form.event_date} onChange={(event) => setForm({ ...form, event_date: event.target.value })} className="input" />
          </Field>
          <Field label="Responsable" required>
            <input required value={form.responsible} onChange={(event) => setForm({ ...form, responsible: event.target.value })} className="input" />
          </Field>
          <Field label="Ubicación">
            <input value={form.location_name} onChange={(event) => setForm({ ...form, location_name: event.target.value })} className="input" />
          </Field>
          <Field label="Cantidad (kg)" hint="Obligatoria en cosecha y comercialización">
            <input type="number" min="0" step="0.01" value={form.quantity_kg} onChange={(event) => setForm({ ...form, quantity_kg: event.target.value })} className="input" />
          </Field>
          <Field label="Latitud">
            <input type="number" step="0.000001" value={form.latitude} onChange={(event) => setForm({ ...form, latitude: event.target.value })} className="input" />
          </Field>
          <Field label="Longitud">
            <input type="number" step="0.000001" value={form.longitude} onChange={(event) => setForm({ ...form, longitude: event.target.value })} className="input" />
          </Field>
          <Field label="Contraparte">
            <input value={form.counterpart} onChange={(event) => setForm({ ...form, counterpart: event.target.value })} className="input" />
          </Field>
          <Field label="Referencia documental">
            <input value={form.document_ref} onChange={(event) => setForm({ ...form, document_ref: event.target.value })} className="input" />
          </Field>
          <div className="sm:col-span-2">
            <Field label="Descripción">
              <textarea rows={2} value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} className="input" />
            </Field>
          </div>
          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={form.is_verified}
              onChange={(event) => setForm({ ...form, is_verified: event.target.checked })}
              className="h-4 w-4 rounded border-slate-300"
            />
            Evento con evidencia verificada
          </label>
        </form>
      </Modal>
    </div>
  )
}
