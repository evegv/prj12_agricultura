"""Lotes agrícolas: registro, georreferenciación, mapa y línea de tiempo."""
from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.common import Pagination, get_or_404, paginate
from app.core.constants import DOCUMENT_TYPES, EVENT_TYPES, RISK_LEVEL_LABELS
from app.core.db import get_db
from app.core.security import client_ip, require
from app.models import ChainEvent, Document, FarmUnit, Plot, Producer, RiskAssessment, User
from app.schemas import Message, Page, PlotCreate, PlotOut, PlotUpdate
from app.services.audit import log_event
from app.services.geo import haversine_km, polygon_area_ha
from app.services.risk_engine import latest_assessments

router = APIRouter(prefix="/plots", tags=["Lotes"])


def _decorate(db: Session, plots: list[Plot]) -> list[PlotOut]:
    if not plots:
        return []
    ids = [p.id for p in plots]
    unit_ids = {p.farm_unit_id for p in plots}
    units = {
        u.id: u
        for u in db.execute(select(FarmUnit).where(FarmUnit.id.in_(unit_ids))).scalars()
    }
    producer_ids = {u.producer_id for u in units.values()}
    producers = {
        p.id: p for p in db.execute(select(Producer).where(Producer.id.in_(producer_ids))).scalars()
    }
    events = dict(
        db.execute(
            select(ChainEvent.plot_id, func.count(ChainEvent.id))
            .where(ChainEvent.plot_id.in_(ids))
            .group_by(ChainEvent.plot_id)
        ).all()
    )
    documents = dict(
        db.execute(
            select(Document.plot_id, func.count(Document.id))
            .where(Document.plot_id.in_(ids))
            .group_by(Document.plot_id)
        ).all()
    )
    risks = latest_assessments(db, ids)
    out = []
    for plot in plots:
        payload = PlotOut.model_validate(plot)
        unit = units.get(plot.farm_unit_id)
        producer = producers.get(unit.producer_id) if unit else None
        payload.producer_id = producer.id if producer else None
        payload.producer_name = producer.full_name if producer else None
        payload.farm_unit_name = unit.name if unit else None
        payload.department = unit.department if unit else None
        payload.district = unit.district if unit else None
        payload.events_count = int(events.get(plot.id, 0))
        payload.documents_count = int(documents.get(plot.id, 0))
        risk = risks.get(plot.id)
        payload.last_risk_level = risk.risk_level if risk else None
        out.append(payload)
    return out


@router.get("", response_model=Page[PlotOut], summary="Listar lotes")
def list_plots(
    db: Session = Depends(get_db),
    pagination: Pagination = Depends(),
    q: str | None = Query(None),
    producer_id: int | None = None,
    farm_unit_id: int | None = None,
    crop: str | None = None,
    department: str | None = None,
    traceability_status: str | None = None,
    verification_status: str | None = None,
    user: User = Depends(require("plots:read")),
):
    stmt = select(Plot)
    if q:
        pattern = f"%{q.lower()}%"
        stmt = stmt.where(or_(Plot.code.ilike(pattern), Plot.name.ilike(pattern), Plot.crop.ilike(pattern)))
    if farm_unit_id:
        stmt = stmt.where(Plot.farm_unit_id == farm_unit_id)
    if producer_id:
        stmt = stmt.join(FarmUnit, Plot.farm_unit_id == FarmUnit.id).where(
            FarmUnit.producer_id == producer_id
        )
    if crop:
        stmt = stmt.where(Plot.crop == crop)
    if department:
        stmt = stmt.join(FarmUnit, Plot.farm_unit_id == FarmUnit.id).where(
            FarmUnit.department == department
        )
    if traceability_status:
        stmt = stmt.where(Plot.traceability_status == traceability_status)
    if verification_status:
        stmt = stmt.where(Plot.verification_status == verification_status)
    stmt = stmt.order_by(Plot.id.desc())
    result = paginate(db, stmt, pagination.page, pagination.page_size)
    result["items"] = _decorate(db, result["items"])
    return result


