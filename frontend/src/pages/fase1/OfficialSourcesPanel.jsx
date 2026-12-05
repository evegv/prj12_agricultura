import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  ExternalLink,
  Info,
  Link2,
  Loader2,
  MapPinned,
  RefreshCw,
  Satellite,
  Search,
  ShieldCheck,
  Sprout,
  Trees,
  XCircle,
} from 'lucide-react'
import { api } from '../../lib/api'
import {
  Badge,
  Callout,
  Card,
  EmptyState,
  Field,
  Modal,
  Pagination,
  SectionTitle,
  Spinner,
  useToast,
} from '../../components/ui'
import { OriginBadge, formatBytes, formatDate, formatNumber } from './shared'

const PAGE_SIZE = 20

const SOURCE_META = {
  geobosques: { icon: Trees, tone: 'green' },
  'sentinel-2': { icon: Satellite, tone: 'blue' },
  midagri: { icon: Sprout, tone: 'amber' },
}

const STATUS_META = {
  conectado: { label: 'Conectado', tone: 'green', icon: CheckCircle2 },
  sin_verificar: { label: 'Sin verificar', tone: 'slate', icon: Info },
  requiere_configuracion: { label: 'Requiere configuración', tone: 'amber', icon: AlertTriangle },
  error: { label: 'Error de conexión', tone: 'red', icon: XCircle },
}

const DEFAULT_FILTERS = {
  geobosques: {
    q: '',
    tipo: '',
    year_from: '',
    year_to: '',
    departamento: '',
    provincia: '',
    distrito: '',
    lat: '',
    lon: '',
    area_ha: '2500',
  },
  'sentinel-2': {
    aoi_mode: 'coords',
    lat: '',
    lon: '',
    radio_km: '10',
    bbox: '',
    polygon: '',
    date_from: '',
    date_to: '',
    cloud_max: '30',
    resolucion: '10',
    producto: 'sentinel-2-l2a',
  },
  midagri: {
    q: '',
    cultivo: '',
    departamento: '',
    anio: '',
    year_from: '',
    year_to: '',
    formato: '',
  },
}

const EMPTY_QUERY = {
  items: [],
  total: 0,
  page: 1,
  pages: 0,
  warnings: [],
  filters: {},
  mode: 'catalog',
}

function errorMessage(err) {
  const detail = err?.detail
  if (typeof detail === 'string') return detail
  if (detail?.message) {
    const missing = detail.missing_config?.length ? ` · Configure: ${detail.missing_config.join(', ')}` : ''
    return `${detail.message}${missing}`
  }
  if (Array.isArray(detail)) return detail.map((item) => item.msg || JSON.stringify(item)).join(' · ')
  return err?.message || 'No fue posible consultar la fuente oficial'
}

function numberField(value, label) {
  const parsed = Number(value)
  if (!Number.isFinite(parsed)) throw new Error(`${label} debe ser numérico`)
  return parsed
}

/**
 * Construye los filtros reales que acepta cada adaptador. Los campos vacíos no
 * se envían para no restringir la consulta al servicio oficial.
 */
function buildFilters(code, raw) {
  const out = {}
  const put = (key, value) => {
    if (value !== '' && value !== null && value !== undefined) out[key] = value
  }
  if (code === 'geobosques') {
    put('q', raw.q?.trim())
    put('tipo', raw.tipo)
    put('year_from', raw.year_from)
    put('year_to', raw.year_to)
    put('departamento', raw.departamento?.trim())
    put('provincia', raw.provincia?.trim())
    put('distrito', raw.distrito?.trim())
    put('area_ha', raw.area_ha)
    const hasLat = raw.lat !== '' && raw.lat !== null && raw.lat !== undefined
    const hasLon = raw.lon !== '' && raw.lon !== null && raw.lon !== undefined
    if (hasLat !== hasLon) throw new Error('Indique latitud y longitud juntas para consultar el píxel')
    if (hasLat && hasLon) {
      const lat = numberField(raw.lat, 'La latitud')
      const lon = numberField(raw.lon, 'La longitud')
      if (lat < -90 || lat > 90) throw new Error('La latitud debe estar entre -90 y 90')
      if (lon < -180 || lon > 180) throw new Error('La longitud debe estar entre -180 y 180')
      out.lat = lat
      out.lon = lon
    }
    if (raw.year_from && raw.year_to && Number(raw.year_from) > Number(raw.year_to)) {
      throw new Error('El año inicial no puede ser mayor que el año final')
    }
  }
  if (code === 'sentinel-2') {
    if (raw.aoi_mode === 'coords') {
      const hasLat = raw.lat !== '' && raw.lat !== null && raw.lat !== undefined
      const hasLon = raw.lon !== '' && raw.lon !== null && raw.lon !== undefined
      if (hasLat !== hasLon) throw new Error('Indique latitud y longitud juntas')
      if (hasLat && hasLon) {
        out.lat = numberField(raw.lat, 'La latitud')
        out.lon = numberField(raw.lon, 'La longitud')
        out.radio_km = numberField(raw.radio_km || 10, 'El radio')
      }
    }
    if (raw.aoi_mode === 'bbox' && raw.bbox?.trim()) {
      const values = raw.bbox.split(',').map((value) => value.trim())
      if (values.length !== 4) throw new Error('El bbox debe tener cuatro valores: minx,miny,maxx,maxy')
      const [minx, miny, maxx, maxy] = values.map((value) => numberField(value, 'El bbox'))
      if (minx >= maxx || miny >= maxy) throw new Error('El bbox no tiene un orden válido')
      out.bbox = [minx, miny, maxx, maxy]
    }
    if (raw.aoi_mode === 'polygon' && raw.polygon?.trim()) {
      let geometry
      try {
        geometry = JSON.parse(raw.polygon)
      } catch {
        throw new Error('El polígono debe ser JSON válido (GeoJSON Polygon)')
      }
      out.polygon = geometry?.type === 'Feature' ? geometry.geometry : geometry
      if (!out.polygon?.coordinates) throw new Error('El GeoJSON debe incluir coordinates')
    }
    put('date_from', raw.date_from)
    put('date_to', raw.date_to)
    if (raw.date_from && raw.date_to && raw.date_from > raw.date_to) {
      throw new Error('La fecha inicial no puede ser posterior a la final')
    }
    put('cloud_max', raw.cloud_max)
    put('resolucion', raw.resolucion)
    put('producto', raw.producto)
  }
  if (code === 'midagri') {
    put('q', raw.q?.trim())
    put('cultivo', raw.cultivo?.trim())
    put('departamento', raw.departamento?.trim())
    put('anio', raw.anio)
    put('year_from', raw.year_from)
    put('year_to', raw.year_to)
    put('formato', raw.formato)
  }
  return out
}

