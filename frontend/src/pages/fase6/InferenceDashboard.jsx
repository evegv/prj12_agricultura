import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Activity, AlertTriangle, Gauge, ScanLine, ShieldAlert } from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api } from '../../lib/api'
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
  useToast,
} from '../../components/ui'

const LEVEL_COLORS = { 0: '#2d6a4f', 1: '#58a377', 2: '#d69e2e', 3: '#c97b4a', 4: '#9b2c2c' }
const TOOLTIP = { contentStyle: { borderRadius: 10, border: '1px solid #d8e2dc', fontSize: 12 } }

export default function InferenceDashboard() {
  const toast = useToast()
  const [data, setData] = useState(null)
  const [drift, setDrift] = useState(null)
  const [days, setDays] = useState(7)
  const [loading, setLoading] = useState(true)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [dashboard, driftData] = await Promise.all([
        api.get('/inference/dashboard'),
        api.get('/inference/drift', { days }),
      ])
      setData(dashboard)
      setDrift(driftData)
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar el dashboard')
    } finally {
      setLoading(false)
    }
  }, [days, toast])

  useEffect(() => { load() }, [load])

  if (loading && !data) {
    return <div className="flex items-center justify-center gap-2 py-20 text-sm text-slate-500"><Spinner /> Cargando dashboard…</div>
  }
  if (!data) return <EmptyState message="Sin datos de inferencia" />

  const kpis = data.kpis
  const reliability = (data.calibration?.reliability || []).filter((row) => row.count > 0)
  const levelChart = data.by_level.map((row) => ({ nivel: `N${row.level}`, casos: row.count, level: row.level }))

  return (
    <div>
      <PageHeader
        icon={Activity}
        title="Dashboard de inferencia"
        subtitle="Módulos 07 y 10 · Volumen, severidad, incertidumbre, OOD, calibración y validación humana."
        actions={
          <>
            <Link className="btn-ghost" to="/inferencia"><ScanLine className="h-4 w-4" /> Nueva inferencia</Link>
            <button className="btn-ghost" onClick={load}>Actualizar</button>
          </>
        }
      />

      <div className="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <Stat label="Inferencias" value={kpis.inferences} hint={`${kpis.completed} completadas`} />
        <Stat label="Severidad alta" value={kpis.level_3} tone="amber" />
        <Stat label="Severidad crítica" value={kpis.level_4} tone="amber" />
        <Stat label="No determinadas" value={kpis.undetermined} />
        <Stat label="Incertidumbre elevada" value={kpis.high_uncertainty} tone={kpis.high_uncertainty ? 'amber' : 'brand'} />
        <Stat label="OOD" value={kpis.ood} tone={kpis.ood ? 'amber' : 'brand'} />
        <Stat label="Pendientes de validación" value={kpis.pending} />
        <Stat label="Confirmadas" value={kpis.confirmed} tone="brand" />
        <Stat label="No confirmadas" value={kpis.rejected} />
        <Stat label="Probabilidad media" value={kpis.mean_probability} />
      </div>

      <div className="mb-4 grid gap-4 lg:grid-cols-2">
        <Card>
          <SectionTitle hint="Distribución de casos por nivel de severidad.">Severidad</SectionTitle>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={levelChart} margin={{ top: 8, right: 12, bottom: 8, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                <XAxis dataKey="nivel" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 10 }} allowDecimals={false} />
                <Tooltip {...TOOLTIP} />
                <Bar dataKey="casos" radius={[6, 6, 0, 0]}>
                  {levelChart.map((row) => <Cell key={row.nivel} fill={LEVEL_COLORS[row.level]} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="mt-1 space-y-0.5 text-[10px] text-slate-600">
            {data.by_level.map((row) => <p key={row.level}>Nivel {row.level} · {row.label}: {row.count}</p>)}
          </div>
        </Card>

        <Card>
          <SectionTitle hint="Predicciones por clase.">Clases predichas</SectionTitle>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.by_class.map((row) => ({ clase: row.class_name, casos: row.count }))} margin={{ top: 8, right: 12, bottom: 30, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                <XAxis dataKey="clase" tick={{ fontSize: 9 }} interval={0} angle={-15} textAnchor="end" height={50} />
                <YAxis tick={{ fontSize: 10 }} allowDecimals={false} />
                <Tooltip {...TOOLTIP} />
                <Bar dataKey="casos" fill="#2d6a4f" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      <div className="mb-4 grid gap-4 lg:grid-cols-2">
        <Card>
          <SectionTitle hint="Diagrama de fiabilidad del modelo activo.">
            <span className="inline-flex items-center gap-1"><Gauge className="h-4 w-4" /> Calibración</span>
          </SectionTitle>
          {reliability.length ? (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={reliability} margin={{ top: 8, right: 12, bottom: 18, left: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                  <XAxis dataKey="confidence" tick={{ fontSize: 10 }} label={{ value: 'Confianza', position: 'insideBottom', offset: -8, fontSize: 10 }} />
                  <YAxis tick={{ fontSize: 10 }} domain={[0, 1]} />
                  <Tooltip {...TOOLTIP} />
                  <Line type="monotone" dataKey="accuracy" name="Exactitud" stroke="#2d6a4f" strokeWidth={1.8} dot={{ r: 2 }} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          ) : <p className="text-xs text-slate-500">Sin datos de calibración.</p>}
          <div className="mt-2 grid gap-2 sm:grid-cols-3">
            <Stat label="ECE" value={data.calibration?.ece ?? '—'} />
            <Stat label="MCE" value={data.calibration?.mce ?? '—'} />
            <Stat label="Brier" value={data.calibration?.brier ?? '—'} />
          </div>
          <p className="mt-2 text-[10px] text-slate-500">{data.calibration?.note}</p>
        </Card>

        <Card>
          <SectionTitle hint="PSI, KS y Jensen-Shannon entre el periodo de referencia y el actual.">
            <span className="inline-flex items-center gap-1"><ShieldAlert className="h-4 w-4" /> Deriva</span>
          </SectionTitle>
          <div className="mb-2 w-32">
            <Field label="Periodo (días)">
              <Select value={days} onChange={(value) => setDays(Number(value))}
                options={[{ value: 7, label: '7 días' }, { value: 14, label: '14 días' }, { value: 30, label: '30 días' }]} />
            </Field>
          </div>
          {drift?.available ? (
            <>
              <div className="grid gap-2 sm:grid-cols-3">
                <Stat label="PSI" value={drift.psi} />
                <Stat label="KS" value={drift.ks?.statistic} />
                <Stat label="Jensen-Shannon" value={drift.jensen_shannon} />
              </div>
              <p className="mt-2 text-[11px] text-slate-700">{drift.reading}</p>
              <p className="mt-1 text-[10px] text-slate-500">{drift.note}</p>
            </>
          ) : <p className="text-xs text-slate-500">{drift?.note || 'Sin datos suficientes.'}</p>}
        </Card>
      </div>

      <div className="mb-4 grid gap-4 lg:grid-cols-2">
        <Card>
          <SectionTitle>Interpretación automática</SectionTitle>
          <div className="space-y-2">
            {data.interpretations.map((item) => (
              <div key={item.id} className="rounded-lg border border-slate-200 p-2.5">
                <p className="text-xs font-bold text-brand-900">{item.id}. {item.title}</p>
                <p className="mt-1 text-[11px] leading-relaxed text-slate-700">{item.text}</p>
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <SectionTitle hint="Configuración vigente del motor de severidad.">Severidad configurada</SectionTitle>
          <div className="space-y-1 text-[11px] text-slate-700">
            {data.severity_config?.levels.map((row) => (
              <p key={row.level}>
                <strong>N{row.level} {row.label}</strong> · [{row.min_score}; {row.max_score}) · {row.action}
              </p>
            ))}
          </div>
          <p className="mt-2 text-[10px] text-slate-500">
            Peso total de los criterios: {data.severity_config?.total_weight} ·
            {' '}{data.severity_config?.weights_normalized ? 'normalizado' : 'revisar normalización'}
          </p>
          <Callout tone="info" title="Parámetros iniciales">{data.severity_config?.disclaimer}</Callout>
        </Card>
      </div>

      <Card className="mb-4">
        <SectionTitle hint="Los más recientes.">Últimas inferencias</SectionTitle>
        {data.latest.length ? (
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-8">
            {data.latest.map((row) => (
              <Link key={row.id} to={`/inferencia/${row.id}`} className="overflow-hidden rounded-lg border border-slate-200 hover:border-brand-400">
                {row.overlay ? <img src={row.overlay} alt={row.code} className="h-20 w-full object-cover" /> : null}
                <p className="p-1 font-mono text-[9px] text-slate-500">{row.code}</p>
              </Link>
            ))}
          </div>
        ) : <p className="text-xs text-slate-500">Sin inferencias.</p>}
      </Card>

      <Card>
        <SectionTitle><span className="inline-flex items-center gap-1"><AlertTriangle className="h-4 w-4" /> Limitaciones declaradas</span></SectionTitle>
        <ul className="list-disc space-y-1 pl-5 text-[11px] leading-relaxed text-slate-700">
          {data.limitations.map((item) => <li key={item}>{item}</li>)}
        </ul>
      </Card>
    </div>
  )
}
