import { useCallback, useEffect, useMemo, useState } from 'react'
import { ClipboardList, Download, History, Pencil, RefreshCw, Save } from 'lucide-react'
import { api, downloadBlob } from '../../lib/api'
import {
  Badge,
  Callout,
  Card,
  DataTable,
  EmptyState,
  Field,
  Modal,
  PageHeader,
  Pagination,
  SearchInput,
  Select,
  Spinner,
  Tabs,
  useToast,
} from '../../components/ui'
import { DatasetSelect, ImageStatusBadge, formatDate, formatNumber } from './shared'

const PAGE_SIZE = 15

const EMPTY_FORM = {
  category_id: '',
  group_id: '',
  subcategory: '',
  description: '',
  capture_date: '',
  source: '',
  label: '',
  observations: '',
  latitude: '',
  longitude: '',
  altitude: '',
  crs: 'EPSG:4326',
  spatial_resolution: '',
  satellite_date: '',
  platform: '',
  territory: '',
}

export default function ImageMetadata() {
  const toast = useToast()
  const [datasets, setDatasets] = useState([])
  const [datasetId, setDatasetId] = useState(null)
  const [catalogs, setCatalogs] = useState({ categories: [], groups: [], statuses: [] })
  const [rows, setRows] = useState([])
  const [total, setTotal] = useState(0)
  const [pages, setPages] = useState(1)
  const [page, setPage] = useState(1)
  const [query, setQuery] = useState('')
  const [filters, setFilters] = useState({ category_id: '', group_id: '', validation_status: '' })
  const [loading, setLoading] = useState(true)
  const [selected, setSelected] = useState([])
  const [editing, setEditing] = useState(null)
  const [form, setForm] = useState(EMPTY_FORM)
  const [saving, setSaving] = useState(false)
  const [history, setHistory] = useState(null)
  const [bulk, setBulk] = useState(null)
  const [bulkFields, setBulkFields] = useState({})
  const [bulkStatus, setBulkStatus] = useState('valido')

  useEffect(() => {
    api.get('/images/catalogs').then((data) => {
      setDatasets(data.datasets || [])
      setCatalogs({ categories: data.categories || [], groups: data.groups || [], statuses: data.statuses || [] })
      if (data.datasets?.length) setDatasetId((current) => current ?? data.datasets[0].id)
    })
  }, [])

  const params = useMemo(
    () => ({
      dataset_id: datasetId || undefined,
      page,
      page_size: PAGE_SIZE,
      q: query || undefined,
      category_id: filters.category_id || undefined,
      group_id: filters.group_id || undefined,
      validation_status: filters.validation_status || undefined,
    }),
    [datasetId, page, query, filters],
  )

  const load = useCallback(async () => {
    if (!datasetId) return
    setLoading(true)
    try {
      const data = await api.get('/images', params)
      setRows(data.items)
      setTotal(data.total)
      setPages(data.pages)
    } catch (err) {
      toast.error(err.detail || 'No se pudieron cargar los registros')
    } finally {
      setLoading(false)
    }
  }, [params, datasetId, toast])

  useEffect(() => {
    const timer = setTimeout(load, query ? 300 : 0)
    return () => clearTimeout(timer)
  }, [load, query])

  const groupedCategories = catalogs.categories.filter((item) => !datasetId || item.dataset_id === datasetId)
  const groupedGroups = catalogs.groups.filter((item) => !datasetId || item.dataset_id === datasetId)

  const openEdit = (row) => {
    const meta = row.metadata
    setForm({
      ...EMPTY_FORM,
      category_id: meta.category_id ?? '',
      group_id: meta.group_id ?? '',
      subcategory: meta.subcategory || '',
      description: meta.description || '',
      capture_date: meta.capture_date || '',
      source: meta.source || '',
      label: meta.label || '',
      observations: meta.observations || '',
      latitude: meta.latitude ?? '',
      longitude: meta.longitude ?? '',
      altitude: meta.altitude ?? '',
      crs: meta.crs || 'EPSG:4326',
      spatial_resolution: meta.spatial_resolution ?? '',
      satellite_date: meta.satellite_date || '',
      platform: meta.platform || '',
      territory: meta.territory || '',
    })
    setEditing(row)
  }

  const submitEdit = async (event) => {
    event.preventDefault()
    if ((form.latitude === '') !== (form.longitude === '')) {
      toast.error('Latitud y longitud deben informarse juntas o ambas vacías')
      return
    }
    setSaving(true)
    try {
      const payload = {
        category_id: form.category_id ? Number(form.category_id) : null,
        group_id: form.group_id ? Number(form.group_id) : null,
        subcategory: form.subcategory,
        description: form.description,
        capture_date: form.capture_date || null,
        source: form.source,
        label: form.label,
        observations: form.observations,
        latitude: form.latitude === '' ? null : Number(form.latitude),
        longitude: form.longitude === '' ? null : Number(form.longitude),
        altitude: form.altitude === '' ? null : Number(form.altitude),
        crs: form.crs,
        spatial_resolution: form.spatial_resolution === '' ? null : Number(form.spatial_resolution),
        satellite_date: form.satellite_date || null,
        platform: form.platform,
        territory: form.territory,
      }
      await api.patch(`/images/${editing.id}/metadata`, payload)
      toast.success('Metadatos actualizados')
      setEditing(null)
      await load()
    } catch (err) {
      toast.error(err.detail || 'No se pudieron guardar los metadatos')
    } finally {
      setSaving(false)
    }
  }

  const openHistory = async (row) => {
    setHistory({ loading: true, uid: row.uid })
    try {
      const data = await api.get(`/images/${row.id}/history`)
      setHistory({ loading: false, ...data })
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar el historial')
      setHistory(null)
    }
  }

  const applyBulk = async () => {
    const changes = {}
    Object.entries(bulkFields).forEach(([key, value]) => {
      if (value === '' || value === undefined || value === null) return
      changes[key] = key === 'category_id' || key === 'group_id' ? Number(value) : value
    })
    if (!Object.keys(changes).length) {
      toast.error('Marque al menos un campo para aplicar')
      return
    }
    setSaving(true)
    try {
      const response = await api.post('/images/bulk-metadata', {
        image_ids: selected,
        changes,
        reason: 'edición masiva desde el editor de metadatos',
      })
      toast.success(response.detail)
      setBulk(null)
      setBulkFields({})
      setSelected([])
      await load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo aplicar la edición masiva')
    } finally {
      setSaving(false)
    }
  }

  const applyBulkStatus = async () => {
    setSaving(true)
    try {
      const response = await api.post('/images/bulk-status', {
        image_ids: selected,
        status: bulkStatus,
        reason: 'validación manual desde el editor',
      })
      toast.success(`${response.updated} registros marcados como ${bulkStatus}`)
      setBulk(null)
      setSelected([])
      await load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo cambiar el estado')
    } finally {
      setSaving(false)
    }
  }

  const exportRows = async (format) => {
    try {
      const blob = await api.blob(`/images/export?format=${format}${datasetId ? `&dataset_id=${datasetId}` : ''}`)
      await downloadBlob(blob, `metadatos.${format === 'xlsx' ? 'xlsx' : 'csv'}`)
      toast.success('Metadatos exportados')
    } catch (err) {
      toast.error(err.detail || 'No se pudo exportar')
    }
  }

  const columns = [
    {
      key: 'select',
      header: '',
      render: (row) => (
        <input
          type="checkbox"
          checked={selected.includes(row.id)}
          onChange={(event) =>
            setSelected((current) => (event.target.checked ? [...current, row.id] : current.filter((id) => id !== row.id)))
          }
        />
      ),
    },
    { key: 'uid', header: 'ID', render: (row) => <span className="font-mono text-[11px]">{row.uid}</span> },
    { key: 'filename', header: 'Archivo', render: (row) => <span className="text-xs">{row.filename}</span> },
    { key: 'category', header: 'Categoría', render: (row) => row.metadata.category },
    { key: 'group', header: 'Grupo', render: (row) => row.metadata.group },
    { key: 'label', header: 'Etiqueta', render: (row) => row.metadata.label || '—' },
    { key: 'capture', header: 'Fecha', render: (row) => formatDate(row.metadata.capture_date) },
    {
      key: 'completeness',
      header: 'Completitud',
      render: (row) => (
        <div className="flex items-center gap-1.5">
          <div className="h-1.5 w-14 overflow-hidden rounded-full bg-slate-200">
            <div
              className={row.metadata.completeness >= 100 ? 'h-full bg-brand-600' : 'h-full bg-amber-500'}
              style={{ width: `${row.metadata.completeness}%` }}
            />
          </div>
          <span className="text-[11px] tabular-nums text-slate-600">{row.metadata.completeness}%</span>
        </div>
      ),
    },
    { key: 'status', header: 'Estado', render: (row) => <ImageStatusBadge status={row.validation_status} /> },
    {
      key: 'actions',
      header: 'Acciones',
      render: (row) => (
        <div className="flex gap-2">
          <button className="text-brand-700 hover:underline" title="Editar" onClick={() => openEdit(row)}>
            <Pencil className="h-3.5 w-3.5" />
          </button>
          <button className="text-slate-500 hover:underline" title="Historial" onClick={() => openHistory(row)}>
            <History className="h-3.5 w-3.5" />
          </button>
        </div>
      ),
    },
  ]

  return (
    <div>
      <PageHeader
        icon={ClipboardList}
        title="Editor y gestión de metadatos"
        subtitle="Módulo 02 · Edición individual y masiva, formularios validados, historial de cambios y exportación a CSV y Excel."
        actions={
          <>
            <button className="btn-ghost" onClick={() => exportRows('csv')}><Download className="h-4 w-4" /> CSV</button>
            <button className="btn-ghost" onClick={() => exportRows('xlsx')}><Download className="h-4 w-4" /> Excel</button>
            <button className="btn-primary" disabled={!selected.length} onClick={() => setBulk({ mode: 'fields' })}>
              <Pencil className="h-4 w-4" /> Editar {selected.length || ''} seleccionados
            </button>
          </>
        }
      />

      <Card className="mb-4">
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-5">
          <div>
            <span className="label">Dataset</span>
            <DatasetSelect datasets={datasets} value={datasetId} onChange={(value) => { setDatasetId(value); setPage(1) }} />
          </div>
          <div>
            <span className="label">Categoría</span>
            <Select
              value={filters.category_id}
              onChange={(value) => { setFilters((f) => ({ ...f, category_id: value })); setPage(1) }}
              options={groupedCategories.map((item) => ({ value: item.id, label: item.name }))}
              placeholder="Todas"
            />
          </div>
          <div>
            <span className="label">Grupo</span>
            <Select
              value={filters.group_id}
              onChange={(value) => { setFilters((f) => ({ ...f, group_id: value })); setPage(1) }}
              options={groupedGroups.map((item) => ({ value: item.id, label: item.name }))}
              placeholder="Todos"
            />
          </div>
          <div>
            <span className="label">Estado</span>
            <Select
              value={filters.validation_status}
              onChange={(value) => { setFilters((f) => ({ ...f, validation_status: value })); setPage(1) }}
              options={catalogs.statuses}
              placeholder="Todos"
            />
          </div>
          <div>
            <span className="label">Buscar</span>
            <SearchInput value={query} onChange={(value) => { setQuery(value); setPage(1) }} />
          </div>
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-slate-600">
          <Badge tone="slate">{formatNumber(total)} registros</Badge>
          <button className="btn-ghost" onClick={() => setBulk({ mode: 'status' })} disabled={!selected.length}>
            <RefreshCw className="h-3.5 w-3.5" /> Cambiar estado de los seleccionados
          </button>
          {selected.length ? (
            <button className="text-brand-700 hover:underline" onClick={() => setSelected([])}>Limpiar selección</button>
          ) : null}
        </div>
      </Card>

      <Card className="p-0">
        <DataTable columns={columns} rows={rows} loading={loading} empty="No hay registros con los filtros aplicados" />
      </Card>
      <Pagination page={page} pages={pages} total={total} pageSize={PAGE_SIZE} onChange={setPage} />

      {/* Editor individual */}
      <Modal
        open={Boolean(editing)}
        onClose={() => setEditing(null)}
        title={editing ? `Metadatos · ${editing.uid}` : 'Metadatos'}
        size="lg"
        footer={
          <>
            <span className="mr-auto text-[11px] text-slate-500">Los campos sin completar reducen la completitud del registro.</span>
            <button className="btn-ghost" onClick={() => setEditing(null)}>Cancelar</button>
            <button className="btn-primary" onClick={submitEdit} disabled={saving}>
              {saving ? <Spinner /> : <Save className="h-4 w-4" />} Guardar
            </button>
          </>
        }
      >
        <form className="grid gap-3 sm:grid-cols-2" onSubmit={submitEdit}>
          <Field label="Categoría" required>
            <select className="input" value={form.category_id} onChange={(event) => setForm({ ...form, category_id: event.target.value })}>
              <option value="">Sin categoría</option>
              {groupedCategories.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
          </Field>
          <Field label="Grupo" required>
            <select className="input" value={form.group_id} onChange={(event) => setForm({ ...form, group_id: event.target.value })}>
              <option value="">Sin grupo</option>
              {groupedGroups.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
          </Field>
          <Field label="Subcategoría">
            <input className="input" value={form.subcategory} onChange={(event) => setForm({ ...form, subcategory: event.target.value })} />
          </Field>
          <Field label="Etiqueta o clase" required>
            <input className="input" value={form.label} onChange={(event) => setForm({ ...form, label: event.target.value })} />
          </Field>
          <Field label="Fecha de captura" required>
            <input type="date" className="input" value={form.capture_date} onChange={(event) => setForm({ ...form, capture_date: event.target.value })} />
          </Field>
          <Field label="Fuente de información" required>
            <input className="input" value={form.source} onChange={(event) => setForm({ ...form, source: event.target.value })} />
          </Field>
          <div className="sm:col-span-2">
            <Field label="Descripción" required>
              <textarea className="input min-h-16" value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} />
            </Field>
          </div>
          <Field label="Latitud" hint="−90 a 90">
            <input type="number" step="0.000001" className="input" value={form.latitude} onChange={(event) => setForm({ ...form, latitude: event.target.value })} />
          </Field>
          <Field label="Longitud" hint="−180 a 180">
            <input type="number" step="0.000001" className="input" value={form.longitude} onChange={(event) => setForm({ ...form, longitude: event.target.value })} />
          </Field>
          <Field label="Altitud (m)">
            <input type="number" step="0.1" className="input" value={form.altitude} onChange={(event) => setForm({ ...form, altitude: event.target.value })} />
          </Field>
          <Field label="CRS">
            <input className="input" value={form.crs} onChange={(event) => setForm({ ...form, crs: event.target.value })} />
          </Field>
          <Field label="Resolución espacial (m)">
            <input type="number" step="0.1" className="input" value={form.spatial_resolution} onChange={(event) => setForm({ ...form, spatial_resolution: event.target.value })} />
          </Field>
          <Field label="Fecha de adquisición satelital">
            <input type="date" className="input" value={form.satellite_date} onChange={(event) => setForm({ ...form, satellite_date: event.target.value })} />
          </Field>
          <Field label="Plataforma o sensor">
            <input className="input" value={form.platform} onChange={(event) => setForm({ ...form, platform: event.target.value })} />
          </Field>
          <Field label="Territorio">
            <input className="input" value={form.territory} onChange={(event) => setForm({ ...form, territory: event.target.value })} />
          </Field>
          <div className="sm:col-span-2">
            <Field label="Observaciones">
              <textarea className="input min-h-16" value={form.observations} onChange={(event) => setForm({ ...form, observations: event.target.value })} />
            </Field>
          </div>
        </form>
      </Modal>

      {/* Historial */}
      <Modal open={Boolean(history)} onClose={() => setHistory(null)} title={`Historial de modificaciones · ${history?.uid || ''}`} size="lg">
        {history?.loading ? (
          <div className="flex items-center gap-2 py-8 text-sm text-slate-500"><Spinner /> Cargando…</div>
        ) : history?.items?.length ? (
          <table className="min-w-full text-[11px]">
            <thead className="bg-slate-50">
              <tr>
                <th className="th">Fecha</th>
                <th className="th">Campo</th>
                <th className="th">Anterior</th>
                <th className="th">Nuevo</th>
                <th className="th">Motivo</th>
              </tr>
            </thead>
            <tbody>
              {history.items.map((item, index) => (
                <tr key={index} className="border-t border-slate-100">
                  <td className="td whitespace-nowrap">{String(item.changed_at || '').slice(0, 19).replace('T', ' ')}</td>
                  <td className="td font-mono">{item.field}</td>
                  <td className="td text-slate-500">{item.old_value ?? '—'}</td>
                  <td className="td font-medium text-slate-800">{item.new_value ?? '—'}</td>
                  <td className="td text-slate-600">{item.reason || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <EmptyState message="Sin modificaciones registradas" hint="Los cambios de metadatos se registran aquí con su valor anterior y nuevo." />
        )}
      </Modal>

      {/* Edición masiva */}
      <Modal
        open={Boolean(bulk)}
        onClose={() => setBulk(null)}
        title={bulk?.mode === 'status' ? 'Cambiar estado de validación' : `Edición masiva de ${selected.length} registros`}
        size="md"
        footer={
          <>
            <button className="btn-ghost" onClick={() => setBulk(null)}>Cancelar</button>
            <button className="btn-primary" onClick={bulk?.mode === 'status' ? applyBulkStatus : applyBulk} disabled={saving}>
              {saving ? <Spinner /> : null} Aplicar
            </button>
          </>
        }
      >
        {bulk?.mode === 'status' ? (
          <div className="space-y-3">
            <Callout tone="info">El cambio queda en el historial de cada registro con el motivo indicado.</Callout>
            <Field label="Nuevo estado">
              <select className="input" value={bulkStatus} onChange={(event) => setBulkStatus(event.target.value)}>
                {catalogs.statuses.map((status) => (
                  <option key={status.value} value={status.value}>{status.label}</option>
                ))}
              </select>
            </Field>
          </div>
        ) : (
          <div className="space-y-3">
            <Callout tone="info">Solo se aplican los campos que rellene; el resto conserva su valor actual.</Callout>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Categoría">
                <select className="input" value={bulkFields.category_id || ''} onChange={(event) => setBulkFields({ ...bulkFields, category_id: event.target.value })}>
                  <option value="">No cambiar</option>
                  {groupedCategories.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                </select>
              </Field>
              <Field label="Grupo">
                <select className="input" value={bulkFields.group_id || ''} onChange={(event) => setBulkFields({ ...bulkFields, group_id: event.target.value })}>
                  <option value="">No cambiar</option>
                  {groupedGroups.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                </select>
              </Field>
              <Field label="Fecha de captura">
                <input type="date" className="input" value={bulkFields.capture_date || ''} onChange={(event) => setBulkFields({ ...bulkFields, capture_date: event.target.value })} />
              </Field>
              <Field label="Fuente">
                <input className="input" value={bulkFields.source || ''} onChange={(event) => setBulkFields({ ...bulkFields, source: event.target.value })} />
              </Field>
              <Field label="Etiqueta">
                <input className="input" value={bulkFields.label || ''} onChange={(event) => setBulkFields({ ...bulkFields, label: event.target.value })} />
              </Field>
              <Field label="Territorio">
                <input className="input" value={bulkFields.territory || ''} onChange={(event) => setBulkFields({ ...bulkFields, territory: event.target.value })} />
              </Field>
            </div>
          </div>
        )}
      </Modal>
    </div>
  )
}
