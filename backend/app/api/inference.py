"""API de la Fase 6: inferencia, severidad y validación."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import Pagination, paginate
from app.core.config import settings
from app.core.db import get_db
from app.core.security import client_ip, require
from app.models import User
from app.models_images import Image, ImageDataset, ImageMetadata
from app.models_inf import Inference, InferenceHistory, InferenceModel, SeverityCriterion
from app.inference import registry, report as report_module
from app.services import inference_service
from app.services.audit import log_event

router = APIRouter(prefix="/inference", tags=["Fase 6 · Inferencia"])


class RegisterModel(BaseModel):
    experiment_id: int
    notes: str = ""


class InferenceCreate(BaseModel):
    model_id: int | None = None
    image_id: int | None = None
    upload_path: str | None = None
    source: str = "dataset"
    plot_id: int | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    altitude: float | None = None
    capture_date: datetime | None = None
    sensor: str = ""
    spatial_resolution: str = ""
    crs: str = ""
    area_ha: float | None = Field(default=None, ge=0)
    near_sensitive: bool | None = None
    sensitive_distance_km: float | None = Field(default=None, ge=0)
    extra_metadata: dict | None = None
    supersedes_id: int | None = None


class ValidationPayload(BaseModel):
    state: str = "pendiente"
    observations: str = ""


class CriterionUpdate(BaseModel):
    weight: float | None = Field(default=None, ge=0, le=1)
    thresholds: dict | None = None
    is_active: bool | None = None


@router.get("/catalog", summary="Catálogo de inferencia: modelos, clases y configuración de severidad")
def catalog(db: Session = Depends(get_db), user: User = Depends(require("inf:read"))):
    inference_service.seed_severity(db)
    candidates = registry.candidates(db)
    return {
        "models": candidates,
        "auto_selection": registry.auto_select(candidates),
        "severity": inference_service.severity_config(db),
        "requirements": [
            "Imagen en PNG, JPG o TIFF (mínimo 32×32 px).",
            "El modelo debe estar registrado y con versión activa.",
            "La severidad solo se calcula si hay información suficiente.",
            "La validación del especialista cierra el caso.",
        ],
        "notes": [
            "No se reentrena ni se modifica ningún checkpoint en esta fase.",
            "La predicción se obtiene promediando las probabilidades de los cinco folds del modelo.",
            "La probabilidad calibrada se informa por separado de la probabilidad del modelo.",
        ],
    }


@router.get("/models", summary="Modelos disponibles para inferencia")
def models(db: Session = Depends(get_db), user: User = Depends(require("inf:read"))):
    candidates = registry.candidates(db)
    return {"items": candidates, "auto_selection": registry.auto_select(candidates)}


@router.post("/models/register", status_code=status.HTTP_201_CREATED, summary="Registrar un modelo aprobado")
def register_model(
    payload: RegisterModel,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("inf:admin")),
):
    result = registry.register_model(db, payload.experiment_id, current, payload.notes)
    log_event(
        db, user=current, module="inferencia", action="registro de modelo de inferencia",
        operation_type="creacion", entity="inf_models", entity_id=result["model_id"],
        ip_address=client_ip(request),
        detail=f"{result['code']} v{result['version']} · {result['checkpoints']} checkpoints", commit=True,
    )
    return result


@router.get("/models/{model_id}/calibration", summary="Calibración del modelo aprobado")
def calibration(model_id: int, db: Session = Depends(get_db), user: User = Depends(require("inf:read"))):
    return registry.calibration_snapshot(db, model_id)


@router.get("/severity", summary="Configuración del motor de severidad")
def severity_config(db: Session = Depends(get_db), user: User = Depends(require("inf:read"))):
    inference_service.seed_severity(db)
    return inference_service.severity_config(db)


@router.patch("/severity/criteria/{code}", summary="Ajustar un criterio de severidad")
def update_criterion(
    code: str,
    payload: CriterionUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("inf:admin")),
):
    row = db.execute(select(SeverityCriterion).where(SeverityCriterion.code == code)).scalars().first()
    if row is None:
        raise HTTPException(status_code=404, detail="Criterio no encontrado")
    if payload.weight is not None:
        row.weight = payload.weight
    if payload.thresholds is not None:
        row.thresholds = payload.thresholds
    if payload.is_active is not None:
        row.is_active = payload.is_active
    db.commit()
    log_event(
        db, user=current, module="inferencia", action="ajuste de criterio de severidad",
        operation_type="modificacion", entity="inf_severity_criteria", entity_id=row.id,
        ip_address=client_ip(request), detail=f"{code} · peso {row.weight}", commit=True,
    )
    return inference_service.severity_config(db)


@router.get("/datasets/{dataset_id}/images", summary="Imágenes del dataset para seleccionar")
def dataset_images(
    dataset_id: int,
    limit: int = Query(40, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(require("inf:read")),
):
    dataset = db.get(ImageDataset, dataset_id)
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset no encontrado")
    rows = db.execute(
        select(Image).where(Image.dataset_id == dataset_id, Image.is_readable.is_(True))
        .order_by(Image.id).limit(limit)
    ).scalars().all()
    metadata = {
        row.image_id: row
        for row in db.execute(
            select(ImageMetadata).where(ImageMetadata.image_id.in_([image.id for image in rows]))
        ).scalars()
    }
    return {
        "dataset": {"id": dataset.id, "code": dataset.code, "name": dataset.name},
        "items": [
            {
                "id": image.id, "uid": image.uid, "thumbnail": image.thumbnail_path,
                "stored_path": image.stored_path, "width": image.width, "height": image.height,
                "capture_date": metadata[image.id].capture_date.isoformat()
                if image.id in metadata and metadata[image.id].capture_date else None,
                "sensor": metadata[image.id].platform if image.id in metadata else "",
                "latitude": metadata[image.id].latitude if image.id in metadata else None,
                "longitude": metadata[image.id].longitude if image.id in metadata else None,
                "spatial_resolution": metadata[image.id].spatial_resolution if image.id in metadata else "",
            }
            for image in rows
        ],
        "total": len(rows),
    }


@router.post("/upload", status_code=status.HTTP_201_CREATED, summary="Cargar una imagen para inferencia")
async def upload(
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current: User = Depends(require("inf:run")),
):
    result = inference_service.save_upload(file, current)
    log_event(
        db, user=current, module="inferencia", action="carga de imagen para inferencia",
        operation_type="creacion", entity="inf_inferences", entity_id=None,
        ip_address=client_ip(request),
        detail=f"{Path(result['path']).name} · {result['metadata']['format']} · "
               f"{result['metadata']['width']}×{result['metadata']['height']}", commit=True,
    )
    return result


@router.post("", status_code=status.HTTP_201_CREATED, summary="Ejecutar una inferencia")
def run(
    payload: InferenceCreate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("inf:run")),
):
    if not payload.image_id and not payload.upload_path:
        raise HTTPException(status_code=400, detail="Indique una imagen del dataset o cargue un archivo")
    result = inference_service.execute(db, payload.model_dump(), current)
    log_event(
        db, user=current, module="inferencia", action="inferencia ejecutada",
        operation_type="creacion", entity="inf_inferences", entity_id=result["id"],
        ip_address=client_ip(request),
        detail=f"{result['code']} · {result['prediction']['predicted_class']} · "
               f"severidad {result['severity']['label'] if result['severity'] else 'no determinada'}",
        commit=True,
    )
    return result


@router.get("", summary="Historial de inferencias")
def list_inferences(
    model_id: int | None = None,
    status_filter: str | None = Query(None, alias="status"),
    validation: str | None = None,
    severity: int | None = None,
    ood: bool | None = None,
    plot_id: int | None = None,
    db: Session = Depends(get_db),
    pagination: Pagination = Depends(),
    user: User = Depends(require("inf:read")),
):
    return inference_service.list_inferences(
        db,
        {"model_id": model_id, "status": status_filter, "validation": validation,
         "severity": severity, "ood": ood, "plot_id": plot_id},
        pagination.page, pagination.page_size,
    )


@router.get("/dashboard", summary="Dashboard de inferencia")
def dashboard(db: Session = Depends(get_db), user: User = Depends(require("inf:read"))):
    return inference_service.dashboard(db)


@router.get("/drift", summary="Monitoreo de deriva entre periodos")
def drift(days: int = Query(7, ge=1, le=90), db: Session = Depends(get_db), user: User = Depends(require("inf:read"))):
    return inference_service.drift(db, days)


@router.get("/{inference_id}", summary="Ficha de la inferencia")
def get_inference(inference_id: int, db: Session = Depends(get_db), user: User = Depends(require("inf:read"))):
    return inference_service.detail(db, inference_id)


@router.post("/{inference_id}/robustness", summary="Ejecutar pruebas de robustez")
def robustness(
    inference_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("inf:run")),
):
    result = inference_service.run_robustness(db, inference_id, current)
    log_event(
        db, user=current, module="inferencia", action="pruebas de robustez",
        operation_type="consulta", entity="inf_inferences", entity_id=inference_id,
        ip_address=client_ip(request),
        detail=f"{len(result['tests'])} perturbaciones · inestabilidad {result['summary']['unstable_rate']}",
        commit=True,
    )
    return result


@router.post("/{inference_id}/validate", summary="Registrar la validación del especialista")
def validate(
    inference_id: int,
    payload: ValidationPayload,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("inf:validate")),
):
    result = inference_service.validate(db, inference_id, payload.model_dump(), current)
    log_event(
        db, user=current, module="inferencia", action="validación del especialista",
        operation_type="modificacion", entity="inf_inferences", entity_id=inference_id,
        ip_address=client_ip(request), detail=f"{payload.state}: {payload.observations[:120]}", commit=True,
    )
    return result


@router.get("/{inference_id}/report", summary="Ficha individual en PDF")
def report(
    inference_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("inf:read")),
):
    payload = inference_service.detail(db, inference_id)
    target = Path(settings.static_dir) / "fase6" / "fichas" / f"{payload['code']}.pdf"
    report_module.build(payload, target, Path(settings.static_dir))
    db.add(InferenceHistory(
        inference_id=inference_id, action="ficha exportada",
        detail=f"PDF {target.stat().st_size} bytes", user_id=current.id,
    ))
    db.commit()
    log_event(
        db, user=current, module="inferencia", action="exportación de ficha de inferencia",
        operation_type="consulta", entity="inf_inferences", entity_id=inference_id,
        ip_address=client_ip(request), detail=f"{payload['code']} · PDF", commit=True,
    )
    return FileResponse(target, media_type="application/pdf", filename=f"{payload['code']}.pdf")
