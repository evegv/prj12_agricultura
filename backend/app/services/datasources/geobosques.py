"""Adaptador GeoBosques · MINAM.

Servicio oficial validado: Geoservidor de interoperabilidad de GeoBosques
(ArcGIS Server). Expone metadatos, leyendas, ``identify`` sobre capas ráster y
exportación de mapas PNG. No publica una API tabular REST de estadísticas por
ubigeo (las rutas ``ws/rest`` documentadas en el visor responden 404), por lo que
la consulta espacial se realiza con ``identify``/``export`` del propio servicio.
"""
from __future__ import annotations

import asyncio
import json
import math
import re
from datetime import date, datetime, timezone
from typing import Any

from app.core.config import settings

from .base import BaseAdapter, ImportAsset, ImportBundle, SourceError, normalize_item

SERVICE_LABELS = {
    "perdida_bosque_humedo_2001_2024": "Pérdida de bosque húmedo amazónico 2001–2024",
    "perdida_bosque_humedo_2001_2025": "Pérdida de bosque húmedo amazónico 2001–2025",
    "bosque_humedo": "Bosque húmedo amazónico",
    "bosque_seco_2021": "Bosque estacionalmente seco 2021",
    "perdida_bosque_seco_2019_2021": "Pérdida de bosque seco 2019–2021",
    "alertas_tempranas": "Alertas tempranas de deforestación",
    "caminos_detectados": "Caminos detectados en la amazonía",
    "mecanismo_pip": "Mecanismo de conservación PIP",
    "mecanismo_tdc": "Mecanismo de conservación TDC",
    "uso_cambio_uso": "Uso y cambio de uso del suelo",
}

#: Extensión continental del Perú usada solo cuando el usuario no define un AOI.
PERU_BBOX = [-81.5, -18.5, -68.5, 0.2]


def _humanize(service: str) -> str:
    base = service
    for prefix in ("perdida_bosque_humedo_", "bosque_humedo_", "alertas_tempranas_", "bosque_seco_"):
        if base.startswith(prefix):
            suffix = base[len(prefix) :]
            return f"{SERVICE_LABELS.get(prefix.rstrip('_'), prefix.replace('_', ' ').title())} {suffix}".strip()
    for key, label in SERVICE_LABELS.items():
        if base.startswith(key):
            suffix = base[len(key) :].strip("_")
            return f"{label} {suffix}".strip()
    return base.replace("_", " ").capitalize()


def _category(service: str) -> str:
    if service.startswith("perdida") or "perdida" in service:
        return "Pérdida de bosque"
    if service.startswith("alertas"):
        return "Alertas tempranas de deforestación"
    if service.startswith("bosque_seco"):
        return "Bosque estacionalmente seco"
    if service.startswith("bosque_humedo"):
        return "Cobertura boscosa"
    if service.startswith("caminos"):
        return "Vías y deforestación"
    if service.startswith("mecanismo"):
        return "Mecanismos de conservación"
    if service.startswith("uso_cambio"):
        return "Cambio de uso del suelo"
    return "Cobertura y uso del suelo"


def _years_from_layers(layers: list[dict]) -> list[int]:
    years: set[int] = set()
    for layer in layers:
        for match in re.findall(r"(?:19|20)\d{2}", str(layer.get("name", ""))):
            years.add(int(match))
    return sorted(years)


