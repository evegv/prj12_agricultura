"""Esquemas Pydantic de la Fase 1 (datasets de imágenes)."""
from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SourceType = Literal["real", "sintetico", "derivado", "referencia"]
ValidationStatus = Literal["pendiente", "valido", "observado", "invalido"]
DatasetOrigin = Literal[
    "real:geobosques",
    "real:sentinel2",
    "real:midagri",
    "synthetic",
    "manual",
]


class ImageDatasetCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=3, max_length=160)
    source: str = Field(min_length=2, max_length=160)
    institution: str = Field(default="", max_length=160)
    download_date: date | None = None
    description: str = ""
    thematic_category: str = Field(default="", max_length=80)
    license: str = ""
    license_url: str = Field(default="", max_length=250)
    version: str = Field(default="1.0", max_length=40)
    declared_format: str = Field(default="", max_length=40)
    declared_resolution: str = Field(default="", max_length=60)
    coverage_period: str = Field(default="", max_length=80)
    source_type: SourceType = "referencia"
    origin: DatasetOrigin = "manual"
    notes: str = ""


class ImageDatasetUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=160)
    source: str | None = Field(default=None, min_length=2, max_length=160)
    institution: str | None = Field(default=None, max_length=160)
    download_date: date | None = None
    description: str | None = None
    thematic_category: str | None = Field(default=None, max_length=80)
    license: str | None = None
    license_url: str | None = Field(default=None, max_length=250)
    version: str | None = Field(default=None, max_length=40)
    declared_format: str | None = Field(default=None, max_length=40)
    declared_resolution: str | None = Field(default=None, max_length=60)
    coverage_period: str | None = Field(default=None, max_length=80)
    source_type: SourceType | None = None
    origin: DatasetOrigin | None = None
    notes: str | None = None


class ImageDatasetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    source: str
    institution: str
    download_date: date | None
    description: str
    thematic_category: str
    license: str
    license_url: str
    version: str
    declared_format: str
    declared_resolution: str
    coverage_period: str
    source_type: str
    origin: str
    notes: str
    owner_id: int | None


class ImageCategoryCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=120)
    description: str = ""
    color: str = Field(default="#2d6a4f", max_length=9)


class ImageCategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    dataset_id: int
    code: str
    name: str
    description: str
    color: str


class ImageGroupCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=120)
    description: str = ""
    expected_category_id: int | None = None
    territory: str = Field(default="", max_length=120)


class ImageGroupOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    dataset_id: int
    code: str
    name: str
    description: str
    expected_category_id: int | None
    territory: str


class ImageMetadataUpdate(BaseModel):
    """Campos editables del Módulo 02. Todos opcionales: se aplica solo lo enviado."""

    category_id: int | None = None
    group_id: int | None = None
    subcategory: str | None = Field(default=None, max_length=120)
    description: str | None = None
    capture_date: date | None = None
    source: str | None = Field(default=None, max_length=160)
    label: str | None = Field(default=None, max_length=120)
    observations: str | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    altitude: float | None = None
    crs: str | None = Field(default=None, max_length=40)
    spatial_resolution: float | None = Field(default=None, ge=0)
    satellite_date: date | None = None
    platform: str | None = Field(default=None, max_length=80)
    territory: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def _coordinates_together(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Latitud y longitud deben informarse juntas o ambas vacías")
        return self


class BulkMetadataUpdate(BaseModel):
    """Edición masiva: los mismos cambios sobre varios registros."""

    image_ids: list[int] = Field(min_length=1, max_length=500)
    changes: ImageMetadataUpdate
    reason: str = Field(default="edición masiva de metadatos", max_length=200)


class BulkStatusUpdate(BaseModel):
    image_ids: list[int] = Field(min_length=1, max_length=500)
    status: ValidationStatus
    reason: str = Field(default="validación manual", max_length=200)


class ValidationRunRequest(BaseModel):
    dataset_id: int
    verify_files: bool = Field(
        default=True,
        description="Recalcular el SHA-256 de cada archivo para detectar alteraciones (más lento)",
    )


class StatRunRequest(BaseModel):
    dataset_id: int
    kind: str = Field(default="descriptivo", max_length=40)


class ImageOut(BaseModel):
    """Vista plana de una imagen con lo esencial de sus metadatos."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    uid: str
    dataset_id: int
    filename: str
    stored_path: str
    thumbnail_path: str
    sha256: str
    size_bytes: int
    format: str
    width: int
    height: int
    mode: str
    is_duplicate: bool
    duplicate_of_id: int | None
    validation_status: str
    visual_metrics: dict[str, Any]
    metadata: dict[str, Any]
