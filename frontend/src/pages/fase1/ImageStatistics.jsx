import { useCallback, useEffect, useMemo, useState } from 'react'
import { BarChart3, Download, FileSpreadsheet, Save } from 'lucide-react'
import { api, downloadBlob } from '../../lib/api'
import {
  Badge,
  Callout,
  Card,
  EmptyState,
  PageHeader,
  SectionTitle,
  Spinner,
  Stat,
  Tabs,
  useToast,
} from '../../components/ui'
import { ChartRenderer } from '../../components/charts'
import { DatasetSelect, SourceTypeBadge, formatNumber } from './shared'

export default function ImageStatistics() {
  const toast = useToast()
  const [datasets, setDatasets] = useState([])
  const [datasetId, setDatasetId] = useState(null)
  const [analysis, setAnalysis] = useState(null)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [tab, setTab] = useState('resumen')

  useEffect(() => {
    api.get('/images/catalogs').then((data) => {
      setDatasets(data.datasets || [])
      if (data.datasets?.length) setDatasetId((current) => current ?? data.datasets[0].id)
    })
  }, [])

  const load = useCallback(async () => {
    if (!datasetId) return
    setLoading(true)
    try {
      const data = await api.get('/image-stats/analysis', { dataset_id: datasetId })
      setAnalysis(data)
    } catch (err) {
      toast.error(err.detail || 'No se pudo calcular el análisis')
      setAnalysis(null)
    } finally {
      setLoading(false)
    }
  }, [datasetId, toast])

  useEffect(() => { load() }, [load])

  const dataset = useMemo(() => datasets.find((item) => item.id === datasetId) || null, [datasets, datasetId])

  const registerResult = async () => {
    setSaving(true)
    try {
      const response = await api.post('/image-stats/run', { dataset_id: datasetId, kind: 'descriptivo' })
      toast.success(`Resultado registrado (#${response.id}) con ${response.records_count} registros`)
    } catch (err) {
      toast.error(err.detail || 'No se pudo registrar el resultado')
    } finally {
      setSaving(false)
    }
  }

  const exportReport = async (format) => {
    try {
      const blob = await api.blob(`/image-stats/export?dataset_id=${datasetId}&format=${format}`)
      await downloadBlob(blob, `analisis-descriptivo.${format}`)
      toast.success(format === 'pdf' ? 'Reporte PDF generado con tablas, figuras e interpretaciones' : 'Reporte exportado')
    } catch (err) {
      toast.error(err.detail || 'No se pudo exportar el reporte')
    }
  }

  const explain = analysis?.explainability

  return (
    <div>
      <PageHeader
        icon={BarChart3}
        title="Análisis estadístico descriptivo"
        subtitle="Módulo 05 · Estadística descriptiva, tablas, gráficos interactivos, interpretación automática y explicabilidad de cada resultado."
        actions={
          <>
            <button className="btn-ghost" disabled={!analysis} onClick={() => exportReport('csv')}><Download className="h-4 w-4" /> CSV</button>
            <button className="btn-ghost" disabled={!analysis} onClick={() => exportReport('xlsx')}><FileSpreadsheet className="h-4 w-4" /> Excel</button>
            <button className="btn-ghost" disabled={!analysis} onClick={() => exportReport('pdf')}><Download className="h-4 w-4" /> PDF</button>
            <button className="btn-primary" disabled={!analysis || saving} onClick={registerResult}>
              {saving ? <Spinner /> : <Save className="h-4 w-4" />} Registrar resultado
            </button>
          </>
        }
      />

      <Card className="mb-4">
        <div className="grid gap-3 md:grid-cols-[1fr_auto]">
          <div>
            <span className="label">Dataset analizado</span>
            <DatasetSelect datasets={datasets} value={datasetId} onChange={setDatasetId} />
          </div>
          <div className="flex items-end gap-2 pb-1">
            {dataset ? <SourceTypeBadge type={dataset.source_type} /> : null}
            {analysis?.records ? <Badge tone="slate">{formatNumber(analysis.records)} registros</Badge> : null}
          </div>
        </div>
      </Card>

      {loading ? (
        <div className="flex items-center justify-center gap-2 py-12 text-sm text-slate-500"><Spinner /> Calculando estadísticas…</div>
      ) : !analysis || !analysis.records ? (
        <EmptyState message="El dataset no tiene registros" hint="Importe imágenes para poder calcular la estadística descriptiva." />
      ) : (
        <>
          {analysis.notes?.warnings?.length ? (
            <div className="mb-4 space-y-2">
              {analysis.notes.warnings.map((warning) => (
                <Callout key={warning} tone="warning">{warning}</Callout>
              ))}
            </div>
          ) : null}

          <div className="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Stat label="Registros analizados" value={formatNumber(analysis.records)} />
            <Stat label="Tablas generadas" value={analysis.tables.length} tone="sky" />
            <Stat label="Gráficos" value={analysis.charts.length} tone="violet" />
            <Stat label="Interpretaciones" value={analysis.interpretations.length} tone="amber" />
          </div>

          <Tabs
            tabs={[
              { value: 'resumen', label: 'Resumen' },
              { value: 'tablas', label: `Tablas (${analysis.tables.length})` },
              { value: 'graficos', label: `Gráficos (${analysis.charts.length})` },
              { value: 'interpretaciones', label: `Interpretación (${analysis.interpretations.length})` },
              { value: 'metodologia', label: 'Explicabilidad' },
            ]}
            active={tab}
            onChange={setTab}
          />

          {tab === 'resumen' ? (
            <div className="space-y-4">
              <Card>
                <SectionTitle hint="Medidas calculadas sobre las variables numéricas pertinentes; los nulos se excluyen por variable.">
                  Estadística descriptiva
                </SectionTitle>
                <div className="overflow-x-auto">
                  <table className="min-w-full text-[11px]">
                    <thead className="bg-slate-50">
                      <tr>
                        <th className="th">Variable</th>
                        <th className="th text-right">n</th>
                        <th className="th text-right">Media</th>
                        <th className="th text-right">Mediana</th>
                        <th className="th text-right">Moda</th>
                        <th className="th text-right">Mín.</th>
                        <th className="th text-right">Máx.</th>
                        <th className="th text-right">Desv. est.</th>
                        <th className="th text-right">Q1</th>
                        <th className="th text-right">Q3</th>
                        <th className="th text-right">IQR</th>
                        <th className="th text-right">Atípicos</th>
                      </tr>
                    </thead>
                    <tbody>
                      {analysis.descriptive.map((row) => (
                        <tr key={row.field} className="border-t border-slate-100">
                          <td className="td">
                            <span className="font-medium text-slate-800">{row.label}</span>
                            {row.unit ? <span className="ml-1 text-[10px] text-slate-400">({row.unit})</span> : null}
                          </td>
                          <td className="td text-right tabular-nums">{row.n}</td>
                          <td className="td text-right tabular-nums">{row.mean}</td>
                          <td className="td text-right tabular-nums">{row.median}</td>
                          <td className="td text-right tabular-nums">{row.mode ?? '—'}</td>
                          <td className="td text-right tabular-nums">{row.min}</td>
                          <td className="td text-right tabular-nums">{row.max}</td>
                          <td className="td text-right tabular-nums">{row.std}</td>
                          <td className="td text-right tabular-nums">{row.q1}</td>
                          <td className="td text-right tabular-nums">{row.q3}</td>
                          <td className="td text-right tabular-nums">{row.iqr}</td>
                          <td className="td text-right tabular-nums">{row.outliers}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <p className="mt-2 text-[11px] text-slate-500">
                  Fuente: {analysis.notes?.source} · n = {analysis.records}. Varianza y desviación con denominador n−1.
                </p>
              </Card>

              <div className="grid gap-4 lg:grid-cols-2">
                {analysis.interpretations.slice(0, 2).map((item) => (
                  <Card key={item.id}>
                    <p className="text-xs font-bold uppercase tracking-wide text-brand-800">
                      {item.id} · {item.title}
                    </p>
                    <p className="mt-1 text-sm leading-relaxed text-slate-700">{item.text}</p>
                    <p className="mt-2 text-[10px] uppercase tracking-wide text-slate-400">
                      Basado en: {item.tables.join(', ')}
                    </p>
                  </Card>
                ))}
              </div>
            </div>
          ) : null}

          {tab === 'tablas' ? (
            <div className="space-y-4">
              {analysis.tables.map((table) => (
                <Card key={table.id}>
                  <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
                    <div>
                      <p className="text-sm font-bold text-brand-900">Tabla {table.id}. {table.title}</p>
                      <p className="text-[11px] text-slate-500">
                        Unidad: {table.unit} · Registros: {formatNumber(table.total)} · Fuente: {table.source}
                      </p>
                    </div>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="min-w-full text-[11px]">
                      <thead className="bg-slate-50">
                        <tr>
                          {table.columns.map((column) => (
                            <th key={column} className="th">{column}</th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {table.rows.map((row, index) => (
                          <tr key={index} className="border-t border-slate-100">
                            {row.map((cell, cellIndex) => (
                              <td key={cellIndex} className={cellIndex === 0 ? 'td font-medium text-slate-800' : 'td tabular-nums'}>
                                {cell === null || cell === undefined ? '—' : cell}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  {analysis.interpretations
                    .filter((item) => item.tables.includes(table.id))
                    .map((item) => (
                      <p key={item.id} className="mt-2 rounded-lg bg-brand-50/70 px-3 py-2 text-[11px] leading-relaxed text-brand-900">
                        <span className="font-bold">Interpretación {item.id}.</span> {item.text}
                      </p>
                    ))}
                </Card>
              ))}
            </div>
          ) : null}

          {tab === 'graficos' ? (
            <div className="grid gap-4 lg:grid-cols-2">
              {analysis.charts.map((chart) => (
                <div key={chart.id} className={chart.kind === 'heatmap' || chart.kind === 'matrix' ? 'lg:col-span-2' : ''}>
                  <ChartRenderer chart={chart} />
                </div>
              ))}
            </div>
          ) : null}

          {tab === 'interpretaciones' ? (
            <div className="space-y-3">
              <Callout tone="info" title="Cómo leer estas interpretaciones">
                Se generan a partir de los mismos números que aparecen en las tablas y gráficos de esta página. Describen
                asociaciones y concentraciones; no demuestran causalidad ni riesgos ambientales.
              </Callout>
              {analysis.interpretations.map((item) => (
                <Card key={item.id}>
                  <div className="flex items-start justify-between gap-3">
                    <p className="text-sm font-bold text-brand-900">{item.id}. {item.title}</p>
                    <Badge tone="slate">{item.tables.join(' · ')}</Badge>
                  </div>
                  <p className="mt-1.5 text-sm leading-relaxed text-slate-700">{item.text}</p>
                </Card>
              ))}
            </div>
          ) : null}

          {tab === 'metodologia' && explain ? (
            <div className="space-y-4">
              <div className="grid gap-3 md:grid-cols-3">
                <Card>
                  <p className="text-xs font-bold uppercase tracking-wide text-brand-800">Estadística descriptiva</p>
                  <p className="mt-1 text-xs leading-relaxed text-slate-600">{explain.descriptive_vs_explainability.estadistica_descriptiva}</p>
                </Card>
                <Card>
                  <p className="text-xs font-bold uppercase tracking-wide text-brand-800">Interpretabilidad</p>
                  <p className="mt-1 text-xs leading-relaxed text-slate-600">{explain.descriptive_vs_explainability.interpretabilidad}</p>
                </Card>
                <Card>
                  <p className="text-xs font-bold uppercase tracking-wide text-brand-800">Explicabilidad</p>
                  <p className="mt-1 text-xs leading-relaxed text-slate-600">{explain.descriptive_vs_explainability.explicabilidad}</p>
                </Card>
              </div>

              <Card>
                <SectionTitle hint={`Registros analizados: ${formatNumber(explain.records)} · Variables: ${explain.variables.length}`}>
                  Fórmulas utilizadas
                </SectionTitle>
                <table className="min-w-full text-[11px]">
                  <thead className="bg-slate-50">
                    <tr>
                      <th className="th w-48">Medida</th>
                      <th className="th">Fórmula</th>
                    </tr>
                  </thead>
                  <tbody>
                    {explain.formulas.map((formula) => (
                      <tr key={formula.name} className="border-t border-slate-100">
                        <td className="td font-medium text-slate-800">{formula.name}</td>
                        <td className="td font-mono text-slate-700">{formula.formula}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </Card>

              <div className="grid gap-4 lg:grid-cols-2">
                <Card>
                  <SectionTitle hint="Variables consideradas en el cálculo.">Variables</SectionTitle>
                  <div className="flex flex-wrap gap-1.5">
                    {explain.variables.map((variable) => (
                      <Badge key={`${variable.type}-${variable.field}`} tone={variable.type === 'numérica' ? 'blue' : 'slate'}>
                        {variable.label}
                        {variable.unit && variable.unit !== 'categoría' ? ` (${variable.unit})` : ''}
                      </Badge>
                    ))}
                  </div>
                </Card>
                <Card>
                  <SectionTitle>Tratamiento y exclusiones</SectionTitle>
                  <dl className="space-y-2 text-[11px] text-slate-700">
                    <div>
                      <dt className="font-bold text-brand-900">Valores faltantes</dt>
                      <dd>{explain.missing_handling}</dd>
                    </div>
                    <div>
                      <dt className="font-bold text-brand-900">Criterios de exclusión</dt>
                      <dd>{explain.exclusions.join(' · ')}</dd>
                    </div>
                    <div>
                      <dt className="font-bold text-brand-900">Agrupamiento</dt>
                      <dd>{explain.grouping}</dd>
                    </div>
                    <div>
                      <dt className="font-bold text-brand-900">Justificación de alertas</dt>
                      <dd>{explain.alert_justification}</dd>
                    </div>
                  </dl>
                </Card>
              </div>

              <Card>
                <SectionTitle>Limitaciones de la interpretación</SectionTitle>
                <ul className="list-disc space-y-1 pl-5 text-[11px] leading-relaxed text-slate-700">
                  {explain.limitations.map((limitation) => (
                    <li key={limitation}>{limitation}</li>
                  ))}
                </ul>
              </Card>
            </div>
          ) : null}
        </>
      )}
    </div>
  )
}