class GeoBosquesAdapter(BaseAdapter):
    code = "geobosques"
    name = "GeoBosques"
    institution = "Ministerio del Ambiente (MINAM) · Programa Nacional de Conservación de Bosques"
    category = "Cobertura y pérdida de bosque"
    description = (
        "Geoservidor oficial de GeoBosques: capas ráster de bosque húmedo, pérdida de bosque, "
        "alertas tempranas y bosque estacionalmente seco, con servicios WMS/ArcGIS de consulta."
    )
    docs_url = "https://geobosques.minam.gob.pe/geobosque/view/servicios.php"
    base_url = settings.geobosques_base_url
    license = "Datos abiertos del MINAM · Geobosques (ver términos de uso del portal)"

    async def _directory(self) -> list[str]:
        payload = await self.client.request_json(
            self.base_url.rstrip("/"), params={"f": "pjson"}, cache_ttl=3600
        )
        services: list[str] = []
        for entry in payload.get("services", []) or []:
            name = entry.get("name") or ""
            if entry.get("type") == "MapServer" and name.startswith("Interoperabilidad/"):
                services.append(name.split("/", 1)[1])
        if not services:
            raise SourceError("El geoservidor de GeoBosques no devolvió servicios disponibles")
        return sorted(services)

    async def _service_meta(self, service: str) -> dict[str, Any]:
        payload = await self.client.request_json(
            f"{self.base_url.rstrip('/')}/{service}/MapServer",
            params={"f": "json"},
            cache_ttl=3600,
        )
        if not isinstance(payload, dict) or "error" in payload:
            raise SourceError(
                f"GeoBosques no devolvió metadatos para el servicio {service}",
                details={"respuesta": payload if isinstance(payload, dict) else {}},
            )
        return payload

    async def _all_meta(self) -> list[tuple[str, dict[str, Any]]]:
        services = await self._directory()
        results = await asyncio.gather(
            *(self._service_meta(service) for service in services), return_exceptions=True
        )
        output: list[tuple[str, dict[str, Any]]] = []
        for service, meta in zip(services, results):
            if isinstance(meta, Exception):
                continue
            output.append((service, meta))
        if not output:
            raise SourceError("No fue posible leer los metadatos de las capas de GeoBosques")
        return output

    async def probe(self) -> dict[str, Any]:
        services = await self._directory()
        meta = await self._service_meta("bosque_humedo_2025")
        layers = meta.get("layers", [])
        return {
            "connected": True,
            "endpoint": self.base_url,
            "detail": (
                f"Geoservidor MINAM operativo: {len(services)} servicios de interoperabilidad, "
                f"{len(layers)} capas en el servicio de bosque húmedo 2025."
            ),
            "notes": [
                "Consulta espacial disponible por identify/export del servicio ArcGIS.",
                "No existe API tabular pública por ubigeo; se documenta como limitación.",
            ],
        }

    def _matches(self, service: str, meta: dict[str, Any], filters: dict[str, Any]) -> bool:
        text = " ".join(
            [service, _category(service), _humanize(service)]
            + [str(layer.get("name", "")) for layer in meta.get("layers", [])]
        ).lower()
        query = str(filters.get("q") or "").strip().lower()
        if query and query not in text:
            return False
        tipo = str(filters.get("tipo") or filters.get("type") or "").strip().lower()
        if tipo and tipo not in text:
            return False
        years = _years_from_layers(meta.get("layers", []))
        year_from = filters.get("year_from") or filters.get("anio_desde")
        year_to = filters.get("year_to") or filters.get("anio_hasta")
        if year_from and years and max(years) < int(year_from):
            return False
        if year_to and years and min(years) > int(year_to):
            return False
        category = str(filters.get("categoria") or "").strip().lower()
        if category and category not in _category(service).lower():
            return False
        return True

    async def catalog(self, filters: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        filters = filters or {}
        year_from = filters.get("year_from") or filters.get("anio_desde")
        year_to = filters.get("year_to") or filters.get("anio_hasta")
        if year_from and year_to and int(year_from) > int(year_to):
            raise SourceError("El año inicial no puede ser mayor que el año final", status_code=400)
        metas = await self._all_meta()
        items: list[dict[str, Any]] = []
        for service, meta in metas:
            if not self._matches(service, meta, filters):
                continue
            layers = meta.get("layers", [])
            years = _years_from_layers(layers)
            period = (
                f"{min(years)}–{max(years)}"
                if len(years) > 1
                else (str(years[0]) if years else "Serie histórica")
            )
            warnings: list[str] = []
            if filters.get("departamento") or filters.get("provincia") or filters.get("distrito"):
                warnings.append(
                    "El servicio público no expone estadísticas agregadas por ubigeo. "
                    "Los nombres de departamento/provincia/distrito se registran como contexto; "
                    "para obtener valores reales indique un punto o un AOI."
                )
            technical = {
                "servicio": service,
                "servicio_rest": f"{self.base_url.rstrip('/')}/{service}/MapServer",
                "wms": f"{self.base_url.rstrip('/')}/{service}/MapServer/WMSServer",
                "capabilities": meta.get("capabilities", ""),
                "capas": [
                    {"id": layer.get("id"), "nombre": layer.get("name"), "tipo": layer.get("type")}
                    for layer in layers
                ],
                "anios": years,
                "referencia_espacial": (meta.get("spatialReference") or {}).get("latestWkid"),
                "documento": meta.get("documentInfo", {}),
                "extension_declarada": meta.get("fullExtent"),
                "consulta_espacial": "identify",
            }
            items.append(
                normalize_item(
                    external_id=service,
                    name=_humanize(service),
                    institution=self.institution,
                    category=_category(service),
                    period=period,
                    data_format="ArcGIS MapServer / WMS · PNG",
                    records=len(layers),
                    updated_at=None,
                    size_bytes=None,
                    availability="disponible (servicio interoperable)",
                    external_url=f"{self.base_url.rstrip('/')}/{service}/MapServer",
                    requires_download=True,
                    variables=[str(layer.get("name")) for layer in layers],
                    technical=technical,
                    warnings=warnings,
                )
            )
        return items

    async def search(self, filters: dict[str, Any] | None = None) -> dict[str, Any]:
        filters = filters or {}
        items = await self.catalog(filters)
        warnings: list[str] = []
        lat = filters.get("lat") or filters.get("latitud")
        lon = filters.get("lon") or filters.get("longitud")
        if lat is not None and lon is not None:
            try:
                latitude, longitude = float(lat), float(lon)
            except (TypeError, ValueError) as exc:
                raise SourceError("Latitud/longitud inválidas", status_code=400) from exc
            if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
                raise SourceError("Latitud/longitud fuera de rango", status_code=400)
            # Solo se consultan las capas pertinentes para no multiplicar peticiones.
            subset = items[:6]
            identities = await asyncio.gather(
                *(self._identify(item["external_id"], latitude, longitude) for item in subset),
                return_exceptions=True,
            )
            for item, identity in zip(subset, identities):
                if isinstance(identity, Exception):
                    continue
                item["ficha_tecnica"]["muestra_espacial"] = {
                    "lat": latitude,
                    "lon": longitude,
                    "resultados": identity,
                }
                item["ficha_tecnica"]["consulta_real"] = "identify"
            warnings.append(
                f"Se consultaron {len(subset)} capas con identify en ({latitude}, {longitude}); "
                "los valores corresponden al píxel del servicio oficial."
            )
        else:
            warnings.append(
                "GeoBosques no ofrece un endpoint público de estadísticas por ubigeo. "
                "Indique latitud/longitud para obtener valores reales del píxel o importe la capa como imagen."
            )
        return {"items": items, "warnings": warnings}

    async def _identify(self, service: str, lat: float, lon: float) -> list[dict[str, Any]]:
        delta = 0.02
        payload = await self.client.request_json(
            f"{self.base_url.rstrip('/')}/{service}/MapServer/identify",
            params={
                "geometry": json.dumps({"x": lon, "y": lat}),
                "geometryType": "esriGeometryPoint",
                "sr": "4326",
                "layers": "all",
                "tolerance": "2",
                "mapExtent": f"{lon - delta},{lat - delta},{lon + delta},{lat + delta}",
                "imageDisplay": "600,600,96",
                "returnGeometry": "false",
                "f": "json",
            },
            cache_ttl=600,
        )
        results = []
        for entry in (payload or {}).get("results", []) or []:
            attributes = entry.get("attributes") or {}
            if not attributes:
                continue
            results.append(
                {
                    "capa": entry.get("layerName"),
                    "valores": attributes,
                }
            )
        return results

    async def build_import(self, external_id: str, options: dict[str, Any] | None = None) -> ImportBundle:
        options = options or {}
        meta = await self._service_meta(external_id)
        layers = meta.get("layers", [])
        if not layers:
            raise SourceError(f"El servicio {external_id} no contiene capas", status_code=400)

        bbox = options.get("bbox")
        if bbox is not None:
            if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
                raise SourceError("El AOI debe tener cuatro coordenadas [minx,miny,maxx,maxy]", status_code=400)
            area = [float(v) for v in bbox]
        else:
            try:
                lat = float(options.get("lat"))
                lon = float(options.get("lon"))
                area_ha = float(options.get("area_ha") or 2500)
                side_m = max(500.0, (area_ha * 10000.0) ** 0.5)
                dlat = side_m / 111_320.0
                dlon = side_m / (111_320.0 * max(0.2, abs(math.cos(math.radians(lat)))))
                area = [lon - dlon / 2, lat - dlat / 2, lon + dlon / 2, lat + dlat / 2]
            except (TypeError, ValueError):
                area = PERU_BBOX

        if not (-18.6 <= area[1] <= 0.5 and -82 <= area[0] <= -68):
            raise SourceError("El AOI debe estar dentro del territorio peruano", status_code=400)

        png, content_type, final_url = await self.client.request_bytes(
            f"{self.base_url.rstrip('/')}/{external_id}/MapServer/export",
            params={
                "bbox": ",".join(str(round(v, 6)) for v in area),
                "bboxSR": "4326",
                "imageSR": "4326",
                "size": "1024,1024",
                "format": "png32",
                "transparent": "true",
                "f": "image",
            },
            max_bytes=settings.datasource_max_download_mb * 1024 * 1024,
        )
        if not png.startswith(b"\x89PNG"):
            raise SourceError("GeoBosques no devolvió una imagen PNG válida")

        legend = await self.client.request_json(
            f"{self.base_url.rstrip('/')}/{external_id}/MapServer/legend",
            params={"f": "json"},
            cache_ttl=3600,
        )
        centroid = [(area[0] + area[2]) / 2, (area[1] + area[3]) / 2]
        identify = await self._identify(external_id, centroid[1], centroid[0])

        years = _years_from_layers(layers)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        assets = [
            ImportAsset(
                filename=f"{external_id}_{stamp}.png",
                data=png,
                kind="image",
                mime_type=content_type or "image/png",
                external_url=final_url,
                metadata={
                    "bbox": area,
                    "crs": "EPSG:4326",
                    "resolucion_px": 1024,
                    "origen": "export PNG del servicio ArcGIS oficial",
                },
            ),
            ImportAsset(
                filename=f"{external_id}_metadatos.json",
                data=json.dumps(meta, ensure_ascii=False, indent=2).encode("utf-8"),
                kind="metadata",
                mime_type="application/json",
                external_url=f"{self.base_url.rstrip('/')}/{external_id}/MapServer?f=json",
                metadata={"tipo": "metadatos del servicio"},
            ),
            ImportAsset(
                filename=f"{external_id}_leyenda.json",
                data=json.dumps(legend, ensure_ascii=False, indent=2).encode("utf-8"),
                kind="metadata",
                mime_type="application/json",
                external_url=f"{self.base_url.rstrip('/')}/{external_id}/MapServer/legend?f=json",
                metadata={"tipo": "leyenda oficial"},
            ),
            ImportAsset(
                filename=f"{external_id}_identify.json",
                data=json.dumps(
                    {"consulta": {"lat": centroid[1], "lon": centroid[0]}, "resultados": identify},
                    ensure_ascii=False,
                    indent=2,
                ).encode("utf-8"),
                kind="statistics",
                mime_type="application/json",
                metadata={"tipo": "valores identify del píxel central"},
            ),
        ]

        return ImportBundle(
            external_id=external_id,
            name=_humanize(external_id),
            assets=assets,
            description=(
                f"Capa oficial de GeoBosques exportada como imagen PNG y metadatos. "
                f"Servicio {external_id}; {len(layers)} capas; AOI {area}."
            ),
            category=_category(external_id),
            coverage_period=f"{min(years)}–{max(years)}" if years else "Serie histórica",
            data_format="PNG + JSON (ArcGIS MapServer)",
            license=self.license,
            update_date=date(max(years), 12, 31) if years else None,
            record_count=len(layers),
            scope="environmental_layer",
            metadata={
                "servicio": external_id,
                "capas": [layer.get("name") for layer in layers],
                "bbox": area,
                "institucion_referencia": self.institution,
                "consulta_espacial": {"lat": centroid[1], "lon": centroid[0]},
            },
            technical={
                "endpoint": f"{self.base_url.rstrip('/')}/{external_id}/MapServer",
                "capabilities": meta.get("capabilities", ""),
                "anios": years,
                "identify": identify,
                "limitacion": (
                    "El servicio no publica estadísticas tabulares por ubigeo; "
                    "se importa la representación cartográfica oficial y los valores identify."
                ),
            },
            link_images=True,
        )
