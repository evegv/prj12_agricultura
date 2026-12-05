import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import clsx from 'clsx'
import {
  Activity,
  AlertTriangle,
  BadgeCheck,
  BarChart3,
  BrainCircuit,
  Bug,
  ChevronDown,
  ClipboardList,
  Database,
  FileBarChart2,
  FileText,
  FolderOpen,
  FlaskConical,
  Images,
  ScanEye,
  ScanLine,
  Sliders,
  Sparkles,
  Leaf,
  LogOut,
  Map as MapIcon,
  Menu,
  Package,
  ShieldAlert,
  ShieldCheck,
  Sprout,
  Upload,
  Users,
  Warehouse,
  X,
} from 'lucide-react'
import { useAuth } from '../lib/auth'

const NAV = [
  {
    group: 'General',
    items: [
      { to: '/', label: 'Panel principal', icon: BarChart3, permission: 'dashboard:read' },
      { to: '/mapa', label: 'Mapa geoespacial', icon: MapIcon, permission: 'plots:read' },
    ],
  },
  {
    group: 'Operación',
    items: [
      { to: '/productores', label: 'Productores', icon: Users, permission: 'producers:read' },
      { to: '/unidades', label: 'Unidades productivas', icon: Warehouse, permission: 'plots:read' },
      { to: '/lotes', label: 'Lotes agrícolas', icon: Sprout, permission: 'plots:read' },
      { to: '/trazabilidad', label: 'Trazabilidad', icon: Package, permission: 'events:read' },
      { to: '/documentos', label: 'Documentos', icon: FileText, permission: 'documents:read' },
    ],
  },
  {
    group: 'Fase 1 · Datasets de imágenes',
    items: [
      { to: '/imagenes', label: 'Explorar imágenes', icon: Images, permission: 'images:read' },
      { to: '/imagenes/datasets', label: 'Datasets e importación', icon: Upload, permission: 'images:read' },
      { to: '/imagenes/metadatos', label: 'Metadatos', icon: ClipboardList, permission: 'images:read' },
      { to: '/imagenes/validacion', label: 'Validación y calidad', icon: ShieldAlert, permission: 'images:read' },
      { to: '/imagenes/estadistica', label: 'Análisis estadístico', icon: BarChart3, permission: 'images:read' },
    ],
  },
  {
    group: 'Fase 2 · Entrenamiento',
    items: [
      { to: '/entrenamiento', label: 'Configurar entrenamiento', icon: BrainCircuit, permission: 'training:read' },
      { to: '/experimentos', label: 'Repositorio de experimentos', icon: FolderOpen, permission: 'training:read' },
    ],
  },
  {
    group: 'Fase 3 · Evaluación',
    items: [
      { to: '/evaluacion', label: 'Evaluar modelos', icon: FlaskConical, permission: 'eval:read' },
    ],
  },
  {
    group: 'Fase 4 · Explicabilidad',
    items: [
      { to: '/xai', label: 'Explicar predicciones', icon: Sparkles, permission: 'xai:read' },
      { to: '/xai/panel', label: 'Dashboard XAI', icon: ScanEye, permission: 'xai:read' },
    ],
  },
  {
    group: 'Fase 7 · Optuna',
    items: [
      { to: '/optuna', label: 'Optimización de hiperparámetros', icon: Sliders, permission: 'optuna:read' },
    ],
  },
  {
    group: 'Fase 6 · Inferencia',
    items: [
      { to: '/inferencia', label: 'Analizar caso', icon: ScanLine, permission: 'inf:read' },
      { to: '/inferencia/panel', label: 'Dashboard de inferencia', icon: Activity, permission: 'inf:read' },
    ],
  },
  {
    group: 'Fase 5 · Reportes',
    items: [
      { to: '/informes', label: 'Generar informes', icon: FileText, permission: 'rpt:read' },
      { to: '/informes/panel', label: 'Dashboard de reportes', icon: BarChart3, permission: 'rpt:read' },
    ],
  },
  {
    group: 'Inteligencia',
    items: [
      { to: '/riesgos', label: 'Riesgos ambientales', icon: ShieldCheck, permission: 'risks:read' },
      { to: '/alertas', label: 'Alertas IA', icon: AlertTriangle, permission: 'alerts:read' },
      { to: '/modelos', label: 'Modelos de IA', icon: Bug, permission: 'ml:read' },
    ],
  },
  {
    group: 'Gestión',
    items: [
      { to: '/reportes', label: 'Reportes', icon: FileBarChart2, permission: 'reports:read' },
      { to: '/datos', label: 'Fuentes de datos', icon: Database, permission: 'datasets:read' },
      { to: '/auditoria', label: 'Auditoría', icon: Activity, permission: 'audit:read' },
      { to: '/usuarios', label: 'Usuarios y roles', icon: BadgeCheck, permission: 'users:read' },
    ],
  },
]

