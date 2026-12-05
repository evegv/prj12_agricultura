"""Modelo de datos de la Fase 2: entrenamiento y evaluación de modelos de IA.

Catorce tablas que cubren el ciclo experimental completo: catálogo de arquitecturas,
experimento, configuración de modelo y de validación cruzada, trials de Optuna, folds
externos e internos, métricas de entrenamiento y de evaluación, predicciones,
checkpoints, registros, explicaciones y muestras de recursos.

Igual que en la Fase 1, se define aquí su propio ``Base``/``TimestampMixin`` para que
el módulo pueda importarse de forma independiente sin ciclos con ``app.models``.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


EXPERIMENT_STATES: tuple[str, ...] = (
    "pendiente",
    "preparando_datos",
    "ejecutando_optimizacion",
    "entrenando_modelo",
    "evaluando_fold",
    "completado",
    "cancelado",
    "error",
)

TERMINAL_STATES: tuple[str, ...] = ("completado", "cancelado", "error")


class MLModel(Base, TimestampMixin):
    """Catálogo de arquitecturas disponibles (transfer learning desde ImageNet)."""

    __tablename__ = "ml_models"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    family: Mapped[str] = mapped_column(String(60), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    params_millions: Mapped[float] = mapped_column(Float, default=0.0)
    size_mb: Mapped[float] = mapped_column(Float, default=0.0)
    weights_id: Mapped[str] = mapped_column(String(60), default="")
    pretrained_available: Mapped[bool] = mapped_column(Boolean, default=True)
    advantages: Mapped[str] = mapped_column(Text, default="")
    limitations: Mapped[str] = mapped_column(Text, default="")
    compute_requirements: Mapped[str] = mapped_column(Text, default="")
    gpu_compatible: Mapped[bool] = mapped_column(Boolean, default=True)
    recommended_strategy: Mapped[str] = mapped_column(Text, default="")
    default_image_size: Mapped[int] = mapped_column(Integer, default=224)
    is_optional: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=100)

    experiments: Mapped[list["MLExperiment"]] = relationship(back_populates="model")


class MLExperiment(Base, TimestampMixin):
    """Un experimento: una arquitectura sobre un dataset con una configuración dada."""

    __tablename__ = "ml_experiments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    dataset_id: Mapped[int] = mapped_column(
        ForeignKey("image_datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    model_id: Mapped[int | None] = mapped_column(
        ForeignKey("ml_models.id", ondelete="SET NULL"), index=True
    )
    model_code: Mapped[str] = mapped_column(String(60), nullable=False)
    task_type: Mapped[str] = mapped_column(String(40), default="clasificacion_imagenes")
    #: pendiente | preparando_datos | ejecutando_optimizacion | entrenando_modelo |
    #: evaluando_fold | completado | cancelado | error
    status: Mapped[str] = mapped_column(String(40), default="pendiente", nullable=False, index=True)
    stage_detail: Mapped[str] = mapped_column(String(200), default="")
    progress: Mapped[float] = mapped_column(Float, default=0.0)
    current_outer_fold: Mapped[int] = mapped_column(Integer, default=0)
    current_trial: Mapped[int] = mapped_column(Integer, default=0)
    current_epoch: Mapped[int] = mapped_column(Integer, default=0)
    total_outer_folds: Mapped[int] = mapped_column(Integer, default=5)
    trials_per_fold: Mapped[int] = mapped_column(Integer, default=0)
    seed: Mapped[int] = mapped_column(Integer, default=42)
    config: Mapped[dict] = mapped_column(JSONB, default=dict)
    environment: Mapped[dict] = mapped_column(JSONB, default=dict)
    metrics_agg: Mapped[dict] = mapped_column(JSONB, default=dict)
    best_params: Mapped[dict] = mapped_column(JSONB, default=dict)
    error_message: Mapped[str] = mapped_column(Text, default="")
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    pid: Mapped[int | None] = mapped_column(Integer)
    log_path: Mapped[str] = mapped_column(String(400), default="")
    checkpoint_dir: Mapped[str] = mapped_column(String(400), default="")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_s: Mapped[float] = mapped_column(Float, default=0.0)

    model: Mapped[MLModel | None] = relationship(back_populates="experiments")
    outer_folds: Mapped[list["MLOuterFold"]] = relationship(
        back_populates="experiment", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('pendiente','preparando_datos','ejecutando_optimizacion',"
            "'entrenando_modelo','evaluando_fold','completado','cancelado','error')",
            name="ck_ml_experiment_status",
        ),
        Index("ix_ml_experiments_status_created", "status", "created_at"),
    )


class MLModelConfig(Base, TimestampMixin):
    """Configuración de hiperparámetros del experimento (modo auto o manual)."""

    __tablename__ = "ml_model_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    experiment_id: Mapped[int] = mapped_column(
        ForeignKey("ml_experiments.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    #: auto (Optuna) | manual (valores fijos)
    mode: Mapped[str] = mapped_column(String(20), default="auto", nullable=False)
    hyperparameters: Mapped[dict] = mapped_column(JSONB, default=dict)
    transfer_learning: Mapped[dict] = mapped_column(JSONB, default=dict)
    augmentation: Mapped[dict] = mapped_column(JSONB, default=dict)
    resources: Mapped[dict] = mapped_column(JSONB, default=dict)
    loss_function: Mapped[str] = mapped_column(String(60), default="cross_entropy")
    notes: Mapped[str] = mapped_column(Text, default="")

    __table_args__ = (CheckConstraint("mode IN ('auto','manual')", name="ck_ml_config_mode"),)


class MLCrossValidationConfig(Base, TimestampMixin):
    """Configuración de la validación cruzada anidada."""

    __tablename__ = "ml_cv_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    experiment_id: Mapped[int] = mapped_column(
        ForeignKey("ml_experiments.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    outer_folds: Mapped[int] = mapped_column(Integer, default=5)
    inner_folds: Mapped[int] = mapped_column(Integer, default=3)
    splitter: Mapped[str] = mapped_column(String(60), default="auto")
    grouping_field: Mapped[str] = mapped_column(String(60), default="group")
    seed: Mapped[int] = mapped_column(Integer, default=42)
    min_class_samples: Mapped[int] = mapped_column(Integer, default=5)
    objective: Mapped[str] = mapped_column(String(40), default="f1_macro")
    n_samples: Mapped[int] = mapped_column(Integer, default=0)
    n_classes: Mapped[int] = mapped_column(Integer, default=0)
    classes: Mapped[list] = mapped_column(JSONB, default=list)
    exclusions: Mapped[dict] = mapped_column(JSONB, default=dict)
    notes: Mapped[str] = mapped_column(Text, default="")

    __table_args__ = (
        CheckConstraint("outer_folds >= 2", name="ck_ml_cv_outer"),
        CheckConstraint("inner_folds >= 2", name="ck_ml_cv_inner"),
    )


class MLTrial(Base, TimestampMixin):
    """Un trial de Optuna dentro de un fold externo concreto."""

    __tablename__ = "ml_trials"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    experiment_id: Mapped[int] = mapped_column(
        ForeignKey("ml_experiments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    outer_fold: Mapped[int] = mapped_column(Integer, nullable=False)
    trial_number: Mapped[int] = mapped_column(Integer, nullable=False)
    #: complete | pruned | fail
    state: Mapped[str] = mapped_column(String(20), default="complete")
    params: Mapped[dict] = mapped_column(JSONB, default=dict)
    value: Mapped[float | None] = mapped_column(Float)
    duration_s: Mapped[float] = mapped_column(Float, default=0.0)
    inner_scores: Mapped[list] = mapped_column(JSONB, default=list)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("experiment_id", "outer_fold", "trial_number", name="uq_ml_trial"),
        Index("ix_ml_trials_experiment_fold", "experiment_id", "outer_fold"),
    )


class MLInnerFold(Base, TimestampMixin):
    """Resultado de un fold interno (uno de los tres de cada trial)."""

    __tablename__ = "ml_inner_folds"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    experiment_id: Mapped[int] = mapped_column(
        ForeignKey("ml_experiments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    trial_id: Mapped[int] = mapped_column(
        ForeignKey("ml_trials.id", ondelete="CASCADE"), nullable=False, index=True
    )
    outer_fold: Mapped[int] = mapped_column(Integer, nullable=False)
    inner_fold: Mapped[int] = mapped_column(Integer, nullable=False)
    metric: Mapped[float] = mapped_column(Float, default=0.0)
    accuracy: Mapped[float] = mapped_column(Float, default=0.0)
    f1_macro: Mapped[float] = mapped_column(Float, default=0.0)
    loss: Mapped[float] = mapped_column(Float, default=0.0)
    epochs_run: Mapped[int] = mapped_column(Integer, default=0)
    n_train: Mapped[int] = mapped_column(Integer, default=0)
    n_val: Mapped[int] = mapped_column(Integer, default=0)
    duration_s: Mapped[float] = mapped_column(Float, default=0.0)


class MLOuterFold(Base, TimestampMixin):
    """Resultado de un fold externo: la única evaluación sobre outer_val."""

    __tablename__ = "ml_outer_folds"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    experiment_id: Mapped[int] = mapped_column(
        ForeignKey("ml_experiments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    fold_number: Mapped[int] = mapped_column(Integer, nullable=False)
    n_train: Mapped[int] = mapped_column(Integer, default=0)
    n_val: Mapped[int] = mapped_column(Integer, default=0)
    n_classes: Mapped[int] = mapped_column(Integer, default=0)
    best_params: Mapped[dict] = mapped_column(JSONB, default=dict)
    inner_score: Mapped[float] = mapped_column(Float, default=0.0)
    inner_std: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(20), default="pendiente")
    metrics: Mapped[dict] = mapped_column(JSONB, default=dict)
    confusion: Mapped[list] = mapped_column(JSONB, default=list)
    per_class: Mapped[dict] = mapped_column(JSONB, default=dict)
    class_labels: Mapped[list] = mapped_column(JSONB, default=list)
    duration_s: Mapped[float] = mapped_column(Float, default=0.0)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    experiment: Mapped[MLExperiment] = relationship(back_populates="outer_folds")

    __table_args__ = (
        UniqueConstraint("experiment_id", "fold_number", name="uq_ml_outer_fold"),
    )


class MLTrainMetric(Base, TimestampMixin):
    """Métricas por época (entrenamiento interno o reentrenamiento del fold)."""

    __tablename__ = "ml_train_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    experiment_id: Mapped[int] = mapped_column(
        ForeignKey("ml_experiments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    outer_fold: Mapped[int] = mapped_column(Integer, nullable=False)
    trial_number: Mapped[int | None] = mapped_column(Integer)
    #: inner | retrain
    phase: Mapped[str] = mapped_column(String(20), default="retrain")
    epoch: Mapped[int] = mapped_column(Integer, nullable=False)
    split: Mapped[str] = mapped_column(String(10), default="train")
    loss: Mapped[float] = mapped_column(Float, default=0.0)
    accuracy: Mapped[float] = mapped_column(Float, default=0.0)
    f1_macro: Mapped[float] = mapped_column(Float, default=0.0)
    lr: Mapped[float] = mapped_column(Float, default=0.0)
    duration_s: Mapped[float] = mapped_column(Float, default=0.0)

    __table_args__ = (
        Index("ix_ml_train_metrics_exp_fold", "experiment_id", "outer_fold", "phase"),
    )


class MLEvalMetric(Base, TimestampMixin):
    """Métricas de evaluación externa (una fila por fold externo)."""

    __tablename__ = "ml_eval_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    experiment_id: Mapped[int] = mapped_column(
        ForeignKey("ml_experiments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    outer_fold: Mapped[int] = mapped_column(Integer, nullable=False)
    scope: Mapped[str] = mapped_column(String(20), default="external")
    n_samples: Mapped[int] = mapped_column(Integer, default=0)
    accuracy: Mapped[float] = mapped_column(Float, default=0.0)
    precision_macro: Mapped[float] = mapped_column(Float, default=0.0)
    recall_macro: Mapped[float] = mapped_column(Float, default=0.0)
    f1_macro: Mapped[float] = mapped_column(Float, default=0.0)
    f1_weighted: Mapped[float] = mapped_column(Float, default=0.0)
    balanced_accuracy: Mapped[float] = mapped_column(Float, default=0.0)
    roc_auc_ovr: Mapped[float | None] = mapped_column(Float)
    pr_auc: Mapped[float | None] = mapped_column(Float)
    sensitivity: Mapped[float] = mapped_column(Float, default=0.0)
    specificity: Mapped[float] = mapped_column(Float, default=0.0)
    metrics: Mapped[dict] = mapped_column(JSONB, default=dict)

    __table_args__ = (
        UniqueConstraint("experiment_id", "outer_fold", name="uq_ml_eval_fold"),
    )


class MLPrediction(Base, TimestampMixin):
    """Predicción individual sobre outer_val (base de ROC, PR y explicabilidad)."""

    __tablename__ = "ml_predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    experiment_id: Mapped[int] = mapped_column(
        ForeignKey("ml_experiments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    outer_fold: Mapped[int] = mapped_column(Integer, nullable=False)
    image_uid: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    image_id: Mapped[int | None] = mapped_column(ForeignKey("images.id", ondelete="SET NULL"))
    y_true: Mapped[str] = mapped_column(String(80), nullable=False)
    y_pred: Mapped[str] = mapped_column(String(80), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    correct: Mapped[bool] = mapped_column(Boolean, default=False)
    proba: Mapped[dict] = mapped_column(JSONB, default=dict)

    __table_args__ = (
        UniqueConstraint("experiment_id", "outer_fold", "image_uid", name="uq_ml_prediction"),
    )


class MLCheckpoint(Base, TimestampMixin):
    """Checkpoint guardado por fold externo."""

    __tablename__ = "ml_checkpoints"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    experiment_id: Mapped[int] = mapped_column(
        ForeignKey("ml_experiments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    outer_fold: Mapped[int] = mapped_column(Integer, nullable=False)
    path: Mapped[str] = mapped_column(String(400), nullable=False)
    epoch: Mapped[int] = mapped_column(Integer, default=0)
    val_loss: Mapped[float] = mapped_column(Float, default=0.0)
    val_f1_macro: Mapped[float] = mapped_column(Float, default=0.0)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    sha256: Mapped[str] = mapped_column(String(64), default="")


class MLLog(Base):
    """Registro de ejecución del experimento (nivel y mensaje legibles)."""

    __tablename__ = "ml_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    experiment_id: Mapped[int] = mapped_column(
        ForeignKey("ml_experiments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    level: Mapped[str] = mapped_column(String(10), default="info")
    message: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )


class MLExplanation(Base, TimestampMixin):
    """Explicación de una predicción individual (Grad-CAM o Integrated Gradients)."""

    __tablename__ = "ml_explanations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    experiment_id: Mapped[int] = mapped_column(
        ForeignKey("ml_experiments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    outer_fold: Mapped[int] = mapped_column(Integer, nullable=False)
    image_uid: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    method: Mapped[str] = mapped_column(String(30), default="grad_cam")
    predicted_label: Mapped[str] = mapped_column(String(80), default="")
    real_label: Mapped[str] = mapped_column(String(80), default="")
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    proba: Mapped[dict] = mapped_column(JSONB, default=dict)
    original_path: Mapped[str] = mapped_column(String(400), default="")
    heatmap_path: Mapped[str] = mapped_column(String(400), default="")
    overlay_path: Mapped[str] = mapped_column(String(400), default="")
    top_regions: Mapped[list] = mapped_column(JSONB, default=list)
    interpretation: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    __table_args__ = (
        UniqueConstraint("experiment_id", "outer_fold", "image_uid", "method", name="uq_ml_explanation"),
    )


class MLResourceSample(Base):
    """Muestra periódica de uso de CPU, memoria y GPU durante el entrenamiento."""

    __tablename__ = "ml_resources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    experiment_id: Mapped[int] = mapped_column(
        ForeignKey("ml_experiments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ts: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )
    cpu_percent: Mapped[float] = mapped_column(Float, default=0.0)
    ram_mb: Mapped[float] = mapped_column(Float, default=0.0)
    gpu_percent: Mapped[float | None] = mapped_column(Float)
    vram_mb: Mapped[float | None] = mapped_column(Float)
    threads: Mapped[int] = mapped_column(Integer, default=0)


# ---------------------------------------------------------------------------
# Las claves foráneas apuntan a tablas del núcleo (users) y de la Fase 1
# (image_datasets, images). Se importan aquí para que SQLAlchemy pueda resolverlas
# también cuando este módulo se usa de forma aislada (scripts, pruebas, motor).
# ---------------------------------------------------------------------------
import app.models  # noqa: E402,F401
import app.models_images  # noqa: E402,F401
