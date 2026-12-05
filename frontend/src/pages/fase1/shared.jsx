import { useEffect, useState } from 'react'
import { ShieldCheck } from 'lucide-react'
import { Badge } from '../../components/ui'
import { api } from '../../lib/api'

export const STATUS_TONE = {
  pendiente: 'amber',
  valido: 'green',
  observado: 'amber',
  invalido: 'red',
}

export const STATUS_LABEL = {
  pendiente: 'Pendiente',
  valido: 'Válido',
  observado: 'Observado',
  invalido: 'Inválido',
}

export function ImageStatusBadge({ status }) {
  return <Badge tone={STATUS_TONE[status] || 'slate'}>{STATUS_LABEL[status] || status || '—'}</Badge>
}

export function formatDate(value) {
  if (!value) return '—'
  const text = String(value).slice(0, 10)
  const [year, month, day] = text.split('-')
  if (!year || !month || !day) return text
  return `${day}/${month}/${year}`
}

export function formatNumber(value, digits = 0) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—'
  return Number(value).toLocaleString('es-PE', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })
}

export function formatBytes(bytes) {
  if (!bytes) return '0 KB'
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

/**
 * Carga el catálogo de datasets y expone el dataset seleccionado, guardándolo en
 * la URL solo en memoria: el usuario elige y todas las vistas se recargan.
 */
export function useDatasets() {
  const [datasets, setDatasets] = useState([])
  const [datasetId, setDatasetId] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let active = true
    api
      .get('/images/catalogs')
      .then((data) => {
        if (!active) return
        setDatasets(data.datasets || [])
        if (data.datasets?.length) {
          setDatasetId((current) => current ?? data.datasets[0].id)
        }
      })
      .catch(() => {})
      .finally(() => active && setLoading(false))
    return () => {
      active = false
    }
  }, [])

  const dataset = datasets.find((item) => item.id === datasetId) || null
  return { datasets, datasetId, setDatasetId, dataset, loading }
}

export function DatasetSelect({ datasets, value, onChange, className = '' }) {
  return (
    <select
      className={`input ${className}`}
      value={value ?? ''}
      onChange={(event) => onChange(Number(event.target.value))}
    >
      {datasets.map((dataset) => (
        <option key={dataset.id} value={dataset.id}>
          {dataset.code} · {dataset.name}
        </option>
      ))}
    </select>
  )
}

export function SourceTypeBadge({ type }) {
  const tone = { real: 'green', sintetico: 'amber', derivado: 'blue', referencia: 'slate' }[type] || 'slate'
  const label = { real: 'Real', sintetico: 'Sintético', derivado: 'Derivado', referencia: 'Referencia' }[type] || type
  return <Badge tone={tone}>{label}</Badge>
}

export const ORIGIN_META = {
  'real:geobosques': { label: 'REAL · GeoBosques', tone: 'green' },
  'real:sentinel2': { label: 'REAL · Sentinel-2', tone: 'green' },
  'real:midagri': { label: 'REAL · MIDAGRI', tone: 'green' },
  synthetic: { label: 'Sintético', tone: 'amber' },
  manual: { label: 'Manual', tone: 'slate' },
}

export function originLabel(origin) {
  return ORIGIN_META[origin]?.label || origin || '—'
}

/**
 * Distintivo visible del origen del dataset. Los datos reales importados desde
 * una fuente oficial se marcan en verde para no confundirlos con los sintéticos.
 */
export function OriginBadge({ origin, className }) {
  const meta = ORIGIN_META[origin] || { label: origin || '—', tone: 'slate' }
  const isReal = String(origin || '').startsWith('real:')
  return (
    <Badge tone={meta.tone} className={className} icon={isReal ? ShieldCheck : undefined}>
      {meta.label}
    </Badge>
  )
}
