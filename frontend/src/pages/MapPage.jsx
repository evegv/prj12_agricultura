import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Layers, Map as MapIcon } from 'lucide-react'
import { CircleMarker, MapContainer, Popup, TileLayer } from 'react-leaflet'
import 'leaflet/dist/leaflet.css'
import { api } from '../lib/api'
import { RISK_COLORS, formatHa } from '../lib/format'
import { Badge, Card, PageHeader, SectionTitle, Spinner, useToast } from '../components/ui'

export default function MapPage() {
  const toast = useToast()
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [risk, setRisk] = useState('')
  const [crop, setCrop] = useState('')
  const [selected, setSelected] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const response = await api.get('/plots/map', { risk_level: risk || undefined, crop: crop || undefined })
      setData(response)
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar el mapa')
    } finally {
      setLoading(false)
    }
  }, [risk, crop, toast])

  useEffect(() => {
    load()
  }, [load])

  const features = data?.features || []
  const center = features.length
    ? [features.reduce((sum, item) => sum + item.lat, 0) / features.length, features.reduce((sum, item) => sum + item.lon, 0) / features.length]
    : [-9.19, -75.0]

  const counts = features.reduce((accumulator, item) => {
    accumulator[item.risk_level] = (accumulator[item.risk_level] || 0) + 1
    return accumulator
  }, {})

  return (
    <div>
      <PageHeader
        icon={MapIcon}
        title="Mapa geoespacial"
        subtitle="Distribución de lotes con color por nivel de riesgo ambiental. Coordenadas WGS84; el polígono se almacena en WKT y puede materializarse en PostGIS."
        actions={
          <>
            <select value={risk} onChange={(event) => setRisk(event.target.value)} className="input w-40">
              <option value="">Todo riesgo</option>
              {['bajo', 'medio', 'alto', 'critico', 'sin_evaluar'].map((level) => (
                <option key={level} value={level}>
                  {level.replace('_', ' ')}
                </option>
              ))}
            </select>
            <select value={crop} onChange={(event) => setCrop(event.target.value)} className="input w-40">
              <option value="">Todo cultivo</option>
              {[...new Set(features.map((item) => item.crop))].map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </>
        }
      />

      <div className="grid gap-4 lg:grid-cols-[1fr_300px]">
        <Card className="overflow-hidden p-0">
          <div className="h-[560px]">
            {loading ? (
              <div className="flex h-full items-center justify-center gap-2 text-sm text-slate-500">
                <Spinner /> Cargando capa de lotes…
              </div>
            ) : (
              <MapContainer center={center} zoom={6} scrollWheelZoom style={{ height: '100%', width: '100%' }}>
                <TileLayer
                  attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
                  url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                />
                {features.map((feature) => (
                  <CircleMarker
                    key={feature.id}
                    center={[feature.lat, feature.lon]}
                    radius={7}
                    pathOptions={{
                      color: RISK_COLORS[feature.risk_level] || '#a0aec0',
                      fillColor: RISK_COLORS[feature.risk_level] || '#a0aec0',
                      fillOpacity: 0.75,
                      weight: 1,
                    }}
                    eventHandlers={{ click: () => setSelected(feature) }}
                  >
                    <Popup>
                      <div className="text-xs">
                        <p className="font-bold">{feature.code}</p>
                        <p className="capitalize">{feature.crop} · {formatHa(feature.area_ha)}</p>
                        <p>{feature.district}, {feature.department}</p>
                        <p>Riesgo: {feature.risk_label}</p>
                        <Link to={`/lotes/${feature.id}`} className="mt-1 inline-block font-semibold text-brand-700 underline">
                          Abrir ficha
                        </Link>
                      </div>
                    </Popup>
                  </CircleMarker>
                ))}
              </MapContainer>
            )}
          </div>
        </Card>

        <div className="space-y-4">
          <Card>
            <SectionTitle hint={`${features.length} lotes en el mapa`}>Leyenda de riesgo</SectionTitle>
            <ul className="space-y-1.5 text-xs">
              {['bajo', 'medio', 'alto', 'critico', 'sin_evaluar'].map((level) => (
                <li key={level} className="flex items-center justify-between">
                  <span className="flex items-center gap-2 capitalize text-slate-600">
                    <span className="h-3 w-3 rounded-full" style={{ backgroundColor: RISK_COLORS[level] }} />
                    {level.replace('_', ' ')}
                  </span>
                  <span className="tabular-nums text-slate-500">{counts[level] || 0}</span>
                </li>
              ))}
            </ul>
            {selected ? (
              <div className="mt-4 rounded-lg bg-brand-50 px-3 py-2 text-xs text-brand-900">
                <p className="font-semibold">{selected.code}</p>
                <p className="text-[11px]">{selected.producer}</p>
                <p className="text-[11px] capitalize">{selected.crop} · {formatHa(selected.area_ha)}</p>
                <Link to={`/lotes/${selected.id}`} className="mt-1 inline-block font-semibold underline">
                  Ver trazabilidad
                </Link>
              </div>
            ) : (
              <p className="mt-3 text-[11px] text-slate-500">Seleccione un punto del mapa para ver el detalle.</p>
            )}
          </Card>

          <Card>
            <SectionTitle hint="Resumen territorial">Cobertura</SectionTitle>
            <ul className="space-y-1 text-xs text-slate-600">
              <li className="flex justify-between">
                <span><Layers className="mr-1 inline h-3 w-3" /> Departamentos</span>
                <span className="font-semibold">{new Set(features.map((item) => item.department)).size}</span>
              </li>
              <li className="flex justify-between">
                <span>Cultivos</span>
                <span className="font-semibold">{new Set(features.map((item) => item.crop)).size}</span>
              </li>
              <li className="flex justify-between">
                <span>Superficie total</span>
                <span className="font-semibold">{formatHa(features.reduce((sum, item) => sum + item.area_ha, 0))}</span>
              </li>
            </ul>
            <div className="mt-3">
              <Badge tone="amber">Datos demostrativos</Badge>
            </div>
          </Card>
        </div>
      </div>
    </div>
  )
}