function buildImportOptions(code, raw, item) {
  const options = {}
  if (code === 'geobosques') {
    if (raw.lat !== '' && raw.lon !== '') {
      options.lat = Number(raw.lat)
      options.lon = Number(raw.lon)
    }
    if (raw.area_ha) options.area_ha = Number(raw.area_ha)
    if (item?.ficha_tecnica?.muestra_espacial) {
      options.lat = item.ficha_tecnica.muestra_espacial.lat
      options.lon = item.ficha_tecnica.muestra_espacial.lon
    }
  }
  if (code === 'sentinel-2') {
    const acquired = item?.ficha_tecnica?.fecha_adquisicion
    if (acquired) {
      options.date_from = String(acquired).slice(0, 10)
      options.date_to = String(acquired).slice(0, 10)
    }
  }
  return options
}

export default function OfficialSourcesPanel({ onImported }) {
  const toast = useToast()
  const [sources, setSources] = useState([])
  const [loadingSources, setLoadingSources] = useState(true)
  const [activeCode, setActiveCode] = useState(null)
  const [connecting, setConnecting] = useState(null)
  const [querying, setQuerying] = useState(null)
  const [queries, setQueries] = useState({})
  const [filters, setFilters] = useState(DEFAULT_FILTERS)
  const [selected, setSelected] = useState({})
  const [detail, setDetail] = useState(null)
  const [detailResource, setDetailResource] = useState('')
  const [progress, setProgress] = useState(null)
  const [importResults, setImportResults] = useState([])
  const [imported, setImported] = useState([])
  const [importedSummary, setImportedSummary] = useState(null)
  const [loadingImported, setLoadingImported] = useState(false)
  const [preview, setPreview] = useState(null)
  const loadedCodes = useRef(new Set())
  const initialized = useRef(false)

  const activeSource = useMemo(
    () => sources.find((source) => source.code === activeCode) || null,
    [sources, activeCode],
  )
  const activeQuery = activeCode ? queries[activeCode] || EMPTY_QUERY : EMPTY_QUERY
  const activeFilters = activeCode ? filters[activeCode] || DEFAULT_FILTERS[activeCode] : {}
  const activeSelected = activeCode ? selected[activeCode] || [] : []
  const busy = querying === activeCode

  const refreshImported = useCallback(async () => {
    setLoadingImported(true)
    try {
      const [list, summary] = await Promise.all([
        api.get('/datasets/imported', { page_size: 8 }),
        api.get('/datasets/imported/summary'),
      ])
      setImported(list.items || [])
      setImportedSummary(summary)
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setLoadingImported(false)
    }
  }, [toast])

  const markConnected = useCallback((code, detail) => {
    setSources((current) =>
      current.map((source) =>
        source.code === code
          ? {
              ...source,
              connected: true,
              status: 'conectado',
              status_label: 'Conectado',
              status_detail: detail || 'Consulta real al servicio oficial completada.',
              last_checked_at: new Date().toISOString(),
            }
          : source,
      ),
    )
  }, [])

  const loadCatalog = useCallback(
    async (code, page = 1) => {
      setQuerying(code)
      try {
        const data = await api.get(`/data-sources/${code}/catalog`, { page, page_size: PAGE_SIZE })
        setQueries((current) => ({
          ...current,
          [code]: { ...data, warnings: data.warnings || [], filters: {}, mode: 'catalog' },
        }))
        loadedCodes.current.add(code)
        markConnected(code, 'Catálogo institucional consultado correctamente.')
      } catch (err) {
        toast.error(errorMessage(err))
      } finally {
        setQuerying(null)
      }
    },
    [markConnected, toast],
  )

  const refreshSources = useCallback(async () => {
    try {
      const data = await api.get('/data-sources')
      setSources(data.items || [])
      return data.items || []
    } catch (err) {
      toast.error(errorMessage(err))
      return []
    }
  }, [toast])

  useEffect(() => {
    let active = true
    setLoadingSources(true)
    api
      .get('/data-sources')
      .then((data) => {
        if (!active) return
        const items = data.items || []
        setSources(items)
        if (items.length) {
          setActiveCode(items[0].code)
          if (!initialized.current) {
            initialized.current = true
            loadCatalog(items[0].code)
          }
        }
      })
      .catch((err) => active && toast.error(errorMessage(err)))
      .finally(() => active && setLoadingSources(false))
    refreshImported()
    return () => {
      active = false
    }
  }, [loadCatalog, refreshImported, toast])

  const selectSource = (code) => {
    setActiveCode(code)
    setImportResults([])
    setProgress(null)
    if (!loadedCodes.current.has(code)) loadCatalog(code)
  }

  const connectSource = async (code) => {
    setConnecting(code)
    try {
      const data = await api.get(`/data-sources/${code}/status`, { refresh: true })
      setSources((current) =>
        current.map((source) =>
          source.code === code
            ? {
                ...source,
                connected: Boolean(data.connected),
                status: data.status,
                status_label: data.status_label,
                status_detail: data.detail,
                last_checked_at: data.checked_at,
                last_latency_ms: data.latency_ms,
                requires_credentials: data.requires_credentials,
              }
            : source,
        ),
      )
      if (data.connected) {
        toast.success(`${data.name}: conexión verificada con el servicio oficial`)
        if (!loadedCodes.current.has(code)) loadCatalog(code)
      } else if (data.status === 'requiere_configuracion') {
        toast.info(
          `${data.name} requiere configuración${data.missing_config?.length ? `: ${data.missing_config.join(', ')}` : ''}`,
        )
      } else {
        toast.error(data.detail || 'No fue posible verificar la conexión')
      }
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setConnecting(null)
    }
  }

  const runQuery = async (code, page = 1, appliedFilters = null) => {
    let applied = appliedFilters
    if (!applied) {
      try {
        applied = buildFilters(code, filters[code])
      } catch (err) {
        toast.error(err.message)
        return
      }
    }
    setQuerying(code)
    setImportResults([])
    try {
      const data = await api.post(`/data-sources/${code}/search`, {
        filters: applied,
        page,
        page_size: PAGE_SIZE,
      })
      setQueries((current) => ({
        ...current,
        [code]: { ...data, warnings: data.warnings || [], filters: applied, mode: 'search' },
      }))
      loadedCodes.current.add(code)
      markConnected(code, 'Consulta real al servicio oficial completada.')
      if (data.warnings?.length) toast.info(data.warnings[0])
      if (!data.total) toast.info('La fuente oficial no devolvió coincidencias para esos filtros.')
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setQuerying(null)
    }
  }

  const changePage = (page) => {
    if (!activeCode) return
    if (activeQuery.mode === 'catalog') loadCatalog(activeCode, page)
    else runQuery(activeCode, page, activeQuery.filters || {})
  }

  const updateFilter = (code, key, value) => {
    setFilters((current) => ({ ...current, [code]: { ...current[code], [key]: value } }))
  }

  const resetFilters = (code) => {
    setFilters((current) => ({ ...current, [code]: { ...DEFAULT_FILTERS[code] } }))
  }

  const toggleSelected = (code, externalId) => {
    setSelected((current) => {
      const list = current[code] || []
      const next = list.includes(externalId)
        ? list.filter((item) => item !== externalId)
        : [...list, externalId]
      return { ...current, [code]: next }
    })
  }

  const toggleAll = (code) => {
    const ids = activeQuery.items.map((item) => item.external_id)
    setSelected((current) => {
      const list = current[code] || []
      const allSelected = ids.length > 0 && ids.every((id) => list.includes(id))
      return { ...current, [code]: allSelected ? list.filter((id) => !ids.includes(id)) : [...new Set([...list, ...ids])] }
    })
  }

  const importItems = async (code, items, optionsById = {}) => {
    if (!items.length) {
      toast.info('Seleccione al menos un elemento del catálogo para importar')
      return
    }
    const collected = []
    setImportResults([])
    setProgress({ code, current: 0, total: items.length, name: '', percent: 0, done: false })
    for (let index = 0; index < items.length; index += 1) {
      const item = items[index]
      setProgress({
        code,
        current: index,
        total: items.length,
        name: item.nombre || item.external_id,
        percent: Math.round((100 * index) / items.length),
        done: false,
      })
      try {
        const response = await api.post(`/data-sources/${code}/import`, {
          items: [{ external_id: item.external_id }],
          options: optionsById[item.external_id] || {},
        })
        const results = response.items || []
        collected.push(...results)
      } catch (err) {
        collected.push({ external_id: item.external_id, status: 'error', detail: errorMessage(err) })
      }
      setImportResults([...collected])
      setProgress({
        code,
        current: index + 1,
        total: items.length,
        name: item.nombre || item.external_id,
        percent: Math.round((100 * (index + 1)) / items.length),
        done: false,
      })
    }
    setProgress((current) => (current ? { ...current, done: true } : current))
    const importedCount = collected.filter((item) => item.status === 'importado').length
    const duplicated = collected.filter((item) => item.status === 'duplicado').length
    const failed = collected.filter((item) => item.status === 'error').length
    if (importedCount) toast.success(`${importedCount} dataset(s) importados desde la fuente oficial`)
    if (duplicated) toast.info(`${duplicated} elemento(s) ya existían (SHA-256 idéntico)`)
    if (failed) toast.error(`${failed} importación(es) fallaron; revise el detalle y la bitácora`)
    setSelected((current) => ({
      ...current,
      [code]: (current[code] || []).filter(
        (id) => !collected.some((item) => item.external_id === id && item.status === 'importado'),
      ),
    }))
    await Promise.all([refreshImported(), refreshSources()])
    onImported?.(collected)
  }

  const importSelected = () => {
    if (!activeCode || !activeSource) return
    const options = {}
    activeQuery.items.forEach((item) => {
      if (activeSelected.includes(item.external_id)) {
        options[item.external_id] = buildImportOptions(activeCode, activeFilters, item)
      }
    })
    const items = activeQuery.items.filter((item) => activeSelected.includes(item.external_id))
    importItems(activeCode, items, options)
  }

  const importDetail = async () => {
    if (!detail?.code || !detail.item) return
    const options = buildImportOptions(detail.code, filters[detail.code], detail.item)
    if (detailResource) options.resource_id = detailResource
    setDetail(null)
    await importItems(detail.code, [detail.item], { [detail.item.external_id]: options })
  }

  const openPreview = async (dataset) => {
    setPreview({ dataset, loading: true, data: null })
    try {
      const data = await api.get(`/datasets/imported/${dataset.id}/preview`, { limit: 25 })
      setPreview({ dataset, loading: false, data })
    } catch (err) {
      setPreview({ dataset, loading: false, data: null, error: errorMessage(err) })
    }
  }

  const allSelected =
    activeQuery.items.length > 0 && activeQuery.items.every((item) => activeSelected.includes(item.external_id))

  return (
    <div className="space-y-4">
      <Card>
        <SectionTitle
          hint="Seleccione una fuente oficial, verifique su conexión real y consulte su catálogo institucional. Ninguna fuente se muestra como conectada sin una validación contra el servicio oficial."
          right={<Badge tone="green" icon={ShieldCheck}>Datos oficiales verificados</Badge>}
        >
          FUENTES DE DATOS OFICIALES
        </SectionTitle>

        {loadingSources ? (
          <div className="flex items-center justify-center gap-2 py-8 text-sm text-slate-500">
            <Spinner /> Consultando fuentes oficiales…
          </div>
        ) : (
          <div className="grid gap-3 md:grid-cols-3">
            {sources.map((source) => {
              const meta = SOURCE_META[source.code] || { icon: Link2, tone: 'slate' }
              const Icon = meta.icon
              const status = STATUS_META[source.status] || STATUS_META.sin_verificar
              const StatusIcon = status.icon
              const isActive = source.code === activeCode
              return (
                <div
                  key={source.code}
                  role="button"
                  tabIndex={0}
                  onClick={() => selectSource(source.code)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' || event.key === ' ') selectSource(source.code)
                  }}
                  className={`flex h-full cursor-pointer flex-col justify-between rounded-2xl border p-4 text-left transition ${
                    isActive
                      ? 'border-brand-500 bg-brand-50/60 shadow-sm ring-1 ring-brand-300'
                      : 'border-slate-200 bg-white hover:border-brand-300 hover:bg-brand-50/30'
                  }`}
                >
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <span className="inline-flex rounded-xl bg-brand-100 p-2 text-brand-700">
                        <Icon className="h-5 w-5" />
                      </span>
                      <Badge tone="green" icon={ShieldCheck}>Oficial</Badge>
                    </div>
                    <p className="mt-2 text-base font-bold text-brand-900">{source.name}</p>
                    <p className="mt-0.5 text-[11px] leading-snug text-slate-500">{source.institution}</p>
                    <p className="mt-2 text-xs font-semibold text-brand-800">{source.category}</p>
                    <p className="text-[11px] text-slate-500">Tipo: {source.source_type === 'oficial' ? 'Fuente oficial' : source.source_type}</p>
                    <div className="mt-2 flex flex-wrap items-center gap-1.5">
                      <Badge tone={status.tone} icon={StatusIcon}>{status.label}</Badge>
                      {source.connected && source.last_latency_ms ? (
                        <span className="text-[10px] text-slate-400">{source.last_latency_ms} ms</span>
                      ) : null}
                    </div>
                    {source.status_detail ? (
                      <p className="mt-2 line-clamp-2 text-[11px] text-slate-500">{source.status_detail}</p>
                    ) : null}
                    <p className="mt-2 text-[10px] text-slate-400">
                      Importados: {formatNumber(source.imported_datasets || 0)} · Registros: {formatNumber(source.imported_records || 0)}
                    </p>
                  </div>
                  <div className="mt-3 flex flex-wrap gap-2">
                    <button
                      className="btn-ghost"
                      onClick={(event) => {
                        event.stopPropagation()
                        connectSource(source.code)
                      }}
                      disabled={connecting === source.code}
                    >
                      {connecting === source.code ? <Spinner /> : <RefreshCw className="h-4 w-4" />}
                      Conectar fuente
                    </button>
                    <button
                      className="btn-primary"
                      onClick={(event) => {
                        event.stopPropagation()
                        selectSource(source.code)
                        if (!loadedCodes.current.has(source.code)) loadCatalog(source.code)
                        else runQuery(source.code, 1)
                      }}
                      disabled={querying === source.code}
                    >
                      {querying === source.code ? <Spinner /> : <Search className="h-4 w-4" />}
                      Consultar
                    </button>
                  </div>
                </div>
              )
            })}
          </div>
        )}

        {activeSource && activeSource.requires_credentials ? (
          <div className="mt-3">
            <Callout tone="warning" title="Esta fuente requiere configuración para procesamiento">
              El catálogo y los metadatos públicos están disponibles. Para descargar bandas o calcular índices
              se deben definir las credenciales en el servidor (variables de entorno), nunca en el navegador.
            </Callout>
          </div>
        ) : null}
      </Card>

      {activeSource ? (
        <Card>
          <SectionTitle
            hint={`${activeSource.name} · ${activeSource.institution}`}
            right={
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone="slate">{activeQuery.total} resultado(s)</Badge>
                <button className="btn-ghost" onClick={() => connectSource(activeSource.code)} disabled={connecting === activeSource.code}>
                  {connecting === activeSource.code ? <Spinner /> : <Link2 className="h-4 w-4" />} Verificar conexión
                </button>
              </div>
            }
          >
            Consulta y filtros
          </SectionTitle>

          <SourceFilters
            code={activeSource.code}
            filters={activeFilters}
            onChange={(key, value) => updateFilter(activeSource.code, key, value)}
            onReset={() => resetFilters(activeSource.code)}
            onSubmit={() => runQuery(activeSource.code, 1)}
            busy={busy}
          />

          {activeQuery.warnings?.length ? (
            <div className="mt-3 space-y-2">
              {activeQuery.warnings.map((warning, index) => (
                <Callout key={`${warning}-${index}`} tone="info">{warning}</Callout>
              ))}
            </div>
          ) : null}

          <div className="mt-4">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs font-bold uppercase tracking-wide text-brand-800">
                {activeQuery.mode === 'catalog' ? 'Catálogo institucional' : 'Resultados de la consulta'} ({activeQuery.total})
              </p>
              <div className="flex flex-wrap items-center gap-2">
                <button className="btn-ghost" onClick={() => toggleAll(activeSource.code)} disabled={!activeQuery.items.length}>
                  {allSelected ? 'Quitar selección' : 'Seleccionar página'}
                </button>
                <button className="btn-primary" onClick={importSelected} disabled={!activeSelected.length || Boolean(progress && !progress.done)}>
                  <Download className="h-4 w-4" /> Importar seleccionados ({activeSelected.length})
                </button>
              </div>
            </div>

            {busy ? (
              <div className="flex items-center justify-center gap-2 py-12 text-sm text-slate-500">
                <Spinner /> Consultando el servicio oficial…
              </div>
            ) : !activeQuery.items.length ? (
              <EmptyState
                message="Sin resultados de la fuente oficial"
                hint="Ajuste los filtros y pulse «Consultar datos». Si la fuente no responde, verifique la conexión."
              />
            ) : (
              <>
                <div className="table-wrap">
                  <table className="min-w-full divide-y divide-slate-200 text-xs">
                    <thead className="bg-brand-50/70">
                      <tr>
                        <th className="th w-8">
                          <input type="checkbox" checked={allSelected} onChange={() => toggleAll(activeSource.code)} aria-label="Seleccionar página" />
                        </th>
                        <th className="th">Nombre</th>
                        <th className="th">Fuente</th>
                        <th className="th">Categoría</th>
                        <th className="th">Periodo</th>
                        <th className="th">Formato</th>
                        <th className="th text-right">Registros</th>
                        <th className="th">Actualización</th>
                        <th className="th">Estado</th>
                        <th className="th text-right">Acción</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {activeQuery.items.map((item) => (
                        <tr key={item.external_id} className="bg-white hover:bg-brand-50/40">
                          <td className="td">
                            <input
                              type="checkbox"
                              checked={activeSelected.includes(item.external_id)}
                              onChange={() => toggleSelected(activeSource.code, item.external_id)}
                              aria-label={`Seleccionar ${item.nombre}`}
                            />
                          </td>
                          <td className="td max-w-[260px]">
                            <p className="truncate font-semibold text-brand-900" title={item.nombre}>{item.nombre}</p>
                            <p className="truncate font-mono text-[10px] text-slate-400" title={item.external_id}>{item.external_id}</p>
                          </td>
                          <td className="td">
                            <span className="font-medium text-brand-800">{activeSource.name}</span>
                            <p className="text-[10px] text-slate-400">{item.fuente || item.tipo}</p>
                          </td>
                          <td className="td text-slate-600">{item.categoria || '—'}</td>
                          <td className="td whitespace-nowrap text-slate-600">{item.periodo || '—'}</td>
                          <td className="td text-slate-600">{item.formato || '—'}</td>
                          <td className="td text-right tabular-nums">{item.registros == null ? '—' : formatNumber(item.registros)}</td>
                          <td className="td whitespace-nowrap text-slate-600">{item.actualizacion ? formatDate(item.actualizacion) : '—'}</td>
                          <td className="td">
                            <Badge tone={item.disponibilidad?.includes('disponible') ? 'green' : 'amber'}>
                              {item.disponibilidad || 'disponible'}
                            </Badge>
                          </td>
                          <td className="td text-right">
                            <div className="flex justify-end gap-1">
                              {item.url_externa ? (
                                <a
                                  href={item.url_externa}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="rounded-md border border-slate-200 p-1.5 text-slate-600 hover:bg-slate-50"
                                  title="Abrir servicio oficial"
                                >
                                  <ExternalLink className="h-3.5 w-3.5" />
                                </a>
                              ) : null}
                              <button
                                className="rounded-md border border-slate-200 px-2 py-1 text-[11px] font-semibold text-brand-800 hover:bg-brand-50"
                                onClick={() => {
                                  setDetail({ code: activeSource.code, item })
                                  setDetailResource(item.ficha_tecnica?.recurso_id || '')
                                }}
                              >
                                Detalle
                              </button>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <Pagination
                  page={activeQuery.page || 1}
                  pages={activeQuery.pages || 1}
                  total={activeQuery.total || 0}
                  pageSize={PAGE_SIZE}
                  onChange={changePage}
                />
              </>
            )}
          </div>

          {progress ? (
            <div className="mt-4 rounded-xl border border-slate-200 bg-slate-50/70 p-3">
              <div className="flex items-center justify-between text-xs text-slate-600">
                <span className="inline-flex items-center gap-2">
                  {progress.done ? <CheckCircle2 className="h-3.5 w-3.5 text-brand-600" /> : <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                  {progress.done ? 'Importación finalizada' : `Importando ${progress.name || '…'}`}
                </span>
                <span>{progress.current}/{progress.total}</span>
              </div>
              <div className="mt-1 h-2 overflow-hidden rounded-full bg-slate-200">
                <div className="h-full rounded-full bg-brand-600 transition-all" style={{ width: `${progress.percent}%` }} />
              </div>
              {importResults.length ? (
                <div className="mt-3 max-h-48 overflow-y-auto rounded-lg border border-slate-200 bg-white">
                  <table className="min-w-full text-[11px]">
                    <thead className="bg-slate-50">
                      <tr>
                        <th className="th">Elemento</th>
                        <th className="th">Resultado</th>
                        <th className="th">Código</th>
                        <th className="th">Detalle</th>
                      </tr>
                    </thead>
                    <tbody>
                      {importResults.map((item, index) => (
                        <tr key={`${item.external_id}-${index}`} className="border-t border-slate-100">
                          <td className="td max-w-[220px] truncate font-mono">{item.external_id}</td>
                          <td className="td">
                            <Badge tone={item.status === 'importado' ? 'green' : item.status === 'duplicado' ? 'amber' : 'red'}>
                              {item.status}
                            </Badge>
                          </td>
                          <td className="td font-mono">{item.code || '—'}</td>
                          <td className="td text-slate-600">{item.detail || '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : null}
              {progress.done && importResults.length ? (
                <div className="mt-2 flex justify-end">
                  <button className="btn-ghost" onClick={() => { setProgress(null); setImportResults([]) }}>Cerrar resultado</button>
                </div>
              ) : null}
            </div>
          ) : null}
        </Card>
      ) : null}

      <Card>
        <SectionTitle
          hint="Los datasets importados conservan su archivo original en disco, su SHA-256, su origen institucional y su bitácora. Los conjuntos reales se identifican con la insignia REAL."
          right={
            <button className="btn-ghost" onClick={refreshImported} disabled={loadingImported}>
              {loadingImported ? <Spinner /> : <RefreshCw className="h-4 w-4" />} Actualizar
            </button>
          }
        >
          Datasets importados desde fuentes oficiales
        </SectionTitle>

        {importedSummary?.origins ? (
          <div className="mb-3 flex flex-wrap gap-2">
            <Badge tone="green">Reales: {formatNumber(importedSummary.origins.real || 0)}</Badge>
            <Badge tone="amber">Sintéticos (imágenes): {formatNumber(importedSummary.synthetic_image_datasets || 0)}</Badge>
            <Badge tone="slate">Manuales: {formatNumber(importedSummary.origins.manual || 0)}</Badge>
          </div>
        ) : null}

        {loadingImported && !imported.length ? (
          <div className="flex items-center justify-center gap-2 py-8 text-sm text-slate-500">
            <Spinner /> Cargando datasets importados…
          </div>
        ) : !imported.length ? (
          <EmptyState
            message="Todavía no hay datasets importados desde fuentes oficiales"
            hint="Verifique la conexión de una fuente, consulte su catálogo e importe los elementos seleccionados."
          />
        ) : (
          <div className="table-wrap">
            <table className="min-w-full divide-y divide-slate-200 text-xs">
              <thead className="bg-brand-50/70">
                <tr>
                  <th className="th">Código</th>
                  <th className="th">Nombre</th>
                  <th className="th">Origen</th>
                  <th className="th text-right">Registros</th>
                  <th className="th">Formato</th>
                  <th className="th">Adquirido</th>
                  <th className="th text-right">Acción</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {imported.map((dataset) => (
                  <tr key={dataset.id} className="bg-white hover:bg-brand-50/40">
                    <td className="td font-mono text-[10px]">{dataset.code}</td>
                    <td className="td max-w-[280px]">
                      <p className="truncate font-semibold text-brand-900" title={dataset.name}>{dataset.name}</p>
                      <p className="truncate text-[10px] text-slate-400">{dataset.institution}</p>
                    </td>
                    <td className="td"><OriginBadge origin={dataset.origin} /></td>
                    <td className="td text-right tabular-nums">{dataset.record_count == null ? '—' : formatNumber(dataset.record_count)}</td>
                    <td className="td">{dataset.data_format || '—'}</td>
                    <td className="td whitespace-nowrap text-slate-600">{formatDate(dataset.acquired_at)}</td>
                    <td className="td text-right">
                      <button className="rounded-md border border-slate-200 px-2 py-1 text-[11px] font-semibold text-brand-800 hover:bg-brand-50" onClick={() => openPreview(dataset)}>
                        Vista previa
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Detalle técnico antes de importar */}
      <Modal
        open={Boolean(detail)}
        onClose={() => setDetail(null)}
        title={detail ? `Detalle técnico · ${detail.item?.nombre || detail.item?.external_id}` : 'Detalle técnico'}
        size="lg"
        footer={
          <>
            <button className="btn-ghost" onClick={() => setDetail(null)}>Cerrar</button>
            <button className="btn-primary" onClick={importDetail}>
              <Download className="h-4 w-4" /> Importar este elemento
            </button>
          </>
        }
      >
        {detail ? (
          <div className="space-y-4">
            <Callout tone="info" title="Verificación antes de importar">
              Revise la ficha técnica oficial. La importación conserva el archivo original, calcula su SHA-256 y
              registra la operación en la bitácora. No se modifican los datos de la fuente.
            </Callout>
            <dl className="grid gap-2 text-xs sm:grid-cols-2">
              <Detail label="Identificador oficial" value={detail.item.external_id} mono />
              <Detail label="Institución" value={detail.item.institucion} />
              <Detail label="Categoría" value={detail.item.categoria} />
              <Detail label="Periodo" value={detail.item.periodo} />
              <Detail label="Formato" value={detail.item.formato} />
              <Detail label="Registros" value={detail.item.registros == null ? 'Se valida al importar' : formatNumber(detail.item.registros)} />
              <Detail label="Actualización" value={detail.item.actualizacion ? formatDate(detail.item.actualizacion) : '—'} />
              <Detail label="Tamaño" value={detail.item.tamano_bytes ? formatBytes(detail.item.tamano_bytes) : '—'} />
              <Detail label="Disponibilidad" value={detail.item.disponibilidad} />
              <Detail label="Tipo" value={`${detail.item.fuente || 'Oficial'} · ${detail.item.requiere_descarga ? 'requiere descarga selectiva' : 'consulta directa'}`} />
            </dl>

            {detail.item.variables?.length ? (
              <div>
                <p className="label">Variables / capas oficiales</p>
                <div className="flex flex-wrap gap-1">
                  {detail.item.variables.slice(0, 30).map((variable) => (
                    <Badge key={variable} tone="slate">{variable}</Badge>
                  ))}
                </div>
              </div>
            ) : null}

            {detail.code === 'midagri' && detail.item.ficha_tecnica?.recursos?.length ? (
              <Field label="Recurso oficial a importar" hint="Seleccione el CSV/XLSX exacto; por defecto se elige el recurso de datos de mayor cobertura.">
                <select className="input" value={detailResource} onChange={(event) => setDetailResource(event.target.value)}>
                  <option value="">Selección automática (CSV de mayor tamaño)</option>
                  {detail.item.ficha_tecnica.recursos
                    .filter((resource) => resource.es_dato)
                    .map((resource) => (
                      <option key={resource.id} value={resource.id}>
                        {resource.nombre} · {resource.formato || '—'} {resource.tamano ? `· ${resource.tamano}` : ''}
                      </option>
                    ))}
                </select>
              </Field>
            ) : null}

            {detail.item.advertencias?.length ? (
              <Callout tone="warning" title="Advertencias de la fuente">
                <ul className="list-disc space-y-1 pl-4">
                  {detail.item.advertencias.map((warning, index) => (
                    <li key={`${warning}-${index}`}>{warning}</li>
                  ))}
                </ul>
              </Callout>
            ) : null}

            {detail.item.ficha_tecnica?.muestra_espacial ? (
              <div>
                <p className="label">Muestra espacial real (identify)</p>
                <pre className="max-h-52 overflow-auto rounded-lg bg-slate-900 p-3 text-[10px] leading-relaxed text-slate-100">
                  {JSON.stringify(detail.item.ficha_tecnica.muestra_espacial, null, 2)}
                </pre>
              </div>
            ) : null}

            <div>
              <p className="label">Ficha técnica completa</p>
              <pre className="max-h-60 overflow-auto rounded-lg bg-slate-900 p-3 text-[10px] leading-relaxed text-slate-100">
                {JSON.stringify(detail.item.ficha_tecnica || {}, null, 2)}
              </pre>
            </div>

            {detail.item.url_externa ? (
              <a className="inline-flex items-center gap-1 text-xs font-semibold text-brand-700 hover:underline" href={detail.item.url_externa} target="_blank" rel="noreferrer">
                <ExternalLink className="h-3.5 w-3.5" /> Abrir el servicio oficial
              </a>
            ) : null}
          </div>
        ) : null}
      </Modal>

      {/* Vista previa del archivo oficial importado */}
      <Modal
        open={Boolean(preview)}
        onClose={() => setPreview(null)}
        title={preview ? `Vista previa · ${preview.dataset.code}` : 'Vista previa'}
        size="lg"
        footer={<button className="btn-ghost" onClick={() => setPreview(null)}>Cerrar</button>}
      >
        {preview?.loading ? (
          <div className="flex items-center justify-center gap-2 py-10 text-sm text-slate-500"><Spinner /> Leyendo el archivo oficial…</div>
        ) : preview?.error ? (
          <Callout tone="danger" title="No se pudo leer la vista previa">{preview.error}</Callout>
        ) : preview?.data?.kind === 'tabular' ? (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
              <OriginBadge origin={preview.dataset.origin} />
              <span>{formatNumber(preview.data.total)} registros</span>
              <span>·</span>
              <span>{preview.data.columns.length} columnas</span>
              <span>·</span>
              <span>{preview.dataset.data_format}</span>
            </div>
            <p className="text-[11px] text-slate-500">{preview.data.detail}</p>
            <div className="max-h-[45vh] overflow-auto rounded-lg border border-slate-200">
              <table className="min-w-full text-[10px]">
                <thead className="sticky top-0 bg-slate-50">
                  <tr>
                    {preview.data.columns.slice(0, 12).map((column) => (
                      <th key={column} className="th whitespace-nowrap">{column}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {preview.data.rows.map((row, index) => (
                    <tr key={index} className="border-t border-slate-100">
                      {preview.data.columns.slice(0, 12).map((column) => (
                        <td key={column} className="td whitespace-nowrap text-slate-700">{String(row[column] ?? '')}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ) : (
          <Callout tone="info" title="Vista previa no tabular">
            {preview?.data?.detail || 'Este dataset no contiene un archivo CSV/XLSX; sus activos se conservan en disco.'}
          </Callout>
        )}
      </Modal>
    </div>
  )
}

function SourceFilters({ code, filters, onChange, onReset, onSubmit, busy }) {
  if (code === 'geobosques') {
    return (
      <form
        className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4"
        onSubmit={(event) => { event.preventDefault(); onSubmit() }}
      >
        <Field label="Texto libre">
          <input className="input" value={filters.q} onChange={(event) => onChange('q', event.target.value)} placeholder="bosque, pérdida, alertas…" />
        </Field>
        <Field label="Tipo de capa">
          <select className="input" value={filters.tipo} onChange={(event) => onChange('tipo', event.target.value)}>
            <option value="">Todas</option>
            <option value="bosque">Bosque</option>
            <option value="perdida">Pérdida de bosque</option>
            <option value="alertas">Alertas tempranas</option>
            <option value="seco">Bosque seco</option>
            <option value="caminos">Caminos</option>
            <option value="mecanismo">Mecanismos de conservación</option>
          </select>
        </Field>
        <Field label="Año desde">
          <input type="number" className="input" value={filters.year_from} onChange={(event) => onChange('year_from', event.target.value)} placeholder="2001" />
        </Field>
        <Field label="Año hasta">
          <input type="number" className="input" value={filters.year_to} onChange={(event) => onChange('year_to', event.target.value)} placeholder="2025" />
        </Field>
        <Field label="Departamento (contexto)">
          <input className="input" value={filters.departamento} onChange={(event) => onChange('departamento', event.target.value)} placeholder="Ucayali" />
        </Field>
        <Field label="Provincia (contexto)">
          <input className="input" value={filters.provincia} onChange={(event) => onChange('provincia', event.target.value)} placeholder="Coronel Portillo" />
        </Field>
        <Field label="Distrito (contexto)">
          <input className="input" value={filters.distrito} onChange={(event) => onChange('distrito', event.target.value)} placeholder="Callería" />
        </Field>
        <Field label="Área del AOI (ha)">
          <input type="number" className="input" value={filters.area_ha} onChange={(event) => onChange('area_ha', event.target.value)} placeholder="2500" />
        </Field>
        <Field label="Latitud" hint="Necesaria para valores identify reales">
          <input type="number" step="any" className="input" value={filters.lat} onChange={(event) => onChange('lat', event.target.value)} placeholder="-8.38" />
        </Field>
        <Field label="Longitud">
          <input type="number" step="any" className="input" value={filters.lon} onChange={(event) => onChange('lon', event.target.value)} placeholder="-74.55" />
        </Field>
        <div className="flex items-end gap-2 sm:col-span-2">
          <button type="submit" className="btn-primary" disabled={busy}>
            {busy ? <Spinner /> : <Search className="h-4 w-4" />} Consultar datos
          </button>
          <button type="button" className="btn-ghost" onClick={onReset}>Limpiar filtros</button>
        </div>
      </form>
    )
  }
  if (code === 'sentinel-2') {
    return (
      <form
        className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4"
        onSubmit={(event) => { event.preventDefault(); onSubmit() }}
      >
        <Field label="Área de interés">
          <select className="input" value={filters.aoi_mode} onChange={(event) => onChange('aoi_mode', event.target.value)}>
            <option value="coords">Coordenadas + radio</option>
            <option value="bbox">BBox [minx,miny,maxx,maxy]</option>
            <option value="polygon">Polígono GeoJSON</option>
          </select>
        </Field>
        {filters.aoi_mode === 'coords' ? (
          <>
            <Field label="Latitud"><input type="number" step="any" className="input" value={filters.lat} onChange={(event) => onChange('lat', event.target.value)} placeholder="-12.05" /></Field>
            <Field label="Longitud"><input type="number" step="any" className="input" value={filters.lon} onChange={(event) => onChange('lon', event.target.value)} placeholder="-77.05" /></Field>
            <Field label="Radio (km)"><input type="number" className="input" value={filters.radio_km} onChange={(event) => onChange('radio_km', event.target.value)} placeholder="10" /></Field>
          </>
        ) : null}
        {filters.aoi_mode === 'bbox' ? (
          <div className="sm:col-span-2 lg:col-span-3">
            <Field label="BBox" hint="minx,miny,maxx,maxy en EPSG:4326">
              <input className="input" value={filters.bbox} onChange={(event) => onChange('bbox', event.target.value)} placeholder="-77.05,-12.05,-76.95,-11.95" />
            </Field>
          </div>
        ) : null}
        {filters.aoi_mode === 'polygon' ? (
          <div className="sm:col-span-2 lg:col-span-3">
            <Field label="Polígono GeoJSON" hint="Pegue un Geometry o Feature de un polígono">
              <textarea className="input min-h-20 font-mono text-[11px]" value={filters.polygon} onChange={(event) => onChange('polygon', event.target.value)} placeholder='{"type":"Polygon","coordinates":[[[-77.06,-12.06],[-76.98,-12.06],[-76.98,-11.98],[-77.06,-11.98],[-77.06,-12.06]]]}' />
            </Field>
          </div>
        ) : null}
        <Field label="Fecha desde"><input type="date" className="input" value={filters.date_from} onChange={(event) => onChange('date_from', event.target.value)} /></Field>
        <Field label="Fecha hasta"><input type="date" className="input" value={filters.date_to} onChange={(event) => onChange('date_to', event.target.value)} /></Field>
        <Field label="Nubosidad máxima (%)"><input type="number" min="0" max="100" className="input" value={filters.cloud_max} onChange={(event) => onChange('cloud_max', event.target.value)} /></Field>
        <Field label="Resolución">
          <select className="input" value={filters.resolucion} onChange={(event) => onChange('resolucion', event.target.value)}>
            <option value="10">10 m</option>
            <option value="20">20 m</option>
            <option value="60">60 m</option>
          </select>
        </Field>
        <Field label="Producto">
          <select className="input" value={filters.producto} onChange={(event) => onChange('producto', event.target.value)}>
            <option value="sentinel-2-l2a">Sentinel-2 L2A (reflectancia)</option>
            <option value="sentinel-2-l1c">Sentinel-2 L1C (TOA)</option>
          </select>
        </Field>
        <div className="flex items-end gap-2 sm:col-span-2 lg:col-span-3">
          <button type="submit" className="btn-primary" disabled={busy}>
            {busy ? <Spinner /> : <Search className="h-4 w-4" />} Consultar datos
          </button>
          <button type="button" className="btn-ghost" onClick={onReset}>Limpiar filtros</button>
        </div>
      </form>
    )
  }
  return (
    <form
      className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4"
      onSubmit={(event) => { event.preventDefault(); onSubmit() }}
    >
      <Field label="Texto libre">
        <input className="input" value={filters.q} onChange={(event) => onChange('q', event.target.value)} placeholder="producción, campaña, seguro…" />
      </Field>
      <Field label="Cultivo">
        <input className="input" value={filters.cultivo} onChange={(event) => onChange('cultivo', event.target.value)} placeholder="papa, maíz, café…" />
      </Field>
      <Field label="Departamento">
        <input className="input" value={filters.departamento} onChange={(event) => onChange('departamento', event.target.value)} placeholder="Huancavelica" />
      </Field>
      <Field label="Año / campaña">
        <input className="input" value={filters.anio} onChange={(event) => onChange('anio', event.target.value)} placeholder="2024" />
      </Field>
      <Field label="Año desde">
        <input type="number" className="input" value={filters.year_from} onChange={(event) => onChange('year_from', event.target.value)} placeholder="2009" />
      </Field>
      <Field label="Año hasta">
        <input type="number" className="input" value={filters.year_to} onChange={(event) => onChange('year_to', event.target.value)} placeholder="2026" />
      </Field>
      <Field label="Formato">
        <select className="input" value={filters.formato} onChange={(event) => onChange('formato', event.target.value)}>
          <option value="">Todos</option>
          <option value="CSV">CSV</option>
          <option value="XLSX">XLSX</option>
          <option value="XLS">XLS</option>
          <option value="JSON">JSON</option>
        </select>
      </Field>
      <div className="flex items-end gap-2">
        <button type="submit" className="btn-primary" disabled={busy}>
          {busy ? <Spinner /> : <Search className="h-4 w-4" />} Consultar datos
        </button>
        <button type="button" className="btn-ghost" onClick={onReset}>Limpiar filtros</button>
      </div>
    </form>
  )
}

function Detail({ label, value, mono }) {
  return (
    <div>
      <dt className="text-[10px] uppercase tracking-wide text-slate-400">{label}</dt>
      <dd className={`text-xs font-medium text-slate-800 ${mono ? 'break-all font-mono' : ''}`}>{value || '—'}</dd>
    </div>
  )
}
