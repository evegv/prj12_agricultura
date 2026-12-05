"""API de fuentes oficiales e importaciones reales (PRJ-12).

Endpoints:
- ``/api/data-sources`` · listado y tarjetas de fuentes oficiales.
- ``/api/data-sources/{source_id}/status`` · verificación REAL de conexión.
- ``/api/data-sources/{source_id}/catalog`` · catálogo institucional.
- ``/api/data-sources/{source_id}/search`` · consulta con filtros.
- ``/api/data-sources/{source_id}/import`` · importación selectiva y auditada.
- ``/api/datasets/imported...`` · datasets importados, metadatos, vista previa y bitácora.

Ninguna fuente se marca como conectada sin una comprobación contra su servicio
oficial. Los errores de una fuente no bloquean el resto de la plataforma.
"""
from __future__ import annotations

import math
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.api.common import Pagination, get_or_404, paginate
from app.core.db import get_db
from app.core.security import client_ip, require
from app.models import User
from app.models_images import ImageDataset
from app.models_sources import DataSource, DatasetImportLog, ImportedDataset
from app.schemas import Page
from app.schemas_sources import DataSourceImportRequest, DataSourceSearchRequest
from app.services import datasources
from app.services.audit import log_event
from app.services.datasources import SourceError
from app.services.datasources.storage import (
    dataset_preview,
    log_import_error,
    persist_bundle,
    serialize_dataset,
    serialize_log,
    serialize_source,
    utcnow,
)
from app.services.datasources.base import paginate_items

router = APIRouter(prefix="/data-sources", tags=["Fuentes oficiales"])
imported_router = APIRouter(prefix="/datasets", tags=["Datasets importados"])


# ---------------------------------------------------------------------------
# Utilidades internas
# ---------------------------------------------------------------------------
def _resolve_source(db: Session, source_id: str) -> tuple[DataSource, Any]:
    """Acepta el ID numérico o el código de la fuente."""
    row: DataSource | None = None
    if str(source_id).isdigit():
        row = db.get(DataSource, int(source_id))
    if row is None:
        row = db.execute(select(DataSource).where(DataSource.code == source_id)).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Fuente oficial no encontrada")
    try:
        adapter = datasources.get_adapter(row.code)
    except SourceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return row, adapter


def _status_card(row: DataSource, adapter: Any) -> dict[str, Any]:
    card = adapter.source_card()
    data = serialize_source(row)
    data.update(
        {
            "description": card.get("description", row.description),
            "connected": row.status == "conectado",
            "processing_requires_credentials": bool(
                (row.config or {}).get("processing_requires_credentials")
            ),
        }
    )
    return data


def _persist_status(db: Session, row: DataSource, result: dict[str, Any]) -> None:
    row.status = result.get("status", "error")
    row.status_detail = str(result.get("detail", ""))[:2000]
    row.last_checked_at = utcnow()
    row.last_latency_ms = result.get("latency_ms")
    if row.status == "conectado":
        row.last_success_at = row.last_checked_at
    row.requires_credentials = bool(
        result.get("requires_credentials", row.requires_credentials)
    )
    db.commit()
    db.refresh(row)


def _raise_source_error(exc: SourceError) -> None:
    raise HTTPException(
        status_code=exc.status_code,
        detail={
            "message": exc.message,
            "code": exc.code,
            "requires_configuration": exc.requires_configuration,
            "missing_config": exc.missing_config,
            "details": exc.details,
        },
    )


def _filters_from_query(request: Request) -> dict[str, Any]:
    ignored = {"page", "page_size", "refresh"}
    return {
        key: value
        for key, value in request.query_params.items()
        if key not in ignored and value not in ("", None)
    }


def _imported_base_stmt():
    return select(ImportedDataset).options(
        selectinload(ImportedDataset.assets),
        selectinload(ImportedDataset.source),
    )


