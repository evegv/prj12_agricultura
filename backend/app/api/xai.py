"""API de la Fase 4: explicabilidad e interpretabilidad de modelos (XAI)."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import Pagination, paginate
from app.core.config import settings
from app.core.db import get_db
from app.core.security import client_ip, require
from app.models import User
from app.models_xai import XaiConfig, XaiExplanation, XaiHistory, XaiReport
from app.services import xai_engine, xai_reports
from app.services.audit import log_event

router = APIRouter(prefix="/xai", tags=["Fase 4 · Explicabilidad (XAI)"])

FORMATS = {"pdf": "application/pdf", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
           "csv": "text/csv", "json": "application/json"}


class ConfigCreate(BaseModel):
    experiment_id: int
    method: str = "grad_cam_plus_plus"
    name: str | None = None
    layer: str = "auto"
    mask_method: str = Field(default="percentile", pattern="^(fixed|percentile|quantile|otsu)$")
    mask_value: float = Field(default=80.0, ge=0, le=100)
    with_quality: bool = True
    with_attention: bool = True
    seed: int = 42
    notes: str = ""


class ExplanationCreate(BaseModel):
    experiment_id: int
    image_uid: str | None = None
    method: str = "grad_cam_plus_plus"
    layer: str = "auto"
    target_class: str | None = None
    mask_method: str = Field(default="percentile", pattern="^(fixed|percentile|quantile|otsu)$")
    mask_value: float = Field(default=80.0, ge=0, le=100)
    with_quality: bool = True
    with_attention: bool = True
    seed: int = 42
    config_id: int | None = None
    eval_run_id: int | None = None
    reference_mask_id: int | None = None


class ComparePayload(BaseModel):
    image_uid: str
    experiment_ids: list[int] = Field(min_length=2, max_length=4)
    method: str = "grad_cam_plus_plus"
    target_class: str | None = None
    with_attention: bool = True
    mask_method: str = "percentile"
    mask_value: float = 80.0
    size: int = Field(default=32, ge=8, le=128)


@router.get("/catalog", summary="Catálogo de métodos y modelos explicables")
def catalog(db: Session = Depends(get_db), user: User = Depends(require("xai:read"))):
    return xai_engine.catalog(db)


@router.get("/models", summary="Modelos de fases anteriores con checkpoints")
def models(db: Session = Depends(get_db), user: User = Depends(require("xai:read"))):
    return {"items": xai_engine.list_models(db)}


@router.get("/models/{experiment_id}/layers", summary="Capas disponibles para Grad-CAM++")
def layers(experiment_id: int, db: Session = Depends(get_db), user: User = Depends(require("xai:read"))):
    return xai_engine.list_layers(db, experiment_id)


@router.get("/images", summary="Imágenes y predicciones de un experimento")
def images(
    experiment_id: int,
    real_class: str | None = None,
    correct: bool | None = None,
    limit: int = Query(40, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(require("xai:read")),
):
    return xai_engine.list_images(db, experiment_id, real_class, correct, limit)


@router.post("/configs", status_code=status.HTTP_201_CREATED, summary="Registrar una configuración de explicación")
def create_config(
    payload: ConfigCreate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("xai:run")),
):
    config = xai_engine.create_config(db, payload.model_dump(), current)
    log_event(
        db, user=current, module="explicabilidad", action="configuración de explicación registrada",
        operation_type="creacion", entity="xai_configs", entity_id=config.id,
        ip_address=client_ip(request), detail=f"{config.code} · {config.method}", commit=True,
    )
    return {
        "id": config.id, "code": config.code, "name": config.name, "experiment_id": config.experiment_id,
        "method": config.method, "layer": config.layer, "params": config.params,
    }


@router.get("/configs", summary="Configuraciones registradas")
def list_configs(
    db: Session = Depends(get_db),
    pagination: Pagination = Depends(),
    user: User = Depends(require("xai:read")),
):
    stmt = select(XaiConfig).order_by(XaiConfig.id.desc())
    page = paginate(db, stmt, pagination.page, pagination.page_size)
    page["items"] = [
        {
            "id": row.id, "code": row.code, "name": row.name, "experiment_id": row.experiment_id,
            "model_code": row.model_code, "method": row.method, "layer": row.layer,
            "params": row.params, "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in page["items"]
    ]
    return page


@router.post("/explanations", status_code=status.HTTP_201_CREATED, summary="Generar una explicación")
def create_explanation(
    payload: ExplanationCreate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("xai:run")),
):
    result = xai_engine.create_explanation(db, payload.model_dump(), current)
    log_event(
        db, user=current, module="explicabilidad", action="explicación generada",
        operation_type="creacion", entity="xai_explanations", entity_id=result["id"],
        ip_address=client_ip(request),
        detail=f"{result['code']} · {result['method_label']} · {result['image_uid']} · capa {result['layer']}",
        commit=True,
    )
    return result


@router.get("/explanations", summary="Listar explicaciones")
def list_explanations(
    experiment_id: int | None = None,
    image_uid: str | None = None,
    method: str | None = None,
    real_class: str | None = None,
    db: Session = Depends(get_db),
    pagination: Pagination = Depends(),
    user: User = Depends(require("xai:read")),
):
    return xai_engine.list_explanations(
        db,
        {"experiment_id": experiment_id, "image_uid": image_uid, "method": method, "real_class": real_class},
        pagination.page,
        pagination.page_size,
    )


@router.get("/explanations/{explanation_id}", summary="Detalle de una explicación")
def explanation_detail(
    explanation_id: int, db: Session = Depends(get_db), user: User = Depends(require("xai:read"))
):
    return xai_engine.detail(db, explanation_id)


@router.delete("/explanations/{explanation_id}", summary="Eliminar una explicación")
def delete_explanation(
    explanation_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("xai:run")),
):
    result = xai_engine.delete_explanation(db, explanation_id)
    log_event(
        db, user=current, module="explicabilidad", action="explicación eliminada",
        operation_type="eliminacion", entity="xai_explanations", entity_id=explanation_id,
        ip_address=client_ip(request), detail=f"Explicación {explanation_id}", commit=True,
    )
    return result


@router.post("/compare", status_code=status.HTTP_201_CREATED, summary="Comparar explicaciones entre modelos")
def compare(
    payload: ComparePayload,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("xai:run")),
):
    result = xai_engine.compare(db, payload.model_dump(), current)
    log_event(
        db, user=current, module="explicabilidad", action="comparación de explicaciones",
        operation_type="creacion", entity="xai_comparisons", entity_id=result["id"],
        ip_address=client_ip(request),
        detail=f"{result['image_uid']} · modelos {payload.experiment_ids}", commit=True,
    )
    return result


@router.get("/comparisons", summary="Comparaciones registradas")
def comparisons(
    db: Session = Depends(get_db),
    pagination: Pagination = Depends(),
    user: User = Depends(require("xai:read")),
):
    return xai_engine.list_comparisons(db, pagination.page, pagination.page_size)


@router.get("/global/{experiment_id}", summary="Análisis global de explicaciones por categoría")
def global_analysis(
    experiment_id: int, db: Session = Depends(get_db), user: User = Depends(require("xai:read"))
):
    return xai_engine.global_analysis(db, experiment_id)


@router.get("/reference-masks", summary="Máscaras de referencia registradas")
def reference_masks(db: Session = Depends(get_db), user: User = Depends(require("xai:read"))):
    return xai_engine.list_reference_masks(db)


@router.post("/reference-masks", status_code=status.HTTP_201_CREATED, summary="Importar una máscara de referencia")
async def upload_reference_mask(
    request: Request,
    image_uid: str = Form(...),
    file: UploadFile = File(...),
    name: str = Form(""),
    notes: str = Form(""),
    is_synthetic: bool = Form(False),
    db: Session = Depends(get_db),
    current: User = Depends(require("xai:run")),
):
    result = xai_engine.upload_reference_mask(db, image_uid, file, current, name, notes, is_synthetic)
    log_event(
        db, user=current, module="explicabilidad", action="máscara de referencia importada",
        operation_type="creacion", entity="xai_reference_masks", entity_id=result["id"],
        ip_address=client_ip(request), detail=f"{image_uid} · {result['name']}", commit=True,
    )
    return result


@router.post(
    "/reference-masks/{reference_id}/evaluate/{explanation_id}",
    summary="Calcular IoU y Dice contra una máscara de referencia",
)
def evaluate_localization(
    reference_id: int,
    explanation_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("xai:run")),
):
    result = xai_engine.evaluate_localization(db, explanation_id, reference_id)
    log_event(
        db, user=current, module="explicabilidad", action="evaluación de localización",
        operation_type="consulta", entity="xai_quality_metrics", entity_id=explanation_id,
        ip_address=client_ip(request), detail=f"IoU {result['metrics']['iou']}", commit=True,
    )
    return result


@router.get("/dashboard", summary="Dashboard del módulo XAI")
def dashboard(db: Session = Depends(get_db), user: User = Depends(require("xai:read"))):
    return xai_engine.dashboard(db)


@router.get("/history", summary="Historial de acciones del módulo")
def history(
    db: Session = Depends(get_db),
    pagination: Pagination = Depends(),
    user: User = Depends(require("xai:read")),
):
    stmt = select(XaiHistory).order_by(XaiHistory.id.desc())
    page = paginate(db, stmt, pagination.page, pagination.page_size)
    page["items"] = [
        {
            "id": row.id, "explanation_id": row.explanation_id, "action": row.action,
            "detail": row.detail, "params": row.params,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in page["items"]
    ]
    return page


@router.get("/reports", summary="Reporte científico en PDF, Excel, CSV o JSON")
def report(
    request: Request,
    scope: str = Query("consolidated", pattern="^(explanation|model|category|consolidated)$"),
    target_id: int | None = None,
    format: str = Query("pdf", pattern="^(pdf|xlsx|csv|json)$"),
    include_images: bool = True,
    db: Session = Depends(get_db),
    current: User = Depends(require("xai:export")),
):
    data = xai_engine.report_data(db, scope, target_id)
    directory = Path(settings.static_dir) / "fase4" / "reportes"
    directory.mkdir(parents=True, exist_ok=True)
    suffix = f"{scope}-{target_id}" if target_id else scope
    target = directory / f"XAI-{suffix}-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}.{format}"
    if format == "pdf":
        images = data["images"] if include_images else []
        xai_reports.write_pdf(data, target, images)
    elif format == "xlsx":
        xai_reports.write_xlsx(data, target)
    elif format == "csv":
        xai_reports.write_csv(data, target)
    else:
        xai_reports.write_json(data, target)
    size = target.stat().st_size
    db.add(
        XaiReport(
            scope=scope,
            target_id=target_id,
            target_label=data["scope_label"],
            format=format,
            path=str(target),
            size_bytes=size,
            sections=xai_reports.SECTIONS,
            created_by=current.id,
        )
    )
    db.commit()
    log_event(
        db, user=current, module="explicabilidad", action="reporte XAI generado",
        operation_type="consulta", entity="xai_reports", entity_id=target_id,
        ip_address=client_ip(request), detail=f"{scope} · {format} · {size} bytes", commit=True,
    )
    return FileResponse(target, media_type=FORMATS[format], filename=f"reporte-xai-{suffix}.{format}")
