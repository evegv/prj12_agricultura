"""Unidades productivas."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.common import Pagination, get_or_404, paginate
from app.core.db import get_db
from app.core.security import client_ip, require
from app.models import FarmUnit, Plot, Producer, User
from app.schemas import (
    FarmUnitCreate,
    FarmUnitOut,
    FarmUnitUpdate,
    Message,
    Page,
)
from app.services.audit import log_event

router = APIRouter(prefix="/farm-units", tags=["Unidades productivas"])


def _decorate(db: Session, units: list[FarmUnit]) -> list[FarmUnitOut]:
    if not units:
        return []
    ids = [u.id for u in units]
    counts = dict(
        db.execute(
            select(Plot.farm_unit_id, func.count(Plot.id))
            .where(Plot.farm_unit_id.in_(ids))
            .group_by(Plot.farm_unit_id)
        ).all()
    )
    out = []
    for unit in units:
        payload = FarmUnitOut.model_validate(unit)
        payload.plots_count = int(counts.get(unit.id, 0))
        payload.producer_name = unit.producer.full_name if unit.producer else None
        out.append(payload)
    return out


@router.get("", response_model=Page[FarmUnitOut], summary="Listar unidades productivas")
def list_units(
    db: Session = Depends(get_db),
    pagination: Pagination = Depends(),
    q: str | None = Query(None),
    producer_id: int | None = None,
    department: str | None = None,
    user: User = Depends(require("plots:read")),
):
    stmt = select(FarmUnit)
    if q:
        pattern = f"%{q.lower()}%"
        stmt = stmt.where(FarmUnit.name.ilike(pattern) | FarmUnit.code.ilike(pattern))
    if producer_id:
        stmt = stmt.where(FarmUnit.producer_id == producer_id)
    if department:
        stmt = stmt.where(FarmUnit.department == department)
    stmt = stmt.order_by(FarmUnit.id.desc())
    result = paginate(db, stmt, pagination.page, pagination.page_size)
    result["items"] = _decorate(db, result["items"])
    return result


@router.post("", response_model=FarmUnitOut, status_code=status.HTTP_201_CREATED, summary="Registrar unidad productiva")
def create_unit(
    payload: FarmUnitCreate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("plots:write")),
):
    get_or_404(db, Producer, payload.producer_id, "Productor")
    exists = db.execute(
        select(FarmUnit.id).where(
            FarmUnit.producer_id == payload.producer_id, FarmUnit.code == payload.code
        )
    ).scalar_one_or_none()
    if exists:
        raise HTTPException(status_code=409, detail="El código de unidad ya existe para este productor")
    unit = FarmUnit(**payload.model_dump())
    db.add(unit)
    db.commit()
    db.refresh(unit)
    log_event(
        db, user=current, module="unidades productivas", action="registro de unidad productiva",
        operation_type="creacion", entity="farm_units", entity_id=unit.id,
        ip_address=client_ip(request), detail=unit.code, commit=True,
    )
    return _decorate(db, [unit])[0]


@router.patch("/{unit_id}", response_model=FarmUnitOut, summary="Actualizar unidad productiva")
def update_unit(
    unit_id: int,
    payload: FarmUnitUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("plots:write")),
):
    unit = get_or_404(db, FarmUnit, unit_id, "Unidad productiva")
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(unit, key, value)
    db.commit()
    db.refresh(unit)
    log_event(
        db, user=current, module="unidades productivas", action="modificación de unidad productiva",
        operation_type="modificacion", entity="farm_units", entity_id=unit.id,
        ip_address=client_ip(request), detail=", ".join(data.keys()) or "sin cambios", commit=True,
    )
    return _decorate(db, [unit])[0]


@router.delete("/{unit_id}", response_model=Message, summary="Eliminar unidad productiva")
def delete_unit(
    unit_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("plots:write")),
):
    unit = get_or_404(db, FarmUnit, unit_id, "Unidad productiva")
    plots = db.execute(select(func.count(Plot.id)).where(Plot.farm_unit_id == unit.id)).scalar_one()
    if plots:
        raise HTTPException(
            status_code=409,
            detail=f"La unidad tiene {plots} lotes registrados; elimine o reasigne los lotes primero",
        )
    db.delete(unit)
    db.commit()
    log_event(
        db, user=current, module="unidades productivas", action="eliminación de unidad productiva",
        operation_type="eliminacion", entity="farm_units", entity_id=unit_id,
        ip_address=client_ip(request), commit=True,
    )
    return Message(detail="Unidad productiva eliminada")
