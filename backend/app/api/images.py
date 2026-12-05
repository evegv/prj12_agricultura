"""Módulos 02 y 03 · Metadatos y exploración visual de las imágenes."""
from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.common import Pagination, get_or_404, paginate
from app.core.config import settings
from app.core.db import get_db
from app.core.security import client_ip, require
from app.models import User
from app.models_images import Image, ImageCategory, ImageDataset, ImageGroup, ImageHistory, ImageMetadata
from app.schemas import Page
from app.schemas_images import BulkMetadataUpdate, BulkStatusUpdate, ImageMetadataUpdate, ImageOut
from app.services import image_ingest, image_reports
from app.services.audit import log_event

router = APIRouter(prefix="/images", tags=["Fase 1 · Imágenes y metadatos"])

STATUS_LABELS = {
    "pendiente": "Pendiente",
    "valido": "Válido",
    "observado": "Observado",
    "invalido": "Inválido",
}


def _iso(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def serialize_image(
    image: Image,
    categories: dict[int, ImageCategory],
    groups: dict[int, ImageGroup],
    dataset_code: str = "",
) -> dict[str, Any]:
    meta = image.metadata_row
    category = categories.get(meta.category_id) if meta else None
    group = groups.get(meta.group_id) if meta else None
    return {
        "id": image.id,
        "uid": image.uid,
        "dataset_id": image.dataset_id,
        "dataset_code": dataset_code,
        "filename": image.filename,
        "stored_path": image.stored_path,
        "thumbnail_path": image.thumbnail_path or image.stored_path,
        "sha256": image.sha256,
        "size_bytes": image.size_bytes,
        "size_kb": round(image.size_bytes / 1024, 2),
        "format": image.format,
        "width": image.width,
        "height": image.height,
        "megapixels": round(image.width * image.height / 1_000_000, 3) if image.height else 0,
        "mode": image.mode,
        "is_readable": image.is_readable,
        "is_duplicate": image.is_duplicate,
        "duplicate_of_id": image.duplicate_of_id,
        "validation_status": image.validation_status,
        "validation_label": STATUS_LABELS.get(image.validation_status, image.validation_status),
        "visual_metrics": image.visual_metrics or {},
        "ingestion_notes": image.ingestion_notes,
        "created_at": _iso(image.created_at),
        "metadata": {
            "category_id": meta.category_id if meta else None,
            "category": category.name if category else "Sin categoría",
            "group_id": meta.group_id if meta else None,
            "group": group.name if group else "Sin grupo",
            "subcategory": meta.subcategory if meta else "",
            "description": meta.description if meta else "",
            "capture_date": _iso(meta.capture_date) if meta else None,
            "source": meta.source if meta else "",
            "label": meta.label if meta else "",
            "observations": meta.observations if meta else "",
            "latitude": meta.latitude if meta else None,
            "longitude": meta.longitude if meta else None,
            "altitude": meta.altitude if meta else None,
            "crs": meta.crs if meta else "",
            "spatial_resolution": meta.spatial_resolution if meta else None,
            "satellite_date": _iso(meta.satellite_date) if meta else None,
            "platform": meta.platform if meta else "",
            "territory": meta.territory if meta else "",
            "completeness": round((meta.completeness if meta else 0.0) * 100, 2),
            "missing_fields": meta.missing_fields if meta else [],
        },
    }


def _catalog_maps(db: Session, dataset_ids: list[int] | None = None):
    category_stmt = select(ImageCategory)
    group_stmt = select(ImageGroup)
    if dataset_ids:
        category_stmt = category_stmt.where(ImageCategory.dataset_id.in_(dataset_ids))
        group_stmt = group_stmt.where(ImageGroup.dataset_id.in_(dataset_ids))
    categories = {
        item.id: item for item in db.execute(category_stmt).scalars()
    }
    groups = {item.id: item for item in db.execute(group_stmt).scalars()}
    datasets = {
        item.id: item.code for item in db.execute(select(ImageDataset)).scalars()
    }
    return categories, groups, datasets


def _image_query(
    dataset_id: int | None,
    q: str | None,
    category_id: int | None,
    group_id: int | None,
    validation_status: str | None,
    file_format: str | None,
    has_coordinates: bool | None,
    duplicates_only: bool | None,
    capture_from: date | None,
    capture_to: date | None,
    completeness_min: float | None,
):
    stmt = select(Image).join(ImageMetadata, ImageMetadata.image_id == Image.id, isouter=True)
    if dataset_id:
        stmt = stmt.where(Image.dataset_id == dataset_id)
    if q:
        pattern = f"%{q.lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(Image.uid).like(pattern),
                func.lower(Image.filename).like(pattern),
                func.lower(func.coalesce(ImageMetadata.label, "")).like(pattern),
                func.lower(func.coalesce(ImageMetadata.description, "")).like(pattern),
            )
        )
    if category_id is not None:
        stmt = stmt.where(ImageMetadata.category_id == category_id)
    if group_id is not None:
        stmt = stmt.where(ImageMetadata.group_id == group_id)
    if validation_status:
        stmt = stmt.where(Image.validation_status == validation_status)
    if file_format:
        stmt = stmt.where(Image.format == file_format.upper())
    if has_coordinates is True:
        stmt = stmt.where(ImageMetadata.latitude.is_not(None), ImageMetadata.longitude.is_not(None))
    if has_coordinates is False:
        stmt = stmt.where(
            or_(ImageMetadata.latitude.is_(None), ImageMetadata.longitude.is_(None))
        )
    if duplicates_only:
        stmt = stmt.where(Image.is_duplicate.is_(True))
    if capture_from:
        stmt = stmt.where(ImageMetadata.capture_date >= capture_from)
    if capture_to:
        stmt = stmt.where(ImageMetadata.capture_date <= capture_to)
    if completeness_min is not None:
        stmt = stmt.where(ImageMetadata.completeness >= completeness_min / 100)
    return stmt


