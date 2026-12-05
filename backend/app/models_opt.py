"""Modelo de datos de la Fase 7: interfaz de Optuna.

Siete tablas propias (`opt_*`) que registran el estudio, su espacio de búsqueda, las
ejecuciones, las anotaciones por trial, los eventos, las exportaciones y el catálogo de
funciones objetivo autorizadas.

Los estudios y trials de Optuna viven en el **esquema `optuna`** mediante `RDBStorage`, de modo
que los datos experimentales quedan separados de las tablas operativas de trazabilidad.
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

SAMPLERS: tuple[str, ...] = ("tpe", "random", "cmaes", "grid")
PRUNERS: tuple[str, ...] = ("none", "median", "successive_halving", "hyperband")
STUDY_STATUS: tuple[str, ...] = ("borrador", "en_cola", "ejecutando", "pausado", "detenido", "completado", "error")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class OptObjective(Base, TimestampMixin):
    """Función objetivo autorizada en el backend (no se ejecuta código del usuario)."""

    __tablename__ = "opt_objectives"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    kind: Mapped[str] = mapped_column(String(30), default="transfer_learning")
    metric: Mapped[str] = mapped_column(String(40), default="f1_macro")
    requires_gpu: Mapped[bool] = mapped_column(Boolean, default=False)
    supports_pruning: Mapped[bool] = mapped_column(Boolean, default=True)
    default_params: Mapped[dict] = mapped_column(JSONB, default=dict)
    notes: Mapped[str] = mapped_column(Text, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    __table_args__ = (
        CheckConstraint("kind IN ('transfer_learning','sklearn_proxy')", name="ck_opt_objective_kind"),
    )


class OptStudy(Base, TimestampMixin):
    """Estudio de optimización con su configuración completa."""

    __tablename__ = "opt_studies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    objective_id: Mapped[int | None] = mapped_column(ForeignKey("opt_objectives.id", ondelete="SET NULL"))
    objective_code: Mapped[str] = mapped_column(String(50), default="")
    model_code: Mapped[str] = mapped_column(String(60), default="")
    dataset_id: Mapped[int | None] = mapped_column(ForeignKey("image_datasets.id", ondelete="SET NULL"))
    experiment_id: Mapped[int | None] = mapped_column(ForeignKey("ml_experiments.id", ondelete="SET NULL"))
    metric: Mapped[str] = mapped_column(String(40), default="f1_macro")
    direction: Mapped[str] = mapped_column(String(10), default="maximize")
    secondary_metrics: Mapped[list] = mapped_column(JSONB, default=list)
    max_trials: Mapped[int] = mapped_column(Integer, default=20)
    timeout_s: Mapped[int | None] = mapped_column(Integer)
    seed: Mapped[int] = mapped_column(Integer, default=42)
    sampler: Mapped[str] = mapped_column(String(20), default="tpe")
    sampler_params: Mapped[dict] = mapped_column(JSONB, default=dict)
    pruner: Mapped[str] = mapped_column(String(24), default="median")
    pruner_params: Mapped[dict] = mapped_column(JSONB, default=dict)
    validation: Mapped[dict] = mapped_column(JSONB, default=dict)
    search_space: Mapped[list] = mapped_column(JSONB, default=list)
    optuna_name: Mapped[str] = mapped_column(String(120), default="")
    status: Mapped[str] = mapped_column(String(20), default="borrador")
    progress: Mapped[float] = mapped_column(Float, default=0.0)
    trials_planned: Mapped[int] = mapped_column(Integer, default=0)
    trials_done: Mapped[int] = mapped_column(Integer, default=0)
    trials_running: Mapped[int] = mapped_column(Integer, default=0)
    trials_failed: Mapped[int] = mapped_column(Integer, default=0)
    trials_pruned: Mapped[int] = mapped_column(Integer, default=0)
    best_trial: Mapped[int | None] = mapped_column(Integer)
    best_value: Mapped[float | None] = mapped_column(Float)
    elapsed_s: Mapped[float] = mapped_column(Float, default=0.0)
    stop_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_message: Mapped[str] = mapped_column(Text, default="")
    environment: Mapped[dict] = mapped_column(JSONB, default=dict)
    notes: Mapped[str] = mapped_column(Text, default="")

    parameters: Mapped[list["OptSearchParam"]] = relationship(
        back_populates="study", cascade="all, delete-orphan", order_by="OptSearchParam.position"
    )

    __table_args__ = (
        CheckConstraint("direction IN ('maximize','minimize')", name="ck_opt_study_direction"),
        CheckConstraint(
            "status IN ('borrador','en_cola','ejecutando','pausado','detenido','completado','error')",
            name="ck_opt_study_status",
        ),
        CheckConstraint("sampler IN ('tpe','random','cmaes','grid')", name="ck_opt_study_sampler"),
        Index("ix_opt_studies_status", "status"),
    )


class OptSearchParam(Base, TimestampMixin):
    """Hiperparámetro del espacio de búsqueda, con su tipo y restricciones."""

    __tablename__ = "opt_search_params"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    study_id: Mapped[int] = mapped_column(
        ForeignKey("opt_studies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    #: float | int | categorical | log_float | log_int
    param_type: Mapped[str] = mapped_column(String(20), nullable=False)
    low: Mapped[float | None] = mapped_column(Float)
    high: Mapped[float | None] = mapped_column(Float)
    step: Mapped[float | None] = mapped_column(Float)
    choices: Mapped[list] = mapped_column(JSONB, default=list)
    condition_param: Mapped[str | None] = mapped_column(String(60))
    condition_value: Mapped[str | None] = mapped_column(String(80))
    log_base: Mapped[float | None] = mapped_column(Float)
    position: Mapped[int] = mapped_column(Integer, default=1)
    description: Mapped[str] = mapped_column(Text, default="")

    study: Mapped[OptStudy] = relationship(back_populates="parameters")

    __table_args__ = (
        UniqueConstraint("study_id", "name", name="uq_opt_param_name"),
        CheckConstraint(
            "param_type IN ('float','int','categorical','log_float','log_int')", name="ck_opt_param_type"
        ),
    )


class OptRun(Base):
    """Ejecución concreta de un estudio (permite reanudar sin sobrescribir)."""

    __tablename__ = "opt_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    study_id: Mapped[int] = mapped_column(
        ForeignKey("opt_studies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    run_number: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(20), default="ejecutando")
    trials_target: Mapped[int] = mapped_column(Integer, default=0)
    trials_done: Mapped[int] = mapped_column(Integer, default=0)
    pid: Mapped[int | None] = mapped_column(Integer)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    message: Mapped[str] = mapped_column(Text, default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class OptTrialNote(Base):
    """Anotación del usuario sobre un trial."""

    __tablename__ = "opt_trial_notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    study_id: Mapped[int] = mapped_column(
        ForeignKey("opt_studies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    trial_number: Mapped[int] = mapped_column(Integer, nullable=False)
    note: Mapped[str] = mapped_column(Text, default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("study_id", "trial_number", name="uq_opt_trial_note"),
    )


class OptLog(Base):
    """Registro de eventos del estudio."""

    __tablename__ = "opt_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    study_id: Mapped[int | None] = mapped_column(
        ForeignKey("opt_studies.id", ondelete="CASCADE"), index=True
    )
    level: Mapped[str] = mapped_column(String(10), default="INFO")
    message: Mapped[str] = mapped_column(Text, default="")
    context: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )

    __table_args__ = (
        Index("ix_opt_logs_study_created", "study_id", "created_at"),
    )


class OptExport(Base):
    """Archivo exportado desde el módulo."""

    __tablename__ = "opt_exports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    study_id: Mapped[int] = mapped_column(
        ForeignKey("opt_studies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    format: Mapped[str] = mapped_column(String(10), nullable=False)
    path: Mapped[str] = mapped_column(String(400), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    sha256: Mapped[str] = mapped_column(String(64), default="")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )

    __table_args__ = (
        CheckConstraint("format IN ('csv','xlsx','json','png','svg','pdf')", name="ck_opt_export_format"),
    )


# Claves foráneas a tablas de fases anteriores.
import app.models  # noqa: E402,F401
import app.models_images  # noqa: E402,F401
import app.models_ml  # noqa: E402,F401
