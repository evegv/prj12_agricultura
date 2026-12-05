import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Brain, ClipboardCheck, FileText, MapPin, QrCode, ShieldCheck, Sparkles } from 'lucide-react'
import { CircleMarker, MapContainer, Popup, TileLayer } from 'react-leaflet'
import 'leaflet/dist/leaflet.css'
import { api, downloadBlob } from '../lib/api'
import { formatDate, formatHa, formatKm, formatNumber, percent } from '../lib/format'
import { useAuth } from '../lib/auth'
import {
  Badge,
  Callout,
  Card,
  EmptyState,
  Modal,
  PageHeader,
  RiskBadge,
  SectionTitle,
  Spinner,
  StatusBadge,
  Tabs,
  useToast,
} from '../components/ui'

const KIND_STYLE = {
  origen: { dot: 'bg-brand-500', label: 'Origen' },
  evento: { dot: 'bg-sky-500', label: 'Evento' },
  documento: { dot: 'bg-amber-500', label: 'Documento' },
  riesgo: { dot: 'bg-red-500', label: 'Riesgo' },
}

export default function PlotDetail() {
  const { id } = useParams()
  const { hasPermission } = useAuth()
  const toast = useToast()
  const [timeline, setTimeline] = useState(null)
  const [risks, setRisks] = useState([])
  const [prediction, setPrediction] = useState(null)
  const [tab, setTab] = useState('linea')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [qr, setQr] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [timelineData, riskResponse] = await Promise.all([
        api.get(`/plots/${id}/timeline`),
        api.get('/risks', { plot_id: id, page_size: 10 }),
      ])
      setTimeline(timelineData)
      setRisks(riskResponse.items)
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar el lote')
    } finally {
      setLoading(false)
    }
  }, [id, toast])

  useEffect(() => {
    load()
  }, [load])

  const evaluate = async () => {
    setBusy(true)
    try {
      const result = await api.post(`/risks/evaluate/${id}`)
      toast.success(`Riesgo ${result.risk_level} (${result.risk_score}/100) calculado`)
      load()
      setTab('riesgo')
    } catch (err) {
      toast.error(err.detail || 'No se pudo evaluar el riesgo')
    } finally {
      setBusy(false)
    }
  }

  const predict = async () => {
    setBusy(true)
    try {
      const result = await api.post(`/ml/predict/${id}`)
      setPrediction(result)
      setTab('prediccion')
    } catch (err) {
      toast.error(err.detail || 'No se pudo generar la predicción')
    } finally {
      setBusy(false)
    }
  }

  const openQr = async () => {
    const blob = await api.blob(`/qr/plot/${id}`)
    setQr({ url: URL.createObjectURL(blob), blob })
  }

  if (loading && !timeline) {
    return (
      <div className="flex items-center justify-center gap-2 py-24 text-sm text-slate-500">
        <Spinner /> Cargando ficha del lote…
      </div>
    )
  }
  if (!timeline) return <EmptyState message="Lote no encontrado" />

  const plot = timeline.plot
  const latestRisk = risks[0]
  const canWrite = hasPermission('risks:write')

  return (
    <div>
      <Link to="/lotes" className="mb-3 inline-flex items-center gap-1 text-xs font-semibold text-brand-700 hover:underline">
        <ArrowLeft className="h-3.5 w-3.5" /> Volver a lotes
      </Link>

      <PageHeader
        icon={ClipboardCheck}
        title={`${plot.code} · ${plot.name}`}
        subtitle={`${plot.crop} · ${formatHa(plot.area_ha)} · ${plot.district}, ${plot.department} · productor: ${plot.producer || '—'}`}
        actions={
          <>
            <Badge tone={plot.traceability_status === 'completa' ? 'green' : 'amber'}>
              Trazabilidad {plot.traceability_status}
            </Badge>
            <RiskBadge level={latestRisk?.risk_level} />
            <button onClick={openQr} className="btn-ghost">
              <QrCode className="h-4 w-4" /> QR
            </button>
            {canWrite ? (
              <button onClick={evaluate} disabled={busy} className="btn-primary">
                {busy ? <Spinner className="text-white" /> : <ShieldCheck className="h-4 w-4" />} Evaluar riesgo
              </button>
            ) : null}
            <button onClick={predict} disabled={busy} className="btn-ghost">
              {busy ? <Spinner /> : <Brain className="h-4 w-4" />} Predecir inconsistencia
            </button>
          </>
        }
      />

      <div className="grid gap-4 lg:grid-cols-[1fr_340px]">
        <div>
          <Tabs
            active={tab}
            onChange={setTab}
            tabs={[
              { value: 'linea', label: 'Línea de tiempo' },
              { value: 'documentos', label: `Documentos (${timeline.documents.length})` },
              { value: 'riesgo', label: 'Riesgo ambiental' },
              { value: 'prediccion', label: 'Explicación IA' },
            ]}
          />

          {tab === 'linea' ? (
            <Card>
              <SectionTitle hint="Recorrido del producto desde el origen hasta la comercialización">
                Trazabilidad del lote
              </SectionTitle>
              <ol className="relative space-y-4 border-l border-slate-200 pl-5">
                {timeline.nodes.map((node, index) => {
                  const style = KIND_STYLE[node.kind] || KIND_STYLE.evento
                  return (
                    <li key={`${node.kind}-${index}`} className="relative">
                      <span className={`absolute -left-[1.42rem] top-1 h-2.5 w-2.5 rounded-full ring-4 ring-white ${style.dot}`} />
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-[11px] font-bold uppercase tracking-wide text-slate-400">
                          {node.date || 'sin fecha'}
                        </span>
                        <span className="text-sm font-semibold text-brand-900">{node.title}</span>
                        {node.verified === true ? <Badge tone="green">verificado</Badge> : null}
                        {node.verified === false ? <Badge tone="amber">sin verificar</Badge> : null}
                        {node.status ? <StatusBadge value={node.status} /> : null}
                      </div>
                      {node.detail ? <p className="mt-0.5 text-xs text-slate-600">{node.detail}</p> : null}
                      <div className="mt-0.5 flex flex-wrap gap-x-3 text-[11px] text-slate-400">
                        {node.responsible ? <span>Responsable: {node.responsible}</span> : null}
                        {node.location ? <span>Lugar: {node.location}</span> : null}
                        {node.quantity_kg ? <span>Cantidad: {formatNumber(node.quantity_kg, 1)} kg</span> : null}
                        {node.document_ref ? <span>Ref.: {node.document_ref}</span> : null}
                      </div>
                    </li>
                  )
                })}
              </ol>
              <div className="mt-5">
                <Callout tone="info" title="Completitud de la trazabilidad">
                  Para acreditar el recorrido completo se requieren los eventos de siembra, cosecha
                  y transporte, además de documentos de origen y propiedad vigentes.
                </Callout>
              </div>
            </Card>
          ) : null}

          {tab === 'documentos' ? (
            <Card>
              <SectionTitle hint="Evidencias documentales del lote">Documentos</SectionTitle>
              {timeline.documents.length ? (
                <ul className="divide-y divide-slate-100">
                  {timeline.documents.map((document) => (
                    <li key={document.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                      <div className="min-w-0">
                        <p className="text-sm font-semibold text-brand-900">{document.title}</p>
                        <p className="text-[11px] text-slate-500">
                          {document.type} · emitido {formatDate(document.issued_date)} · vence{' '}
                          {formatDate(document.expiry_date)}
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <StatusBadge value={document.status} />
                        <Link to="/documentos" className="text-[11px] font-semibold text-brand-700 hover:underline">
                          gestionar
                        </Link>
                      </div>
                    </li>
                  ))}
                </ul>
              ) : (
                <EmptyState message="El lote no tiene documentos registrados" icon={FileText} />
              )}
            </Card>
          ) : null}

          {tab === 'riesgo' ? (
            <div className="space-y-3">
              {risks.length ? (
                risks.map((risk) => (
                  <Card key={risk.id}>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <RiskBadge level={risk.risk_level} />
                        <span className="text-sm font-semibold text-brand-900">
                          Puntaje {formatNumber(risk.risk_score, 1)}/100
                        </span>
                        <Badge tone="slate">confianza {percent(risk.confidence * 100, 0)}</Badge>
                      </div>
                      <span className="text-[11px] text-slate-500">
                        {new Date(risk.assessed_at).toLocaleString('es-PE')} · {risk.model_name} v{risk.model_version}
                      </span>
                    </div>
                    <ul className="mt-3 space-y-1.5">
                      {(risk.factors?.items || []).map((factor) => (
                        <li key={factor.code} className="grid grid-cols-[1fr_auto] items-start gap-2 text-xs">
                          <div>
                            <span className="font-semibold text-slate-700">{factor.label}</span>
                            <span className="ml-1 text-slate-500">({String(factor.value)})</span>
                            <p className="text-[11px] text-slate-500">{factor.explanation}</p>
                          </div>
                          <span
                            className={`font-mono text-[11px] ${
                              factor.direction === 'aumenta' ? 'text-red-600' : 'text-brand-600'
                            }`}
                          >
                            {factor.contribution > 0 ? '+' : ''}
                            {formatNumber(factor.contribution, 3)}
                          </span>
                        </li>
                      ))}
                    </ul>
                    <div className="mt-3 rounded-lg bg-slate-50 px-3 py-2 text-[11px] leading-relaxed text-slate-600">
                      Estado: <strong>{risk.status.replace('_', ' ')}</strong>. {risk.reviewer_note || 'Sin nota de revisión.'}
                    </div>
                  </Card>
                ))
              ) : (
                <Card>
                  <EmptyState
                    message="El lote no tiene evaluaciones de riesgo"
                    hint="Ejecute «Evaluar riesgo» para calcular la señal con el modelo activo y las capas ambientales."
                    icon={ShieldCheck}
                  />
                </Card>
              )}
            </div>
          ) : null}

          {tab === 'prediccion' ? (
            <Card>
              <SectionTitle hint="Explicación local generada por el modelo activo">
                Explicación de la predicción
              </SectionTitle>
              {prediction ? (
                <>
                  <div className="flex flex-wrap items-center gap-3">
                    <div className="rounded-xl bg-brand-50 px-4 py-3">
                      <p className="text-[11px] font-semibold uppercase tracking-wide text-brand-700">
                        Probabilidad de inconsistencia
                      </p>
                      <p className="text-3xl font-black text-brand-900">
                        {percent(prediction.inconsistency_probability * 100, 1)}
                      </p>
                    </div>
                    <div>
                      <RiskBadge level={prediction.risk_level} />
                      <p className="mt-1 text-xs text-slate-600">
                        {prediction.model_name} v{prediction.model_version} · confianza{' '}
                        {percent(prediction.confidence * 100, 0)}
                      </p>
                    </div>
                  </div>
                  <ul className="mt-4 space-y-2">
                    {prediction.top_factors.map((factor) => (
                      <li key={factor.code}>
                        <div className="flex items-center justify-between text-xs">
                          <span className="font-semibold text-slate-700">{factor.label}</span>
                          <span className={`font-mono ${factor.contribution > 0 ? 'text-red-600' : 'text-brand-600'}`}>
                            {factor.contribution > 0 ? '+' : ''}
                            {formatNumber(factor.contribution, 3)}
                          </span>
                        </div>
                        <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-slate-100">
                          <div
                            className={`h-full rounded-full ${factor.contribution > 0 ? 'bg-red-400' : 'bg-brand-400'}`}
                            style={{ width: `${Math.min(100, factor.weight * 100)}%` }}
                          />
                        </div>
                        <p className="mt-0.5 text-[11px] text-slate-500">{factor.explanation}</p>
                      </li>
                    ))}
                  </ul>
                  <div className="mt-4">
                    <Callout tone="warning" title="Limitaciones">
                      {prediction.limitations}
                    </Callout>
                  </div>
                </>
              ) : (
                <EmptyState
                  message="Aún no se generó una predicción para este lote"
                  hint="Use «Predecir inconsistencia» para obtener la probabilidad y los factores que la explican."
                  icon={Sparkles}
                />
              )}
            </Card>
          ) : null}
        </div>

        <div className="space-y-4">
          <Card className="overflow-hidden p-0">
            <div className="h-52">
              <MapContainer
                center={[plot.latitude, plot.longitude]}
                zoom={13}
                scrollWheelZoom={false}
                style={{ height: '100%', width: '100%' }}
              >
                <TileLayer
                  attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
                  url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                />
                <CircleMarker center={[plot.latitude, plot.longitude]} radius={10} pathOptions={{ color: '#1a3d2b', fillColor: '#58a377', fillOpacity: 0.7 }}>
                  <Popup>{plot.code}</Popup>
                </CircleMarker>
              </MapContainer>
            </div>
            <div className="space-y-1.5 px-4 py-3 text-xs text-slate-600">
              <p className="flex items-center gap-1.5">
                <MapPin className="h-3.5 w-3.5 text-brand-600" />
                {plot.latitude.toFixed(5)}, {plot.longitude.toFixed(5)}
              </p>
              <p>Estado de verificación: <StatusBadge value={plot.verification_status} /></p>
              <p className="text-[11px] text-slate-500">
                Distancia declarada vs GPS: {formatKm(timeline.geo_check.declared_vs_plot_km)}
              </p>
            </div>
          </Card>

          <Card>
            <SectionTitle hint="Identificadores y origen">Ficha del lote</SectionTitle>
            <dl className="space-y-1.5 text-xs">
              {[
                ['Código', plot.code],
                ['Nombre', plot.name],
                ['Cultivo', plot.crop],
                ['Área', formatHa(plot.area_ha)],
                ['Productor', plot.producer],
                ['Departamento', plot.department],
                ['Distrito', plot.district],
                ['Token QR', plot.qr_token],
              ].map(([label, value]) => (
                <div key={label} className="flex justify-between gap-3">
                  <dt className="text-slate-500">{label}</dt>
                  <dd className="max-w-[60%] truncate text-right font-medium text-slate-800">{value || '—'}</dd>
                </div>
              ))}
            </dl>
          </Card>
        </div>
      </div>

      <Modal
        open={Boolean(qr)}
        onClose={() => {
          URL.revokeObjectURL(qr?.url)
          setQr(null)
        }}
        title={`Código QR · ${plot.code}`}
        footer={
          <button
            className="btn-primary"
            onClick={() => qr && downloadBlob(qr.blob, `qr-${plot.code}.png`)}
          >
            Descargar PNG
          </button>
        }
      >
        {qr ? <img src={qr.url} alt="QR" className="mx-auto h-64 w-64" /> : null}
        <p className="mt-2 text-center text-xs text-slate-500">
          URL pública: /verificar/{plot.qr_token}
        </p>
      </Modal>
    </div>
  )
}
