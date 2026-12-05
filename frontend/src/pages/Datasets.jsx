import { useCallback, useEffect, useState } from 'react'
import { Database, ExternalLink, Plus, Pencil, ShieldCheck } from 'lucide-react'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import {
  Badge,
  Callout,
  Card,
  DataTable,
  Field,
  Modal,
  PageHeader,
  Pagination,
  SectionTitle,
  Spinner,
  Stat,
  useToast,
} from '../components/ui'

const TYPE_TONE = { real: 'green', sintetico: 'purple', derivado: 'blue', referencia: 'amber' }
const TYPE_LABEL = { real: 'Dato real', sintetico: 'Sintético', derivado: 'Derivado', referencia: 'Referencia' }
const QUALITY_TONE = {
  verificado: 'green',
  parcial: 'amber',
  pendiente: 'red',
  referencia: 'amber',
  sintetico: 'purple',
}
const QUALITY_LABEL = {
  verificado: 'Calidad verificada',
  parcial: 'Calidad parcial',
  pendiente: 'Pendiente de incorporar',
  referencia: 'Capa de referencia',
  sintetico: 'Datos sintéticos',
}

const EMPTY = {
  code: '',
  name: '',
  provider: '',
  source_type: 'referencia',
  license: '',
  license_url: '',
  access_url: '',
  download_date: '',
  coverage_period: '',
  variables: '',
  records_count: '',
  quality_status: 'pendiente',
  quality_notes: '',
  update_frequency: '',
  used_by_modules: '',
  is_incorporated: false,
}

