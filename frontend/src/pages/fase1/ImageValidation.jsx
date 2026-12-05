import { useCallback, useEffect, useState } from 'react'
import { BadgeCheck, Download, PlayCircle, ShieldAlert } from 'lucide-react'
import { api, downloadBlob } from '../../lib/api'
import {
  Badge,
  Callout,
  Card,
  DataTable,
  EmptyState,
  Field,
  PageHeader,
  Pagination,
  SectionTitle,
  Select,
  Spinner,
  Stat,
  useToast,
} from '../../components/ui'
import { DatasetSelect, formatNumber } from './shared'

const PAGE_SIZE = 20

const SEVERITY_TONE = { error: 'red', advertencia: 'amber', info: 'slate' }
const STATUS_TONE = { invalido: 'red', observado: 'amber', valido: 'green' }

export default function ImageValidation() {
  const toast = useToast()
  const [datasets, setDatasets] = useState([])
  const [datasetId, setDatasetId] = useState(null)
  const [report, setReport] = useState(null)
  const [groups, setGroups] = useState(null)
  const [runs, setRuns] = useState([])
  const [findings, setFindings] = useState(null)
  const [page, setPage] = useState(1)
  const [kind, setKind] = useState('')
  const [severity, setSeverity] = useState('')
  const [verifyFiles, setVerifyFiles] = useState(true)
  const [running, setRunning] = useState(false)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api.get('/images/catalogs').then((data) => {
      setDatasets(data.datasets || [])
      if (data.datasets?.length) setDatasetId((current) => current ?? data.datasets[0].id)
    })
  }, [])

  const loadReport = useCallback(async () => {
    if (!datasetId) return
    setLoading(true)
    try {
      const [latest, groupData, runList] = await Promise.all([
        api.get('/image-validation/report', { dataset_id: datasetId }).catch(() => null),
        api.get('/image-validation/groups', { dataset_id: datasetId }).catch(() => null),
        api.get('/image-validation/runs', { dataset_id: datasetId, page_size: 10 }).catch(() => ({ items: [] })),
      ])
      setReport(latest)
      setGroups(groupData)
      setRuns(runList.items || [])
      if (latest?.id) {
        const detail = await api.get(`/image-validation/runs/${latest.id}`, {
          page: 1,
          page_size: PAGE_SIZE,
          kind: kind || undefined,
          severity: severity || undefined,
        })
        setFindings(detail)
      } else {
        setFindings(null)
      }
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar la validación')
    } finally {
      setLoading(false)
    }
  }, [datasetId, kind, severity, toast])

  useEffect(() => { loadReport() }, [loadReport])

  const runValidation = async () => {
    if (!datasetId) return
    setRunning(true)
    try {
      const result = await api.post('/image-validation/run', { dataset_id: datasetId, verify_files: verifyFiles })
      toast.success(`Validación completada: ${result.totals.valid} válidos, ${result.totals.observed} observados, ${result.totals.invalid} inválidos`)
      setPage(1)
      await loadReport()
    } catch (err) {
      toast.error(err.detail || 'No se pudo ejecutar la validación')
    } finally {
      setRunning(false)
    }
  }

  const changePage = async (nextPage) => {
    setPage(nextPage)
    if (!report?.id) return
    try {
      const detail = await api.get(`/image-validation/runs/${report.id}`, {
        page: nextPage,
        page_size: PAGE_SIZE,
        kind: kind || undefined,
        severity: severity || undefined,
      })
      setFindings(detail)
    } catch (err) {
      toast.error(err.detail || 'No se pudieron cargar los hallazgos')
    }
  }

  const applyFilter = async (nextKind, nextSeverity) => {
    setKind(nextKind)
    setSeverity(nextSeverity)
    setPage(1)
    if (!report?.id) return
    try {
      const detail = await api.get(`/image-validation/runs/${report.id}`, {
        page: 1,
        page_size: PAGE_SIZE,
        kind: nextKind || undefined,
        severity: nextSeverity || undefined,
      })
      setFindings(detail)
    } catch (err) {
      toast.error(err.detail || 'No se pudieron filtrar los hallazgos')
    }
  }

  const exportReport = async (format) => {
    try {
      const blob = await api.blob(`/image-validation/export?dataset_id=${datasetId}&format=${format}`)
      await downloadBlob(blob, `validacion-${datasetId}.${format}`)
      toast.success('Reporte exportado')
    } catch (err) {
      toast.error(err.detail || 'No se pudo exportar el reporte')
    }
  }

  const totals = report?.totals || {}

  return (
    <div>
      <PageHeader
        icon={ShieldAlert}
        title="Validación de grupos y calidad"
        subtitle="Módulo 04 · Validación estructural, de grupos y de calidad visual con estados por registro, reporte y recomendaciones."
        actions={
          <>
            <button className="btn-ghost" disabled={!report} onClick={() => exportReport('csv')}><Download className="h-4 w-4" /> CSV</button>
            <button className="btn-ghost" disabled={!report} onClick={() => exportReport('xlsx')}><Download className="h-4 w-4" /> Excel</button>
            <button className="btn-ghost" disabled={!report} onClick={() => exportReport('pdf')}><Download className="h-4 w-4" /> PDF</button>
            <button className="btn-primary" onClick={runValidation} disabled={running || !datasetId}>
              {running ? <Spinner /> : <PlayCircle className="h-4 w-4" />} Ejecutar validación
            </button>
          </>
        }
      />

      <Card className="mb-4">
        <div className="grid gap-3 md:grid-cols-3">
          <div>
            <span className="label">Dataset</span>
            <DatasetSelect datasets={datasets} value={datasetId} onChange={(value) => { setDatasetId(value); setPage(1) }} />
          </div>
          <div className="flex items-end pb-2">
            <label className="inline-flex items-center gap-2 text-xs text-slate-700">
              <input type="checkbox" checked={verifyFiles} onChange={(event) => setVerifyFiles(event.target.checked)} />
              Verificar la huella SHA-256 de cada archivo (detecta alteraciones)
            </label>
          </div>
          <div className="text-right text-[11px] text-slate-500">
            {report ? (
              <>
                Última ejecución: <span className="font-semibold">#{report.id}</span> ·{' '}
                {String(report.finished_at || report.started_at || '').slice(0, 19).replace('T', ' ')} ·{' '}
                {report.duration_ms} ms
              </>
            ) : (
              'Sin validaciones ejecutadas'
            )}
          </div>
        </div>
      </Card>

      {loading ? (
        <div className="flex items-center justify-center gap-2 py-12 text-sm text-slate-500"><Spinner /> Cargando…</div>
      ) : !report ? (
        <EmptyState
          message="El dataset todavía no tiene validaciones"
          hint="Ejecute la validación para obtener estados, hallazgos y recomendaciones."
          icon={BadgeCheck}
        />
      ) : (
        <>
          <div className="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Stat label="Registros evaluados" value={formatNumber(totals.evaluated)} />
            <Stat label="Válidos" value={formatNumber(totals.valid)} hint={`${(totals.valid_pct * 100).toFixed(1)}% del total`} tone="brand" />
            <Stat label="Observados" value={formatNumber(totals.observed)} tone="amber" />
            <Stat label="Inválidos" value={formatNumber(totals.invalid)} tone="red" />
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <SectionTitle hint="Cada problema proviene de una regla con umbral explícito.">
                Principales problemas ({report.problems?.length || 0})
              </SectionTitle>
              {report.problems?.length ? (
                <div className="overflow-x-auto">
                  <table className="min-w-full text-[11px]">
                    <thead className="bg-slate-50">
                      <tr>
                        <th className="th">Problema</th>
                        <th className="th text-right">Registros</th>
                        <th className="th">Recomendación</th>
                      </tr>
                    </thead>
                    <tbody>
                      {report.problems.map((problem) => (
                        <tr key={problem.rule} className="border-t border-slate-100">
                          <td className="td font-medium text-slate-800">{problem.label}</td>
                          <td className="td text-right tabular-nums">{problem.count}</td>
                          <td className="td text-slate-600">{problem.recommendation}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="text-xs text-slate-500">No se identificaron problemas.</p>
              )}
            </Card>

            <Card>
              <SectionTitle hint={groups?.criteria}>Balance de grupos</SectionTitle>
              {groups?.groups?.length ? (
                <table className="min-w-full text-[11px]">
                  <thead className="bg-slate-50">
                    <tr>
                      <th className="th">Grupo</th>
                      <th className="th text-right">Imágenes</th>
                      <th className="th text-right">Participación</th>
                      <th className="th">Estado</th>
                    </tr>
                  </thead>
                  <tbody>
                    {groups.groups.map((group) => (
                      <tr key={group.group_id} className="border-t border-slate-100">
                        <td className="td">
                          <span className="font-medium text-slate-800">{group.name}</span>
                          {group.expected_category ? (
                            <span className="ml-1 text-[10px] text-slate-400">· espera {group.expected_category}</span>
                          ) : null}
                        </td>
                        <td className="td text-right tabular-nums">{group.images}</td>
                        <td className="td text-right tabular-nums">{(group.share * 100).toFixed(1)}%</td>
                        <td className="td">
                          <Badge tone={group.empty ? 'red' : group.balanced ? 'green' : 'amber'}>
                            {group.empty ? 'vacío' : group.balanced ? 'balanceado' : 'desbalanceado'}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <p className="text-xs text-slate-500">Sin grupos definidos.</p>
              )}
              {groups && groups.without_group ? (
                <p className="mt-2 text-[11px] text-slate-500">{groups.without_group} imágenes sin grupo asignado.</p>
              ) : null}
            </Card>
          </div>

          <Card className="mt-4">
            <SectionTitle
              hint="Hallazgo por regla incumplida; cada fila es rastreable hasta su ejecución."
              right={
                <div className="flex flex-wrap gap-2">
                  <Select
                    value={kind}
                    onChange={(value) => applyFilter(value, severity)}
                    options={[
                      { value: 'estructural', label: 'Estructural' },
                      { value: 'grupo', label: 'Grupos' },
                      { value: 'calidad_visual', label: 'Calidad visual' },
                    ]}
                    placeholder="Todos los tipos"
                    className="w-40"
                  />
                  <Select
                    value={severity}
                    onChange={(value) => applyFilter(kind, value)}
                    options={[
                      { value: 'error', label: 'Error' },
                      { value: 'advertencia', label: 'Advertencia' },
                      { value: 'info', label: 'Informativo' },
                    ]}
                    placeholder="Toda severidad"
                    className="w-40"
                  />
                </div>
              }
            >
              Hallazgos
            </SectionTitle>
            <DataTable
              columns={[
                { key: 'rule', header: 'Regla', render: (row) => <span className="font-mono text-[11px]">{row.rule}</span> },
                { key: 'kind', header: 'Tipo', render: (row) => <Badge tone="slate">{row.kind}</Badge> },
                { key: 'severity', header: 'Severidad', render: (row) => <Badge tone={SEVERITY_TONE[row.severity]}>{row.severity}</Badge> },
                { key: 'status', header: 'Resultado', render: (row) => <Badge tone={STATUS_TONE[row.status]}>{row.status}</Badge> },
                { key: 'image', header: 'Registro', render: (row) => (row.image_id ? `#${row.image_id}` : row.group_id ? `grupo #${row.group_id}` : '—') },
                { key: 'detail', header: 'Detalle', render: (row) => <span className="text-[11px] text-slate-600">{row.detail}</span> },
              ]}
              rows={findings?.findings?.items || []}
              empty="Sin hallazgos con los filtros aplicados"
            />
            {findings?.findings ? (
              <Pagination
                page={findings.findings.page}
                pages={findings.findings.pages}
                total={findings.findings.total}
                pageSize={PAGE_SIZE}
                onChange={changePage}
              />
            ) : null}
          </Card>

          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            <Callout tone="info" title="Criterio de clasificación">
              {report.criteria}
            </Callout>
            <Callout tone="warning" title="Limitaciones">
              {report.limitations}
            </Callout>
          </div>

          <Card className="mt-4">
            <SectionTitle hint="Cada ejecución conserva sus totales y hallazgos.">Historial de validaciones</SectionTitle>
            {runs.length ? (
              <table className="min-w-full text-[11px]">
                <thead className="bg-slate-50">
                  <tr>
                    <th className="th">Ejecución</th>
                    <th className="th">Fecha</th>
                    <th className="th text-right">Evaluados</th>
                    <th className="th text-right">Válidos</th>
                    <th className="th text-right">Observados</th>
                    <th className="th text-right">Inválidos</th>
                    <th className="th text-right">Hallazgos</th>
                    <th className="th text-right">Duración</th>
                  </tr>
                </thead>
                <tbody>
                  {runs.map((run) => (
                    <tr key={run.id} className="border-t border-slate-100">
                      <td className="td font-mono">#{run.id}</td>
                      <td className="td whitespace-nowrap">{String(run.started_at || '').slice(0, 19).replace('T', ' ')}</td>
                      <td className="td text-right tabular-nums">{run.totals?.evaluated ?? '—'}</td>
                      <td className="td text-right tabular-nums">{run.totals?.valid ?? '—'}</td>
                      <td className="td text-right tabular-nums">{run.totals?.observed ?? '—'}</td>
                      <td className="td text-right tabular-nums">{run.totals?.invalid ?? '—'}</td>
                      <td className="td text-right tabular-nums">{run.findings_count}</td>
                      <td className="td text-right tabular-nums">{run.duration_ms} ms</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="text-xs text-slate-500">Sin ejecuciones registradas.</p>
            )}
          </Card>
        </>
      )}
    </div>
  )
}
