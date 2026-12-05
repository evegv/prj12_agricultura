"""Adaptador Sentinel-2 · Copernicus Data Space Ecosystem.

Servicios oficiales validados:
- STAC API: https://stac.dataspace.copernicus.eu/v1 (búsqueda de productos L2A/L1C).
- Sentinel Hub Processing API (estadísticas/NDVI) cuando existen credenciales OAuth
  ``COPERNICUS_CLIENT_ID`` y ``COPERNICUS_CLIENT_SECRET``.

Las imágenes completas nunca se guardan en PostgreSQL: se descargan solo la
miniatura oficial del producto, el ítem STAC y, si hay credenciales, un ráster
reducido de índices (NDVI/NDWI) con su SHA-256.
"""
from __future__ import annotations

import io
import json
import math
from datetime import date, datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote

from app.core.config import settings

from .base import (
    BaseAdapter,
    ImportAsset,
    ImportBundle,
    SourceError,
    bbox_area_km2,
    normalize_item,
    parse_date,
    parse_datetime,
    polygon_area_km2,
    utc_iso,
)

COLLECTIONS = {
    "sentinel-2-l2a": {
        "label": "Sentinel-2 Nivel 2A (reflectancia de superficie)",
        "category": "Imágenes satelitales ópticas · reflectancia",
        "level": "L2A",
    },
    "sentinel-2-l1c": {
        "label": "Sentinel-2 Nivel 1C (reflectancia TOA)",
        "category": "Imágenes satelitales ópticas · TOA",
        "level": "L1C",
    },
}

EVALSCRIPT = """
//VERSION=3
function setup() {
  return {
    input: ["B03", "B04", "B08", "dataMask"],
    output: { bands: 3, sampleType: "UINT8" }
  };
}
function evaluatePixel(s) {
  if (s.dataMask === 0) return [0, 0, 0];
  const ndvi = (s.B08 - s.B04) / (s.B08 + s.B04);
  const ndwi = (s.B03 - s.B08) / (s.B03 + s.B08);
  const scale = (v) => Math.max(0, Math.min(255, Math.round((v + 1) * 127.5)));
  return [scale(ndvi), scale(ndwi), 255];
}
"""


