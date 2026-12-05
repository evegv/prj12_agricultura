export function formatNumber(value, digits = 0) {
  if (value === null || value === undefined || Number.isNaN(value)) return '—'
  return Number(value).toLocaleString('es-PE', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })
}

export function formatDate(value) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleDateString('es-PE', { year: 'numeric', month: '2-digit', day: '2-digit' })
}

export function formatDateTime(value) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString('es-PE', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function formatHa(value) {
  return `${formatNumber(value, value < 10 ? 2 : 1)} ha`
}

export function formatKm(value) {
  if (value === null || value === undefined) return '—'
  if (value >= 999) return 'sin área cercana'
  return `${formatNumber(value, 1)} km`
}

export function percent(value, digits = 1) {
  if (value === null || value === undefined) return '—'
  return `${formatNumber(value, digits)} %`
}

export const RISK_COLORS = {
  bajo: '#2d6a4f',
  medio: '#d69e2e',
  alto: '#dd6b20',
  critico: '#c53030',
  sin_evaluar: '#a0aec0',
}

export const CHART_COLORS = ['#2d6a4f', '#58a377', '#8bc3a0', '#c97b4a', '#8d6e63', '#6b46c1', '#2b6cb0']

export function initials(name = '') {
  return name
    .split(' ')
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join('')
}
