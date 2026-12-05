import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Activity, Play, ScanLine, ShieldAlert, Upload } from 'lucide-react'
import { api } from '../../lib/api'
import {
  Badge,
  Callout,
  Card,
  EmptyState,
  Field,
  PageHeader,
  SectionTitle,
  Select,
  Spinner,
  Stat,
  useToast,
} from '../../components/ui'

export default function InferenceHome() {
  const toast = useToast()
  const [catalog, setCatalog] = useState(null)
  const [images, setImages] = useState([])
  const [loading, setLoading] = useState(true)
  const [selectedImage, setSelectedImage] = useState(null)
  const [uploaded, setUploaded] = useState(null)
  const [running, setRunning] = useState(false)
  const [result, setResult] = useState(null)
  const [form, setForm] = useState({
    model_id: '',
    plot_id: '',
    latitude: '',
    longitude: '',
    area_ha: '',
    near_sensitive: '',
    sensitive_distance_km: '',
    sensor: '',
    crs: 'EPSG:32718',
    capture_date: '',
  })

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const data = await api.get('/inference/catalog')
      setCatalog(data)
      const chosen = data.auto_selection?.experiment_id
      const model = data.models.find((item) => item.registered && item.experiment_id === chosen)
        || data.models.find((item) => item.registered)
      if (model) setForm((current) => ({ ...current, model_id: model.model_id }))
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar el módulo de inferencia')
    } finally {
      setLoading(false)
    }
  }, [toast])

  useEffect(() => { load() }, [load])

  const loadImages = useCallback(async (datasetId) => {
    if (!datasetId) return
    try {
      const data = await api.get(`/inference/datasets/${datasetId}/images`, { limit: 36 })
      setImages(data.items)
    } catch (err) {
      toast.error(err.detail || 'No se pudieron cargar las imágenes')
    }
  }, [toast])

  const activeModel = catalog?.models?.find((item) => item.model_id === Number(form.model_id))

  useEffect(() => {
    if (activeModel?.dataset_id) loadImages(activeModel.dataset_id)
  }, [activeModel, loadImages])

  const register = async (experimentId) => {
    try {
      const data = await api.post('/inference/models/register', { experiment_id: experimentId })
      toast.success(`Modelo v${data.version} registrado · ECE ${data.calibration?.ece?.ece ?? '—'}`)
      await load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo registrar el modelo')
    }
  }

  const uploadFile = async (event) => {
    const file = event.target.files?.[0]
    if (!file) return
    try {
      const data = await api.request('/inference/upload', { method: 'POST', formData: (() => {
        const body = new FormData()
        body.append('file', file)
        return body
      })() })
      setUploaded(data)
      setSelectedImage(null)
      toast.success(`Imagen validada: ${data.metadata.width}×${data.metadata.height} · ${data.metadata.format}`)
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar la imagen')
    }
  }

  const run = async () => {
    if (!form.model_id) {
      toast.error('Seleccione un modelo registrado')
      return
    }
    if (!selectedImage && !uploaded) {
      toast.error('Seleccione o cargue una imagen')
      return
    }
    setRunning(true)
    try {
      const data = await api.post('/inference', {
        model_id: Number(form.model_id),
        image_id: selectedImage?.id || undefined,
        upload_path: uploaded?.path || undefined,
        source: uploaded ? 'carga' : 'dataset',
        plot_id: form.plot_id ? Number(form.plot_id) : undefined,
        latitude: form.latitude ? Number(form.latitude) : undefined,
        longitude: form.longitude ? Number(form.longitude) : undefined,
        area_ha: form.area_ha ? Number(form.area_ha) : undefined,
        near_sensitive: form.near_sensitive === '' ? undefined : form.near_sensitive === 'true',
        sensitive_distance_km: form.sensitive_distance_km ? Number(form.sensitive_distance_km) : undefined,
        sensor: form.sensor || undefined,
        crs: form.crs || undefined,
        capture_date: form.capture_date ? `${form.capture_date}T00:00:00Z` : undefined,
      })
      setResult(data)
      toast.success(`Inferencia ${data.code} completada`)
    } catch (err) {
      toast.error(err.detail || 'No se pudo ejecutar la inferencia')
    } finally {
      setRunning(false)
    }
  }

  if (loading && !catalog) {
    return <div className="flex items-center justify-center gap-2 py-20 text-sm text-slate-500"><Spinner /> Cargando…</div>
  }

  return (
    <div>
      <PageHeader
        icon={ScanLine}
        title="Inferencia y evaluación de severidad"
        subtitle="Módulos 01 a 03 · Predicción individual con modelos aprobados, cálculo de severidad, incertidumbre y detección OOD."
        actions={
          <>
            <Link className="btn-ghost" to="/inferencia/panel"><Activity className="h-4 w-4" /> Dashboard</Link>
            <button className="btn-ghost" onClick={load}>Actualizar</button>
          </>
        }
      />

      <Card className="mb-4">
        <SectionTitle hint="Solo se puede inferir con modelos registrados y con versión activa. No se reentrena nada.">
          1 · Modelo de inferencia
        </SectionTitle>
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          <div className="xl:col-span-2">
            <Field label="Modelo registrado">
              <Select
                value={form.model_id}
                onChange={(value) => setForm({ ...form, model_id: value })}
                options={(catalog?.models || []).filter((item) => item.registered)
                  .map((item) => ({ value: item.model_id, label: `${item.model_name} · v${item.active_version}` }))}
              />
            </Field>
          </div>
          <div className="flex items-end">
            <button
              className="btn-ghost w-full justify-center"
              onClick={() => register(catalog?.auto_selection?.experiment_id)}
              disabled={!catalog?.auto_selection}
            >
              Registrar recomendado
            </button>
          </div>
          <div className="flex items-end text-[11px] text-slate-500">
            {catalog?.auto_selection ? `Recomendado: ${catalog.auto_selection.code}` : 'Sin modelo recomendado'}
          </div>
        </div>

        {catalog?.models?.length ? (
          <div className="mt-3 space-y-2">
            {catalog.models.map((item) => (
              <div key={item.experiment_id} className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-200 p-2 text-[11px]">
                <Badge tone={item.registered ? 'green' : 'slate'}>{item.registered ? `v${item.active_version}` : 'no registrado'}</Badge>
                <span className="font-semibold text-brand-900">{item.model_name}</span>
                <span className="text-slate-500">{item.code}</span>
                <span>F1 {item.metrics.f1_macro ?? '—'}</span>
                <span>Balanced {item.metrics.balanced_accuracy ?? '—'}</span>
                <span>ECE {item.calibration?.ece?.ece ?? '—'}</span>
                <span>{item.checkpoints} checkpoints</span>
                {item.recommended ? <Badge tone="blue">recomendado F3</Badge> : null}
                {!item.registered ? (
                  <button className="ml-auto font-semibold text-brand-700 hover:underline" onClick={() => register(item.experiment_id)}>
                    Registrar
                  </button>
                ) : null}
              </div>
            ))}
          </div>
        ) : <EmptyState message="No hay modelos evaluados" hint="Ejecute un entrenamiento y una evaluación primero." />}
      </Card>

      <Card className="mb-4">
        <SectionTitle hint="La imagen se valida antes de predecir: formato, integridad y dimensiones.">
          2 · Caso a evaluar
        </SectionTitle>
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <label className="btn-ghost cursor-pointer">
            <Upload className="h-4 w-4" /> Cargar imagen
            <input type="file" accept="image/png,image/jpeg,image/tiff" className="hidden" onChange={uploadFile} />
          </label>
          {uploaded ? (
            <span className="text-[11px] text-slate-600">
              Cargada: {uploaded.metadata.format} · {uploaded.metadata.width}×{uploaded.metadata.height} px ·
              SHA {uploaded.metadata.sha256.slice(0, 12)}
            </span>
          ) : <span className="text-[11px] text-slate-500">o seleccione una imagen del dataset</span>}
        </div>

        {images.length ? (
          <div className="grid grid-cols-3 gap-2 sm:grid-cols-6 lg:grid-cols-9">
            {images.map((item) => (
              <button
                key={item.id}
                onClick={() => { setSelectedImage(item); setUploaded(null) }}
                className={`overflow-hidden rounded-lg border transition ${
                  selectedImage?.id === item.id ? 'border-brand-500 ring-2 ring-brand-300' : 'border-slate-200 hover:border-brand-300'
                }`}
              >
                <img src={item.thumbnail || item.stored_path} alt={item.uid} className="h-16 w-full object-cover" />
                <p className="truncate p-1 font-mono text-[9px] text-slate-500">{item.uid}</p>
              </button>
            ))}
          </div>
        ) : null}

        <div className="mt-3 grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          <Field label="ID de lote"><input className="input" value={form.plot_id} onChange={(event) => setForm({ ...form, plot_id: event.target.value })} /></Field>
          <Field label="Latitud"><input className="input" value={form.latitude} onChange={(event) => setForm({ ...form, latitude: event.target.value })} /></Field>
          <Field label="Longitud"><input className="input" value={form.longitude} onChange={(event) => setForm({ ...form, longitude: event.target.value })} /></Field>
          <Field label="Área (ha)"><input className="input" value={form.area_ha} onChange={(event) => setForm({ ...form, area_ha: event.target.value })} /></Field>
          <Field label="Cerca de zona sensible">
            <Select
              value={form.near_sensitive}
              onChange={(value) => setForm({ ...form, near_sensitive: value })}
              options={[{ value: '', label: 'Sin dato' }, { value: 'true', label: 'Sí' }, { value: 'false', label: 'No' }]}
            />
          </Field>
          <Field label="Distancia a zona sensible (km)"><input className="input" value={form.sensitive_distance_km} onChange={(event) => setForm({ ...form, sensitive_distance_km: event.target.value })} /></Field>
          <Field label="Sensor"><input className="input" value={form.sensor} onChange={(event) => setForm({ ...form, sensor: event.target.value })} /></Field>
          <Field label="Fecha de captura"><input type="date" className="input" value={form.capture_date} onChange={(event) => setForm({ ...form, capture_date: event.target.value })} /></Field>
        </div>

        <div className="mt-3 flex justify-end">
          <button className="btn-primary" onClick={run} disabled={running}>
            {running ? <Spinner /> : <Play className="h-4 w-4" />} Ejecutar inferencia
          </button>
        </div>
      </Card>

      {result ? (
        <Card className="mb-4">
          <SectionTitle hint="Resultado de esta inferencia. La severidad se explica por separado del modelo.">
            3 · Resultado
          </SectionTitle>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Stat label="Clase predicha" value={result.prediction.predicted_class} hint={`p = ${result.prediction.probability}`} tone="brand" />
            <Stat label="Probabilidad calibrada" value={result.prediction.calibrated_probability} hint={result.prediction.confidence_label} />
            <Stat label="Severidad" value={result.severity?.label ?? 'no determinada'} hint={`puntuación ${result.severity?.score ?? '—'}`} tone={result.severity?.level >= 3 ? 'amber' : 'brand'} />
            <Stat label="OOD" value={result.ood?.is_ood ? 'fuera de distribución' : 'dentro'} hint={`distancia ${result.ood?.distance}`} />
          </div>
          {result.uncertainty?.high_uncertainty ? (
            <Callout tone="warning" title="Incertidumbre elevada">El caso requiere revisión humana antes de usarse como evidencia.</Callout>
          ) : null}
          <div className="mt-3 flex flex-wrap gap-2">
            <Link className="btn-primary" to={`/inferencia/${result.id}`}>Abrir ficha completa</Link>
            <Link className="btn-ghost" to="/inferencia/panel">Ver dashboard</Link>
          </div>
        </Card>
      ) : null}

      <Callout tone="warning" title="Alcance de la inferencia">
        La predicción describe la apariencia visual de la imagen con un modelo aprobado. No acredita
        deforestación, incumplimiento normativo ni irregularidad de trazabilidad: la severidad es una
        escala propuesta y la decisión final corresponde al especialista.
      </Callout>
    </div>
  )
}
