"""Alertas generadas por IA y reglas de auditoría."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import Pagination, get_or_404, paginate
from app.core.db import get_db
from app.core.security import client_ip, require
from app.models import Alert, Plot, User
from app.schemas import AlertOut, AlertUpdate, Page
from app.services.alerts import generate_alerts
from app.services.audit import log_event

router = APIRouter(prefix="/alerts", tags=["Alertas"])


def _decorate(db: Session, alerts: list[Alert]) -> list[AlertOut]:
    if not alerts:
        return []
    codes = {
        p.id: p.code
        for p in db.execute(select(Plot).where(Plot.id.in_({a.plot_id for a in alerts if a.plot_id}))).scalars()
    }
    out = []
    for alert in alerts:
        payload = AlertOut.model_validate(alert)
        payload.plot_code = codes.get(alert.plot_id) if alert.plot_id else None
        out.append(payload)
    return out


@router.get("", response_model=Page[AlertOut], summary="Listar alertas")
def list_alerts(
    db: Session = Depends(get_db),
    pagination: Pagination = Depends(),
    alert_type: str | None = None,
    severity: str | None = Query(None, description="baja|media|alta|critica"),
    status_filter: str | None = Query(None, alias="status"),
    plot_id: int | None = None,
    user: User = Depends(require("alerts:read")),
):
    stmt = select(Alert)
    if alert_type:
        stmt = stmt.where(Alert.alert_type == alert_type)
    if severity:
        stmt = stmt.where(Alert.severity == severity)
    if status_filter:
        stmt = stmt.where(Alert.status == status_filter)
    if plot_id:
        stmt = stmt.where(Alert.plot_id == plot_id)
    stmt = stmt.order_by(Alert.created_at.desc())
    result = paginate(db, stmt, pagination.page, pagination.page_size)
    result["items"] = _decorate(db, result["items"])
    return result


@router.post("/generate", summary="Generar alertas a partir de evaluaciones y reglas")
def generate(
    request: Request,
    limit: int = Query(200, ge=1, le=1000),
    db: Session = Depends(get_db),
    current: User = Depends(require("alerts:write")),
):
    plots = db.execute(select(Plot.id).order_by(Plot.id).limit(limit)).scalars().all()
    created = generate_alerts(db, plots)
    log_event(
        db, user=current, module="alertas", action="generación automática de alertas",
        operation_type="creacion", ip_address=client_ip(request),
        detail=f"{len(created)} alertas nuevas", commit=True,
    )
    return {
        "created": len(created),
        "alerts": [
            {
                "id": alert.id,
                "plot_id": alert.plot_id,
                "alert_type": alert.alert_type,
                "severity": alert.severity,
                "title": alert.title,
            }
            for alert in created
        ],
    }


@router.get("/{alert_id}", response_model=AlertOut, summary="Consultar alerta")
def get_alert(
    alert_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require("alerts:read")),
):
    return _decorate(db, [get_or_404(db, Alert, alert_id, "Alerta")])[0]


@router.patch("/{alert_id}", response_model=AlertOut, summary="Actualizar estado de la alerta")
def update_alert(
    alert_id: int,
    payload: AlertUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("alerts:write")),
):
    alert = get_or_404(db, Alert, alert_id, "Alerta")
    alert.status = payload.status
    if payload.status in {"resuelta", "descartada"}:
        alert.resolved_at = datetime.now(timezone.utc)
        alert.resolved_by = current.id
    db.commit()
    db.refresh(alert)
    log_event(
        db, user=current, module="alertas", action=f"cambio de estado de alerta: {payload.status}",
        operation_type="modificacion", entity="alerts", entity_id=alert.id,
        ip_address=client_ip(request), commit=True,
    )
    return _decorate(db, [alert])[0]