# ---------------------------------------------------------------------------
# Fuentes oficiales
# ---------------------------------------------------------------------------
@router.get("", summary="Listar fuentes oficiales configuradas")
def list_sources(
    db: Session = Depends(get_db),
    user: User = Depends(require("datasets:read")),
):
    from app.services.datasources.storage import ensure_sources

    ensure_sources(db)
    rows = {
        row.code: row
        for row in db.execute(select(DataSource)).scalars().all()
    }
    items = []
    for code in datasources.SOURCE_ORDER:
        row = rows.get(code)
        if row is None:
            continue
        try:
            adapter = datasources.get_adapter(code)
        except SourceError:
            continue
        counts = db.execute(
            select(
                func.count(ImportedDataset.id),
                func.coalesce(func.sum(ImportedDataset.record_count), 0),
            ).where(ImportedDataset.source_id == row.id)
        ).one()
        card = _status_card(row, adapter)
        card["imported_datasets"] = int(counts[0] or 0)
        card["imported_records"] = int(counts[1] or 0)
        items.append(card)
    return {
        "items": items,
        "total": len(items),
        "connected": sum(1 for item in items if item["connected"]),
        "note": (
            "El estado «Conectado» solo se asigna después de validar la conexión real "
            "con el servicio oficial mediante /status."
        ),
    }


@router.get("/{source_id}/status", summary="Verificar la conexión real con la fuente oficial")
async def source_status(
    source_id: str,
    refresh: bool = Query(True, description="Ejecuta una comprobación real contra el servicio"),
    db: Session = Depends(get_db),
    user: User = Depends(require("datasets:read")),
):
    row, adapter = _resolve_source(db, source_id)
    if refresh:
        result = await adapter.check_status()
        _persist_status(db, row, result)
    else:
        result = {
            "connected": row.status == "conectado",
            "status": row.status,
            "status_label": {
                "conectado": "Conectado",
                "sin_verificar": "Sin verificar",
                "requiere_configuracion": "Requiere configuración",
                "error": "Error de conexión",
            }.get(row.status, row.status),
            "detail": row.status_detail,
            "endpoint": row.base_url,
            "latency_ms": row.last_latency_ms,
            "requires_credentials": row.requires_credentials,
            "missing_config": [],
            "notes": [],
        }
    return {
        "source_id": row.id,
        "code": row.code,
        "name": row.name,
        "institution": row.institution,
        "category": row.category,
        "source_type": row.source_type,
        "checked_at": serialize_source(row)["last_checked_at"],
        **result,
    }


@router.get("/{source_id}/catalog", summary="Catálogo institucional de la fuente")
async def source_catalog(
    source_id: str,
    request: Request,
    pagination: Pagination = Depends(),
    db: Session = Depends(get_db),
    user: User = Depends(require("datasets:read")),
):
    _row, adapter = _resolve_source(db, source_id)
    filters = _filters_from_query(request)
    try:
        items = await adapter.catalog(filters)
    except SourceError as exc:
        _raise_source_error(exc)
    result = paginate_items(items, pagination.page, pagination.page_size)
    result["source"] = adapter.code
    result["warnings"] = []
    return result


@router.post("/{source_id}/search", summary="Consultar datos de la fuente con filtros")
async def source_search(
    source_id: str,
    payload: DataSourceSearchRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require("datasets:read")),
):
    row, adapter = _resolve_source(db, source_id)
    try:
        result = await adapter.search(payload.filters)
    except SourceError as exc:
        _raise_source_error(exc)
    page = paginate_items(result.get("items", []), payload.page, payload.page_size)
    page["source"] = adapter.code
    page["source_name"] = row.name
    page["warnings"] = result.get("warnings", [])
    page["filters"] = payload.filters
    return page


