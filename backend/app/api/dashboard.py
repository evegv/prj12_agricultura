"""Panel principal, catálogos y auditoría."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.common import Pagination, paginate
from app.core.constants import (
    ALERT_TYPES,
    CROPS,
    DEPARTMENTS,
    DOCUMENT_TYPES,
    EVENT_TYPES,
    RISK_LEVEL_LABELS,
    RISK_LEVELS,
    VERIFICATION_STATUS,
)
from app.core.db import get_db
from app.core.security import require
from app.models import AuditLog, Producer, User
from app.schemas import AuditOut, Page
from app.services.audit import verify_chain
from app.services.dashboard import build_dashboard

router = APIRouter(tags=["Panel y auditoría"])


@router.get("/dashboard", summary="Indicadores y series del panel principal")
def dashboard(
    department: str | None = Query(None),
    crop: str | None = Query(None),
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(require("dashboard:read")),
):
    return build_dashboard(db, department=department, crop=crop, date_from=date_from, date_to=date_to)


@router.get("/meta/catalogs", summary="Catálogos de referencia para formularios y filtros")
def catalogs(
    db: Session = Depends(get_db),
    user: User = Depends(require("dashboard:read")),
):
    departments = [
        row[0] for row in db.execute(select(Producer.department).distinct().order_by(Producer.department)).all()
    ]
    return {
        "event_types": [{"code": c, "label": l} for c, l in EVENT_TYPES.items()],
        "document_types": [{"code": c, "label": l} for c, l in DOCUMENT_TYPES.items()],
        "risk_levels": [{"code": c, "label": RISK_LEVEL_LABELS[c]} for c in RISK_LEVELS],
        "alert_types": [{"code": c, "label": l} for c, l in ALERT_TYPES.items()],
        "verification_status": list(VERIFICATION_STATUS),
        "crops": list(CROPS),
        "departments": departments or list(DEPARTMENTS),
        "provinces": {d: p for d, p in DEPARTMENTS.items()},
    }


@router.get("/audit", response_model=Page[AuditOut], summary="Consultar bitácora")
def list_audit(
    db: Session = Depends(get_db),
    pagination: Pagination = Depends(),
    user_email: str | None = None,
    module: str | None = None,
    operation_type: str | None = None,
    result: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    q: str | None = Query(None),
    current: User = Depends(require("audit:read")),
):
    stmt = select(AuditLog)
    if user_email:
        stmt = stmt.where(AuditLog.user_email.ilike(f"%{user_email.lower()}%"))
    if module:
        stmt = stmt.where(AuditLog.module == module)
    if operation_type:
        stmt = stmt.where(AuditLog.operation_type == operation_type)
    if result:
        stmt = stmt.where(AuditLog.result == result)
    if date_from:
        stmt = stmt.where(AuditLog.occurred_at >= date_from)
    if date_to:
        stmt = stmt.where(AuditLog.occurred_at < date_to)
    if q:
        pattern = f"%{q.lower()}%"
        stmt = stmt.where(or_(AuditLog.action.ilike(pattern), AuditLog.detail.ilike(pattern)))
    stmt = stmt.order_by(AuditLog.id.desc())
    return paginate(db, stmt, pagination.page, pagination.page_size)


@router.get("/audit/verify", summary="Verificar integridad de la cadena de auditoría")
def audit_verify(
    db: Session = Depends(get_db),
    current: User = Depends(require("audit:read")),
):
    return verify_chain(db)


@router.get("/audit/stats", summary="Estadísticas de actividad")
def audit_stats(
    db: Session = Depends(get_db),
    current: User = Depends(require("audit:read")),
):
    by_module = db.execute(
        select(AuditLog.module, func.count(AuditLog.id))
        .group_by(AuditLog.module)
        .order_by(func.count(AuditLog.id).desc())
    ).all()
    by_operation = db.execute(
        select(AuditLog.operation_type, func.count(AuditLog.id))
        .group_by(AuditLog.operation_type)
        .order_by(func.count(AuditLog.id).desc())
    ).all()
    total = db.execute(select(func.count(AuditLog.id))).scalar_one()
    failures = db.execute(
        select(func.count(AuditLog.id)).where(AuditLog.result != "exito")
    ).scalar_one()
    return {
        "total": int(total),
        "failures": int(failures),
        "by_module": [{"module": row[0], "count": int(row[1])} for row in by_module],
        "by_operation": [{"operation": row[0], "count": int(row[1])} for row in by_operation],
    }
