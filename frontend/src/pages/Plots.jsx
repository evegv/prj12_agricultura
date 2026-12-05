import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Download, Plus, QrCode, Sprout } from 'lucide-react'
import { api, downloadBlob } from '../lib/api'
import { formatHa, formatNumber } from '../lib/format'
import { useAuth } from '../lib/auth'
import {
  Badge,
  Card,
  DataTable,
  ExportButton,
  Field,
  Modal,
  PageHeader,
  Pagination,
  RiskBadge,
  SearchInput,
  Spinner,
  StatusBadge,
  useToast,
} from '../components/ui'

const CROPS = ['cacao', 'café', 'palma aceitera', 'arroz', 'maíz', 'papa', 'quinua', 'soya']
const EMPTY = {
  farm_unit_id: '',
  code: '',
  name: '',
  crop: 'cacao',
  variety: '',
  area_ha: '',
  establishment_date: '',
  latitude: '',
  longitude: '',
  geometry_wkt: '',
  harvest_year: new Date().getFullYear(),
}

export default function Plots() {
  const { hasPermission } = useAuth()
  const toast = useToast()
  const canWrite = hasPermission('plots:write')
  const [searchParams] = useSearchParams()

  const [rows, setRows] = useState([])
  const [units, setUnits] = useState([])
  const [total, setTotal] = useState(0)
  const [pages, setPages] = useState(1)
  const [page, setPage] = useState(1)
  const [query, setQuery] = useState('')
  const [crop, setCrop] = useState('')
  const [traceability, setTraceability] = useState('')
  const [loading, setLoading] = useState(true)
  const [modal, setModal] = useState(false)
  const [form, setForm] = useState(EMPTY)
  const [saving, setSaving] = useState(false)
  const [qr, setQr] = useState(null)

  const producerId = searchParams.get('producer_id')
  const farmUnitId = searchParams.get('farm_unit_id')

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const response = await api.get('/plots', {
        page,
        page_size: 15,
        q: query || undefined,
        crop: crop || undefined,
        traceability_status: traceability || undefined,
        producer_id: producerId || undefined,
        farm_unit_id: farmUnitId || undefined,
      })
      setRows(response.items)
      setTotal(response.total)
      setPages(response.pages)
    } catch (err) {
      toast.error(err.detail || 'No se pudieron cargar los lotes')
    } finally {
      setLoading(false)
    }
  }, [page, query, crop, traceability, producerId, farmUnitId, toast])

  useEffect(() => {
    const timer = setTimeout(load, query ? 320 : 0)
    return () => clearTimeout(timer)
  }, [load, query])

  useEffect(() => {
    api
      .get('/farm-units', { page_size: 200 })
      .then((response) => setUnits(response.items))
      .catch(() => setUnits([]))
  }, [])

  const submit = async (event) => {
    event.preventDefault()
    setSaving(true)
    try {
      const payload = {
        ...form,
        farm_unit_id: Number(form.farm_unit_id),
        area_ha: Number(form.area_ha),
        latitude: Number(form.latitude),
        longitude: Number(form.longitude),
        variety: form.variety || null,
        establishment_date: form.establishment_date || null,
        geometry_wkt: form.geometry_wkt || null,
        harvest_year: form.harvest_year ? Number(form.harvest_year) : null,
      }
      await api.post('/plots', payload)
      toast.success('Lote registrado y código QR generado')
      setModal(false)
      load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo registrar el lote')
    } finally {
      setSaving(false)
    }
  }

  const openQr = async (plot) => {
    const blob = await api.blob(`/qr/plot/${plot.id}`)
    setQr({ plot, url: URL.createObjectURL(blob), blob })
  }

  const downloadQr = async () => {
    if (qr) await downloadBlob(qr.blob, `qr-${qr.plot.code}.png`)
  }

  const unitOptions = useMemo(
    () => units.map((unit) => ({ value: String(unit.id), label: `${unit.code} · ${unit.name} (${unit.producer_name})` })),
    [units],
  )

  const columns = [
    {
      key: 'code',
      header: 'Lote',
      render: (row) => (
        <Link to={`/lotes/${row.id}`} className="font-mono text-xs font-bold text-brand-800 hover:underline">
          {row.code}
        </Link>
      ),
    },
    {
      key: 'name',
      header: 'Cultivo',
      render: (row) => (
        <div>
          <p className="font-semibold capitalize text-brand-900">{row.crop}</p>
          <p className="text-[11px] text-slate-500">{row.variety || 'sin variedad'} · {formatHa(row.area_ha)}</p>
        </div>
      ),
    },
    {
      key: 'producer',
      header: 'Productor / unidad',
      render: (row) => (
        <span className="text-xs text-slate-600">
          {row.producer_name}
          <span className="block text-[11px] text-slate-400">{row.farm_unit_name}</span>
        </span>
      ),
    },
    {
      key: 'location',
      header: 'Ubicación',
      render: (row) => (
        <span className="text-xs text-slate-600">
          {row.district}
          <span className="block text-[11px] text-slate-400">{row.department}</span>
        </span>
      ),
    },
    { key: 'events_count', header: 'Eventos', align: 'right' },
    { key: 'documents_count', header: 'Docs.', align: 'right' },
    { key: 'traceability_status', header: 'Trazabilidad', render: (row) => <StatusBadge value={row.traceability_status} /> },
    { key: 'verification_status', header: 'Verificación', render: (row) => <StatusBadge value={row.verification_status} /> },
    { key: 'last_risk_level', header: 'Riesgo', render: (row) => <RiskBadge level={row.last_risk_level} /> },
    {
      key: 'qr',
      header: '',
      align: 'right',
      render: (row) => (
        <button
          onClick={() => openQr(row)}
          title="Ver código QR"
          className="rounded-md p-1.5 text-slate-500 hover:bg-brand-50 hover:text-brand-800"
        >
          <QrCode className="h-4 w-4" />
        </button>
      ),
    },
  ]

  return (
    <div>
      <PageHeader
        icon={Sprout}
        title="Lotes agrícolas"
        subtitle="Cada lote tiene identificador único, georreferenciación, estado de trazabilidad y código QR verificable."
        actions={
          <>
            <ExportButton
              kind="unidades_lotes"
              filters={{ crop: crop || undefined, producer_id: producerId || undefined }}
            />
            {canWrite ? (
              <button
                onClick={() => {
                  setForm({ ...EMPTY, farm_unit_id: farmUnitId || '' })
                  setModal(true)
                }}
                className="btn-primary"
              >
                <Plus className="h-4 w-4" /> Registrar lote
              </button>
            ) : null}
          </>
        }
      />

      <Card>
        <div className="mb-4 flex flex-wrap items-center gap-2">
          <SearchInput
            value={query}
            onChange={(value) => {
              setPage(1)
              setQuery(value)
            }}
            placeholder="Buscar por código, nombre o cultivo…"
            className="w-full sm:w-72"
          />
          <select value={crop} onChange={(event) => { setPage(1); setCrop(event.target.value) }} className="input w-40">
            <option value="">Todos los cultivos</option>
            {CROPS.map((item) => (
              <option key={item} value={item}>
                {item}
              </option>
            ))}
          </select>
          <select
            value={traceability}
            onChange={(event) => {
              setPage(1)
              setTraceability(event.target.value)
            }}
            className="input w-44"
          >
            <option value="">Toda la trazabilidad</option>
            <option value="completa">Completa</option>
            <option value="incompleta">Incompleta</option>
          </select>
          <Badge tone="green">{formatNumber(total)} lotes</Badge>
          <Link to="/mapa" className="btn-ghost ml-auto">
            Ver en el mapa
          </Link>
        </div>

        <DataTable columns={columns} rows={rows} loading={loading} empty="No hay lotes registrados" />
        <Pagination page={page} pages={pages} total={total} pageSize={15} onChange={setPage} />
      </Card>

      <Modal
        open={modal}
        onClose={() => setModal(false)}
        title="Registrar lote"
        size="lg"
        footer={
          <>
            <button className="btn-ghost" onClick={() => setModal(false)}>
              Cancelar
            </button>
            <button className="btn-primary" onClick={submit} disabled={saving}>
              {saving ? <Spinner className="text-white" /> : null} Registrar lote
            </button>
          </>
        }
      >
        <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2">
          <Field label="Unidad productiva" required>
            <select
              required
              value={form.farm_unit_id}
              onChange={(event) => setForm({ ...form, farm_unit_id: event.target.value })}
              className="input"
            >
              <option value="">Seleccione una unidad…</option>
              {unitOptions.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Código de lote" required hint="Identificador único en la plataforma">
            <input required value={form.code} onChange={(event) => setForm({ ...form, code: event.target.value })} className="input" placeholder="LOTE-001-11" />
          </Field>
          <Field label="Nombre" required>
            <input required value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} className="input" />
          </Field>
          <Field label="Cultivo" required>
            <select value={form.crop} onChange={(event) => setForm({ ...form, crop: event.target.value })} className="input">
              {CROPS.map((item) => (
                <option key={item}>{item}</option>
              ))}
            </select>
          </Field>
          <Field label="Variedad">
            <input value={form.variety} onChange={(event) => setForm({ ...form, variety: event.target.value })} className="input" />
          </Field>
          <Field label="Área (ha)" required>
            <input required type="number" min="0.01" step="0.01" value={form.area_ha} onChange={(event) => setForm({ ...form, area_ha: event.target.value })} className="input" />
          </Field>
          <Field label="Latitud" required>
            <input required type="number" step="0.000001" value={form.latitude} onChange={(event) => setForm({ ...form, latitude: event.target.value })} className="input" />
          </Field>
          <Field label="Longitud" required>
            <input required type="number" step="0.000001" value={form.longitude} onChange={(event) => setForm({ ...form, longitude: event.target.value })} className="input" />
          </Field>
          <Field label="Fecha de establecimiento">
            <input type="date" value={form.establishment_date} onChange={(event) => setForm({ ...form, establishment_date: event.target.value })} className="input" />
          </Field>
          <Field label="Año de cosecha">
            <input type="number" min="1990" max="2100" value={form.harvest_year} onChange={(event) => setForm({ ...form, harvest_year: event.target.value })} className="input" />
          </Field>
          <div className="sm:col-span-2">
            <Field
              label="Polígono WKT (opcional)"
              hint="Ej.: POLYGON ((-74.80 -8.48, -74.79 -8.48, -74.79 -8.47, -74.80 -8.47, -74.80 -8.48)). Si se informa, se valida contra el área declarada (tolerancia 25%)."
            >
              <textarea
                rows={2}
                value={form.geometry_wkt}
                onChange={(event) => setForm({ ...form, geometry_wkt: event.target.value })}
                className="input font-mono text-xs"
              />
            </Field>
          </div>
        </form>
      </Modal>

      <Modal
        open={Boolean(qr)}
        onClose={() => {
          URL.revokeObjectURL(qr?.url)
          setQr(null)
        }}
        title={`Código QR · ${qr?.plot?.code || ''}`}
        footer={
          <>
            <Link to={`/lotes/${qr?.plot?.id}`} className="btn-ghost">
              Abrir ficha del lote
            </Link>
            <button className="btn-primary" onClick={downloadQr}>
              <Download className="h-4 w-4" /> Descargar PNG
            </button>
          </>
        }
      >
        {qr ? (
          <div className="flex flex-col items-center gap-3 text-center">
            <img src={qr.url} alt={`QR de ${qr.plot.code}`} className="h-64 w-64 rounded-xl border border-slate-200" />
            <p className="text-sm text-slate-600">
              El código contiene una URL firmada con HMAC. La consulta pública muestra únicamente
              información autorizada, sin datos personales ni comerciales.
            </p>
            <p className="rounded-lg bg-slate-50 px-3 py-2 font-mono text-[11px] text-slate-500">
              /verificar/{qr.plot.qr_token}
            </p>
          </div>
        ) : null}
      </Modal>
    </div>
  )
}