@router.get("", response_model=Page[ImageOut], summary="Listar imágenes con filtros")
def list_images(
    db: Session = Depends(get_db),
    pagination: Pagination = Depends(),
    dataset_id: int | None = None,
    q: str | None = Query(None, description="ID, archivo, etiqueta o descripción"),
    category_id: int | None = None,
    group_id: int | None = None,
    validation_status: str | None = None,
    file_format: str | None = None,
    has_coordinates: bool | None = None,
    duplicates_only: bool | None = None,
    capture_from: date | None = None,
    capture_to: date | None = None,
    completeness_min: float | None = Query(None, ge=0, le=100),
    user: User = Depends(require("images:read")),
):
    stmt = _image_query(
        dataset_id, q, category_id, group_id, validation_status, file_format,
        has_coordinates, duplicates_only, capture_from, capture_to, completeness_min,
    ).order_by(Image.uid)
    page = paginate(db, stmt, pagination.page, pagination.page_size)
    categories, groups, datasets = _catalog_maps(db)
    page["items"] = [
        serialize_image(item, categories, groups, datasets.get(item.dataset_id, ""))
        for item in page["items"]
    ]
    return page


@router.get("/catalogs", summary="Catálogos para filtros y formularios")
def catalogs(
    db: Session = Depends(get_db),
    dataset_id: int | None = None,
    user: User = Depends(require("images:read")),
):
    datasets = db.execute(select(ImageDataset).order_by(ImageDataset.name)).scalars().all()
    category_stmt = select(ImageCategory)
    group_stmt = select(ImageGroup)
    if dataset_id:
        category_stmt = category_stmt.where(ImageCategory.dataset_id == dataset_id)
        group_stmt = group_stmt.where(ImageGroup.dataset_id == dataset_id)
    categories = db.execute(category_stmt.order_by(ImageCategory.name)).scalars().all()
    groups = db.execute(group_stmt.order_by(ImageGroup.name)).scalars().all()
    formats = db.execute(select(Image.format).distinct().order_by(Image.format)).scalars().all()
    return {
        "datasets": [
            {
                "id": item.id,
                "code": item.code,
                "name": item.name,
                "source_type": item.source_type,
                "license": item.license,
            }
            for item in datasets
        ],
        "categories": [
            {"id": item.id, "name": item.name, "code": item.code, "dataset_id": item.dataset_id, "color": item.color}
            for item in categories
        ],
        "groups": [
            {
                "id": item.id,
                "name": item.name,
                "code": item.code,
                "dataset_id": item.dataset_id,
                "expected_category_id": item.expected_category_id,
            }
            for item in groups
        ],
        "statuses": [{"value": key, "label": label} for key, label in STATUS_LABELS.items()],
        "formats": [item for item in formats if item],
    }


