"""Modelo de datos de la Fase 3: evaluación y validación estadística de modelos.

Catorce tablas que congelan el resultado de una evaluación: qué experimentos se
compararon, las predicciones externas usadas, las métricas (agregadas y por fold), las
métricas por clase, las matrices de confusión, las curvas ROC y PR, las pruebas
estadísticas, las comparaciones pareadas, los intervalos de confianza, las
explicaciones XAI, el modelo recomendado y los reportes generados.

Principio de diseño: la evaluación **no modifica** los experimentos de la Fase 2; copia
sus predicciones externas para que el resultado sea auditable aunque el experimento
cambie de estado.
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


class EvalRun(Base, TimestampMixin):
    """Una evaluación: un conjunto de experimentos comparados con una configuración."""

    __tablename__ = "eval_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    dataset_id: Mapped[int] = mapped_column(
        ForeignKey("image_datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(20), default="completado", nullable=False)
    config: Mapped[dict] = mapped_column(JSONB, default=dict)
    classes: Mapped[list] = mapped_column(JSONB, default=list)
    experiments_count: Mapped[int] = mapped_column(Integer, default=0)
    predictions_count: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    models: Mapped[list["EvalModel"]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint("status IN ('en_proceso','completado','error')", name="ck_eval_run_status"),
    )


class EvalModel(Base, TimestampMixin):
    """Modelo (experimento de la Fase 2) incluido en la evaluación."""

    __tablename__ = "eval_models"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    eval_id: Mapped[int] = mapped_column(
        ForeignKey("eval_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    experiment_id: Mapped[int] = mapped_column(
        ForeignKey("ml_experiments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    model_code: Mapped[str] = mapped_column(String(60), nullable=False)
    label: Mapped[str] = mapped_column(String(160), default="")
    n_params: Mapped[int] = mapped_column(Integer, default=0)
    checkpoint_size_mb: Mapped[float] = mapped_column(Float, default=0.0)
    inference_ms: Mapped[float] = mapped_column(Float, default=0.0)
    folds: Mapped[int] = mapped_column(Integer, default=0)
    predictions: Mapped[int] = mapped_column(Integer, default=0)
    integrity: Mapped[dict] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="ok")
    notes: Mapped[str] = mapped_column(Text, default="")

    run: Mapped[EvalRun] = relationship(back_populates="models")

    __table_args__ = (
        UniqueConstraint("eval_id", "experiment_id", name="uq_eval_model_experiment"),
    )


class EvalPrediction(Base):
    """Copia congelada de una predicción externa (una por imagen y experimento)."""

    __tablename__ = "eval_predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    eval_id: Mapped[int] = mapped_column(
        ForeignKey("eval_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    experiment_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    image_uid: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    image_id: Mapped[int | None] = mapped_column(ForeignKey("images.id", ondelete="SET NULL"))
    fold: Mapped[int] = mapped_column(Integer, nullable=False)
    y_true: Mapped[str] = mapped_column(String(80), nullable=False)
    y_pred: Mapped[str] = mapped_column(String(80), nullable=False)
    correct: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    proba: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("eval_id", "experiment_id", "image_uid", name="uq_eval_prediction"),
        Index("ix_eval_predictions_eval_model", "eval_id", "experiment_id"),
    )


class EvalMetric(Base):
    """Métricas de un modelo: sobre predicciones concatenadas o por fold externo."""

    __tablename__ = "eval_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    eval_id: Mapped[int] = mapped_column(
        ForeignKey("eval_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    experiment_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    #: pooled (predicciones externas concatenadas) | fold
    scope: Mapped[str] = mapped_column(String(10), default="pooled", nullable=False)
    fold: Mapped[int | None] = mapped_column(Integer)
    n: Mapped[int] = mapped_column(Integer, default=0)
    accuracy: Mapped[float] = mapped_column(Float, default=0.0)
    precision_macro: Mapped[float] = mapped_column(Float, default=0.0)
    recall_macro: Mapped[float] = mapped_column(Float, default=0.0)
    f1_macro: Mapped[float] = mapped_column(Float, default=0.0)
    f1_weighted: Mapped[float] = mapped_column(Float, default=0.0)
    balanced_accuracy: Mapped[float] = mapped_column(Float, default=0.0)
    roc_auc_ovr: Mapped[float | None] = mapped_column(Float)
    pr_auc: Mapped[float | None] = mapped_column(Float)
    specificity: Mapped[float] = mapped_column(Float, default=0.0)
    kappa: Mapped[float | None] = mapped_column(Float)
    mcc: Mapped[float | None] = mapped_column(Float)
    log_loss: Mapped[float | None] = mapped_column(Float)
    brier: Mapped[float | None] = mapped_column(Float)
    metrics: Mapped[dict] = mapped_column(JSONB, default=dict)

    __table_args__ = (
        UniqueConstraint("eval_id", "experiment_id", "scope", "fold", name="uq_eval_metric"),
    )


class EvalClassMetric(Base):
    """Métricas por clase (precisión, recall, F1 y soporte)."""

    __tablename__ = "eval_class_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    eval_id: Mapped[int] = mapped_column(
        ForeignKey("eval_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    experiment_id: Mapped[int] = mapped_column(Integer, nullable=False)
    scope: Mapped[str] = mapped_column(String(10), default="pooled")
    fold: Mapped[int | None] = mapped_column(Integer)
    class_name: Mapped[str] = mapped_column(String(80), nullable=False)
    precision: Mapped[float] = mapped_column(Float, default=0.0)
    recall: Mapped[float] = mapped_column(Float, default=0.0)
    f1: Mapped[float] = mapped_column(Float, default=0.0)
    support: Mapped[int] = mapped_column(Integer, default=0)
    specificity: Mapped[float] = mapped_column(Float, default=0.0)

    __table_args__ = (
        UniqueConstraint("eval_id", "experiment_id", "scope", "fold", "class_name", name="uq_eval_class_metric"),
    )


class EvalConfusion(Base):
    """Matriz de confusión en valores absolutos y normalizada por clase real."""

    __tablename__ = "eval_confusion_matrices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    eval_id: Mapped[int] = mapped_column(
        ForeignKey("eval_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    experiment_id: Mapped[int] = mapped_column(Integer, nullable=False)
    scope: Mapped[str] = mapped_column(String(10), default="pooled")
    fold: Mapped[int | None] = mapped_column(Integer)
    labels: Mapped[list] = mapped_column(JSONB, default=list)
    matrix: Mapped[list] = mapped_column(JSONB, default=list)
    normalized: Mapped[list] = mapped_column(JSONB, default=list)
    totals: Mapped[dict] = mapped_column(JSONB, default=dict)

    __table_args__ = (
        UniqueConstraint("eval_id", "experiment_id", "scope", "fold", name="uq_eval_confusion"),
    )


class EvalRoc(Base):
    """Curva ROC por clase y su AUC."""

    __tablename__ = "eval_roc_curves"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    eval_id: Mapped[int] = mapped_column(
        ForeignKey("eval_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    experiment_id: Mapped[int] = mapped_column(Integer, nullable=False)
    scope: Mapped[str] = mapped_column(String(10), default="pooled")
    fold: Mapped[int | None] = mapped_column(Integer)
    class_name: Mapped[str] = mapped_column(String(80), default="macro")
    fpr: Mapped[list] = mapped_column(JSONB, default=list)
    tpr: Mapped[list] = mapped_column(JSONB, default=list)
    thresholds: Mapped[list] = mapped_column(JSONB, default=list)
    auc: Mapped[float] = mapped_column(Float, default=0.0)

    __table_args__ = (
        Index("ix_eval_roc_eval_model_scope", "eval_id", "experiment_id", "scope"),
    )


class EvalPr(Base):
    """Curva Precision-Recall por clase, su Average Precision y la prevalencia base."""

    __tablename__ = "eval_pr_curves"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    eval_id: Mapped[int] = mapped_column(
        ForeignKey("eval_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    experiment_id: Mapped[int] = mapped_column(Integer, nullable=False)
    scope: Mapped[str] = mapped_column(String(10), default="pooled")
    fold: Mapped[int | None] = mapped_column(Integer)
    class_name: Mapped[str] = mapped_column(String(80), default="macro")
    recall: Mapped[list] = mapped_column(JSONB, default=list)
    precision: Mapped[list] = mapped_column(JSONB, default=list)
    ap: Mapped[float] = mapped_column(Float, default=0.0)
    baseline: Mapped[float] = mapped_column(Float, default=0.0)

    __table_args__ = (
        Index("ix_eval_pr_eval_model_scope", "eval_id", "experiment_id", "scope"),
    )


class EvalStat(Base):
    """Resultado de una prueba estadística (global, pareada, McNemar o post hoc)."""

    __tablename__ = "eval_stat_tests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    eval_id: Mapped[int] = mapped_column(
        ForeignKey("eval_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    #: normalidad | global | pairwise | mcnemar | posthoc
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    test_name: Mapped[str] = mapped_column(String(60), nullable=False)
    metric: Mapped[str] = mapped_column(String(40), default="")
    model_a: Mapped[int | None] = mapped_column(Integer)
    model_b: Mapped[int | None] = mapped_column(Integer)
    statistic: Mapped[float | None] = mapped_column(Float)
    statistic_name: Mapped[str] = mapped_column(String(40), default="")
    df: Mapped[float | None] = mapped_column(Float)
    p_value: Mapped[float | None] = mapped_column(Float)
    p_adjusted: Mapped[float | None] = mapped_column(Float)
    alpha: Mapped[float] = mapped_column(Float, default=0.05)
    decision: Mapped[str] = mapped_column(String(40), default="")
    effect_size: Mapped[float | None] = mapped_column(Float)
    effect_name: Mapped[str] = mapped_column(String(60), default="")
    details: Mapped[dict] = mapped_column(JSONB, default=dict)
    interpretation: Mapped[str] = mapped_column(Text, default="")


class EvalComparison(Base):
    """Comparación pareada entre dos modelos con métricas y McNemar."""

    __tablename__ = "eval_model_comparisons"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    eval_id: Mapped[int] = mapped_column(
        ForeignKey("eval_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    model_a: Mapped[int] = mapped_column(Integer, nullable=False)
    model_b: Mapped[int] = mapped_column(Integer, nullable=False)
    metric: Mapped[str] = mapped_column(String(40), default="f1_macro")
    mean_a: Mapped[float] = mapped_column(Float, default=0.0)
    mean_b: Mapped[float] = mapped_column(Float, default=0.0)
    delta: Mapped[float] = mapped_column(Float, default=0.0)
    ci_low: Mapped[float | None] = mapped_column(Float)
    ci_high: Mapped[float | None] = mapped_column(Float)
    p_value: Mapped[float | None] = mapped_column(Float)
    p_adjusted: Mapped[float | None] = mapped_column(Float)
    both_correct: Mapped[int] = mapped_column(Integer, default=0)
    a_only: Mapped[int] = mapped_column(Integer, default=0)
    b_only: Mapped[int] = mapped_column(Integer, default=0)
    both_wrong: Mapped[int] = mapped_column(Integer, default=0)
    mcnemar_p: Mapped[float | None] = mapped_column(Float)
    winner: Mapped[str] = mapped_column(String(60), default="")
    verdict: Mapped[str] = mapped_column(String(40), default="")
    notes: Mapped[str] = mapped_column(Text, default="")


class EvalCI(Base):
    """Intervalo de confianza bootstrap de una métrica."""

    __tablename__ = "eval_confidence_intervals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    eval_id: Mapped[int] = mapped_column(
        ForeignKey("eval_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    experiment_id: Mapped[int] = mapped_column(Integer, nullable=False)
    metric: Mapped[str] = mapped_column(String(40), nullable=False)
    #: pooled (sobre predicciones) | folds (variabilidad entre folds)
    scope: Mapped[str] = mapped_column(String(10), default="pooled")
    mean: Mapped[float] = mapped_column(Float, default=0.0)
    lower: Mapped[float] = mapped_column(Float, default=0.0)
    upper: Mapped[float] = mapped_column(Float, default=0.0)
    method: Mapped[str] = mapped_column(String(60), default="bootstrap percentil")
    n: Mapped[int] = mapped_column(Integer, default=0)
    notes: Mapped[str] = mapped_column(Text, default="")


class EvalXai(Base):
    """Explicación local generada durante la evaluación (Grad-CAM o IG)."""

    __tablename__ = "eval_xai"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    eval_id: Mapped[int] = mapped_column(
        ForeignKey("eval_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    experiment_id: Mapped[int] = mapped_column(Integer, nullable=False)
    image_uid: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    fold: Mapped[int] = mapped_column(Integer, default=1)
    method: Mapped[str] = mapped_column(String(30), default="grad_cam")
    predicted_label: Mapped[str] = mapped_column(String(80), default="")
    real_label: Mapped[str] = mapped_column(String(80), default="")
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    proba: Mapped[dict] = mapped_column(JSONB, default=dict)
    original_path: Mapped[str] = mapped_column(String(400), default="")
    heatmap_path: Mapped[str] = mapped_column(String(400), default="")
    overlay_path: Mapped[str] = mapped_column(String(400), default="")
    regions: Mapped[list] = mapped_column(JSONB, default=list)
    interpretation: Mapped[str] = mapped_column(Text, default="")
    warnings: Mapped[list] = mapped_column(JSONB, default=list)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("eval_id", "experiment_id", "image_uid", "method", name="uq_eval_xai"),
    )


class EvalSelectedModel(Base):
    """Modelo recomendado por la evaluación, con su ranking y puntuación."""

    __tablename__ = "eval_selected_models"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    eval_id: Mapped[int] = mapped_column(
        ForeignKey("eval_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    experiment_id: Mapped[int] = mapped_column(Integer, nullable=False)
    rank: Mapped[int] = mapped_column(Integer, default=1)
    score: Mapped[float] = mapped_column(Float, default=0.0)
    weights: Mapped[dict] = mapped_column(JSONB, default=dict)
    criteria: Mapped[dict] = mapped_column(JSONB, default=dict)
    recommended: Mapped[bool] = mapped_column(Boolean, default=False)
    justification: Mapped[str] = mapped_column(Text, default="")
    conditions: Mapped[str] = mapped_column(Text, default="")
    statistical_evidence: Mapped[str] = mapped_column(Text, default="")
    selected_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("eval_id", "experiment_id", name="uq_eval_selected_model"),
    )


class EvalReport(Base):
    """Reporte generado (PDF, Excel, CSV o JSON) con las secciones incluidas."""

    __tablename__ = "eval_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    eval_id: Mapped[int] = mapped_column(
        ForeignKey("eval_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    format: Mapped[str] = mapped_column(String(10), nullable=False)
    path: Mapped[str] = mapped_column(String(400), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    sections: Mapped[list] = mapped_column(JSONB, default=list)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )


# Claves foráneas a tablas del núcleo y de la Fase 2: se importan para que SQLAlchemy
# pueda resolverlas cuando este módulo se carga de forma aislada.
import app.models  # noqa: E402,F401
import app.models_images  # noqa: E402,F401
import app.models_ml  # noqa: E402,F401
