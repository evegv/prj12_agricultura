"""Persistencia, deduplicación e integración de fuentes oficiales (PRJ-12)."""
from __future__ import annotations

import hashlib
import re
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models_images import ImageDataset
from app.models_sources import (
    DataSource,
    DatasetAsset,
    DatasetImportLog,
    ImportedDataset,
)
from app.services import image_ingest

from .base import ImportBundle

SOURCE_ORIGINS = {
    "geobosques": "real:geobosques",
    "sentinel-2": "real:sentinel2",
    "midagri": "real:midagri",
}

IMAGE_CODE_PREFIX = {"geobosques": "GB", "sentinel-2": "S2", "midagri": "MID"}


def storage_root() -> Path:
    root = settings.datasources_dir
    root.mkdir(parents=True, exist_ok=True)
    return root


def safe_slug(value: str, limit: int = 80) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", value or "archivo").strip("._")
    return (cleaned or "archivo")[:limit]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _public_url(path: Path) -> str:
    try:
        relative = path.relative_to(settings.uploads_dir)
        return f"/uploads/{relative.as_posix()}"
    except ValueError:
        return ""


def unique_dataset_code(db: Session, source_code: str) -> str:
    prefix = {
        "geobosques": "GB",
        "sentinel-2": "S2",
        "midagri": "MID",
    }.get(source_code, "DS")
    for _ in range(20):
        code = f"{prefix}-{datetime.now(timezone.utc):%Y%m%d}-{uuid.uuid4().hex[:6].upper()}"
        exists = db.execute(select(ImportedDataset.id).where(ImportedDataset.code == code)).first()
        if not exists:
            return code
    raise RuntimeError("No fue posible generar un código único de dataset")


def unique_image_code(db: Session, source_code: str) -> str:
    prefix = IMAGE_CODE_PREFIX.get(source_code, "DS")
    for _ in range(20):
        code = f"{prefix}-{datetime.now(timezone.utc):%Y%m%d}-{uuid.uuid4().hex[:5].upper()}"
        exists = db.execute(select(ImageDataset.id).where(ImageDataset.code == code)).first()
        if not exists:
            return code
    raise RuntimeError("No fue posible generar un código único de dataset de imágenes")


def ensure_sources(db: Session) -> int:
    """Registra/actualiza las tres fuentes oficiales sin sobrescribir su estado real."""
    from . import ADAPTERS

    created = 0
    for adapter in ADAPTERS.values():
        card = adapter.source_card()
        row = db.execute(select(DataSource).where(DataSource.code == adapter.code)).scalar_one_or_none()
        if row is None:
            row = DataSource(
                code=adapter.code,
                name=adapter.name,
                institution=adapter.institution,
                category=adapter.category,
                source_type="oficial",
                description=adapter.description,
                base_url=adapter.base_url,
                docs_url=adapter.docs_url,
                license=adapter.license,
                requires_credentials=bool(card.get("requires_credentials", False)),
                status="sin_verificar",
                status_detail="Aún no se ha validado la conexión con el servicio oficial.",
                config={"processing_requires_credentials": card.get("processing_requires_credentials", False)},
            )
            db.add(row)
            created += 1
        else:
            row.name = adapter.name
            row.institution = adapter.institution
            row.category = adapter.category
            row.description = adapter.description
            row.base_url = adapter.base_url
            row.docs_url = adapter.docs_url
            row.license = adapter.license
            row.requires_credentials = bool(card.get("requires_credentials", False))
            row.config = {**(row.config or {}), "processing_requires_credentials": card.get("processing_requires_credentials", False)}
    if created:
        db.commit()
    else:
        db.commit()
    return created


def serialize_source(row: DataSource) -> dict[str, Any]:
    return {
        "id": row.id,
        "code": row.code,
        "name": row.name,
        "institution": row.institution,
        "category": row.category,
        "source_type": row.source_type,
        "description": row.description,
        "base_url": row.base_url,
        "docs_url": row.docs_url,
        "license": row.license,
        "requires_credentials": row.requires_credentials,
        "status": row.status,
        "status_label": {
            "conectado": "Conectado",
            "sin_verificar": "Sin verificar",
            "requiere_configuracion": "Requiere configuración",
            "error": "Error de conexión",
        }.get(row.status, row.status),
        "status_detail": row.status_detail,
        "last_checked_at": _iso(row.last_checked_at),
        "last_success_at": _iso(row.last_success_at),
        "last_latency_ms": row.last_latency_ms,
        "config": row.config or {},
    }


