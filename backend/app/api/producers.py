"""Gestión de productores (CRUD, filtros y resumen)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.common import Pagination, get_or_404, paginate
from app.core.db import get_db
from app.core.security import client_ip, require
from app.models import FarmUnit, Plot, Producer, User
from app.schemas import Message, Page, ProducerCreate, ProducerOut, ProducerUpdate
from app.services.audit import log_event

router = APIRouter(prefix="/producers", tags=["Productores"])


def _next_code(db: Session) -> str:
    total = db.execute(select(func.count(Producer.id))).scalar_one()
    while True:
        code = f"PRD-{total + 1:04d}"
        if not db.execute(select(Producer.id).where(Producer.code == code)).scalar_one_or_none():
            return code
        total += 1


def _decorate(db: Session, producers: list[Producer]) -> list[ProducerOut]:
    if not producers:
        return []
    ids = [p.id for p in producers]
    units = dict(
        db.execute(
            select(FarmUnit.producer_id, func.count(FarmUnit.id))
            .where(FarmUnit.producer_id.in_(ids))
            .group_by(FarmUnit.producer_id)
        ).all()
    )
    plots = dict(
        db.execute(
            select(FarmUnit.producer_id, func.count(Plot.id))
            .join(Plot, Plot.farm_unit_id == FarmUnit.id)
            .where(FarmUnit.producer_id.in_(ids))
            .group_by(FarmUnit.producer_id)
        ).all()
    )
    out = []
    for producer in producers:
        payload = ProducerOut.model_validate(producer)
        payload.farm_units_count = int(units.get(producer.id, 0))
        payload.plots_count = int(plots.get(producer.id, 0))
        out.append(payload)
    return out


@router.get("", response_model=Page[ProducerOut], summary="Listar productores")
def list_producers(
    db: Session = Depends(get_db),
    pagination: Pagination = Depends(),
    q: str | None = Query(None, description="Nombre, documento, código u organización"),
    department: str | None = None,
    province: str | None = None,
    status_filter: str | None = Query(None, alias="status"),
    order_by: str = Query("created_at", pattern="^(created_at|full_name|total_area_ha|code)$"),
    user: User = Depends(require("producers:read")),
):
    stmt = select(Producer)
    if q:
        pattern = f"%{q.lower()}%"
        stmt = stmt.where(
            or_(
                Producer.full_name.ilike(pattern),
                Producer.doc_number.ilike(pattern),
                Producer.code.ilike(pattern),
                Producer.organization.ilike(pattern),
                Producer.district.ilike(pattern),
            )
        )
    if department:
        stmt = stmt.where(Producer.department == department)
    if province:
        stmt = stmt.where(Producer.province == province)
    if status_filter:
        stmt = stmt.where(Producer.status == status_filter)
    column = getattr(Producer, order_by)
    stmt = stmt.order_by(column.desc() if order_by == "created_at" else column.asc())
    result = paginate(db, stmt, pagination.page, pagination.page_size)
    result["items"] = _decorate(db, result["items"])
    return result


@router.post("", response_model=ProducerOut, status_code=status.HTTP_201_CREATED, summary="Registrar productor")
def create_producer(
    payload: ProducerCreate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("producers:write")),
):
    if db.execute(
        select(Producer.id).where(Producer.doc_number == payload.doc_number)
    ).scalar_one_or_none():
        raise HTTPException(status_code=409, detail="El documento ya está registrado")
    producer = Producer(**payload.model_dump(), code=_next_code(db), created_by=current.id)
    db.add(producer)
    db.commit()
    db.refresh(producer)
    log_event(
        db, user=current, module="productores", action="registro de productor",
        operation_type="creacion", entity="producers", entity_id=producer.id,
        ip_address=client_ip(request), detail=f"{producer.code} · {producer.full_name}", commit=True,
    )
    return _decorate(db, [producer])[0]


@router.get("/{producer_id}", response_model=ProducerOut, summary="Consultar productor")
def get_producer(
    producer_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require("producers:read")),
):
    producer = get_or_404(db, Producer, producer_id, "Productor")
    return _decorate(db, [producer])[0]


@router.patch("/{producer_id}", response_model=ProducerOut, summary="Actualizar productor")
def update_producer(
    producer_id: int,
    payload: ProducerUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("producers:write")),
):
    producer = get_or_404(db, Producer, producer_id, "Productor")
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(producer, key, value)
    db.commit()
    db.refresh(producer)
    log_event(
        db, user=current, module="productores", action="modificación de productor",
        operation_type="modificacion", entity="producers", entity_id=producer.id,
        ip_address=client_ip(request), detail=", ".join(data.keys()) or "sin cambios", commit=True,
    )
    return _decorate(db, [producer])[0]


@router.delete("/{producer_id}", response_model=Message, summary="Eliminar productor")
def delete_producer(
    producer_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("producers:write")),
):
    producer = get_or_404(db, Producer, producer_id, "Productor")
    plots = db.execute(
        select(func.count(Plot.id))
        .join(FarmUnit, Plot.farm_unit_id == FarmUnit.id)
        .where(FarmUnit.producer_id == producer.id)
    ).scalar_one()
    if plots:
        producer.status = "inactivo"
        db.commit()
        log_event(
            db, user=current, module="productores",
            action="desactivación de productor (tiene lotes asociados)",
            operation_type="modificacion", entity="producers", entity_id=producer.id,
            ip_address=client_ip(request), detail=f"{plots} lotes conservados", commit=True,
        )
        return Message(
            detail="El productor tiene lotes asociados: se desactivó en lugar de eliminarse "
            "para preservar la integridad referencial."
        )
    db.delete(producer)
    db.commit()
    log_event(
        db, user=current, module="productores", action="eliminación de productor",
        operation_type="eliminacion", entity="producers", entity_id=producer_id,
        ip_address=client_ip(request), commit=True,
    )
    return Message(detail="Productor eliminado")