@router.post("/{source_id}/import", summary="Importar seleccionados desde la fuente oficial")
async def source_import(
    source_id: str,
    payload: DataSourceImportRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require("datasets:write")),
):
    row, adapter = _resolve_source(db, source_id)

    # La importación exige una conexión validada: nunca se simula disponibilidad.
    connection = await adapter.check_status()
    _persist_status(db, row, connection)
    if not connection.get("connected"):
        detail = {
            "message": (
                "No es posible importar: la fuente oficial no está conectada. "
                f"{connection.get('detail', '')}".strip()
            ),
            "code": connection.get("status", "sin_conexion"),
            "requires_configuration": connection.get("status") == "requiere_configuracion",
            "missing_config": connection.get("missing_config", []),
        }
        raise HTTPException(status_code=503, detail=detail)

    results: list[dict[str, Any]] = []
    for item in payload.items:
        try:
            bundle = await adapter.build_import(item.external_id, payload.options)
            result = persist_bundle(
                db,
                row,
                bundle,
                user_id=user.id,
                ip_address=client_ip(request),
                options={**payload.options, "external_id": item.external_id},
            )
            results.append(result)
        except SourceError as exc:
            log_import_error(
                db,
                source=row,
                external_id=item.external_id,
                detail=exc.message,
                user_id=user.id,
                ip_address=client_ip(request),
                payload={**payload.options, "external_id": item.external_id},
            )
            results.append(
                {
                    "external_id": item.external_id,
                    "status": "error",
                    "detail": exc.message,
                    "missing_config": exc.missing_config,
                    "requires_configuration": exc.requires_configuration,
                }
            )
        except ValueError as exc:
            log_import_error(
                db,
                source=row,
                external_id=item.external_id,
                detail=str(exc),
                user_id=user.id,
                ip_address=client_ip(request),
                payload={**payload.options, "external_id": item.external_id},
            )
            results.append(
                {"external_id": item.external_id, "status": "error", "detail": str(exc)}
            )
        except Exception as exc:  # noqa: BLE001 - una fuente no debe tumbar la API
            log_import_error(
                db,
                source=row,
                external_id=item.external_id,
                detail=f"{type(exc).__name__}: {exc}",
                user_id=user.id,
                ip_address=client_ip(request),
                payload={**payload.options, "external_id": item.external_id},
            )
            results.append(
                {
                    "external_id": item.external_id,
                    "status": "error",
                    "detail": "Error inesperado al importar; consulte la bitácora técnica.",
                }
            )

    imported = sum(1 for item in results if item["status"] == "importado")
    duplicated = sum(1 for item in results if item["status"] == "duplicado")
    failed = sum(1 for item in results if item["status"] == "error")
    log_event(
        db,
        user=user,
        module="fuentes_oficiales",
        action=f"importación desde {row.name}",
        operation_type="importacion",
        entity="datasets",
        entity_id=str(row.id),
        ip_address=client_ip(request),
        detail=f"{imported} importados, {duplicated} duplicados, {failed} errores",
        commit=True,
    )
    return {
        "source": row.code,
        "source_name": row.name,
        "requested": len(payload.items),
        "imported": imported,
        "duplicated": duplicated,
        "failed": failed,
        "items": results,
    }


# ---------------------------------------------------------------------------
# Datasets importados (/api/datasets/imported...)
# ---------------------------------------------------------------------------
@imported_router.get(
    "/imported",
    response_model=Page[dict],
    summary="Listar datasets importados desde fuentes oficiales",
)
def list_imported_datasets(
    db: Session = Depends(get_db),
    pagination: Pagination = Depends(),
    origin: str | None = Query(None, description="real:geobosques, real:sentinel2, real:midagri, synthetic, manual"),
    source_code: str | None = None,
    category: str | None = None,
    status_: str | None = Query(None, alias="status"),
    q: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    user: User = Depends(require("datasets:read")),
):
    stmt = _imported_base_stmt()
    if origin:
        stmt = stmt.where(ImportedDataset.origin == origin)
    if source_code:
        stmt = stmt.join(DataSource, DataSource.id == ImportedDataset.source_id).where(
            DataSource.code == source_code
        )
    if category:
        stmt = stmt.where(ImportedDataset.category.ilike(f"%{category}%"))
    if status_:
        stmt = stmt.where(ImportedDataset.scope == status_)
    if q:
        pattern = f"%{q.lower()}%"
        stmt = stmt.where(
            or_(
                ImportedDataset.name.ilike(pattern),
                ImportedDataset.code.ilike(pattern),
                ImportedDataset.external_id.ilike(pattern),
            )
        )
    if date_from:
        stmt = stmt.where(func.date(ImportedDataset.acquired_at) >= date_from)
    if date_to:
        stmt = stmt.where(func.date(ImportedDataset.acquired_at) <= date_to)
    stmt = stmt.order_by(ImportedDataset.id.desc())
    page = paginate(db, stmt, pagination.page, pagination.page_size)
    page["items"] = [serialize_dataset(item) for item in page["items"]]
    return page


