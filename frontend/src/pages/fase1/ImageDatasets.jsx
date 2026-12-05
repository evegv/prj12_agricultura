import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Database,
  FileArchive,
  FolderPlus,
  ImagePlus,
  Layers,
  Loader2,
  Pencil,
  Trash2,
  UploadCloud,
} from 'lucide-react'
import { api } from '../../lib/api'
import {
  Badge,
  Callout,
  Card,
  EmptyState,
  Field,
  Modal,
  PageHeader,
  SectionTitle,
  Spinner,
  Stat,
  useToast,
} from '../../components/ui'
import { SourceTypeBadge, OriginBadge, formatNumber, originLabel } from './shared'
import OfficialSourcesPanel from './OfficialSourcesPanel'

const EMPTY_DATASET = {
  code: '',
  name: '',
  source: '',
  institution: '',
  download_date: '',
  description: '',
  thematic_category: 'Cobertura y uso del suelo',
  license: '',
  license_url: '',
  version: '1.0',
  declared_format: 'JPEG, PNG, TIFF',
  declared_resolution: '',
  coverage_period: '',
  source_type: 'referencia',
  origin: 'manual',
  notes: '',
}

export default function ImageDatasets() {
  const toast = useToast()
  const [datasets, setDatasets] = useState([])
  const [selectedId, setSelectedId] = useState(null)
  const [summary, setSummary] = useState(null)
  const [catalogs, setCatalogs] = useState({ categories: [], groups: [] })
  const [loading, setLoading] = useState(true)
  const [filters, setFilters] = useState({ q: '', origin: '', source_type: '' })
  const [modal, setModal] = useState(null)
  const [form, setForm] = useState(EMPTY_DATASET)
  const [saving, setSaving] = useState(false)
  const [progress, setProgress] = useState(null)
  const [results, setResults] = useState([])
  const [catalogModal, setCatalogModal] = useState(null)
  const [catalogForm, setCatalogForm] = useState({ code: '', name: '', description: '', expected_category_id: '' })
  const imagesInput = useRef(null)
  const zipInput = useRef(null)
  const metadataInput = useRef(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const data = await api.get('/image-datasets', { page_size: 100, ...filters })
      setDatasets(data.items)
      setSelectedId((current) =>
        data.items.some((item) => item.id === current) ? current : data.items[0]?.id ?? null,
      )
    } catch (err) {
      toast.error(err.detail || 'No se pudieron cargar los datasets')
    } finally {
      setLoading(false)
    }
  }, [filters, toast])

  const loadDetail = useCallback(async () => {
    if (!selectedId) {
      setSummary(null)
      return
    }
    try {
      const [detail, cats] = await Promise.all([
        api.get(`/image-datasets/${selectedId}/summary`),
        api.get(`/image-datasets/${selectedId}/catalogs`),
      ])
      setSummary(detail)
      setCatalogs(cats)
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar el dataset')
    }
  }, [selectedId, toast])

  useEffect(() => { load() }, [load])
  useEffect(() => { loadDetail() }, [loadDetail])

  const handleOfficialImport = useCallback(async (results) => {
    const linked = results.find((item) => item.image_dataset_id)?.image_dataset_id
    await load()
    if (linked) setSelectedId(linked)
  }, [load])

  const openCreate = () => {
    setForm(EMPTY_DATASET)
    setModal({ mode: 'create' })
  }

  const openEdit = () => {
    if (!summary) return
    const dataset = summary.dataset
    setForm({
      ...EMPTY_DATASET,
      ...dataset,
      download_date: dataset.download_date || '',
    })
    setModal({ mode: 'edit' })
  }

  const submitDataset = async (event) => {
    event.preventDefault()
    setSaving(true)
    try {
      const payload = { ...form, download_date: form.download_date || null }
      if (modal.mode === 'create') {
        const created = await api.post('/image-datasets', payload)
        toast.success(`Dataset ${created.code} registrado`)
        setSelectedId(created.id)
      } else {
        await api.patch(`/image-datasets/${selectedId}`, payload)
        toast.success('Dataset actualizado')
      }
      setModal(null)
      await load()
      await loadDetail()
    } catch (err) {
      toast.error(err.detail || 'No se pudo guardar el dataset')
    } finally {
      setSaving(false)
    }
  }

  const removeDataset = async () => {
    if (!summary) return
    if (!window.confirm(`¿Eliminar el dataset ${summary.dataset.code} y sus ${summary.images} imágenes?`)) return
    try {
      await api.del(`/image-datasets/${selectedId}`)
      toast.success('Dataset eliminado')
      setSelectedId(null)
      setSummary(null)
      await load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo eliminar')
    }
  }

  const uploadImages = async (event) => {
    const files = Array.from(event.target.files || [])
    if (!files.length || !selectedId) return
    setResults([])
    const collected = []
    for (let index = 0; index < files.length; index += 1) {
      setProgress({ current: index + 1, total: files.length, name: files[index].name })
      const body = new FormData()
      body.append('files', files[index])
      try {
        const response = await api.request(`/image-datasets/${selectedId}/import/images`, { method: 'POST', formData: body })
        collected.push(...response.results)
      } catch (err) {
        collected.push({ filename: files[index].name, status: 'rechazada', detail: err.detail || 'Error de carga' })
      }
      setResults([...collected])
    }
    setProgress(null)
    event.target.value = ''
    const imported = collected.filter((item) => item.status === 'importada').length
    const rejected = collected.filter((item) => item.status === 'rechazada').length
    toast.success(`${imported} imágenes importadas${rejected ? ` · ${rejected} rechazadas` : ''}`)
    await Promise.all([load(), loadDetail()])
  }

  const uploadZip = async (event) => {
    const file = event.target.files?.[0]
    if (!file || !selectedId) return
    setProgress({ current: 1, total: 1, name: file.name, zip: true })
    try {
      const body = new FormData()
      body.append('file', file)
      const response = await api.request(`/image-datasets/${selectedId}/import/zip`, { method: 'POST', formData: body })
      setResults(response.results)
      toast.success(response.detail)
      await Promise.all([load(), loadDetail()])
    } catch (err) {
      toast.error(err.detail || 'No se pudo importar el ZIP')
    } finally {
      setProgress(null)
      event.target.value = ''
    }
  }

  const uploadMetadata = async (event) => {
    const file = event.target.files?.[0]
    if (!file || !selectedId) return
    setProgress({ current: 1, total: 1, name: file.name, metadata: true })
    try {
      const body = new FormData()
      body.append('file', file)
      const response = await api.request(`/image-datasets/${selectedId}/import/metadata`, { method: 'POST', formData: body })
      toast.success(response.detail)
      if (response.unmatched?.length) {
        toast.info(`${response.unmatched.length} filas sin coincidencia: ${response.unmatched.slice(0, 3).join(', ')}…`)
      }
      await Promise.all([load(), loadDetail()])
    } catch (err) {
      toast.error(err.detail || 'No se pudieron importar los metadatos')
    } finally {
      setProgress(null)
      event.target.value = ''
    }
  }

  const submitCatalog = async (event) => {
    event.preventDefault()
    try {
      if (catalogModal.kind === 'category') {
        await api.post(`/image-datasets/${selectedId}/categories`, {
          code: catalogForm.code,
          name: catalogForm.name,
          description: catalogForm.description,
        })
        toast.success('Categoría añadida')
      } else {
        await api.post(`/image-datasets/${selectedId}/groups`, {
          code: catalogForm.code,
          name: catalogForm.name,
          description: catalogForm.description,
          expected_category_id: catalogForm.expected_category_id ? Number(catalogForm.expected_category_id) : null,
        })
        toast.success('Grupo añadido')
      }
      setCatalogModal(null)
      await loadDetail()
    } catch (err) {
      toast.error(err.detail || 'No se pudo guardar')
    }
  }

  const deleteCatalog = async (kind, id) => {
    try {
      await api.del(`/image-datasets/${selectedId}/${kind}/${id}`)
      toast.success('Elemento eliminado')
      await loadDetail()
    } catch (err) {
      toast.error(err.detail || 'No se pudo eliminar')
    }
  }

  return (
    <div>
      <PageHeader
        icon={Database}
        title="Datasets e importación de imágenes"
        subtitle="Módulo 01 · Fuentes oficiales (GeoBosques, Sentinel-2 y MIDAGRI), registro del origen, carga individual y masiva, control de duplicados por SHA-256 y validación de archivos."
        actions={
          <>
            <button className="btn-ghost" onClick={openEdit} disabled={!summary}>
              <Pencil className="h-4 w-4" /> Editar
            </button>
            <button className="btn-ghost" onClick={removeDataset} disabled={!summary}>
              <Trash2 className="h-4 w-4" /> Eliminar
            </button>
            <button className="btn-primary" onClick={openCreate}>
              <FolderPlus className="h-4 w-4" /> Nuevo dataset
            </button>
          </>
        }
      />

      <div className="mb-4">
        <OfficialSourcesPanel onImported={handleOfficialImport} />
      </div>

      <Callout tone="info" title="Datos reales y sintéticos separados">
        Los datasets importados desde una fuente oficial se marcan con la insignia <strong>REAL</strong> y su
        institución de origen. El conjunto de demostración se conserva como <strong>Sintético</strong>; use los
        filtros de origen para no mezclarlos en el análisis.
      </Callout>

      {loading ? (
        <div className="flex items-center justify-center gap-2 py-16 text-sm text-slate-500"><Spinner /> Cargando datasets…</div>
      ) : !datasets.length ? (
        <EmptyState message="Todavía no hay datasets registrados" hint="Cree un dataset y luego importe imágenes individuales o un ZIP." />
      ) : (
        <div className="grid gap-4 xl:grid-cols-[320px_1fr]">
          <Card className="p-0">
            <div className="space-y-2 border-b border-slate-100 px-3 py-3">
              <div className="flex items-center justify-between">
                <p className="text-xs font-bold uppercase tracking-wide text-brand-800">Datasets ({datasets.length})</p>
                {filters.q || filters.origin || filters.source_type ? (
                  <button
                    className="text-[10px] font-semibold text-brand-700 hover:underline"
                    onClick={() => setFilters({ q: '', origin: '', source_type: '' })}
                  >
                    Limpiar
                  </button>
                ) : null}
              </div>
              <input
                className="input py-1.5 text-xs"
                placeholder="Buscar por nombre, código o institución…"
                value={filters.q}
                onChange={(event) => setFilters({ ...filters, q: event.target.value })}
              />
              <div className="grid grid-cols-2 gap-2">
                <select className="input py-1.5 text-xs" value={filters.origin} onChange={(event) => setFilters({ ...filters, origin: event.target.value })}>
                  <option value="">Todo origen</option>
                  <option value="real:geobosques">REAL · GeoBosques</option>
                  <option value="real:sentinel2">REAL · Sentinel-2</option>
                  <option value="real:midagri">REAL · MIDAGRI</option>
                  <option value="synthetic">Sintético</option>
                  <option value="manual">Manual</option>
                </select>
                <select className="input py-1.5 text-xs" value={filters.source_type} onChange={(event) => setFilters({ ...filters, source_type: event.target.value })}>
                  <option value="">Todo tipo</option>
                  <option value="real">Real</option>
                  <option value="sintetico">Sintético</option>
                  <option value="derivado">Derivado</option>
                  <option value="referencia">Referencia</option>
                </select>
              </div>
            </div>
            <ul className="divide-y divide-slate-100">
              {datasets.map((dataset) => (
                <li key={dataset.id}>
                  <button
                    onClick={() => setSelectedId(dataset.id)}
                    className={`w-full px-4 py-3 text-left transition hover:bg-brand-50/60 ${
                      dataset.id === selectedId ? 'bg-brand-50' : ''
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-[11px] text-slate-500">{dataset.code}</span>
                      <SourceTypeBadge type={dataset.source_type} />
                    </div>
                    <p className="mt-0.5 truncate text-sm font-semibold text-brand-900">{dataset.name}</p>
                    <div className="mt-1 flex items-center justify-between gap-2">
                      <p className="truncate text-[11px] text-slate-500">{dataset.source}</p>
                      <OriginBadge origin={dataset.origin} />
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          </Card>

          <div className="space-y-4">
            {summary ? (
              <>
                <Card>
                  <SectionTitle
                    hint={`${summary.images} imágenes · ${summary.categories} categorías · ${summary.groups} grupos`}
                    right={<OriginBadge origin={summary.dataset.origin} />}
                  >
                    {summary.dataset.code} · {summary.dataset.name}
                  </SectionTitle>
                  <dl className="grid gap-2 text-xs sm:grid-cols-2 lg:grid-cols-3">
                    <Info label="Origen / clasificación" value={originLabel(summary.dataset.origin)} />
                    <Info label="Fuente" value={summary.dataset.source} />
                    <Info label="Institución" value={summary.dataset.institution || '—'} />
                    <Info label="Fecha de descarga" value={summary.dataset.download_date || '—'} />
                    <Info label="Categoría temática" value={summary.dataset.thematic_category || '—'} />
                    <Info label="Versión" value={summary.dataset.version} />
                    <Info label="Cobertura" value={summary.dataset.coverage_period || '—'} />
                    <Info label="Formato declarado" value={summary.dataset.declared_format || '—'} />
                    <Info label="Resolución" value={summary.dataset.declared_resolution || '—'} />
                    <Info label="Licencia" value={summary.dataset.license || '—'} />
                  </dl>
                  {summary.dataset.notes ? (
                    <p className="mt-2 rounded-lg bg-slate-50 px-3 py-2 text-[11px] text-slate-600">{summary.dataset.notes}</p>
                  ) : null}
                </Card>

                <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                  <Stat label="Imágenes" value={formatNumber(summary.images)} icon={ImagePlus} />
                  <Stat label="Duplicadas" value={formatNumber(summary.duplicates)} tone="amber" />
                  <Stat label="Metadatos completos" value={formatNumber(summary.complete_metadata)} tone="sky" />
                  <Stat label="Almacenamiento" value={`${summary.storage_mb}`} suffix="MB" tone="violet" />
                </div>

                <Card>
                  <SectionTitle hint="Los archivos se guardan en disco; en PostgreSQL solo viven rutas, hash y metadatos.">
                    Importar imágenes
                  </SectionTitle>
                  <div className="grid gap-3 md:grid-cols-3">
                    <ImportBox
                      icon={UploadCloud}
                      title="Imágenes individuales"
                      description="JPG, JPEG, PNG, TIFF, WEBP o BMP. Se validan formato, tamaño y legibilidad."
                      action="Seleccionar imágenes"
                      onClick={() => imagesInput.current?.click()}
                    />
                    <ImportBox
                      icon={FileArchive}
                      title="Carga masiva (ZIP)"
                      description="Se importan las imágenes del ZIP; las extensiones no admitidas se informan."
                      action="Seleccionar ZIP"
                      onClick={() => zipInput.current?.click()}
                    />
                    <ImportBox
                      icon={Layers}
                      title="Metadatos (CSV · Excel · JSON)"
                      description="Coincide por ID o por nombre de archivo. Crea categorías y grupos si no existen."
                      action="Seleccionar archivo"
                      onClick={() => metadataInput.current?.click()}
                    />
                  </div>
                  <input ref={imagesInput} type="file" multiple accept=".jpg,.jpeg,.png,.tif,.tiff,.webp,.bmp" className="hidden" onChange={uploadImages} />
                  <input ref={zipInput} type="file" accept=".zip" className="hidden" onChange={uploadZip} />
                  <input ref={metadataInput} type="file" accept=".csv,.xlsx,.json" className="hidden" onChange={uploadMetadata} />

                  {progress ? (
                    <div className="mt-4">
                      <div className="flex items-center justify-between text-xs text-slate-600">
                        <span className="inline-flex items-center gap-2">
                          <Loader2 className="h-3.5 w-3.5 animate-spin" /> {progress.name}
                        </span>
                        <span>{progress.total > 1 ? `${progress.current}/${progress.total}` : 'procesando…'}</span>
                      </div>
                      <div className="mt-1 h-2 overflow-hidden rounded-full bg-slate-200">
                        <div
                          className="h-full rounded-full bg-brand-600 transition-all"
                          style={{ width: `${progress.total ? (100 * progress.current) / progress.total : 25}%` }}
                        />
                      </div>
                    </div>
                  ) : null}

                  {results.length ? (
                    <div className="mt-4">
                      <p className="mb-1 text-xs font-bold uppercase tracking-wide text-brand-800">
                        Resultado de la importación ({results.length})
                      </p>
                      <div className="max-h-56 overflow-y-auto rounded-lg border border-slate-200">
                        <table className="min-w-full text-[11px]">
                          <thead className="bg-slate-50">
                            <tr>
                              <th className="th">Archivo</th>
                              <th className="th">Resultado</th>
                              <th className="th">Detalle</th>
                            </tr>
                          </thead>
                          <tbody>
                            {results.map((item, index) => (
                              <tr key={`${item.filename}-${index}`} className="border-t border-slate-100">
                                <td className="td font-mono">{item.filename}</td>
                                <td className="td">
                                  <Badge tone={item.status === 'importada' ? 'green' : item.status === 'duplicada' ? 'amber' : 'red'}>
                                    {item.status}
                                  </Badge>
                                </td>
                                <td className="td text-slate-600">{item.detail}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  ) : null}
                </Card>

                <div className="grid gap-4 lg:grid-cols-2">
                  <Card>
                    <SectionTitle
                      hint="Clasificación temática del dataset."
                      right={
                        <button
                          className="btn-ghost"
                          onClick={() => { setCatalogForm({ code: '', name: '', description: '', expected_category_id: '' }); setCatalogModal({ kind: 'category' }) }}
                        >
                          Añadir
                        </button>
                      }
                    >
                      Categorías ({catalogs.categories.length})
                    </SectionTitle>
                    {catalogs.categories.length ? (
                      <ul className="space-y-1.5 text-sm">
                        {catalogs.categories.map((category) => (
                          <li key={category.id} className="flex items-center justify-between gap-2 rounded-lg border border-slate-100 px-3 py-1.5">
                            <span className="flex items-center gap-2">
                              <span className="h-3 w-3 rounded-full" style={{ backgroundColor: category.color }} />
                              <span className="font-medium text-brand-900">{category.name}</span>
                              <span className="font-mono text-[10px] text-slate-400">{category.code}</span>
                            </span>
                            <button className="text-slate-400 hover:text-red-600" onClick={() => deleteCatalog('categories', category.id)} title="Eliminar">
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="text-xs text-slate-500">Sin categorías registradas.</p>
                    )}
                  </Card>

                  <Card>
                    <SectionTitle
                      hint="Grupos de validación y su categoría esperada."
                      right={
                        <button
                          className="btn-ghost"
                          onClick={() => { setCatalogForm({ code: '', name: '', description: '', expected_category_id: '' }); setCatalogModal({ kind: 'group' }) }}
                        >
                          Añadir
                        </button>
                      }
                    >
                      Grupos ({catalogs.groups.length})
                    </SectionTitle>
                    {catalogs.groups.length ? (
                      <ul className="space-y-1.5 text-sm">
                        {catalogs.groups.map((group) => (
                          <li key={group.id} className="flex items-center justify-between gap-2 rounded-lg border border-slate-100 px-3 py-1.5">
                            <span>
                              <span className="font-medium text-brand-900">{group.name}</span>
                              <span className="ml-2 font-mono text-[10px] text-slate-400">{group.code}</span>
                              {group.expected_category_id ? (
                                <Badge tone="blue" className="ml-2">
                                  espera {catalogs.categories.find((c) => c.id === group.expected_category_id)?.name || group.expected_category_id}
                                </Badge>
                              ) : null}
                            </span>
                            <button className="text-slate-400 hover:text-red-600" onClick={() => deleteCatalog('groups', group.id)} title="Eliminar">
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="text-xs text-slate-500">Sin grupos registrados.</p>
                    )}
                  </Card>
                </div>
              </>
            ) : null}
          </div>
        </div>
      )}

      {/* Modal dataset */}
      <Modal
        open={Boolean(modal)}
        onClose={() => setModal(null)}
        title={modal?.mode === 'create' ? 'Registrar dataset de imágenes' : 'Editar dataset'}
        footer={
          <>
            <button className="btn-ghost" onClick={() => setModal(null)}>Cancelar</button>
            <button className="btn-primary" onClick={submitDataset} disabled={saving}>
              {saving ? <Spinner /> : null} Guardar
            </button>
          </>
        }
      >
        <form className="grid gap-3 sm:grid-cols-2" onSubmit={submitDataset}>
          <Field label="Código" required hint="Solo letras, números, guiones y guiones bajos">
            <input className="input" value={form.code} disabled={modal?.mode === 'edit'} onChange={(event) => setForm({ ...form, code: event.target.value })} required />
          </Field>
          <Field label="Nombre" required>
            <input className="input" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} required />
          </Field>
          <Field label="Fuente de procedencia" required>
            <input className="input" value={form.source} onChange={(event) => setForm({ ...form, source: event.target.value })} required />
          </Field>
          <Field label="Institución responsable">
            <input className="input" value={form.institution} onChange={(event) => setForm({ ...form, institution: event.target.value })} />
          </Field>
          <Field label="Fecha de descarga">
            <input type="date" className="input" value={form.download_date || ''} onChange={(event) => setForm({ ...form, download_date: event.target.value })} />
          </Field>
          <Field label="Tipo de dato">
            <select className="input" value={form.source_type} onChange={(event) => setForm({ ...form, source_type: event.target.value })}>
              <option value="real">Real</option>
              <option value="sintetico">Sintético (demostración)</option>
              <option value="derivado">Derivado</option>
              <option value="referencia">Referencia</option>
            </select>
          </Field>
          <Field
            label="Origen / clasificación"
            hint="Los orígenes REAL solo se asignan importando desde una fuente oficial."
          >
            <select
              className="input"
              value={form.origin || 'manual'}
              disabled={String(form.origin || '').startsWith('real:')}
              onChange={(event) => setForm({ ...form, origin: event.target.value })}
            >
              {String(form.origin || '').startsWith('real:') ? (
                <option value={form.origin}>{originLabel(form.origin)}</option>
              ) : null}
              <option value="manual">Manual</option>
              <option value="synthetic">Sintético (demostración)</option>
            </select>
          </Field>
          <Field label="Categoría temática">
            <input className="input" value={form.thematic_category} onChange={(event) => setForm({ ...form, thematic_category: event.target.value })} />
          </Field>
          <Field label="Versión">
            <input className="input" value={form.version} onChange={(event) => setForm({ ...form, version: event.target.value })} />
          </Field>
          <Field label="Formato declarado">
            <input className="input" value={form.declared_format} onChange={(event) => setForm({ ...form, declared_format: event.target.value })} />
          </Field>
          <Field label="Resolución declarada">
            <input className="input" value={form.declared_resolution} onChange={(event) => setForm({ ...form, declared_resolution: event.target.value })} />
          </Field>
          <Field label="Periodo de cobertura">
            <input className="input" value={form.coverage_period} onChange={(event) => setForm({ ...form, coverage_period: event.target.value })} />
          </Field>
          <Field label="Licencia o condiciones de uso">
            <input className="input" value={form.license} onChange={(event) => setForm({ ...form, license: event.target.value })} />
          </Field>
          <div className="sm:col-span-2">
            <Field label="Descripción">
              <textarea className="input min-h-20" value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} />
            </Field>
          </div>
          <div className="sm:col-span-2">
            <Field label="Notas">
              <textarea className="input min-h-16" value={form.notes} onChange={(event) => setForm({ ...form, notes: event.target.value })} />
            </Field>
          </div>
        </form>
      </Modal>

      {/* Modal categoría / grupo */}
      <Modal
        open={Boolean(catalogModal)}
        onClose={() => setCatalogModal(null)}
        title={catalogModal?.kind === 'category' ? 'Añadir categoría' : 'Añadir grupo'}
        size="sm"
        footer={
          <>
            <button className="btn-ghost" onClick={() => setCatalogModal(null)}>Cancelar</button>
            <button className="btn-primary" onClick={submitCatalog}>Guardar</button>
          </>
        }
      >
        <form className="space-y-3" onSubmit={submitCatalog}>
          <Field label="Código" required>
            <input className="input" value={catalogForm.code} onChange={(event) => setCatalogForm({ ...catalogForm, code: event.target.value })} required />
          </Field>
          <Field label="Nombre" required>
            <input className="input" value={catalogForm.name} onChange={(event) => setCatalogForm({ ...catalogForm, name: event.target.value })} required />
          </Field>
          {catalogModal?.kind === 'group' ? (
            <Field label="Categoría esperada (opcional)" hint="Se usa para detectar registros mal asignados">
              <select className="input" value={catalogForm.expected_category_id} onChange={(event) => setCatalogForm({ ...catalogForm, expected_category_id: event.target.value })}>
                <option value="">Sin categoría esperada</option>
                {catalogs.categories.map((category) => (
                  <option key={category.id} value={category.id}>{category.name}</option>
                ))}
              </select>
            </Field>
          ) : null}
          <Field label="Descripción">
            <input className="input" value={catalogForm.description} onChange={(event) => setCatalogForm({ ...catalogForm, description: event.target.value })} />
          </Field>
        </form>
      </Modal>
    </div>
  )
}

function Info({ label, value }) {
  return (
    <div>
      <dt className="text-[10px] uppercase tracking-wide text-slate-400">{label}</dt>
      <dd className="text-xs font-medium text-slate-800">{value}</dd>
    </div>
  )
}

function ImportBox({ icon: Icon, title, description, action, onClick }) {
  return (
    <div className="flex h-full flex-col justify-between rounded-xl border border-dashed border-slate-300 bg-slate-50/60 p-3">
      <div>
        <span className="inline-flex rounded-lg bg-brand-100 p-2 text-brand-700"><Icon className="h-4 w-4" /></span>
        <p className="mt-2 text-sm font-semibold text-brand-900">{title}</p>
        <p className="mt-1 text-[11px] leading-snug text-slate-600">{description}</p>
      </div>
      <button className="btn-ghost mt-3 w-full justify-center" onClick={onClick}>{action}</button>
    </div>
  )
}
