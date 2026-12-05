import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import clsx from 'clsx'
import {
  AlertTriangle,
  Check,
  ChevronLeft,
  ChevronRight,
  Download,
  Info,
  Loader2,
  Search,
  X,
} from 'lucide-react'
import { api, downloadBlob } from '../lib/api'

/* ------------------------------------------------------------------ */
/* Estados y utilidades visuales                                       */
/* ------------------------------------------------------------------ */
export function Spinner({ className = '' }) {
  return <Loader2 className={clsx('h-5 w-5 animate-spin text-brand-600', className)} />
}

export function PageHeader({ title, subtitle, actions, icon: Icon }) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div className="flex items-start gap-3">
        {Icon ? (
          <span className="mt-0.5 rounded-xl bg-brand-100 p-2 text-brand-700">
            <Icon className="h-5 w-5" />
          </span>
        ) : null}
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-brand-900">{title}</h1>
          {subtitle ? <p className="mt-1 max-w-3xl text-sm text-slate-600">{subtitle}</p> : null}
        </div>
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  )
}

export function Card({ children, className, as: Tag = 'section' }) {
  return <Tag className={clsx('card p-5', className)}>{children}</Tag>
}

export function SectionTitle({ children, hint, right }) {
  return (
    <div className="mb-4 flex items-start justify-between gap-3">
      <div>
        <h2 className="text-sm font-bold uppercase tracking-wide text-brand-800">{children}</h2>
        {hint ? <p className="mt-1 text-xs text-slate-500">{hint}</p> : null}
      </div>
      {right}
    </div>
  )
}

const TONES = {
  green: 'bg-brand-100 text-brand-800 ring-brand-200',
  amber: 'bg-amber-100 text-amber-800 ring-amber-200',
  red: 'bg-red-100 text-red-800 ring-red-200',
  slate: 'bg-slate-100 text-slate-700 ring-slate-200',
  blue: 'bg-sky-100 text-sky-800 ring-sky-200',
  purple: 'bg-violet-100 text-violet-800 ring-violet-200',
}

export function Badge({ children, tone = 'slate', className, icon: Icon }) {
  return (
    <span
      className={clsx(
        'inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-semibold ring-1 ring-inset',
        TONES[tone] || TONES.slate,
        className,
      )}
    >
      {Icon ? <Icon className="h-3 w-3" /> : null}
      {children}
    </span>
  )
}

const RISK_TONE = { bajo: 'green', medio: 'amber', alto: 'red', critico: 'purple' }
const RISK_LABEL = { bajo: 'Bajo', medio: 'Medio', alto: 'Alto', critico: 'Crítico' }

export function RiskBadge({ level }) {
  if (!level) return <Badge tone="slate">Sin evaluar</Badge>
  return <Badge tone={RISK_TONE[level] || 'slate'}>{RISK_LABEL[level] || level}</Badge>
}

export function StatusBadge({ value }) {
  const map = {
    verificada: 'green',
    verificado: 'green',
    validado: 'green',
    completa: 'green',
    activo: 'green',
    exito: 'green',
    cerrada: 'green',
    resuelta: 'green',
    confirmado: 'green',
    incompleta: 'amber',
    pendiente: 'amber',
    pendiente_revision: 'amber',
    en_revision: 'amber',
    observado: 'amber',
    abierta: 'amber',
    en_descanso: 'amber',
    rechazado: 'red',
    rechazada: 'red',
    descartado: 'slate',
    descartada: 'slate',
    inactivo: 'slate',
    suspendido: 'red',
    fallido: 'red',
  }
  const labels = {
    pendiente_revision: 'Pendiente de revisión',
    en_revision: 'En revisión',
    en_descanso: 'En descanso',
    incompleta: 'Incompleta',
    completa: 'Completa',
  }
  return (
    <Badge tone={map[value] || 'slate'}>
      {labels[value] || (value ? value.charAt(0).toUpperCase() + value.slice(1) : '—')}
    </Badge>
  )
}

export function Stat({ label, value, hint, icon: Icon, tone = 'brand', suffix }) {
  const toneRing = {
    brand: 'bg-brand-50 text-brand-700',
    amber: 'bg-amber-50 text-amber-700',
    red: 'bg-red-50 text-red-700',
    sky: 'bg-sky-50 text-sky-700',
    violet: 'bg-violet-50 text-violet-700',
  }[tone]
  return (
    <div className="card p-4">
      <div className="flex items-start justify-between gap-2">
        <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</p>
        {Icon ? (
          <span className={clsx('rounded-lg p-1.5', toneRing)}>
            <Icon className="h-4 w-4" />
          </span>
        ) : null}
      </div>
      <p className="mt-2 text-2xl font-bold tabular-nums text-brand-900">
        {value}
        {suffix ? <span className="ml-1 text-sm font-semibold text-slate-500">{suffix}</span> : null}
      </p>
      {hint ? <p className="mt-1 text-xs text-slate-500">{hint}</p> : null}
    </div>
  )
}

