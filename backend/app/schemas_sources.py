"""Esquemas de entrada/salida de PRJ-12 (fuentes oficiales)."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

Origin = Literal[
    "real:geobosques",
    "real:sentinel2",
    "real:midagri",
    "synthetic",
    "manual",
]


class SourceStatusOut(BaseModel):
    source_id: int
    code: str
    name: str
    institution: str
    category: str
    source_type: str = "oficial"
    connected: bool
    status: str
    status_label: str
    detail: str
    endpoint: str
    docs_url: str = ""
    latency_ms: int | None = None
    checked_at: str | None = None
    requires_credentials: bool = False
    missing_config: list[str] = []
    notes: list[str] = []


class DataSourceSearchRequest(BaseModel):
    """Filtros por fuente.

    Cada adaptador valida únicamente los filtros que su servicio oficial admite
    y devuelve ``warnings`` cuando un filtro no puede aplicarse con datos reales.
    """

    filters: dict[str, Any] = Field(default_factory=dict)
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)

    @field_validator("filters")
    @classmethod
    def _limit_filter_size(cls, value: dict[str, Any]) -> dict[str, Any]:
        if len(value) > 30:
            raise ValueError("Demasiados filtros (máximo 30)")
        return value


class ImportSelection(BaseModel):
    external_id: str = Field(min_length=1, max_length=400)
    name: str | None = Field(default=None, max_length=300)
    technical: dict[str, Any] = Field(default_factory=dict)


class DataSourceImportRequest(BaseModel):
    items: list[ImportSelection] = Field(min_length=1, max_length=25)
    options: dict[str, Any] = Field(default_factory=dict)

    @field_validator("items")
    @classmethod
    def _unique_items(cls, value: list[ImportSelection]) -> list[ImportSelection]:
        seen: set[str] = set()
        for item in value:
            if item.external_id in seen:
                raise ValueError(f"Elemento duplicado en la selección: {item.external_id}")
            seen.add(item.external_id)
        return value


class DatasetFilterRequest(BaseModel):
    origin: Origin | None = None
    source_code: str | None = None
    category: str | None = None
    status: str | None = None
    date_from: str | None = None
    date_to: str | None = None
    q: str | None = None