@router.get("/kpis", summary="Indicadores del panel de exploración")
def kpis(
    db: Session = Depends(get_db),
    dataset_id: int | None = None,
    category_id: int | None = None,
    group_id: int | None = None,
    validation_status: str | None = None,
    q: str | None = None,
    user: User = Depends(require("images:read")),
):
    base = _image_query(
        dataset_id, q, category_id, group_id, validation_status, None, None, None, None, None, None
    ).order_by(None).subquery()

    total = int(db.execute(select(func.count()).select_from(base)).scalar_one())
    duplicates = int(
        db.execute(
            select(func.count()).select_from(base).where(base.c.is_duplicate.is_(True))
        ).scalar_one()
    )
    status_counts = {
        row[0]: int(row[1])
        for row in db.execute(
            select(base.c.validation_status, func.count()).group_by(base.c.validation_status)
        ).all()
    }
    ids_subquery = select(base.c.id)
    complete = int(
        db.execute(
            select(func.count(ImageMetadata.id)).where(
                ImageMetadata.image_id.in_(ids_subquery), ImageMetadata.completeness >= 1.0
            )
        ).scalar_one()
        or 0
    )
    categories_count = int(
        db.execute(
            select(func.count(func.distinct(ImageMetadata.category_id))).where(
                ImageMetadata.image_id.in_(ids_subquery),
                ImageMetadata.category_id.is_not(None),
            )
        ).scalar_one()
        or 0
    )
    datasets_count = int(
        db.execute(
            select(func.count(func.distinct(Image.dataset_id))).where(Image.id.in_(ids_subquery))
        ).scalar_one()
        or 0
    )
    return {
        "total_images": total,
        "total_datasets": datasets_count if not dataset_id else 1,
        "total_categories": categories_count,
        "complete_metadata": complete,
        "incomplete_metadata": total - complete,
        "duplicates": duplicates,
        "pending": status_counts.get("pendiente", 0),
        "by_status": status_counts,
        "valid_pct": round(100 * status_counts.get("valido", 0) / total, 2) if total else 0.0,
        "filters": {
            "dataset_id": dataset_id,
            "category_id": category_id,
            "group_id": group_id,
            "validation_status": validation_status,
            "q": q,
        },
    }


@router.get("/compare", summary="Comparación lado a lado de varias imágenes")
def compare_images(
    ids: str = Query(..., description="Identificadores separados por coma (2 a 4)"),
    db: Session = Depends(get_db),
    user: User = Depends(require("images:read")),
):
    try:
        image_ids = [int(value) for value in ids.split(",") if value.strip()][:4]
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Los identificadores deben ser numéricos") from exc
    if len(image_ids) < 2:
        raise HTTPException(status_code=400, detail="Seleccione al menos dos imágenes para comparar")
    images = db.execute(select(Image).where(Image.id.in_(image_ids))).scalars().all()
    categories, groups, datasets = _catalog_maps(db)
    ordered = sorted(images, key=lambda item: image_ids.index(item.id))
    return {
        "images": [serialize_image(item, categories, groups, datasets.get(item.dataset_id, "")) for item in ordered],
        "criteria": (
            "La comparación muestra los metadatos declarados y las métricas calculadas en la "
            "importación; no evalúa similitud visual ni contenido temático."
        ),
    }


