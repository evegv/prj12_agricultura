"""Registro de adaptadores de fuentes oficiales (PRJ-12).

Cada fuente se implementa en un adaptador independiente; este módulo solo expone
el registro que consumen la API y la persistencia. No se debe declarar una fuente
como conectada sin una comprobación real contra su servicio oficial.
"""
from __future__ import annotations

from .base import (
    BaseAdapter,
    ImportAsset,
    ImportBundle,
    OfficialHttpClient,
    SourceError,
    bbox_area_km2,
    normalize_item,
    paginate_items,
    parse_date,
    parse_datetime,
    polygon_area_km2,
    utc_iso,
    validate_url,
)
from .geobosques import GeoBosquesAdapter
from .midagri import MidagriAdapter
from .sentinel2 import Sentinel2Adapter

#: Instancias únicas por proceso (el cliente HTTP mantiene caché y límites de tasa).
ADAPTERS: dict[str, BaseAdapter] = {
    adapter.code: adapter
    for adapter in (GeoBosquesAdapter(), Sentinel2Adapter(), MidagriAdapter())
}

#: Orden de presentación en la interfaz.
SOURCE_ORDER: tuple[str, ...] = ("geobosques", "sentinel-2", "midagri")


def get_adapter(code: str) -> BaseAdapter:
    adapter = ADAPTERS.get(code)
    if adapter is None:
        raise SourceError(
            f"Fuente oficial no reconocida: {code}",
            code="fuente_no_encontrada",
            status_code=404,
        )
    return adapter


__all__ = [
    "ADAPTERS",
    "SOURCE_ORDER",
    "BaseAdapter",
    "GeoBosquesAdapter",
    "ImportAsset",
    "ImportBundle",
    "MidagriAdapter",
    "OfficialHttpClient",
    "Sentinel2Adapter",
    "SourceError",
    "bbox_area_km2",
    "get_adapter",
    "normalize_item",
    "paginate_items",
    "parse_date",
    "parse_datetime",
    "polygon_area_km2",
    "utc_iso",
    "validate_url",
]
