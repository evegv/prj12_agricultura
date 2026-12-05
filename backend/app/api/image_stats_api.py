"""Módulo 05 · Análisis estadístico descriptivo, interpretabilidad y reportes."""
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
from app.models_images import Image, ImageDataset, ImageStatResult
from app.schemas_images import StatRunRequest
from app.services import image_reports, image_stats
from app.services.audit import log_event

router = APIRouter(prefix="/image-stats", tags=["Fase 1 · Análisis estadístico"])


@router.get("/analysis", summary="Análisis descriptivo completo del dataset")
def analysis(
    dataset_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require("images:stats")),
):
    dataset = get_or_404(db, ImageDataset, dataset_id, "Dataset")
    return image_stats.build_analysis(db, dataset)


@router.post("/run", summary="Calcular y registrar un resultado estadístico")
def run_analysis(
    payload: StatRunRequest,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("images:stats")),
):
    dataset = get_or_404(db, ImageDataset, payload.dataset_id, "Dataset")
    result = image_stats.build_analysis(db, dataset)
    record = ImageStatResult(
        dataset_id=dataset.id,
        kind=payload.kind,
        payload={
            "records": result["records"],
            "descriptive": result["descriptive"],
            "tables": result["tables"],
            "interpretations": result["interpretations"],
            "notes": result["notes"],
        },
        records_count=result["records"],
        method_notes=(
            "Estadística descriptiva sobre las tablas images e image_metadata; "
            "media y desviación estándar con denominador n−1; cuartiles por interpolación lineal; "
            "valores nulos excluidos por variable."
        ),
        generated_by=current.id,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    log_event(
        db, user=current, module="imagenes", action="cálculo de análisis estadístico",
        operation_type="creacion", entity="image_stat_results", entity_id=record.id,
        ip_address=client_ip(request), detail=f"{dataset.code}: {result['records']} registros", commit=True,
    )
    return {
        "id": record.id,
        "dataset_id": dataset.id,
        "kind": record.kind,
        "records_count": record.records_count,
        "generated_at": record.created_at.isoformat() if record.created_at else None,
        "tables": len(result["tables"]),
        "interpretations": len(result["interpretations"]),
        "detail": "Resultado estadístico registrado",
    }


@router.get("/results", summary="Resultados estadísticos registrados")
def list_results(
    db: Session = Depends(get_db),
    pagination: Pagination = Depends(),
    dataset_id: int | None = None,
    user: User = Depends(require("images:stats")),
):
    stmt = select(ImageStatResult)
    if dataset_id:
        stmt = stmt.where(ImageStatResult.dataset_id == dataset_id)
    stmt = stmt.order_by(ImageStatResult.id.desc())
    page = paginate(db, stmt, pagination.page, pagination.page_size)
    page["items"] = [
        {
            "id": item.id,
            "dataset_id": item.dataset_id,
            "kind": item.kind,
            "records_count": item.records_count,
            "generated_at": item.created_at.isoformat() if item.created_at else None,
            "method_notes": item.method_notes,
        }
        for item in page["items"]
    ]
    return page


@router.get("/results/{result_id}", summary="Detalle de un resultado estadístico registrado")
def get_result(
    result_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require("images:stats")),
):
    record = get_or_404(db, ImageStatResult, result_id, "Resultado estadístico")
    return {
        "id": record.id,
        "dataset_id": record.dataset_id,
        "kind": record.kind,
        "records_count": record.records_count,
        "generated_at": record.created_at.isoformat() if record.created_at else None,
        "method_notes": record.method_notes,
        "payload": record.payload,
    }


@router.get("/export", summary="Exportar el reporte del análisis (PDF, Excel o CSV)")
def export_analysis(
    request: Request,
    dataset_id: int,
    format: str = Query("pdf", pattern="^(pdf|xlsx|csv)$"),
    db: Session = Depends(get_db),
    current: User = Depends(require("images:export")),
):
    dataset = get_or_404(db, ImageDataset, dataset_id, "Dataset")
    total = db.execute(
        select(func.count(Image.id)).where(Image.dataset_id == dataset.id)
    ).scalar_one()
    if total == 0:
        raise HTTPException(status_code=400, detail="El dataset no tiene imágenes para analizar")
    result = image_stats.build_analysis(db, dataset)
    exports = settings.static_dir / "fase1" / "exports"
    exports.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    target = exports / f"analisis-{dataset.code}-{stamp}.{format}"
    if format == "pdf":
        figures = image_reports.render_figures(result, exports / "figuras")
        image_reports.write_analysis_pdf(result, target, figures=figures)
    elif format == "xlsx":
        image_reports.write_analysis_xlsx(result, target)
    else:
        image_reports.write_analysis_csv(result, target)
    log_event(
        db, user=current, module="imagenes", action="exportación de reporte estadístico",
        operation_type="consulta", entity="image_stat_results", entity_id=None,
        ip_address=client_ip(request), detail=f"{dataset.code} · {format}", commit=True,
    )
    media = {
        "pdf": "application/pdf",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "csv": "text/csv",
    }[format]
    return FileResponse(target, media_type=media, filename=target.name)
