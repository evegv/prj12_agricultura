import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from 'recharts'
import { Card } from './ui'

export const SERIES = ['#1a3d2b', '#2d6a4f', '#58a377', '#8bc3a0', '#c97b4a', '#d69e2e', '#2b6cb0', '#6b7280']

const TOOLTIP = {
  contentStyle: { borderRadius: 10, border: '1px solid #d8e2dc', fontSize: 12 },
  labelStyle: { fontWeight: 700, color: '#1a3d2b' },
}

function Shell({ title, hint, children, height = 'h-64', footer }) {
  return (
    <Card className="flex flex-col">
      <div className="mb-2">
        <p className="text-xs font-bold uppercase tracking-wide text-brand-800">{title}</p>
        {hint ? <p className="text-[11px] text-slate-500">{hint}</p> : null}
      </div>
      <div className={`${height} w-full`}>{children}</div>
      {footer ? <p className="mt-2 text-[11px] text-slate-500">{footer}</p> : null}
    </Card>
  )
}

/** Evolución de una o varias series por época. */
export function TrainingCurves({ series, title = 'Pérdida de entrenamiento', hint = '' }) {
  const folds = series || []
  if (!folds.length) return null
  const maxEpoch = Math.max(...folds.flatMap((fold) => fold.points.map((point) => point.epoch)))
  const data = []
  for (let epoch = 1; epoch <= maxEpoch; epoch += 1) {
    const row = { epoch }
    folds.forEach((fold) => {
      const point = fold.points.find((item) => item.epoch === epoch)
      if (point) row[`fold${fold.fold}`] = point.loss
    })
    data.push(row)
  }
  return (
    <Shell title={title} hint={hint}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 6, right: 12, bottom: 18, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
          <XAxis dataKey="epoch" tick={{ fontSize: 10 }} label={{ value: 'época', position: 'insideBottom', offset: -10, fontSize: 10 }} />
          <YAxis tick={{ fontSize: 10 }} />
          <Tooltip {...TOOLTIP} />
          <Legend verticalAlign="top" height={24} iconSize={8} wrapperStyle={{ fontSize: 10 }} />
          {folds.map((fold, index) => (
            <Line
              key={fold.fold}
              type="monotone"
              dataKey={`fold${fold.fold}`}
              name={`Fold ${fold.fold}`}
              stroke={SERIES[index % SERIES.length]}
              dot={false}
              strokeWidth={1.6}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </Shell>
  )
}

export function FoldBars({ folds, metric = 'f1_macro', title = 'F1 macro por fold externo' }) {
  if (!folds?.length) return null
  const data = folds.map((fold) => ({ name: `Fold ${fold.fold}`, value: fold.metrics?.[metric] ?? 0 }))
  return (
    <Shell title={title} hint="Evaluación externa única de cada fold" footer="Fuente: predicciones sobre outer_val de cada fold.">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 6, right: 12, bottom: 12, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" vertical={false} />
          <XAxis dataKey="name" tick={{ fontSize: 10 }} />
          <YAxis domain={[0, 1]} tick={{ fontSize: 10 }} />
          <Tooltip {...TOOLTIP} />
          <Bar dataKey="value" fill="#2d6a4f" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </Shell>
  )
}

export function ConfusionHeatmap({ matrix, classes }) {
  if (!matrix?.length || !classes?.length) return null
  const max = Math.max(...matrix.flat(), 1)
  return (
    <Card>
      <p className="text-xs font-bold uppercase tracking-wide text-brand-800">Matriz de confusión agregada</p>
      <p className="mb-2 text-[11px] text-slate-500">Suma de los cinco folds externos · filas: clase real · columnas: predicción</p>
      <div className="overflow-x-auto">
        <table className="text-[11px]">
          <thead>
            <tr>
              <th className="p-1" />
              {classes.map((name) => (
                <th key={name} className="p-1 text-center font-semibold text-slate-600">{name}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {matrix.map((row, rowIndex) => (
              <tr key={classes[rowIndex]}>
                <th className="p-1 pr-2 text-right font-semibold text-slate-600">{classes[rowIndex]}</th>
                {row.map((value, columnIndex) => (
                  <td key={`${rowIndex}-${columnIndex}`} className="p-0.5">
                    <div
                      className="grid h-9 w-14 place-items-center rounded tabular-nums"
                      style={{
                        backgroundColor: value ? `rgba(45, 106, 79, ${0.12 + 0.75 * (value / max)})` : '#f8fafc',
                        color: value / max > 0.55 ? 'white' : '#1f2937',
                      }}
                      title={`${classes[rowIndex]} → ${classes[columnIndex]}: ${value}`}
                    >
                      {value}
                    </div>
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

export function RocChart({ roc }) {
  if (!roc || !Object.keys(roc).length) return null
  const classes = Object.keys(roc)
  const data = []
  for (let index = 0; index <= 40; index += 1) {
    const x = index / 40
    const row = { fpr: Number(x.toFixed(3)) }
    classes.forEach((name) => {
      const curve = roc[name]
      const position = Math.min(curve.fpr.length - 1, Math.round(x * (curve.fpr.length - 1)))
      row[name] = curve.tpr[position]
    })
    data.push(row)
  }
  return (
    <Shell title="Curvas ROC one-vs-rest" hint="Probabilidades de outer_val agrupadas de los cinco folds">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 6, right: 12, bottom: 18, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
          <XAxis dataKey="fpr" tick={{ fontSize: 10 }} label={{ value: 'Falsos positivos', position: 'insideBottom', offset: -10, fontSize: 10 }} />
          <YAxis tick={{ fontSize: 10 }} />
          <Tooltip {...TOOLTIP} />
          <Legend verticalAlign="top" height={24} iconSize={8} wrapperStyle={{ fontSize: 10 }} />
          {classes.map((name, index) => (
            <Line
              key={name}
              type="monotone"
              dataKey={name}
              name={`${name} (AUC ${roc[name].auc})`}
              stroke={SERIES[index % SERIES.length]}
              dot={false}
              strokeWidth={1.6}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </Shell>
  )
}

export function OptunaChart({ series }) {
  const folds = (series || []).filter((fold) => fold.points?.length)
  if (!folds.length) return null
  const maxTrial = Math.max(...folds.flatMap((fold) => fold.points.map((point) => point.trial)))
  const data = []
  for (let trial = 1; trial <= maxTrial; trial += 1) {
    const row = { trial }
    folds.forEach((fold) => {
      const point = fold.points.find((item) => item.trial === trial)
      if (point) row[`fold${fold.fold}`] = point.best
    })
    data.push(row)
  }
  return (
    <Shell title="Optuna · mejor valor interno acumulado" hint="Media de la métrica en los tres folds internos">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 6, right: 12, bottom: 18, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
          <XAxis dataKey="trial" tick={{ fontSize: 10 }} label={{ value: 'trial', position: 'insideBottom', offset: -10, fontSize: 10 }} />
          <YAxis tick={{ fontSize: 10 }} />
          <Tooltip {...TOOLTIP} />
          <Legend verticalAlign="top" height={24} iconSize={8} wrapperStyle={{ fontSize: 10 }} />
          {folds.map((fold, index) => (
            <Line
              key={fold.fold}
              type="monotone"
              dataKey={`fold${fold.fold}`}
              name={`Fold ${fold.fold}`}
              stroke={SERIES[index % SERIES.length]}
              dot={{ r: 2 }}
              strokeWidth={1.6}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </Shell>
  )
}

export function CalibrationChart({ bins }) {
  if (!bins?.length) return null
  return (
    <Shell title="Calibración de probabilidades" hint="Confianza media frente a frecuencia de acierto">
      <ResponsiveContainer width="100%" height="100%">
        <ScatterChart margin={{ top: 6, right: 12, bottom: 18, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
          <XAxis type="number" dataKey="predicted" domain={[0, 1]} tick={{ fontSize: 10 }} name="confianza" />
          <YAxis type="number" dataKey="observed" domain={[0, 1]} tick={{ fontSize: 10 }} name="acierto" />
          <ZAxis range={[60, 60]} />
          <Tooltip {...TOOLTIP} />
          <Scatter data={bins} fill="#2d6a4f" />
        </ScatterChart>
      </ResponsiveContainer>
    </Shell>
  )
}

export function MetricComparison({ values }) {
  const data = Object.entries(values || {}).map(([key, value]) => ({ name: key, value: value ?? 0 }))
  if (!data.length) return null
  return (
    <Shell title="Perfil de métricas externas" hint="Media entre los folds externos">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} layout="vertical" margin={{ top: 4, right: 20, bottom: 4, left: 40 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" horizontal={false} />
          <XAxis type="number" domain={[0, 1]} tick={{ fontSize: 10 }} />
          <YAxis type="category" dataKey="name" tick={{ fontSize: 9 }} width={110} />
          <Tooltip {...TOOLTIP} />
          <Bar dataKey="value" fill="#58a377" radius={[0, 4, 4, 0]}>
            {data.map((entry, index) => (
              <Cell key={entry.name} fill={entry.value >= 0.75 ? '#2d6a4f' : entry.value >= 0.5 ? '#58a377' : '#c97b4a'} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </Shell>
  )
}
