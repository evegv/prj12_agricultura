"""Modelo de datos de la Fase 6: inferencia, predicción individual y severidad.

Diecisiete tablas que conservan la trazabilidad completa de una inferencia: modelo y versión
aprobados, la inferencia, la predicción y sus probabilidades, la escala y los criterios de
severidad con su puntuación, la incertidumbre, el resultado OOD, la explicación y sus mapas,
las pruebas de robustez, la validación del especialista, la recomendación y el historial.

Regla de oro: una inferencia **no se sobrescribe**. Corregir un caso crea una nueva inferencia
vinculada a la anterior.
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

SEVERITY_LEVELS: tuple[tuple[int, str, str], ...] = (
    (0, "Sin riesgo identificado", "No se identifican evidencias suficientes de la condición evaluada."),
    (1, "Bajo", "Evidencia limitada o de baja relevancia."),
    (2, "Moderado", "Evidencia que requiere seguimiento."),
    (3, "Alto", "Evidencia relevante que requiere verificación prioritaria."),
    (4, "Crítico", "Evidencia que requiere evaluación y atención inmediata."),
)

VALIDATION_STATES: tuple[str, ...] = (
    "pendiente",
    "confirmado",
    "no_confirmado",
    "requiere_informacion",
)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class InferenceModel(Base, TimestampMixin):
    """Modelo habilitado para inferencia (un experimento aprobado de la Fase 3)."""

    __tablename__ = "inf_models"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    architecture: Mapped[str] = mapped_column(String(60), nullable=False)
    experiment_id: Mapped[int] = mapped_column(
        ForeignKey("ml_experiments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dataset_id: Mapped[int | None] = mapped_column(ForeignKey("image_datasets.id", ondelete="SET NULL"))
    #: aprobado | experimental | retirado
    status: Mapped[str] = mapped_column(String(20), default="aprobado")
    classes: Mapped[list] = mapped_column(JSONB, default=list)
    metrics: Mapped[dict] = mapped_column(JSONB, default=dict)
    calibration: Mapped[dict] = mapped_column(JSONB, default=dict)
    preprocessing: Mapped[dict] = mapped_column(JSONB, default=dict)
    checkpoint_dir: Mapped[str] = mapped_column(String(400), default="")
    trained_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    notes: Mapped[str] = mapped_column(Text, default="")

    versions: Mapped[list["InferenceModelVersion"]] = relationship(
        back_populates="model", cascade="all, delete-orphan", order_by="InferenceModelVersion.version"
    )

    __table_args__ = (
        CheckConstraint("status IN ('aprobado','experimental','retirado')", name="ck_inf_model_status"),
    )


class InferenceModelVersion(Base, TimestampMixin):
    """Versión concreta de un modelo: checkpoint, configuración y métricas congeladas."""

    __tablename__ = "inf_model_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_id: Mapped[int] = mapped_column(
        ForeignKey("inf_models.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, default=1)
    checkpoint_path: Mapped[str] = mapped_column(String(400), nullable=False)
    checkpoint_sha256: Mapped[str] = mapped_column(String(64), default="")
    image_size: Mapped[int] = mapped_column(Integer, default=96)
    mean: Mapped[list] = mapped_column(JSONB, default=list)
    std: Mapped[list] = mapped_column(JSONB, default=list)
    metrics: Mapped[dict] = mapped_column(JSONB, default=dict)
    calibration: Mapped[dict] = mapped_column(JSONB, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    frozen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    notes: Mapped[str] = mapped_column(Text, default="")

    model: Mapped[InferenceModel] = relationship(back_populates="versions")

    __table_args__ = (
        UniqueConstraint("model_id", "version", name="uq_inf_model_version"),
        Index("ix_inf_model_versions_active", "model_id", "is_active"),
    )


class Inference(Base, TimestampMixin):
    """Una inferencia sobre una imagen o un caso agroproductivo."""

    __tablename__ = "inf_inferences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    model_id: Mapped[int] = mapped_column(
        ForeignKey("inf_models.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_id: Mapped[int | None] = mapped_column(ForeignKey("inf_model_versions.id", ondelete="SET NULL"))
    image_id: Mapped[int | None] = mapped_column(ForeignKey("images.id", ondelete="SET NULL"))
    image_uid: Mapped[str] = mapped_column(String(60), default="")
    source: Mapped[str] = mapped_column(String(30), default="dataset")
    original_path: Mapped[str] = mapped_column(String(400), default="")
    file_sha256: Mapped[str] = mapped_column(String(64), default="")
    plot_id: Mapped[int | None] = mapped_column(Integer)
    producer_id: Mapped[int | None] = mapped_column(Integer)
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    altitude: Mapped[float | None] = mapped_column(Float)
    capture_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sensor: Mapped[str] = mapped_column(String(120), default="")
    spatial_resolution: Mapped[str] = mapped_column(String(80), default="")
    crs: Mapped[str] = mapped_column(String(40), default="")
    area_ha: Mapped[float | None] = mapped_column(Float)
    near_sensitive: Mapped[bool | None] = mapped_column(Boolean)
    sensitive_distance_km: Mapped[float | None] = mapped_column(Float)
    extra_metadata: Mapped[dict] = mapped_column(JSONB, default=dict)
    preprocess: Mapped[dict] = mapped_column(JSONB, default=dict)
    elapsed_ms: Mapped[int] = mapped_column(Integer, default=0)
    #: completado | error
    status: Mapped[str] = mapped_column(String(20), default="completado")
    error_message: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("inf_inferences.id", ondelete="SET NULL"))

    prediction: Mapped["InferencePrediction"] = relationship(
        back_populates="inference", cascade="all, delete-orphan", uselist=False
    )

    __table_args__ = (
        CheckConstraint("status IN ('completado','error')", name="ck_inf_inference_status"),
        Index("ix_inf_inferences_created", "created_at"),
    )


class InferencePrediction(Base):
    """Resultado de clasificación: clase, probabilidad y confianza calibrada."""

    __tablename__ = "inf_predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    inference_id: Mapped[int] = mapped_column(
        ForeignKey("inf_inferences.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    predicted_class: Mapped[str] = mapped_column(String(80), nullable=False)
    predicted_index: Mapped[int] = mapped_column(Integer, default=0)
    probability: Mapped[float] = mapped_column(Float, default=0.0)
    calibrated_probability: Mapped[float | None] = mapped_column(Float)
    temperature: Mapped[float | None] = mapped_column(Float)
    margin: Mapped[float] = mapped_column(Float, default=0.0)
    confidence_label: Mapped[str] = mapped_column(String(30), default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )

    inference: Mapped[Inference] = relationship(back_populates="prediction")


class InferenceProbability(Base):
    """Probabilidad por clase (cruda y calibrada)."""

    __tablename__ = "inf_probabilities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    inference_id: Mapped[int] = mapped_column(
        ForeignKey("inf_inferences.id", ondelete="CASCADE"), nullable=False, index=True
    )
    class_name: Mapped[str] = mapped_column(String(80), nullable=False)
    probability: Mapped[float] = mapped_column(Float, default=0.0)
    calibrated: Mapped[float | None] = mapped_column(Float)

    __table_args__ = (
        UniqueConstraint("inference_id", "class_name", name="uq_inf_probability"),
    )


class SeverityLevel(Base, TimestampMixin):
    """Nivel de la escala de severidad (configurable)."""

    __tablename__ = "inf_severity_levels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    level: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    label: Mapped[str] = mapped_column(String(60), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    min_score: Mapped[float] = mapped_column(Float, default=0.0)
    max_score: Mapped[float] = mapped_column(Float, default=1.0)
    action: Mapped[str] = mapped_column(String(200), default="")
    priority: Mapped[str] = mapped_column(String(40), default="")

    __table_args__ = (
        CheckConstraint("level BETWEEN 0 AND 4", name="ck_inf_level_range"),
    )


class SeverityCriterion(Base, TimestampMixin):
    """Criterio del motor de severidad con su regla, peso y umbrales."""

    __tablename__ = "inf_severity_criteria"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(200), default="")
    variable: Mapped[str] = mapped_column(String(80), default="")
    unit: Mapped[str] = mapped_column(String(60), default="")
    rule: Mapped[str] = mapped_column(Text, default="")
    weight: Mapped[float] = mapped_column(Float, default=0.0)
    thresholds: Mapped[dict] = mapped_column(JSONB, default=dict)
    justification: Mapped[str] = mapped_column(Text, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    #: minima | baja | media | alta
    evidence_quality: Mapped[str] = mapped_column(String(20), default="media")

    __table_args__ = (
        CheckConstraint("weight >= 0 AND weight <= 1", name="ck_inf_criterion_weight"),
    )


class SeverityScore(Base):
    """Puntuación de severidad de una inferencia con el detalle por criterio."""

    __tablename__ = "inf_severity_scores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    inference_id: Mapped[int] = mapped_column(
        ForeignKey("inf_inferences.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    score: Mapped[float | None] = mapped_column(Float)
    level: Mapped[int | None] = mapped_column(Integer)
    label: Mapped[str] = mapped_column(String(60), default="")
    status: Mapped[str] = mapped_column(String(40), default="determinada")
    criteria: Mapped[list] = mapped_column(JSONB, default=list)
    alerts: Mapped[list] = mapped_column(JSONB, default=list)
    missing: Mapped[list] = mapped_column(JSONB, default=list)
    justification: Mapped[str] = mapped_column(Text, default="")
    rules_applied: Mapped[list] = mapped_column(JSONB, default=list)
    config_snapshot: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )

    __table_args__ = (
        CheckConstraint("status IN ('determinada','no_determinada')", name="ck_inf_severity_status"),
    )


class InferenceUncertainty(Base):
    """Indicadores de incertidumbre de la predicción."""

    __tablename__ = "inf_uncertainty"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    inference_id: Mapped[int] = mapped_column(
        ForeignKey("inf_inferences.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    entropy: Mapped[float] = mapped_column(Float, default=0.0)
    normalized_entropy: Mapped[float] = mapped_column(Float, default=0.0)
    margin: Mapped[float] = mapped_column(Float, default=0.0)
    mc_samples: Mapped[int] = mapped_column(Integer, default=0)
    mc_std: Mapped[float | None] = mapped_column(Float)
    mc_mean_probability: Mapped[float | None] = mapped_column(Float)
    conformal_set: Mapped[list] = mapped_column(JSONB, default=list)
    conformal_alpha: Mapped[float] = mapped_column(Float, default=0.1)
    high_uncertainty: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str] = mapped_column(Text, default="")


class InferenceOod(Base):
    """Resultado de la detección de datos fuera de distribución."""

    __tablename__ = "inf_ood_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    inference_id: Mapped[int] = mapped_column(
        ForeignKey("inf_inferences.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    distance: Mapped[float] = mapped_column(Float, default=0.0)
    threshold: Mapped[float] = mapped_column(Float, default=0.0)
    is_ood: Mapped[bool] = mapped_column(Boolean, default=False)
    nearest_class: Mapped[str] = mapped_column(String(80), default="")
    method: Mapped[str] = mapped_column(String(60), default="mahalanobis diagonal")
    reference_size: Mapped[int] = mapped_column(Integer, default=0)
    notes: Mapped[str] = mapped_column(Text, default="")


class InferenceExplanation(Base):
    """Explicación de la inferencia: texto estructurado y referencia a sus mapas."""

    __tablename__ = "inf_explanations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    inference_id: Mapped[int] = mapped_column(
        ForeignKey("inf_inferences.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    method: Mapped[str] = mapped_column(String(50), default="grad_cam_plus_plus")
    layer: Mapped[str] = mapped_column(String(120), default="")
    what: Mapped[str] = mapped_column(Text, default="")
    confidence_text: Mapped[str] = mapped_column(Text, default="")
    regions: Mapped[list] = mapped_column(JSONB, default=list)
    regions_text: Mapped[str] = mapped_column(Text, default="")
    evidence_text: Mapped[str] = mapped_column(Text, default="")
    limitations_text: Mapped[str] = mapped_column(Text, default="")
    recommendation_text: Mapped[str] = mapped_column(Text, default="")
    severity_explanation: Mapped[str] = mapped_column(Text, default="")
    model_vs_severity: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )


class InferenceActivationMap(Base):
    """Mapa de activación (Grad-CAM++) generado para la inferencia."""

    __tablename__ = "inf_activation_maps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    inference_id: Mapped[int] = mapped_column(
        ForeignKey("inf_inferences.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(30), default="grad_cam_plus_plus")
    layer: Mapped[str] = mapped_column(String(120), default="")
    heatmap_path: Mapped[str] = mapped_column(String(400), default="")
    overlay_path: Mapped[str] = mapped_column(String(400), default="")
    attention_path: Mapped[str] = mapped_column(String(400), default="")
    attention_kind: Mapped[str] = mapped_column(String(30), default="")
    entropy: Mapped[float] = mapped_column(Float, default=0.0)
    stats: Mapped[dict] = mapped_column(JSONB, default=dict)


class InferenceMask(Base):
    """Máscara de atribución o de referencia asociada a la inferencia."""

    __tablename__ = "inf_masks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    inference_id: Mapped[int] = mapped_column(
        ForeignKey("inf_inferences.id", ondelete="CASCADE"), nullable=False, index=True
    )
    #: atribucion | referencia | prediccion
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    path: Mapped[str] = mapped_column(String(400), default="")
    overlay_path: Mapped[str] = mapped_column(String(400), default="")
    area_ratio: Mapped[float] = mapped_column(Float, default=0.0)
    iou: Mapped[float | None] = mapped_column(Float)
    dice: Mapped[float | None] = mapped_column(Float)
    notes: Mapped[str] = mapped_column(Text, default="")

    __table_args__ = (
        CheckConstraint("kind IN ('atribucion','referencia','prediccion')", name="ck_inf_mask_kind"),
    )


class InferenceRobustness(Base):
    """Prueba de robustez: perturbación aplicada y su efecto."""

    __tablename__ = "inf_robustness_tests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    inference_id: Mapped[int] = mapped_column(
        ForeignKey("inf_inferences.id", ondelete="CASCADE"), nullable=False, index=True
    )
    perturbation: Mapped[str] = mapped_column(String(40), nullable=False)
    magnitude: Mapped[float] = mapped_column(Float, default=0.0)
    predicted_class: Mapped[str] = mapped_column(String(80), default="")
    probability: Mapped[float] = mapped_column(Float, default=0.0)
    probability_delta: Mapped[float] = mapped_column(Float, default=0.0)
    class_changed: Mapped[bool] = mapped_column(Boolean, default=False)
    severity_level: Mapped[int | None] = mapped_column(Integer)
    notes: Mapped[str] = mapped_column(Text, default="")

    __table_args__ = (
        UniqueConstraint("inference_id", "perturbation", name="uq_inf_robustness"),
    )


class InferenceValidation(Base, TimestampMixin):
    """Validación del especialista sobre la inferencia."""

    __tablename__ = "inf_validations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    inference_id: Mapped[int] = mapped_column(
        ForeignKey("inf_inferences.id", ondelete="CASCADE"), nullable=False, index=True
    )
    state: Mapped[str] = mapped_column(String(30), default="pendiente")
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    observations: Mapped[str] = mapped_column(Text, default="")
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint(
            "state IN ('pendiente','confirmado','no_confirmado','requiere_informacion')",
            name="ck_inf_validation_state",
        ),
    )


class InferenceRecommendation(Base):
    """Recomendación derivada de la severidad y de la evidencia disponible."""

    __tablename__ = "inf_recommendations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    inference_id: Mapped[int] = mapped_column(
        ForeignKey("inf_inferences.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    action: Mapped[str] = mapped_column(Text, default="")
    priority: Mapped[str] = mapped_column(String(40), default="")
    pending: Mapped[list] = mapped_column(JSONB, default=list)
    next_step: Mapped[str] = mapped_column(String(200), default="")
    disclaimer: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )


class InferenceHistory(Base):
    """Historial de acciones sobre una inferencia."""

    __tablename__ = "inf_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    inference_id: Mapped[int | None] = mapped_column(
        ForeignKey("inf_inferences.id", ondelete="CASCADE"), index=True
    )
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    detail: Mapped[str] = mapped_column(Text, default="")
    params: Mapped[dict] = mapped_column(JSONB, default=dict)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )


# Claves foráneas a tablas de las fases anteriores.
import app.models  # noqa: E402,F401
import app.models_eval  # noqa: E402,F401
import app.models_images  # noqa: E402,F401
import app.models_ml  # noqa: E402,F401
