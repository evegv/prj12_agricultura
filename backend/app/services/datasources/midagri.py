"""Adaptador MIDAGRI · Portal Nacional de Datos Abiertos (CKAN).

Servicio oficial validado: API CKAN de la Plataforma Nacional de Datos Abiertos
(``/api/3/action``). Los paquetes cuyo título institucional corresponde al
Ministerio de Desarrollo Agrario y Riego se exponen como catálogo oficial.

Los datos de MIDAGRI publicados son estadísticas agregadas (campañas, regiones,
cultivos asegurados, producción sectorial). Nunca se presentan como registros de
productores o parcelas individuales.
"""
from __future__ import annotations

import asyncio
import json
from datetime import date
from typing import Any

from app.core.config import settings

from .base import BaseAdapter, ImportAsset, ImportBundle, SourceError, normalize_item
from .tabular import parse_ckan_date, parse_period, parse_size, parse_table

OFFICIAL_SLUG = "ministerio-de-desarrollo-agrario-y-riego"
PACKAGE_PREFIX = "midagri-"

CATEGORY_RULES = (
    ("ganader", "Ganadería"),
    ("agroindustrial", "Agroindustria"),
    ("seguro", "Seguro agrícola"),
    ("suelo", "Suelos y territorio"),
    ("presupuesto", "Gestión institucional"),
    ("vbp", "Producción agropecuaria"),
    ("calendario", "Calendario agrícola"),
    ("insumo", "Insumos y servicios agropecuarios"),
    ("norma", "Marco normativo"),
    ("especialista", "Registro institucional"),
)

DATA_FORMATS = {"csv", "xlsx", "xls", "json", "txt", "ods"}


def _category(title: str) -> str:
    lowered = title.lower()
    for key, value in CATEGORY_RULES:
        if key in lowered:
            return value
    return "Estadísticas agrarias"


def _format_label(resources: list[dict]) -> str:
    formats: list[str] = []
    for resource in resources:
        fmt = str(resource.get("format") or "").strip().lower().lstrip(".")
        if not fmt:
            url = str(resource.get("url") or "")
            fmt = url.rsplit(".", 1)[-1].lower() if "." in url else ""
        if fmt in {"cvs"}:
            fmt = "csv"
        if fmt and fmt.upper() not in formats:
            formats.append(fmt.upper())
    return " · ".join(formats) if formats else "—"


def _is_data_resource(resource: dict) -> bool:
    fmt = str(resource.get("format") or "").lower().lstrip(".")
    name = str(resource.get("name") or "").lower()
    if "diccionario" in name or "metadato" in name:
        return False
    if fmt in {"cvs"}:
        fmt = "csv"
    if fmt in DATA_FORMATS:
        return True
    url = str(resource.get("url") or "").lower()
    return any(url.endswith(ext) for ext in (".csv", ".xlsx", ".xls", ".json", ".ods"))


