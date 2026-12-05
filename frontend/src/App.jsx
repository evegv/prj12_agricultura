import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import Layout from './components/Layout'
import { Spinner } from './components/ui'
import { useAuth } from './lib/auth'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import Producers from './pages/Producers'
import FarmUnits from './pages/FarmUnits'
import Plots from './pages/Plots'
import PlotDetail from './pages/PlotDetail'
import Traceability from './pages/Traceability'
import Documents from './pages/Documents'
import Risks from './pages/Risks'
import Alerts from './pages/Alerts'
import Models from './pages/Models'
import Reports from './pages/Reports'
import Audit from './pages/Audit'
import Users from './pages/Users'
import MapPage from './pages/MapPage'
import Datasets from './pages/Datasets'
import Verify from './pages/Verify'
import Profile from './pages/Profile'
import ImageExplorer from './pages/fase1/ImageExplorer'
import ImageDatasets from './pages/fase1/ImageDatasets'
import ImageMetadata from './pages/fase1/ImageMetadata'
import ImageValidation from './pages/fase1/ImageValidation'
import ImageStatistics from './pages/fase1/ImageStatistics'
import TrainingHome from './pages/fase2/TrainingHome'
import TrainingDetail from './pages/fase2/TrainingDetail'
import Experiments from './pages/fase2/Experiments'
import EvaluationHome from './pages/fase3/EvaluationHome'
import EvaluationDetail from './pages/fase3/EvaluationDetail'
import XaiHome from './pages/fase4/XaiHome'
import XaiViewer from './pages/fase4/XaiViewer'
import XaiDashboard from './pages/fase4/XaiDashboard'
import ReportsHome from './pages/fase5/ReportsHome'
import ReportViewer from './pages/fase5/ReportViewer'
import ReportsDashboard from './pages/fase5/ReportsDashboard'
import InferenceHome from './pages/fase6/InferenceHome'
import InferenceDetail from './pages/fase6/InferenceDetail'
import InferenceDashboard from './pages/fase6/InferenceDashboard'
import OptunaHome from './pages/fase7/OptunaHome'
import OptunaStudy from './pages/fase7/OptunaStudy'

function RequireAuth({ children }) {
  const { user, loading } = useAuth()
  const location = useLocation()
  if (loading) {
    return (
      <div className="grid min-h-screen place-items-center bg-sand-50">
        <div className="flex items-center gap-3 text-sm text-slate-600">
          <Spinner /> Cargando sesión…
        </div>
      </div>
    )
  }
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />
  return children
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/verificar/:token" element={<Verify />} />
      <Route
        element={
          <RequireAuth>
            <Layout />
          </RequireAuth>
        }
      >
        <Route path="/" element={<Dashboard />} />
        <Route path="/mapa" element={<MapPage />} />
        <Route path="/productores" element={<Producers />} />
        <Route path="/unidades" element={<FarmUnits />} />
        <Route path="/lotes" element={<Plots />} />
        <Route path="/lotes/:id" element={<PlotDetail />} />
        <Route path="/trazabilidad" element={<Traceability />} />
        <Route path="/documentos" element={<Documents />} />
        <Route path="/riesgos" element={<Risks />} />
        <Route path="/alertas" element={<Alerts />} />
        <Route path="/modelos" element={<Models />} />
        <Route path="/reportes" element={<Reports />} />
        <Route path="/datos" element={<Datasets />} />
        <Route path="/imagenes" element={<ImageExplorer />} />
        <Route path="/imagenes/datasets" element={<ImageDatasets />} />
        <Route path="/imagenes/metadatos" element={<ImageMetadata />} />
        <Route path="/imagenes/validacion" element={<ImageValidation />} />
        <Route path="/imagenes/estadistica" element={<ImageStatistics />} />
        <Route path="/entrenamiento" element={<TrainingHome />} />
        <Route path="/entrenamiento/:id" element={<TrainingDetail />} />
        <Route path="/experimentos" element={<Experiments />} />
        <Route path="/evaluacion" element={<EvaluationHome />} />
        <Route path="/evaluacion/:id" element={<EvaluationDetail />} />
        <Route path="/xai" element={<XaiHome />} />
        <Route path="/xai/panel" element={<XaiDashboard />} />
        <Route path="/xai/:id" element={<XaiViewer />} />
        <Route path="/informes" element={<ReportsHome />} />
        <Route path="/informes/panel" element={<ReportsDashboard />} />
        <Route path="/informes/:id" element={<ReportViewer />} />
        <Route path="/inferencia" element={<InferenceHome />} />
        <Route path="/inferencia/panel" element={<InferenceDashboard />} />
        <Route path="/inferencia/:id" element={<InferenceDetail />} />
        <Route path="/optuna" element={<OptunaHome />} />
        <Route path="/optuna/:id" element={<OptunaStudy />} />
        <Route path="/auditoria" element={<Audit />} />
        <Route path="/usuarios" element={<Users />} />
        <Route path="/perfil" element={<Profile />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