@imported_router.get(
    "/imported/summary",
    summary="Resumen de datasets importados por origen",
)
def imported_summary(
    db: Session = Depends(get_db),
    user: User = Depends(require("datasets:read")),
):
    rows = db.execute(
        select(
            ImportedDataset.origin,
            func.count(ImportedDataset.id),
            func.coalesce(func.sum(ImportedDataset.record_count), 0),
            func.coalesce(func.sum(ImportedDataset.size_bytes), 0),
        ).group_by(ImportedDataset.origin)
    ).all()
    datetime_counts = {
        "real": 0,
        "synthetic": 0,
        "manual": 0,
    }
    items = []
    for origin, count, records, weight in rows:
        bucket = "real" if str(origin).startswith("real:") else origin
        datetime_counts[bucket] = datetime_counts.get(bucket, 0) + int(count or 0)
        items.append(
            {
                "origin": origin,
                "datasets": int(count or 0),
                "records": int(records or 0),
                "size_bytes": int(weight or 0),
            }
        )
    synthetic = db.execute(
        select(func.count(ImageDataset.id)).where(ImageDataset.origin == "synthetic")
    ).scalar_one()
    return {
        "items": items,
        "by_origin": items,
        "origins": datetime_counts,
        "synthetic_image_datasets": int(synthetic or 0),
        "note": (
            "Los datos reales se identifican con origin «real:*». Los conjuntos sintéticos "
            "y manuales se conservan y se muestran por separado."
        ),
    }


@imported_router.get(
    "/imported/{dataset_id}",
    summary="Detalle de un dataset importado",
)
def get_imported_dataset(
    dataset_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require("datasets:read")),
):
    dataset = db.execute(
        _imported_base_stmt().where(ImportedDataset.id == dataset_id)
    ).scalar_one_or_none()
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset importado no encontrado")
    return serialize_dataset(dataset)


@imported_router.get(
    "/imported/{dataset_id}/metadata",
    summary="Metadatos técnicos y referencia institucional",
)
def get_imported_metadata(
    dataset_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require("datasets:read")),
):
    dataset = get_or_404(db, ImportedDataset, dataset_id, "Dataset importado")
    return {
        "dataset": serialize_dataset(dataset),
        "metadata": dataset.dataset_metadata or {},
        "technical_details": dataset.technical_details or {},
        "assets": [
            {
                "kind": asset.kind,
                "filename": asset.filename,
                "sha256": asset.sha256,
                "size_bytes": asset.size_bytes,
                "mime_type": asset.mime_type,
                "external_url": asset.external_url,
                "metadata": asset.asset_metadata or {},
            }
            for asset in dataset.assets
        ],
    }


@imported_router.get(
    "/imported/{dataset_id}/preview",
    summary="Vista previa del archivo oficial importado",
)
def get_imported_preview(
    dataset_id: int,
    limit: int = Query(50, ge=1, le=200),
    q: str | None = None,
    cultivo: str | None = None,
    departamento: str | None = None,
    anio: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require("datasets:read")),
):
    dataset = get_or_404(db, ImportedDataset, dataset_id, "Dataset importado")
    return dataset_preview(
        db,
        dataset,
        limit=limit,
        q=q,
        cultivo=cultivo,
        departamento=departamento,
        anio=anio,
    )


@imported_router.get(
    "/imported/{dataset_id}/import-logs",
    summary="Bitácora de importación del dataset",
)
def get_imported_logs(
    dataset_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require("datasets:read")),
):
    get_or_404(db, ImportedDataset, dataset_id, "Dataset importado")
    rows = db.execute(
        select(DatasetImportLog)
        .where(DatasetImportLog.dataset_id == dataset_id)
        .order_by(DatasetImportLog.id.desc())
    ).scalars().all()
    return {"items": [serialize_log(row) for row in rows], "total": len(rows)}
