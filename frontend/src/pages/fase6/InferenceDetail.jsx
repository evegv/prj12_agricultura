import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  ArrowLeft,
  CheckCircle2,
  Download,
  Eye,
  FileText,
  ShieldAlert,
  Sparkles,
  Waves,
} from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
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

const LEVEL_COLORS = { 0: '#2d6a4f', 1: '#58a377', 2: '#d69e2e', 3: '#c97b4a', 4: '#9b2c2c' }
const TOOLTIP = { contentStyle: { borderRadius: 10, border: '1px solid #d8e2dc', fontSize: 12 } }
const STATES = [
  { value: 'pendiente', label: 'Pendiente de revisión' },
  { value: 'confirmado', label: 'Confirmado' },
  { value: 'no_confirmado', label: 'No confirmado' },
  { value: 'requiere_informacion', label: 'Requiere información adicional' },
]

export default function InferenceDetail() {
  const { id } = useParams()
  const toast = useToast()
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [tab, setTab] = useState('prediccion')
  const [busy, setBusy] = useState(false)
  const [observations, setObservations] = useState('')
  const [state, setState] = useState('pendiente')

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const detail = await api.get(`/inference/${id}`)
      setData(detail)
      setState(detail.validation?.state || 'pendiente')
      setObservations(detail.validation?.observations || '')
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar la inferencia')
    } finally {
      setLoading(false)
    }
  }, [id, toast])

  useEffect(() => { load() }, [load])

  const runRobustness = async () => {
    setBusy(true)
    try {
      const result = await api.post(`/inference/${id}/robustness`, {})
      toast.success(`${result.tests.length} perturbaciones · inestabilidad ${result.summary.unstable_rate}`)
      await load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo ejecutar la prueba')
    } finally {
      setBusy(false)
    }
  }

  const saveValidation = async () => {
    setBusy(true)
    try {
      await api.post(`/inference/${id}/validate`, { state, observations })
      toast.success('Validación registrada')
      await load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo guardar la validación')
    } finally {
      setBusy(false)
    }
  }

  const downloadPdf = async () => {
    try {
      const blob = await api.blob(`/inference/${id}/report`)
      await downloadBlob(blob, `ficha-${data.code}.pdf`)
      toast.success('Ficha descargada')
    } catch (err) {
      toast.error(err.detail || 'No se pudo generar la ficha')
    }
  }

  if (loading && !data) {
    return <div className="flex items-center justify-center gap-2 py-20 text-sm text-slate-500"><Spinner /> Cargando ficha…</div>
  }
  if (!data) return <EmptyState message="Inferencia no encontrada" />

  const severity = data.severity || {}
  const prediction = data.prediction || {}
  const chart = (prediction.probabilities || []).map((row) => ({
    clase: row.class_name,
    probabilidad: row.probability,
    calibrada: row.calibrated,
    predicha: row.class_name === prediction.predicted_class,
  }))
  const level = severity.level

  return (
    <div>
      <PageHeader
        icon={ScanLineIcon}
        title={`${data.code} · ${prediction.predicted_class}`}
        subtitle={`${data.model.name} v${data.model.version} · ${String(data.created_at).slice(0, 19).replace('T', ' ')} · ${data.elapsed_ms} ms`}
        actions={
          <>
            <Link className="btn-ghost" to="/inferencia"><ArrowLeft className="h-4 w-4" /> Volver</Link>
            <button className="btn-ghost" onClick={downloadPdf}><Download className="h-4 w-4" /> Ficha PDF</button>
          </>
        }
      />

      <div className="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <Stat label="Clase predicha" value={prediction.predicted_class} hint={`p = ${prediction.probability}`} tone="brand" />
        <Stat label="Calibrada" value={prediction.calibrated_probability} hint={prediction.confidence_label} />
        <Stat label="Severidad" value={severity.label ?? 'no determinada'} hint={`puntuación ${severity.score ?? '—'}`} tone={level >= 3 ? 'amber' : 'brand'} />
        <Stat label="Incertidumbre" value={data.uncertainty?.normalized_entropy} hint={data.uncertainty?.high_uncertainty ? 'elevada' : 'normal'} tone={data.uncertainty?.high_uncertainty ? 'amber' : 'brand'} />
        <Stat label="OOD" value={data.ood?.is_ood ? 'fuera' : 'dentro'} hint={`d = ${data.ood?.distance} / ${data.ood?.threshold}`} tone={data.ood?.is_ood ? 'amber' : 'brand'} />
      </div>

      <Tabs
        tabs={[
          { value: 'prediccion', label: 'Predicción' },
          { value: 'severidad', label: 'Severidad' },
          { value: 'xai', label: 'Explicabilidad' },
          { value: 'robustez', label: 'Robustez' },
          { value: 'validacion', label: 'Validación' },
        ]}
        active={tab}
        onChange={setTab}
      />

      {tab === 'prediccion' ? (
        <div className="space-y-4">
          <Card>
            <SectionTitle hint="Probabilidad del modelo y probabilidad calibrada por clase.">Distribución de probabilidades</SectionTitle>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chart} margin={{ top: 8, right: 12, bottom: 30, left: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                  <XAxis dataKey="clase" tick={{ fontSize: 9 }} interval={0} angle={-15} textAnchor="end" height={50} />
                  <YAxis tick={{ fontSize: 10 }} domain={[0, 1]} />
                  <Tooltip {...TOOLTIP} />
                  <ReferenceLine y={0.5} stroke="#9ca3af" strokeDasharray="4 4" />
                  <Bar dataKey="probabilidad" name="Probabilidad" radius={[5, 5, 0, 0]}>
                    {chart.map((row) => <Cell key={row.clase} fill={row.predicha ? '#1a3d2b' : '#a7c9b5'} />)}
                  </Bar>
                  <Bar dataKey="calibrada" name="Calibrada" radius={[5, 5, 0, 0]} fill="#c97b4a" opacity={0.75} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Card>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <SectionTitle><span className="inline-flex items-center gap-1"><Waves className="h-4 w-4" /> Incertidumbre</span></SectionTitle>
              <div className="grid gap-2 sm:grid-cols-2">
                <Stat label="Entropía" value={data.uncertainty?.entropy} />
                <Stat label="Entropía normalizada" value={data.uncertainty?.normalized_entropy} />
                <Stat label="Margen" value={data.uncertainty?.margin} />
                <Stat label="MC Dropout (σ máx)" value={data.uncertainty?.mc_std ?? '—'} hint={`${data.uncertainty?.mc_samples ?? 0} pasadas`} />
              </div>
              {data.uncertainty?.conformal_set?.length ? (
                <p className="mt-2 text-[11px] text-slate-600">
                  Conjunto conformal al 90 %: {data.uncertainty.conformal_set.join(', ')}
                </p>
              ) : null}
              <p className="mt-2 text-[10px] text-slate-500">{data.uncertainty?.notes}</p>
            </Card>

            <Card>
              <SectionTitle><span className="inline-flex items-center gap-1"><ShieldAlert className="h-4 w-4" /> Fuera de distribución</span></SectionTitle>
              <div className="grid gap-2 sm:grid-cols-2">
                <Stat label="Distancia" value={data.ood?.distance} />
                <Stat label="Umbral" value={data.ood?.threshold} />
                <Stat label="Referencia" value={`${data.ood?.reference_size} imágenes`} />
                <Stat label="Método" value="Mahalanobis" />
              </div>
              <p className="mt-2 text-[11px] text-slate-600">{data.ood?.notes}</p>
            </Card>
          </div>

          <Card>
            <SectionTitle>Modelo y caso</SectionTitle>
            <div className="grid gap-2 text-[11px] text-slate-700 sm:grid-cols-2">
              <p><strong>Modelo:</strong> {data.model.name} ({data.model.architecture}) v{data.model.version}</p>
              <p><strong>Checkpoint:</strong> <span className="font-mono text-[10px]">{data.model.checkpoint}</span></p>
              <p><strong>Lote:</strong> {data.case.plot_id ?? 'no declarado'}</p>
              <p><strong>Coordenadas:</strong> {data.case.georeferenced ? `${data.case.latitude}, ${data.case.longitude}` : 'no disponibles'}</p>
              <p><strong>Área:</strong> {data.case.area_ha ?? '—'} ha</p>
              <p><strong>Sensor:</strong> {data.case.sensor || '—'}</p>
              <p><strong>CRS:</strong> {data.case.crs || '—'}</p>
              <p><strong>Fecha de captura:</strong> {data.case.capture_date ? String(data.case.capture_date).slice(0, 10) : 'no declarada'}</p>
            </div>
          </Card>
        </div>
      ) : null}

      {tab === 'severidad' ? (
        <div className="space-y-4">
          <Card>
            <div
              className="rounded-xl px-4 py-3 text-center text-white"
              style={{ backgroundColor: level !== null && level !== undefined ? LEVEL_COLORS[level] : '#5a6b7b' }}
            >
              <p className="text-lg font-bold">{severity.label ?? 'Severidad no determinada'}</p>
              <p className="text-xs opacity-90">puntuación {severity.score ?? '—'} · estado {severity.status}</p>
            </div>
            <p className="mt-3 text-[11.5px] leading-relaxed text-slate-700">{severity.justification}</p>
            {severity.missing?.length ? (
              <p className="mt-2 text-[11px] text-amber-700">Datos faltantes: {severity.missing.join(', ')}</p>
            ) : null}
            {severity.alerts?.length ? (
              <ul className="mt-2 list-disc pl-5 text-[11px] text-amber-700">
                {severity.alerts.map((alert) => <li key={alert}>{alert}</li>)}
              </ul>
            ) : null}
          </Card>

          <Card>
            <SectionTitle hint="S = Σ wᵢ · rᵢ, con rᵢ normalizado por criterio.">Criterios evaluados</SectionTitle>
            <div className="overflow-x-auto">
              <table className="min-w-full text-[11px]">
                <thead className="bg-slate-50">
                  <tr>
                    <th className="th">Criterio</th>
                    <th className="th">Valor</th>
                    <th className="th text-right">r</th>
                    <th className="th text-right">Peso</th>
                    <th className="th text-right">Aporte</th>
                    <th className="th">Nota</th>
                  </tr>
                </thead>
                <tbody>
                  {(severity.criteria || []).map((row) => (
                    <tr key={row.code} className="border-t border-slate-100">
                      <td className="td">
                        <p className="font-medium text-slate-800">{row.name}</p>
                        <p className="text-[10px] text-slate-500">{row.rule}</p>
                      </td>
                      <td className="td">{row.value ?? 'sin dato'}</td>
                      <td className="td text-right tabular-nums">{row.score ?? '—'}</td>
                      <td className="td text-right tabular-nums">{row.weight}</td>
                      <td className="td text-right tabular-nums">{row.contribution ?? '—'}</td>
                      <td className="td text-[10px] text-slate-500">
                        {row.available ? (row.note || 'evaluado') : 'no evaluado'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Callout tone="info" title="Parámetros iniciales">
              Los pesos y umbrales son configurables y no constituyen una clasificación oficial ni una
              equivalencia con categorías normativas.
            </Callout>
          </Card>
        </div>
      ) : null}

      {tab === 'xai' ? (
        <div className="space-y-4">
          <Card>
            <SectionTitle hint="Grad-CAM++ sobre la capa automática del modelo.">Mapas</SectionTitle>
            <div className="grid gap-3 md:grid-cols-3">
              <figure className="rounded-xl border border-slate-200 p-2">
                <img src={data.image.original_path} alt="original" className="w-full rounded-lg" />
                <figcaption className="mt-1 text-center text-[10px] text-slate-500">Imagen original</figcaption>
              </figure>
              <figure className="rounded-xl border border-slate-200 p-2">
                <img src={data.maps?.overlay} alt="gradcam" className="w-full rounded-lg" />
                <figcaption className="mt-1 text-center text-[10px] text-slate-500">Grad-CAM++ (capa {data.maps?.layer})</figcaption>
              </figure>
              <figure className="rounded-xl border border-slate-200 p-2">
                <img src={data.mask?.overlay} alt="máscara" className="w-full rounded-lg" />
                <figcaption className="mt-1 text-center text-[10px] text-slate-500">
                  Máscara de atribución ({((data.mask?.area_ratio || 0) * 100).toFixed(1)} %)
                </figcaption>
              </figure>
            </div>
            {data.maps?.attention ? (
              <figure className="mt-3 rounded-xl border border-slate-200 p-2">
                <img src={data.maps.attention} alt="atención" className="mx-auto max-h-72 rounded-lg" />
                <figcaption className="mt-1 text-center text-[10px] text-slate-500">
                  Atención: {data.maps.stats?.attention?.note}
                </figcaption>
              </figure>
            ) : (
              <Callout tone="info" title="Sin mapa de atención">
                La arquitectura no expone mecanismos de atención identificables; no se genera un mapa artificial.
              </Callout>
            )}
          </Card>

          <Card>
            <SectionTitle hint="Explicación estructurada de la predicción.">Explicación del modelo</SectionTitle>
            <div className="space-y-2 text-[11.5px] leading-relaxed text-slate-700">
              <p><strong>¿Qué predijo?</strong> {data.explanation?.what}</p>
              <p><strong>¿Con qué confianza?</strong> {data.explanation?.confidence}</p>
              <p><strong>¿Qué regiones influyeron?</strong> {data.explanation?.regions_text}</p>
              <p><strong>¿Qué evidencia adicional existe?</strong> {data.explanation?.evidence}</p>
              <p><strong>¿Qué limitaciones tiene?</strong> {data.explanation?.limitations}</p>
              <p><strong>¿Qué se recomienda?</strong> {data.explanation?.recommendation}</p>
            </div>
          </Card>

          <Card>
            <SectionTitle hint="La severidad se explica con sus propios criterios, no con el mapa.">Explicación de la severidad</SectionTitle>
            <p className="text-[11.5px] leading-relaxed text-slate-700">{data.explanation?.severity_explanation}</p>
            <Callout tone="warning" title="Dos cadenas de razonamiento">
              {data.explanation?.model_vs_severity}
            </Callout>
          </Card>
        </div>
      ) : null}

      {tab === 'robustez' ? (
        <div className="space-y-4">
          <Card>
            <SectionTitle hint="Perturbaciones que no alteran el significado geográfico ni temporal.">Pruebas de robustez</SectionTitle>
            <button className="btn-primary mb-3" onClick={runRobustness} disabled={busy}>
              {busy ? <Spinner /> : <Sparkles className="h-4 w-4" />} Ejecutar 9 perturbaciones
            </button>
            {data.robustness?.length ? (
              <table className="min-w-full text-[11px]">
                <thead className="bg-slate-50">
                  <tr>
                    <th className="th">Perturbación</th>
                    <th className="th">Clase</th>
                    <th className="th text-right">Probabilidad</th>
                    <th className="th text-right">Δ</th>
                    <th className="th">Cambia</th>
                    <th className="th text-right">Severidad</th>
                  </tr>
                </thead>
                <tbody>
                  {data.robustness.map((row) => (
                    <tr key={row.perturbation} className="border-t border-slate-100">
                      <td className="td font-mono">{row.perturbation}</td>
                      <td className="td">{row.predicted_class}</td>
                      <td className="td text-right tabular-nums">{row.probability}</td>
                      <td className="td text-right tabular-nums">{row.delta}</td>
                      <td className="td">{row.class_changed ? <Badge tone="red">sí</Badge> : <Badge tone="green">no</Badge>}</td>
                      <td className="td text-right tabular-nums">{row.severity_level ?? '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : <p className="text-[11px] text-slate-500">Todavía no se ejecutaron pruebas de robustez.</p>}
          </Card>
        </div>
      ) : null}

      {tab === 'validacion' ? (
        <div className="space-y-4">
          <Card>
            <SectionTitle hint="La validación del especialista cierra el caso.">Validación del especialista</SectionTitle>
            <div className="grid gap-3 md:grid-cols-2">
              <Field label="Estado">
                <Select value={state} onChange={setState} options={STATES} />
              </Field>
              <Field label="Observaciones">
                <textarea className="input min-h-20" value={observations} onChange={(event) => setObservations(event.target.value)} />
              </Field>
            </div>
            <div className="mt-2 flex justify-end">
              <button className="btn-primary" onClick={saveValidation} disabled={busy}>
                {busy ? <Spinner /> : <CheckCircle2 className="h-4 w-4" />} Registrar validación
              </button>
            </div>
            <p className="mt-2 text-[10px] text-slate-500">
              Última revisión: {data.validation?.reviewed_at ? String(data.validation.reviewed_at).slice(0, 19).replace('T', ' ') : 'sin revisar'}
            </p>
          </Card>

          <Card>
            <SectionTitle>Recomendación</SectionTitle>
            <p className="text-[11.5px] text-slate-700">{data.recommendation?.action}</p>
            <p className="mt-1 text-[11px] text-slate-600">Prioridad: <strong>{data.recommendation?.priority}</strong></p>
            {data.recommendation?.pending?.length ? (
              <ul className="mt-1 list-disc pl-5 text-[11px] text-slate-600">
                {data.recommendation.pending.map((item) => <li key={item}>{item}</li>)}
              </ul>
            ) : null}
            <p className="mt-2 text-[10px] italic text-slate-500">{data.recommendation?.disclaimer}</p>
          </Card>

          <Card>
            <SectionTitle>Historial</SectionTitle>
            <div className="space-y-1 text-[11px] text-slate-600">
              {(data.history || []).map((row, index) => (
                <p key={index}>{String(row.created_at).slice(0, 19).replace('T', ' ')} · {row.action} · {row.detail}</p>
              ))}
            </div>
          </Card>
        </div>
      ) : null}
    </div>
  )
}

function ScanLineIcon(props) {
  return <Eye {...props} />
}