def serialize_asset(asset: DatasetAsset) -> dict[str, Any]:
    return {
        "id": asset.id,
        "kind": asset.kind,
        "filename": asset.filename,
        "stored_path": asset.stored_path,
        "public_url": asset.public_url,
        "sha256": asset.sha256,
        "size_bytes": asset.size_bytes,
        "mime_type": asset.mime_type,
        "external_url": asset.external_url,
        "metadata": asset.asset_metadata or {},
    }


def serialize_dataset(dataset: ImportedDataset, *, include_assets: bool = True) -> dict[str, Any]:
    data = {
        "id": dataset.id,
        "code": dataset.code,
        "name": dataset.name,
        "description": dataset.description,
        "source_id": dataset.source_id,
        "source_code": dataset.source.code if dataset.source else None,
        "source_name": dataset.source.name if dataset.source else None,
        "external_id": dataset.external_id,
        "origin": dataset.origin,
        "origin_label": {
            "real:geobosques": "Real · GeoBosques",
            "real:sentinel2": "Real · Sentinel-2",
            "real:midagri": "Real · MIDAGRI",
            "synthetic": "Sintético",
            "manual": "Manual",
        }.get(dataset.origin, dataset.origin),
        "source_type": dataset.source_type,
        "is_real": dataset.origin.startswith("real:"),
        "institution": dataset.institution,
        "category": dataset.category,
        "coverage_period": dataset.coverage_period,
        "data_format": dataset.data_format,
        "record_count": dataset.record_count,
        "size_bytes": dataset.size_bytes,
        "update_date": dataset.update_date.isoformat() if dataset.update_date else None,
        "acquired_at": _iso(dataset.acquired_at),
        "license": dataset.license,
        "sha256": dataset.sha256,
        "storage_path": dataset.storage_path,
        "scope": dataset.scope,
        "metadata": dataset.dataset_metadata or {},
        "technical_details": dataset.technical_details or {},
        "image_dataset_id": dataset.image_dataset_id,
        "created_by": dataset.created_by,
        "created_at": _iso(dataset.created_at),
        "updated_at": _iso(dataset.updated_at),
    }
    if include_assets:
        data["assets"] = [serialize_asset(asset) for asset in dataset.assets]
    return data


def serialize_log(log: DatasetImportLog) -> dict[str, Any]:
    return {
        "id": log.id,
        "dataset_id": log.dataset_id,
        "source_id": log.source_id,
        "external_id": log.external_id,
        "action": log.action,
        "status": log.status,
        "records_imported": log.records_imported,
        "records_skipped": log.records_skipped,
        "duplicates": log.duplicates,
        "detail": log.detail,
        "request_payload": log.request_payload or {},
        "response_summary": log.response_summary or {},
        "started_at": _iso(log.started_at),
        "finished_at": _iso(log.finished_at),
        "duration_ms": log.duration_ms,
        "user_id": log.user_id,
        "ip_address": log.ip_address,
        "created_at": _iso(log.created_at),
    }


def _link_images(
    db: Session,
    source: DataSource,
    bundle: ImportBundle,
    imported: ImportedDataset,
    assets: list[tuple[DatasetAsset, bytes]],
    user_id: int | None,
) -> tuple[int | None, list[dict[str, Any]]]:
    results: list[dict[str, Any]] = []
    candidates = [
        (asset, data)
        for asset, data in assets
        if (asset.mime_type or "").startswith("image/") or asset.kind in {"image", "preview", "statistics"}
    ]
    valid = []
    for asset, data in candidates:
        inspection = image_ingest.inspect_image(data, asset.filename)
        if inspection.get("ok"):
            valid.append((asset, data))
    if not valid:
        return None, results

    image_dataset = ImageDataset(
        code=unique_image_code(db, source.code),
        name=bundle.name[:160],
        source=f"{source.name} · {source.institution}",
        institution=source.institution[:160],
        download_date=date.today(),
        description=bundle.description,
        thematic_category=bundle.category[:80],
        license=(bundle.license or source.license)[:500],
        license_url=source.docs_url[:250],
        version="1.0",
        declared_format=bundle.data_format[:40],
        coverage_period=bundle.coverage_period[:80],
        source_type="real",
        origin=bundle.metadata.get("origen_dataset") or _origin_for(source.code),
        notes=(
            f"Importado desde {source.name} ({source.institution}). "
            f"Dataset de origen: {imported.code} · ID original: {bundle.external_id}. "
            "Los archivos conservan su referencia institucional y su SHA-256."
        ),
        owner_id=user_id,
    )
    db.add(image_dataset)
    db.flush()
    for asset, data in valid:
        result = image_ingest.register_image(
            db, image_dataset, asset.filename, data, user_id, source=f"{source.name} · {bundle.external_id}"
        )
        results.append({**result, "asset_kind": asset.kind})
    imported.image_dataset_id = image_dataset.id
    db.commit()
    return image_dataset.id, results


