import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Pencil, Plus, Trash2, Users } from 'lucide-react'
import { api } from '../lib/api'
import { formatHa, formatNumber } from '../lib/format'
import { useAuth } from '../lib/auth'
import {
  Badge,
  Callout,
  Card,
  DataTable,
  EmptyState,
  ExportButton,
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
  full_name: '',
  doc_type: 'DNI',
  doc_number: '',
  phone: '',
  email: '',
  organization: '',
  activity: 'agricultura',
  address: '',
  department: '',
  province: '',
  district: '',
  latitude: '',
  longitude: '',
  total_area_ha: '',
  status: 'activo',
}

export default function Producers() {
  const { hasPermission } = useAuth()
  const toast = useToast()
  const canWrite = hasPermission('producers:write')

  const [rows, setRows] = useState([])
  const [total, setTotal] = useState(0)
  const [pages, setPages] = useState(1)
  const [page, setPage] = useState(1)
  const [query, setQuery] = useState('')
  const [department, setDepartment] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [modal, setModal] = useState(null)
  const [form, setForm] = useState(EMPTY)
  const [saving, setSaving] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const response = await api.get('/producers', {
        page,
        page_size: 15,
        q: query || undefined,
        department: department || undefined,
      })
      setRows(response.items)
      setTotal(response.total)
      setPages(response.pages)
    } catch (err) {
      setError(err.detail || 'No se pudieron cargar los productores')
    } finally {
      setLoading(false)
    }
  }, [page, query, department])

  useEffect(() => {
    const timer = setTimeout(load, query ? 320 : 0)
    return () => clearTimeout(timer)
  }, [load, query])

  const openCreate = () => {
    setForm(EMPTY)
    setModal({ mode: 'create' })
  }

  const openEdit = (producer) => {
    setForm({
      ...EMPTY,
      ...producer,
      phone: producer.phone || '',
      email: producer.email || '',
      organization: producer.organization || '',
      address: producer.address || '',
      latitude: producer.latitude ?? '',
      longitude: producer.longitude ?? '',
      total_area_ha: producer.total_area_ha ?? '',
    })
    setModal({ mode: 'edit', id: producer.id })
  }

  const submit = async (event) => {
    event.preventDefault()
    setSaving(true)
    try {
      const payload = {
        ...form,
        latitude: form.latitude === '' ? null : Number(form.latitude),
        longitude: form.longitude === '' ? null : Number(form.longitude),
        total_area_ha: form.total_area_ha === '' ? 0 : Number(form.total_area_ha),
        email: form.email || null,
        phone: form.phone || null,
        organization: form.organization || null,
        address: form.address || null,
      }
      if (modal.mode === 'create') {
        await api.post('/producers', payload)
        toast.success(`Productor ${form.full_name} registrado`)
      } else {
        const { doc_number, doc_type, ...rest } = payload
        await api.patch(`/producers/${modal.id}`, rest)
        toast.success('Productor actualizado')
      }
      setModal(null)
      load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo guardar el productor')
    } finally {
      setSaving(false)
    }
  }

  const remove = async (producer) => {
    if (!window.confirm(`¿Eliminar o desactivar a ${producer.full_name}?`)) return
    try {
      const response = await api.del(`/producers/${producer.id}`)
      toast.success(response.detail)
      load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo eliminar')
    }
  }

  const columns = [
    {
      key: 'code',
      header: 'Código',
      render: (row) => <span className="font-mono text-xs font-semibold text-brand-800">{row.code}</span>,
    },
    {
      key: 'full_name',
      header: 'Productor',
      render: (row) => (
        <div>
          <p className="font-semibold text-brand-900">{row.full_name}</p>
          <p className="text-[11px] text-slate-500">
            {row.doc_type} {row.doc_number} · {row.organization || 'sin organización'}
          </p>
        </div>
      ),
    },
    {
      key: 'location',
      header: 'Ubicación',
      render: (row) => (
        <span className="text-xs text-slate-600">
          {row.district}, {row.province}
          <span className="block text-[11px] text-slate-400">{row.department}</span>
        </span>
      ),
    },
    { key: 'activity', header: 'Actividad', render: (row) => <span className="capitalize">{row.activity}</span> },
    { key: 'total_area_ha', header: 'Superficie', align: 'right', render: (row) => formatHa(row.total_area_ha) },
    { key: 'farm_units_count', header: 'Unidades', align: 'right' },
    {
      key: 'plots_count',
      header: 'Lotes',
      align: 'right',
      render: (row) => (
        <Link to={`/lotes?producer_id=${row.id}`} className="font-semibold text-brand-700 hover:underline">
          {formatNumber(row.plots_count)}
        </Link>
      ),
    },
    { key: 'status', header: 'Estado', render: (row) => <StatusBadge value={row.status} /> },
    ...(canWrite
      ? [
          {
            key: 'actions',
            header: '',
            align: 'right',
            render: (row) => (
              <div className="flex justify-end gap-1">
                <button
                  onClick={() => openEdit(row)}
                  className="rounded-md p-1.5 text-slate-500 hover:bg-brand-50 hover:text-brand-800"
                  title="Editar"
                >
                  <Pencil className="h-4 w-4" />
                </button>
                <button
                  onClick={() => remove(row)}
                  className="rounded-md p-1.5 text-slate-500 hover:bg-red-50 hover:text-red-700"
                  title="Eliminar"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            ),
          },
        ]
      : []),
  ]

  return (
    <div>
      <PageHeader
        icon={Users}
        title="Productores"
        subtitle="Padrón de productores con identificación, ubicación geográfica, organización y superficie declarada."
        actions={
          <>
            <ExportButton kind="productores" filters={{ department: department || undefined }} />
            {canWrite ? (
              <button onClick={openCreate} className="btn-primary">
                <Plus className="h-4 w-4" /> Registrar productor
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
            placeholder="Buscar por nombre, documento, código u organización…"
            className="w-full sm:w-80"
          />
          <input
            value={department}
            onChange={(event) => {
              setPage(1)
              setDepartment(event.target.value)
            }}
            placeholder="Departamento"
            className="input w-44"
          />
          <Badge tone="green">{formatNumber(total)} productores</Badge>
        </div>

        {error ? <Callout tone="danger">{error}</Callout> : null}

        <DataTable columns={columns} rows={rows} loading={loading} empty="No hay productores registrados" />
        <Pagination page={page} pages={pages} total={total} pageSize={15} onChange={setPage} />
      </Card>

      <Modal
        open={Boolean(modal)}
        onClose={() => setModal(null)}
        title={modal?.mode === 'create' ? 'Registrar productor' : 'Editar productor'}
        size="lg"
        footer={
          <>
            <button className="btn-ghost" onClick={() => setModal(null)}>
              Cancelar
            </button>
            <button className="btn-primary" onClick={submit} disabled={saving}>
              {saving ? <Spinner className="text-white" /> : null} Guardar
            </button>
          </>
        }
      >
        <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2">
          <Field label="Nombre completo" required>
            <input
              required
              minLength={3}
              value={form.full_name}
              onChange={(event) => setForm({ ...form, full_name: event.target.value })}
              className="input"
            />
          </Field>
          <div className="grid grid-cols-2 gap-2">
            <Field label="Tipo de documento">
              <select
                value={form.doc_type}
                onChange={(event) => setForm({ ...form, doc_type: event.target.value })}
                className="input"
                disabled={modal?.mode === 'edit'}
              >
                {['DNI', 'RUC', 'CE', 'PASAPORTE'].map((type) => (
                  <option key={type}>{type}</option>
                ))}
              </select>
            </Field>
            <Field label="Número" required>
              <input
                required
                value={form.doc_number}
                onChange={(event) => setForm({ ...form, doc_number: event.target.value })}
                className="input"
                disabled={modal?.mode === 'edit'}
              />
            </Field>
          </div>
          <Field label="Teléfono">
            <input value={form.phone} onChange={(event) => setForm({ ...form, phone: event.target.value })} className="input" />
          </Field>
          <Field label="Correo">
            <input
              type="email"
              value={form.email}
              onChange={(event) => setForm({ ...form, email: event.target.value })}
              className="input"
            />
          </Field>
          <Field label="Organización o asociación">
            <input
              value={form.organization}
              onChange={(event) => setForm({ ...form, organization: event.target.value })}
              className="input"
            />
          </Field>
          <Field label="Actividad productiva">
            <input value={form.activity} onChange={(event) => setForm({ ...form, activity: event.target.value })} className="input" />
          </Field>
          <Field label="Departamento" required>
            <input
              required
              value={form.department}
              onChange={(event) => setForm({ ...form, department: event.target.value })}
              className="input"
            />
          </Field>
          <Field label="Provincia" required>
            <input
              required
              value={form.province}
              onChange={(event) => setForm({ ...form, province: event.target.value })}
              className="input"
            />
          </Field>
          <Field label="Distrito" required>
            <input
              required
              value={form.district}
              onChange={(event) => setForm({ ...form, district: event.target.value })}
              className="input"
            />
          </Field>
          <Field label="Dirección">
            <input value={form.address} onChange={(event) => setForm({ ...form, address: event.target.value })} className="input" />
          </Field>
          <Field label="Latitud" hint="WGS84, entre -90 y 90">
            <input
              type="number"
              step="0.000001"
              value={form.latitude}
              onChange={(event) => setForm({ ...form, latitude: event.target.value })}
              className="input"
            />
          </Field>
          <Field label="Longitud" hint="WGS84, entre -180 y 180">
            <input
              type="number"
              step="0.000001"
              value={form.longitude}
              onChange={(event) => setForm({ ...form, longitude: event.target.value })}
              className="input"
            />
          </Field>
          <Field label="Superficie agrícola total (ha)">
            <input
              type="number"
              min="0"
              step="0.01"
              value={form.total_area_ha}
              onChange={(event) => setForm({ ...form, total_area_ha: event.target.value })}
              className="input"
            />
          </Field>
          <Field label="Estado">
            <select
              value={form.status}
              onChange={(event) => setForm({ ...form, status: event.target.value })}
              className="input"
            >
              {['activo', 'inactivo', 'suspendido'].map((status) => (
                <option key={status}>{status}</option>
              ))}
            </select>
          </Field>
        </form>
      </Modal>
    </div>
  )
}
