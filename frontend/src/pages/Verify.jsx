import { useEffect, useState } from 'react'
import { useParams, useSearchParams } from 'react-router-dom'
import { AlertTriangle, CheckCircle2, Leaf, MapPin, ShieldCheck } from 'lucide-react'
import { api } from '../lib/api'
import { formatDate, formatHa, percent } from '../lib/format'
import { Badge, Card, Spinner } from '../components/ui'

export default function Verify() {
  const { token } = useParams()
  const [searchParams] = useSearchParams()
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api
      .publicVerify(token, searchParams.get('s') || undefined)
      .then(setData)
      .catch((err) => setError(err.detail || 'Código no válido'))
      .finally(() => setLoading(false))
  }, [token, searchParams])

  return (
    <div className="min-h-screen bg-sand-50">
      <header className="border-b border-brand-100 bg-brand-900 px-5 py-4 text-brand-50">
        <div className="mx-auto flex max-w-4xl items-center gap-3">
          <span className="rounded-xl bg-brand-700/70 p-2">
            <Leaf className="h-5 w-5" />
          </span>
          <div>
            <p className="text-lg font-black leading-none">SYMOS</p>
            <p className="text-[11px] text-brand-200">Verificación pública de trazabilidad</p>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-4xl px-4 py-8">
        {loading ? (
          <Card className="flex items-center justify-center gap-2 py-16 text-sm text-slate-500">
            <Spinner /> Verificando el código…
          </Card>
        ) : null}

        {error ? (
          <Card className="py-12 text-center">
            <AlertTriangle className="mx-auto h-10 w-10 text-red-500" />
            <h1 className="mt-3 text-xl font-bold text-brand-900">Código no reconocido</h1>
            <p className="mx-auto mt-2 max-w-md text-sm text-slate-600">{error}</p>
            <p className="mx-auto mt-4 max-w-md text-[11px] text-slate-500">
              Si escaneó un código impreso, verifique que esté completo o solicite el código
              actualizado al productor.
            </p>
          </Card>
        ) : null}

        {data ? (
          <div className="space-y-4">
            <Card>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <Badge tone="green">
                    <ShieldCheck className="h-3 w-3" /> Registro verificable
                  </Badge>
                  <h1 className="mt-2 text-2xl font-black text-brand-900">{data.plot_code}</h1>
                  <p className="text-sm text-slate-600">
                    {data.product} · {formatHa(data.origin.area_ha)} · cosecha {data.origin.harvest_year || '—'}
                  </p>
                </div>
                <div className="text-right text-xs text-slate-500">
                  <p>Integridad: {data.integrity === 'firma_verificada' ? 'firma verificada' : 'sin firma'}</p>
                  <p>Estado de trazabilidad: {data.traceability_status}</p>
                  <p>Verificación: {data.verification_status}</p>
                </div>
              </div>

              <div className="mt-4 grid gap-3 sm:grid-cols-3">
                <div className="rounded-xl bg-brand-50 px-3 py-2">
                  <p className="text-[10px] uppercase tracking-wide text-brand-700">Origen</p>
                  <p className="text-sm font-semibold text-brand-900">
                    {data.origin.district}, {data.origin.province}
                  </p>
                  <p className="text-[11px] text-brand-700">{data.origin.department}</p>
                </div>
                <div className="rounded-xl bg-slate-50 px-3 py-2">
                  <p className="text-[10px] uppercase tracking-wide text-slate-400">Productor</p>
                  <p className="text-sm font-semibold text-slate-800">{data.origin.producer || '—'}</p>
                  <p className="text-[11px] text-slate-500">{data.origin.organization || 'sin organización'}</p>
                </div>
                <div className="rounded-xl bg-slate-50 px-3 py-2">
                  <p className="text-[10px] uppercase tracking-wide text-slate-400">Ubicación</p>
                  <p className="flex items-center gap-1 text-sm font-semibold text-slate-800">
                    <MapPin className="h-3.5 w-3.5" /> {data.origin.latitude?.toFixed(5)}, {data.origin.longitude?.toFixed(5)}
                  </p>
                  <p className="text-[11px] text-slate-500">Riesgo ambiental: {data.risk_label || 'sin evaluar'}</p>
                </div>
              </div>
            </Card>

            <div className="grid gap-4 md:grid-cols-2">
              <Card>
                <h2 className="mb-3 text-sm font-bold uppercase tracking-wide text-brand-800">Eventos registrados</h2>
                <ol className="space-y-2">
                  {data.events.map((event, index) => (
                    <li key={`${event.event_type}-${index}`} className="flex items-start gap-2 text-sm">
                      <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${event.verified ? 'bg-brand-500' : 'bg-amber-500'}`} />
                      <div>
                        <p className="font-medium text-slate-800">{event.label}</p>
                        <p className="text-[11px] text-slate-500">
                          {formatDate(event.date)} · {event.location || 'sin ubicación'} ·{' '}
                          {event.verified ? 'verificado' : 'sin verificar'}
                        </p>
                      </div>
                    </li>
                  ))}
                  {!data.events.length ? <li className="text-sm text-slate-500">Sin eventos registrados.</li> : null}
                </ol>
              </Card>

              <Card>
                <h2 className="mb-3 text-sm font-bold uppercase tracking-wide text-brand-800">Documentos autorizados</h2>
                <ul className="space-y-2">
                  {data.documents.map((document) => (
                    <li key={document.title} className="text-sm">
                      <p className="font-medium text-slate-800">{document.title}</p>
                      <p className="text-[11px] text-slate-500">
                        {document.doc_type} · {formatDate(document.issued_date)} · {document.status}
                      </p>
                    </li>
                  ))}
                  {!data.documents.length ? (
                    <li className="text-sm text-slate-500">No hay documentos validados para consulta pública.</li>
                  ) : null}
                </ul>
                <div className="mt-4 rounded-lg bg-slate-50 px-3 py-2 text-[11px] leading-relaxed text-slate-600">
                  <CheckCircle2 className="mr-1 inline h-3.5 w-3.5 text-brand-600" />
                  {data.message}
                </div>
              </Card>
            </div>

            <p className="text-center text-[11px] text-slate-500">
              Consulta pública con datos mínimos: se omiten datos personales, cantidades y contrapartes
              comerciales. Verificación generada el {new Date().toLocaleString('es-PE')}.
            </p>
          </div>
        ) : null}
      </main>
    </div>
  )
}