def _origin_for(source_code: str) -> str:
    return SOURCE_ORIGINS.get(source_code, "manual")


def persist_bundle(
    db: Session,
    source: DataSource,
    bundle: ImportBundle,
    *,
    user_id: int | None,
    ip_address: str | None,
    options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Guarda el paquete y devuelve el resultado; detecta duplicados por SHA-256."""
    started = utcnow()
    if not bundle.assets:
        raise ValueError("La importación no contiene activos")
    total_bytes = sum(len(asset.data) for asset in bundle.assets)
    max_total = settings.datasource_max_download_mb * 1024 * 1024 * 4
    if total_bytes > max_total:
        raise ValueError("La importación excede el tamaño máximo permitido por operación")

    primary = next(
        (asset for asset in bundle.assets if asset.kind in {"data", "image", "stac-item"}),
        bundle.assets[0],
    )
    digest = sha256_bytes(primary.data)
    duplicate = db.execute(
        select(ImportedDataset).where(ImportedDataset.sha256 == digest)
    ).scalars().first()
    if duplicate is not None:
        log = DatasetImportLog(
            dataset_id=duplicate.id,
            source_id=source.id,
            external_id=bundle.external_id,
            action="import",
            status="duplicado",
            records_imported=0,
            duplicates=1,
            detail=(
                f"El SHA-256 {digest[:16]}… ya existe en el dataset {duplicate.code}. "
                "No se duplicó el archivo ni se creó un nuevo registro."
            ),
            request_payload=options or {},
            response_summary={"sha256": digest, "dataset_existente": duplicate.code},
            started_at=started,
            finished_at=utcnow(),
            duration_ms=int((utcnow() - started).total_seconds() * 1000),
            user_id=user_id,
            ip_address=ip_address,
        )
        db.add(log)
        db.commit()
        return {
            "external_id": bundle.external_id,
            "status": "duplicado",
            "dataset_id": duplicate.id,
            "code": duplicate.code,
            "sha256": digest,
            "detail": log.detail,
            "assets": [],
            "image_dataset_id": duplicate.image_dataset_id,
            "record_count": duplicate.record_count,
        }

    code = unique_dataset_code(db, source.code)
    imported = ImportedDataset(
        code=code,
        name=bundle.name[:300],
        description=bundle.description,
        source_id=source.id,
        external_id=bundle.external_id[:400],
        origin=_origin_for(source.code),
        source_type="real",
        institution=source.institution[:200],
        category=bundle.category[:120],
        coverage_period=bundle.coverage_period[:120],
        data_format=bundle.data_format[:60],
        record_count=bundle.record_count,
        update_date=bundle.update_date,
        acquired_at=started,
        license=(bundle.license or source.license)[:300],
        sha256=digest,
        scope=bundle.scope,
        dataset_metadata=bundle.metadata,
        technical_details=bundle.technical,
        created_by=user_id,
    )
    db.add(imported)
    db.flush()

    destination = storage_root() / safe_slug(source.code, 40) / code
    destination.mkdir(parents=True, exist_ok=True)
    stored: list[tuple[DatasetAsset, bytes]] = []
    for asset in bundle.assets:
        filename = safe_slug(asset.filename, 150)
        target = destination / filename
        if target.exists():
            target = destination / f"{uuid.uuid4().hex[:4]}_{filename}"
        target.write_bytes(asset.data)
        row = DatasetAsset(
            dataset_id=imported.id,
            kind=asset.kind,
            filename=target.name,
            stored_path=str(target),
            public_url=_public_url(target),
            sha256=asset.sha256,
            size_bytes=len(asset.data),
            mime_type=asset.mime_type,
            external_url=asset.external_url[:1000],
            asset_metadata=asset.metadata,
        )
        db.add(row)
        stored.append((row, asset.data))
    db.flush()

    imported.size_bytes = sum(asset.size_bytes for asset, _ in stored)
    imported.storage_path = str(destination)
    db.commit()
    db.refresh(imported)

    image_dataset_id, image_results = (
        _link_images(db, source, bundle, imported, stored, user_id) if bundle.link_images else (None, [])
    )
    db.refresh(imported)

    log = DatasetImportLog(
        dataset_id=imported.id,
        source_id=source.id,
        external_id=bundle.external_id,
        action="import",
        status="exitoso",
        records_imported=bundle.record_count or len(stored),
        duplicates=0,
        detail=(
            f"{len(stored)} activos guardados en disco; SHA-256 principal {digest[:16]}…; "
            f"{bundle.record_count if bundle.record_count is not None else 'sin'} registros tabulares."
        ),
        request_payload=options or {},
        response_summary={
            "sha256": digest,
            "activos": [serialize_asset(asset) for asset, _ in stored],
            "image_dataset_id": image_dataset_id,
            "registros": bundle.record_count,
            "columnas": bundle.metadata.get("columnas", []),
        },
        started_at=started,
        finished_at=utcnow(),
        duration_ms=int((utcnow() - started).total_seconds() * 1000),
        user_id=user_id,
        ip_address=ip_address,
    )
    db.add(log)
    db.commit()

    return {
        "external_id": bundle.external_id,
        "status": "importado",
        "dataset_id": imported.id,
        "code": imported.code,
        "sha256": digest,
        "detail": log.detail,
        "assets": [serialize_asset(asset) for asset, _ in stored],
        "image_dataset_id": image_dataset_id,
        "image_results": image_results,
        "record_count": bundle.record_count,
        "dataset": serialize_dataset(imported),
    }


def log_import_error(
    db: Session,
    *,
    source: DataSource | None,
    external_id: str,
    detail: str,
    user_id: int | None,
    ip_address: str | None,
    payload: dict[str, Any] | None = None,
) -> None:
    log = DatasetImportLog(
        source_id=source.id if source else None,
        external_id=external_id[:400],
        action="import",
        status="error",
        detail=detail[:2000],
        request_payload=payload or {},
        response_summary={},
        started_at=utcnow(),
        finished_at=utcnow(),
        duration_ms=0,
        user_id=user_id,
        ip_address=ip_address,
    )
    db.add(log)
    db.commit()


def dataset_preview(db: Session, dataset: ImportedDataset, *, limit: int = 50, **filters: Any) -> dict[str, Any]:
    """Vista previa real: relee el archivo original en disco y aplica filtros."""
    from .tabular import filter_frame, load_frame

    data_asset = next((asset for asset in dataset.assets if asset.kind == "data"), None)
    if data_asset is None:
        return {
            "kind": "no_tabular",
            "rows": [],
            "columns": [],
            "total": 0,
            "detail": "La importación no contiene un archivo tabular; revise los activos descargados.",
        }
    path = Path(data_asset.stored_path)
    if not path.exists():
        return {
            "kind": "archivo_ausente",
            "rows": [],
            "columns": [],
            "total": 0,
            "detail": "El archivo original no está disponible en disco.",
        }
    fmt = (dataset.data_format or data_asset.filename.rsplit(".", 1)[-1]).lower()
    if fmt not in {"csv", "xlsx"}:
        return {
            "kind": "formato_no_soportado",
            "rows": [],
            "columns": [],
            "total": 0,
            "detail": f"Vista previa no disponible para {fmt}; el archivo original se conserva.",
        }
    frame = load_frame(path, fmt)
    rows, total = filter_frame(
        frame,
        q=filters.get("q"),
        cultivo=filters.get("cultivo"),
        departamento=filters.get("departamento"),
        anio=filters.get("anio"),
        limit=limit,
    )
    return {
        "kind": "tabular",
        "rows": rows,
        "columns": [str(column) for column in frame.columns],
        "total": total,
        "limit": limit,
        "detail": "Vista previa leída del archivo oficial importado (sin modificar el original).",
    }