@router.get("/map", summary="Datos georreferenciados para el mapa")
def plot_map(
    db: Session = Depends(get_db),
    department: str | None = None,
    crop: str | None = None,
    risk_level: str | None = None,
    user: User = Depends(require("plots:read")),
):
    stmt = select(Plot).join(FarmUnit, Plot.farm_unit_id == FarmUnit.id)
    if department:
        stmt = stmt.where(FarmUnit.department == department)
    if crop:
        stmt = stmt.where(Plot.crop == crop)
    plots = db.execute(stmt.order_by(Plot.id)).scalars().all()
    risks = latest_assessments(db, [p.id for p in plots])
    features = []
    for plot in plots:
        risk = risks.get(plot.id)
        level = risk.risk_level if risk else "sin_evaluar"
        if risk_level and level != risk_level:
            continue
        unit = plot.farm_unit
        features.append(
            {
                "id": plot.id,
                "code": plot.code,
                "name": plot.name,
                "crop": plot.crop,
                "area_ha": float(plot.area_ha),
                "lat": float(plot.latitude),
                "lon": float(plot.longitude),
                "geometry": plot.geometry_wkt,
                "traceability_status": plot.traceability_status,
                "verification_status": plot.verification_status,
                "risk_level": level,
                "risk_label": RISK_LEVEL_LABELS.get(level, "Sin evaluar"),
                "producer": unit.producer.full_name if unit and unit.producer else None,
                "department": unit.department if unit else None,
                "district": unit.district if unit else None,
            }
        )
    return {"total": len(features), "features": features}


@router.post("", response_model=PlotOut, status_code=status.HTTP_201_CREATED, summary="Registrar lote")
def create_plot(
    payload: PlotCreate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("plots:write")),
):
    unit = get_or_404(db, FarmUnit, payload.farm_unit_id, "Unidad productiva")
    if db.execute(select(Plot.id).where(Plot.code == payload.code)).scalar_one_or_none():
        raise HTTPException(status_code=409, detail="El código de lote ya existe")
    data = payload.model_dump()
    polygon_ha = polygon_area_ha(data["geometry_wkt"]) if data.get("geometry_wkt") else None
    if polygon_ha and abs(polygon_ha - data["area_ha"]) / data["area_ha"] > 0.25:
        raise HTTPException(
            status_code=422,
            detail=(
                f"El área declarada ({data['area_ha']} ha) difiere más de 25% del polígono "
                f"({polygon_ha:.2f} ha). Corrija la geometría o el área."
            ),
        )
    plot = Plot(**data, qr_token=f"SYMOS-{secrets.token_hex(8).upper()}")
    db.add(plot)
    db.commit()
    db.refresh(plot)
    log_event(
        db, user=current, module="lotes", action="registro de lote",
        operation_type="creacion", entity="plots", entity_id=plot.id,
        ip_address=client_ip(request),
        detail=f"{plot.code} · {unit.code} · {plot.area_ha} ha", commit=True,
    )
    return _decorate(db, [plot])[0]


@router.get("/{plot_id}", response_model=PlotOut, summary="Consultar lote")
def get_plot(
    plot_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require("plots:read")),
):
    return _decorate(db, [get_or_404(db, Plot, plot_id, "Lote")])[0]


@router.patch("/{plot_id}", response_model=PlotOut, summary="Actualizar lote")
def update_plot(
    plot_id: int,
    payload: PlotUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("plots:write")),
):
    plot = get_or_404(db, Plot, plot_id, "Lote")
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(plot, key, value)
    db.commit()
    db.refresh(plot)
    log_event(
        db, user=current, module="lotes", action="modificación de lote",
        operation_type="modificacion", entity="plots", entity_id=plot.id,
        ip_address=client_ip(request), detail=", ".join(data.keys()) or "sin cambios", commit=True,
    )
    return _decorate(db, [plot])[0]


