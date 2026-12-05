import { useCallback, useEffect, useState } from 'react'
import { BadgeCheck, KeyRound, Plus, ShieldCheck } from 'lucide-react'
import { api } from '../lib/api'
import { formatDateTime } from '../lib/format'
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
  StatusBadge,
  useToast,
} from '../components/ui'

const EMPTY = {
  email: '',
  full_name: '',
  password: '',
  role_id: '',
  is_active: true,
  must_change_password: true,
}

export default function Users() {
  const { hasPermission, user: currentUser } = useAuth()
  const toast = useToast()
  const canWrite = hasPermission('users:write')

  const [rows, setRows] = useState([])
  const [roles, setRoles] = useState([])
  const [total, setTotal] = useState(0)
  const [pages, setPages] = useState(1)
  const [page, setPage] = useState(1)
  const [query, setQuery] = useState('')
  const [loading, setLoading] = useState(true)
  const [modal, setModal] = useState(false)
  const [form, setForm] = useState(EMPTY)
  const [saving, setSaving] = useState(false)
  const [activity, setActivity] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [response, roleList] = await Promise.all([
        api.get('/users', { page, page_size: 12, q: query || undefined }),
        roles.length ? Promise.resolve(roles) : api.get('/roles'),
      ])
      setRows(response.items)
      setTotal(response.total)
      setPages(response.pages)
      setRoles(roleList)
    } catch (err) {
      toast.error(err.detail || 'No se pudieron cargar los usuarios')
    } finally {
      setLoading(false)
    }
  }, [page, query, roles, toast])

  useEffect(() => {
    const timer = setTimeout(load, query ? 350 : 0)
    return () => clearTimeout(timer)
  }, [load, query])

  const submit = async (event) => {
    event.preventDefault()
    setSaving(true)
    try {
      await api.post('/users', { ...form, role_id: Number(form.role_id) })
      toast.success('Usuario creado')
      setModal(false)
      load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo crear el usuario')
    } finally {
      setSaving(false)
    }
  }

  const toggleActive = async (row) => {
    try {
      await api.patch(`/users/${row.id}`, { is_active: !row.is_active })
      toast.success(row.is_active ? 'Usuario desactivado' : 'Usuario activado')
      load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo actualizar')
    }
  }

  const resetPassword = async (row) => {
    if (!window.confirm(`¿Generar contraseña temporal para ${row.email}?`)) return
    try {
      const response = await api.post(`/users/${row.id}/reset-password`)
      toast.success(response.detail)
    } catch (err) {
      toast.error(err.detail || 'No se pudo restablecer la contraseña')
    }
  }

  const showActivity = async (row) => {
    try {
      const response = await api.get(`/users/${row.id}/activity`, { page_size: 20 })
      setActivity({ row, items: response.items })
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar la actividad')
    }
  }

  const columns = [
    {
      key: 'full_name',
      header: 'Usuario',
      render: (row) => (
        <div>
          <p className="font-semibold text-brand-900">{row.full_name}</p>
          <p className="text-[11px] text-slate-500">{row.email}</p>
        </div>
      ),
    },
    { key: 'role', header: 'Rol', render: (row) => <Badge tone="blue">{row.role.name}</Badge> },
    { key: 'last_login_at', header: 'Último ingreso', render: (row) => <span className="text-xs">{formatDateTime(row.last_login_at)}</span> },
    {
      key: 'is_active',
      header: 'Estado',
      render: (row) => <StatusBadge value={row.is_active ? 'activo' : 'inactivo'} />,
    },
    {
      key: 'must_change_password',
      header: 'Contraseña',
      render: (row) => (row.must_change_password ? <Badge tone="amber">cambio pendiente</Badge> : <Badge tone="green">vigente</Badge>),
    },
    {
      key: 'permissions',
      header: 'Permisos',
      align: 'right',
      render: (row) => <span className="text-xs text-slate-500">{row.permissions.length}</span>,
    },
    {
      key: 'actions',
      header: '',
      align: 'right',
      render: (row) => (
        <div className="flex justify-end gap-1">
          <button onClick={() => showActivity(row)} className="rounded-md px-2 py-1 text-[11px] font-semibold text-brand-700 hover:bg-brand-50">
            actividad
          </button>
          {canWrite ? (
            <>
              <button
                onClick={() => resetPassword(row)}
                className="rounded-md p-1.5 text-slate-500 hover:bg-brand-50 hover:text-brand-800"
                title="Restablecer contraseña"
              >
                <KeyRound className="h-4 w-4" />
              </button>
              <button
                onClick={() => toggleActive(row)}
                disabled={row.id === currentUser.id}
                className="rounded-md px-2 py-1 text-[11px] font-semibold text-slate-600 hover:bg-slate-100 disabled:opacity-40"
              >
                {row.is_active ? 'desactivar' : 'activar'}
              </button>
            </>
          ) : null}
        </div>
      ),
    },
  ]

  return (
    <div>
      <PageHeader
        icon={BadgeCheck}
        title="Usuarios, roles y permisos"
        subtitle="Aplicación del principio de mínimo privilegio: siete roles con permisos explícitos por módulo y operación."
        actions={
          canWrite ? (
            <button
              onClick={() => {
                setForm(EMPTY)
                setModal(true)
              }}
              className="btn-primary"
            >
              <Plus className="h-4 w-4" /> Nuevo usuario
            </button>
          ) : null
        }
      />

      <Card>
        <div className="mb-4 flex flex-wrap items-center gap-2">
          <input
            value={query}
            onChange={(event) => {
              setPage(1)
              setQuery(event.target.value)
            }}
            placeholder="Buscar por nombre o correo…"
            className="input w-72"
          />
          <Badge tone="green">{total} usuarios</Badge>
        </div>
        <DataTable columns={columns} rows={rows} loading={loading} empty="No hay usuarios" />
        <Pagination page={page} pages={pages} total={total} pageSize={12} onChange={setPage} />
      </Card>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card>
          <SectionTitle hint="Permisos efectivos por rol">Matriz de roles</SectionTitle>
          <ul className="space-y-2">
            {roles.map((role) => (
              <li key={role.id} className="rounded-lg border border-slate-200 px-3 py-2">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-semibold text-brand-900">{role.name}</span>
                  <Badge tone="slate">{role.permissions.length === 1 && role.permissions[0].code === '*' ? 'total' : `${role.permissions.length} permisos`}</Badge>
                </div>
                <p className="text-[11px] text-slate-500">{role.description}</p>
                <p className="mt-1 font-mono text-[10px] leading-relaxed text-slate-400">
                  {role.permissions.map((permission) => permission.code).join(' · ')}
                </p>
              </li>
            ))}
          </ul>
        </Card>

        <Card>
          <SectionTitle hint="Controles aplicados">Seguridad de las cuentas</SectionTitle>
          <ul className="space-y-2 text-sm leading-relaxed text-slate-700">
            {[
              'Contraseñas almacenadas con PBKDF2-HMAC-SHA256 y sal aleatoria por usuario (260 000 iteraciones).',
              'Bloqueo temporal de la cuenta tras intentos fallidos consecutivos (configurable por entorno).',
              'Tokens JWT firmados con HS256, con emisor, expiración y identificador único.',
              'Autorización por permisos verificada en el backend en cada endpoint (no solo en la interfaz).',
              'Cambio obligatorio de contraseña en el primer ingreso y restablecimiento auditado.',
            ].map((item) => (
              <li key={item} className="flex gap-2">
                <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-brand-600" />
                {item}
              </li>
            ))}
          </ul>
          <div className="mt-3">
            <Callout tone="info">
              Las contraseñas de los usuarios de demostración deben cambiarse en el primer ingreso;
              el sistema lo exige mediante la bandera <code>must_change_password</code>.
            </Callout>
          </div>
        </Card>
      </div>

      <Modal
        open={modal}
        onClose={() => setModal(false)}
        title="Nuevo usuario"
        footer={
          <>
            <button className="btn-ghost" onClick={() => setModal(false)}>
              Cancelar
            </button>
            <button className="btn-primary" onClick={submit} disabled={saving}>
              {saving ? <Spinner className="text-white" /> : null} Crear usuario
            </button>
          </>
        }
      >
        <form onSubmit={submit} className="grid gap-3">
          <Field label="Nombre completo" required>
            <input required value={form.full_name} onChange={(event) => setForm({ ...form, full_name: event.target.value })} className="input" />
          </Field>
          <Field label="Correo electrónico" required>
            <input required type="email" value={form.email} onChange={(event) => setForm({ ...form, email: event.target.value })} className="input" />
          </Field>
          <Field label="Rol" required>
            <select required value={form.role_id} onChange={(event) => setForm({ ...form, role_id: event.target.value })} className="input">
              <option value="">Seleccione un rol…</option>
              {roles
                .filter((role) => role.code !== 'admin_general' || currentUser.role.code === 'admin_general')
                .map((role) => (
                  <option key={role.id} value={role.id}>
                    {role.name}
                  </option>
                ))}
            </select>
          </Field>
          <Field label="Contraseña inicial" required hint="Mínimo 10 caracteres, con letras y números">
            <input
              required
              type="password"
              minLength={10}
              value={form.password}
              onChange={(event) => setForm({ ...form, password: event.target.value })}
              className="input"
            />
          </Field>
          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={form.must_change_password}
              onChange={(event) => setForm({ ...form, must_change_password: event.target.checked })}
              className="h-4 w-4"
            />
            Exigir cambio de contraseña en el primer ingreso
          </label>
        </form>
      </Modal>

      <Modal open={Boolean(activity)} onClose={() => setActivity(null)} title={`Actividad · ${activity?.row?.email || ''}`} size="lg">
        <ul className="divide-y divide-slate-100">
          {(activity?.items || []).map((item) => (
            <li key={item.id} className="py-2">
              <p className="text-xs text-slate-500">{formatDateTime(item.occurred_at)} · {item.module}</p>
              <p className="text-sm text-slate-800">{item.action}</p>
              <p className="text-[11px] text-slate-500">
                {item.operation_type} · {item.result} · {item.ip_address || 'IP no disponible'}
              </p>
            </li>
          ))}
          {!(activity?.items || []).length ? <li className="py-4 text-sm text-slate-500">Sin actividad registrada.</li> : null}
        </ul>
      </Modal>
    </div>
  )
}