@router.get("/export", summary="Exportar metadatos a CSV o Excel")
def export_metadata(
    request: Request,
    format: str = Query("csv", pattern="^(csv|xlsx)$"),
    dataset_id: int | None = None,
    validation_status: str | None = None,
    category_id: int | None = None,
    group_id: int | None = None,
    q: str | None = None,
    db: Session = Depends(get_db),
    current: User = Depends(require("images:export")),
):
    stmt = _image_query(dataset_id, q, category_id, group_id, validation_status, None, None, None, None, None, None).order_by(Image.uid)
    images = db.execute(stmt).scalars().all()
    categories, groups, datasets = _catalog_maps(db)
    rows = []
    for image in images:
        item = serialize_image(image, categories, groups, datasets.get(image.dataset_id, ""))
        meta = item["metadata"]
        rows.append(
            {
                "uid": item["uid"],
                "filename": item["filename"],
                "dataset_code": item["dataset_code"],
                "category": meta["category"],
                "subcategory": meta["subcategory"],
                "group": meta["group"],
                "label": meta["label"],
                "description": meta["description"],
                "capture_date": meta["capture_date"],
                "added_at": item["created_at"],
                "source": meta["source"],
                "territory": meta["territory"],
                "latitude": meta["latitude"],
                "longitude": meta["longitude"],
                "altitude": meta["altitude"],
                "crs": meta["crs"],
                "spatial_resolution": meta["spatial_resolution"],
                "satellite_date": meta["satellite_date"],
                "platform": meta["platform"],
                "observations": meta["observations"],
                "validation_status": item["validation_status"],
                "completeness_pct": meta["completeness"],
                "format": item["format"],
                "width": item["width"],
                "height": item["height"],
                "size_kb": item["size_kb"],
                "sha256": item["sha256"],
            }
        )
    exports = settings.static_dir / "fase1" / "exports"
    exports.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    if format == "xlsx":
        target = exports / f"metadatos-{stamp}.xlsx"
        image_reports.write_metadata_xlsx(rows, target, "SYMOS · Metadatos de imágenes")
    else:
        target = exports / f"metadatos-{stamp}.csv"
        image_reports.write_metadata_csv(rows, target)
    log_event(
        db, user=current, module="imagenes", action="exportación de metadatos",
        operation_type="consulta", entity="image_metadata", entity_id=dataset_id,
        ip_address=client_ip(request), detail=f"{len(rows)} registros en {format}", commit=True,
    )
    media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if format == "xlsx" else "text/csv"
    return FileResponse(target, media_type=media, filename=target.name)


@router.get("/{image_id}", summary="Detalle de una imagen")
def get_image(
    image_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require("images:read")),
):
    image = get_or_404(db, Image, image_id, "Imagen")
    categories, groups, datasets = _catalog_maps(db)
    item = serialize_image(image, categories, groups, datasets.get(image.dataset_id, ""))
    history = db.execute(
        select(ImageHistory)
        .where(ImageHistory.image_id == image.id)
        .order_by(ImageHistory.changed_at.desc())
        .limit(50)
    ).scalars().all()
    item["history"] = [
        {
            "field": row.field,
            "old_value": row.old_value,
            "new_value": row.new_value,
            "reason": row.reason,
            "changed_at": _iso(row.changed_at),
            "changed_by": row.changed_by,
        }
        for row in history
    ]
    return item


@router.get("/{image_id}/history", summary="Historial de modificaciones de la imagen")
def image_history(
    image_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require("images:read")),
):
    image = get_or_404(db, Image, image_id, "Imagen")
    rows = db.execute(
        select(ImageHistory)
        .where(ImageHistory.image_id == image.id)
        .order_by(ImageHistory.changed_at.desc())
    ).scalars().all()
    return {
        "image_id": image.id,
        "uid": image.uid,
        "total": len(rows),
        "items": [
            {
                "field": row.field,
                "old_value": row.old_value,
                "new_value": row.new_value,
                "reason": row.reason,
                "changed_at": _iso(row.changed_at),
                "changed_by": row.changed_by,
            }
            for row in rows
        ],
    }


