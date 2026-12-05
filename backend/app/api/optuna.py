"""API de la Fase 7: interfaz de Optuna."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.common import Pagination
from app.core.db import SessionLocal, get_db
from app.core.security import client_ip, require
from app.models import User
from app.models_opt import OptStudy
from app.services import optuna_service
from app.services.audit import log_event

router = APIRouter(prefix="/optuna", tags=["Fase 7 · Optuna UI"])

MEDIA = {
    "csv": "text/csv",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "json": "application/json",
    "png": "image/png",
    "svg": "image/svg+xml",
    "pdf": "application/pdf",
}


class SearchParam(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    param_type: str
    low: float | None = None
    high: float | None = None
    step: float | None = None
    choices: list | None = None
    condition_param: str | None = None
    condition_value: str | None = None
    description: str = ""


class StudyCreate(BaseModel):
    name: str = Field(min_length=3, max_length=180)
    description: str = ""
    objective_code: str = "sklearn_proxy"
    model_code: str = "efficientnet_b0"
    dataset_id: int | None = None
    experiment_id: int | None = None
    metric: str = "f1_macro"
    direction: str = Field(default="maximize", pattern="^(maximize|minimize)$")
    secondary_metrics: list[str] = Field(default_factory=list)
    max_trials: int = Field(default=20, ge=1, le=500)
    timeout_s: int | None = Field(default=None, ge=10, le=7200)
    seed: int = 42
    sampler: str = "tpe"
    sampler_params: dict = Field(default_factory=dict)
    pruner: str = "median"
    pruner_params: dict = Field(default_factory=dict)
    validation: dict = Field(default_factory=dict)
    search_space: list[SearchParam]


class NotePayload(BaseModel):
    note: str = Field(min_length=1, max_length=2000)


@router.get("/catalog", summary="Catálogo de objetivos, samplers, pruners, métricas y modelos")
def catalog(db: Session = Depends(get_db), user: User = Depends(require("optuna:read"))):
    return optuna_service.catalog(db)


@router.post("/studies", status_code=status.HTTP_201_CREATED, summary="Crear un estudio")
def create_study(
    payload: StudyCreate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("optuna:run")),
):
    study = optuna_service.create_study(db, payload.model_dump(), current)
    log_event(
        db, user=current, module="optuna", action="estudio de optimización creado",
        operation_type="creacion", entity="opt_studies", entity_id=study["id"],
        ip_address=client_ip(request),
        detail=f"{study['code']} · {len(study['parameters'])} parámetros · sampler {study['sampler']}",
        commit=True,
    )
    return study


@router.get("/studies", summary="Listar estudios")
def list_studies(
    status_filter: str | None = Query(None, alias="status"),
    sampler: str | None = None,
    db: Session = Depends(get_db),
    pagination: Pagination = Depends(),
    user: User = Depends(require("optuna:read")),
):
    return optuna_service.list_studies(
        db, {"status": status_filter, "sampler": sampler}, pagination.page, pagination.page_size
    )


@router.get("/compare", summary="Comparar estudios")
def compare(
    ids: str = Query(..., description="Identificadores separados por coma"),
    db: Session = Depends(get_db),
    user: User = Depends(require("optuna:read")),
):
    try:
        parsed = [int(value) for value in ids.split(",") if value.strip()]
    except ValueError:
        raise HTTPException(status_code=400, detail="Identificadores no válidos")
    return optuna_service.compare(db, parsed)


@router.get("/studies/{study_id}", summary="Consultar un estudio")
def get_study(study_id: int, db: Session = Depends(get_db), user: User = Depends(require("optuna:read"))):
    return optuna_service.detail(db, study_id)


@router.delete("/studies/{study_id}", summary="Eliminar un estudio")
def delete_study(
    study_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("optuna:admin")),
):
    result = optuna_service.remove(db, study_id)
    log_event(
        db, user=current, module="optuna", action="estudio eliminado", operation_type="eliminacion",
        entity="opt_studies", entity_id=study_id, ip_address=client_ip(request),
        detail=f"Estudio {study_id}", commit=True,
    )
    return result


@router.post("/studies/{study_id}/optimize", summary="Iniciar la optimización")
def optimize(
    study_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("optuna:run")),
):
    result = optuna_service.start(db, study_id, current)
    log_event(
        db, user=current, module="optuna", action="optimización iniciada", operation_type="consulta",
        entity="opt_studies", entity_id=study_id, ip_address=client_ip(request),
        detail=f"Estudio {study_id}", commit=True,
    )
    return result


@router.post("/studies/{study_id}/stop", summary="Detener la optimización")
def stop(
    study_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("optuna:run")),
):
    result = optuna_service.stop(db, study_id, current)
    log_event(
        db, user=current, module="optuna", action="optimización detenida", operation_type="modificacion",
        entity="opt_studies", entity_id=study_id, ip_address=client_ip(request),
        detail=f"Estudio {study_id}", commit=True,
    )
    return result


@router.post("/studies/{study_id}/duplicate", status_code=status.HTTP_201_CREATED, summary="Duplicar un estudio")
def duplicate(
    study_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("optuna:run")),
):
    result = optuna_service.duplicate(db, study_id, current)
    log_event(
        db, user=current, module="optuna", action="estudio duplicado", operation_type="creacion",
        entity="opt_studies", entity_id=result["id"], ip_address=client_ip(request),
        detail=f"Origen {study_id}", commit=True,
    )
    return result


@router.get("/studies/{study_id}/trials", summary="Listar trials")
def trials(
    study_id: int,
    state: str | None = None,
    search: str | None = None,
    sort: str = "number",
    order: str = "desc",
    db: Session = Depends(get_db),
    pagination: Pagination = Depends(),
    user: User = Depends(require("optuna:read")),
):
    return optuna_service.trial_rows(
        db, study_id,
        {"state": state, "search": search, "sort": sort, "order": order},
        pagination.page, pagination.page_size,
    )


@router.get("/studies/{study_id}/trials/{number}", summary="Detalle de un trial")
def trial_detail(
    study_id: int, number: int, db: Session = Depends(get_db), user: User = Depends(require("optuna:read"))
):
    return optuna_service.trial_detail(db, study_id, number)


@router.post("/studies/{study_id}/trials/{number}/note", summary="Anotar un trial")
def add_note(
    study_id: int,
    number: int,
    payload: NotePayload,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("optuna:run")),
):
    result = optuna_service.add_note(db, study_id, number, payload.note, current)
    log_event(
        db, user=current, module="optuna", action="anotación de trial", operation_type="creacion",
        entity="opt_trial_notes", entity_id=study_id, ip_address=client_ip(request),
        detail=f"Trial {number}", commit=True,
    )
    return result


@router.get("/studies/{study_id}/best-trial", summary="Mejor trial")
def best_trial(study_id: int, db: Session = Depends(get_db), user: User = Depends(require("optuna:read"))):
    return optuna_service.best_trial(db, study_id)


@router.get("/studies/{study_id}/plots", summary="Datos de las visualizaciones")
def plots(
    study_id: int,
    x_param: str | None = None,
    y_param: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require("optuna:read")),
):
    return optuna_service.plots(db, study_id, x_param, y_param)


@router.get("/studies/{study_id}/logs", summary="Registro de eventos")
def logs(
    study_id: int,
    limit: int = Query(200, ge=1, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(require("optuna:read")),
):
    return optuna_service.logs(db, study_id, limit)


@router.get("/studies/{study_id}/export", summary="Exportar resultados")
def export(
    study_id: int,
    request: Request,
    format: str = Query("csv", pattern="^(csv|xlsx|json|png|svg|pdf)$"),
    db: Session = Depends(get_db),
    current: User = Depends(require("optuna:export")),
):
    target = optuna_service.export(db, study_id, format, current)
    study = db.get(OptStudy, study_id)
    log_event(
        db, user=current, module="optuna", action="exportación de estudio", operation_type="consulta",
        entity="opt_exports", entity_id=study_id, ip_address=client_ip(request),
        detail=f"{study.code} · {format} · {target.stat().st_size if target.is_file() else 0} bytes",
        commit=True,
    )
    return FileResponse(target, media_type=MEDIA[format],
                        filename=f"{study.code}.{format}" if target.is_file() else "exportacion.txt")


@router.get("/studies/{study_id}/stream", summary="Seguimiento en tiempo real (SSE)")
async def stream(
    study_id: int,
    request: Request,
):
    """Emite el estado del estudio cada segundo; el cliente cierra la conexión al salir."""
    from app.core.security import decode_token

    token = request.query_params.get("token") or ""
    payload = decode_token(token) if token else None
    if not payload:
        raise HTTPException(status_code=401, detail="Token requerido")

    async def event_generator():
        last_signature = None
        for _ in range(900):
            if await request.is_disconnected():
                break
            with SessionLocal() as db:
                study = db.get(OptStudy, study_id)
                if study is None:
                    yield "event: error\ndata: {\"detail\": \"estudio no encontrado\"}\n\n"
                    break
                signature = (
                    study.status, study.trials_done, study.trials_pruned, study.trials_failed,
                    study.best_value, round(study.progress, 4), study.trials_running,
                )
                if signature != last_signature:
                    last_signature = signature
                    data = {
                        "status": study.status,
                        "trials_done": study.trials_done,
                        "trials_running": study.trials_running,
                        "trials_failed": study.trials_failed,
                        "trials_pruned": study.trials_pruned,
                        "best_value": study.best_value,
                        "best_trial": study.best_trial,
                        "progress": study.progress,
                        "elapsed_s": study.elapsed_s,
                        "error": study.error_message,
                    }
                    yield f"data: {json.dumps(data, ensure_ascii=False)}\n\n"
            await asyncio.sleep(1.0)
        yield "event: end\ndata: {}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
