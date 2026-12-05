import { useCallback, useEffect, useRef, useState } from 'react'
import { Download, FileText, History, Plus, Upload } from 'lucide-react'
import { api, downloadBlob } from '../lib/api'
import { formatDate } from '../lib/format'
import { useAuth } from '../lib/auth'
import {
  Badge,
  Card,
  DataTable,
  Field,
  Modal,
  PageHeader,
  Pagination,
  Spinner,
  StatusBadge,
  useToast,
} from '../components/ui'

const DOC_TYPES = {
  origen: 'Documento de origen',
  propiedad: 'Propiedad o autorización',
  fotografia: 'Evidencia fotográfica',
  ambiental: 'Documento ambiental',
  certificado: 'Certificado de producción',
}

const EMPTY = {
  plot_id: '',
  producer_id: '',
  doc_type: 'origen',
  title: '',
  issued_date: '',
  expiry_date: '',
  status: 'pendiente',
  notes: '',
}

export default function Documents() {
  const { hasPermission } = useAuth()
  const toast = useToast()
  const canWrite = hasPermission('documents:write')
  const fileInput = useRef(null)

  const [rows, setRows] = useState([])
  const [plots, setPlots] = useState([])
  const [total, setTotal] = useState(0)
  const [pages, setPages] = useState(1)
  const [page, setPage] = useState(1)
  const [docType, setDocType] = useState('')
  const [status, setStatus] = useState('')
  const [loading, setLoading] = useState(true)
  const [modal, setModal] = useState(false)
  const [form, setForm] = useState(EMPTY)
  const [saving, setSaving] = useState(false)
  const [uploadTarget, setUploadTarget] = useState(null)
  const [history, setHistory] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const response = await api.get('/documents', {
        page,
        page_size: 15,
        doc_type: docType || undefined,
        status: status || undefined,
      })
      setRows(response.items)
      setTotal(response.total)
      setPages(response.pages)
    } catch (err) {
      toast.error(err.detail || 'No se pudieron cargar los documentos')
    } finally {
      setLoading(false)
    }
  }, [page, docType, status, toast])

  useEffect(() => {
    load()
  }, [load])

  useEffect(() => {
    api
      .get('/plots', { page_size: 300 })
      .then((response) => setPlots(response.items))
      .catch(() => setPlots([]))
  }, [])

  const submit = async (event) => {
    event.preventDefault()
    setSaving(true)
    try {
      await api.post('/documents', {
        ...form,
        plot_id: form.plot_id ? Number(form.plot_id) : null,
        producer_id: form.producer_id ? Number(form.producer_id) : null,
        issued_date: form.issued_date || null,
        expiry_date: form.expiry_date || null,
        notes: form.notes || null,
      })
      toast.success('Documento registrado')
      setModal(false)
      load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo registrar el documento')
    } finally {
      setSaving(false)
    }
  }

  const changeStatus = async (row, newStatus) => {
    try {
      await api.patch(`/documents/${row.id}`, { status: newStatus })
      toast.success(`Documento ${newStatus}`)
      load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo actualizar el estado')
    }
  }

  const upload = async (event) => {
    const file = event.target.files?.[0]
    if (!file || !uploadTarget) return
    try {
      await api.upload(`/documents/${uploadTarget.id}/file`, file)
      toast.success('Archivo adjuntado con verificación de integridad SHA-256')
      setUploadTarget(null)
      load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo subir el archivo')
    } finally {
      event.target.value = ''
    }
  }

  const download = async (row) => {
    try {
      const blob = await api.blob(`/documents/${row.id}/download`)
      await downloadBlob(blob, `${row.doc_type}-${row.id}.pdf`)
    } catch (err) {
      toast.error(err.detail || 'El documento no tiene archivo adjunto')
    }
  }

  const showHistory = async (row) => {
    try {
      const data = await api.get(`/documents/${row.id}/history`)
      setHistory({ row, items: data })
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar el historial')
    }
  }

  const columns = [
    {
      key: 'title',
      header: 'Documento',
      render: (row) => (
        <div>
          <p className="font-semibold text-brand-900">{row.title}</p>
          <p className="text-[11px] text-slate-500">
            {DOC_TYPES[row.doc_type] || row.doc_type} · v{row.version}
          </p>
        </div>
      ),
    },
    { key: 'plot_code', header: 'Lote', render: (row) => row.plot_code || '—' },
    { key: 'issued_date', header: 'Emisión', render: (row) => formatDate(row.issued_date) },
    {
      key: 'expiry_date',
      header: 'Vencimiento',
      render: (row) => {
        const expired = row.expiry_date && new Date(row.expiry_date) < new Date()
        return <span className={expired ? 'font-semibold text-red-600' : ''}>{formatDate(row.expiry_date)}</span>
      },
    },
    { key: 'status', header: 'Estado', render: (row) => <StatusBadge value={row.status} /> },
    {
      key: 'integrity',
      header: 'Integridad',
      render: (row) =>
        row.file_sha256 ? (
          <Badge tone="green" title={row.file_sha256}>
            SHA-256
          </Badge>
        ) : (
          <Badge tone="slate">sin archivo</Badge>
        ),
    },
    {
      key: 'actions',
      header: '',
      align: 'right',
      render: (row) => (
        <div className="flex justify-end gap-1">
          {canWrite ? (
            <select
              value={row.status}
              onChange={(event) => changeStatus(row, event.target.value)}
              className="rounded-md border border-slate-200 px-1.5 py-1 text-[11px]"
              title="Cambiar estado"
            >
              {['pendiente', 'validado', 'observado', 'rechazado'].map((option) => (
                <option key={option}>{option}</option>
              ))}
            </select>
          ) : null}
          {canWrite ? (
            <button
              onClick={() => {
                setUploadTarget(row)
                fileInput.current?.click()
              }}
              className="rounded-md p-1.5 text-slate-500 hover:bg-brand-50 hover:text-brand-800"
              title="Adjuntar archivo"
            >
              <Upload className="h-4 w-4" />
            </button>
          ) : null}
          <button
            onClick={() => download(row)}
            className="rounded-md p-1.5 text-slate-500 hover:bg-brand-50 hover:text-brand-800"
            title="Descargar"
          >
            <Download className="h-4 w-4" />
          </button>
          <button
            onClick={() => showHistory(row)}
            className="rounded-md p-1.5 text-slate-500 hover:bg-brand-50 hover:text-brand-800"
            title="Historial de versiones"
          >
            <History className="h-4 w-4" />
          </button>
        </div>
      ),
    },
  ]

  return (
    <div>
      <PageHeader
        icon={FileText}
        title="Gestión documental"
        subtitle="Documentos de origen, propiedad, evidencias fotográficas, documentos ambientales y certificados, con versionado y validación."
        actions={
          canWrite ? (
            <button
              onClick={() => {
                setForm(EMPTY)
                setModal(true)
              }}
              className="btn-primary"
            >
              <Plus className="h-4 w-4" /> Registrar documento
            </button>
          ) : null
        }
      />

      <input ref={fileInput} type="file" hidden accept=".pdf,.png,.jpg,.jpeg,.webp,.docx,.xlsx" onChange={upload} />

      <Card>
        <div className="mb-4 flex flex-wrap items-center gap-2">
          <select value={docType} onChange={(event) => { setPage(1); setDocType(event.target.value) }} className="input w-60">
            <option value="">Todos los tipos</option>
            {Object.entries(DOC_TYPES).map(([code, label]) => (
              <option key={code} value={code}>
                {label}
              </option>
            ))}
          </select>
          <select value={status} onChange={(event) => { setPage(1); setStatus(event.target.value) }} className="input w-44">
            <option value="">Todos los estados</option>
            {['pendiente', 'validado', 'observado', 'rechazado'].map((option) => (
              <option key={option}>{option}</option>
            ))}
          </select>
          <Badge tone="green">{total} documentos</Badge>
        </div>
        <DataTable columns={columns} rows={rows} loading={loading} empty="No hay documentos registrados" />
        <Pagination page={page} pages={pages} total={total} pageSize={15} onChange={setPage} />
      </Card>

      <Modal
        open={modal}
        onClose={() => setModal(false)}
        title="Registrar documento"
        size="lg"
        footer={
          <>
            <button className="btn-ghost" onClick={() => setModal(false)}>
              Cancelar
            </button>
            <button className="btn-primary" onClick={submit} disabled={saving}>
              {saving ? <Spinner className="text-white" /> : null} Guardar
            </button>
          </>
        }
      >
        <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2">
          <Field label="Lote asociado" hint="El documento también puede asociarse solo a un productor">
            <select value={form.plot_id} onChange={(event) => setForm({ ...form, plot_id: event.target.value })} className="input">
              <option value="">Sin lote</option>
              {plots.map((plot) => (
                <option key={plot.id} value={plot.id}>
                  {plot.code} · {plot.crop}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Tipo de documento" required>
            <select value={form.doc_type} onChange={(event) => setForm({ ...form, doc_type: event.target.value })} className="input">
              {Object.entries(DOC_TYPES).map(([code, label]) => (
                <option key={code} value={code}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
          <div className="sm:col-span-2">
            <Field label="Título" required>
              <input required value={form.title} onChange={(event) => setForm({ ...form, title: event.target.value })} className="input" />
            </Field>
          </div>
          <Field label="Fecha de emisión">
            <input type="date" value={form.issued_date} onChange={(event) => setForm({ ...form, issued_date: event.target.value })} className="input" />
          </Field>
          <Field label="Fecha de vencimiento">
            <input type="date" value={form.expiry_date} onChange={(event) => setForm({ ...form, expiry_date: event.target.value })} className="input" />
          </Field>
          <Field label="Estado">
            <select value={form.status} onChange={(event) => setForm({ ...form, status: event.target.value })} className="input">
              {['pendiente', 'validado', 'observado', 'rechazado'].map((option) => (
                <option key={option}>{option}</option>
              ))}
            </select>
          </Field>
          <div className="sm:col-span-2">
            <Field label="Notas">
              <textarea rows={2} value={form.notes} onChange={(event) => setForm({ ...form, notes: event.target.value })} className="input" />
            </Field>
          </div>
        </form>
      </Modal>

      <Modal open={Boolean(history)} onClose={() => setHistory(null)} title={`Historial · ${history?.row?.title || ''}`}>
        <ol className="space-y-3">
          {(history?.items || []).map((item) => (
            <li key={item.version} className="flex items-start gap-3 rounded-lg border border-slate-200 px-3 py-2">
              <Badge tone="slate">v{item.version}</Badge>
              <div>
                <p className="text-sm font-semibold text-brand-900">{item.status}</p>
                <p className="text-[11px] text-slate-500">{item.changed_at ? new Date(item.changed_at).toLocaleString('es-PE') : '—'}</p>
                <p className="text-xs text-slate-600">{item.note || 'Sin nota'}</p>
              </div>
            </li>
          ))}
        </ol>
      </Modal>
    </div>
  )
}
