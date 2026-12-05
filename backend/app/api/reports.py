"""Generación y descarga de reportes."""
from __future__ import annotations

from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import Pagination, paginate
from app.core.db import get_db
from app.core.security import client_ip, require
from app.models import Report, User
from app.schemas import Page, ReportOut, ReportRequest
from app.services.audit import log_event
from app.services.reports import REPORT_TYPES, generate

router = APIRouter(prefix="/reports", tags=["Reportes"])


@router.get("/types", summary="Tipos de reporte disponibles")
def report_types(user: User = Depends(require("reports:read"))):
    return [
        {
            "code": code,
            "label": meta["label"],
            "scope": meta["scope"],
            "formats": ["pdf", "docx", "xlsx"],
        }
        for code, meta in REPORT_TYPES.items()
    ]


@router.post("", response_model=dict, status_code=status.HTTP_201_CREATED, summary="Generar reporte")
def create_report(
    payload: ReportRequest,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("reports:generate")),
):
    if payload.kind not in REPORT_TYPES:
        raise HTTPException(status_code=422, detail="Tipo de reporte no válido")
    filters = dict(payload.filters)
    for key in ("date_from", "date_to", "period_a", "period_b"):
        value = filters.get(key)
        if isinstance(value, str) and value:
            try:
                filters[key] = date.fromisoformat(value)
            except ValueError as exc:
                raise HTTPException(
                    status_code=422, detail=f"Fecha inválida en el filtro {key}"
                ) from exc
    try:
        path, data = generate(db, payload.kind, payload.fmt, filters, payload.title)
    except Exception as exc:  # noqa: BLE001
        log_event(
            db, user=current, module="reportes", action="generación de reporte fallida",
            operation_type="creacion", ip_address=client_ip(request), result="fallido",
            detail=str(exc)[:400], commit=True,
        )
        raise HTTPException(
            status_code=500, detail="No se pudo generar el reporte. Revise los filtros aplicados."
        ) from exc

    record = Report(
        kind=payload.kind,
        title=data["title"],
        fmt=payload.fmt,
        params={k: str(v) for k, v in filters.items()},
        file_path=str(path),
        generated_by=current.id,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    log_event(
        db, user=current, module="reportes", action=f"generación de reporte {payload.kind}",
        operation_type="creacion", entity="reports", entity_id=record.id,
        ip_address=client_ip(request), detail=f"formato={payload.fmt}", commit=True,
    )
    return {
        "id": record.id,
        "title": record.title,
        "kind": record.kind,
        "fmt": record.fmt,
        "download_url": f"/api/reports/{record.id}/download",
        "kpis": data["kpis"],
        "tables": len(data["tables"]),
        "figures": len(data["figures"]),
        "generated_at": record.created_at.isoformat() if record.created_at else None,
    }


@router.get("", response_model=Page[ReportOut], summary="Listar reportes generados")
def list_reports(
    db: Session = Depends(get_db),
    pagination: Pagination = Depends(),
    kind: str | None = None,
    user: User = Depends(require("reports:read")),
):
    stmt = select(Report)
    if kind:
        stmt = stmt.where(Report.kind == kind)
    stmt = stmt.order_by(Report.id.desc())
    return paginate(db, stmt, pagination.page, pagination.page_size)


@router.get("/{report_id}/download", summary="Descargar reporte")
def download_report(
    report_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(require("reports:read")),
):
    record = db.get(Report, report_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Reporte no encontrado")
    path = Path(record.file_path or "")
    if not path.exists():
        raise HTTPException(status_code=404, detail="El archivo del reporte ya no está disponible")
    media = {
        "pdf": "application/pdf",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }.get(record.fmt, "application/octet-stream")
    log_event(
        db, user=current, module="reportes", action="descarga de reporte",
        operation_type="consulta", entity="reports", entity_id=record.id,
        commit=True,
    )
    return FileResponse(path, media_type=media, filename=path.name)
