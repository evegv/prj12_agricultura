import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Eye, Image as ImageIcon, Layers, Play, ScanEye, Sparkles } from 'lucide-react'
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
  Select,
  Spinner,
  Stat,
  useToast,
} from '../../components/ui'
import { formatNumber } from '../fase1/shared'

export default function XaiHome() {
  const toast = useToast()
  const [catalog, setCatalog] = useState(null)
  const [models, setModels] = useState([])
  const [experimentId, setExperimentId] = useState('')
  const [images, setImages] = useState([])
  const [explanations, setExplanations] = useState([])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [form, setForm] = useState({ method: 'grad_cam_plus_plus', layer: 'auto', mask_method: 'percentile', mask_value: 80, with_quality: true, with_attention: true })
  const [selectedImage, setSelectedImage] = useState(null)
  const [filterClass, setFilterClass] = useState('')
  const [generating, setGenerating] = useState(false)

  const loadCatalog = useCallback(async () => {
    setLoading(true)
    try {
      const [catalogData, list] = await Promise.all([api.get('/xai/catalog'), api.get('/xai/explanations', { page_size: 12 })])
      setCatalog(catalogData)
      setModels(catalogData.models)
      setExplanations(list.items)
      if (!experimentId && catalogData.models.length) setExperimentId(catalogData.models[0].experiment_id)
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar el módulo XAI')
    } finally {
      setLoading(false)
    }
  }, [toast])

  useEffect(() => { loadCatalog() }, [loadCatalog])

  const loadImages = useCallback(async () => {
    if (!experimentId) return
    try {
      const data = await api.get('/xai/images', { experiment_id: experimentId, limit: 60, real_class: filterClass || undefined })
      setImages(data.items)
    } catch (err) {
      toast.error(err.detail || 'No se pudieron cargar las imágenes')
    }
  }, [experimentId, filterClass, toast])

  useEffect(() => { loadImages() }, [loadImages])

  const model = models.find((item) => item.experiment_id === Number(experimentId))

  const generate = async () => {
    if (!selectedImage) return
    setGenerating(true)
    try {
      const data = await api.post('/xai/explanations', {
        experiment_id: Number(experimentId),
        image_uid: selectedImage.image_uid,
        method: form.method,
        layer: form.layer,
        mask_method: form.mask_method,
        mask_value: Number(form.mask_value),
        with_quality: form.with_quality,
        with_attention: form.with_attention,
      })
      toast.success(`Explicación ${data.code} generada`)
      setSelectedImage(null)
      await loadCatalog()
      setBusy(false)
    } catch (err) {
      toast.error(err.detail || 'No se pudo generar la explicación')
    } finally {
      setGenerating(false)
    }
  }

  return (
    <div>
      <PageHeader
        icon={Sparkles}
        title="Explicabilidad e interpretabilidad"
        subtitle="Módulos 01 a 03 · Selección de modelos, Grad-CAM++ real, mapas de atención y máscaras con métricas de calidad."
        actions={
          <>
            <Link className="btn-ghost" to="/xai/panel"><Eye className="h-4 w-4" /> Dashboard XAI</Link>
            <button className="btn-ghost" onClick={loadCatalog}>Actualizar</button>
          </>
        }
      />

      {loading && !models.length ? (
        <div className="flex items-center justify-center gap-2 py-20 text-sm text-slate-500"><Spinner /> Cargando modelos…</div>
      ) : (
        <>
          <Card className="mb-4">
            <SectionTitle hint="Solo se ofrecen modelos con checkpoints de la Fase 2. Los métodos de atención se habilitan si la arquitectura los expone.">
              1 · Modelo y método
            </SectionTitle>
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
              <Field label="Modelo entrenado">
                <Select
                  value={experimentId}
                  onChange={(value) => { setExperimentId(Number(value)); setSelectedImage(null) }}
                  options={models.map((item) => ({ value: item.experiment_id, label: `${item.model_name} · ${item.code}` }))}
                />
              </Field>
              <Field label="Método">
                <Select
                  value={form.method}
                  onChange={(value) => setForm({ ...form, method: value })}
                  options={(catalog?.methods || []).filter((item) =>
                    item.value === 'grad_cam_plus_plus'
                    || (model?.attention_kind === 'vit' && item.value.startsWith('attention_'))
                    || (model?.attention_kind === 'se' && item.value === 'attention_rollout')
                  ).map((item) => ({ value: item.value, label: item.label }))}
                />
              </Field>
              <Field label="Umbral de la máscara" hint="Percentil sobre el mapa">
                <input className="input" type="number" min="50" max="99" value={form.mask_value} onChange={(event) => setForm({ ...form, mask_value: event.target.value })} />
              </Field>
              <div className="flex items-end gap-2">
                <label className="flex items-center gap-2 pb-2 text-xs text-slate-700">
                  <input type="checkbox" checked={form.with_quality} onChange={(event) => setForm({ ...form, with_quality: event.target.checked })} />
                  Calidad
                </label>
                <label className="flex items-center gap-2 pb-2 text-xs text-slate-700">
                  <input type="checkbox" checked={form.with_attention} onChange={(event) => setForm({ ...form, with_attention: event.target.checked })} />
                  Atención
                </label>
              </div>
            </div>

            {model ? (
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <Badge tone="blue">{model.model_name}</Badge>
                <Badge tone={model.attention_kind ? 'green' : 'slate'}>
                  {model.attention_kind ? model.attention_label : 'sin atención'}
                </Badge>
                <Badge tone="slate">{model.checkpoints} checkpoints</Badge>
                <Badge tone="amber">{model.explanations} explicaciones previas</Badge>
                <span className="text-[11px] text-slate-500">Dataset {model.dataset_code}</span>
              </div>
            ) : null}

            {model && !model.attention_kind ? (
              <Callout tone="warning" title="Sin mapas de atención">
                Esta arquitectura no expone mecanismos de atención identificables. El módulo genera Grad-CAM++
                y declara la ausencia de atención en lugar de fabricar un mapa.
              </Callout>
            ) : null}
          </Card>

          <Card className="mb-4">
            <SectionTitle hint="Pulse una imagen para seleccionarla y generar su explicación.">
              <span className="inline-flex items-center gap-1"><ImageIcon className="h-4 w-4" /> 2 · Imágenes del experimento</span>
            </SectionTitle>
            <div className="mb-2 flex flex-wrap items-end gap-3">
              <div className="min-w-[220px]">
                <Field label="Filtrar por clase real">
                  <Select
                    value={filterClass}
                    onChange={setFilterClass}
                    options={[{ value: '', label: 'Todas las clases' }, ...Array.from(new Set(images.map((item) => item.real))).map((value) => ({ value, label: value }))]}
                  />
                </Field>
              </div>
              <span className="pb-2 text-[11px] text-slate-500">{images.length} imágenes visibles · {images.filter((item) => item.explained).length} ya explicadas</span>
            </div>
            {!images.length ? (
              <EmptyState message="Sin imágenes" hint="Seleccione un experimento con predicciones." />
            ) : (
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-6">
                {images.map((item) => (
                  <button
                    key={item.image_uid}
                    onClick={() => { setSelectedImage(item); setBusy(true) }}
                    className={`group overflow-hidden rounded-xl border text-left transition ${
                      selectedImage?.image_uid === item.image_uid ? 'border-brand-500 ring-2 ring-brand-300' : 'border-slate-200 hover:border-brand-300'
                    }`}
                  >
                    <img src={item.thumbnail_path || item.stored_path} alt={item.image_uid} className="h-24 w-full object-cover" />
                    <div className="space-y-0.5 p-1.5">
                      <p className="truncate font-mono text-[10px] text-slate-500">{item.image_uid}</p>
                      <p className="truncate text-[10px] text-slate-700">{item.real} → {item.predicted}</p>
                      <div className="flex items-center gap-1">
                        <Badge tone={item.correct ? 'green' : 'red'}>{item.correct ? 'acierto' : 'error'}</Badge>
                        {item.explained ? <Badge tone="blue">explicada</Badge> : null}
                      </div>
                    </div>
                  </button>
                ))}
              </div>
            )}
          </Card>

          <Card className="mb-4">
            <SectionTitle hint="La generación tarda entre 2 y 4 segundos: incluye Grad-CAM++, máscara y métricas de calidad.">
              3 · Explicaciones recientes
            </SectionTitle>
            {!explanations.length ? (
              <p className="text-xs text-slate-500">Todavía no hay explicaciones.</p>
            ) : (
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {explanations.map((item) => (
                  <Link key={item.id} to={`/xai/${item.id}`} className="overflow-hidden rounded-xl border border-slate-200 transition hover:border-brand-400">
                    <img src={item.overlay_path} alt={item.image_uid} className="h-32 w-full object-cover" />
                    <div className="space-y-0.5 p-2 text-[10px] text-slate-600">
                      <p className="font-mono">{item.image_uid}</p>
                      <p>{item.method_label} · capa {item.layer}</p>
                      <p>{item.real_class} → {item.predicted_class}</p>
                      <p>fidelidad {item.faithfulness ?? '—'} · estabilidad {item.stability ?? '—'}</p>
                    </div>
                  </Link>
                ))}
              </div>
            )}
          </Card>

          <Callout tone="warning" title="Qué significa una explicación">
            Los mapas describen qué regiones influyen en la respuesta del modelo. No demuestran causalidad ni la
            existencia de un riesgo ambiental, y una coincidencia entre modelos no valida su corrección.
          </Callout>
        </>
      )}

      <Modal open={Boolean(selectedImage) && busy} onClose={() => { setSelectedImage(null); setBusy(false) }} title="Generar explicación" size="lg">
        {selectedImage ? (
          <div className="space-y-3">
            <div className="flex items-center gap-3">
              <img src={selectedImage.thumbnail_path || selectedImage.stored_path} alt={selectedImage.image_uid} className="h-24 w-24 rounded-lg object-cover" />
              <div className="text-xs text-slate-700">
                <p className="font-mono">{selectedImage.image_uid}</p>
                <p>Clase real: <strong>{selectedImage.real}</strong></p>
                <p>Predicción: <strong>{selectedImage.predicted}</strong> ({(selectedImage.confidence * 100).toFixed(1)} %)</p>
                <p>Fold {selectedImage.fold}</p>
              </div>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Capa objetivo" hint="Automática = última capa con resolución útil">
                <Select
                  value={form.layer}
                  onChange={(value) => setForm({ ...form, layer: value })}
                  options={[{ value: 'auto', label: 'Automática' }]}
                />
              </Field>
              <Field label="Umbral de la máscara">
                <input className="input" type="number" min="50" max="99" value={form.mask_value} onChange={(event) => setForm({ ...form, mask_value: event.target.value })} />
              </Field>
            </div>
            <div className="flex justify-end gap-2">
              <button className="btn-ghost" onClick={() => { setSelectedImage(null); setBusy(false) }}>Cancelar</button>
              <button className="btn-primary" onClick={generate} disabled={generating}>
                {generating ? <Spinner /> : <Play className="h-4 w-4" />} Generar
              </button>
            </div>
          </div>
        ) : null}
      </Modal>
    </div>
  )
}
