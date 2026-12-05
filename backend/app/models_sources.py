"""PRJ-12 · Fuentes de datos oficiales e importaciones reales.

Este módulo modela la incorporación de datos provenientes de servicios oficiales
(GeoBosques/MINAM, Sentinel-2/Copernicus y MIDAGRI) sin sustituir el catálogo
existente ``dataset_sources`` ni los datasets de imágenes de la Fase 1.

Reglas de diseño:
- Los archivos originales se guardan en disco; en PostgreSQL solo se registran
  rutas, huellas SHA-256, metadatos y la referencia institucional original.
- ``datasets`` representa una importación concreta (con su procedencia y su
  alcance), mientras que ``dataset_sources`` sigue siendo el catálogo
  declarativo de fuentes del proyecto.
- ``dataset_import_logs`` conserva la trazabilidad de cada consulta/importación.
"""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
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


#: Estados posibles de una fuente oficial.
SOURCE_STATUSES: tuple[str, ...] = (
    "sin_verificar",
    "conectado",
    "requiere_configuracion",
    "error",
)

#: Orígenes reconocidos por el módulo. ``real:*`` solo se asigna luego de una
#: conexión y una consulta exitosa contra el servicio oficial correspondiente.
ORIGINS: tuple[str, ...] = (
    "real:geobosques",
    "real:sentinel2",
    "real:midagri",
    "synthetic",
    "manual",
)


class DataSource(Base, TimestampMixin):
    """Fuente oficial configurada en la plataforma."""

    __tablename__ = "data_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    institution: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(120), nullable=False)
    source_type: Mapped[str] = mapped_column(String(20), default="oficial", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    base_url: Mapped[str] = mapped_column(String(500), nullable=False)
    docs_url: Mapped[str] = mapped_column(String(500), default="")
    license: Mapped[str] = mapped_column(String(300), default="")
    requires_credentials: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    #: sin_verificar | conectado | requiere_configuracion | error
    status: Mapped[str] = mapped_column(String(24), default="sin_verificar", nullable=False)
    status_detail: Mapped[str] = mapped_column(Text, default="")
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_latency_ms: Mapped[int | None] = mapped_column(Integer)
    config: Mapped[dict] = mapped_column(JSONB, default=dict)

    datasets: Mapped[list["ImportedDataset"]] = relationship(back_populates="source")

    __table_args__ = (Index("ix_data_sources_status", "status"),)


class ImportedDataset(Base, TimestampMixin):
    """Importación real de una fuente oficial.

    No se debe presentar como ``real`` hasta que exista al menos un activo
    descargado con su SHA-256 y la referencia al registro original.
    """

    __tablename__ = "datasets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    source_id: Mapped[int | None] = mapped_column(
        ForeignKey("data_sources.id", ondelete="SET NULL"), index=True
    )
    external_id: Mapped[str] = mapped_column(String(400), nullable=False, index=True)
    #: real:geobosques | real:sentinel2 | real:midagri | synthetic | manual
    origin: Mapped[str] = mapped_column(String(40), default="manual", nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(20), default="real", nullable=False)
    institution: Mapped[str] = mapped_column(String(200), default="")
    category: Mapped[str] = mapped_column(String(120), default="")
    coverage_period: Mapped[str] = mapped_column(String(120), default="")
    data_format: Mapped[str] = mapped_column(String(60), default="")
    record_count: Mapped[int | None] = mapped_column(Integer)
    size_bytes: Mapped[int | None] = mapped_column(Integer)
    update_date: Mapped[date | None] = mapped_column(Date)
    acquired_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    license: Mapped[str] = mapped_column(String(300), default="")
    sha256: Mapped[str | None] = mapped_column(String(64), index=True)
    storage_path: Mapped[str] = mapped_column(String(500), default="")
    #: environmental_layer | satellite_product | national_statistics
    scope: Mapped[str] = mapped_column(String(60), default="")
    dataset_metadata: Mapped[dict] = mapped_column(JSONB, default=dict)
    technical_details: Mapped[dict] = mapped_column(JSONB, default=dict)
    image_dataset_id: Mapped[int | None] = mapped_column(
        ForeignKey("image_datasets.id", ondelete="SET NULL")
    )
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    source: Mapped[DataSource | None] = relationship(back_populates="datasets")
    assets: Mapped[list["DatasetAsset"]] = relationship(
        back_populates="dataset", cascade="all, delete-orphan"
    )
    import_logs: Mapped[list["DatasetImportLog"]] = relationship(back_populates="dataset")

    __table_args__ = (
        UniqueConstraint("source_id", "external_id", "sha256", name="uq_dataset_source_external_hash"),
        Index("ix_datasets_origin_acquired", "origin", "acquired_at"),
    )


class DatasetAsset(Base, TimestampMixin):
    """Activo descargado o referenciado por una importación."""

    __tablename__ = "dataset_assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int] = mapped_column(
        ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    #: data | image | preview | metadata | stac-item | statistics
    kind: Mapped[str] = mapped_column(String(30), default="data", nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_path: Mapped[str] = mapped_column(String(500), default="")
    public_url: Mapped[str] = mapped_column(String(500), default="")
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    mime_type: Mapped[str] = mapped_column(String(120), default="")
    external_url: Mapped[str] = mapped_column(String(1000), default="")
    asset_metadata: Mapped[dict] = mapped_column(JSONB, default=dict)

    dataset: Mapped[ImportedDataset] = relationship(back_populates="assets")

    __table_args__ = (Index("ix_dataset_assets_sha_kind", "sha256", "kind"),)


class DatasetImportLog(Base):
    """Bitácora técnica de consultas e importaciones de fuentes oficiales."""

    __tablename__ = "dataset_import_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int | None] = mapped_column(
        ForeignKey("datasets.id", ondelete="SET NULL"), index=True
    )
    source_id: Mapped[int | None] = mapped_column(
        ForeignKey("data_sources.id", ondelete="SET NULL"), index=True
    )
    external_id: Mapped[str] = mapped_column(String(400), default="")
    action: Mapped[str] = mapped_column(String(40), default="import", nullable=False)
    #: exitoso | duplicado | parcial | error
    status: Mapped[str] = mapped_column(String(24), default="exitoso", nullable=False)
    records_imported: Mapped[int] = mapped_column(Integer, default=0)
    records_skipped: Mapped[int] = mapped_column(Integer, default=0)
    duplicates: Mapped[int] = mapped_column(Integer, default=0)
    detail: Mapped[str] = mapped_column(Text, default="")
    request_payload: Mapped[dict] = mapped_column(JSONB, default=dict)
    response_summary: Mapped[dict] = mapped_column(JSONB, default=dict)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    ip_address: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    dataset: Mapped[ImportedDataset | None] = relationship(back_populates="import_logs")
