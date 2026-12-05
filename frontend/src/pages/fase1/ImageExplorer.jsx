import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  AlertTriangle,
  Copy,
  Download,
  Images,
  LayoutGrid,
  MapPin,
  Maximize2,
  Search,
  Table2,
  X,
} from 'lucide-react'
import { api, downloadBlob } from '../../lib/api'
import {
  Badge,
  Callout,
  Card,
  DataTable,
  EmptyState,
  Modal,
  PageHeader,
  Pagination,
  SearchInput,
  Select,
  Spinner,
  Stat,
  Tabs,
  useToast,
} from '../../components/ui'
import {
  DatasetSelect,
  ImageStatusBadge,
  SourceTypeBadge,
  formatDate,
  formatNumber,
} from './shared'

const PAGE_SIZE = 12

export default function ImageExplorer() {
  const toast = useToast()
  const [datasets, setDatasets] = useState([])
  const [datasetId, setDatasetId] = useState(null)
  const [catalogs, setCatalogs] = useState({ categories: [], groups: [], statuses: [], formats: [] })
  const [kpis, setKpis] = useState(null)
  const [rows, setRows] = useState([])
  const [total, setTotal] = useState(0)
  const [pages, setPages] = useState(1)
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [view, setView] = useState('galeria')
  const [query, setQuery] = useState('')
  const [filters, setFilters] = useState({ category_id: '', group_id: '', validation_status: '', file_format: '' })
  const [onlyCoordinates, setOnlyCoordinates] = useState(false)
  const [onlyDuplicates, setOnlyDuplicates] = useState(false)
  const [selected, setSelected] = useState([])
  const [detail, setDetail] = useState(null)
  const [compare, setCompare] = useState(null)
  const [zoomed, setZoomed] = useState(null)

  useEffect(() => {
    api
      .get('/images/catalogs')
      .then((data) => {
        setDatasets(data.datasets || [])
        setCatalogs({
          categories: data.categories || [],
          groups: data.groups || [],
          statuses: data.statuses || [],
          formats: data.formats || [],
        })
        if (data.datasets?.length) setDatasetId((current) => current ?? data.datasets[0].id)
      })
      .catch(() => setError('No se pudo cargar el catálogo de datasets'))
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
      file_format: filters.file_format || undefined,
      has_coordinates: onlyCoordinates ? true : undefined,
      duplicates_only: onlyDuplicates ? true : undefined,
    }),
    [datasetId, page, query, filters, onlyCoordinates, onlyDuplicates],
  )

  const load = useCallback(async () => {
    if (!datasetId) return
    setLoading(true)
    setError('')
    try {
      const [list, indicators] = await Promise.all([
        api.get('/images', params),
        api.get('/images/kpis', { dataset_id: datasetId }),
      ])
      setRows(list.items)
      setTotal(list.total)
      setPages(list.pages)
      setKpis(indicators)
    } catch (err) {
      setError(err.detail || 'No se pudieron cargar las imágenes')
    } finally {
      setLoading(false)
    }
  }, [params, datasetId])

  useEffect(() => {
    const timer = setTimeout(load, query ? 300 : 0)
    return () => clearTimeout(timer)
  }, [load, query])

  const openDetail = async (image) => {
    setDetail({ loading: true, image })
    try {
      const full = await api.get(`/images/${image.id}`)
      setDetail({ loading: false, image: full })
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar el detalle')
      setDetail(null)
    }
  }

  const toggleSelected = (id) => {
    setSelected((current) => {
      if (current.includes(id)) return current.filter((item) => item !== id)
      if (current.length >= 4) {
        toast.info('Puede comparar hasta 4 imágenes a la vez')
        return current
      }
      return [...current, id]
    })
  }

  const runCompare = async () => {
    try {
      const data = await api.get('/images/compare', { ids: selected.join(',') })
      setCompare(data)
    } catch (err) {
      toast.error(err.detail || 'No se pudo comparar')
    }
  }

  const exportRows = async (format) => {
    try {
      const blob = await api.blob(
        `/images/export?format=${format}${datasetId ? `&dataset_id=${datasetId}` : ''}`,
      )
      await downloadBlob(blob, `metadatos-${format === 'xlsx' ? 'xlsx' : 'csv'}`)
      toast.success('Metadatos exportados')
    } catch (err) {
      toast.error(err.detail || 'No se pudo exportar')
    }
  }

  const columns = [
    { key: 'uid', header: 'ID', render: (row) => <span className="font-mono text-xs">{row.uid}</span> },
    {
      key: 'thumb',
      header: 'Imagen',
      render: (row) => (
        <img
          src={row.thumbnail_path}
          alt={row.filename}
          className="h-10 w-14 rounded object-cover ring-1 ring-slate-200"
          loading="lazy"
        />
      ),
    },
    { key: 'filename', header: 'Archivo', render: (row) => <span className="text-xs">{row.filename}</span> },
    { key: 'category', header: 'Categoría', render: (row) => row.metadata.category },
    { key: 'group', header: 'Grupo', render: (row) => row.metadata.group },
    { key: 'source', header: 'Fuente', render: (row) => <span className="text-xs">{row.metadata.source || '—'}</span> },
    { key: 'capture_date', header: 'Fecha', render: (row) => formatDate(row.metadata.capture_date) },
    {
      key: 'coords',
      header: 'Coordenadas',
      render: (row) =>
        row.metadata.latitude != null ? (
          <span className="font-mono text-[11px]">
            {row.metadata.latitude.toFixed(4)}, {row.metadata.longitude.toFixed(4)}
          </span>
        ) : (
          '—'
        ),
    },
    { key: 'status', header: 'Estado', render: (row) => <ImageStatusBadge status={row.validation_status} /> },
  ]

  return (
    <div>
      <PageHeader
        icon={Images}
        title="Exploración del dataset de imágenes"
        subtitle="Módulo 03 · Galería, vista tabular, filtros dinámicos, comparación y descarga de metadatos."
        actions={
          <>
            <button className="btn-ghost" onClick={() => exportRows('csv')}>
              <Download className="h-4 w-4" /> CSV
            </button>
            <button className="btn-ghost" onClick={() => exportRows('xlsx')}>
              <Download className="h-4 w-4" /> Excel
            </button>
          </>
        }
      />

      {error ? (
        <Callout tone="danger" title="No se pudo cargar la información">
          {error}
        </Callout>
      ) : null}

      <Card className="mb-4">
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          <div>
            <span className="label">Dataset</span>
            <DatasetSelect datasets={datasets} value={datasetId} onChange={(value) => { setDatasetId(value); setPage(1) }} />
          </div>
          <div>
            <span className="label">Categoría</span>
            <Select
              value={filters.category_id}
              onChange={(value) => { setFilters((f) => ({ ...f, category_id: value })); setPage(1) }}
              options={catalogs.categories.map((item) => ({ value: item.id, label: item.name }))}
              placeholder="Todas"
            />
          </div>
          <div>
            <span className="label">Grupo</span>
            <Select
              value={filters.group_id}
              onChange={(value) => { setFilters((f) => ({ ...f, group_id: value })); setPage(1) }}
              options={catalogs.groups.map((item) => ({ value: item.id, label: item.name }))}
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
          <div className="md:col-span-2">
            <span className="label">Búsqueda</span>
            <SearchInput value={query} onChange={(value) => { setQuery(value); setPage(1) }} placeholder="ID, archivo, etiqueta o descripción…" />
          </div>
          <div>
            <span className="label">Formato</span>
            <Select
              value={filters.file_format}
              onChange={(value) => { setFilters((f) => ({ ...f, file_format: value })); setPage(1) }}
              options={catalogs.formats.map((item) => ({ value: item, label: item }))}
              placeholder="Todos"
            />
          </div>
          <div className="flex flex-wrap items-center gap-3 pt-5 text-xs text-slate-700">
            <label className="inline-flex items-center gap-1.5">
              <input type="checkbox" checked={onlyCoordinates} onChange={(event) => { setOnlyCoordinates(event.target.checked); setPage(1) }} />
              Solo con coordenadas
            </label>
            <label className="inline-flex items-center gap-1.5">
              <input type="checkbox" checked={onlyDuplicates} onChange={(event) => { setOnlyDuplicates(event.target.checked); setPage(1) }} />
              Solo duplicadas
            </label>
          </div>
        </div>
      </Card>

      {kpis ? (
        <div className="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <Stat label="Total de imágenes" value={formatNumber(kpis.total_images)} icon={Images} />
          <Stat label="Datasets" value={formatNumber(kpis.total_datasets)} hint={`${kpis.total_categories} categorías en uso`} />
          <Stat label="Metadatos completos" value={formatNumber(kpis.complete_metadata)} hint={`${formatNumber(kpis.incomplete_metadata)} incompletos`} tone="sky" />
          <Stat label="Pendientes de validación" value={formatNumber(kpis.pending)} hint={`${kpis.valid_pct}% válidos`} tone="amber" />
          <Stat label="Duplicadas" value={formatNumber(kpis.duplicates)} icon={Copy} tone="violet" />
          <Stat label="Válidas" value={formatNumber(kpis.by_status?.valido || 0)} tone="brand" />
          <Stat label="Observadas" value={formatNumber(kpis.by_status?.observado || 0)} tone="amber" />
          <Stat label="Inválidas" value={formatNumber(kpis.by_status?.invalido || 0)} tone="red" />
        </div>
      ) : null}

      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <Tabs
          tabs={[
            { value: 'galeria', label: 'Galería' },
            { value: 'tabla', label: 'Vista tabular' },
          ]}
          active={view}
          onChange={setView}
        />
        <div className="flex items-center gap-2">
          <Badge tone="slate">{formatNumber(total)} registros</Badge>
          <button className="btn-primary" disabled={selected.length < 2} onClick={runCompare}>
            <LayoutGrid className="h-4 w-4" /> Comparar ({selected.length})
          </button>
        </div>
      </div>

      {loading ? (
        <div className="flex items-center justify-center gap-2 py-16 text-sm text-slate-500">
          <Spinner /> Cargando imágenes…
        </div>
      ) : !rows.length ? (
        <EmptyState message="No hay imágenes con los filtros aplicados" hint="Cambie los filtros o importe un dataset." />
      ) : view === 'galeria' ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {rows.map((row) => (
            <Card key={row.id} className="overflow-hidden p-0">
              <div className="relative">
                <img src={row.thumbnail_path} alt={row.filename} className="h-40 w-full bg-slate-100 object-cover" loading="lazy" />
                <button
                  onClick={() => toggleSelected(row.id)}
                  className={`absolute left-2 top-2 grid h-6 w-6 place-items-center rounded-md border text-[11px] font-bold ${
                    selected.includes(row.id) ? 'border-brand-700 bg-brand-700 text-white' : 'border-white/80 bg-white/90 text-slate-600'
                  }`}
                  title="Seleccionar para comparar"
                >
                  {selected.includes(row.id) ? selected.indexOf(row.id) + 1 : '+'}
                </button>
                <button
                  onClick={() => setZoomed(row)}
                  className="absolute right-2 top-2 rounded-md bg-white/90 p-1 text-slate-700"
                  title="Ampliar"
                >
                  <Maximize2 className="h-3.5 w-3.5" />
                </button>
                {row.is_duplicate ? (
                  <span className="absolute bottom-2 left-2 rounded bg-amber-500/90 px-1.5 py-0.5 text-[10px] font-bold text-white">
                    DUPLICADA
                  </span>
                ) : null}
              </div>
              <div className="space-y-1 p-3">
                <div className="flex items-center justify-between gap-2">
                  <p className="font-mono text-[11px] text-slate-500">{row.uid}</p>
                  <ImageStatusBadge status={row.validation_status} />
                </div>
                <p className="truncate text-sm font-semibold text-brand-900" title={row.filename}>
                  {row.metadata.label || row.filename}
                </p>
                <p className="truncate text-[11px] text-slate-500">
                  {row.metadata.category} · {row.metadata.group}
                </p>
                <div className="flex items-center justify-between pt-1">
                  <span className="text-[10px] text-slate-400">
                    {row.format} · {row.width}×{row.height}
                  </span>
                  <button className="text-[11px] font-semibold text-brand-700 hover:underline" onClick={() => openDetail(row)}>
                    Ver detalle
                  </button>
                </div>
              </div>
            </Card>
          ))}
        </div>
      ) : (
        <Card className="p-0">
          <DataTable
            columns={[
              ...columns,
              {
                key: 'actions',
                header: 'Acciones',
                render: (row) => (
                  <button className="text-xs font-semibold text-brand-700 hover:underline" onClick={() => openDetail(row)}>
                    Ver
                  </button>
                ),
              },
            ]}
            rows={view === 'tabla' ? rows : []}
            keyField="id"
          />
        </Card>
      )}

      <Pagination page={page} pages={pages} total={total} pageSize={PAGE_SIZE} onChange={setPage} />

      {/* Detalle ampliado */}
      <Modal
        open={Boolean(detail)}
        onClose={() => setDetail(null)}
        title={detail?.image?.uid ? `${detail.image.uid} · ${detail.image.filename}` : 'Detalle de la imagen'}
        size="lg"
        footer={
          <div className="flex w-full items-center justify-between">
            <span className="text-[11px] text-slate-500">SHA-256: {detail?.image?.sha256?.slice(0, 24)}…</span>
            <button className="btn-ghost" onClick={() => setDetail(null)}>Cerrar</button>
          </div>
        }
      >
        {detail?.loading ? (
          <div className="flex items-center gap-2 py-8 text-sm text-slate-500"><Spinner /> Cargando detalle…</div>
        ) : detail?.image ? (
          <div className="grid gap-4 md:grid-cols-2">
            <img src={detail.image.stored_path} alt={detail.image.filename} className="w-full rounded-xl ring-1 ring-slate-200" />
            <div className="space-y-2 text-sm">
              <Field label="Dataset" value={detail.image.dataset_code} />
              <Field label="Categoría / subcategoría" value={`${detail.image.metadata.category}${detail.image.metadata.subcategory ? ` · ${detail.image.metadata.subcategory}` : ''}`} />
              <Field label="Grupo" value={detail.image.metadata.group} />
              <Field label="Etiqueta" value={detail.image.metadata.label || '—'} />
              <Field label="Descripción" value={detail.image.metadata.description || '—'} />
              <Field label="Fecha de captura" value={formatDate(detail.image.metadata.capture_date)} />
              <Field label="Fuente" value={detail.image.metadata.source || '—'} />
              <Field label="Territorio" value={detail.image.metadata.territory || '—'} />
              <Field
                label="Coordenadas"
                value={
                  detail.image.metadata.latitude != null
                    ? `${detail.image.metadata.latitude}, ${detail.image.metadata.longitude} (${detail.image.metadata.crs || 'WGS84'})`
                    : 'Sin coordenadas'
                }
              />
              <Field label="Plataforma / sensor" value={detail.image.metadata.platform || '—'} />
              <Field label="Completitud de metadatos" value={`${detail.image.metadata.completeness}%`} />
              <Field label="Estado de validación" value={detail.image.validation_label} />
              <Field label="Formato y tamaño" value={`${detail.image.format} · ${detail.image.width}×${detail.image.height} · ${formatNumber(detail.image.size_kb, 1)} KB`} />
            </div>
          </div>
        ) : null}
      </Modal>

      {/* Comparación */}
      <Modal open={Boolean(compare)} onClose={() => setCompare(null)} title="Comparación visual de imágenes" size="xl">
        {compare ? (
          <>
            <Callout tone="info">{compare.criteria}</Callout>
            <div className={`mt-3 grid gap-3 ${compare.images.length >= 3 ? 'md:grid-cols-4' : 'md:grid-cols-2'}`}>
              {compare.images.map((image) => (
                <div key={image.id} className="rounded-xl border border-slate-200 p-2">
                  <img src={image.stored_path} alt={image.filename} className="mb-2 h-40 w-full rounded-lg object-cover" />
                  <p className="font-mono text-[11px] text-slate-500">{image.uid}</p>
                  <p className="truncate text-xs font-semibold text-brand-900">{image.filename}</p>
                  <dl className="mt-1 space-y-0.5 text-[11px] text-slate-600">
                    <Row label="Categoría" value={image.metadata.category} />
                    <Row label="Grupo" value={image.metadata.group} />
                    <Row label="Fecha" value={formatDate(image.metadata.capture_date)} />
                    <Row label="Dimensiones" value={`${image.width}×${image.height}`} />
                    <Row label="Peso" value={`${formatNumber(image.size_kb, 1)} KB`} />
                    <Row label="Estado" value={image.validation_label} />
                  </dl>
                </div>
              ))}
            </div>
          </>
        ) : null}
      </Modal>

      {/* Vista ampliada */}
      <Modal open={Boolean(zoomed)} onClose={() => setZoomed(null)} title={zoomed?.metadata?.label || zoomed?.filename || 'Imagen'} size="lg">
        {zoomed ? (
          <>
            <img src={zoomed.stored_path} alt={zoomed.filename} className="mx-auto max-h-[60vh] rounded-xl ring-1 ring-slate-200" />
            <div className="mt-3 grid grid-cols-2 gap-2 text-xs text-slate-600 sm:grid-cols-4">
              <Row label="ID" value={zoomed.uid} />
              <Row label="Formato" value={zoomed.format} />
              <Row label="Dimensiones" value={`${zoomed.width}×${zoomed.height}`} />
              <Row label="Peso" value={`${formatNumber(zoomed.size_kb, 1)} KB`} />
            </div>
          </>
        ) : null}
      </Modal>
    </div>
  )
}

function Field({ label, value }) {
  return (
    <div className="flex items-start justify-between gap-3 border-b border-slate-100 pb-1">
      <span className="text-[11px] uppercase tracking-wide text-slate-500">{label}</span>
      <span className="max-w-[60%] text-right text-xs font-medium text-slate-800">{value}</span>
    </div>
  )
}

function Row({ label, value }) {
  return (
    <div className="flex justify-between gap-2">
      <dt className="text-slate-500">{label}</dt>
      <dd className="text-right font-medium text-slate-700">{value}</dd>
    </div>
  )
}