class MidagriAdapter(BaseAdapter):
    code = "midagri"
    name = "MIDAGRI"
    institution = "Ministerio de Desarrollo Agrario y Riego (MIDAGRI)"
    category = "Estadísticas agrarias y producción"
    description = (
        "Catálogo oficial de datos abiertos del MIDAGRI (Plataforma Nacional de Datos Abiertos, CKAN). "
        "Incluye producción sectorial, campañas agrícolas, seguro agrícola, ganadería y agroindustria; "
        "la importación descarga y valida el CSV/XLSX original."
    )
    docs_url = "https://www.datosabiertos.gob.pe/group/ministerio-de-desarrollo-agrario-y-riego"
    base_url = settings.midagri_ckan_url
    license = "Datos abiertos del Estado peruano · licencia ODC-BY / términos del portal"

    def _api(self, action: str) -> str:
        return f"{self.base_url.rstrip('/')}/{action}"

    async def _package_list(self) -> list[str]:
        payload = await self.client.request_json(
            self._api("package_list"), cache_ttl=21600
        )
        names = payload.get("result", []) if isinstance(payload, dict) else []
        if not names:
            raise SourceError("El portal CKAN de datos abiertos no devolvió datasets")
        return names

    async def _package_show(self, name: str) -> dict[str, Any]:
        payload = await self.client.request_json(
            self._api("package_show"), params={"id": name}, cache_ttl=21600
        )
        result = payload.get("result") if isinstance(payload, dict) else None
        if isinstance(result, list):
            result = result[0] if result else None
        if not isinstance(result, dict):
            raise SourceError(f"No fue posible leer el dataset oficial {name}", status_code=404)
        return result

    def _official_names(self, names: list[str]) -> list[str]:
        output = []
        for name in names:
            lowered = name.lower()
            if lowered.startswith(PACKAGE_PREFIX) or OFFICIAL_SLUG in lowered:
                output.append(name)
        return sorted(set(output))

    async def probe(self) -> dict[str, Any]:
        names = await self._package_list()
        official = self._official_names(names)
        # Verificación real de contenido: se lee el paquete institucional MIDAGRI-02.
        sample = next((name for name in official if name.startswith("midagri-02")), None)
        detail = f"CKAN operativo: {len(names)} datasets publicados, {len(official)} asociados al MIDAGRI."
        if sample:
            package = await self._package_show(sample)
            detail += f" Paquete verificado: {package.get('title', sample)[:120]}."
        return {
            "connected": True,
            "endpoint": self._api("package_list"),
            "detail": detail,
            "notes": [
                "Los datos publicados son agregados (campañas, regiones, cultivos); no son registros de productores.",
                "La importación descarga el recurso CSV/XLSX oficial y valida columnas y conteo real.",
            ],
        }

    async def catalog(self, filters: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        filters = filters or {}
        names = self._official_names(await self._package_list())
        prefix = str(filters.get("dataset_code") or filters.get("codigo") or "").strip().lower()
        if prefix:
            names = [name for name in names if name.startswith(prefix)]
        # El catálogo MIDAGRI es acotado; se leen solo esos paquetes.
        packages = await asyncio.gather(*(self._package_show(name) for name in names), return_exceptions=True)
        items: list[dict[str, Any]] = []
        for name, package in zip(names, packages):
            if isinstance(package, Exception):
                continue
            title = str(package.get("title") or name)
            resources = package.get("resources") or []
            data_resources = [resource for resource in resources if _is_data_resource(resource)]
            if not data_resources:
                continue
            searchable = " ".join(
                [title, str(package.get("notes") or "")]
                + [str(resource.get("name") or "") for resource in resources]
            ).lower()
            q = str(filters.get("q") or "").strip().lower()
            if q and q not in searchable:
                continue
            cultivo = str(filters.get("cultivo") or filters.get("crop") or "").strip().lower()
            if cultivo and cultivo not in searchable:
                continue
            departamento = str(filters.get("departamento") or "").strip().lower()
            if departamento and departamento not in searchable:
                continue
            periodo = parse_period(title, *[str(r.get("name") or "") for r in resources])
            year = filters.get("anio") or filters.get("year")
            if year and str(year) not in periodo:
                continue
            year_from = filters.get("year_from") or filters.get("anio_desde")
            year_to = filters.get("year_to") or filters.get("anio_hasta")
            years = [int(y) for y in periodo.replace("–", " ").split() if y.isdigit()]
            if year_from and years and max(years) < int(year_from):
                continue
            if year_to and years and min(years) > int(year_to):
                continue
            formato = str(filters.get("formato") or "").strip().upper()
            label = _format_label(data_resources)
            if formato and formato not in label:
                continue
            total_size = sum(parse_size(resource.get("size")) or 0 for resource in data_resources) or None
            warnings = [
                "Estadística agregada: no representa productores ni parcelas individuales.",
                "El número de registros se conoce recién al importar y validar el archivo oficial.",
            ]
            if cultivo:
                warnings.append(
                    "El filtro por cultivo se aplica a metadatos del catálogo; "
                    "para filtrar filas reales use la vista previa del dataset importado."
                )
            items.append(
                normalize_item(
                    external_id=name,
                    name=title,
                    institution=self.institution,
                    category=_category(title),
                    period=periodo,
                    data_format=label,
                    records=None,
                    updated_at=str(parse_ckan_date(package.get("metadata_modified")) or package.get("metadata_modified") or ""),
                    size_bytes=total_size,
                    availability="disponible en datos abiertos",
                    external_url=package.get("url") or f"https://www.datosabiertos.gob.pe/dataset/{name}",
                    requires_download=True,
                    variables=[
                        str(resource.get("name"))
                        for resource in data_resources[:10]
                        if resource.get("name")
                    ],
                    technical={
                        "paquete_ckan": name,
                        "titulo": title,
                        "descripcion": package.get("notes", ""),
                        "licencia": package.get("license_title") or package.get("license_id") or "",
                        "metadatos_creados": package.get("metadata_created"),
                        "metadatos_modificados": package.get("metadata_modified"),
                        "organizacion": package.get("organization"),
                        "etiquetas": [tag.get("name") for tag in package.get("tags", []) if isinstance(tag, dict)],
                        "recursos": [
                            {
                                "id": resource.get("id"),
                                "nombre": resource.get("name"),
                                "formato": resource.get("format"),
                                "tamano": resource.get("size"),
                                "modificado": resource.get("last_modified"),
                                "url": resource.get("url"),
                                "es_dato": _is_data_resource(resource),
                            }
                            for resource in resources
                        ],
                        "alcance": "estadistica_agregada_nacional_o_regional",
                        "limitacion": "No representa registros individuales de productores ni parcelas.",
                    },
                    warnings=warnings,
                )
            )
        return items

    async def search(self, filters: dict[str, Any] | None = None) -> dict[str, Any]:
        filters = filters or {}
        items = await self.catalog(filters)
        warnings = [
            "MIDAGRI publica estadísticas agregadas; no se presentan como verdad de campo a nivel de parcela.",
            "El catálogo se consulta en CKAN; el conteo de registros y las columnas se validan al importar.",
        ]
        if filters.get("departamento") and not any(
            str(filters["departamento"]).lower() in item["ficha_tecnica"].get("descripcion", "").lower()
            or str(filters["departamento"]).lower() in item["nombre"].lower()
            for item in items
        ):
            warnings.append(
                "El departamento indicado no aparece en los metadatos del catálogo; "
                "podrá filtrarse en la vista previa del dataset importado si la columna existe."
            )
        return {"items": items, "warnings": warnings}

    def _choose_resource(self, package: dict[str, Any], options: dict[str, Any]) -> dict[str, Any]:
        resources = [r for r in package.get("resources", []) if _is_data_resource(r)]
        if not resources:
            raise SourceError("El dataset MIDAGRI no tiene recursos CSV/XLSX importables", status_code=422)
        requested = str(options.get("resource_id") or "").strip()
        if requested:
            for resource in resources:
                if str(resource.get("id")) == requested:
                    return resource
            raise SourceError("El recurso solicitado no pertenece al dataset oficial", status_code=400)
        def score(resource: dict) -> tuple[int, int]:
            fmt = str(resource.get("format") or "").lower()
            url = str(resource.get("url") or "").lower()
            is_csv = fmt in {"csv", "cvs"} or url.endswith(".csv")
            is_xlsx = fmt in {"xlsx", "xls"} or url.endswith((".xlsx", ".xls"))
            return (2 if is_csv else 1 if is_xlsx else 0, parse_size(resource.get("size")) or 0)
        return sorted(resources, key=score, reverse=True)[0]

    async def build_import(self, external_id: str, options: dict[str, Any] | None = None) -> ImportBundle:
        options = options or {}
        package = await self._package_show(external_id)
        resource = self._choose_resource(package, options)
        url = resource.get("url")
        if not url:
            raise SourceError("El recurso oficial no tiene URL de descarga", status_code=422)
        data, content_type, final_url = await self.client.request_bytes(
            url, max_bytes=settings.datasource_max_download_mb * 1024 * 1024
        )
        filename = str(resource.get("name") or f"{external_id}.csv")
        declared = str(resource.get("format") or "")
        try:
            parsed = parse_table(data, filename, declared)
        except Exception as exc:  # noqa: BLE001 - el archivo se conserva aunque no se pueda tabular
            parsed = {
                "format": declared.lower() or "desconocido",
                "record_count": 0,
                "columns": [],
                "sample": [],
                "parse_error": f"{type(exc).__name__}: {exc}",
            }
        title = str(package.get("title") or external_id)
        periodo = parse_period(title, *[str(r.get("name") or "") for r in package.get("resources", [])])
        update = parse_ckan_date(package.get("metadata_modified"))
        fmt = parsed.get("format", "csv")
        extension = fmt if fmt in {"csv", "xlsx", "xls", "json"} else "csv"
        safe_stem = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in external_id)[:80]

        assets = [
            ImportAsset(
                filename=f"{safe_stem}.{extension}",
                data=data,
                kind="data",
                mime_type=content_type or "application/octet-stream",
                external_url=final_url,
                metadata={
                    "recurso_id": resource.get("id"),
                    "recurso_nombre": resource.get("name"),
                    "formato_declarado": declared,
                    "formato_detectado": fmt,
                    "tamano_declarado": resource.get("size"),
                    "modificado": resource.get("last_modified"),
                },
            ),
            ImportAsset(
                filename=f"{safe_stem}_metadatos_ckan.json",
                data=json.dumps(package, ensure_ascii=False, indent=2).encode("utf-8"),
                kind="metadata",
                mime_type="application/json",
                external_url=package.get("url") or "",
                metadata={"tipo": "paquete CKAN original"},
            ),
            ImportAsset(
                filename=f"{safe_stem}_resumen.json",
                data=json.dumps(
                    {
                        "registros": parsed.get("record_count"),
                        "columnas": parsed.get("columns"),
                        "muestra": parsed.get("sample"),
                        "hoja": parsed.get("sheet"),
                        "formato": fmt,
                        "error_lectura": parsed.get("parse_error"),
                    },
                    ensure_ascii=False,
                    indent=2,
                ).encode("utf-8"),
                kind="statistics",
                mime_type="application/json",
                metadata={"tipo": "resumen y muestra de la tabla oficial"},
            ),
        ]
        return ImportBundle(
            external_id=external_id,
            name=title,
            assets=assets,
            description=(
                f"Recurso oficial «{resource.get('name') or external_id}» del paquete CKAN {external_id}. "
                "Estadística agregada del MIDAGRI; no representa productores ni parcelas individuales."
            ),
            category=_category(title),
            coverage_period=periodo,
            data_format=(fmt or "csv").upper(),
            license=package.get("license_title") or self.license,
            update_date=update,
            record_count=parsed.get("record_count"),
            scope="national_statistics",
            metadata={
                "paquete_ckan": external_id,
                "recurso_id": resource.get("id"),
                "recurso_nombre": resource.get("name"),
                "columnas": parsed.get("columns", []),
                "muestra": parsed.get("sample", []),
                "hoja": parsed.get("sheet"),
                "formato_detectado": fmt,
                "alcance": "estadistica_agregada",
                "advertencia": "No representa registros individuales de productores ni parcelas.",
                "institucion_referencia": self.institution,
            },
            technical={
                "endpoint_ckan": self._api("package_show"),
                "url_recurso": final_url,
                "formato_declarado": declared,
                "formato_detectado": fmt,
                "registros": parsed.get("record_count"),
                "columnas": parsed.get("columns", []),
                "encoding": parsed.get("encoding"),
                "separador": parsed.get("separator"),
                "error_lectura": parsed.get("parse_error"),
            },
            link_images=False,
        )
