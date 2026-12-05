import { useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { ArrowRight, Eye, EyeOff, Leaf, Lock, Mail, ShieldCheck, Sprout } from 'lucide-react'
import { useAuth } from '../lib/auth'
import { Spinner } from '../components/ui'

const DEMO = [
  { role: 'Administrador general', email: 'admin@symos.pe', password: 'Symos.Admin2025' },
  { role: 'Auditor', email: 'auditor@symos.pe', password: 'Symos.Auditor2025' },
  { role: 'Analista ambiental', email: 'ambiental@symos.pe', password: 'Symos.Ambiental2025' },
  { role: 'Responsable de producción', email: 'produccion@symos.pe', password: 'Symos.Produccion2025' },
  { role: 'Consultor (solo lectura)', email: 'consultor@symos.pe', password: 'Symos.Consultor2025' },
]

export default function Login() {
  const { user, login } = useAuth()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [show, setShow] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  if (user) return <Navigate to="/" replace />

  const submit = async (event) => {
    event.preventDefault()
    setError('')
    setLoading(true)
    try {
      await login(email.trim(), password)
      navigate('/', { replace: true })
    } catch (err) {
      setError(err.detail || 'No se pudo iniciar sesión')
    } finally {
      setLoading(false)
    }
  }

  const useDemo = (account) => {
    setEmail(account.email)
    setPassword(account.password)
    setError('')
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-[1.05fr_0.95fr]">
      <div className="relative hidden flex-col justify-between overflow-hidden bg-brand-900 p-10 text-brand-50 lg:flex">
        <div
          className="pointer-events-none absolute inset-0 opacity-25"
          style={{
            backgroundImage:
              'radial-gradient(circle at 15% 20%, #58a377 0, transparent 45%), radial-gradient(circle at 80% 70%, #2d6a4f 0, transparent 50%)',
          }}
        />
        <div className="relative">
          <div className="flex items-center gap-3">
            <span className="rounded-2xl bg-brand-700/70 p-2.5">
              <Leaf className="h-6 w-6" />
            </span>
            <div>
              <p className="text-2xl font-black tracking-tight">SYMOS</p>
              <p className="text-xs text-brand-200">Trazabilidad y riesgos ambientales</p>
            </div>
          </div>
        </div>

        <div className="relative max-w-lg">
          <h1 className="text-3xl font-black leading-tight">
            Transparencia verificable para las cadenas agroproductivas
          </h1>
          <p className="mt-4 text-sm leading-relaxed text-brand-100/90">
            Integra productores, unidades productivas, lotes georreferenciados, eventos de la
            cadena, documentos de origen y capas ambientales. Detecta inconsistencias con modelos
            de IA explicables y prioriza la revisión humana.
          </p>
          <ul className="mt-6 space-y-2.5 text-sm text-brand-100/90">
            {[
              'Trazabilidad completa con línea de tiempo y evidencias',
              'Evaluación de riesgo ambiental con factores explicados',
              'Códigos QR verificables con firma de integridad',
              'Bitácora de auditoría encadenada por hash',
              'Reportes exportables a PDF, Word y Excel',
            ].map((item) => (
              <li key={item} className="flex items-start gap-2">
                <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-brand-300" />
                {item}
              </li>
            ))}
          </ul>
        </div>

        <p className="relative text-[11px] leading-relaxed text-brand-300">
          Los datos incluidos son semilla de demostración. Las métricas de los modelos son
          demostrativas y no constituyen evidencia sobre datos reales.
        </p>
      </div>

      <div className="flex flex-col justify-center bg-sand-50 px-5 py-10 sm:px-12">
        <div className="mx-auto w-full max-w-md">
          <div className="mb-8 flex items-center gap-2 lg:hidden">
            <span className="rounded-xl bg-brand-700 p-2 text-white">
              <Leaf className="h-5 w-5" />
            </span>
            <span className="text-xl font-black text-brand-900">SYMOS</span>
          </div>

          <h2 className="text-2xl font-bold text-brand-900">Iniciar sesión</h2>
          <p className="mt-1 text-sm text-slate-600">
            Acceda con su cuenta institucional. El acceso está restringido por roles.
          </p>

          <form onSubmit={submit} className="mt-6 space-y-4">
            <div>
              <label className="label" htmlFor="email">
                Correo electrónico
              </label>
              <div className="relative">
                <Mail className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <input
                  id="email"
                  type="email"
                  autoComplete="username"
                  required
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  className="input pl-9"
                  placeholder="usuario@symos.pe"
                />
              </div>
            </div>

            <div>
              <label className="label" htmlFor="password">
                Contraseña
              </label>
              <div className="relative">
                <Lock className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <input
                  id="password"
                  type={show ? 'text' : 'password'}
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  className="input px-9"
                  placeholder="••••••••••"
                />
                <button
                  type="button"
                  onClick={() => setShow((current) => !current)}
                  className="absolute right-2 top-2 rounded p-1 text-slate-400 hover:bg-slate-100"
                  aria-label={show ? 'Ocultar contraseña' : 'Mostrar contraseña'}
                >
                  {show ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            {error ? (
              <p className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
                {error}
              </p>
            ) : null}

            <button type="submit" disabled={loading} className="btn-primary w-full py-2.5">
              {loading ? <Spinner className="text-white" /> : null}
              Entrar a la plataforma
              {!loading ? <ArrowRight className="h-4 w-4" /> : null}
            </button>
          </form>

          <div className="mt-8 rounded-xl border border-brand-100 bg-white p-4">
            <p className="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-brand-800">
              <Sprout className="h-4 w-4" /> Accesos de demostración
            </p>
            <p className="mt-1 text-[11px] leading-relaxed text-slate-500">
              Un usuario por rol. Se solicitará cambiar la contraseña en el primer ingreso.
            </p>
            <ul className="mt-3 space-y-1.5">
              {DEMO.map((account) => (
                <li key={account.email}>
                  <button
                    onClick={() => useDemo(account)}
                    className="flex w-full items-center justify-between gap-2 rounded-lg px-2 py-1.5 text-left text-xs hover:bg-brand-50"
                  >
                    <span>
                      <span className="font-semibold text-brand-900">{account.role}</span>
                      <span className="block text-[10px] text-slate-500">{account.email}</span>
                    </span>
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-600">
                      usar
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </div>
    </div>
  )
}