export default function Datasets() {
  const { hasPermission } = useAuth()
  const toast = useToast()
  const canWrite = hasPermission('datasets:write')

  const [rows, setRows] = useState([])
  const [summary, setSummary] = useState(null)
  const [total, setTotal] = useState(0)
  const [pages, setPages] = useState(1)
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(true)
  const [modal, setModal] = useState(null)
  const [form, setForm] = useState(EMPTY)
  const [saving, setSaving] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [response, summaryData] = await Promise.all([
        api.get('/datasets', { page, page_size: 10 }),
        api.get('/datasets/summary'),
      ])
      setRows(response.items)
      setTotal(response.total)
      setPages(response.pages)
      setSummary(summaryData)
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar el catálogo de datos')
    } finally {
      setLoading(false)
    }
  }, [page, toast])

  useEffect(() => {
    load()
  }, [load])

  const openCreate = () => {
    setForm(EMPTY)
    setModal({ mode: 'create' })
  }

  const openEdit = (row) => {
    setForm({
      ...EMPTY,
      ...row,
      license_url: row.license_url || '',
      access_url: row.access_url || '',
      download_date: row.download_date || '',
      coverage_period: row.coverage_period || '',
      quality_notes: row.quality_notes || '',
      update_frequency: row.update_frequency || '',
      records_count: row.records_count ?? '',
      variables: (row.variables || []).join('\n'),
      used_by_modules: (row.used_by_modules || []).join(', '),
    })
    setModal({ mode: 'edit', id: row.id })
  }

  const submit = async (event) => {
    event.preventDefault()
    setSaving(true)
    try {
      const payload = {
        ...form,
        license_url: form.license_url || null,
        access_url: form.access_url || null,
        download_date: form.download_date || null,
        coverage_period: form.coverage_period || null,
        quality_notes: form.quality_notes || null,
        update_frequency: form.update_frequency || null,
        records_count: form.records_count === '' ? null : Number(form.records_count),
        variables: form.variables.split('\n').map((item) => item.trim()).filter(Boolean),
        used_by_modules: form.used_by_modules.split(',').map((item) => item.trim()).filter(Boolean),
      }
      if (modal.mode === 'create') {
        await api.post('/datasets', payload)
        toast.success('Fuente registrada')
      } else {
        const { code, ...rest } = payload
        await api.patch(`/datasets/${modal.id}`, rest)
        toast.success('Fuente actualizada')
      }
      setModal(null)
      load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo guardar la fuente')
    } finally {
      setSaving(false)
    }
  }

  const columns = [
    {
      key: 'name',
      header: 'Fuente',
      render: (row) => (
        <div className="max-w-md">
          <p className="font-semibold text-brand-900">{row.name}</p>
          <p className="text-[11px] text-slate-500">
            {row.provider} · <span className="font-mono">{row.code}</span>
          </p>
        </div>
      ),
    },
    {
      key: 'source_type',
      header: 'Tipo',
      render: (row) => <Badge tone={TYPE_TONE[row.source_type]}>{TYPE_LABEL[row.source_type] || row.source_type}</Badge>,
    },
    {
      key: 'quality_status',
      header: 'Calidad',
      render: (row) => (
        <Badge tone={QUALITY_TONE[row.quality_status]}>{QUALITY_LABEL[row.quality_status] || row.quality_status}</Badge>
      ),
    },
    {
      key: 'license',
      header: 'Licencia',
      render: (row) => (
        <div className="max-w-xs">
          <p className="text-xs text-slate-700">{row.license}</p>
          {row.license_url ? (
            <a
              href={row.license_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-[11px] text-brand-700 hover:underline"
            >
              condiciones <ExternalLink className="h-3 w-3" />
            </a>
          ) : null}
        </div>
      ),
    },
    {
      key: 'coverage_period',
      header: 'Cobertura',
      render: (row) => <span className="text-xs text-slate-600">{row.coverage_period || '—'}</span>,
    },
    {
      key: 'records_count',
      header: 'Registros',
      align: 'right',
      render: (row) => (row.records_count === null ? '—' : row.records_count.toLocaleString('es-PE')),
    },
    {
      key: 'is_incorporated',
      header: 'Estado',
      render: (row) =>
        row.is_incorporated ? <Badge tone="green">incorporada</Badge> : <Badge tone="slate">no incorporada</Badge>,
    },
    ...(canWrite
      ? [
          {
            key: 'actions',
            header: '',
            align: 'right',
            render: (row) => (
              <button
                onClick={() => openEdit(row)}
                className="rounded-md p-1.5 text-slate-500 hover:bg-brand-50 hover:text-brand-800"
                title="Editar fuente"
              >
                <Pencil className="h-4 w-4" />
              </button>
            ),
          },
        ]
      : []),
  ]

  return (
    <div>
      <PageHeader
        icon={Database}
        title="Fuentes de datos"
        subtitle="Catálogo con procedencia, licencia y condiciones de uso, fecha de descarga, periodo de cobertura, variables, calidad y módulos que consumen cada fuente."
        actions={
          canWrite ? (
            <button onClick={openCreate} className="btn-primary">
              <Plus className="h-4 w-4" /> Registrar fuente
            </button>
          ) : null
        }
      />

      {summary ? (
        <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-4">
          <Stat label="Fuentes catalogadas" value={summary.total} icon={Database} />
          <Stat label="Incorporadas" value={summary.incorporated} tone="brand" icon={ShieldCheck} />
          <Stat label="Pendientes" value={summary.pending} tone="amber" />
          <Stat label="Variables documentadas" value={summary.variables_documented} tone="sky" />
        </div>
      ) : null}

      <Card>
        <DataTable columns={columns} rows={rows} loading={loading} empty="No hay fuentes registradas" />
        <Pagination page={page} pages={pages} total={total} pageSize={10} onChange={setPage} />
      </Card>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card>
          <SectionTitle hint="Qué está cargado y qué no">Trazabilidad de la procedencia</SectionTitle>
          <ul className="space-y-2 text-sm text-slate-700">
            <li>
              <strong>Datos sintéticos:</strong> los registros operativos de demostración se marcan
              como tales y su generador es reproducible (semilla 20241031).
            </li>
            <li>
              <strong>Capas de referencia:</strong> GeoBosques y SERNANP conservan la estructura
              oficial, pero sus valores son demostrativos y así se declaran en la interfaz.
            </li>
            <li>
              <strong>No incorporado:</strong> Sentinel-2 figura como pendiente; no se ha descargado
              ni se presentan índices de vegetación como si existieran.
            </li>
          </ul>
        </Card>
        <Card>
          <SectionTitle hint="Condiciones para usar datos reales">Requisitos antes de publicar</SectionTitle>
          <ol className="list-decimal space-y-1.5 pl-5 text-sm text-slate-700">
            <li>Registrar la fuente con su licencia y fecha de descarga.</li>
            <li>Sustituir los registros de referencia manteniendo el mismo esquema.</li>
            <li>Declarar la cobertura temporal y las limitaciones de calidad.</li>
            <li>Reentrenar los modelos y volver a evaluarlos con datos etiquetados.</li>
            <li>Marcar la fuente como «incorporada» solo tras verificar su calidad.</li>
          </ol>
          <div className="mt-3">
            <Callout tone="info" title="Nota metodológica">
              {summary?.note}
            </Callout>
          </div>
        </Card>
      </div>

      <Modal
        open={Boolean(modal)}
        onClose={() => setModal(null)}
        title={modal?.mode === 'create' ? 'Registrar fuente de datos' : 'Editar fuente de datos'}
        size="lg"
        footer={
          <>
            <button className="btn-ghost" onClick={() => setModal(null)}>
              Cancelar
            </button>
            <button className="btn-primary" onClick={submit} disabled={saving}>
              {saving ? <Spinner className="text-white" /> : null} Guardar
            </button>
          </>
        }
      >
        <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2">
          <Field label="Código" required hint="minúsculas, sin espacios">
            <input
              required
              value={form.code}
              onChange={(event) => setForm({ ...form, code: event.target.value })}
              className="input font-mono"
              disabled={modal?.mode === 'edit'}
            />
          </Field>
          <Field label="Tipo de fuente" required>
            <select
              value={form.source_type}
              onChange={(event) => setForm({ ...form, source_type: event.target.value })}
              className="input"
            >
              {Object.entries(TYPE_LABEL).map(([code, label]) => (
                <option key={code} value={code}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
          <div className="sm:col-span-2">
            <Field label="Nombre" required>
              <input required value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} className="input" />
            </Field>
          </div>
          <div className="sm:col-span-2">
            <Field label="Proveedor" required>
              <input required value={form.provider} onChange={(event) => setForm({ ...form, provider: event.target.value })} className="input" />
            </Field>
          </div>
          <Field label="Licencia y condiciones de uso" required>
            <input required value={form.license} onChange={(event) => setForm({ ...form, license: event.target.value })} className="input" />
          </Field>
          <Field label="Enlace a la licencia">
            <input value={form.license_url} onChange={(event) => setForm({ ...form, license_url: event.target.value })} className="input" />
          </Field>
          <Field label="Enlace de acceso">
            <input value={form.access_url} onChange={(event) => setForm({ ...form, access_url: event.target.value })} className="input" />
          </Field>
          <Field label="Fecha de descarga">
            <input type="date" value={form.download_date} onChange={(event) => setForm({ ...form, download_date: event.target.value })} className="input" />
          </Field>
          <Field label="Periodo de cobertura">
            <input value={form.coverage_period} onChange={(event) => setForm({ ...form, coverage_period: event.target.value })} className="input" placeholder="2018-2024" />
          </Field>
          <Field label="Registros">
            <input type="number" min="0" value={form.records_count} onChange={(event) => setForm({ ...form, records_count: event.target.value })} className="input" />
          </Field>
          <Field label="Estado de calidad">
            <select
              value={form.quality_status}
              onChange={(event) => setForm({ ...form, quality_status: event.target.value })}
              className="input"
            >
              {Object.entries(QUALITY_LABEL).map(([code, label]) => (
                <option key={code} value={code}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Frecuencia de actualización">
            <input value={form.update_frequency} onChange={(event) => setForm({ ...form, update_frequency: event.target.value })} className="input" />
          </Field>
          <div className="sm:col-span-2">
            <Field label="Variables (una por línea)">
              <textarea rows={4} value={form.variables} onChange={(event) => setForm({ ...form, variables: event.target.value })} className="input" />
            </Field>
          </div>
          <div className="sm:col-span-2">
            <Field label="Módulos que la consumen (separados por coma)">
              <input value={form.used_by_modules} onChange={(event) => setForm({ ...form, used_by_modules: event.target.value })} className="input" />
            </Field>
          </div>
          <div className="sm:col-span-2">
            <Field label="Notas de calidad y limitaciones">
              <textarea rows={3} value={form.quality_notes} onChange={(event) => setForm({ ...form, quality_notes: event.target.value })} className="input" />
            </Field>
          </div>
          <label className="flex items-center gap-2 text-sm text-slate-700 sm:col-span-2">
            <input
              type="checkbox"
              checked={form.is_incorporated}
              onChange={(event) => setForm({ ...form, is_incorporated: event.target.checked })}
              className="h-4 w-4"
            />
            Fuente efectivamente incorporada a la plataforma
          </label>
        </form>
      </Modal>
    </div>
  )
}
