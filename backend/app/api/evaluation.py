"""API de la Fase 3: evaluación, comparación y validación estadística de modelos."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.api.common import Pagination, get_or_404, paginate
from app.core.config import settings
from app.core.db import get_db
from app.core.security import client_ip, require
from app.models import User
from app.models_eval import EvalModel, EvalPrediction, EvalReport, EvalRun, EvalSelectedModel, EvalStat, EvalXai
from app.models_images import Image
from app.models_ml import MLCheckpoint
from app.services import eval_engine, eval_reports, eval_views
from app.services.audit import log_event

router = APIRouter(prefix="/evaluation", tags=["Fase 3 · Evaluación de modelos"])


class EvaluationCreate(BaseModel):
    experiment_ids: list[int] = Field(min_length=2, max_length=10)
    name: str | None = Field(default=None, max_length=160)
    description: str = Field(default="", max_length=2000)
    alpha: float = Field(default=0.05, gt=0, lt=1)
    bootstrap: int = Field(default=1000, ge=100, le=5000)
    weights: dict[str, float] | None = None


class WeightsPayload(BaseModel):
    weights: dict[str, float] = Field(min_length=1)


class SelectPayload(BaseModel):
    experiment_id: int | None = None
    weights: dict[str, float] | None = None


class ExplainPayload(BaseModel):
    experiment_id: int
    image_uid: str | None = None
    method: str = Field(default="grad_cam", pattern="^(grad_cam|integrated_gradients)$")


@router.get("/candidates", summary="Experimentos de la Fase 2 disponibles para evaluar")
def candidates(db: Session = Depends(get_db), user: User = Depends(require("eval:read"))):
    return {
        "items": eval_engine.list_candidates(db),
        "criteria": (
            "Solo se ofrecen experimentos completados con cinco folds externos, predicciones y checkpoints. "
            "La evaluación no reentrena ni modifica los modelos."
        ),
    }


@router.post("/audit", summary="Auditoría previa de los experimentos seleccionados")
def audit(payload: EvaluationCreate, db: Session = Depends(get_db), user: User = Depends(require("eval:read"))):
    return eval_engine.data_audit(db, payload.experiment_ids)


@router.post("/runs", status_code=status.HTTP_201_CREATED, summary="Crear una evaluación")
def create_run(
    payload: EvaluationCreate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("eval:run")),
):
    run = eval_engine.create_evaluation(db, payload.model_dump(), current)
    log_event(
        db, user=current, module="evaluacion", action="creación de evaluación de modelos",
        operation_type="creacion", entity="eval_runs", entity_id=run.id,
        ip_address=client_ip(request),
        detail=f"{run.code} · {run.experiments_count} modelos · {run.predictions_count} predicciones",
        commit=True,
    )
    return eval_views.dashboard(db, run)


@router.get("/runs", summary="Listar evaluaciones")
def list_runs(
    db: Session = Depends(get_db),
    pagination: Pagination = Depends(),
    user: User = Depends(require("eval:read")),
):
    stmt = select(EvalRun).order_by(EvalRun.id.desc())
    page = paginate(db, stmt, pagination.page, pagination.page_size)
    page["items"] = [eval_views.run_payload(db, run) for run in page["items"]]
    return page


@router.get("/runs/{run_id}", summary="Dashboard comparativo de la evaluación")
def get_run(run_id: int, db: Session = Depends(get_db), user: User = Depends(require("eval:read"))):
    run = get_or_404(db, EvalRun, run_id, "Evaluación")
    return eval_views.dashboard(db, run)


@router.get("/runs/{run_id}/results", summary="Resultados completos: métricas, clases, matrices y curvas")
def get_results(run_id: int, db: Session = Depends(get_db), user: User = Depends(require("eval:read"))):
    run = get_or_404(db, EvalRun, run_id, "Evaluación")
    return eval_views.results(db, run)


@router.get("/runs/{run_id}/statistics", summary="Pruebas estadísticas registradas")
def get_statistics(run_id: int, db: Session = Depends(get_db), user: User = Depends(require("eval:read"))):
    run = get_or_404(db, EvalRun, run_id, "Evaluación")
    rows = db.execute(select(EvalStat).where(EvalStat.eval_id == run.id).order_by(EvalStat.id)).scalars().all()
    return {
        "hypotheses": {
            "h0": "No existen diferencias estadísticamente significativas en el rendimiento de los modelos evaluados.",
            "h1": "Existen diferencias estadísticamente significativas en el rendimiento de al menos dos modelos.",
            "alpha": (run.config or {}).get("alpha", 0.05),
        },
        "tests": [
            {
                "kind": row.kind,
                "test_name": row.test_name,
                "metric": row.metric,
                "model_a": row.model_a,
                "model_b": row.model_b,
                "statistic": row.statistic,
                "statistic_name": row.statistic_name,
                "df": row.df,
                "p_value": row.p_value,
                "p_adjusted": row.p_adjusted,
                "decision": row.decision,
                "effect_size": row.effect_size,
                "effect_name": row.effect_name,
                "details": row.details,
                "interpretation": row.interpretation,
            }
            for row in rows
        ],
        "caveats": eval_views.LIMITATIONS,
    }


@router.get("/runs/{run_id}/errors", summary="Inspección de errores de una celda de la matriz")
def get_errors(
    run_id: int,
    experiment_id: int,
    real: str | None = None,
    predicted: str | None = None,
    fold: int | None = None,
    limit: int = Query(60, ge=1, le=300),
    db: Session = Depends(get_db),
    user: User = Depends(require("eval:read")),
):
    run = get_or_404(db, EvalRun, run_id, "Evaluación")
    return eval_views.error_cells(db, run, experiment_id, real, predicted, fold, limit)


@router.get("/runs/{run_id}/ranking", summary="Ranking multicriterio con ponderaciones personalizadas")
def get_ranking(
    run_id: int,
    w_f1: float = Query(0.30, ge=0, le=1),
    w_balanced: float = Query(0.15, ge=0, le=1),
    w_auc: float = Query(0.15, ge=0, le=1),
    w_pr: float = Query(0.10, ge=0, le=1),
    w_stability: float = Query(0.10, ge=0, le=1),
    w_speed: float = Query(0.10, ge=0, le=1),
    w_size: float = Query(0.05, ge=0, le=1),
    w_interp: float = Query(0.05, ge=0, le=1),
    db: Session = Depends(get_db),
    user: User = Depends(require("eval:read")),
):
    run = get_or_404(db, EvalRun, run_id, "Evaluación")
    weights = {
        "f1_macro": w_f1,
        "balanced_accuracy": w_balanced,
        "roc_auc_ovr": w_auc,
        "pr_auc_macro": w_pr,
        "stability": w_stability,
        "speed": w_speed,
        "size": w_size,
        "interpretability": w_interp,
    }
    total = sum(weights.values()) or 1.0
    weights = {key: round(value / total, 4) for key, value in weights.items()}
    items = eval_engine.rank_models(db, run, weights)
    return {
        "weights": weights,
        "criteria_labels": eval_engine.CRITERIA_LABELS,
        "items": items,
        "note": (
            "La puntuación normaliza cada criterio entre los modelos evaluados y aplica las ponderaciones "
            "indicadas. No incorpora la evidencia estadística: es una ayuda a la decisión."
        ),
    }


@router.post("/runs/{run_id}/select", summary="Guardar el modelo recomendado con las ponderaciones indicadas")
def select_model(
    run_id: int,
    payload: SelectPayload,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("eval:run")),
):
    run = get_or_404(db, EvalRun, run_id, "Evaluación")
    weights = {**eval_engine.DEFAULT_WEIGHTS, **(payload.weights or (run.config or {}).get("weights") or {})}
    total = sum(weights.values()) or 1.0
    weights = {key: round(value / total, 4) for key, value in weights.items()}
    items = eval_engine.rank_models(db, run, weights)
    if not items:
        raise HTTPException(status_code=400, detail="La evaluación no tiene métricas para clasificar")
    if payload.experiment_id is not None:
        items.sort(key=lambda item: 0 if item["experiment_id"] == payload.experiment_id else 1)
    db.execute(delete(EvalSelectedModel).where(EvalSelectedModel.eval_id == run.id))
    best = items[0]
    justification = (
        f"Selección manual del modelo {best['label']}" if payload.experiment_id is not None
        else f"Mejor puntuación multicriterio ({best['score']:.4f})"
    )
    for position, item in enumerate(sorted(items, key=lambda entry: entry["score"], reverse=True), start=1):
        db.add(
            EvalSelectedModel(
                eval_id=run.id,
                experiment_id=item["experiment_id"],
                rank=position,
                score=item["score"],
                weights=weights,
                criteria=item["criteria"],
                recommended=item["experiment_id"] == best["experiment_id"],
                justification=justification if item["experiment_id"] == best["experiment_id"] else "",
                conditions=(
                    "Modelo recomendado como apoyo a la decisión; requiere validación adicional con más datos."
                    if item["experiment_id"] == best["experiment_id"] else ""
                ),
                selected_by=current.id,
            )
        )
    run.config = {**(run.config or {}), "weights": weights}
    db.commit()
    log_event(
        db, user=current, module="evaluacion", action="selección de modelo recomendado",
        operation_type="modificacion", entity="eval_selected_models", entity_id=run.id,
        ip_address=client_ip(request), detail=f"{run.code}: modelo {best['experiment_id']}", commit=True,
    )
    return eval_views.dashboard(db, run)


@router.post("/runs/{run_id}/explain", summary="Explicar una predicción con Grad-CAM o Integrated Gradients")
def explain(
    run_id: int,
    payload: ExplainPayload,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("eval:explain")),
):
    from training import explainability

    run = get_or_404(db, EvalRun, run_id, "Evaluación")
    model = db.execute(
        select(EvalModel).where(EvalModel.eval_id == run.id, EvalModel.experiment_id == payload.experiment_id)
    ).scalars().first()
    if model is None:
        raise HTTPException(status_code=404, detail="El experimento no pertenece a esta evaluación")
    checkpoint = db.execute(
        select(MLCheckpoint)
        .where(MLCheckpoint.experiment_id == payload.experiment_id)
        .order_by(MLCheckpoint.outer_fold)
    ).scalars().first()
    if checkpoint is None:
        raise HTTPException(status_code=400, detail="El experimento no tiene checkpoints")

    stmt = select(EvalPrediction).where(
        EvalPrediction.eval_id == run.id, EvalPrediction.experiment_id == payload.experiment_id
    )
    if payload.image_uid:
        stmt = stmt.where(EvalPrediction.image_uid == payload.image_uid)
        prediction = db.execute(stmt).scalars().first()
        if prediction is None:
            raise HTTPException(status_code=404, detail="La imagen no pertenece a esta evaluación")
    else:
        prediction = db.execute(stmt.order_by(EvalPrediction.confidence).limit(1)).scalars().first()
        if prediction is None:
            raise HTTPException(status_code=404, detail="La evaluación no tiene predicciones")
    checkpoint = db.execute(
        select(MLCheckpoint).where(
            MLCheckpoint.experiment_id == payload.experiment_id,
            MLCheckpoint.outer_fold == prediction.fold,
        )
    ).scalars().first() or checkpoint

    image = db.get(Image, prediction.image_id) if prediction.image_id else None
    if image is None or not image.stored_path:
        raise HTTPException(status_code=404, detail="No se encontró el archivo original")
    image_path = Path(settings.uploads_dir) / image.stored_path.removeprefix("/uploads/")
    if not image_path.is_file():
        raise HTTPException(status_code=404, detail="El archivo de la imagen no existe en disco")

    trained, meta = explainability.load_fold_model(checkpoint.path)
    classes = meta.get("classes") or run.classes or []
    mean = tuple(meta.get("mean") or (0.485, 0.456, 0.406))
    std = tuple(meta.get("std") or (0.229, 0.224, 0.225))
    tensor = explainability.prepare_input(image_path, int(meta.get("image_size", 224)), mean, std)
    import torch

    if payload.method == "integrated_gradients":
        heatmap, predicted_index = explainability.integrated_gradients(trained, tensor)
        with torch.no_grad():
            probabilities = torch.softmax(trained(tensor), dim=1)[0].numpy()
    else:
        heatmap, probabilities, predicted_index = explainability.grad_cam(
            trained, tensor, meta.get("model_code", model.model_code)
        )
    predicted_label = classes[predicted_index] if predicted_index < len(classes) else str(predicted_index)
    confidence = float(probabilities[predicted_index]) if predicted_index < len(probabilities) else 0.0
    output_dir = Path(settings.static_dir) / "fase3" / "explicaciones" / run.code
    paths = explainability.render(
        image_path, heatmap, output_dir, f"{prediction.image_uid}_{payload.method}", Path(settings.static_dir)
    )
    regions = explainability.regions(heatmap)
    interpretation = explainability.interpret(
        predicted_label, prediction.y_true, confidence, regions, payload.method
    )
    warnings = []
    if image.width < 128 or image.height < 128:
        warnings.append("La imagen tiene baja resolución: el mapa de activación es menos fiable.")
    spread = regions[0]["share"] if regions else 0
    if spread < 0.15:
        warnings.append("La activación está poco concentrada (posible mapa difuso).")
    if not prediction.correct:
        warnings.append(
            "La predicción es incorrecta: el mapa debe leerse como evidencia del comportamiento del modelo, "
            "no como explicación causal del error."
        )

    existing = db.execute(
        select(EvalXai).where(
            EvalXai.eval_id == run.id,
            EvalXai.experiment_id == payload.experiment_id,
            EvalXai.image_uid == prediction.image_uid,
            EvalXai.method == payload.method,
        )
    ).scalars().first()
    values = {
        "fold": prediction.fold,
        "predicted_label": predicted_label,
        "real_label": prediction.y_true,
        "confidence": round(confidence, 4),
        "proba": {name: round(float(probabilities[index]), 4) for index, name in enumerate(classes)},
        "original_path": paths["original"],
        "heatmap_path": paths["heatmap"],
        "overlay_path": paths["overlay"],
        "regions": regions[:5],
        "interpretation": interpretation,
        "warnings": warnings,
        "created_by": current.id,
    }
    if existing:
        for key, value in values.items():
            setattr(existing, key, value)
        row = existing
    else:
        row = EvalXai(
            eval_id=run.id, experiment_id=payload.experiment_id, image_uid=prediction.image_uid,
            method=payload.method, **values,
        )
        db.add(row)
    db.commit()
    db.refresh(row)
    log_event(
        db, user=current, module="evaluacion", action="explicación de predicción evaluada",
        operation_type="consulta", entity="eval_xai", entity_id=row.id,
        ip_address=client_ip(request), detail=f"{run.code} · {prediction.image_uid} · {payload.method}", commit=True,
    )
    return {
        "id": row.id,
        "experiment_id": payload.experiment_id,
        "image_uid": row.image_uid,
        "fold": row.fold,
        "method": payload.method,
        "predicted_label": predicted_label,
        "real_label": row.real_label,
        "confidence": row.confidence,
        "proba": row.proba,
        "original_path": row.original_path,
        "heatmap_path": row.heatmap_path,
        "overlay_path": row.overlay_path,
        "regions": row.regions,
        "interpretation": row.interpretation,
        "warnings": row.warnings,
        "correct": bool(predicted_label == row.real_label),
    }


@router.get("/runs/{run_id}/explanations", summary="Explicaciones XAI de la evaluación")
def list_explanations(run_id: int, db: Session = Depends(get_db), user: User = Depends(require("eval:read"))):
    run = get_or_404(db, EvalRun, run_id, "Evaluación")
    rows = db.execute(
        select(EvalXai).where(EvalXai.eval_id == run.id).order_by(EvalXai.id.desc())
    ).scalars().all()
    return {
        "items": [
            {
                "id": row.id,
                "experiment_id": row.experiment_id,
                "image_uid": row.image_uid,
                "fold": row.fold,
                "method": row.method,
                "predicted_label": row.predicted_label,
                "real_label": row.real_label,
                "confidence": row.confidence,
                "overlay_path": row.overlay_path,
                "heatmap_path": row.heatmap_path,
                "regions": row.regions,
                "interpretation": row.interpretation,
                "warnings": row.warnings,
            }
            for row in rows
        ],
        "total": len(rows),
        "note": (
            "Los mapas muestran regiones asociadas a la respuesta del modelo; no demuestran causalidad ni "
            "verifican la presencia de un fenómeno ambiental."
        ),
    }


@router.get("/runs/{run_id}/report", summary="Reporte científico en PDF, Excel, CSV o JSON")
def report(
    run_id: int,
    request: Request,
    format: str = Query("pdf", pattern="^(pdf|xlsx|csv|json)$"),
    db: Session = Depends(get_db),
    current: User = Depends(require("eval:export")),
):
    run = get_or_404(db, EvalRun, run_id, "Evaluación")
    data = {
        "dashboard": eval_views.dashboard(db, run),
        "results": eval_views.results(db, run),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "sections": eval_reports.SECTIONS,
    }
    directory = Path(settings.static_dir) / "fase3" / "reports"
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"{run.code}.{format}"
    figure_list = []
    if format == "pdf":
        figure_list = eval_reports.figures(data, Path(settings.static_dir) / "fase3" / "figuras" / run.code)
        data["figures"] = figure_list
        eval_reports.write_pdf(data, target, figure_list)
    elif format == "xlsx":
        eval_reports.write_xlsx(data, target)
    elif format == "csv":
        eval_reports.write_csv(data, target)
    else:
        eval_reports.write_json(data, target)
    size = target.stat().st_size
    db.add(
        EvalReport(
            eval_id=run.id,
            format=format,
            path=str(target),
            size_bytes=size,
            sections=eval_reports.SECTIONS,
            created_by=current.id,
        )
    )
    db.commit()
    log_event(
        db, user=current, module="evaluacion", action="exportación de reporte de evaluación",
        operation_type="consulta", entity="eval_reports", entity_id=run.id,
        ip_address=client_ip(request), detail=f"{run.code} · {format} · {size} bytes", commit=True,
    )
    media = {
        "pdf": "application/pdf",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "csv": "text/csv",
        "json": "application/json",
    }[format]
    return FileResponse(target, media_type=media, filename=f"{run.code}.{format}")
