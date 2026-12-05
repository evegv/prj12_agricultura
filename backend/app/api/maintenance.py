"""Mantenimiento de datos y monitoreo operativo."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import client_ip, require
from app.models import User
from app.schemas import MaintenanceResult
from app.services.audit import log_event
from app.services.maintenance import maintenance_status, run_maintenance

router = APIRouter(prefix="/maintenance", tags=["Mantenimiento"])


@router.get("/status", summary="Estado de actualización de los datos derivados")
def status(
    db: Session = Depends(get_db),
    user: User = Depends(require("maintenance:run", "ml:read")),
):
    return maintenance_status(db)


@router.post("/run", response_model=MaintenanceResult, summary="Ejecutar mantenimiento de datos")
def run(
    request: Request,
    stale_days: int = Query(90, ge=1, le=3650, description="Antigüedad máxima de una evaluación"),
    limit: int = Query(200, ge=1, le=2000),
    db: Session = Depends(get_db),
    current: User = Depends(require("maintenance:run")),
):
    result = run_maintenance(db, stale_days=stale_days, limit=limit)
    log_event(
        db, user=current, module="mantenimiento", action="mantenimiento de datos ejecutado",
        operation_type="modificacion", ip_address=client_ip(request),
        detail=(
            f"trazabilidad={result['traceability_updated']} · "
            f"evaluados={result['plots_evaluated']} · "
            f"alertas+={result['alerts_created']} · alertas-={result['alerts_closed']}"
        ),
        commit=True,
    )
    return result