/* ------------------------------------------------------------------ */
/* Formularios                                                         */
/* ------------------------------------------------------------------ */
export function Field({ label, children, hint, required }) {
  return (
    <label className="block">
      <span className="label">
        {label}
        {required ? <span className="text-red-600"> *</span> : null}
      </span>
      {children}
      {hint ? <span className="mt-1 block text-xs text-slate-500">{hint}</span> : null}
    </label>
  )
}

export function SearchInput({ value, onChange, placeholder = 'Buscar…', className }) {
  return (
    <div className={clsx('relative', className)}>
      <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
      <input
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        className="input pl-9"
      />
    </div>
  )
}

export function Select({ value, onChange, options, placeholder, className, ...rest }) {
  return (
    <select
      value={value ?? ''}
      onChange={(event) => onChange(event.target.value)}
      className={clsx('input', className)}
      {...rest}
    >
      {placeholder ? <option value="">{placeholder}</option> : null}
      {options.map((option) => (
        <option key={option.value} value={option.value}>
          {option.label}
        </option>
      ))}
    </select>
  )
}

/* ------------------------------------------------------------------ */
/* Tabla con paginación                                                */
/* ------------------------------------------------------------------ */
export function DataTable({ columns, rows, loading, empty = 'Sin registros', onRowClick, keyField = 'id' }) {
  if (loading) {
    return (
      <div className="flex items-center justify-center gap-2 py-12 text-sm text-slate-500">
        <Spinner /> Cargando datos…
      </div>
    )
  }
  if (!rows?.length) {
    return <EmptyState message={empty} />
  }
  return (
    <div className="table-wrap">
      <table className="min-w-full divide-y divide-slate-200">
        <thead className="bg-brand-50/70">
          <tr>
            {columns.map((column) => (
              <th key={column.key} className={clsx('th', column.align === 'right' && 'text-right')}>
                {column.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((row, index) => (
            <tr
              key={row[keyField] ?? index}
              onClick={onRowClick ? () => onRowClick(row) : undefined}
              className={clsx(
                'bg-white transition hover:bg-brand-50/50',
                onRowClick && 'cursor-pointer',
              )}
            >
              {columns.map((column) => (
                <td
                  key={column.key}
                  className={clsx('td', column.align === 'right' && 'text-right tabular-nums')}
                >
                  {column.render ? column.render(row) : row[column.key] ?? '—'}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function Pagination({ page, pages, total, pageSize, onChange }) {
  if (!total) return null
  return (
    <div className="mt-4 flex flex-wrap items-center justify-between gap-3 text-sm text-slate-600">
      <span>
        {total.toLocaleString('es-PE')} registros · página {page} de {Math.max(pages, 1)}
      </span>
      <div className="flex items-center gap-2">
        <button className="btn-ghost" disabled={page <= 1} onClick={() => onChange(page - 1)}>
          <ChevronLeft className="h-4 w-4" /> Anterior
        </button>
        <button className="btn-ghost" disabled={page >= pages} onClick={() => onChange(page + 1)}>
          Siguiente <ChevronRight className="h-4 w-4" />
        </button>
      </div>
    </div>
  )
}

export function EmptyState({ message, hint, icon: Icon = Info, action }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 py-12 text-center">
      <span className="rounded-full bg-slate-100 p-3 text-slate-400">
        <Icon className="h-5 w-5" />
      </span>
      <p className="text-sm font-medium text-slate-700">{message}</p>
      {hint ? <p className="max-w-md text-xs text-slate-500">{hint}</p> : null}
      {action}
    </div>
  )
}

/* ------------------------------------------------------------------ */
/* Modal                                                               */
/* ------------------------------------------------------------------ */
export function Modal({ open, onClose, title, children, footer, size = 'md' }) {
  useEffect(() => {
    const onKey = (event) => {
      if (event.key === 'Escape') onClose?.()
    }
    if (open) document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [open, onClose])

  if (!open) return null
  const width = { sm: 'max-w-md', md: 'max-w-2xl', lg: 'max-w-4xl', xl: 'max-w-6xl' }[size]
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-brand-950/50 p-4 backdrop-blur-sm">
      <div className={clsx('my-8 w-full animate-fade-in rounded-2xl bg-white shadow-2xl', width)}>
        <header className="flex items-center justify-between border-b border-slate-200 px-5 py-3">
          <h3 className="text-base font-bold text-brand-900">{title}</h3>
          <button onClick={onClose} className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100">
            <X className="h-4 w-4" />
          </button>
        </header>
        <div className="max-h-[70vh] overflow-y-auto px-5 py-4">{children}</div>
        {footer ? (
          <footer className="flex justify-end gap-2 border-t border-slate-200 px-5 py-3">{footer}</footer>
        ) : null}
      </div>
    </div>
  )
}

/* ------------------------------------------------------------------ */
/* Notificaciones                                                      */
/* ------------------------------------------------------------------ */
const ToastContext = createContext(null)

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])
  const push = useCallback((message, type = 'success') => {
    const id = Math.random().toString(36).slice(2)
    setToasts((current) => [...current, { id, message, type }])
    setTimeout(() => setToasts((current) => current.filter((toast) => toast.id !== id)), 4200)
  }, [])
  const value = useMemo(
    () => ({
      success: (message) => push(message, 'success'),
      error: (message) => push(message, 'error'),
      info: (message) => push(message, 'info'),
    }),
    [push],
  )
  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="pointer-events-none fixed bottom-4 right-4 z-[60] flex w-full max-w-sm flex-col gap-2">
        {toasts.map((toast) => (
          <div
            key={toast.id}
            className={clsx(
              'pointer-events-auto flex items-start gap-2 rounded-xl border px-3.5 py-2.5 text-sm shadow-lg',
              toast.type === 'error'
                ? 'border-red-200 bg-red-50 text-red-800'
                : toast.type === 'info'
                  ? 'border-sky-200 bg-sky-50 text-sky-900'
                  : 'border-brand-200 bg-brand-50 text-brand-900',
            )}
          >
            {toast.type === 'error' ? (
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            ) : (
              <Check className="mt-0.5 h-4 w-4 shrink-0" />
            )}
            <span className="leading-snug">{toast.message}</span>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  )
}

export function useToast() {
  const context = useContext(ToastContext)
  if (!context) throw new Error('useToast debe usarse dentro de ToastProvider')
  return context
}

/* ------------------------------------------------------------------ */
/* Figuras y descargas                                                 */
/* ------------------------------------------------------------------ */
export function FigureCard({ figure, source }) {
  const base = figure.png?.replace('/static/figures/', '')
  return (
    <figure className="card overflow-hidden">
      <div className="flex items-start justify-between gap-3 border-b border-slate-100 px-4 py-3">
        <figcaption className="text-sm font-semibold text-brand-900">{figure.title}</figcaption>
        <div className="flex shrink-0 gap-1">
          <a
            href={figure.png}
            download
            className="rounded-md border border-slate-200 p-1.5 text-slate-600 hover:bg-slate-50"
            title="Descargar PNG (300 dpi)"
          >
            <Download className="h-3.5 w-3.5" />
          </a>
          {figure.svg ? (
            <a
              href={figure.svg}
              download
              className="rounded-md border border-slate-200 px-1.5 py-1 text-[10px] font-bold text-slate-600 hover:bg-slate-50"
              title="Descargar SVG vectorial"
            >
              SVG
            </a>
          ) : null}
        </div>
      </div>
      <img src={figure.png} alt={figure.title} className="w-full bg-white" loading="lazy" />
      <p className="border-t border-slate-100 px-4 py-2 text-[11px] text-slate-500">
        Fuente: {source || 'SYMOS · datos demostrativos'}
        {base ? ' · PNG 300 dpi / SVG disponible' : ''}
      </p>
    </figure>
  )
}

export function Tabs({ tabs, active, onChange }) {
  return (
    <div className="mb-4 flex flex-wrap gap-1 rounded-xl bg-slate-100 p-1">
      {tabs.map((tab) => (
        <button
          key={tab.value}
          onClick={() => onChange(tab.value)}
          className={clsx(
            'rounded-lg px-3 py-1.5 text-sm font-semibold transition',
            active === tab.value
              ? 'bg-white text-brand-800 shadow-sm'
              : 'text-slate-600 hover:text-brand-800',
          )}
        >
          {tab.label}
        </button>
      ))}
    </div>
  )
}

export function Callout({ children, tone = 'info', title }) {
  const styles = {
    info: 'border-sky-200 bg-sky-50 text-sky-900',
    warning: 'border-amber-200 bg-amber-50 text-amber-900',
    danger: 'border-red-200 bg-red-50 text-red-900',
    success: 'border-brand-200 bg-brand-50 text-brand-900',
  }[tone]
  return (
    <div className={clsx('rounded-xl border px-4 py-3 text-sm leading-relaxed', styles)}>
      {title ? <p className="mb-1 font-bold">{title}</p> : null}
      {children}
    </div>
  )
}

/**
 * Descarga la tabla visible en Excel, conservando los filtros aplicados.
 * Reutiliza el constructor de reportes del backend (misma tabla, misma fuente).
 */
export function ExportButton({ kind, filters, label = 'Exportar Excel', className = 'btn-ghost' }) {
  const [busy, setBusy] = useState(false)
  const toast = useToast()

  const exportTable = async () => {
    setBusy(true)
    try {
      const params = new URLSearchParams()
      Object.entries(filters || {}).forEach(([key, value]) => {
        if (value !== undefined && value !== null && value !== '') params.append(key, value)
      })
      const query = params.toString()
      const blob = await api.blob(`/exports/${kind}${query ? `?${query}` : ''}`)
      await downloadBlob(blob, `${kind}-${new Date().toISOString().slice(0, 10)}.xlsx`)
      toast.success('Tabla exportada a Excel')
    } catch (error) {
      toast.error(error.detail || 'No se pudo exportar la tabla')
    } finally {
      setBusy(false)
    }
  }

  return (
    <button onClick={exportTable} disabled={busy} className={className} title="Descargar la tabla en Excel con los filtros aplicados">
      {busy ? <Spinner /> : <Download className="h-4 w-4" />} {label}
    </button>
  )
}
