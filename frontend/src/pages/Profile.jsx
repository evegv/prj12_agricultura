import { useState } from 'react'
import { KeyRound, ShieldCheck, User } from 'lucide-react'
import { api } from '../lib/api'
import { formatDateTime } from '../lib/format'
import { useAuth } from '../lib/auth'
import { Badge, Callout, Card, Field, PageHeader, SectionTitle, Spinner, useToast } from '../components/ui'

export default function Profile() {
  const { user, refresh } = useAuth()
  const toast = useToast()
  const [form, setForm] = useState({ current_password: '', new_password: '', confirm: '' })
  const [saving, setSaving] = useState(false)

  const submit = async (event) => {
    event.preventDefault()
    if (form.new_password !== form.confirm) {
      toast.error('La confirmación no coincide con la nueva contraseña')
      return
    }
    setSaving(true)
    try {
      await api.post('/auth/change-password', {
        current_password: form.current_password,
        new_password: form.new_password,
      })
      toast.success('Contraseña actualizada')
      setForm({ current_password: '', new_password: '', confirm: '' })
      refresh()
    } catch (err) {
      toast.error(err.detail || 'No se pudo cambiar la contraseña')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div>
      <PageHeader icon={User} title="Mi cuenta" subtitle="Datos del usuario autenticado, rol asignado y cambios de contraseña." />

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <SectionTitle hint="Información de la sesión">Perfil</SectionTitle>
          <dl className="space-y-2 text-sm">
            {[
              ['Nombre', user?.full_name],
              ['Correo', user?.email],
              ['Rol', user?.role?.name],
              ['Estado', user?.is_active ? 'activo' : 'inactivo'],
              ['Último ingreso', formatDateTime(user?.last_login_at)],
              ['Permisos efectivos', `${user?.permissions?.length || 0}`],
            ].map(([label, value]) => (
              <div key={label} className="flex justify-between gap-3 border-b border-slate-100 pb-1.5">
                <dt className="text-slate-500">{label}</dt>
                <dd className="font-medium text-slate-800">{value ?? '—'}</dd>
              </div>
            ))}
          </dl>
          <div className="mt-3 flex flex-wrap gap-1.5">
            {(user?.permissions || []).slice(0, 24).map((permission) => (
              <Badge key={permission} tone="slate">
                {permission}
              </Badge>
            ))}
          </div>
        </Card>

        <Card>
          <SectionTitle hint="PBKDF2-HMAC-SHA256 con sal única">Cambiar contraseña</SectionTitle>
          <form onSubmit={submit} className="space-y-3">
            <Field label="Contraseña actual" required>
              <input
                required
                type="password"
                value={form.current_password}
                onChange={(event) => setForm({ ...form, current_password: event.target.value })}
                className="input"
              />
            </Field>
            <Field label="Nueva contraseña" required hint="Mínimo 10 caracteres, combinando letras y números">
              <input
                required
                type="password"
                minLength={10}
                value={form.new_password}
                onChange={(event) => setForm({ ...form, new_password: event.target.value })}
                className="input"
              />
            </Field>
            <Field label="Confirmar nueva contraseña" required>
              <input
                required
                type="password"
                minLength={10}
                value={form.confirm}
                onChange={(event) => setForm({ ...form, confirm: event.target.value })}
                className="input"
              />
            </Field>
            <button type="submit" className="btn-primary w-full" disabled={saving}>
              {saving ? <Spinner className="text-white" /> : <KeyRound className="h-4 w-4" />} Actualizar contraseña
            </button>
          </form>
          <div className="mt-3">
            <Callout tone="info" title="Buenas prácticas">
              <ShieldCheck className="mr-1 inline h-3.5 w-3.5" />
              Use una contraseña distinta a la de otros servicios, no la comparta y cierre sesión en
              equipos compartidos.
            </Callout>
          </div>
        </Card>
      </div>
    </div>
  )
}
