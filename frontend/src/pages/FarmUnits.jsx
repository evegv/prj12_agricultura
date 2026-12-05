import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Plus, Warehouse } from 'lucide-react'
import { api } from '../lib/api'
import { formatHa, formatNumber } from '../lib/format'
import { useAuth } from '../lib/auth'
import {
  Badge,
  Callout,
  Card,
  DataTable,
  Field,
  Modal,
  PageHeader,
  Pagination,
  SearchInput,
  Spinner,
  StatusBadge,
  useToast,
} from '../components/ui'

const EMPTY = {
  producer_id: '',
  code: '',
  name: '',
  department: '',
  province: '',
  district: '',
  latitude: '',
  longitude: '',
  total_area_ha: '',
  tenure_type: 'propiedad',
  altitude_m: '',
  status: 'activo',
}

export default function FarmUnits() {
  const { hasPermission } = useAuth()
  const toast = useToast()
  const canWrite = hasPermission('plots:write')

  const [rows, setRows] = useState([])
  const [producers, setProducers] = useState([])
  const [total, setTotal] = useState(0)
  const [pages, setPages] = useState(1)
  const [page, setPage] = useState(1)
  const [query, setQuery] = useState('')
  const [loading, setLoading] = useState(true)
  const [modal, setModal] = useState(false)
  const [form, setForm] = useState(EMPTY)
  const [saving, setSaving] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const response = await api.get('/farm-units', { page, page_size: 15, q: query || undefined })
      setRows(response.items)
      setTotal(response.total)
      setPages(response.pages)
    } catch (err) {
      toast.error(err.detail || 'No se pudieron cargar las unidades')
    } finally {
      setLoading(false)
    }
  }, [page, query, toast])

  useEffect(() => {
    const timer = setTimeout(load, query ? 320 : 0)
    return () => clearTimeout(timer)
  }, [load, query])

  useEffect(() => {
    api
      .get('/producers', { page_size: 200 })
      .then((response) => setProducers(response.items))
      .catch(() => setProducers([]))
  }, [])

  const openCreate = () => {
    setForm(EMPTY)
    setModal(true)
  }

  const submit = async (event) => {
    event.preventDefault()
    setSaving(true)
    try {
      await api.post('/farm-units', {
        ...form,
        producer_id: Number(form.producer_id),
        latitude: Number(form.latitude),
        longitude: Number(form.longitude),
        total_area_ha: form.total_area_ha === '' ? 0 : Number(form.total_area_ha),
        altitude_m: form.altitude_m === '' ? null : Number(form.altitude_m),
      })
      toast.success('Unidad productiva registrada')
      setModal(false)
      load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo registrar la unidad')
    } finally {
      setSaving(false)
    }
  }

  const columns = [
    { key: 'code', header: 'Código', render: (row) => <span className="font-mono text-xs font-semibold">{row.code}</span> },
    {
      key: 'name',
      header: 'Unidad productiva',
      render: (row) => (
        <div>
          <p className="font-semibold text-brand-900">{row.name}</p>
          <p className="text-[11px] text-slate-500">{row.producer_name}</p>
        </div>
      ),
    },
    {
      key: 'ubicacion',
      header: 'Ubicación',
      render: (row) => (
        <span className="text-xs text-slate-600">
          {row.district}
          <span className="block text-[11px] text-slate-400">
            {row.province}, {row.department}
          </span>
        </span>
      ),
    },
    { key: 'tenure_type', header: 'Tenencia', render: (row) => <span className="capitalize">{row.tenure_type}</span> },
    { key: 'total_area_ha', header: 'Superficie', align: 'right', render: (row) => formatHa(row.total_area_ha) },
    { key: 'altitude_m', header: 'Altitud', align: 'right', render: (row) => (row.altitude_m ? `${formatNumber(row.altitude_m)} m` : '—') },
    {
      key: 'plots_count',
      header: 'Lotes',
      align: 'right',
      render: (row) => (
        <Link to={`/lotes?farm_unit_id=${row.id}`} className="font-semibold text-brand-700 hover:underline">
          {formatNumber(row.plots_count)}
        </Link>
      ),
    },
    { key: 'status', header: 'Estado', render: (row) => <StatusBadge value={row.status} /> },
  ]

  return (
    <div>
      <PageHeader
        icon={Warehouse}
        title="Unidades productivas"
        subtitle="Predios que agrupan lotes de un mismo productor, con ubicación, tenencia y altitud."
        actions={
          canWrite ? (
            <button onClick={openCreate} className="btn-primary">
              <Plus className="h-4 w-4" /> Nueva unidad
            </button>
          ) : null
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
            placeholder="Buscar por nombre o código de unidad…"
            className="w-full sm:w-80"
          />
          <Badge tone="green">{formatNumber(total)} unidades</Badge>
        </div>
        <DataTable columns={columns} rows={rows} loading={loading} empty="No hay unidades registradas" />
        <Pagination page={page} pages={pages} total={total} pageSize={15} onChange={setPage} />
      </Card>

      <Modal
        open={modal}
        onClose={() => setModal(false)}
        title="Registrar unidad productiva"
        size="lg"
        footer={
          <>
            <button className="btn-ghost" onClick={() => setModal(false)}>
              Cancelar
            </button>
            <button className="btn-primary" onClick={submit} disabled={saving}>
              {saving ? <Spinner className="text-white" /> : null} Guardar
            </button>
          </>
        }
      >
        <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2">
          <Field label="Productor" required>
            <select
              required
              value={form.producer_id}
              onChange={(event) => setForm({ ...form, producer_id: event.target.value })}
              className="input"
            >
              <option value="">Seleccione un productor…</option>
              {producers.map((producer) => (
                <option key={producer.id} value={producer.id}>
                  {producer.code} · {producer.full_name}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Código de unidad" required>
            <input required value={form.code} onChange={(event) => setForm({ ...form, code: event.target.value })} className="input" placeholder="UP-001-1" />
          </Field>
          <Field label="Nombre" required>
            <input required value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} className="input" />
          </Field>
          <Field label="Tipo de tenencia">
            <select value={form.tenure_type} onChange={(event) => setForm({ ...form, tenure_type: event.target.value })} className="input">
              {['propiedad', 'posesion', 'arrendamiento', 'comunidad'].map((type) => (
                <option key={type}>{type}</option>
              ))}
            </select>
          </Field>
          <Field label="Departamento" required>
            <input required value={form.department} onChange={(event) => setForm({ ...form, department: event.target.value })} className="input" />
          </Field>
          <Field label="Provincia" required>
            <input required value={form.province} onChange={(event) => setForm({ ...form, province: event.target.value })} className="input" />
          </Field>
          <Field label="Distrito" required>
            <input required value={form.district} onChange={(event) => setForm({ ...form, district: event.target.value })} className="input" />
          </Field>
          <Field label="Altitud (m s. n. m.)">
            <input type="number" value={form.altitude_m} onChange={(event) => setForm({ ...form, altitude_m: event.target.value })} className="input" />
          </Field>
          <Field label="Latitud" required>
            <input required type="number" step="0.000001" value={form.latitude} onChange={(event) => setForm({ ...form, latitude: event.target.value })} className="input" />
          </Field>
          <Field label="Longitud" required>
            <input required type="number" step="0.000001" value={form.longitude} onChange={(event) => setForm({ ...form, longitude: event.target.value })} className="input" />
          </Field>
          <Field label="Superficie total (ha)">
            <input type="number" min="0" step="0.01" value={form.total_area_ha} onChange={(event) => setForm({ ...form, total_area_ha: event.target.value })} className="input" />
          </Field>
          <Field label="Estado">
            <select value={form.status} onChange={(event) => setForm({ ...form, status: event.target.value })} className="input">
              {['activo', 'inactivo'].map((status) => (
                <option key={status}>{status}</option>
              ))}
            </select>
          </Field>
        </form>
      </Modal>
    </div>
  )
}
