"""Modelo de datos de la Fase 4: explicabilidad e interpretabilidad (XAI).

Trece tablas que registran cada explicación de forma reproducible: configuración,
explicación, mapas Grad-CAM++, mapas de atención (con sus capas y cabezas), máscaras de
referencia, de atribución y de predicción, métricas de calidad, comparaciones entre
modelos, reportes e historial de cambios.

Las imágenes (mapas, máscaras, superposiciones) se guardan como archivos; en PostgreSQL
solo viven sus rutas y metadatos.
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


METHODS: tuple[str, ...] = ("grad_cam_plus_plus", "grad_cam", "attention_rollout", "attention_layer", "attention_head")

METHOD_FAMILIES: dict[str, str] = {
    "grad_cam_plus_plus": "atribución",
    "grad_cam": "atribución",
    "attention_rollout": "atención",
    "attention_layer": "atención",
    "attention_head": "atención",
}


class XaiConfig(Base, TimestampMixin):
    """Configuración versionada de una explicación."""

    __tablename__ = "xai_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), default="")
    experiment_id: Mapped[int] = mapped_column(
        ForeignKey("ml_experiments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    model_code: Mapped[str] = mapped_column(String(60), nullable=False)
    method: Mapped[str] = mapped_column(String(40), nullable=False)
    layer: Mapped[str] = mapped_column(String(120), default="")
    target_layer_kind: Mapped[str] = mapped_column(String(60), default="")
    params: Mapped[dict] = mapped_column(JSONB, default=dict)
    library_versions: Mapped[dict] = mapped_column(JSONB, default=dict)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    __table_args__ = (
        CheckConstraint(
            "method IN ('grad_cam_plus_plus','grad_cam','attention_rollout','attention_layer','attention_head')",
            name="ck_xai_config_method",
        ),
    )


class XaiExplanation(Base, TimestampMixin):
    """Una explicación concreta sobre una imagen de un experimento."""

    __tablename__ = "xai_explanations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    config_id: Mapped[int | None] = mapped_column(ForeignKey("xai_configs.id", ondelete="SET NULL"))
    eval_run_id: Mapped[int | None] = mapped_column(ForeignKey("eval_runs.id", ondelete="SET NULL"))
    experiment_id: Mapped[int] = mapped_column(
        ForeignKey("ml_experiments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    model_code: Mapped[str] = mapped_column(String(60), nullable=False)
    dataset_id: Mapped[int | None] = mapped_column(ForeignKey("image_datasets.id", ondelete="SET NULL"))
    image_id: Mapped[int | None] = mapped_column(ForeignKey("images.id", ondelete="SET NULL"))
    image_uid: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    outer_fold: Mapped[int] = mapped_column(Integer, default=1)
    method: Mapped[str] = mapped_column(String(40), nullable=False)
    #: atribución | atención
    method_family: Mapped[str] = mapped_column(String(20), default="atribución")
    target_class: Mapped[str] = mapped_column(String(80), nullable=False)
    predicted_class: Mapped[str] = mapped_column(String(80), default="")
    real_class: Mapped[str] = mapped_column(String(80), default="")
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    proba: Mapped[dict] = mapped_column(JSONB, default=dict)
    correct: Mapped[bool] = mapped_column(Boolean, default=False)
    layer: Mapped[str] = mapped_column(String(120), default="")
    checkpoint_path: Mapped[str] = mapped_column(String(400), default="")
    checkpoint_sha256: Mapped[str] = mapped_column(String(64), default="")
    original_path: Mapped[str] = mapped_column(String(400), default="")
    overlay_path: Mapped[str] = mapped_column(String(400), default="")
    interpretation: Mapped[str] = mapped_column(Text, default="")
    warnings: Mapped[list] = mapped_column(JSONB, default=list)
    reproducible: Mapped[dict] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="completado")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    gradcam_maps: Mapped[list["XaiGradcamMap"]] = relationship(
        back_populates="explanation", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint("status IN ('completado','error')", name="ck_xai_explanation_status"),
        Index("ix_xai_explanations_exp_image", "experiment_id", "image_uid"),
    )


class XaiGradcamMap(Base):
    """Mapa Grad-CAM++ normalizado de una explicación."""

    __tablename__ = "xai_gradcam_maps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    explanation_id: Mapped[int] = mapped_column(
        ForeignKey("xai_explanations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    algorithm: Mapped[str] = mapped_column(String(30), default="grad_cam_plus_plus")
    layer: Mapped[str] = mapped_column(String(120), default="")
    target_class: Mapped[str] = mapped_column(String(80), default="")
    heatmap_path: Mapped[str] = mapped_column(String(400), default="")
    overlay_path: Mapped[str] = mapped_column(String(400), default="")
    highlighted_path: Mapped[str] = mapped_column(String(400), default="")
    width: Mapped[int] = mapped_column(Integer, default=0)
    height: Mapped[int] = mapped_column(Integer, default=0)
    min_value: Mapped[float] = mapped_column(Float, default=0.0)
    max_value: Mapped[float] = mapped_column(Float, default=0.0)
    mean_value: Mapped[float] = mapped_column(Float, default=0.0)
    entropy: Mapped[float] = mapped_column(Float, default=0.0)
    params: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )

    explanation: Mapped[XaiExplanation] = relationship(back_populates="gradcam_maps")


class XaiAttentionMap(Base):
    """Mapa de atención espacial (ViT) o de canal (SE) de una explicación."""

    __tablename__ = "xai_attention_maps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    explanation_id: Mapped[int] = mapped_column(
        ForeignKey("xai_explanations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    #: vit_rollout | vit_layer | vit_head | se_channel
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    layer_index: Mapped[int | None] = mapped_column(Integer)
    head_index: Mapped[int | None] = mapped_column(Integer)
    path: Mapped[str] = mapped_column(String(400), default="")
    overlay_path: Mapped[str] = mapped_column(String(400), default="")
    width: Mapped[int] = mapped_column(Integer, default=0)
    height: Mapped[int] = mapped_column(Integer, default=0)
    stats: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )

    __table_args__ = (
        CheckConstraint(
            "kind IN ('vit_rollout','vit_layer','vit_head','se_channel')", name="ck_xai_attention_kind"
        ),
    )


class XaiAttentionLayer(Base):
    """Atención agregada de una capa concreta del transformer."""

    __tablename__ = "xai_attention_layers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    explanation_id: Mapped[int] = mapped_column(
        ForeignKey("xai_explanations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    layer_index: Mapped[int] = mapped_column(Integer, nullable=False)
    path: Mapped[str] = mapped_column(String(400), default="")
    mean_attention: Mapped[float] = mapped_column(Float, default=0.0)
    max_attention: Mapped[float] = mapped_column(Float, default=0.0)
    entropy: Mapped[float] = mapped_column(Float, default=0.0)
    stats: Mapped[dict] = mapped_column(JSONB, default=dict)


class XaiAttentionHead(Base):
    """Atención de una cabeza concreta."""

    __tablename__ = "xai_attention_heads"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    explanation_id: Mapped[int] = mapped_column(
        ForeignKey("xai_explanations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    layer_index: Mapped[int] = mapped_column(Integer, nullable=False)
    head_index: Mapped[int] = mapped_column(Integer, nullable=False)
    path: Mapped[str] = mapped_column(String(400), default="")
    mean_attention: Mapped[float] = mapped_column(Float, default=0.0)
    max_attention: Mapped[float] = mapped_column(Float, default=0.0)
    entropy: Mapped[float] = mapped_column(Float, default=0.0)
    stats: Mapped[dict] = mapped_column(JSONB, default=dict)


class XaiReferenceMask(Base, TimestampMixin):
    """Máscara de referencia (anotación humana o fuente confiable)."""

    __tablename__ = "xai_reference_masks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    image_id: Mapped[int | None] = mapped_column(ForeignKey("images.id", ondelete="CASCADE"))
    image_uid: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), default="")
    #: importada | ejemplo_sintetico
    source: Mapped[str] = mapped_column(String(30), default="importada")
    path: Mapped[str] = mapped_column(String(400), nullable=False)
    file_format: Mapped[str] = mapped_column(String(20), default="PNG")
    width: Mapped[int] = mapped_column(Integer, default=0)
    height: Mapped[int] = mapped_column(Integer, default=0)
    classes: Mapped[list] = mapped_column(JSONB, default=list)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    __table_args__ = (
        CheckConstraint(
            "source IN ('importada','ejemplo_sintetico')", name="ck_xai_reference_source"
        ),
    )


class XaiAttributionMask(Base):
    """Máscara derivada de un mapa de atribución (no es una segmentación real)."""

    __tablename__ = "xai_attribution_masks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    explanation_id: Mapped[int] = mapped_column(
        ForeignKey("xai_explanations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    #: fixed | percentile | quantile
    threshold_method: Mapped[str] = mapped_column(String(20), default="percentile")
    threshold: Mapped[float] = mapped_column(Float, default=0.0)
    smoothing_sigma: Mapped[float] = mapped_column(Float, default=0.0)
    min_area: Mapped[int] = mapped_column(Integer, default=0)
    morphology: Mapped[str] = mapped_column(String(40), default="")
    path: Mapped[str] = mapped_column(String(400), default="")
    overlay_path: Mapped[str] = mapped_column(String(400), default="")
    area_ratio: Mapped[float] = mapped_column(Float, default=0.0)
    components: Mapped[int] = mapped_column(Integer, default=0)
    params: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )


class XaiPredictionMask(Base):
    """Máscara de un modelo de segmentación (no disponible si no existe)."""

    __tablename__ = "xai_prediction_masks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    explanation_id: Mapped[int] = mapped_column(
        ForeignKey("xai_explanations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    model_code: Mapped[str] = mapped_column(String(60), default="")
    path: Mapped[str] = mapped_column(String(400), default="")
    available: Mapped[bool] = mapped_column(Boolean, default=False)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )


class XaiQualityMetric(Base):
    """Métricas de calidad y consistencia de una explicación."""

    __tablename__ = "xai_quality_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    explanation_id: Mapped[int] = mapped_column(
        ForeignKey("xai_explanations.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    faithfulness: Mapped[float | None] = mapped_column(Float)
    deletion_auc: Mapped[float | None] = mapped_column(Float)
    insertion_auc: Mapped[float | None] = mapped_column(Float)
    deletion_curve: Mapped[list] = mapped_column(JSONB, default=list)
    insertion_curve: Mapped[list] = mapped_column(JSONB, default=list)
    stability: Mapped[float | None] = mapped_column(Float)
    stability_std: Mapped[float | None] = mapped_column(Float)
    sparsity: Mapped[float | None] = mapped_column(Float)
    localization_iou: Mapped[float | None] = mapped_column(Float)
    localization_dice: Mapped[float | None] = mapped_column(Float)
    localization_precision: Mapped[float | None] = mapped_column(Float)
    localization_recall: Mapped[float | None] = mapped_column(Float)
    localization_status: Mapped[str] = mapped_column(String(40), default="sin_referencia")
    notes: Mapped[str] = mapped_column(Text, default="")
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )


class XaiComparison(Base, TimestampMixin):
    """Comparación de explicaciones de dos modelos sobre la misma imagen y clase."""

    __tablename__ = "xai_comparisons"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    image_uid: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    target_class: Mapped[str] = mapped_column(String(80), default="")
    explanation_a: Mapped[int | None] = mapped_column(ForeignKey("xai_explanations.id", ondelete="SET NULL"))
    explanation_b: Mapped[int | None] = mapped_column(ForeignKey("xai_explanations.id", ondelete="SET NULL"))
    experiment_a: Mapped[int | None] = mapped_column(Integer)
    experiment_b: Mapped[int | None] = mapped_column(Integer)
    pearson: Mapped[float | None] = mapped_column(Float)
    ssim: Mapped[float | None] = mapped_column(Float)
    iou: Mapped[float | None] = mapped_column(Float)
    cosine: Mapped[float | None] = mapped_column(Float)
    common_ratio: Mapped[float | None] = mapped_column(Float)
    divergent_ratio: Mapped[float | None] = mapped_column(Float)
    comparison_path: Mapped[str] = mapped_column(String(400), default="")
    interpretation: Mapped[str] = mapped_column(Text, default="")
    warnings: Mapped[list] = mapped_column(JSONB, default=list)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class XaiReport(Base):
    """Reporte generado por el módulo XAI."""

    __tablename__ = "xai_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    #: explanation | model | category | consolidated
    scope: Mapped[str] = mapped_column(String(20), nullable=False)
    target_id: Mapped[int | None] = mapped_column(Integer)
    target_label: Mapped[str] = mapped_column(String(160), default="")
    format: Mapped[str] = mapped_column(String(10), nullable=False)
    path: Mapped[str] = mapped_column(String(400), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    sections: Mapped[list] = mapped_column(JSONB, default=list)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )


class XaiHistory(Base):
    """Historial de acciones sobre una explicación (no sobrescribe nada)."""

    __tablename__ = "xai_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    explanation_id: Mapped[int | None] = mapped_column(
        ForeignKey("xai_explanations.id", ondelete="CASCADE"), index=True
    )
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    detail: Mapped[str] = mapped_column(Text, default="")
    params: Mapped[dict] = mapped_column(JSONB, default=dict)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )


# Claves foráneas a tablas del núcleo y de fases anteriores.
import app.models  # noqa: E402,F401
import app.models_eval  # noqa: E402,F401
import app.models_images  # noqa: E402,F401
import app.models_ml  # noqa: E402,F401
