"""Modelo de datos de SYMOS (PostgreSQL).

Diseño relacional normalizado con integridad referencial explícita:
roles/permisos -> usuarios -> productores -> unidades productivas -> lotes
-> eventos de cadena, documentos, evaluaciones de riesgo, alertas, auditoría.
"""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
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


# ---------------------------------------------------------------------------
# Seguridad: roles, permisos y usuarios
# ---------------------------------------------------------------------------
class Permission(Base):
    __tablename__ = "permissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    module: Mapped[str] = mapped_column(String(60), nullable=False)
    description: Mapped[str] = mapped_column(String(200), nullable=False)

    roles: Mapped[list["Role"]] = relationship(
        secondary="role_permissions", back_populates="permissions"
    )


class RolePermission(Base):
    __tablename__ = "role_permissions"

    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)
    permission_id: Mapped[int] = mapped_column(
        ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True
    )


class Role(Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str] = mapped_column(String(250), default="")
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    permissions: Mapped[list[Permission]] = relationship(
        secondary="role_permissions", back_populates="roles", lazy="selectin"
    )
    users: Mapped[list["User"]] = relationship(back_populates="role")


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(160), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    role: Mapped[Role] = relationship(back_populates="users", lazy="joined")


# ---------------------------------------------------------------------------
# Productores, unidades productivas y lotes
# ---------------------------------------------------------------------------
class Producer(Base, TimestampMixin):
    __tablename__ = "producers"
    __table_args__ = (
        UniqueConstraint("doc_number", name="uq_producer_doc"),
        CheckConstraint("total_area_ha >= 0", name="ck_producer_area"),
        Index("ix_producers_location", "department", "province", "district"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(24), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    doc_type: Mapped[str] = mapped_column(String(20), default="DNI", nullable=False)
    doc_number: Mapped[str] = mapped_column(String(24), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(30))
    email: Mapped[str | None] = mapped_column(String(160))
    organization: Mapped[str | None] = mapped_column(String(160))
    activity: Mapped[str] = mapped_column(String(80), default="agricultura", nullable=False)
    address: Mapped[str | None] = mapped_column(String(200))
    department: Mapped[str] = mapped_column(String(80), nullable=False)
    province: Mapped[str] = mapped_column(String(80), nullable=False)
    district: Mapped[str] = mapped_column(String(80), nullable=False)
    latitude: Mapped[float | None] = mapped_column(Numeric(10, 6))
    longitude: Mapped[float | None] = mapped_column(Numeric(10, 6))
    total_area_ha: Mapped[float] = mapped_column(Numeric(12, 2), default=0)
    status: Mapped[str] = mapped_column(String(20), default="activo", nullable=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    farm_units: Mapped[list["FarmUnit"]] = relationship(
        back_populates="producer", cascade="all, delete-orphan"
    )


class FarmUnit(Base, TimestampMixin):
    __tablename__ = "farm_units"
    __table_args__ = (UniqueConstraint("producer_id", "code", name="uq_farmunit_producer_code"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    producer_id: Mapped[int] = mapped_column(
        ForeignKey("producers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(24), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    department: Mapped[str] = mapped_column(String(80), nullable=False)
    province: Mapped[str] = mapped_column(String(80), nullable=False)
    district: Mapped[str] = mapped_column(String(80), nullable=False)
    latitude: Mapped[float] = mapped_column(Numeric(10, 6), nullable=False)
    longitude: Mapped[float] = mapped_column(Numeric(10, 6), nullable=False)
    total_area_ha: Mapped[float] = mapped_column(Numeric(12, 2), default=0)
    tenure_type: Mapped[str] = mapped_column(String(40), default="propiedad")
    altitude_m: Mapped[float | None] = mapped_column(Numeric(8, 1))
    status: Mapped[str] = mapped_column(String(20), default="activo", nullable=False)

    producer: Mapped[Producer] = relationship(back_populates="farm_units")
    plots: Mapped[list["Plot"]] = relationship(back_populates="farm_unit", cascade="all, delete-orphan")


class Plot(Base, TimestampMixin):
    __tablename__ = "plots"
    __table_args__ = (
        UniqueConstraint("code", name="uq_plot_code"),
        CheckConstraint("area_ha > 0", name="ck_plot_area_positive"),
        Index("ix_plots_geo", "latitude", "longitude"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    farm_unit_id: Mapped[int] = mapped_column(
        ForeignKey("farm_units.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    crop: Mapped[str] = mapped_column(String(80), nullable=False)
    variety: Mapped[str | None] = mapped_column(String(80))
    area_ha: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    establishment_date: Mapped[date | None] = mapped_column(Date)
    latitude: Mapped[float] = mapped_column(Numeric(10, 6), nullable=False)
    longitude: Mapped[float] = mapped_column(Numeric(10, 6), nullable=False)
    geometry_wkt: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="activo", nullable=False)
    verification_status: Mapped[str] = mapped_column(String(20), default="pendiente", nullable=False)
    traceability_status: Mapped[str] = mapped_column(String(20), default="incompleta", nullable=False)
    qr_token: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    harvest_year: Mapped[int | None] = mapped_column(Integer)

    farm_unit: Mapped[FarmUnit] = relationship(back_populates="plots")
    events: Mapped[list["ChainEvent"]] = relationship(
        back_populates="plot", cascade="all, delete-orphan", order_by="ChainEvent.event_date"
    )
    # Al eliminar un lote, sus derivados se eliminan en la base (ON DELETE CASCADE).
    # `passive_deletes` evita que el ORM intente poner plot_id en NULL, lo que
    # fallaría en columnas NOT NULL (risk_assessments) o dejaría huérfanos.
    documents: Mapped[list["Document"]] = relationship(
        back_populates="plot", cascade="all, delete-orphan", passive_deletes=True
    )
    risk_assessments: Mapped[list["RiskAssessment"]] = relationship(
        back_populates="plot", cascade="all, delete-orphan", passive_deletes=True
    )
    alerts: Mapped[list["Alert"]] = relationship(
        back_populates="plot", cascade="all, delete-orphan", passive_deletes=True
    )


# ---------------------------------------------------------------------------
# Trazabilidad
# ---------------------------------------------------------------------------
class ChainEvent(Base, TimestampMixin):
    __tablename__ = "chain_events"
    __table_args__ = (
        UniqueConstraint("plot_id", "event_type", "event_date", name="uq_event_plot_type_date"),
        Index("ix_events_plot_date", "plot_id", "event_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plot_id: Mapped[int] = mapped_column(
        ForeignKey("plots.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    event_date: Mapped[date] = mapped_column(Date, nullable=False)
    responsible: Mapped[str] = mapped_column(String(160), nullable=False)
    location_name: Mapped[str | None] = mapped_column(String(160))
    latitude: Mapped[float | None] = mapped_column(Numeric(10, 6))
    longitude: Mapped[float | None] = mapped_column(Numeric(10, 6))
    description: Mapped[str | None] = mapped_column(Text)
    quantity_kg: Mapped[float | None] = mapped_column(Numeric(12, 2))
    counterpart: Mapped[str | None] = mapped_column(String(160))
    document_ref: Mapped[str | None] = mapped_column(String(120))
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    plot: Mapped[Plot] = relationship(back_populates="events")


class Document(Base, TimestampMixin):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plot_id: Mapped[int | None] = mapped_column(ForeignKey("plots.id", ondelete="CASCADE"), index=True)
    producer_id: Mapped[int | None] = mapped_column(
        ForeignKey("producers.id", ondelete="CASCADE"), index=True
    )
    doc_type: Mapped[str] = mapped_column(String(60), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    file_path: Mapped[str | None] = mapped_column(String(300))
    file_sha256: Mapped[str | None] = mapped_column(String(64))
    issued_date: Mapped[date | None] = mapped_column(Date)
    expiry_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="pendiente", nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    plot: Mapped[Plot | None] = relationship(back_populates="documents")


class DocumentHistory(Base):
    __tablename__ = "document_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    changed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    note: Mapped[str | None] = mapped_column(Text)


# ---------------------------------------------------------------------------
# Riesgo ambiental y alertas de IA
# ---------------------------------------------------------------------------
class RiskAssessment(Base):
    __tablename__ = "risk_assessments"
    __table_args__ = (Index("ix_risk_plot_date", "plot_id", "assessed_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plot_id: Mapped[int] = mapped_column(
        ForeignKey("plots.id", ondelete="CASCADE"), nullable=False, index=True
    )
    assessed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    risk_level: Mapped[str] = mapped_column(String(20), nullable=False)
    risk_score: Mapped[float] = mapped_column(Float, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    factors: Mapped[dict] = mapped_column(JSONB, default=dict)
    evidence: Mapped[dict] = mapped_column(JSONB, default=dict)
    model_name: Mapped[str] = mapped_column(String(80), default="risk-engine-v1")
    model_version: Mapped[str] = mapped_column(String(40), default="1.0.0")
    status: Mapped[str] = mapped_column(String(24), default="pendiente_revision", nullable=False)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewer_note: Mapped[str | None] = mapped_column(Text)

    plot: Mapped[Plot] = relationship(back_populates="risk_assessments")


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plot_id: Mapped[int | None] = mapped_column(ForeignKey("plots.id", ondelete="CASCADE"), index=True)
    alert_type: Mapped[str] = mapped_column(String(40), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[dict] = mapped_column(JSONB, default=dict)
    model_name: Mapped[str | None] = mapped_column(String(80))
    score: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(24), default="abierta", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    plot: Mapped[Plot | None] = relationship(back_populates="alerts")


# ---------------------------------------------------------------------------
# Datos de referencia ambiental (capas)
# ---------------------------------------------------------------------------
class ProtectedArea(Base):
    __tablename__ = "protected_areas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    department: Mapped[str] = mapped_column(String(80), nullable=False)
    latitude: Mapped[float] = mapped_column(Numeric(10, 6), nullable=False)
    longitude: Mapped[float] = mapped_column(Numeric(10, 6), nullable=False)
    radius_km: Mapped[float] = mapped_column(Float, default=15)
    source: Mapped[str] = mapped_column(String(200), default="SERNANP (referencia demostrativa)")


class ForestLossRecord(Base):
    __tablename__ = "forest_loss_records"
    __table_args__ = (
        UniqueConstraint("department", "province", "district", "year", name="uq_loss_scope_year"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    department: Mapped[str] = mapped_column(String(80), nullable=False)
    province: Mapped[str] = mapped_column(String(80), nullable=False)
    district: Mapped[str] = mapped_column(String(80), nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    loss_ha: Mapped[float] = mapped_column(Float, nullable=False)
    forest_cover_ha: Mapped[float | None] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(200), default="GeoBosques (referencia demostrativa)")


# ---------------------------------------------------------------------------
# Auditoría (cadena de hashes), modelo ML y reportes
# ---------------------------------------------------------------------------
class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_when", "occurred_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    user_email: Mapped[str | None] = mapped_column(String(160))
    module: Mapped[str] = mapped_column(String(60), nullable=False)
    action: Mapped[str] = mapped_column(String(160), nullable=False)
    operation_type: Mapped[str] = mapped_column(String(30), nullable=False)
    entity: Mapped[str | None] = mapped_column(String(60))
    entity_id: Mapped[str | None] = mapped_column(String(60))
    ip_address: Mapped[str | None] = mapped_column(String(60))
    user_agent: Mapped[str | None] = mapped_column(String(250))
    result: Mapped[str] = mapped_column(String(20), default="exito", nullable=False)
    detail: Mapped[str | None] = mapped_column(Text)
    prev_hash: Mapped[str | None] = mapped_column(String(64))
    record_hash: Mapped[str] = mapped_column(String(64), nullable=False)


class ModelRegistry(Base):
    __tablename__ = "model_registry"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    version: Mapped[str] = mapped_column(String(40), nullable=False)
    algorithm: Mapped[str] = mapped_column(String(80), nullable=False)
    family: Mapped[str] = mapped_column(String(40), nullable=False)
    target: Mapped[str] = mapped_column(String(60), default="inconsistencia")
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    trained_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    metrics: Mapped[dict] = mapped_column(JSONB, default=dict)
    hyperparams: Mapped[dict] = mapped_column(JSONB, default=dict)
    features: Mapped[list] = mapped_column(JSONB, default=list)
    dataset_info: Mapped[dict] = mapped_column(JSONB, default=dict)
    artifact_path: Mapped[str | None] = mapped_column(String(300))
    notes: Mapped[str | None] = mapped_column(Text)


class Report(Base):
    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(60), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    fmt: Mapped[str] = mapped_column(String(10), nullable=False)
    params: Mapped[dict] = mapped_column(JSONB, default=dict)
    file_path: Mapped[str | None] = mapped_column(String(300))
    generated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class DatasetSource(Base, TimestampMixin):
    """Catálogo de fuentes de datos con procedencia, licencia y calidad.

    Responde al requisito de la sección 5: identificar procedencia, documentar
    licencia y condiciones de uso, registrar fecha de descarga y periodo de
    cobertura, describir variables, verificar calidad y diferenciar datos
    reales, sintéticos y derivados.
    """

    __tablename__ = "dataset_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    provider: Mapped[str] = mapped_column(String(160), nullable=False)
    source_type: Mapped[str] = mapped_column(String(24), nullable=False)  # real|sintetico|derivado|referencia
    license: Mapped[str] = mapped_column(String(200), nullable=False)
    license_url: Mapped[str | None] = mapped_column(String(300))
    access_url: Mapped[str | None] = mapped_column(String(300))
    download_date: Mapped[date | None] = mapped_column(Date)
    coverage_period: Mapped[str | None] = mapped_column(String(80))
    variables: Mapped[list] = mapped_column(JSONB, default=list)
    records_count: Mapped[int | None] = mapped_column(Integer)
    quality_status: Mapped[str] = mapped_column(String(24), default="pendiente", nullable=False)
    quality_notes: Mapped[str | None] = mapped_column(Text)
    update_frequency: Mapped[str | None] = mapped_column(String(80))
    used_by_modules: Mapped[list] = mapped_column(JSONB, default=list)
    is_incorporated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


# ---------------------------------------------------------------------------
# Fase 1 del proyecto: datasets de imágenes (tablas en app/models_images.py).
# La importación al final del módulo registra esas tablas en Base.metadata sin
# crear una dependencia circular: models_images necesita Base y TimestampMixin.
# ---------------------------------------------------------------------------
from app import models_images  # noqa: E402,F401  (registro de tablas de la Fase 1)
from app.models_images import (  # noqa: E402,F401  (reexportación para comodidad de los routers)
    Image,
    ImageCategory,
    ImageDataset,
    ImageGroup,
    ImageHistory,
    ImageMetadata,
    ImageStatResult,
    ImageValidation,
    ImageValidationRun,
)

# ---------------------------------------------------------------------------
# Fase 2 del proyecto: entrenamiento de modelos de IA (app/models_ml.py).
# ---------------------------------------------------------------------------
from app import models_ml  # noqa: E402,F401
from app.models_ml import (  # noqa: E402,F401
    MLCheckpoint,
    MLCrossValidationConfig,
    MLEvalMetric,
    MLExperiment,
    MLExplanation,
    MLInnerFold,
    MLLog,
    MLModel,
    MLModelConfig,
    MLOuterFold,
    MLPrediction,
    MLResourceSample,
    MLTrial,
    MLTrainMetric,
)

# ---------------------------------------------------------------------------
# Fase 3 del proyecto: evaluación y validación estadística (app/models_eval.py).
# ---------------------------------------------------------------------------
from app import models_eval  # noqa: E402,F401
from app.models_eval import (  # noqa: E402,F401
    EvalCI,
    EvalClassMetric,
    EvalComparison,
    EvalConfusion,
    EvalMetric,
    EvalModel,
    EvalPrediction,
    EvalPr,
    EvalReport,
    EvalRoc,
    EvalRun,
    EvalSelectedModel,
    EvalStat,
    EvalXai,
)



# ---------------------------------------------------------------------------
# Fase 4 del proyecto: explicabilidad e interpretabilidad (app/models_xai.py).
# ---------------------------------------------------------------------------
from app import models_xai  # noqa: E402,F401
from app.models_xai import (  # noqa: E402,F401
    XaiAttentionHead,
    XaiAttentionLayer,
    XaiAttentionMap,
    XaiAttributionMask,
    XaiComparison,
    XaiConfig,
    XaiExplanation,
    XaiGradcamMap,
    XaiHistory,
    XaiPredictionMask,
    XaiQualityMetric,
    XaiReferenceMask,
    XaiReport,
)


# ---------------------------------------------------------------------------
# Fase 5 del proyecto: generacion de reportes (app/models_rpt.py).
# ---------------------------------------------------------------------------
from app import models_rpt  # noqa: E402,F401
from app.models_rpt import (  # noqa: E402,F401
    RptConfig,
    RptExport,
    RptFile,
    RptFigure,
    RptInterpretation,
    RptReport,
    RptSection,
    RptTable,
    RptTemplate,
    RptUser,
    RptVersion,
)


# ---------------------------------------------------------------------------
# Fase 6 del proyecto: inferencia y severidad (app/models_inf.py).
# ---------------------------------------------------------------------------
from app import models_inf  # noqa: E402,F401
from app.models_inf import (  # noqa: E402,F401
    InferenceActivationMap,
    InferenceExplanation,
    InferenceHistory,
    InferenceMask,
    InferenceModel,
    InferenceModelVersion,
    InferenceOod,
    InferencePrediction,
    InferenceProbability,
    InferenceRecommendation,
    InferenceRobustness,
    InferenceUncertainty,
    InferenceValidation,
    Inference,
    SeverityCriterion,
    SeverityLevel,
    SeverityScore,
)


# ---------------------------------------------------------------------------
# Fase 7 del proyecto: Optuna UI (app/models_opt.py).
# ---------------------------------------------------------------------------
from app import models_opt  # noqa: E402,F401
from app.models_opt import (  # noqa: E402,F401
    OptExport,
    OptLog,
    OptObjective,
    OptRun,
    OptSearchParam,
    OptStudy,
    OptTrialNote,
)

# ---------------------------------------------------------------------------
# PRJ-12 · Fuentes oficiales e importaciones reales (app/models_sources.py).
# ---------------------------------------------------------------------------
from app import models_sources  # noqa: E402,F401
from app.models_sources import (  # noqa: E402,F401
    DataSource,
    DatasetAsset,
    DatasetImportLog,
    ImportedDataset,
)