@router.patch("/{image_id}/metadata", summary="Editar los metadatos de una imagen")
def update_image_metadata(
    image_id: int,
    payload: ImageMetadataUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("images:write")),
):
    image = get_or_404(db, Image, image_id, "Imagen")
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=400, detail="No se enviaron campos para actualizar")
    if "category_id" in changes and changes["category_id"] is not None:
        category = db.get(ImageCategory, changes["category_id"])
        if category is None or category.dataset_id != image.dataset_id:
            raise HTTPException(status_code=400, detail="La categoría no pertenece al dataset de la imagen")
    if "group_id" in changes and changes["group_id"] is not None:
        group = db.get(ImageGroup, changes["group_id"])
        if group is None or group.dataset_id != image.dataset_id:
            raise HTTPException(status_code=400, detail="El grupo no pertenece al dataset de la imagen")
    image_ingest.update_metadata(db, image, changes, current.id)
    db.commit()
    db.refresh(image)
    log_event(
        db, user=current, module="imagenes", action="edición de metadatos de imagen",
        operation_type="modificacion", entity="image_metadata", entity_id=image.id,
        ip_address=client_ip(request), detail=f"{image.uid}: {', '.join(changes.keys())}", commit=True,
    )
    categories, groups, datasets = _catalog_maps(db)
    return serialize_image(image, categories, groups, datasets.get(image.dataset_id, ""))


@router.post("/bulk-metadata", summary="Editar metadatos de varios registros a la vez")
def bulk_update_metadata(
    payload: BulkMetadataUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("images:write")),
):
    changes = payload.changes.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=400, detail="No se enviaron campos para actualizar")
    images = db.execute(select(Image).where(Image.id.in_(payload.image_ids))).scalars().all()
    if not images:
        raise HTTPException(status_code=404, detail="No se encontraron las imágenes indicadas")
    for image in images:
        image_ingest.update_metadata(db, image, changes, current.id, reason=payload.reason)
    db.commit()
    log_event(
        db, user=current, module="imagenes", action="edición masiva de metadatos",
        operation_type="modificacion", entity="image_metadata", entity_id=None,
        ip_address=client_ip(request),
        detail=f"{len(images)} registros: {', '.join(changes.keys())}", commit=True,
    )
    return {"updated": len(images), "fields": list(changes.keys()), "detail": f"{len(images)} registros actualizados"}


@router.post("/bulk-status", summary="Cambiar el estado de validación de varios registros")
def bulk_update_status(
    payload: BulkStatusUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("images:validate")),
):
    images = db.execute(select(Image).where(Image.id.in_(payload.image_ids))).scalars().all()
    if not images:
        raise HTTPException(status_code=404, detail="No se encontraron las imágenes indicadas")
    for image in images:
        old = image.validation_status
        image.validation_status = payload.status
        db.add(
            ImageHistory(
                image_id=image.id,
                field="validation_status",
                old_value=old,
                new_value=payload.status,
                reason=payload.reason[:200],
                changed_by=current.id,
            )
        )
    db.commit()
    log_event(
        db, user=current, module="imagenes", action="validación manual de registros",
        operation_type="modificacion", entity="images", entity_id=None,
        ip_address=client_ip(request),
        detail=f"{len(images)} registros → {payload.status}", commit=True,
    )
    return {"updated": len(images), "status": payload.status}


@router.delete("/{image_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Eliminar una imagen")
def delete_image(
    image_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("images:write")),
):
    image = get_or_404(db, Image, image_id, "Imagen")
    uid = image.uid
    if not image.is_duplicate and image.stored_path:
        path = settings.uploads_dir / image.stored_path.removeprefix("/uploads/")
        try:
            if path.is_file() and path.stat().st_size > 0:
                path.unlink()
        except OSError:
            pass
    db.delete(image)
    db.commit()
    log_event(
        db, user=current, module="imagenes", action="eliminación de imagen",
        operation_type="eliminacion", entity="images", entity_id=image_id,
        ip_address=client_ip(request), detail=uid, commit=True,
    )
    return None
