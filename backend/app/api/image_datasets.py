"""Módulo 01 · Carga e importación de imágenes y gestión de datasets."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.common import Pagination, get_or_404, paginate
from app.core.db import get_db
from app.core.security import client_ip, require
from app.models import User
from app.models_images import Image, ImageCategory, ImageDataset, ImageGroup, ImageMetadata
from app.schemas import Page
from app.schemas_images import (
    ImageCategoryCreate,
    ImageCategoryOut,
    ImageDatasetCreate,
    ImageDatasetOut,
    ImageDatasetUpdate,
    ImageGroupCreate,
    ImageGroupOut,
)
from app.services import image_ingest
from app.services.audit import log_event

router = APIRouter(prefix="/image-datasets", tags=["Fase 1 · Datasets de imágenes"])


def dataset_summary(db: Session, dataset: ImageDataset) -> dict:
    total = db.execute(
        select(func.count(Image.id)).where(Image.dataset_id == dataset.id)
    ).scalar_one()
    by_status = dict(
        db.execute(
            select(Image.validation_status, func.count(Image.id))
            .where(Image.dataset_id == dataset.id)
            .group_by(Image.validation_status)
        ).all()
    )
    duplicates = db.execute(
        select(func.count(Image.id)).where(
            Image.dataset_id == dataset.id, Image.is_duplicate.is_(True)
        )
    ).scalar_one()
    categories = db.execute(
        select(func.count(ImageCategory.id)).where(ImageCategory.dataset_id == dataset.id)
    ).scalar_one()
    groups = db.execute(
        select(func.count(ImageGroup.id)).where(ImageGroup.dataset_id == dataset.id)
    ).scalar_one()
    complete = db.execute(
        select(func.count(ImageMetadata.id))
        .join(Image, Image.id == ImageMetadata.image_id)
        .where(Image.dataset_id == dataset.id, ImageMetadata.completeness >= 1.0)
    ).scalar_one()
    weight = db.execute(
        select(func.coalesce(func.sum(Image.size_bytes), 0)).where(Image.dataset_id == dataset.id)
    ).scalar_one()
    return {
        "dataset": ImageDatasetOut.model_validate(dataset).model_dump(),
        "images": int(total),
        "by_status": by_status,
        "duplicates": int(duplicates),
        "categories": int(categories),
        "groups": int(groups),
        "complete_metadata": int(complete),
        "incomplete_metadata": int(total) - int(complete),
        "storage_mb": round(float(weight) / 1048576, 2),
    }


@router.get("", response_model=Page[ImageDatasetOut], summary="Listar datasets de imágenes")
def list_datasets(
    db: Session = Depends(get_db),
    pagination: Pagination = Depends(),
    q: str | None = Query(None, description="Nombre, código o institución"),
    source_type: str | None = None,
    origin: str | None = Query(None, description="Origen: real:geobosques, real:sentinel2, real:midagri, synthetic, manual"),
    category: str | None = Query(None, description="Categoría temática"),
    date_from: date | None = None,
    date_to: date | None = None,
    user: User = Depends(require("images:read")),
):
    stmt = select(ImageDataset)
    if q:
        pattern = f"%{q.lower()}%"
        stmt = stmt.where(
            or_(
                ImageDataset.name.ilike(pattern),
                ImageDataset.code.ilike(pattern),
                ImageDataset.institution.ilike(pattern),
            )
        )
    if source_type:
        stmt = stmt.where(ImageDataset.source_type == source_type)
    if origin:
        stmt = stmt.where(ImageDataset.origin == origin)
    if category:
        stmt = stmt.where(ImageDataset.thematic_category.ilike(f"%{category}%"))
    if date_from:
        stmt = stmt.where(ImageDataset.download_date >= date_from)
    if date_to:
        stmt = stmt.where(ImageDataset.download_date <= date_to)
    stmt = stmt.order_by(ImageDataset.id)
    return paginate(db, stmt, pagination.page, pagination.page_size)


@router.post(
    "",
    response_model=ImageDatasetOut,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar un dataset de imágenes",
)
def create_dataset(
    payload: ImageDatasetCreate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("images:write")),
):
    exists = db.execute(
        select(ImageDataset.id).where(ImageDataset.code == payload.code)
    ).scalar_one_or_none()
    if exists:
        raise HTTPException(status_code=409, detail="Ya existe un dataset con ese código")
    dataset = ImageDataset(**payload.model_dump(), owner_id=current.id)
    dataset.storage_dir = f"fase1/{dataset.code}"
    db.add(dataset)
    db.commit()
    db.refresh(dataset)
    (image_ingest.dataset_root(dataset) / "originales").mkdir(parents=True, exist_ok=True)
    log_event(
        db, user=current, module="imagenes", action="registro de dataset de imágenes",
        operation_type="creacion", entity="image_datasets", entity_id=dataset.id,
        ip_address=client_ip(request), detail=f"{dataset.code} · {dataset.source_type}", commit=True,
    )
    return dataset


@router.get("/{dataset_id}", response_model=ImageDatasetOut, summary="Consultar un dataset")
def get_dataset(
    dataset_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require("images:read")),
):
    return get_or_404(db, ImageDataset, dataset_id, "Dataset")


@router.patch("/{dataset_id}", response_model=ImageDatasetOut, summary="Actualizar un dataset")
def update_dataset(
    dataset_id: int,
    payload: ImageDatasetUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("images:write")),
):
    dataset = get_or_404(db, ImageDataset, dataset_id, "Dataset")
    changes = payload.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(dataset, key, value)
    db.commit()
    db.refresh(dataset)
    log_event(
        db, user=current, module="imagenes", action="modificación de dataset de imágenes",
        operation_type="modificacion", entity="image_datasets", entity_id=dataset.id,
        ip_address=client_ip(request), detail=", ".join(changes.keys()) or "sin cambios", commit=True,
    )
    return dataset


@router.delete("/{dataset_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Eliminar un dataset y sus registros")
def delete_dataset(
    dataset_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("images:write")),
):
    dataset = get_or_404(db, ImageDataset, dataset_id, "Dataset")
    code = dataset.code
    db.delete(dataset)
    db.commit()
    log_event(
        db, user=current, module="imagenes", action="eliminación de dataset de imágenes",
        operation_type="eliminacion", entity="image_datasets", entity_id=dataset_id,
        ip_address=client_ip(request), detail=code, commit=True,
    )
    return None


@router.get("/{dataset_id}/summary", summary="Resumen del dataset (conteos, estado y almacenamiento)")
def get_summary(
    dataset_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require("images:read")),
):
    dataset = get_or_404(db, ImageDataset, dataset_id, "Dataset")
    summary = dataset_summary(db, dataset)
    summary["storage"] = image_ingest.storage_stats(dataset)
    return summary


@router.get("/{dataset_id}/catalogs", summary="Categorías y grupos del dataset")
def get_catalogs(
    dataset_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require("images:read")),
):
    dataset = get_or_404(db, ImageDataset, dataset_id, "Dataset")
    categories = db.execute(
        select(ImageCategory).where(ImageCategory.dataset_id == dataset.id).order_by(ImageCategory.name)
    ).scalars().all()
    groups = db.execute(
        select(ImageGroup).where(ImageGroup.dataset_id == dataset.id).order_by(ImageGroup.name)
    ).scalars().all()
    return {
        "categories": [ImageCategoryOut.model_validate(item).model_dump() for item in categories],
        "groups": [ImageGroupOut.model_validate(item).model_dump() for item in groups],
        "statuses": [
            {"value": "pendiente", "label": "Pendiente"},
            {"value": "valido", "label": "Válido"},
            {"value": "observado", "label": "Observado"},
            {"value": "invalido", "label": "Inválido"},
        ],
    }


@router.post(
    "/{dataset_id}/categories",
    response_model=ImageCategoryOut,
    status_code=status.HTTP_201_CREATED,
    summary="Añadir una categoría",
)
def create_category(
    dataset_id: int,
    payload: ImageCategoryCreate,
    db: Session = Depends(get_db),
    current: User = Depends(require("images:write")),
):
    dataset = get_or_404(db, ImageDataset, dataset_id, "Dataset")
    exists = db.execute(
        select(ImageCategory.id).where(
            ImageCategory.dataset_id == dataset.id, ImageCategory.code == payload.code
        )
    ).scalar_one_or_none()
    if exists:
        raise HTTPException(status_code=409, detail="La categoría ya existe en el dataset")
    category = ImageCategory(dataset_id=dataset.id, **payload.model_dump())
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


@router.post(
    "/{dataset_id}/groups",
    response_model=ImageGroupOut,
    status_code=status.HTTP_201_CREATED,
    summary="Añadir un grupo",
)
def create_group(
    dataset_id: int,
    payload: ImageGroupCreate,
    db: Session = Depends(get_db),
    current: User = Depends(require("images:write")),
):
    dataset = get_or_404(db, ImageDataset, dataset_id, "Dataset")
    exists = db.execute(
        select(ImageGroup.id).where(
            ImageGroup.dataset_id == dataset.id, ImageGroup.code == payload.code
        )
    ).scalar_one_or_none()
    if exists:
        raise HTTPException(status_code=409, detail="El grupo ya existe en el dataset")
    group = ImageGroup(dataset_id=dataset.id, **payload.model_dump())
    db.add(group)
    db.commit()
    db.refresh(group)
    return group


@router.delete(
    "/{dataset_id}/categories/{category_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar una categoría",
)
def delete_category(
    dataset_id: int,
    category_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(require("images:write")),
):
    category = get_or_404(db, ImageCategory, category_id, "Categoría")
    if category.dataset_id != dataset_id:
        raise HTTPException(status_code=400, detail="La categoría no pertenece al dataset")
    db.delete(category)
    db.commit()
    return None


@router.delete(
    "/{dataset_id}/groups/{group_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar un grupo",
)
def delete_group(
    dataset_id: int,
    group_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(require("images:write")),
):
    group = get_or_404(db, ImageGroup, group_id, "Grupo")
    if group.dataset_id != dataset_id:
        raise HTTPException(status_code=400, detail="El grupo no pertenece al dataset")
    db.delete(group)
    db.commit()
    return None


# ---------------------------------------------------------------------------
# Importación
# ---------------------------------------------------------------------------
@router.post("/{dataset_id}/import/images", summary="Importar una o varias imágenes")
async def import_images(
    dataset_id: int,
    request: Request,
    files: list[UploadFile] = File(..., description="Imágenes JPG, PNG, TIFF o WEBP"),
    db: Session = Depends(get_db),
    current: User = Depends(require("images:write")),
):
    dataset = get_or_404(db, ImageDataset, dataset_id, "Dataset")
    results = []
    for item in files:
        payload = await item.read()
        results.append(image_ingest.register_image(db, dataset, item.filename or "imagen", payload, current.id))
    imported = sum(1 for r in results if r["status"] == "importada")
    duplicates = sum(1 for r in results if r["status"] == "duplicada")
    rejected = sum(1 for r in results if r["status"] == "rechazada")
    log_event(
        db, user=current, module="imagenes", action="importación de imágenes",
        operation_type="creacion", entity="images", entity_id=dataset.id,
        ip_address=client_ip(request),
        detail=f"{dataset.code}: {imported} importadas, {duplicates} duplicadas, {rejected} rechazadas",
        commit=True,
    )
    return {
        "imported": imported,
        "duplicates": duplicates,
        "rejected": rejected,
        "results": results,
        "detail": f"{imported} importadas · {duplicates} duplicadas · {rejected} rechazadas",
    }


@router.post("/{dataset_id}/import/zip", summary="Importar imágenes desde un archivo ZIP")
async def import_zip(
    dataset_id: int,
    request: Request,
    file: UploadFile = File(..., description="Archivo .zip con imágenes"),
    db: Session = Depends(get_db),
    current: User = Depends(require("images:write")),
):
    dataset = get_or_404(db, ImageDataset, dataset_id, "Dataset")
    payload = await file.read()
    if not image_ingest.is_zip(payload, file.filename or ""):
        raise HTTPException(status_code=400, detail="El archivo no es un ZIP válido")
    report = image_ingest.import_zip(db, dataset, payload, current.id)
    if not report["ok"]:
        raise HTTPException(status_code=400, detail=report["detail"])
    log_event(
        db, user=current, module="imagenes", action="importación masiva desde ZIP",
        operation_type="creacion", entity="images", entity_id=dataset.id,
        ip_address=client_ip(request), detail=f"{dataset.code}: {report['detail']}", commit=True,
    )
    return report


@router.post("/{dataset_id}/import/metadata", summary="Importar metadatos desde CSV, Excel o JSON")
async def import_metadata(
    dataset_id: int,
    request: Request,
    file: UploadFile = File(..., description="Archivo .csv, .xlsx o .json"),
    db: Session = Depends(get_db),
    current: User = Depends(require("images:write")),
):
    dataset = get_or_404(db, ImageDataset, dataset_id, "Dataset")
    payload = await file.read()
    try:
        rows = image_ingest.parse_metadata_file(payload, file.filename or "")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not rows:
        raise HTTPException(status_code=400, detail="El archivo no contiene filas de metadatos reconocibles")
    report = image_ingest.apply_metadata_rows(db, dataset, rows, current.id)
    log_event(
        db, user=current, module="imagenes", action="importación de metadatos",
        operation_type="modificacion", entity="image_metadata", entity_id=dataset.id,
        ip_address=client_ip(request), detail=f"{dataset.code}: {report['detail']}", commit=True,
    )
    return report