export default function Layout() {
  const { user, logout, hasPermission } = useAuth()
  const [open, setOpen] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)
  const location = useLocation()
  const navigate = useNavigate()

  useEffect(() => {
    setOpen(false)
    setMenuOpen(false)
  }, [location.pathname])

  const handleLogout = async () => {
    await logout()
    navigate('/login', { replace: true })
  }

  const sidebar = (
    <div className="flex h-full flex-col bg-brand-900 text-brand-50">
      <div className="flex items-center gap-2.5 px-5 py-5">
        <span className="rounded-xl bg-brand-700/60 p-2">
          <Leaf className="h-5 w-5 text-brand-100" />
        </span>
        <div>
          <p className="text-lg font-black leading-none tracking-tight">SYMOS</p>
          <p className="mt-1 text-[11px] leading-tight text-brand-200">
            Trazabilidad agroproductiva
            <br />y riesgos ambientales
          </p>
        </div>
      </div>

      <nav className="flex-1 space-y-5 overflow-y-auto px-2.5 pb-4">
        {NAV.map((section) => {
          const items = section.items.filter((item) => hasPermission(item.permission))
          if (!items.length) return null
          return (
            <div key={section.group}>
              <p className="px-3 pb-1.5 text-[10px] font-bold uppercase tracking-widest text-brand-400">
                {section.group}
              </p>
              <ul className="space-y-0.5">
                {items.map((item) => {
                  const hasChildItem = section.items.some(
                    (other) => other.to !== item.to && other.to.startsWith(`${item.to}/`),
                  )
                  return (
                    <li key={item.to}>
                      <NavLink
                        to={item.to}
                        end={item.to === '/' || hasChildItem}
                        className={({ isActive }) =>
                          clsx(
                            'flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition',
                            isActive
                              ? 'bg-yellow-300 font-semibold text-black shadow-sm ring-1 ring-yellow-400 hover:bg-yellow-300'
                              : 'text-brand-100/85 hover:bg-brand-800 hover:text-white',
                          )
                        }
                      >
                        <item.icon className="h-4 w-4 shrink-0" />
                        {item.label}
                      </NavLink>
                    </li>
                  )
                })}
              </ul>
            </div>
          )
        })}
      </nav>

      <div className="border-t border-brand-800 px-3 py-3">
        <div className="flex items-center gap-2 rounded-lg px-2 py-1.5">
          <span className="grid h-8 w-8 place-items-center rounded-full bg-brand-700 text-xs font-bold text-white">
            {(user?.full_name || 'U')
              .split(' ')
              .slice(0, 2)
              .map((part) => part[0])
              .join('')}
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate text-xs font-semibold text-white">{user?.full_name}</p>
            <p className="truncate text-[10px] text-brand-300">{user?.role?.name}</p>
          </div>
          <button
            onClick={handleLogout}
            title="Cerrar sesión"
            className="rounded-md p-1.5 text-brand-200 hover:bg-brand-800 hover:text-white"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  )

  return (
    <div className="flex min-h-screen bg-sand-50">
      <aside className="hidden w-64 shrink-0 lg:block">
        <div className="fixed inset-y-0 w-64">{sidebar}</div>
      </aside>

      {open ? (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-brand-950/60" onClick={() => setOpen(false)} />
          <div className="absolute inset-y-0 left-0 w-64 shadow-2xl">{sidebar}</div>
        </div>
      ) : null}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex items-center justify-between gap-3 border-b border-brand-100 bg-white/90 px-4 py-2.5 backdrop-blur lg:px-6">
          <div className="flex items-center gap-2">
            <button
              className="rounded-lg p-2 text-brand-800 hover:bg-brand-50 lg:hidden"
              onClick={() => setOpen((current) => !current)}
              aria-label="Abrir menú"
            >
              {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
            <div className="hidden items-center gap-2 text-xs text-slate-500 sm:flex">
              <span className="rounded-full bg-brand-50 px-2 py-0.5 font-semibold text-brand-700">
                Datos de demostración
              </span>
              <span>Entorno {(typeof window !== 'undefined' && window.__SYMOS_ENV__?.mode) || 'producción'}</span>
            </div>
          </div>

          <div className="relative">
            <button
              onClick={() => setMenuOpen((current) => !current)}
              className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-sm text-slate-700 hover:bg-slate-100"
            >
              <span className="hidden text-right sm:block">
                <span className="block text-xs font-semibold leading-tight">{user?.full_name}</span>
                <span className="block text-[10px] text-slate-500">{user?.email}</span>
              </span>
              <ChevronDown className="h-4 w-4" />
            </button>
            {menuOpen ? (
              <div className="absolute right-0 mt-1 w-56 rounded-xl border border-slate-200 bg-white p-1.5 shadow-lg">
                <p className="px-2.5 py-2 text-[11px] uppercase tracking-wide text-slate-400">
                  Rol: {user?.role?.name}
                </p>
                <button
                  onClick={() => {
                    setMenuOpen(false)
                    navigate('/perfil')
                  }}
                  className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-sm hover:bg-slate-50"
                >
                  <ShieldCheck className="h-4 w-4 text-slate-500" /> Mi cuenta y contraseña
                </button>
                <button
                  onClick={handleLogout}
                  className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-sm text-red-700 hover:bg-red-50"
                >
                  <LogOut className="h-4 w-4" /> Cerrar sesión
                </button>
              </div>
            ) : null}
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 lg:px-6">
          <Outlet />
        </main>

        <footer className="border-t border-brand-100 px-4 py-3 text-center text-[11px] text-slate-500 lg:px-6">
          SYMOS · Plataforma de trazabilidad agroproductiva y evaluación de riesgos ambientales ·
          métricas y datos de demostración claramente identificados
        </footer>
      </div>
    </div>
  )
}
