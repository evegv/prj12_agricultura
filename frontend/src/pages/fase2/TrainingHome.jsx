import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Activity,
  AlertTriangle,
  BrainCircuit,
  CheckCircle2,
  Cpu,
  Database,
  FlaskConical,
  Info,
  PlayCircle,
  RefreshCw,
  Rocket,
} from 'lucide-react'
import { api } from '../../lib/api'
import {
  Badge,
  Callout,
  Card,
  Field,
  PageHeader,
  SectionTitle,
  Select,
  Spinner,
  Stat,
  Tabs,
  useToast,
} from '../../components/ui'
import { useDatasets, formatNumber } from '../fase1/shared'

const HYPER_DEFAULTS = {
  lr: { low: 1e-4, high: 5e-3 },
  epochs: { low: 10, high: 20 },
  weight_decay: { low: 1e-5, high: 1e-2 },
  dropout: { low: 0.1, high: 0.5 },
  early_stopping: { low: 5, high: 10 },
}

const STATUS_TONE = {
  pendiente: 'slate',
  preparando_datos: 'blue',
  ejecutando_optimizacion: 'purple',
  entrenando_modelo: 'blue',
  evaluando_fold: 'amber',
  completado: 'green',
  cancelado: 'slate',
  error: 'red',
}

export default function TrainingHome() {
  const toast = useToast()
  const { datasets, datasetId, setDatasetId } = useDatasets()
  const [catalog, setCatalog] = useState(null)
  const [experiments, setExperiments] = useState([])
  const [loading, setLoading] = useState(true)
  const [selectedModel, setSelectedModel] = useState(null)
  const [feasibility, setFeasibility] = useState(null)
  const [checking, setChecking] = useState(false)
  const [creating, setCreating] = useState(false)
  const [mode, setMode] = useState('auto')
  const [form, setForm] = useState({
    name: '',
    description: '',
    seed: 42,
    outer_folds: 5,
    inner_folds: 3,
    objective: 'f1_macro',
    min_class_samples: 5,
    splitter: 'auto',
    n_trials: 2,
    device: 'cpu',
    image_size: 96,
    epochs_low: 10,
    epochs_high: 12,
    batch_size: 32,
    lr: 0.001,
    lr_low: 1e-4,
    lr_high: 5e-3,
    weight_decay: 1e-4,
    dropout: 0.3,
    optimizer: 'adamw',
    scheduler: 'cosine',
    early_stopping: 5,
    use_pretrained: true,
    strategy: 'partial',
    unfreeze_blocks: 2,
    backbone_lr_factor: 0.1,
    horizontal_flip: true,
    rotation: 10,
    color_jitter: 0.2,
    random_crop: true,
  })

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [cat, list] = await Promise.all([
        api.get('/training/catalog'),
        api.get('/training/experiments', { page_size: 10 }),
      ])
      setCatalog(cat)
      setExperiments(list.items)
      if (!selectedModel && cat.models.length) {
        setSelectedModel(cat.models[2]?.code || cat.models[0].code)
      }
    } catch (err) {
      toast.error(err.detail || 'No se pudo cargar el módulo de entrenamiento')
    } finally {
      setLoading(false)
    }
  }, [selectedModel, toast])

  useEffect(() => { load() }, [load])

  const checkFeasibility = async () => {
    if (!datasetId) return
    setChecking(true)
    try {
      const data = await api.get(`/training/datasets/${datasetId}/feasibility`, {
        outer_folds: form.outer_folds,
        inner_folds: form.inner_folds,
        min_class_samples: form.min_class_samples,
        splitter: form.splitter,
      })
      setFeasibility(data)
      if (!data.ok) toast.error('El dataset no cumple los requisitos de partición')
      else toast.success('El dataset permite la validación anidada solicitada')
    } catch (err) {
      toast.error(err.detail || 'No se pudo comprobar el dataset')
    } finally {
      setChecking(false)
    }
  }

  const model = useMemo(
    () => catalog?.models.find((item) => item.code === selectedModel) || null,
    [catalog, selectedModel],
  )

  const active = catalog?.active_experiment || experiments.find((item) => !item.terminal)

  const buildPayload = () => ({
    name: form.name || `${model?.name || 'Modelo'} · ${new Date().toLocaleDateString('es-PE')}`,
    description: form.description,
    dataset_id: datasetId,
    model: selectedModel,
    mode,
    seed: Number(form.seed),
    hyperparameters: {
      image_size: { space: 'fixed', value: Number(form.image_size) },
      epochs: {
        space: 'int',
        low: Number(form.epochs_low),
        high: Number(form.epochs_high),
        value: Number(form.epochs_low),
      },
      batch_size: { space: 'categorical', choices: [16, 32, 64], value: Number(form.batch_size) },
      lr: {
        space: 'float',
        low: Number(form.lr_low),
        high: Number(form.lr_high),
        log: true,
        value: Number(form.lr),
      },
      weight_decay: { space: 'float', low: 1e-6, high: 1e-2, log: true, value: Number(form.weight_decay) },
      dropout: { space: 'float', low: 0.1, high: 0.5, value: Number(form.dropout) },
      optimizer: { space: 'categorical', choices: ['adamw', 'adam', 'sgd'], value: form.optimizer },
      scheduler: { space: 'categorical', choices: ['cosine', 'plateau', 'none'], value: form.scheduler },
      early_stopping: { space: 'int', low: 5, high: 10, value: Number(form.early_stopping) },
      label_smoothing: { space: 'float', low: 0, high: 0.2, value: 0 },
    },
    transfer_learning: {
      use_pretrained: form.use_pretrained,
      strategy: form.strategy,
      unfreeze_blocks: Number(form.unfreeze_blocks),
      backbone_lr_factor: Number(form.backbone_lr_factor),
    },
    augmentation: {
      horizontal_flip: form.horizontal_flip,
      rotation: Number(form.rotation),
      random_crop: form.random_crop,
      color_jitter: Number(form.color_jitter),
      normalize: true,
    },
    resources: { device: form.device, n_trials: mode === 'manual' ? 1 : Number(form.n_trials), num_workers: 0 },
    nested_cv: {
      outer_folds: Number(form.outer_folds),
      inner_folds: Number(form.inner_folds),
      objective: form.objective,
      min_class_samples: Number(form.min_class_samples),
      splitter: form.splitter,
    },
  })

  const create = async () => {
    if (!selectedModel || !datasetId) {
      toast.error('Seleccione un dataset y un modelo')
      return
    }
    if (active) {
      toast.error('Hay un experimento en ejecución: espere o cancélelo')
      return
    }
    setCreating(true)
    try {
      const experiment = await api.post('/training/experiments', buildPayload())
      toast.success(`Experimento ${experiment.code} lanzado`)
      await load()
    } catch (err) {
      toast.error(err.detail || 'No se pudo crear el experimento')
    } finally {
      setCreating(false)
    }
  }

  if (loading && !catalog) {
    return (
      <div className="flex items-center justify-center gap-2 py-20 text-sm text-slate-500">
        <Spinner /> Cargando catálogo de modelos…
      </div>
    )
  }

  const runtime = catalog?.runtime || {}

  return (
    <div>
      <PageHeader
        icon={BrainCircuit}
        title="Entrenamiento de modelos de IA"
        subtitle="Módulos 01 y 02 · Selección de arquitectura, configuración de hiperparámetros y lanzamiento de experimentos con validación cruzada anidada."
        actions={
          <>
            <button className="btn-ghost" onClick={load}><RefreshCw className="h-4 w-4" /> Actualizar</button>
            <Link className="btn-ghost" to="/experimentos">Repositorio</Link>
            <button className="btn-primary" onClick={create} disabled={creating || Boolean(active)}>
              {creating ? <Spinner /> : <Rocket className="h-4 w-4" />} Lanzar experimento
            </button>
          </>
        }
      />

      <div className="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label="PyTorch" value={runtime.torch || 'no disponible'} hint={`torchvision ${runtime.torchvision || '—'}`} icon={Cpu} />
        <Stat label="Optuna" value={runtime.optuna || 'no disponible'} hint="TPE + MedianPruner" icon={FlaskConical} />
        <Stat label="Dispositivo" value={runtime.device === 'cuda' ? 'GPU' : 'CPU'} hint={`${runtime.cpu_count || '—'} hilos · ${runtime.ram_gb || '—'} GB RAM`} />
        <Stat
          label="Experimento activo"
          value={active ? active.code.split('-').slice(-1)[0] : 'ninguno'}
          hint={active ? active.stage_detail : 'Sin entrenamientos en curso'}
          tone={active ? 'amber' : 'brand'}
          icon={Activity}
        />
      </div>

      {active ? (
        <Callout tone="warning" title="Hay un entrenamiento en ejecución">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span>
              {active.code} · {active.status_label} · {active.progress.toFixed(1)} %
            </span>
            <Link className="font-semibold underline" to={`/entrenamiento/${active.id}`}>Ver monitoreo</Link>
          </div>
        </Callout>
      ) : null}

      {/* Paso 1: dataset */}
      <Card className="mt-4">
        <SectionTitle hint="Solo se utilizan imágenes con categoría, archivo presente y estado distinto de inválido; los duplicados se excluyen para evitar fuga.">
          1 · Dataset de la Fase 1
        </SectionTitle>
        <div className="grid gap-3 md:grid-cols-[1fr_auto]">
          <div>
            <span className="label">Dataset</span>
            <Select
              value={datasetId ?? ''}
              onChange={(value) => { setDatasetId(Number(value)); setFeasibility(null) }}
              options={datasets.map((item) => ({ value: item.id, label: `${item.code} · ${item.name}` }))}
              placeholder="Seleccione un dataset"
            />
          </div>
          <div className="flex items-end">
            <button className="btn-ghost" onClick={checkFeasibility} disabled={checking || !datasetId}>
              {checking ? <Spinner /> : <Database className="h-4 w-4" />} Comprobar dataset
            </button>
          </div>
        </div>

        {feasibility ? (
          <div className="mt-4 space-y-3">
            <div className="flex flex-wrap gap-2 text-xs">
              <Badge tone="slate">{formatNumber(feasibility.usable_images)} imágenes utilizables</Badge>
              <Badge tone="blue">{feasibility.usable_classes} clases</Badge>
              <Badge tone={feasibility.has_groups ? 'green' : 'amber'}>
                {feasibility.has_groups ? `${feasibility.groups.length} grupos` : 'sin grupos'}
              </Badge>
              <Badge tone={feasibility.ok ? 'green' : 'red'}>
                {feasibility.ok ? 'partición viable' : 'partición no viable'}
              </Badge>
            </div>
            <div className="overflow-x-auto">
              <table className="min-w-full text-[11px]">
                <thead className="bg-slate-50">
                  <tr>
                    <th className="th">Clase</th>
                    <th className="th text-right">Imágenes</th>
                    <th className="th">¿Utilizable?</th>
                  </tr>
                </thead>
                <tbody>
                  {feasibility.classes.map((item) => (
                    <tr key={item.name} className="border-t border-slate-100">
                      <td className="td font-medium text-slate-800">{item.name}</td>
                      <td className="td text-right tabular-nums">{item.images}</td>
                      <td className="td">
                        <Badge tone={item.usable ? 'green' : 'slate'}>{item.usable ? 'sí' : `menos de ${feasibility.min_class_samples}`}</Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {feasibility.problems.map((problem) => (
              <Callout key={problem} tone="danger" title="Bloqueo detectado">{problem}</Callout>
            ))}
            {feasibility.warnings.map((warning) => (
              <Callout key={warning} tone="warning" title="Advertencia">{warning}</Callout>
            ))}
          </div>
        ) : null}
      </Card>

      {/* Paso 2: modelos */}
      <Card className="mt-4">
        <SectionTitle hint="Los pesos ImageNet se descargan la primera vez; sin red, el modelo se inicializa aleatoriamente y queda registrado como advertencia.">
          2 · Arquitectura
        </SectionTitle>
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {(catalog?.models || []).map((item) => (
            <button
              key={item.code}
              onClick={() => setSelectedModel(item.code)}
              className={`rounded-xl border p-3 text-left transition ${
                selectedModel === item.code
                  ? 'border-brand-600 bg-brand-50/70 ring-2 ring-brand-200'
                  : 'border-slate-200 hover:border-brand-300 hover:bg-brand-50/30'
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="text-sm font-bold text-brand-900">{item.name}</p>
                  <p className="text-[11px] text-slate-500">{item.family}</p>
                </div>
                {item.is_optional ? <Badge tone="amber">experimental</Badge> : <Badge tone="green">estable</Badge>}
              </div>
              <div className="mt-2 flex flex-wrap gap-1.5 text-[10px]">
                <Badge tone="slate">{item.params_millions} M parámetros</Badge>
                <Badge tone="slate">≈{item.size_mb} MB</Badge>
                <Badge tone={item.gpu_compatible ? 'blue' : 'slate'}>{item.gpu_compatible ? 'GPU' : 'CPU'}</Badge>
              </div>
              <p className="mt-2 line-clamp-3 text-[11px] leading-snug text-slate-600">{item.description}</p>
            </button>
          ))}
        </div>
        {model ? (
          <div className="mt-3 grid gap-3 lg:grid-cols-2">
            <div className="rounded-xl bg-brand-50/60 p-3 text-[11px] leading-snug text-brand-900">
              <p className="font-bold">Ventajas</p>
              <p>{model.advantages}</p>
              <p className="mt-2 font-bold">Requisitos</p>
              <p>{model.compute_requirements}</p>
            </div>
            <div className="rounded-xl bg-amber-50/70 p-3 text-[11px] leading-snug text-amber-900">
              <p className="font-bold">Limitaciones</p>
              <p>{model.limitations}</p>
              <p className="mt-2 font-bold">Estrategia recomendada</p>
              <p>{model.recommended_strategy}</p>
            </div>
          </div>
        ) : null}
      </Card>

      {/* Paso 3: configuración */}
      <Card className="mt-4">
        <SectionTitle hint="En modo automático Optuna propone los valores dentro de los rangos; en modo manual se ejecuta la misma validación anidada con valores fijos.">
          3 · Configuración
        </SectionTitle>
        <Tabs
          tabs={[{ value: 'auto', label: 'Automática (Optuna)' }, { value: 'manual', label: 'Manual' }]}
          active={mode}
          onChange={setMode}
        />
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          <Field label="Nombre del experimento">
            <input className="input" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} placeholder={`${model?.name || ''} · validación anidada`} />
          </Field>
          <Field label="Semilla">
            <input type="number" className="input" value={form.seed} onChange={(event) => setForm({ ...form, seed: event.target.value })} />
          </Field>
          <Field label="Folds externos" hint="El prompt exige 5">
            <input type="number" min={2} max={10} className="input" value={form.outer_folds} onChange={(event) => setForm({ ...form, outer_folds: event.target.value })} />
          </Field>
          <Field label="Folds internos" hint="El prompt exige 3">
            <input type="number" min={2} max={10} className="input" value={form.inner_folds} onChange={(event) => setForm({ ...form, inner_folds: event.target.value })} />
          </Field>
          <Field label="Métrica objetivo">
            <Select
              value={form.objective}
              onChange={(value) => setForm({ ...form, objective: value })}
              options={[
                { value: 'f1_macro', label: 'F1 macro' },
                { value: 'balanced_accuracy', label: 'Balanced accuracy' },
                { value: 'accuracy', label: 'Accuracy' },
                { value: 'roc_auc_ovr', label: 'ROC-AUC (OvR)' },
              ]}
            />
          </Field>
          <Field label="Mínimo de imágenes por clase">
            <input type="number" min={1} className="input" value={form.min_class_samples} onChange={(event) => setForm({ ...form, min_class_samples: event.target.value })} />
          </Field>
          <Field label="Estrategia de partición">
            <Select
              value={form.splitter}
              onChange={(value) => setForm({ ...form, splitter: value })}
              options={[
                { value: 'auto', label: 'Automática (grupos si es viable)' },
                { value: 'stratified_group', label: 'StratifiedGroupKFold (obligatorio)' },
                { value: 'stratified', label: 'StratifiedKFold' },
              ]}
            />
          </Field>
          <Field label={mode === 'auto' ? 'Trials de Optuna por fold' : 'Trials (modo manual = 1)'}>
            <input type="number" min={1} max={20} className="input" disabled={mode === 'manual'} value={mode === 'manual' ? 1 : form.n_trials} onChange={(event) => setForm({ ...form, n_trials: event.target.value })} />
          </Field>
          <Field label="Tamaño de imagen (px)">
            <Select
              value={form.image_size}
              onChange={(value) => setForm({ ...form, image_size: value })}
              options={[64, 96, 128, 160, 224].map((size) => ({ value: size, label: `${size} × ${size}` }))}
            />
          </Field>
          <Field label="Batch size">
            <Select
              value={form.batch_size}
              onChange={(value) => setForm({ ...form, batch_size: value })}
              options={[16, 32, 64].map((size) => ({ value: size, label: String(size) }))}
            />
          </Field>
          <Field label="Optimizador">
            <Select
              value={form.optimizer}
              onChange={(value) => setForm({ ...form, optimizer: value })}
              options={[{ value: 'adamw', label: 'AdamW' }, { value: 'adam', label: 'Adam' }, { value: 'sgd', label: 'SGD' }]}
            />
          </Field>
          <Field label="Scheduler">
            <Select
              value={form.scheduler}
              onChange={(value) => setForm({ ...form, scheduler: value })}
              options={[{ value: 'cosine', label: 'CosineAnnealing' }, { value: 'plateau', label: 'ReduceLROnPlateau' }, { value: 'none', label: 'Sin scheduler' }]}
            />
          </Field>
          <Field label="Learning rate (valor)">
            <input type="number" step="0.0001" className="input" value={form.lr} onChange={(event) => setForm({ ...form, lr: event.target.value })} />
          </Field>
          <Field label="Rango de learning rate">
            <div className="flex gap-2">
              <input type="number" step="0.0001" className="input" value={form.lr_low} onChange={(event) => setForm({ ...form, lr_low: event.target.value })} />
              <input type="number" step="0.0001" className="input" value={form.lr_high} onChange={(event) => setForm({ ...form, lr_high: event.target.value })} />
            </div>
          </Field>
          <Field label="Épocas (mínimo · máximo)">
            <div className="flex gap-2">
              <input type="number" min={10} max={50} className="input" value={form.epochs_low} onChange={(event) => setForm({ ...form, epochs_low: event.target.value })} />
              <input type="number" min={10} max={50} className="input" value={form.epochs_high} onChange={(event) => setForm({ ...form, epochs_high: event.target.value })} />
            </div>
          </Field>
          <Field label="Weight decay">
            <input type="number" step="0.00001" className="input" value={form.weight_decay} onChange={(event) => setForm({ ...form, weight_decay: event.target.value })} />
          </Field>
          <Field label="Dropout">
            <input type="number" step="0.05" min={0.1} max={0.5} className="input" value={form.dropout} onChange={(event) => setForm({ ...form, dropout: event.target.value })} />
          </Field>
          <Field label="Early stopping (épocas)">
            <input type="number" min={5} max={10} className="input" value={form.early_stopping} onChange={(event) => setForm({ ...form, early_stopping: event.target.value })} />
          </Field>
        </div>

        <div className="mt-4 grid gap-3 lg:grid-cols-2">
          <div className="rounded-xl border border-slate-200 p-3">
            <p className="mb-2 text-xs font-bold uppercase tracking-wide text-brand-800">Transfer learning</p>
            <div className="grid gap-2 sm:grid-cols-2">
              <label className="inline-flex items-center gap-2 text-xs">
                <input type="checkbox" checked={form.use_pretrained} onChange={(event) => setForm({ ...form, use_pretrained: event.target.checked })} />
                Usar pesos ImageNet
              </label>
              <Field label="Estrategia">
                <Select
                  value={form.strategy}
                  onChange={(value) => setForm({ ...form, strategy: value })}
                  options={[
                    { value: 'head', label: 'Solo clasificador' },
                    { value: 'partial', label: 'Parcial (últimos bloques)' },
                    { value: 'full', label: 'Fine-tuning completo' },
                  ]}
                />
              </Field>
              <Field label="Bloques desbloqueados">
                <input type="number" min={0} max={10} className="input" value={form.unfreeze_blocks} onChange={(event) => setForm({ ...form, unfreeze_blocks: event.target.value })} />
              </Field>
              <Field label="LR del backbone (factor)">
                <input type="number" step="0.05" className="input" value={form.backbone_lr_factor} onChange={(event) => setForm({ ...form, backbone_lr_factor: event.target.value })} />
              </Field>
            </div>
          </div>
          <div className="rounded-xl border border-slate-200 p-3">
            <p className="mb-2 text-xs font-bold uppercase tracking-wide text-brand-800">Aumento de datos (solo entrenamiento)</p>
            <div className="grid gap-2 sm:grid-cols-2">
              <label className="inline-flex items-center gap-2 text-xs">
                <input type="checkbox" checked={form.horizontal_flip} onChange={(event) => setForm({ ...form, horizontal_flip: event.target.checked })} />
                Volteo horizontal
              </label>
              <label className="inline-flex items-center gap-2 text-xs">
                <input type="checkbox" checked={form.random_crop} onChange={(event) => setForm({ ...form, random_crop: event.target.checked })} />
                Recorte aleatorio
              </label>
              <Field label="Rotación (grados)">
                <input type="number" min={0} max={45} className="input" value={form.rotation} onChange={(event) => setForm({ ...form, rotation: event.target.value })} />
              </Field>
              <Field label="Color jitter">
                <input type="number" step="0.05" min={0} max={1} className="input" value={form.color_jitter} onChange={(event) => setForm({ ...form, color_jitter: event.target.value })} />
              </Field>
            </div>
            <p className="mt-2 text-[10px] text-slate-500">
              La validación externa no recibe aumentos: solo redimensionado y recorte central.
            </p>
          </div>
        </div>

        <Callout tone="info" title="Qué se ejecutará">
          {form.outer_folds} folds externos × {form.inner_folds} internos · {mode === 'manual' ? '1 configuración fija' : `${form.n_trials} trials de Optuna por fold`} ·{' '}
          {mode === 'manual' ? 'sin búsqueda' : 'TPESampler + MedianPruner'} · objetivo {form.objective}. Cada fold externo optimiza por separado y
          evalúa una sola vez sobre su partición reservada.
        </Callout>
      </Card>

      {/* Experimentos recientes */}
      <Card className="mt-4">
        <SectionTitle hint="Los resultados se conservan aunque se lance otro experimento.">Experimentos recientes</SectionTitle>
        {experiments.length ? (
          <div className="overflow-x-auto">
            <table className="min-w-full text-[11px]">
              <thead className="bg-slate-50">
                <tr>
                  <th className="th">Código</th>
                  <th className="th">Modelo</th>
                  <th className="th">Estado</th>
                  <th className="th text-right">Progreso</th>
                  <th className="th text-right">F1 macro (ext.)</th>
                  <th className="th text-right">Duración</th>
                  <th className="th" />
                </tr>
              </thead>
              <tbody>
                {experiments.map((item) => (
                  <tr key={item.id} className="border-t border-slate-100">
                    <td className="td font-mono">{item.code}</td>
                    <td className="td">{item.model_name}</td>
                    <td className="td">
                      <Badge tone={STATUS_TONE[item.status] || 'slate'}>{item.status_label}</Badge>
                    </td>
                    <td className="td text-right tabular-nums">{item.progress.toFixed(1)} %</td>
                    <td className="td text-right tabular-nums">
                      {item.metrics_agg?.metrics?.f1_macro?.mean != null
                        ? `${item.metrics_agg.metrics.f1_macro.mean.toFixed(4)} ± ${item.metrics_agg.metrics.f1_macro.std.toFixed(4)}`
                        : '—'}
                    </td>
                    <td className="td text-right tabular-nums">{item.duration_s ? `${Math.round(item.duration_s)} s` : '—'}</td>
                    <td className="td text-right">
                      <Link className="font-semibold text-brand-700 hover:underline" to={`/entrenamiento/${item.id}`}>
                        Abrir
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-xs text-slate-500">Todavía no hay experimentos registrados.</p>
        )}
      </Card>

      <Callout tone="warning" title="Advertencia científica">
        Los modelos se entrenan con el dataset de demostración etiquetado de la Fase 1. Los resultados son reales pero
        corresponden a datos sintéticos: no demuestran capacidad de detección ambiental ni sustituyen la verificación de
        trazabilidad.
      </Callout>
    </div>
  )
}