@router.delete("/{plot_id}", response_model=Message, summary="Eliminar lote")
def delete_plot(
    plot_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("plots:write")),
):
    plot = get_or_404(db, Plot, plot_id, "Lote")
    events = db.execute(select(func.count(ChainEvent.id)).where(ChainEvent.plot_id == plot.id)).scalar_one()
    if events:
        plot.status = "inactivo"
        db.commit()
        log_event(
            db, user=current, module="lotes",
            action="desactivación de lote (tiene eventos registrados)",
            operation_type="modificacion", entity="plots", entity_id=plot.id,
            ip_address=client_ip(request), commit=True,
        )
        return Message(
            detail="El lote tiene eventos de trazabilidad: se desactivó para preservar la evidencia."
        )
    db.delete(plot)
    db.commit()
    log_event(
        db, user=current, module="lotes", action="eliminación de lote",
        operation_type="eliminacion", entity="plots", entity_id=plot_id,
        ip_address=client_ip(request), commit=True,
    )
    return Message(detail="Lote eliminado")


@router.get("/{plot_id}/timeline", summary="Línea de tiempo completa del lote")
def plot_timeline(
    plot_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require("events:read")),
):
    plot = get_or_404(db, Plot, plot_id, "Lote")
    events = (
        db.execute(
            select(ChainEvent).where(ChainEvent.plot_id == plot.id).order_by(ChainEvent.event_date)
        )
        .scalars()
        .all()
    )
    documents = db.execute(select(Document).where(Document.plot_id == plot.id)).scalars().all()
    risks = db.execute(
        select(RiskAssessment)
        .where(RiskAssessment.plot_id == plot.id)
        .order_by(RiskAssessment.assessed_at.desc())
        .limit(5)
    ).scalars().all()
    unit = plot.farm_unit
    nodes = [
        {
            "kind": "origen",
            "date": plot.establishment_date.isoformat() if plot.establishment_date else None,
            "title": f"Lote {plot.code} establecido",
            "detail": f"{plot.crop} · {plot.area_ha} ha",
        }
    ]
    for event in events:
        nodes.append(
            {
                "kind": "evento",
                "id": event.id,
                "date": event.event_date.isoformat(),
                "title": EVENT_TYPES.get(event.event_type, event.event_type),
                "detail": event.description or "",
                "responsible": event.responsible,
                "location": event.location_name,
                "document_ref": event.document_ref,
                "verified": event.is_verified,
                "quantity_kg": float(event.quantity_kg) if event.quantity_kg else None,
                "lat": float(event.latitude) if event.latitude else None,
                "lon": float(event.longitude) if event.longitude else None,
            }
        )
    for document in documents:
        nodes.append(
            {
                "kind": "documento",
                "date": document.issued_date.isoformat() if document.issued_date else None,
                "title": DOCUMENT_TYPES.get(document.doc_type, document.doc_type),
                "detail": document.title,
                "status": document.status,
            }
        )
    for risk in risks:
        nodes.append(
            {
                "kind": "riesgo",
                "date": risk.assessed_at.date().isoformat() if risk.assessed_at else None,
                "title": f"Evaluación de riesgo: {RISK_LEVEL_LABELS.get(risk.risk_level, risk.risk_level)}",
                "detail": f"Puntaje {risk.risk_score:.1f}/100 · confianza {risk.confidence:.0%}",
                "status": risk.status,
            }
        )
    nodes.sort(key=lambda node: (node["date"] or "", node["kind"]))
    return {
        "plot": {
            "id": plot.id,
            "code": plot.code,
            "name": plot.name,
            "crop": plot.crop,
            "area_ha": float(plot.area_ha),
            "latitude": float(plot.latitude),
            "longitude": float(plot.longitude),
            "traceability_status": plot.traceability_status,
            "verification_status": plot.verification_status,
            "qr_token": plot.qr_token,
            "producer": unit.producer.full_name if unit and unit.producer else None,
            "department": unit.department if unit else None,
            "district": unit.district if unit else None,
        },
        "nodes": nodes,
        "required_event_types": list(EVENT_TYPES),
        "documents": [
            {
                "id": d.id,
                "type": d.doc_type,
                "title": d.title,
                "status": d.status,
                "issued_date": d.issued_date.isoformat() if d.issued_date else None,
                "expiry_date": d.expiry_date.isoformat() if d.expiry_date else None,
            }
            for d in documents
        ],
        "geo_check": {
            "declared_vs_plot_km": round(
                haversine_km(
                    float(unit.producer.latitude), float(unit.producer.longitude),
                    float(plot.latitude), float(plot.longitude),
                ), 3,
            )
            if unit and unit.producer and unit.producer.latitude is not None
            else None
        },
    }