class Sentinel2Adapter(BaseAdapter):
    code = "sentinel-2"
    name = "Sentinel-2"
    institution = "ESA · Copernicus Data Space Ecosystem"
    category = "Imágenes satelitales ópticas"
    description = (
        "Catálogo STAC oficial de Copernicus con productos Sentinel-2 L2A/L1C. "
        "Permite buscar por AOI, fechas, nubosidad y resolución; descarga selectiva de "
        "miniatura/STAC y cálculo real de NDVI/NDWI con Sentinel Hub si está configurado."
    )
    docs_url = "https://documentation.dataspace.copernicus.eu/APIs/STAC.html"
    base_url = settings.sentinel2_stac_url
    license = "Copernicus Data Space Ecosystem · datos Copernicus (CC BY 4.0 y términos ESA)"
    requires_credentials = False

    def missing_config(self) -> list[str]:
        # El catálogo STAC funciona sin credenciales; el procesamiento NDVI no.
        return []

    def _hub_configured(self) -> bool:
        return bool(settings.copernicus_client_id and settings.copernicus_client_secret)

    def _hub_missing(self) -> list[str]:
        missing = []
        if not settings.copernicus_client_id:
            missing.append("COPERNICUS_CLIENT_ID")
        if not settings.copernicus_client_secret:
            missing.append("COPERNICUS_CLIENT_SECRET")
        return missing

    def source_card(self) -> dict[str, Any]:
        card = super().source_card()
        card["requires_credentials"] = not self._hub_configured()
        card["processing_requires_credentials"] = True
        return card

    async def probe(self) -> dict[str, Any]:
        payload = await self.client.request_json(
            f"{self.base_url.rstrip('/')}/collections/sentinel-2-l2a", cache_ttl=3600
        )
        if not isinstance(payload, dict) or payload.get("id") != "sentinel-2-l2a":
            raise SourceError("El catálogo STAC de Copernicus no devolvió la colección Sentinel-2 L2A")
        interval = ((payload.get("extent") or {}).get("temporal") or {}).get("interval") or [[]]
        start = (interval[0] or ["—"])[0]
        notes = [
            "STAC público operativo sin credenciales para catálogo y metadatos.",
            "La descarga de bandas y el cálculo NDVI/NDWI requieren Sentinel Hub (OAuth).",
        ]
        if not self._hub_configured():
            notes.append(
                "Procesamiento de índices no configurado: defina COPERNICUS_CLIENT_ID y "
                "COPERNICUS_CLIENT_SECRET en backend/.env. No se mostrarán índices calculados."
            )
        return {
            "connected": True,
            "endpoint": f"{self.base_url.rstrip('/')}/collections/sentinel-2-l2a",
            "detail": (
                "STAC de Copernicus operativo. Colección Sentinel-2 L2A disponible "
                f"(inicio de cobertura: {str(start)[:10]})."
            ),
            "notes": notes,
        }

    async def catalog(self, filters: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        payload = await self.client.request_json(
            f"{self.base_url.rstrip('/')}/collections", params={"limit": 200}, cache_ttl=3600
        )
        collections = payload.get("collections", []) if isinstance(payload, dict) else []
        wanted = {str(filters.get("collection") or "").strip()} if filters and filters.get("collection") else set(COLLECTIONS)
        items: list[dict[str, Any]] = []
        for collection in collections:
            identifier = collection.get("id")
            if identifier not in COLLECTIONS or identifier not in wanted:
                continue
            meta = COLLECTIONS[identifier]
            interval = ((collection.get("extent") or {}).get("temporal") or {}).get("interval") or [[]]
            start, end = (interval[0] + ["", ""])[:2] if interval else ("", "")
            period = f"{str(start)[:10]} – {str(end)[:10]}" if start and end else "Serie temporal"
            bands = (collection.get("summaries") or {}).get("eo:bands") or []
            band_names = [band.get("name") or band.get("common_name") for band in bands if isinstance(band, dict)]
            items.append(
                normalize_item(
                    external_id=identifier,
                    name=meta["label"],
                    institution=self.institution,
                    category=meta["category"],
                    period=period,
                    data_format="STAC Item · COG/JP2",
                    records=None,
                    updated_at=collection.get("updated") or collection.get("created"),
                    availability="disponible en catálogo STAC",
                    external_url=f"{self.base_url.rstrip('/')}/collections/{identifier}",
                    requires_download=True,
                    variables=[name for name in band_names if name][:20],
                    technical={
                        "coleccion": identifier,
                        "nivel_procesamiento": meta["level"],
                        "descripcion": collection.get("description", ""),
                        "licencia": collection.get("license", ""),
                        "proveedores": collection.get("providers", []),
                        "extension_espacial": collection.get("extent", {}).get("spatial", {}),
                        "extension_temporal": collection.get("extent", {}).get("temporal", {}),
                        "enlaces": collection.get("links", []),
                        "procesamiento_configurado": self._hub_configured(),
                        "variables_requeridas_procesamiento": self._hub_missing(),
                    },
                    warnings=(
                        []
                        if self._hub_configured()
                        else [
                            "El catálogo y la miniatura son accesibles; el cálculo NDVI/NDWI requiere "
                            "configurar COPERNICUS_CLIENT_ID y COPERNICUS_CLIENT_SECRET."
                        ]
                    ),
                )
            )
        return items

    def _aoi(self, filters: dict[str, Any]) -> tuple[list[float] | None, dict[str, Any] | None]:
        polygon = filters.get("polygon") or filters.get("poligono")
        if polygon:
            coordinates = polygon.get("coordinates") if isinstance(polygon, dict) else polygon
            if not coordinates:
                raise SourceError("Polígono inválido", status_code=400)
            ring = coordinates[0] if isinstance(coordinates[0][0], (list, tuple)) else coordinates
            points = [[float(p[0]), float(p[1])] for p in ring if len(p) >= 2]
            if len(points) < 3:
                raise SourceError("El polígono debe tener al menos tres vértices", status_code=400)
            lons = [p[0] for p in points]
            lats = [p[1] for p in points]
            bbox = [min(lons), min(lats), max(lons), max(lats)]
            return bbox, {"type": "Polygon", "coordinates": [[*points, points[0]]]}
        bbox = filters.get("bbox")
        if bbox:
            if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
                raise SourceError("bbox inválido: se esperan [minx,miny,maxx,maxy]", status_code=400)
            return [float(v) for v in bbox], None
        lat = filters.get("lat") or filters.get("latitud")
        lon = filters.get("lon") or filters.get("longitud")
        if lat is not None and lon is not None:
            latitude, longitude = float(lat), float(lon)
            if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
                raise SourceError("Latitud/longitud fuera de rango", status_code=400)
            radius = max(1.0, min(100.0, float(filters.get("radio_km") or 10)))
            dlat = radius / 111.32
            dlon = radius / (111.32 * max(0.15, abs(math.cos(math.radians(latitude)))))
            return [longitude - dlon, latitude - dlat, longitude + dlon, latitude + dlat], None
        return None, None

    async def search(self, filters: dict[str, Any] | None = None) -> dict[str, Any]:
        filters = filters or {}
        bbox, intersects = self._aoi(filters)
        date_from = parse_date(filters.get("date_from") or filters.get("fecha_desde"))
        date_to = parse_date(filters.get("date_to") or filters.get("fecha_hasta"))
        if not date_from and not date_to:
            date_to = datetime.now(timezone.utc).date()
            date_from = date_to - timedelta(days=90)
        if date_from and date_to and date_from > date_to:
            raise SourceError("La fecha inicial no puede ser posterior a la final", status_code=400)
        start = f"{date_from.isoformat()}T00:00:00Z" if date_from else ".."
        end = f"{date_to.isoformat()}T23:59:59Z" if date_to else ".."
        cloud = filters.get("cloud_max") or filters.get("nubosidad_max")
        cloud_value = float(cloud) if cloud not in (None, "") else 30.0
        if not 0 <= cloud_value <= 100:
            raise SourceError("La nubosidad máxima debe estar entre 0 y 100", status_code=400)
        collection = str(filters.get("producto") or filters.get("collection") or "sentinel-2-l2a")
        if collection not in COLLECTIONS:
            collection = "sentinel-2-l2a"
        limit = max(1, min(100, int(filters.get("limit") or 60)))

        body: dict[str, Any] = {
            "collections": [collection],
            "datetime": f"{start}/{end}",
            "limit": limit,
            "query": {"eo:cloud_cover": {"lt": cloud_value}},
        }
        if intersects:
            body["intersects"] = intersects
        elif bbox:
            body["bbox"] = bbox

        payload = await self.client.request_json(
            f"{self.base_url.rstrip('/')}/search",
            method="POST",
            json_body=body,
            cache_ttl=300,
        )
        features = payload.get("features", []) if isinstance(payload, dict) else []
        items: list[dict[str, Any]] = []
        resolution = filters.get("resolucion") or filters.get("resolution")
        for feature in features:
            properties = feature.get("properties") or {}
            assets = feature.get("assets") or {}
            feature_bbox = feature.get("bbox") or []
            gsd = properties.get("gsd")
            band_assets = [
                {
                    "nombre": key,
                    "href": asset.get("href", ""),
                    "tipo": asset.get("type", ""),
                    "roles": asset.get("roles", []),
                }
                for key, asset in assets.items()
                if key.startswith("B") and "_" in key
            ]
            if resolution:
                band_assets = [b for b in band_assets if f"_{resolution}m" in b["nombre"]] or band_assets
            stored = (properties.get("_private") or {})
            item_date = (properties.get("datetime") or "")[:10]
            item_id = feature.get("id", "")
            technical = {
                "coleccion": collection,
                "item_id": item_id,
                "fecha_adquisicion": properties.get("datetime"),
                "nubosidad_pct": properties.get("eo:cloud_cover"),
                "resolucion_m": gsd,
                "bbox": feature_bbox,
                "area_huella_km2": round(bbox_area_km2(feature_bbox), 2) if len(feature_bbox) == 4 else None,
                "area_aoi_km2": round(polygon_area_km2(intersects["coordinates"][0]), 2) if intersects else (
                    round(bbox_area_km2(bbox), 2) if bbox else None
                ),
                "plataforma": properties.get("platform"),
                "nivel_producto": properties.get("product:type"),
                "grid": properties.get("grid:code"),
                "nombre_producto": stored.get("product_name"),
                "peso_producto_bytes": stored.get("product_size"),
                "assets": assets,
                "bandas": band_assets,
                "miniatura": (assets.get("thumbnail") or {}).get("href"),
                "enlace_item": next((link.get("href") for link in feature.get("links", []) if link.get("rel") == "self"), ""),
                "requiere_credenciales_bandas": any(str(a.get("href", "")).startswith("s3://") for a in assets.values()),
                "procesamiento_configurado": self._hub_configured(),
                "variables_requeridas_procesamiento": self._hub_missing(),
                "licencia": (collection and COLLECTIONS[collection]["label"]) or "",
            }
            warnings: list[str] = []
            if not self._hub_configured():
                warnings.append(
                    "NDVI/NDWI no calculado: faltan COPERNICUS_CLIENT_ID y COPERNICUS_CLIENT_SECRET."
                )
            items.append(
                normalize_item(
                    external_id=item_id,
                    name=stored.get("product_name") or item_id,
                    institution=self.institution,
                    category=COLLECTIONS[collection]["category"],
                    period=item_date or "—",
                    data_format="STAC Item · COG/JP2",
                    records=1,
                    updated_at=utc_iso(parse_datetime(properties.get("updated") or properties.get("published"))),
                    size_bytes=stored.get("product_size"),
                    availability="metadatos y miniatura disponibles",
                    external_url=technical["enlace_item"],
                    requires_download=True,
                    variables=[b["nombre"] for b in band_assets][:24],
                    technical=technical,
                    warnings=warnings,
                )
            )
        warnings = []
        if not self._hub_configured():
            warnings.append(
                "La búsqueda STAC es real y no requiere credenciales. El cálculo de índices "
                "(NDVI/NDWI) y la descarga de bandas requieren Sentinel Hub configurado; "
                "no se generan valores simulados."
            )
        warnings.append(
            "El área cubierta corresponde a la huella del producto (gránulo); "
            "el AOI solicitado puede ser menor."
        )
        return {"items": items, "warnings": warnings}

    # ------------------------------------------------------------------
    # Importación selectiva
    # ------------------------------------------------------------------
    async def _fetch_item(self, external_id: str) -> tuple[str, dict[str, Any]]:
        last_error: Exception | None = None
        for collection in COLLECTIONS:
            try:
                payload = await self.client.request_json(
                    f"{self.base_url.rstrip('/')}/collections/{collection}/items/{quote(external_id, safe='')}",
                    cache_ttl=3600,
                )
                if isinstance(payload, dict) and payload.get("id"):
                    return collection, payload
            except SourceError as exc:
                last_error = exc
                continue
        raise SourceError(
            "No se encontró el producto Sentinel-2 en el catálogo STAC oficial",
            code="producto_no_encontrado",
            status_code=404,
            details={"error": str(last_error) if last_error else ""},
        )

    async def _hub_token_real(self) -> str:
        import httpx

        if not self._hub_configured():
            raise SourceError(
                "El procesamiento de índices requiere credenciales de Sentinel Hub",
                code="requiere_configuracion",
                requires_configuration=True,
                missing_config=self._hub_missing(),
            )
        from .base import validate_url

        validate_url(settings.sentinel_hub_token_url)
        async with httpx.AsyncClient(timeout=settings.datasource_timeout_seconds) as client:
            response = await client.post(
                settings.sentinel_hub_token_url,
                data={
                    "grant_type": "client_credentials",
                    "client_id": settings.copernicus_client_id,
                    "client_secret": settings.copernicus_client_secret,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
        if response.status_code >= 400:
            raise SourceError(
                "No fue posible autenticarse con Sentinel Hub; verifique las credenciales",
                code="credenciales_invalidas",
                status_code=502,
                requires_configuration=True,
                missing_config=[],
            )
        token = response.json().get("access_token")
        if not token:
            raise SourceError("Sentinel Hub no devolvió un token de acceso", code="credenciales_invalidas")
        return token

    async def _indices(
        self, collection: str, bbox: list[float], date_from: date, date_to: date
    ) -> tuple[bytes, dict[str, Any]]:
        import httpx
        from PIL import Image

        token = await self._hub_token_real()
        body = {
            "input": {
                "bounds": {"bbox": bbox, "properties": {"crs": "http://www.opengis.net/def/crs/EPSG/0/4326"}},
                "data": [
                    {
                        "type": collection,
                        "dataFilter": {
                            "timeRange": {
                                "from": f"{date_from.isoformat()}T00:00:00Z",
                                "to": f"{date_to.isoformat()}T23:59:59Z",
                            },
                            "maxCloudCoverage": 80,
                        },
                    }
                ],
            },
            "output": {
                "width": 512,
                "height": 512,
                "responses": [{"identifier": "default", "format": {"type": "image/png"}}],
            },
            "evalscript": EVALSCRIPT,
        }
        validate_url(settings.sentinel_hub_process_url)
        async with httpx.AsyncClient(timeout=max(60, settings.datasource_timeout_seconds)) as client:
            response = await client.post(
                settings.sentinel_hub_process_url,
                json=body,
                headers={"Authorization": f"Bearer {token}", "Accept": "image/png"},
            )
        if response.status_code >= 400:
            raise SourceError(
                f"Sentinel Hub no pudo procesar los índices (HTTP {response.status_code})",
                code="procesamiento_fallido",
                status_code=502,
                details={"body": response.text[:300]},
            )
        image = Image.open(io.BytesIO(response.content)).convert("RGB")
        pixels = list(image.getdata())
        ndvi_values = [((r / 127.5) - 1) for r, _g, b in pixels if b > 0]
        ndwi_values = [((g / 127.5) - 1) for _r, g, b in pixels if b > 0]
        stats = {
            "ndvi_medio": round(sum(ndvi_values) / len(ndvi_values), 4) if ndvi_values else None,
            "ndwi_medio": round(sum(ndwi_values) / len(ndwi_values), 4) if ndwi_values else None,
            "pixeles_validos": len(ndvi_values),
            "pixeles_totales": len(pixels),
            "ancho": image.width,
            "alto": image.height,
            "metodo": "Sentinel Hub Processing API · evalscript B03/B04/B08",
            "fecha_desde": date_from.isoformat(),
            "fecha_hasta": date_to.isoformat(),
        }
        return response.content, stats

    async def build_import(self, external_id: str, options: dict[str, Any] | None = None) -> ImportBundle:
        options = options or {}
        collection, item = await self._fetch_item(external_id)
        properties = item.get("properties") or {}
        assets = item.get("assets") or {}
        feature_bbox = item.get("bbox") or []
        item_date = parse_date((properties.get("datetime") or "")[:10])
        stored = properties.get("_private") or {}

        import_assets: list[ImportAsset] = [
            ImportAsset(
                filename=f"{external_id}_stac_item.json",
                data=json.dumps(item, ensure_ascii=False, indent=2).encode("utf-8"),
                kind="stac-item",
                mime_type="application/geo+json",
                external_url=next(
                    (link.get("href") for link in item.get("links", []) if link.get("rel") == "self"), ""
                ),
                metadata={"coleccion": collection},
            )
        ]

        thumbnail = (assets.get("thumbnail") or {}).get("href")
        if thumbnail:
            try:
                data, content_type, final_url = await self.client.request_bytes(
                    thumbnail, max_bytes=8 * 1024 * 1024
                )
                import_assets.append(
                    ImportAsset(
                        filename=f"{external_id}_miniatura.jpg",
                        data=data,
                        kind="preview",
                        mime_type=content_type or "image/jpeg",
                        external_url=final_url,
                        metadata={"tipo": "miniatura oficial del producto STAC"},
                    )
                )
            except SourceError:
                pass

        # Índices reales solo si Sentinel Hub está configurado.
        index_stats: dict[str, Any] = {
            "disponible": False,
            "requiere_configuracion": self._hub_missing(),
            "detalle": (
                "No se calculan NDVI/NDWI sin credenciales Sentinel Hub; "
                "no se generan valores sintéticos."
            ),
        }
        date_from = parse_date(options.get("date_from")) or item_date
        date_to = parse_date(options.get("date_to")) or item_date
        if self._hub_configured() and feature_bbox and date_from and date_to:
            try:
                png, stats = await self._indices(collection, list(feature_bbox), date_from, date_to)
                import_assets.append(
                    ImportAsset(
                        filename=f"{external_id}_ndvi_ndwi.png",
                        data=png,
                        kind="statistics",
                        mime_type="image/png",
                        metadata={"indices": stats},
                    )
                )
                index_stats = {"disponible": True, **stats}
                second_from = parse_date(options.get("date_from_2"))
                second_to = parse_date(options.get("date_to_2"))
                if second_from and second_to:
                    png2, stats2 = await self._indices(collection, list(feature_bbox), second_from, second_to)
                    import_assets.append(
                        ImportAsset(
                            filename=f"{external_id}_ndvi_ndwi_periodo2.png",
                            data=png2,
                            kind="statistics",
                            mime_type="image/png",
                            metadata={"indices": stats2},
                        )
                    )
                    index_stats["periodo_2"] = stats2
                    if stats.get("ndvi_medio") is not None and stats2.get("ndvi_medio") is not None:
                        index_stats["cambio_ndvi"] = round(stats2["ndvi_medio"] - stats["ndvi_medio"], 4)
                    if stats.get("ndwi_medio") is not None and stats2.get("ndwi_medio") is not None:
                        index_stats["cambio_ndwi"] = round(stats2["ndwi_medio"] - stats["ndwi_medio"], 4)
            except SourceError as exc:
                index_stats = {
                    "disponible": False,
                    "error": exc.message,
                    "requiere_configuracion": exc.missing_config,
                }

        technical = {
            "coleccion": collection,
            "item_id": external_id,
            "fecha_adquisicion": properties.get("datetime"),
            "nubosidad_pct": properties.get("eo:cloud_cover"),
            "resolucion_m": properties.get("gsd"),
            "bbox": feature_bbox,
            "area_huella_km2": round(bbox_area_km2(feature_bbox), 2) if len(feature_bbox) == 4 else None,
            "plataforma": properties.get("platform"),
            "nivel_producto": properties.get("product:type"),
            "nombre_producto": stored.get("product_name"),
            "peso_producto_bytes": stored.get("product_size"),
            "bandas": {
                key: {"href": value.get("href"), "type": value.get("type")}
                for key, value in assets.items()
                if key.startswith("B")
            },
            "indices": index_stats,
            "descarga_selectiva": True,
            "nota": (
                "No se descargaron las bandas completas. Para NDVI/NDWI se usa Sentinel Hub "
                "cuando está configurado; el producto completo permanece en Copernicus."
            ),
        }
        if not self._hub_configured():
            technical["variables_requeridas_procesamiento"] = self._hub_missing()

        return ImportBundle(
            external_id=external_id,
            name=stored.get("product_name") or external_id,
            assets=import_assets,
            description=(
                f"Producto Sentinel-2 {COLLECTIONS[collection]['level']} del {str(properties.get('datetime'))[:10]}. "
                f"Nubosidad {properties.get('eo:cloud_cover')} %. Se importaron metadatos STAC y "
                "miniatura oficial; los índices se calculan solo con Sentinel Hub configurado."
            ),
            category=COLLECTIONS[collection]["category"],
            coverage_period=str(properties.get("datetime"))[:10],
            data_format="STAC Item + miniatura" + (" + NDVI/NDWI" if index_stats.get("disponible") else ""),
            license=self.license,
            update_date=item_date,
            record_count=1,
            scope="satellite_product",
            metadata={
                "coleccion": collection,
                "plataforma": properties.get("platform"),
                "nubosidad_pct": properties.get("eo:cloud_cover"),
                "resolucion_m": properties.get("gsd"),
                "bbox": feature_bbox,
                "area_huella_km2": round(bbox_area_km2(feature_bbox), 2) if len(feature_bbox) == 4 else None,
                "institucion_referencia": self.institution,
                "indices": index_stats,
            },
            technical=technical,
            link_images=True,
        )
