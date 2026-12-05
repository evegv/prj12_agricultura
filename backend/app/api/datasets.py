"""Catálogo de fuentes de datos: procedencia, licencia, cobertura y calidad."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.common import Pagination, get_or_404, paginate
from app.core.db import get_db
from app.core.security import client_ip, require
from app.models import DatasetSource, User
from app.schemas import DatasetCreate, DatasetOut, DatasetUpdate, Page
from app.services.audit import log_event

router = APIRouter(prefix="/datasets", tags=["Fuentes de datos"])


@router.get("/summary", summary="Resumen del catálogo de datos")
def dataset_summary(
    db: Session = Depends(get_db),
    user: User = Depends(require("datasets:read")),
):
    rows = db.execute(select(DatasetSource)).scalars().all()
    by_type: dict[str, int] = {}
    by_quality: dict[str, int] = {}
    for row in rows:
        by_type[row.source_type] = by_type.get(row.source_type, 0) + 1
        by_quality[row.quality_status] = by_quality.get(row.quality_status, 0) + 1
    return {
        "total": len(rows),
        "incorporated": sum(1 for row in rows if row.is_incorporated),
        "pending": sum(1 for row in rows if not row.is_incorporated),
        "by_type": by_type,
        "by_quality": by_quality,
        "variables_documented": sum(len(row.variables or []) for row in rows),
        "note": (
            "Cada fuente declara procedencia, licencia y condiciones de uso, fecha de descarga, "
            "periodo de cobertura, variables, calidad y módulos que la consumen. Las fuentes no "
            "incorporadas están identificadas como tales; no se presentan como datos cargados."
        ),
    }


@router.get("", response_model=Page[DatasetOut], summary="Listar fuentes de datos")
def list_datasets(
    db: Session = Depends(get_db),
    pagination: Pagination = Depends(),
    q: str | None = Query(None, description="Nombre, proveedor o código"),
    source_type: str | None = Query(None, description="real|sintetico|derivado|referencia"),
    quality_status: str | None = None,
    incorporated: bool | None = None,
    user: User = Depends(require("datasets:read")),
):
    stmt = select(DatasetSource)
    if q:
        pattern = f"%{q.lower()}%"
        stmt = stmt.where(
            or_(
                DatasetSource.name.ilike(pattern),
                DatasetSource.provider.ilike(pattern),
                DatasetSource.code.ilike(pattern),
            )
        )
    if source_type:
        stmt = stmt.where(DatasetSource.source_type == source_type)
    if quality_status:
        stmt = stmt.where(DatasetSource.quality_status == quality_status)
    if incorporated is not None:
        stmt = stmt.where(DatasetSource.is_incorporated == incorporated)
    stmt = stmt.order_by(DatasetSource.id)
    return paginate(db, stmt, pagination.page, pagination.page_size)


@router.get("/{dataset_id}", response_model=DatasetOut, summary="Consultar fuente de datos")
def get_dataset(
    dataset_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require("datasets:read")),
):
    return get_or_404(db, DatasetSource, dataset_id, "Fuente de datos")


@router.post("", response_model=DatasetOut, status_code=status.HTTP_201_CREATED, summary="Registrar fuente")
def create_dataset(
    payload: DatasetCreate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("datasets:write")),
):
    exists = db.execute(
        select(DatasetSource.id).where(DatasetSource.code == payload.code)
    ).scalar_one_or_none()
    if exists:
        raise HTTPException(status_code=409, detail="Ya existe una fuente con ese código")
    dataset = DatasetSource(**payload.model_dump(), owner_id=current.id)
    db.add(dataset)
    db.commit()
    db.refresh(dataset)
    log_event(
        db, user=current, module="datos", action="registro de fuente de datos",
        operation_type="creacion", entity="dataset_sources", entity_id=dataset.id,
        ip_address=client_ip(request), detail=f"{dataset.code} · {dataset.source_type}", commit=True,
    )
    return dataset


@router.patch("/{dataset_id}", response_model=DatasetOut, summary="Actualizar fuente de datos")
def update_dataset(
    dataset_id: int,
    payload: DatasetUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("datasets:write")),
):
    dataset = get_or_404(db, DatasetSource, dataset_id, "Fuente de datos")
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(dataset, key, value)
    db.commit()
    db.refresh(dataset)
    log_event(
        db, user=current, module="datos", action="modificación de fuente de datos",
        operation_type="modificacion", entity="dataset_sources", entity_id=dataset.id,
        ip_address=client_ip(request), detail=", ".join(data.keys()) or "sin cambios", commit=True,
    )
    return dataset


@router.get("/{dataset_id}/variables", summary="Variables documentadas de la fuente")
def dataset_variables(
    dataset_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require("datasets:read")),
):
    dataset = get_or_404(db, DatasetSource, dataset_id, "Fuente de datos")
    return {
        "code": dataset.code,
        "name": dataset.name,
        "variables": dataset.variables or [],
        "quality_status": dataset.quality_status,
        "coverage_period": dataset.coverage_period,
        "records_count": dataset.records_count,
    }
