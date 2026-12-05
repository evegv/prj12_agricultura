import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  ArrowLeft,
  Download,
  Grid3x3,
  Layers,
  RefreshCw,
  ScrollText,
  ShieldAlert,
  Sparkles,
  Target,
  Upload,
} from 'lucide-react'
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, downloadBlob } from '../../lib/api'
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
  Tabs,
  useToast,
} from '../../components/ui'

const SERIES = { deletion: '#b45309', insertion: '#2d6a4f' }
const TOOLTIP = { contentStyle: { borderRadius: 10, border: '1px solid #d8e2dc', fontSize: 12 } }

export default function XaiViewer() {
  const { id } = useParams()
  const toast = useToast()
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [tab, setTab] = useState('mapas')
  const [references, setReferences] = useState([])
  const [referenceId, setReferenceId] = useState('')
  const [locating, setLocating] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [maskValue, setMaskValue] = useState(80)
  const [regenerating, setRegenerating] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [detail, refs] = await Promise.all([api.get(`/xai/explanations/${id}`), api.get('/xai/reference-masks')])
      setData(detail)
      setReferences(refs.items)
      setMaskValue(detail.mask?.threshold_method === 'percentile' ? 80 : detail.mask?.threshold || 80)
      const match = refs.items.find((item) => item.image_uid === detail.image_uid)
      if (match) setReferenceId(match.id)
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar la explicación')
    } finally {
      setLoading(false)
    }
  }, [id, toast])

  useEffect(() => { load() }, [load])

  const curve = useMemo(() => {
    if (!data?.quality) return []
    const deletion = data.quality.deletion_curve || []
    const insertion = data.quality.insertion_curve || []
    return deletion.map((point, index) => ({
      fraction: point.fraction,
      borrado: point.probability,
      inserción: insertion[index]?.probability,
    }))
  }, [data])

  const evaluate = async () => {
    if (!referenceId) return
    setLocating(true)
    try {
      const result = await api.post(`/xai/reference-masks/${referenceId}/evaluate/${id}`)
      toast.success(`IoU ${result.metrics.iou} · Dice ${result.metrics.dice}`)
      await load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo evaluar la localización')
    } finally {
      setLocating(false)
    }
  }

  const uploadReference = async (event) => {
    const file = event.target.files?.[0]
    if (!file || !data) return
    setUploading(true)
    try {
      const form = new FormData()
      form.append('file', file)
      form.append('image_uid', data.image_uid)
      form.append('name', file.name)
      form.append('notes', 'Máscara importada desde la interfaz')
      await api.request('/xai/reference-masks', { method: 'POST', formData: form })
      toast.success('Máscara de referencia importada')
      await load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo importar la máscara')
    } finally {
      setUploading(false)
    }
  }

  const regenerate = async () => {
    setRegenerating(true)
    try {
      const created = await api.post('/xai/explanations', {
        experiment_id: data.experiment_id,
        image_uid: data.image_uid,
        method: data.method,
        layer: data.layer,
        mask_method: 'percentile',
        mask_value: Number(maskValue),
        with_quality: true,
        with_attention: true,
      })
      toast.success('Nueva explicación generada')
      window.location.href = `/xai/${created.id}`
    } catch (err) {
      toast.error(err.detail || 'No se pudo regenerar')
    } finally {
      setRegenerating(false)
    }
  }

  const download = async (format) => {
    try {
      const blob = await api.blob(`/xai/reports?scope=explanation&target_id=${id}&format=${format}`)
      await downloadBlob(blob, `explicacion-${id}.${format}`)
      toast.success(`Reporte ${format.toUpperCase()} descargado`)
    } catch (err) {
      toast.error(err.detail || 'No se pudo generar el reporte')
    }
  }

  if (loading && !data) {
    return <div className="flex items-center justify-center gap-2 py-20 text-sm text-slate-500"><Spinner /> Cargando explicación…</div>
  }
  if (!data) return <EmptyState message="Explicación no encontrada" />

  const quality = data.quality || {}
  const hasReference = quality.localization_status === 'con_referencia'

  return (
    <div>
      <PageHeader
        icon={Sparkles}
        title={`${data.code} · ${data.method_label}`}
        subtitle={`Experimento ${data.experiment_id} · ${data.model_code} · imagen ${data.image_uid} · fold ${data.fold} · capa ${data.layer}`}
        actions={
          <>
            <Link className="btn-ghost" to="/xai"><ArrowLeft className="h-4 w-4" /> Volver</Link>
            <button className="btn-ghost" onClick={() => download('csv')}><Download className="h-4 w-4" /> CSV</button>
            <button className="btn-ghost" onClick={() => download('json')}><Download className="h-4 w-4" /> JSON</button>
            <button className="btn-primary" onClick={() => download('pdf')}><Download className="h-4 w-4" /> PDF</button>
          </>
        }
      />

      <div className="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <Stat label="Predicción" value={data.predicted_class} hint={`real: ${data.real_class}`} tone={data.correct ? 'brand' : 'amber'} />
        <Stat label="Confianza" value={`${(data.confidence * 100).toFixed(1)} %`} />
        <Stat label="Fidelidad" value={quality.faithfulness ?? '—'} hint="inserción − borrado" tone={quality.faithfulness > 0 ? 'brand' : 'amber'} />
        <Stat label="Estabilidad" value={quality.stability ?? '—'} hint="Spearman con ruido" />
        <Stat label="IoU" value={hasReference ? quality.localization_iou : 'N/A'} hint={hasReference ? `Dice ${quality.localization_dice}` : 'sin referencia'} />
      </div>

      <Tabs
        tabs={[
          { value: 'mapas', label: 'Mapas' },
          { value: 'mascaras', label: 'Máscaras' },
          { value: 'calidad', label: 'Calidad' },
          { value: 'informe', label: 'Informe' },
        ]}
        active={tab}
        onChange={setTab}
      />

      {tab === 'mapas' ? (
        <div className="space-y-4">
          <Card>
            <SectionTitle hint="Grad-CAM++ sobre la capa indicada; la escala va de verde claro a rojo intenso.">
              <span className="inline-flex items-center gap-1"><Target className="h-4 w-4" /> Mapa de atribución</span>
            </SectionTitle>
            <div className="grid gap-3 md:grid-cols-3">
              <figure className="rounded-xl border border-slate-200 p-2">
                <img src={data.original_path} alt="original" className="w-full rounded-lg" />
                <figcaption className="mt-1 text-center text-[11px] text-slate-500">Imagen original</figcaption>
              </figure>
              <figure className="rounded-xl border border-slate-200 p-2">
                <img src={data.gradcam?.heatmap_path} alt="gradcam" className="w-full rounded-lg" />
                <figcaption className="mt-1 text-center text-[11px] text-slate-500">Grad-CAM++ ({data.gradcam?.algorithm})</figcaption>
              </figure>
              <figure className="rounded-xl border border-slate-200 p-2">
                <img src={data.overlay_path} alt="superposición" className="w-full rounded-lg" />
                <figcaption className="mt-1 text-center text-[11px] text-slate-500">Superposición</figcaption>
              </figure>
            </div>
            <div className="mt-2 grid gap-1 text-[11px] text-slate-600 sm:grid-cols-4">
              <p>capa: <strong>{data.gradcam?.layer}</strong></p>
              <p>entropía: <strong>{data.gradcam?.entropy}</strong></p>
              <p>media: <strong>{data.gradcam?.mean}</strong></p>
              <p>máx: <strong>{data.gradcam?.max}</strong></p>
            </div>
          </Card>

          <Card>
            <SectionTitle hint={data.attention?.kind === 'se_channel' ? 'Atención por canal (SE): indica canales amplificados, no regiones.' : 'Atención espacial del transformer.'}>
              <span className="inline-flex items-center gap-1"><Layers className="h-4 w-4" /> Mapa de atención</span>
            </SectionTitle>
            {data.attention ? (
              <>
                <figure className="rounded-xl border border-slate-200 p-2">
                  <img src={data.attention.path} alt="atención" className="mx-auto max-h-80 rounded-lg" />
                  <figcaption className="mt-1 text-center text-[11px] text-slate-500">
                    {data.attention.kind === 'se_channel' ? 'Pesos de atención por canal (bloques SE)' : 'Attention rollout'}
                  </figcaption>
                </figure>
                {data.attention.kind === 'se_channel' ? (
                  <div className="mt-2 text-[11px] text-slate-600">
                    <p>{data.attention.stats?.note}</p>
                    <p className="mt-1">
                      Capas SE: <strong>{data.attention.stats?.layers}</strong> · canales por capa:{' '}
                      <strong>{data.attention.stats?.channels}</strong> · entropía{' '}
                      <strong>{data.attention.stats?.entropy}</strong>
                    </p>
                    <div className="mt-2 max-h-40 overflow-auto">
                      <table className="min-w-full text-[10px]">
                        <thead className="bg-slate-50">
                          <tr><th className="th">Bloque SE</th><th className="th text-right">Canales activos</th><th className="th text-right">Total</th><th className="th text-right">Media</th></tr>
                        </thead>
                        <tbody>
                          {(data.attention.stats?.detail || []).map((row) => (
                            <tr key={row.layer} className="border-t border-slate-100">
                              <td className="td font-mono">{row.layer}</td>
                              <td className="td text-right tabular-nums">{row.active_channels}</td>
                              <td className="td text-right tabular-nums">{row.total_channels}</td>
                              <td className="td text-right tabular-nums">{row.stats?.mean}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                ) : (
                  <p className="mt-2 text-[11px] text-slate-600">{data.attention.stats?.note}</p>
                )}
              </>
            ) : (
              <Callout tone="info" title="Sin mapa de atención">
                La arquitectura no expone mecanismos de atención identificables. No se genera un mapa de atención
                para no fabricar evidencia.
              </Callout>
            )}
          </Card>

          <Card>
            <SectionTitle hint="Participación de cada zona en el mapa de atribución.">
              <span className="inline-flex items-center gap-1"><Grid3x3 className="h-4 w-4" /> Regiones</span>
            </SectionTitle>
            <div className="flex flex-wrap gap-2">
              {(data.regions || []).length ? (
                (data.regions || []).map((row) => (
                  <span key={row.region} className="rounded-lg border border-slate-200 px-2 py-1 text-[11px]">
                    <strong>{row.region}</strong> · {(row.share * 100).toFixed(1)} % · máx {row.max}
                  </span>
                ))
              ) : (
                <span className="text-[11px] text-slate-500">Sin regiones calculadas.</span>
              )}
            </div>
          </Card>
        </div>
      ) : null}

      {tab === 'mascaras' ? (
        <div className="space-y-4">
          <Card>
            <div className="flex flex-wrap items-end gap-3">
              <div className="w-40">
                <Field label="Umbral (percentil)">
                  <input className="input" type="number" min="50" max="99" value={maskValue} onChange={(event) => setMaskValue(event.target.value)} />
                </Field>
              </div>
              <button className="btn-ghost mb-0.5" onClick={regenerate} disabled={regenerating}>
                {regenerating ? <Spinner /> : <RefreshCw className="h-4 w-4" />} Regenerar con este umbral
              </button>
              <p className="pb-2 text-[11px] text-slate-500">
                Configuración actual: {data.mask?.threshold_method} = {data.mask?.threshold} · sigma {data.mask?.smoothing_sigma} ·
                área {((data.mask?.area_ratio || 0) * 100).toFixed(1)} % · {data.mask?.components} componentes
              </p>
            </div>
            <div className="mt-3 grid gap-3 md:grid-cols-3">
              <figure className="rounded-xl border border-slate-200 p-2">
                <img src={data.mask?.path} alt="máscara" className="w-full rounded-lg" />
                <figcaption className="mt-1 text-center text-[11px] text-slate-500">Máscara de atribución</figcaption>
              </figure>
              <figure className="rounded-xl border border-slate-200 p-2">
                <img src={data.mask?.overlay_path} alt="máscara sobre imagen" className="w-full rounded-lg" />
                <figcaption className="mt-1 text-center text-[11px] text-slate-500">Máscara sobre la imagen</figcaption>
              </figure>
              <div className="rounded-xl border border-dashed border-slate-300 p-3 text-[11px] text-slate-600">
                <p className="font-semibold text-brand-900">Máscara de predicción</p>
                <p className="mt-1">{data.prediction_mask?.note}</p>
                <Badge tone="slate">no disponible</Badge>
              </div>
            </div>
          </Card>

          <Card>
            <SectionTitle hint="Solo con máscara de referencia se calculan IoU y Dice.">
              <span className="inline-flex items-center gap-1"><Upload className="h-4 w-4" /> Máscaras de referencia</span>
            </SectionTitle>
            {references.length ? (
              <div className="flex flex-wrap items-end gap-3">
                <div className="min-w-[260px]">
                  <Field label="Máscara disponible para esta imagen">
                    <Select
                      value={referenceId}
                      onChange={setReferenceId}
                      options={references.map((item) => ({ value: item.id, label: `${item.name} (${item.width}×${item.height})` }))}
                    />
                  </Field>
                </div>
                <button className="btn-primary mb-0.5" onClick={evaluate} disabled={locating || !referenceId}>
                  {locating ? <Spinner /> : <Target className="h-4 w-4" />} Calcular IoU/Dice
                </button>
                <label className="btn-ghost mb-0.5 cursor-pointer">
                  {uploading ? <Spinner /> : <Upload className="h-4 w-4" />} Importar otra
                  <input type="file" accept="image/png,image/tiff" className="hidden" onChange={uploadReference} />
                </label>
              </div>
            ) : (
              <div className="space-y-2">
                <Callout tone="warning" title="Sin máscaras de referencia">
                  No hay ninguna máscara importada, por lo que IoU y Dice no se calculan. Importe una anotación para
                  habilitar la comparación.
                </Callout>
                <label className="btn-ghost inline-flex cursor-pointer">
                  {uploading ? <Spinner /> : <Upload className="h-4 w-4" />} Importar máscara
                  <input type="file" accept="image/png,image/tiff" className="hidden" onChange={uploadReference} />
                </label>
              </div>
            )}
            {hasReference ? (
              <div className="mt-3 grid gap-2 sm:grid-cols-4">
                <Stat label="IoU" value={quality.localization_iou} />
                <Stat label="Dice" value={quality.localization_dice} />
                <Stat label="Precisión" value={quality.precision} />
                <Stat label="Recall" value={quality.recall} />
              </div>
            ) : (
              <p className="mt-3 text-[11px] text-slate-500">
                Estado de localización: <strong>{quality.localization_status}</strong>. Sin referencia no se generan
                métricas de segmentación.
              </p>
            )}
          </Card>
        </div>
      ) : null}

      {tab === 'calidad' ? (
        <div className="space-y-4">
          <Card>
            <SectionTitle hint="Faithfulness = AUC de inserción − AUC de borrado. Se calcula con el modelo real en cada paso.">
              Curvas de borrado e inserción
            </SectionTitle>
            {curve.length ? (
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={curve} margin={{ top: 8, right: 16, bottom: 18, left: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                    <XAxis dataKey="fraction" tick={{ fontSize: 10 }} label={{ value: 'Fracción de píxeles', position: 'insideBottom', offset: -10, fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 10 }} domain={[0, 1]} />
                    <Tooltip {...TOOLTIP} />
                    <Line type="monotone" dataKey="borrado" stroke={SERIES.deletion} dot={false} strokeWidth={1.8} />
                    <Line type="monotone" dataKey="inserción" stroke={SERIES.insertion} dot={false} strokeWidth={1.8} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <p className="text-xs text-slate-500">Sin curvas registradas.</p>
            )}
            <div className="mt-2 grid gap-2 sm:grid-cols-3">
              <Stat label="AUC borrado" value={quality.deletion_auc} />
              <Stat label="AUC inserción" value={quality.insertion_auc} />
              <Stat label="Fidelidad" value={quality.faithfulness} tone={quality.faithfulness > 0 ? 'brand' : 'amber'} />
            </div>
          </Card>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <SectionTitle hint="Correlación de rangos entre el mapa base y mapas con ruido leve.">Estabilidad</SectionTitle>
              <div className="grid gap-2 sm:grid-cols-3">
                <Stat label="Media" value={quality.stability} />
                <Stat label="Desviación" value={quality.stability_std} />
                <Stat label="Réplicas" value={data.reproducible?.quality?.perturbations ?? '—'} />
              </div>
              <p className="mt-2 text-[11px] text-slate-600">{quality.notes}</p>
            </Card>
            <Card>
              <SectionTitle hint="Concentración de la atribución.">Dispersión</SectionTitle>
              <div className="grid gap-2 sm:grid-cols-2">
                <Stat label="Gini" value={quality.sparsity} />
                <Stat label="Área de la máscara" value={`${((data.mask?.area_ratio || 0) * 100).toFixed(1)} %`} />
              </div>
              <p className="mt-2 text-[11px] text-slate-600">
                Un Gini alto indica que la evidencia se concentra en pocas regiones; un valor bajo sugiere un mapa difuso.
              </p>
            </Card>
          </div>

          <Card>
            <SectionTitle><span className="inline-flex items-center gap-1"><ShieldAlert className="h-4 w-4" /> Advertencias</span></SectionTitle>
            {(data.warnings || []).length ? (
              <ul className="space-y-1 text-[11px] text-amber-800">
                {data.warnings.map((warning) => <li key={warning}>• {warning}</li>)}
              </ul>
            ) : (
              <p className="text-[11px] text-slate-500">Sin advertencias automáticas.</p>
            )}
          </Card>
        </div>
      ) : null}

      {tab === 'informe' ? (
        <div className="space-y-4">
          <Card>
            <SectionTitle hint="Generada con los números de esta explicación.">Interpretación automática</SectionTitle>
            <p className="text-[12px] leading-relaxed text-slate-700">{data.interpretation}</p>
          </Card>

          <Card>
            <SectionTitle><span className="inline-flex items-center gap-1"><ScrollText className="h-4 w-4" /> Reproducibilidad</span></SectionTitle>
            <div className="grid gap-1 text-[11px] text-slate-700 sm:grid-cols-2">
              {Object.entries(data.reproducible || {}).map(([key, value]) => (
                <p key={key}><strong>{key}:</strong> {typeof value === 'object' ? JSON.stringify(value) : String(value)}</p>
              ))}
            </div>
          </Card>

          <Card>
            <SectionTitle>Historial</SectionTitle>
            <table className="min-w-full text-[11px]">
              <thead className="bg-slate-50">
                <tr><th className="th">Acción</th><th className="th">Detalle</th><th className="th">Fecha</th></tr>
              </thead>
              <tbody>
                {(data.history || []).map((row, index) => (
                  <tr key={index} className="border-t border-slate-100">
                    <td className="td">{row.action}</td>
                    <td className="td">{row.detail}</td>
                    <td className="td whitespace-nowrap">{String(row.created_at || '').slice(0, 19).replace('T', ' ')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>

          <Card>
            <SectionTitle>Reportes</SectionTitle>
            <div className="flex flex-wrap gap-2">
              <button className="btn-ghost" onClick={() => download('pdf')}><Download className="h-4 w-4" /> PDF</button>
              <button className="btn-ghost" onClick={() => download('csv')}><Download className="h-4 w-4" /> CSV</button>
              <button className="btn-ghost" onClick={() => download('json')}><Download className="h-4 w-4" /> JSON</button>
            </div>
          </Card>
        </div>
      ) : null}
    </div>
  )
}
