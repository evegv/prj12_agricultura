"""Módulo 04 · Validación de grupos y calidad de datos."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.common import Pagination, get_or_404, paginate
from app.core.config import settings
from app.core.db import get_db
from app.core.security import client_ip, require
from app.models import User
from app.models_images import Image, ImageDataset, ImageValidation, ImageValidationRun
from app.schemas_images import ValidationRunRequest
from app.services import image_quality, image_reports
from app.services.audit import log_event

router = APIRouter(prefix="/image-validation", tags=["Fase 1 · Validación de calidad"])


def _run_payload(run: ImageValidationRun) -> dict:
    """Aplana el reporte para que el cliente no tenga que conocer su estructura interna."""
    detail = run.report or {}
    return {
        "id": run.id,
        "dataset_id": run.dataset_id,
        "scope": run.scope,
        "status": run.status,
        "totals": run.totals or detail.get("totals", {}),
        "problems": detail.get("problems", []),
        "groups": detail.get("groups", []),
        "recommendations": detail.get("recommendations", []),
        "criteria": detail.get("criteria", ""),
        "limitations": detail.get("limitations", ""),
        "thresholds": detail.get("thresholds", {}),
        "generated_at": detail.get("generated_at"),
        "findings_count": run.findings_count,
        "duration_ms": run.duration_ms,
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
        "triggered_by": run.triggered_by,
        "report": detail,
    }


@router.post("/run", summary="Ejecutar la validación de un dataset")
def run_validation(
    payload: ValidationRunRequest,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("images:validate")),
):
    dataset = get_or_404(db, ImageDataset, payload.dataset_id, "Dataset")
    total = db.execute(
        select(func.count(Image.id)).where(Image.dataset_id == dataset.id)
    ).scalar_one()
    if total == 0:
        raise HTTPException(
            status_code=400,
            detail="El dataset no tiene imágenes importadas; no hay nada que validar",
        )
    result = image_quality.run_validation(db, dataset, current.id, verify_files=payload.verify_files)
    log_event(
        db, user=current, module="imagenes", action="validación de calidad y grupos",
        operation_type="modificacion", entity="image_validation_runs", entity_id=result["run_id"],
        ip_address=client_ip(request),
        detail=(
            f"{dataset.code}: {result['totals']['valid']} válidos · "
            f"{result['totals']['observed']} observados · {result['totals']['invalid']} inválidos"
        ),
        commit=True,
    )
    return result


@router.get("/runs", summary="Historial de validaciones")
def list_runs(
    db: Session = Depends(get_db),
    pagination: Pagination = Depends(),
    dataset_id: int | None = None,
    user: User = Depends(require("images:read")),
):
    stmt = select(ImageValidationRun)
    if dataset_id:
        stmt = stmt.where(ImageValidationRun.dataset_id == dataset_id)
    stmt = stmt.order_by(ImageValidationRun.id.desc())
    page = paginate(db, stmt, pagination.page, pagination.page_size)
    page["items"] = [
        {
            "id": run.id,
            "dataset_id": run.dataset_id,
            "status": run.status,
            "totals": run.totals or {},
            "findings_count": run.findings_count,
            "duration_ms": run.duration_ms,
            "started_at": run.started_at.isoformat() if run.started_at else None,
        }
        for run in page["items"]
    ]
    return page


@router.get("/runs/{run_id}", summary="Hallazgos de una ejecución de validación")
def get_run(
    run_id: int,
    db: Session = Depends(get_db),
    kind: str | None = Query(None, description="estructural | grupo | calidad_visual"),
    severity: str | None = None,
    pagination: Pagination = Depends(),
    user: User = Depends(require("images:read")),
):
    run = get_or_404(db, ImageValidationRun, run_id, "Ejecución de validación")
    payload = _run_payload(run)
    stmt = select(ImageValidation).where(ImageValidation.run_id == run.id)
    if kind:
        stmt = stmt.where(ImageValidation.kind == kind)
    if severity:
        stmt = stmt.where(ImageValidation.severity == severity)
    stmt = stmt.order_by(ImageValidation.id)
    page = paginate(db, stmt, pagination.page, pagination.page_size)
    page["items"] = [
        {
            "id": item.id,
            "image_id": item.image_id,
            "group_id": item.group_id,
            "rule": item.rule,
            "kind": item.kind,
            "severity": item.severity,
            "status": item.status,
            "detail": item.detail,
            "evidence": item.evidence,
        }
        for item in page["items"]
    ]
    payload["findings"] = page
    payload["by_kind"] = {
        row[0]: int(row[1])
        for row in db.execute(
            select(ImageValidation.kind, func.count())
            .where(ImageValidation.run_id == run.id)
            .group_by(ImageValidation.kind)
        ).all()
    }
    payload["by_rule"] = [
        {"rule": row[0], "label": image_quality.RULE_LABELS.get(row[0], row[0]), "count": int(row[1])}
        for row in db.execute(
            select(ImageValidation.rule, func.count())
            .where(ImageValidation.run_id == run.id)
            .group_by(ImageValidation.rule)
            .order_by(func.count().desc())
        ).all()
    ]
    return payload


@router.get("/report", summary="Último reporte de validación del dataset")
def latest_report(
    dataset_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require("images:read")),
):
    run = db.execute(
        select(ImageValidationRun)
        .where(ImageValidationRun.dataset_id == dataset_id, ImageValidationRun.status == "completado")
        .order_by(ImageValidationRun.id.desc())
        .limit(1)
    ).scalars().first()
    if run is None:
        raise HTTPException(
            status_code=404,
            detail="El dataset no tiene validaciones ejecutadas. Ejecute la validación primero.",
        )
    return _run_payload(run)


@router.get("/groups", summary="Análisis de grupos y categorías")
def group_analysis(
    dataset_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require("images:read")),
):
    dataset = get_or_404(db, ImageDataset, dataset_id, "Dataset")
    return image_quality.group_analysis(db, dataset)


@router.get("/export", summary="Exportar el reporte de validación")
def export_report(
    request: Request,
    dataset_id: int,
    format: str = Query("xlsx", pattern="^(csv|xlsx|pdf)$"),
    db: Session = Depends(get_db),
    current: User = Depends(require("images:export")),
):
    dataset = get_or_404(db, ImageDataset, dataset_id, "Dataset")
    run = db.execute(
        select(ImageValidationRun)
        .where(ImageValidationRun.dataset_id == dataset.id, ImageValidationRun.status == "completado")
        .order_by(ImageValidationRun.id.desc())
        .limit(1)
    ).scalars().first()
    if run is None:
        raise HTTPException(status_code=404, detail="No hay validaciones para exportar")
    report = run.report or {}
    report.setdefault("dataset", {"id": dataset.id, "code": dataset.code, "name": dataset.name})
    report.setdefault("generated_at", datetime.now(timezone.utc).isoformat())
    exports = settings.static_dir / "fase1" / "exports"
    exports.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    target = exports / f"validacion-{dataset.code}-{stamp}.{format}"
    if format == "pdf":
        image_reports.write_validation_pdf(report, target)
    elif format == "xlsx":
        image_reports.write_validation_xlsx(report, target)
    else:
        image_reports.write_validation_csv(report, target)
    log_event(
        db, user=current, module="imagenes", action="exportación de reporte de validación",
        operation_type="consulta", entity="image_validation_runs", entity_id=run.id,
        ip_address=client_ip(request), detail=f"{dataset.code} · {format}", commit=True,
    )
    media = {
        "pdf": "application/pdf",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "csv": "text/csv",
    }[format]
    return FileResponse(target, media_type=media, filename=target.name)
