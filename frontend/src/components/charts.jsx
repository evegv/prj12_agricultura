import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from 'recharts'
import { Card } from './ui'

/* Paleta institucional para las series de la Fase 1. */
export const PALETTE = ['#1a3d2b', '#2d6a4f', '#58a377', '#8bc3a0', '#c97b4a', '#d69e2e', '#2b6cb0', '#6b7280']

const TOOLTIP_STYLE = {
  contentStyle: { borderRadius: 10, border: '1px solid #d8e2dc', fontSize: 12 },
  labelStyle: { fontWeight: 700, color: '#1a3d2b' },
}

function ChartShell({ chart, children, footer, unit }) {
  return (
    <Card className="flex flex-col">
      <div className="mb-2 flex items-start justify-between gap-2">
        <div>
          <p className="text-xs font-bold uppercase tracking-wide text-brand-800">
            {chart.id} · {chart.title}
          </p>
          {unit ? <p className="text-[11px] text-slate-500">Unidad: {unit}</p> : null}
        </div>
      </div>
      <div className="h-64 w-full">{children}</div>
      {footer ? <p className="mt-2 text-[11px] leading-snug text-slate-500">{footer}</p> : null}
    </Card>
  )
}

export function DistributionChart({ chart, unit = 'imágenes' }) {
  if (!chart?.data?.length) return null
  if (chart.kind === 'pie') {
    return (
      <ChartShell chart={chart} unit="porcentaje (%)" footer="Fuente: metadatos del dataset analizado.">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={chart.data}
              dataKey="value"
              nameKey="name"
              cx="50%"
              cy="50%"
              outerRadius={82}
              label={({ percent }) => `${(percent * 100).toFixed(1)}%`}
              labelLine={false}
            >
              {chart.data.map((entry, index) => (
                <Cell key={entry.name} fill={PALETTE[index % PALETTE.length]} />
              ))}
            </Pie>
            <Tooltip {...TOOLTIP_STYLE} formatter={(value, name) => [value, name]} />
            <Legend verticalAlign="bottom" height={28} iconSize={9} wrapperStyle={{ fontSize: 11 }} />
          </PieChart>
        </ResponsiveContainer>
      </ChartShell>
    )
  }
  return (
    <ChartShell chart={chart} unit={unit} footer="Fuente: metadatos del dataset analizado.">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={chart.data} margin={{ top: 4, right: 12, bottom: 28, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" vertical={false} />
          <XAxis dataKey="name" tick={{ fontSize: 10 }} angle={-18} textAnchor="end" height={46} interval={0} />
          <YAxis tick={{ fontSize: 10 }} label={{ value: unit, angle: -90, position: 'insideLeft', fontSize: 10 }} />
          <Tooltip {...TOOLTIP_STYLE} />
          <Bar dataKey="value" name={unit} fill="#2d6a4f" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </ChartShell>
  )
}

export function HistogramChart({ chart }) {
  if (!chart?.data?.length) return null
  return (
    <ChartShell chart={chart} unit={chart.unit} footer="Cada barra resume un intervalo del eje horizontal.">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={chart.data} margin={{ top: 4, right: 12, bottom: 28, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" vertical={false} />
          <XAxis dataKey="name" tick={{ fontSize: 10 }} angle={-18} textAnchor="end" height={46} interval={0} />
          <YAxis tick={{ fontSize: 10 }} label={{ value: 'frecuencia', angle: -90, position: 'insideLeft', fontSize: 10 }} />
          <Tooltip {...TOOLTIP_STYLE} />
          <Bar dataKey="value" name="Frecuencia" fill="#58a377" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </ChartShell>
  )
}

export function BoxPlotChart({ chart }) {
  if (!chart?.data?.length) return null
  const values = chart.data.flatMap((item) => [item.min, item.max])
  const low = Math.min(...values)
  const high = Math.max(...values)
  const span = high - low || 1
  const scale = (value) => ((value - low) / span) * 100
  return (
    <ChartShell
      chart={chart}
      unit={chart.unit}
      footer="Caja: Q1–Q3 con mediana; bigotes: mínimo y máximo observados. Escala en KB."
    >
      <div className="h-full overflow-y-auto pr-1">
        <div className="space-y-2.5">
          {chart.data.map((item) => (
            <div key={item.name}>
              <div className="flex items-baseline justify-between text-[11px] text-slate-600">
                <span className="font-semibold text-brand-900">{item.name}</span>
                <span className="tabular-nums">
                  mediana {item.median} KB · n={item.n}
                </span>
              </div>
              <div className="relative mt-1 h-4 rounded bg-slate-100">
                <div
                  className="absolute top-1/2 h-px -translate-y-1/2 bg-slate-400"
                  style={{ left: `${scale(item.min)}%`, width: `${scale(item.max) - scale(item.min)}%` }}
                />
                <div
                  className="absolute top-0 h-4 rounded border border-brand-700 bg-brand-200/80"
                  style={{ left: `${scale(item.q1)}%`, width: `${Math.max(scale(item.q3) - scale(item.q1), 0.6)}%` }}
                />
                <div
                  className="absolute top-0 h-4 w-0.5 bg-brand-900"
                  style={{ left: `${scale(item.median)}%` }}
                />
              </div>
            </div>
          ))}
        </div>
        <div className="mt-2 flex justify-between text-[10px] text-slate-500">
          <span>{low} KB</span>
          <span>{high} KB</span>
        </div>
      </div>
    </ChartShell>
  )
}

export function ScatterChartCard({ chart }) {
  if (!chart?.data?.length) return null
  return (
    <ChartShell
      chart={chart}
      unit={chart.y_label}
      footer={`Eje X: ${chart.x_label} · Eje Y: ${chart.y_label}. Se muestran hasta 400 puntos.`}
    >
      <ResponsiveContainer width="100%" height="100%">
        <ScatterChart margin={{ top: 6, right: 16, bottom: 26, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
          <XAxis
            type="number"
            dataKey="x"
            name={chart.x_label}
            tick={{ fontSize: 10 }}
            label={{ value: chart.x_label, position: 'insideBottom', offset: -14, fontSize: 10 }}
          />
          <YAxis type="number" dataKey="y" name={chart.y_label} tick={{ fontSize: 10 }} />
          <ZAxis range={[22, 22]} />
          <Tooltip {...TOOLTIP_STYLE} formatter={(value, name) => [value, name]} />
          <Scatter data={chart.data} fill="#2d6a4f" fillOpacity={0.65} />
        </ScatterChart>
      </ResponsiveContainer>
    </ChartShell>
  )
}

export function LineChartCard({ chart }) {
  if (!chart?.data?.length) return null
  return (
    <ChartShell chart={chart} unit="imágenes" footer="Serie construida con la fecha de captura declarada.">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={chart.data} margin={{ top: 6, right: 16, bottom: 26, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
          <XAxis dataKey="name" tick={{ fontSize: 10 }} angle={-18} textAnchor="end" height={44} />
          <YAxis tick={{ fontSize: 10 }} />
          <Tooltip {...TOOLTIP_STYLE} />
          <Line type="monotone" dataKey="value" name="Imágenes" stroke="#2d6a4f" strokeWidth={2} dot={{ r: 3 }} />
        </LineChart>
      </ResponsiveContainer>
    </ChartShell>
  )
}

function correlationColor(value) {
  if (value === null || value === undefined) return '#f1f5f9'
  const clamped = Math.max(-1, Math.min(1, value))
  if (clamped >= 0) {
    const alpha = 0.15 + clamped * 0.75
    return `rgba(45, 106, 79, ${alpha})`
  }
  const alpha = 0.15 + Math.abs(clamped) * 0.75
  return `rgba(201, 123, 74, ${alpha})`
}

export function HeatmapCard({ chart, note }) {
  if (!chart?.data?.length) return null
  return (
    <Card>
      <p className="text-xs font-bold uppercase tracking-wide text-brand-800">
        {chart.id} · {chart.title}
      </p>
      <p className="mb-2 text-[11px] text-slate-500">
        Coeficiente de Pearson entre −1 y 1. Verde: asociación directa; terracota: inversa.
      </p>
      <div className="overflow-x-auto">
        <table className="text-[10px]">
          <thead>
            <tr>
              <th className="sticky left-0 bg-white" />
              {chart.x_labels.map((label) => (
                <th key={label} className="h-20 w-14 p-1 align-bottom font-semibold text-slate-600">
                  <span className="block w-14 whitespace-normal leading-tight">{label}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {chart.y_labels.map((rowLabel, rowIndex) => (
              <tr key={rowLabel}>
                <th className="sticky left-0 bg-white p-1 pr-2 text-right font-semibold text-slate-600">
                  {rowLabel}
                </th>
                {chart.x_labels.map((columnLabel) => {
                  const cell = chart.data.find((item) => item.x === columnLabel && item.y === rowLabel)
                  return (
                    <td
                      key={`${rowLabel}-${columnLabel}`}
                      className="h-8 w-14 border border-white text-center tabular-nums text-slate-800"
                      style={{ backgroundColor: correlationColor(cell?.value) }}
                      title={`${rowLabel} × ${columnLabel}: ${cell?.value ?? 'sin dato'}`}
                    >
                      {cell?.value === null || cell?.value === undefined ? '—' : cell.value.toFixed(2)}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {note ? <p className="mt-2 text-[11px] text-slate-500">{note}</p> : null}
    </Card>
  )
}

export function MatrixCard({ chart }) {
  if (!chart?.data?.length) return null
  const max = Math.max(...chart.data.map((item) => item.value || 0), 1)
  return (
    <Card>
      <p className="text-xs font-bold uppercase tracking-wide text-brand-800">
        {chart.id} · {chart.title}
      </p>
      <p className="mb-2 text-[11px] text-slate-500">
        Número de imágenes por combinación de grupo (filas) y categoría (columnas).
      </p>
      <div className="overflow-x-auto">
        <table className="min-w-full text-[11px]">
          <thead>
            <tr>
              <th className="p-1 text-left font-semibold text-slate-600">Grupo</th>
              {chart.x_labels.map((label) => (
                <th key={label} className="p-1 text-center font-semibold text-slate-600">
                  {label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {chart.y_labels.map((rowLabel) => (
              <tr key={rowLabel}>
                <th className="p-1 text-left font-semibold text-slate-700">{rowLabel}</th>
                {chart.x_labels.map((columnLabel) => {
                  const cell = chart.data.find((item) => item.x === columnLabel && item.y === rowLabel)
                  const value = cell?.value ?? 0
                  return (
                    <td key={`${rowLabel}-${columnLabel}`} className="p-0.5 text-center">
                      <span
                        className="block rounded px-1 py-0.5 tabular-nums"
                        style={{ backgroundColor: value ? `rgba(45, 106, 79, ${0.1 + 0.55 * (value / max)})` : '#f8fafc' }}
                      >
                        {value || '·'}
                      </span>
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

export function ChartRenderer({ chart }) {
  if (!chart) return null
  switch (chart.kind) {
    case 'pie':
      return <DistributionChart chart={chart} />
    case 'histogram':
      return <HistogramChart chart={chart} />
    case 'boxplot':
      return <BoxPlotChart chart={chart} />
    case 'scatter':
      return <ScatterChartCard chart={chart} />
    case 'line':
      return <LineChartCard chart={chart} />
    case 'heatmap':
      return <HeatmapCard chart={chart} />
    case 'matrix':
      return <MatrixCard chart={chart} />
    default:
      return <DistributionChart chart={chart} />
  }
}
