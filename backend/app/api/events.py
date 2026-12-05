"""Eventos de la cadena productiva."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.common import Pagination, get_or_404, paginate
from app.core.constants import EVENT_TYPES
from app.core.db import get_db
from app.core.security import client_ip, require
from app.models import ChainEvent, Plot, User
from app.schemas import ChainEventCreate, ChainEventOut, ChainEventUpdate, Message, Page
from app.services.audit import log_event
from app.services.traceability import recalc_plot, compute_traceability

router = APIRouter(prefix="/events", tags=["Trazabilidad"])


def _decorate(db: Session, events: list[ChainEvent]) -> list[ChainEventOut]:
    if not events:
        return []
    plot_ids = {e.plot_id for e in events}
    codes = {
        p.id: p.code for p in db.execute(select(Plot).where(Plot.id.in_(plot_ids))).scalars()
    }
    out = []
    for event in events:
        payload = ChainEventOut.model_validate(event)
        payload.plot_code = codes.get(event.plot_id)
        out.append(payload)
    return out


@router.get("/catalog", summary="Catálogo de tipos de evento")
def event_catalog(user: User = Depends(require("events:read"))):
    return [{"code": code, "label": label} for code, label in EVENT_TYPES.items()]


@router.get("", response_model=Page[ChainEventOut], summary="Listar eventos")
def list_events(
    db: Session = Depends(get_db),
    pagination: Pagination = Depends(),
    plot_id: int | None = None,
    event_type: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    is_verified: bool | None = None,
    q: str | None = Query(None),
    user: User = Depends(require("events:read")),
):
    stmt = select(ChainEvent)
    if plot_id:
        stmt = stmt.where(ChainEvent.plot_id == plot_id)
    if event_type:
        stmt = stmt.where(ChainEvent.event_type == event_type)
    if date_from:
        stmt = stmt.where(ChainEvent.event_date >= date_from)
    if date_to:
        stmt = stmt.where(ChainEvent.event_date <= date_to)
    if is_verified is not None:
        stmt = stmt.where(ChainEvent.is_verified == is_verified)
    if q:
        pattern = f"%{q.lower()}%"
        stmt = stmt.where(
            or_(
                ChainEvent.responsible.ilike(pattern),
                ChainEvent.description.ilike(pattern),
                ChainEvent.counterpart.ilike(pattern),
            )
        )
    stmt = stmt.order_by(ChainEvent.event_date.desc(), ChainEvent.id.desc())
    result = paginate(db, stmt, pagination.page, pagination.page_size)
    result["items"] = _decorate(db, result["items"])
    return result


@router.post("", response_model=ChainEventOut, status_code=status.HTTP_201_CREATED, summary="Registrar evento")
def create_event(
    payload: ChainEventCreate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("events:write")),
):
    plot = get_or_404(db, Plot, payload.plot_id, "Lote")
    if payload.event_type not in EVENT_TYPES:
        raise HTTPException(status_code=422, detail="Tipo de evento no reconocido")
    duplicate = db.execute(
        select(ChainEvent.id).where(
            ChainEvent.plot_id == plot.id,
            ChainEvent.event_type == payload.event_type,
            ChainEvent.event_date == payload.event_date,
        )
    ).scalar_one_or_none()
    if duplicate:
        raise HTTPException(
            status_code=409, detail="Ya existe un evento de ese tipo en esa fecha para el lote"
        )
    event = ChainEvent(**payload.model_dump(), created_by=current.id)
    db.add(event)
    db.flush()
    status_now = recalc_plot(db, plot)
    db.commit()
    db.refresh(event)
    log_event(
        db, user=current, module="trazabilidad", action=f"registro de evento ({payload.event_type})",
        operation_type="creacion", entity="chain_events", entity_id=event.id,
        ip_address=client_ip(request),
        detail=f"lote {plot.code} · {payload.event_date} · trazabilidad={status_now}", commit=True,
    )
    return _decorate(db, [event])[0]


@router.patch("/{event_id}", response_model=ChainEventOut, summary="Actualizar evento")
def update_event(
    event_id: int,
    payload: ChainEventUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("events:write")),
):
    event = get_or_404(db, ChainEvent, event_id, "Evento")
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(event, key, value)
    plot = get_or_404(db, Plot, event.plot_id, "Lote")
    recalc_plot(db, plot)
    db.commit()
    db.refresh(event)
    log_event(
        db, user=current, module="trazabilidad", action="modificación de evento",
        operation_type="modificacion", entity="chain_events", entity_id=event.id,
        ip_address=client_ip(request), detail=", ".join(data.keys()) or "sin cambios", commit=True,
    )
    return _decorate(db, [event])[0]


@router.post("/{event_id}/verify", response_model=ChainEventOut, summary="Verificar evento")
def verify_event(
    event_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("events:write", "risks:review")),
):
    event = get_or_404(db, ChainEvent, event_id, "Evento")
    event.is_verified = True
    db.commit()
    db.refresh(event)
    log_event(
        db, user=current, module="trazabilidad", action="verificación de evento",
        operation_type="modificacion", entity="chain_events", entity_id=event.id,
        ip_address=client_ip(request), commit=True,
    )
    return _decorate(db, [event])[0]


@router.delete("/{event_id}", response_model=Message, summary="Eliminar evento")
def delete_event(
    event_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("events:write")),
):
    event = get_or_404(db, ChainEvent, event_id, "Evento")
    plot = get_or_404(db, Plot, event.plot_id, "Lote")
    plot_id, plot_code = plot.id, plot.code
    db.delete(event)
    db.flush()
    db.refresh(plot)
    recalc_plot(db, plot)
    db.commit()
    log_event(
        db, user=current, module="trazabilidad", action="eliminación de evento",
        operation_type="eliminacion", entity="chain_events", entity_id=event_id,
        ip_address=client_ip(request), detail=f"lote {plot_code}", commit=True,
    )
    return Message(detail="Evento eliminado y trazabilidad recalculada")


@router.get("/plot/{plot_id}/completeness", summary="Estado de completitud del lote")
def plot_completeness(
    plot_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require("events:read")),
):
    plot = get_or_404(db, Plot, plot_id, "Lote")
    status_value, details = compute_traceability(plot)
    return {"plot_id": plot_id, "plot_code": plot.code, "status": status_value, **details}
