"""Modelo de datos de la Fase 1: gestión, exploración y validación de datasets de imágenes.

Este subsistema es independiente del núcleo de trazabilidad y se apoya en el mismo
motor PostgreSQL, el mismo esquema de usuarios/roles y la misma bitácora de auditoría.
Las imágenes nunca se guardan como binarios en la base: se almacenan en disco y aquí
solo viven sus rutas, sus huellas SHA-256 y sus metadatos.

Relaciones:
    image_datasets -> image_categories, image_groups, images
    images         -> image_metadata (1:1), image_validations, image_history
    image_validation_runs -> image_validations
    image_stat_results (resultados estadísticos versionados por dataset)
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
    """Marcas de creación y actualización (equivalente al mixin del núcleo).

    Se define aquí para que este módulo pueda importarse de forma independiente y
    no se produzca un ciclo de importación con ``app.models``.
    """

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

#: Formatos aceptados en la importación (los que Pillow puede abrir de forma segura).
ALLOWED_IMAGE_FORMATS: tuple[str, ...] = ("JPEG", "PNG", "TIFF", "WEBP", "BMP")

#: Estados de validación de un registro (Módulo 04).
VALIDATION_STATUSES: tuple[str, ...] = ("pendiente", "valido", "observado", "invalido")

#: Campos de metadatos exigidos para considerar un registro completo.
REQUIRED_METADATA_FIELDS: tuple[str, ...] = (
    "category_id",
    "group_id",
    "capture_date",
    "source",
    "label",
    "description",
)


class ImageDataset(Base, TimestampMixin):
    """Conjunto de imágenes incorporado desde una fuente pública o un piloto."""

    __tablename__ = "image_datasets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    source: Mapped[str] = mapped_column(String(160), nullable=False)
    institution: Mapped[str] = mapped_column(String(160), default="")
    download_date: Mapped[date | None] = mapped_column(Date)
    description: Mapped[str] = mapped_column(Text, default="")
    thematic_category: Mapped[str] = mapped_column(String(80), default="")
    license: Mapped[str] = mapped_column(Text, default="")
    license_url: Mapped[str] = mapped_column(String(250), default="")
    version: Mapped[str] = mapped_column(String(40), default="1.0")
    declared_format: Mapped[str] = mapped_column(String(40), default="")
    declared_resolution: Mapped[str] = mapped_column(String(60), default="")
    coverage_period: Mapped[str] = mapped_column(String(80), default="")
    #: real | sintetico | derivado | referencia
    source_type: Mapped[str] = mapped_column(String(20), default="referencia", nullable=False)
    #: PRJ-12: real:geobosques | real:sentinel2 | real:midagri | synthetic | manual
    origin: Mapped[str] = mapped_column(String(40), default="manual", nullable=False, index=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    storage_dir: Mapped[str] = mapped_column(String(250), default="")
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    categories: Mapped[list["ImageCategory"]] = relationship(
        back_populates="dataset", cascade="all, delete-orphan"
    )
    groups: Mapped[list["ImageGroup"]] = relationship(
        back_populates="dataset", cascade="all, delete-orphan"
    )
    images: Mapped[list["Image"]] = relationship(
        back_populates="dataset", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(
            "source_type IN ('real','sintetico','derivado','referencia')",
            name="ck_image_dataset_source_type",
        ),
        Index("ix_image_datasets_source", "source"),
    )


class ImageCategory(Base, TimestampMixin):
    """Categoría temática dentro de un dataset (p. ej. cobertura boscosa)."""

    __tablename__ = "image_categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int] = mapped_column(
        ForeignKey("image_datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    color: Mapped[str] = mapped_column(String(9), default="#2d6a4f")

    dataset: Mapped[ImageDataset] = relationship(back_populates="categories")

    __table_args__ = (
        UniqueConstraint("dataset_id", "code", name="uq_image_category_code"),
    )


class ImageGroup(Base, TimestampMixin):
    """Grupo de validación (lote, escena, campaña) con categoría esperada opcional."""

    __tablename__ = "image_groups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int] = mapped_column(
        ForeignKey("image_datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    expected_category_id: Mapped[int | None] = mapped_column(
        ForeignKey("image_categories.id", ondelete="SET NULL")
    )
    territory: Mapped[str] = mapped_column(String(120), default="")

    dataset: Mapped[ImageDataset] = relationship(back_populates="groups")

    __table_args__ = (UniqueConstraint("dataset_id", "code", name="uq_image_group_code"),)


class Image(Base, TimestampMixin):
    """Archivo de imagen almacenado en disco, con su huella de integridad."""

    __tablename__ = "images"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    uid: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    dataset_id: Mapped[int] = mapped_column(
        ForeignKey("image_datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_path: Mapped[str] = mapped_column(String(400), nullable=False)
    thumbnail_path: Mapped[str] = mapped_column(String(400), default="")
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    format: Mapped[str] = mapped_column(String(20), default="")
    width: Mapped[int] = mapped_column(Integer, default=0)
    height: Mapped[int] = mapped_column(Integer, default=0)
    mode: Mapped[str] = mapped_column(String(20), default="")
    is_readable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_duplicate: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    duplicate_of_id: Mapped[int | None] = mapped_column(
        ForeignKey("images.id", ondelete="SET NULL")
    )
    #: pendiente | valido | observado | invalido
    validation_status: Mapped[str] = mapped_column(
        String(20), default="pendiente", nullable=False, index=True
    )
    #: Métricas calculadas al importar (brillo, contraste, entropía) para el Módulo 04.
    visual_metrics: Mapped[dict] = mapped_column(JSONB, default=dict)
    ingestion_notes: Mapped[str] = mapped_column(Text, default="")
    ingested_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    dataset: Mapped[ImageDataset] = relationship(back_populates="images")
    metadata_row: Mapped["ImageMetadata | None"] = relationship(
        back_populates="image", uselist=False, cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(
            "validation_status IN ('pendiente','valido','observado','invalido')",
            name="ck_image_validation_status",
        ),
        # El SHA-256 no es único: un archivo repetido se registra con is_duplicate
        # para poder medirlo en el panel y en la validación, sin duplicar el archivo
        # en disco (stored_path apunta al original). El índice lo crea la columna.
        Index("ix_images_dataset_status", "dataset_id", "validation_status"),
    )


class ImageMetadata(Base, TimestampMixin):
    """Metadatos editables, separados del archivo original (1:1 con images)."""

    __tablename__ = "image_metadata"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    image_id: Mapped[int] = mapped_column(
        ForeignKey("images.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("image_categories.id", ondelete="SET NULL")
    )
    group_id: Mapped[int | None] = mapped_column(
        ForeignKey("image_groups.id", ondelete="SET NULL")
    )
    subcategory: Mapped[str] = mapped_column(String(120), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    capture_date: Mapped[date | None] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(160), default="")
    label: Mapped[str] = mapped_column(String(120), default="")
    observations: Mapped[str] = mapped_column(Text, default="")
    # --- Metadatos geoespaciales (cuando estén disponibles) -----------------
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    altitude: Mapped[float | None] = mapped_column(Float)
    crs: Mapped[str] = mapped_column(String(40), default="")
    spatial_resolution: Mapped[float | None] = mapped_column(Float)
    satellite_date: Mapped[date | None] = mapped_column(Date)
    platform: Mapped[str] = mapped_column(String(80), default="")
    territory: Mapped[str] = mapped_column(String(120), default="")
    # --- Control -----------------------------------------------------------
    completeness: Mapped[float] = mapped_column(Float, default=0.0)
    missing_fields: Mapped[list] = mapped_column(JSONB, default=list)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    image: Mapped[Image] = relationship(back_populates="metadata_row")

    __table_args__ = (
        CheckConstraint(
            "latitude IS NULL OR (latitude >= -90 AND latitude <= 90)",
            name="ck_image_metadata_latitude",
        ),
        CheckConstraint(
            "longitude IS NULL OR (longitude >= -180 AND longitude <= 180)",
            name="ck_image_metadata_longitude",
        ),
    )


class ImageValidationRun(Base, TimestampMixin):
    """Ejecución del proceso de validación (Módulo 04)."""

    __tablename__ = "image_validation_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int | None] = mapped_column(
        ForeignKey("image_datasets.id", ondelete="CASCADE")
    )
    scope: Mapped[str] = mapped_column(String(20), default="dataset")
    status: Mapped[str] = mapped_column(String(20), default="completado")
    totals: Mapped[dict] = mapped_column(JSONB, default=dict)
    report: Mapped[dict] = mapped_column(JSONB, default=dict)
    findings_count: Mapped[int] = mapped_column(Integer, default=0)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column()
    triggered_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    findings: Mapped[list["ImageValidation"]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )


class ImageValidation(Base, TimestampMixin):
    """Hallazgo concreto de una validación sobre un registro o un grupo."""

    __tablename__ = "image_validations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("image_validation_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    image_id: Mapped[int | None] = mapped_column(
        ForeignKey("images.id", ondelete="CASCADE"), index=True
    )
    group_id: Mapped[int | None] = mapped_column(
        ForeignKey("image_groups.id", ondelete="SET NULL")
    )
    rule: Mapped[str] = mapped_column(String(60), nullable=False)
    #: estructural | grupo | calidad_visual
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), default="advertencia")
    #: valido | observado | invalido
    status: Mapped[str] = mapped_column(String(20), default="observado")
    detail: Mapped[str] = mapped_column(Text, default="")
    evidence: Mapped[dict] = mapped_column(JSONB, default=dict)

    run: Mapped[ImageValidationRun] = relationship(back_populates="findings")


class ImageStatResult(Base, TimestampMixin):
    """Resultado estadístico persistido, con las notas metodológicas del cálculo."""

    __tablename__ = "image_stat_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    dataset_id: Mapped[int] = mapped_column(
        ForeignKey("image_datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, default=dict)
    records_count: Mapped[int] = mapped_column(Integer, default=0)
    method_notes: Mapped[str] = mapped_column(Text, default="")
    generated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class ImageHistory(Base):
    """Historial de modificaciones de metadatos (trazabilidad de cambios)."""

    __tablename__ = "image_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    image_id: Mapped[int] = mapped_column(
        ForeignKey("images.id", ondelete="CASCADE"), nullable=False, index=True
    )
    field: Mapped[str] = mapped_column(String(60), nullable=False)
    old_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(String(200), default="")
    changed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    changed_at: Mapped[datetime] = mapped_column(default=utcnow, server_default=func.now())

    __table_args__ = (Index("ix_image_history_image_time", "image_id", "changed_at"),)


# Las claves foráneas apuntan a la tabla ``users`` del núcleo: se importa al final
# para que SQLAlchemy la resuelva también cuando este módulo se carga de forma aislada.
import app.models  # noqa: E402,F401
