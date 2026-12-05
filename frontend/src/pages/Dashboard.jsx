import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertTriangle,
  ArrowUpRight,
  ClipboardCheck,
  FileText,
  Layers,
  Package,
  RefreshCw,
  ShieldCheck,
  Sprout,
  Users,
  Wheat,
} from 'lucide-react'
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
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api } from '../lib/api'
import { RISK_COLORS, CHART_COLORS, formatNumber, percent } from '../lib/format'
import { Card, PageHeader, SectionTitle, Spinner, Stat, RiskBadge, Callout, Badge } from '../components/ui'

const CROPS = ['cacao', 'café', 'palma aceitera', 'arroz', 'maíz', 'papa', 'quinua', 'soya']

export default function Dashboard() {
  const [data, setData] = useState(null)
  const [catalogs, setCatalogs] = useState(null)
  const [model, setModel] = useState(null)
  const [highRisk, setHighRisk] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [filters, setFilters] = useState({ department: '', crop: '', date_from: '', date_to: '' })

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const query = Object.fromEntries(Object.entries(filters).filter(([, value]) => value))
      const [dashboard, catalogResponse] = await Promise.all([
        api.get('/dashboard', query),
        catalogs ? Promise.resolve(catalogs) : api.get('/meta/catalogs'),
      ])
      setData(dashboard)
      setCatalogs(catalogResponse)
      const [crit, alto] = await Promise.all([
        api.get('/risks', { risk_level: 'critico', page_size: 4 }),
        api.get('/risks', { risk_level: 'alto', page_size: 4 }),
      ])
      setHighRisk([...crit.items, ...alto.items].slice(0, 6))
      api.get('/ml/summary').then(setModel).catch(() => setModel(null))
    } catch (err) {
      setError(err.detail || 'No se pudieron cargar los indicadores')
    } finally {
      setLoading(false)
    }
  }, [filters, catalogs])

  useEffect(() => {
    load()
  }, [load])

  const kpis = data?.kpis
  const riskData = useMemo(
    () =>
      (data?.risk_distribution || []).map((item) => ({
        ...item,
        fill: RISK_COLORS[item.level] || '#a0aec0',
      })),
    [data],
  )

  return (
    <div>
      <PageHeader
        icon={Sprout}
        title="Panel principal"
        subtitle="Estado consolidado de la trazabilidad, la verificación documental y el riesgo ambiental de los lotes registrados."
        actions={
          <>
            <select
              value={filters.department}
              onChange={(event) => setFilters({ ...filters, department: event.target.value })}
              className="input w-auto min-w-[10rem]"
            >
              <option value="">Todos los departamentos</option>
              {(catalogs?.departments || []).map((department) => (
                <option key={department} value={department}>
                  {department}
                </option>
              ))}
            </select>
            <select
              value={filters.crop}
              onChange={(event) => setFilters({ ...filters, crop: event.target.value })}
              className="input w-auto min-w-[9rem]"
            >
              <option value="">Todos los cultivos</option>
              {CROPS.map((crop) => (
                <option key={crop} value={crop}>
                  {crop}
                </option>
              ))}
            </select>
            <button onClick={load} className="btn-ghost" title="Actualizar indicadores">
              <RefreshCw className="h-4 w-4" /> Actualizar
            </button>
          </>
        }
      />

      {error ? (
        <div className="mb-4">
          <Callout tone="danger">{error}</Callout>
        </div>
      ) : null}

      {loading && !data ? (
        <div className="flex items-center justify-center gap-2 py-20 text-sm text-slate-500">
          <Spinner /> Calculando indicadores…
        </div>
      ) : null}

      {kpis ? (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
            <Stat label="Productores" value={formatNumber(kpis.producers)} icon={Users} hint="personas naturales y jurídicas" />
            <Stat label="Unidades productivas" value={formatNumber(kpis.farm_units)} icon={Layers} hint="predios registrados" />
            <Stat label="Lotes" value={formatNumber(kpis.plots)} icon={Sprout} hint={`${formatNumber(kpis.events)} eventos`} />
            <Stat
              label="Trazabilidad completa"
              value={formatNumber(kpis.plots_complete)}
              suffix={`/ ${formatNumber(kpis.plots)}`}
              tone="brand"
              icon={ClipboardCheck}
              hint={percent(kpis.traceability_rate)}
            />
            <Stat
              label="Registros verificados"
              value={percent(kpis.verified_records_rate)}
              tone="sky"
              icon={ShieldCheck}
              hint="lotes con verificación aprobada"
            />
            <Stat
              label="Riesgo alto / crítico"
              value={formatNumber(kpis.high_risk_plots)}
              tone="red"
              icon={AlertTriangle}
              hint={`${formatNumber(kpis.pending_review)} pendientes de revisión`}
            />
          </div>

          <div className="mt-3 grid grid-cols-2 gap-3 md:grid-cols-4">
            <Stat label="Alertas abiertas" value={formatNumber(kpis.alerts_open)} tone="amber" icon={AlertTriangle} />
            <Stat label="Documentos" value={formatNumber(kpis.documents)} icon={FileText} hint={`${formatNumber(kpis.documents_expired)} vencidos`} />
            <Stat label="Evaluaciones de riesgo" value={formatNumber(kpis.risk_assessments)} icon={ShieldCheck} hint={`puntaje medio ${formatNumber(kpis.average_score, 1)}/100`} />
            <Stat label="Eventos de cadena" value={formatNumber(kpis.events)} icon={Package} />
          </div>

          <div className="mt-5 grid gap-4 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <SectionTitle hint="Eventos registrados por mes en el alcance de los filtros">
                Evolución de la actividad (últimos 12 meses)
              </SectionTitle>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={data.events_by_month} margin={{ top: 6, right: 12, bottom: 0, left: -18 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                    <XAxis dataKey="month" tick={{ fontSize: 10 }} stroke="#94a3b8" />
                    <YAxis tick={{ fontSize: 10 }} stroke="#94a3b8" allowDecimals={false} />
                    <Tooltip
                      contentStyle={{ borderRadius: 10, border: '1px solid #dceee1', fontSize: 12 }}
                      formatter={(value) => [formatNumber(value), 'Eventos']}
                    />
                    <Line type="monotone" dataKey="events" stroke="#2d6a4f" strokeWidth={2.5} dot={{ r: 3, fill: '#2d6a4f' }} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card>
              <SectionTitle hint="Última evaluación por lote">Distribución de riesgo</SectionTitle>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={riskData} margin={{ top: 6, right: 8, bottom: 0, left: -22 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                    <XAxis dataKey="label" tick={{ fontSize: 11 }} stroke="#94a3b8" />
                    <YAxis tick={{ fontSize: 10 }} stroke="#94a3b8" allowDecimals={false} />
                    <Tooltip
                      contentStyle={{ borderRadius: 10, border: '1px solid #dceee1', fontSize: 12 }}
                      formatter={(value) => [formatNumber(value), 'Lotes']}
                    />
                    <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                      {riskData.map((entry) => (
                        <Cell key={entry.level} fill={entry.fill} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          </div>

          <div className="mt-4">
            <Card>
              <SectionTitle hint="Altas de productores y lotes, y evaluaciones de riesgo realizadas por mes">
                Evolución de los indicadores por periodo
              </SectionTitle>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={data.records_by_month} margin={{ top: 6, right: 16, bottom: 0, left: -20 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                    <XAxis dataKey="month" tick={{ fontSize: 10 }} stroke="#94a3b8" />
                    <YAxis tick={{ fontSize: 10 }} stroke="#94a3b8" allowDecimals={false} />
                    <Tooltip
                      contentStyle={{ borderRadius: 10, border: '1px solid #dceee1', fontSize: 12 }}
                      formatter={(value, name) => [formatNumber(value), name]}
                    />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Line type="monotone" dataKey="producers" name="Productores" stroke="#2d6a4f" strokeWidth={2} dot={false} />
                    <Line type="monotone" dataKey="plots" name="Lotes" stroke="#58a377" strokeWidth={2} dot={false} />
                    <Line type="monotone" dataKey="risk_assessments" name="Evaluaciones de riesgo" stroke="#c97b4a" strokeWidth={2} dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </Card>
          </div>

          <div className="mt-4 grid gap-4 lg:grid-cols-3">
            <Card>
              <SectionTitle hint="Lotes registrados por departamento">Distribución territorial</SectionTitle>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={data.plots_by_department.slice(0, 8)}
                    layout="vertical"
                    margin={{ top: 0, right: 16, bottom: 0, left: 18 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
                    <XAxis type="number" tick={{ fontSize: 10 }} stroke="#94a3b8" allowDecimals={false} />
                    <YAxis type="category" dataKey="department" width={86} tick={{ fontSize: 10 }} stroke="#94a3b8" />
                    <Tooltip
                      contentStyle={{ borderRadius: 10, border: '1px solid #dceee1', fontSize: 12 }}
                      formatter={(value) => [formatNumber(value), 'Lotes']}
                    />
                    <Bar dataKey="plots" fill="#58a377" radius={[0, 5, 5, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card>
              <SectionTitle hint="Superficie por cultivo (ha)">Composición productiva</SectionTitle>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={data.plots_by_crop}
                      dataKey="area_ha"
                      nameKey="crop"
                      innerRadius={48}
                      outerRadius={82}
                      paddingAngle={2}
                    >
                      {data.plots_by_crop.map((entry, index) => (
                        <Cell key={entry.crop} fill={CHART_COLORS[index % CHART_COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip
                      contentStyle={{ borderRadius: 10, border: '1px solid #dceee1', fontSize: 12 }}
                      formatter={(value, name) => [`${formatNumber(value, 1)} ha`, name]}
                    />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card>
              <SectionTitle hint="Estado de verificación de los lotes">Verificación documental</SectionTitle>
              <ul className="space-y-2.5">
                {data.verification_distribution.map((item) => {
                  const total = data.verification_distribution.reduce((sum, row) => sum + row.count, 0) || 1
                  const share = Math.round((item.count / total) * 100)
                  return (
                    <li key={item.status}>
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-medium capitalize text-slate-700">{item.status}</span>
                        <span className="tabular-nums text-slate-500">
                          {formatNumber(item.count)} · {share}%
                        </span>
                      </div>
                      <div className="mt-1 h-2 overflow-hidden rounded-full bg-slate-100">
                        <div
                          className="h-full rounded-full bg-brand-500"
                          style={{ width: `${share}%` }}
                        />
                      </div>
                    </li>
                  )
                })}
              </ul>
              <div className="mt-4 rounded-lg bg-brand-50 px-3 py-2 text-[11px] leading-relaxed text-brand-900">
                <strong>Modelo activo:</strong>{' '}
                {model?.available ? (
                  <>
                    {model.selected} · v{model.version} · ROC-AUC{' '}
                    {formatNumber(model.selected_metrics?.roc_auc, 3)} · F1{' '}
                    {formatNumber(model.selected_metrics?.f1, 3)}
                  </>
                ) : (
                  'sin modelo cargado'
                )}
              </div>
            </Card>
          </div>

          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            <Card>
              <SectionTitle
                hint="Lotes con evaluación de riesgo alto o crítico"
                right={
                  <Link to="/riesgos" className="text-xs font-semibold text-brand-700 hover:underline">
                    Ver todos <ArrowUpRight className="inline h-3 w-3" />
                  </Link>
                }
              >
                Casos prioritarios para revisión
              </SectionTitle>
              {highRisk.length ? (
                <ul className="divide-y divide-slate-100">
                  {highRisk.map((item) => (
                    <li key={item.id} className="flex items-center justify-between gap-3 py-2.5">
                      <div className="min-w-0">
                        <Link
                          to={`/lotes/${item.plot_id}`}
                          className="truncate text-sm font-semibold text-brand-900 hover:underline"
                        >
                          {item.plot_code}
                        </Link>
                        <p className="text-[11px] text-slate-500">
                          Puntaje {formatNumber(item.risk_score, 1)} · confianza{' '}
                          {percent(item.confidence * 100, 0)} · {item.status.replace('_', ' ')}
                        </p>
                      </div>
                      <RiskBadge level={item.risk_level} />
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="py-6 text-center text-sm text-slate-500">
                  No hay evaluaciones de riesgo alto o crítico en el alcance actual.
                </p>
              )}
            </Card>

            <Card>
              <SectionTitle hint="Tipos de evento con mayor volumen">Composición de la cadena</SectionTitle>
              <ul className="space-y-2">
                {data.events_by_type.slice(0, 8).map((item) => {
                  const max = Math.max(...data.events_by_type.map((row) => row.count), 1)
                  return (
                    <li key={item.type} className="flex items-center gap-3">
                      <span className="w-40 shrink-0 truncate text-xs capitalize text-slate-600">
                        {item.type.replaceAll('_', ' ')}
                      </span>
                      <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-slate-100">
                        <div
                          className="h-full rounded-full bg-brand-400"
                          style={{ width: `${(item.count / max) * 100}%` }}
                        />
                      </div>
                      <span className="w-12 text-right text-xs tabular-nums text-slate-500">
                        {formatNumber(item.count)}
                      </span>
                    </li>
                  )
                })}
              </ul>
            </Card>
          </div>

          <div className="mt-4">
            <Callout tone="info" title="Sobre la interpretación de estos indicadores">
              {data.data_note} Una alerta de riesgo no demuestra por sí sola una infracción
              ambiental: todos los casos pasan por revisión humana documentada.
            </Callout>
          </div>
        </>
      ) : null}
    </div>
  )
}
