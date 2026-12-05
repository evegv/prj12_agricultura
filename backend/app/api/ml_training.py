"""API de la Fase 2: experimentos de entrenamiento, monitoreo, resultados y XAI."""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.common import Pagination, get_or_404, paginate
from app.core.config import settings
from app.core.db import SessionLocal, get_db
from app.core.ml_catalog import MODEL_CATALOG
from app.core.security import client_ip, collect_permissions, decode_token, require
from app.models import User
from app.models_images import Image, ImageCategory
from app.models_ml import (
    MLCheckpoint,
    MLEvalMetric,
    MLExperiment,
    MLExplanation,
    MLLog,
    MLModel,
    MLPrediction,
    MLResourceSample,
    MLTrial,
    MLTrainMetric,
    TERMINAL_STATES,
)
from app.schemas_ml import DuplicateRequest, ExperimentCreate, ExplainRequest
from app.services import ml_experiments, ml_reports, ml_results
from app.services.audit import log_event
from training import dataset_loader, visualization

router = APIRouter(prefix="/training", tags=["Fase 2 · Entrenamiento de modelos"])

STATUS_LABELS = {
    "pendiente": "Pendiente",
    "preparando_datos": "Preparando datos",
    "ejecutando_optimizacion": "Optimizando hiperparámetros",
    "entrenando_modelo": "Entrenando modelo",
    "evaluando_fold": "Evaluando fold",
    "completado": "Completado",
    "cancelado": "Cancelado",
    "error": "Error",
}


def _experiment_payload(db: Session, experiment: MLExperiment) -> dict:
    model = db.get(MLModel, experiment.model_id) if experiment.model_id else None
    folds = db.execute(
        select(MLEvalMetric).where(MLEvalMetric.experiment_id == experiment.id).order_by(MLEvalMetric.outer_fold)
    ).scalars().all()
    trials = db.execute(
        select(func.count(MLTrial.id)).where(MLTrial.experiment_id == experiment.id)
    ).scalar_one()
    return {
        "id": experiment.id,
        "code": experiment.code,
        "name": experiment.name,
        "description": experiment.description,
        "dataset_id": experiment.dataset_id,
        "model_code": experiment.model_code,
        "model_name": model.name if model else experiment.model_code,
        "model_family": model.family if model else "",
        "status": experiment.status,
        "status_label": STATUS_LABELS.get(experiment.status, experiment.status),
        "stage_detail": experiment.stage_detail,
        "progress": experiment.progress,
        "current_outer_fold": experiment.current_outer_fold,
        "current_trial": experiment.current_trial,
        "current_epoch": experiment.current_epoch,
        "total_outer_folds": experiment.total_outer_folds,
        "trials_per_fold": experiment.trials_per_fold,
        "seed": experiment.seed,
        "config": experiment.config,
        "environment": experiment.environment,
        "metrics_agg": experiment.metrics_agg,
        "best_params": experiment.best_params,
        "error_message": experiment.error_message,
        "duration_s": experiment.duration_s,
        "elapsed_s": ml_experiments.elapsed_seconds(experiment),
        "started_at": experiment.started_at.isoformat() if experiment.started_at else None,
        "finished_at": experiment.finished_at.isoformat() if experiment.finished_at else None,
        "created_at": experiment.created_at.isoformat() if experiment.created_at else None,
        "created_by": experiment.created_by,
        "fold_results": [
            {
                "fold": row.outer_fold,
                "f1_macro": row.f1_macro,
                "accuracy": row.accuracy,
                "balanced_accuracy": row.balanced_accuracy,
                "n_samples": row.n_samples,
            }
            for row in folds
        ],
        "trials_count": int(trials),
        "terminal": experiment.status in TERMINAL_STATES,
    }


def _progress_payload(db: Session, experiment: MLExperiment) -> dict:
    last_metric = db.execute(
        select(MLTrainMetric)
        .where(MLTrainMetric.experiment_id == experiment.id)
        .order_by(MLTrainMetric.id.desc())
        .limit(2)
    ).scalars().all()
    last_trial = db.execute(
        select(MLTrial)
        .where(MLTrial.experiment_id == experiment.id, MLTrial.value.is_not(None))
        .order_by(MLTrial.id.desc())
        .limit(1)
    ).scalars().first()
    resource = db.execute(
        select(MLResourceSample)
        .where(MLResourceSample.experiment_id == experiment.id)
        .order_by(MLResourceSample.id.desc())
        .limit(1)
    ).scalars().first()
    elapsed = ml_experiments.elapsed_seconds(experiment) or 0.0
    remaining = None
    if 0 < experiment.progress < 100 and elapsed:
        remaining = round(elapsed * (100 - experiment.progress) / experiment.progress, 1)
    return {
        "id": experiment.id,
        "status": experiment.status,
        "status_label": STATUS_LABELS.get(experiment.status, experiment.status),
        "stage_detail": experiment.stage_detail,
        "progress": experiment.progress,
        "current_outer_fold": experiment.current_outer_fold,
        "current_trial": experiment.current_trial,
        "current_epoch": experiment.current_epoch,
        "total_outer_folds": experiment.total_outer_folds,
        "trials_per_fold": experiment.trials_per_fold,
        "elapsed_s": elapsed,
        "remaining_s": remaining,
        "error_message": experiment.error_message,
        "last_metrics": [
            {
                "epoch": row.epoch,
                "split": row.split,
                "phase": row.phase,
                "outer_fold": row.outer_fold,
                "loss": row.loss,
                "accuracy": row.accuracy,
                "f1_macro": row.f1_macro,
                "duration_s": row.duration_s,
            }
            for row in last_metric
        ],
        "best_trial": {
            "fold": last_trial.outer_fold,
            "trial": last_trial.trial_number + 1,
            "value": last_trial.value,
        } if last_trial else None,
        "resources": {
            "cpu_percent": resource.cpu_percent if resource else None,
            "ram_mb": resource.ram_mb if resource else None,
            "gpu_percent": resource.gpu_percent if resource else None,
            "vram_mb": resource.vram_mb if resource else None,
        } if resource else None,
        "terminal": experiment.status in TERMINAL_STATES,
    }


@router.get("/catalog", summary="Catálogo de arquitecturas y capacidades del servidor")
def catalog(
    db: Session = Depends(get_db),
    user: User = Depends(require("training:read")),
):
    models = db.execute(select(MLModel).order_by(MLModel.sort_order)).scalars().all()
    if not models:
        from app.core.ml_catalog import seed_ml_models

        seed_ml_models(db)
        models = db.execute(select(MLModel).order_by(MLModel.sort_order)).scalars().all()
    return {
        "models": [
            {
                "code": item.code,
                "name": item.name,
                "family": item.family,
                "description": item.description,
                "params_millions": item.params_millions,
                "size_mb": item.size_mb,
                "weights_id": item.weights_id,
                "pretrained_available": item.pretrained_available,
                "advantages": item.advantages,
                "limitations": item.limitations,
                "compute_requirements": item.compute_requirements,
                "gpu_compatible": item.gpu_compatible,
                "recommended_strategy": item.recommended_strategy,
                "default_image_size": item.default_image_size,
                "is_optional": item.is_optional,
            }
            for item in models
        ],
        "runtime": ml_experiments.runtime_status(),
        "defaults": {
            "outer_folds": 5,
            "inner_folds": 3,
            "objective": "f1_macro",
            "n_trials": 3,
            "image_size": 224,
        },
        "active_experiment": (
            _experiment_payload(db, experiment) if (experiment := ml_experiments.active_experiment(db)) else None
        ),
    }


@router.get("/datasets/{dataset_id}/feasibility", summary="Comprobación previa del dataset")
def feasibility(
    dataset_id: int,
    outer_folds: int = Query(5, ge=2, le=10),
    inner_folds: int = Query(3, ge=2, le=10),
    min_class_samples: int = Query(5, ge=1, le=1000),
    splitter: str = Query("auto"),
    db: Session = Depends(get_db),
    user: User = Depends(require("training:read")),
):
    try:
        described = dataset_loader.describe_dataset(db, dataset_id, min_class_samples)
    except dataset_loader.DatasetError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    problems: list[str] = []
    warnings: list[str] = []
    usable = [item for item in described["classes"] if item["usable"]]
    if len(usable) < 2:
        problems.append("Se necesitan al menos dos clases con muestras suficientes.")
    if usable and min(item["images"] for item in usable) < outer_folds:
        problems.append(
            f"La clase menos representada tiene {min(item['images'] for item in usable)} imágenes y "
            f"se piden {outer_folds} folds externos."
        )
    wants_groups = splitter in {"auto", "stratified_group"}
    if described["has_groups"] and wants_groups:
        if described.get("grouping_compatible"):
            if len(described["groups"]) < outer_folds:
                problems.append(
                    f"Hay {len(described['groups'])} grupos con imágenes y se piden {outer_folds} "
                    "particiones por grupo."
                )
            else:
                warnings.append(
                    "Se usará StratifiedGroupKFold: ninguna imagen del mismo grupo aparecerá a la vez "
                    "en entrenamiento y validación."
                )
        elif splitter == "stratified_group":
            problems.append(
                "Se exigió StratifiedGroupKFold, pero las categorías están contenidas en un único "
                "grupo cada una: esa partición dejaría clases fuera de algunos folds. Cambie la "
                "estrategia a automática o estratificada."
            )
        else:
            warnings.append(
                "Las categorías están anidadas en pocos grupos, así que la separación por grupo no es "
                "viable: se usará StratifiedKFold (estratificado por clase) y el riesgo de dependencia "
                "por grupo quedará documentado en las limitaciones."
            )
    elif not described["has_groups"]:
        warnings.append(
            "El dataset no declara grupos: se usará StratifiedKFold. Si las imágenes comparten "
            "lote o ubicación, existe riesgo de dependencia espacial entre folds."
        )
    if described["excluded"]["duplicadas"]:
        warnings.append(
            f"{described['excluded']['duplicadas']} imágenes duplicadas se excluirán del entrenamiento "
            "para evitar fuga de información."
        )
    return {
        **described,
        "requested": {"outer_folds": outer_folds, "inner_folds": inner_folds, "splitter": splitter},
        "problems": problems,
        "warnings": warnings,
        "ok": not problems,
    }


@router.post("/experiments", status_code=status.HTTP_201_CREATED, summary="Crear y lanzar un experimento")
def create_experiment(
    payload: ExperimentCreate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("training:write")),
):
    data = payload.model_dump(exclude_none=True)
    if data.get("hyperparameters"):
        data["hyperparameters"] = {
            key: {k: v for k, v in value.items() if v is not None}
            for key, value in data["hyperparameters"].items()
        }
    experiment = ml_experiments.create_experiment(db, data, current)
    log_event(
        db, user=current, module="entrenamiento", action="creación de experimento de entrenamiento",
        operation_type="creacion", entity="ml_experiments", entity_id=experiment.id,
        ip_address=client_ip(request),
        detail=f"{experiment.code} · {experiment.model_code} · dataset {experiment.dataset_id}",
        commit=True,
    )
    return _experiment_payload(db, experiment)


@router.get("/experiments", summary="Listar experimentos")
def list_experiments(
    db: Session = Depends(get_db),
    pagination: Pagination = Depends(),
    status_filter: str | None = Query(None, alias="status"),
    model_code: str | None = None,
    dataset_id: int | None = None,
    user: User = Depends(require("training:read")),
):
    stmt = select(MLExperiment)
    if status_filter:
        stmt = stmt.where(MLExperiment.status == status_filter)
    if model_code:
        stmt = stmt.where(MLExperiment.model_code == model_code)
    if dataset_id:
        stmt = stmt.where(MLExperiment.dataset_id == dataset_id)
    stmt = stmt.order_by(MLExperiment.id.desc())
    page = paginate(db, stmt, pagination.page, pagination.page_size)
    page["items"] = [_experiment_payload(db, item) for item in page["items"]]
    return page


@router.get("/experiments/{experiment_id}", summary="Detalle de un experimento")
def get_experiment(
    experiment_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require("training:read")),
):
    experiment = get_or_404(db, MLExperiment, experiment_id, "Experimento")
    return _experiment_payload(db, experiment)


@router.get("/experiments/{experiment_id}/progress", summary="Estado y avance del entrenamiento")
def progress(
    experiment_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require("training:read")),
):
    experiment = get_or_404(db, MLExperiment, experiment_id, "Experimento")
    return _progress_payload(db, experiment)


@router.get("/experiments/{experiment_id}/stream", summary="Flujo SSE con el progreso en tiempo real")
def stream(experiment_id: int, request: Request, token: str = Query(..., description="JWT de sesión")):
    payload = decode_token(token)
    with SessionLocal() as db:
        user = db.execute(select(User).where(User.email == payload.get("sub"))).scalar_one_or_none()
        if user is None or not user.is_active:
            raise HTTPException(status_code=401, detail="Usuario no válido")
        if "*" not in collect_permissions(user) and "training:read" not in collect_permissions(user):
            raise HTTPException(status_code=403, detail="No tiene permisos para ver el entrenamiento")
        if db.get(MLExperiment, experiment_id) is None:
            raise HTTPException(status_code=404, detail="Experimento no encontrado")

    def event_stream():
        for _ in range(3600):
            with SessionLocal() as session:
                experiment = session.get(MLExperiment, experiment_id)
                if experiment is None:
                    yield "event: error\ndata: {}\n\n"
                    return
                data = _progress_payload(session, experiment)
            yield f"data: {json.dumps(data, ensure_ascii=False)}\n\n"
            if data["terminal"]:
                return
            time.sleep(1.5)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/experiments/{experiment_id}/cancel", summary="Cancelar un entrenamiento")
def cancel(
    experiment_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("training:write")),
):
    experiment = get_or_404(db, MLExperiment, experiment_id, "Experimento")
    result = ml_experiments.cancel_experiment(db, experiment)
    log_event(
        db, user=current, module="entrenamiento", action="cancelación de experimento",
        operation_type="modificacion", entity="ml_experiments", entity_id=experiment.id,
        ip_address=client_ip(request), detail=result["detail"], commit=True,
    )
    return result


@router.get("/experiments/{experiment_id}/logs", summary="Registros del entrenamiento")
def logs(
    experiment_id: int,
    limit: int = Query(200, ge=1, le=2000),
    db: Session = Depends(get_db),
    user: User = Depends(require("training:read")),
):
    experiment = get_or_404(db, MLExperiment, experiment_id, "Experimento")
    rows = db.execute(
        select(MLLog)
        .where(MLLog.experiment_id == experiment.id)
        .order_by(MLLog.id.desc())
        .limit(limit)
    ).scalars().all()
    items = [
        {
            "id": row.id,
            "level": row.level,
            "message": row.message,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in reversed(rows)
    ]
    tail = ""
    path = Path(experiment.log_path) if experiment.log_path else None
    if path and path.is_file():
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            tail = "\n".join(lines[-80:])
        except OSError:
            tail = ""
    return {"items": items, "total": len(items), "file_tail": tail}


@router.get("/experiments/{experiment_id}/metrics", summary="Series de entrenamiento para el monitoreo en vivo")
def live_metrics(
    experiment_id: int,
    limit_points: int = Query(2000, ge=50, le=20000),
    db: Session = Depends(get_db),
    user: User = Depends(require("training:read")),
):
    experiment = get_or_404(db, MLExperiment, experiment_id, "Experimento")
    rows = db.execute(
        select(MLTrainMetric)
        .where(MLTrainMetric.experiment_id == experiment.id)
        .order_by(MLTrainMetric.outer_fold, MLTrainMetric.epoch)
        .limit(limit_points)
    ).scalars().all()
    by_fold: dict[int, dict] = {}
    for row in rows:
        entry = by_fold.setdefault(row.outer_fold, {"fold": row.outer_fold, "train": [], "val": []})
        key = "val" if row.split == "val" else "train"
        entry[key].append(
            {
                "epoch": row.epoch,
                "phase": row.phase,
                "loss": row.loss,
                "accuracy": row.accuracy,
                "f1_macro": row.f1_macro,
            }
        )
    trials = db.execute(
        select(MLTrial)
        .where(MLTrial.experiment_id == experiment.id)
        .order_by(MLTrial.outer_fold, MLTrial.trial_number)
    ).scalars().all()
    series: dict[int, list] = {}
    for row in trials:
        series.setdefault(row.outer_fold, []).append(
            {"trial": row.trial_number + 1, "value": row.value, "state": row.state, "duration_s": row.duration_s}
        )
    optuna = []
    for fold_number, points in sorted(series.items()):
        best = None
        enriched = []
        for point in points:
            if point["value"] is not None:
                best = point["value"] if best is None else max(best, point["value"])
            enriched.append({**point, "best": best})
        optuna.append({"fold": fold_number, "points": enriched})
    return {
        "folds": [by_fold[key] for key in sorted(by_fold)],
        "optuna": optuna,
        "trials_total": len(trials),
    }


@router.get("/experiments/{experiment_id}/results", summary="Resultados externos, gráficos e interpretaciones")
def results(
    experiment_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require("training:read")),
):
    experiment = get_or_404(db, MLExperiment, experiment_id, "Experimento")
    payload = ml_results.build_results(db, experiment)
    directory = Path(settings.static_dir) / "fase2" / "figuras" / experiment.code
    payload["figures"] = visualization.generate(db, experiment, directory)
    return payload


@router.get("/experiments/{experiment_id}/predictions", summary="Predicciones externas del experimento")
def predictions(
    experiment_id: int,
    fold: int | None = None,
    errors_only: bool = False,
    limit: int = Query(200, ge=1, le=2000),
    db: Session = Depends(get_db),
    user: User = Depends(require("training:read")),
):
    experiment = get_or_404(db, MLExperiment, experiment_id, "Experimento")
    stmt = select(MLPrediction).where(MLPrediction.experiment_id == experiment.id)
    if fold:
        stmt = stmt.where(MLPrediction.outer_fold == fold)
    if errors_only:
        stmt = stmt.where(MLPrediction.correct.is_(False))
    rows = db.execute(stmt.order_by(MLPrediction.outer_fold, MLPrediction.image_uid).limit(limit)).scalars().all()
    return {
        "items": [
            {
                "image_uid": row.image_uid,
                "image_id": row.image_id,
                "fold": row.outer_fold,
                "real": row.y_true,
                "predicted": row.y_pred,
                "confidence": row.confidence,
                "correct": row.correct,
                "proba": row.proba,
            }
            for row in rows
        ],
        "total": len(rows),
    }


@router.post("/experiments/{experiment_id}/explain", summary="Explicar una predicción con Grad-CAM o IG")
def explain(
    experiment_id: int,
    payload: ExplainRequest,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("training:explain")),
):
    from training import explainability

    experiment = get_or_404(db, MLExperiment, experiment_id, "Experimento")
    checkpoint_rows = db.execute(
        select(MLCheckpoint)
        .where(MLCheckpoint.experiment_id == experiment.id)
        .order_by(MLCheckpoint.outer_fold)
    ).scalars().all()
    if not checkpoint_rows:
        raise HTTPException(status_code=400, detail="El experimento no tiene checkpoints todavía")

    fold = payload.outer_fold or checkpoint_rows[-1].outer_fold
    checkpoint = next((row for row in checkpoint_rows if row.outer_fold == fold), None)
    if checkpoint is None:
        raise HTTPException(status_code=404, detail=f"No hay checkpoint del fold {fold}")

    stmt = select(MLPrediction).where(
        MLPrediction.experiment_id == experiment.id, MLPrediction.outer_fold == fold
    )
    if payload.image_uid:
        stmt = stmt.where(MLPrediction.image_uid == payload.image_uid)
        prediction = db.execute(stmt).scalars().first()
        if prediction is None:
            raise HTTPException(status_code=404, detail="La imagen no pertenece a ese fold externo")
    else:
        prediction = db.execute(stmt.order_by(MLPrediction.confidence).limit(1)).scalars().first()
        if prediction is None:
            raise HTTPException(status_code=404, detail="El fold no tiene predicciones registradas")

    image = db.get(Image, prediction.image_id) if prediction.image_id else None
    if image is None or not image.stored_path:
        raise HTTPException(status_code=404, detail="No se encontró el archivo original de la imagen")

    model, meta = explainability.load_fold_model(checkpoint.path)
    image_path = Path(settings.uploads_dir) / image.stored_path.removeprefix("/uploads/")
    mean = tuple(meta.get("mean") or (0.485, 0.456, 0.406))
    std = tuple(meta.get("std") or (0.229, 0.224, 0.225))
    tensor = explainability.prepare_input(image_path, int(meta.get("image_size", 224)), mean, std)
    classes = meta.get("classes") or []
    if payload.method == "integrated_gradients":
        heatmap, predicted_index = explainability.integrated_gradients(model, tensor)
        with __import__("torch").no_grad():
            probabilities = __import__("torch").softmax(model(tensor), dim=1)[0].numpy()
    else:
        heatmap, probabilities, predicted_index = explainability.grad_cam(
            model, tensor, meta.get("model_code", experiment.model_code)
        )
    predicted_label = classes[predicted_index] if predicted_index < len(classes) else str(predicted_index)
    confidence = float(probabilities[predicted_index]) if predicted_index < len(probabilities) else 0.0
    output_dir = Path(settings.static_dir) / "fase2" / "explicaciones" / experiment.code
    paths = explainability.render(
        image_path, heatmap, output_dir,
        f"{prediction.image_uid}_{payload.method}", Path(settings.static_dir),
    )
    top_regions = explainability.regions(heatmap)
    interpretation = explainability.interpret(
        predicted_label, prediction.y_true, confidence, top_regions, payload.method
    )

    existing = db.execute(
        select(MLExplanation).where(
            MLExplanation.experiment_id == experiment.id,
            MLExplanation.outer_fold == fold,
            MLExplanation.image_uid == prediction.image_uid,
            MLExplanation.method == payload.method,
        )
    ).scalars().first()
    values = {
        "predicted_label": predicted_label,
        "real_label": prediction.y_true,
        "confidence": round(confidence, 4),
        "proba": {name: round(float(probabilities[index]), 4) for index, name in enumerate(classes)},
        "original_path": paths["original"],
        "heatmap_path": paths["heatmap"],
        "overlay_path": paths["overlay"],
        "top_regions": top_regions[:5],
        "interpretation": interpretation,
        "created_by": current.id,
    }
    if existing:
        for key, value in values.items():
            setattr(existing, key, value)
        row = existing
    else:
        row = MLExplanation(
            experiment_id=experiment.id, outer_fold=fold, image_uid=prediction.image_uid,
            method=payload.method, **values,
        )
        db.add(row)
    db.commit()
    db.refresh(row)
    log_event(
        db, user=current, module="entrenamiento", action="explicación de predicción",
        operation_type="consulta", entity="ml_explanations", entity_id=row.id,
        ip_address=client_ip(request), detail=f"{experiment.code} · {prediction.image_uid} · {payload.method}",
        commit=True,
    )
    return {
        "id": row.id,
        "image_uid": row.image_uid,
        "image_id": prediction.image_id,
        "outer_fold": fold,
        "method": payload.method,
        "predicted_label": predicted_label,
        "real_label": prediction.y_true,
        "confidence": round(confidence, 4),
        "proba": values["proba"],
        "original_path": paths["original"],
        "heatmap_path": paths["heatmap"],
        "overlay_path": paths["overlay"],
        "top_regions": top_regions[:5],
        "interpretation": interpretation,
        "correct": bool(predicted_label == prediction.y_true),
    }


@router.get("/experiments/{experiment_id}/explanations", summary="Explicaciones registradas")
def list_explanations(
    experiment_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require("training:read")),
):
    experiment = get_or_404(db, MLExperiment, experiment_id, "Experimento")
    rows = db.execute(
        select(MLExplanation)
        .where(MLExplanation.experiment_id == experiment.id)
        .order_by(MLExplanation.id.desc())
    ).scalars().all()
    return {
        "items": [
            {
                "id": item.id,
                "image_uid": item.image_uid,
                "outer_fold": item.outer_fold,
                "method": item.method,
                "predicted_label": item.predicted_label,
                "real_label": item.real_label,
                "confidence": item.confidence,
                "overlay_path": item.overlay_path,
                "heatmap_path": item.heatmap_path,
                "top_regions": item.top_regions,
                "interpretation": item.interpretation,
                "created_at": item.created_at.isoformat() if item.created_at else None,
            }
            for item in rows
        ],
        "total": len(rows),
    }


@router.get("/experiments/{experiment_id}/checkpoints/{fold}", summary="Descargar el checkpoint de un fold")
def download_checkpoint(
    experiment_id: int,
    fold: int,
    db: Session = Depends(get_db),
    current: User = Depends(require("training:export")),
):
    experiment = get_or_404(db, MLExperiment, experiment_id, "Experimento")
    row = db.execute(
        select(MLCheckpoint).where(
            MLCheckpoint.experiment_id == experiment.id, MLCheckpoint.outer_fold == fold
        )
    ).scalars().first()
    if row is None or not Path(row.path).is_file():
        raise HTTPException(status_code=404, detail="Checkpoint no encontrado")
    return FileResponse(row.path, media_type="application/octet-stream", filename=f"{experiment.code}_fold_{fold}.pt")


@router.post("/experiments/{experiment_id}/duplicate", status_code=status.HTTP_201_CREATED, summary="Duplicar un experimento")
def duplicate(
    experiment_id: int,
    payload: DuplicateRequest,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("training:write")),
):
    experiment = get_or_404(db, MLExperiment, experiment_id, "Experimento")
    config = dict(experiment.config or {})
    config["name"] = payload.name or f"Copia de {experiment.name}"[:160]
    new_experiment = ml_experiments.create_experiment(db, config, current)
    log_event(
        db, user=current, module="entrenamiento", action="duplicación de experimento",
        operation_type="creacion", entity="ml_experiments", entity_id=new_experiment.id,
        ip_address=client_ip(request), detail=f"origen {experiment.code}", commit=True,
    )
    return _experiment_payload(db, new_experiment)


@router.get("/experiments/{experiment_id}/report", summary="Reporte del experimento (PDF, Excel o CSV)")
def report(
    experiment_id: int,
    request: Request,
    format: str = Query("pdf", pattern="^(pdf|xlsx|csv)$"),
    db: Session = Depends(get_db),
    current: User = Depends(require("training:export")),
):
    experiment = get_or_404(db, MLExperiment, experiment_id, "Experimento")
    data = ml_results.build_results(db, experiment)
    figures = []
    if format == "pdf":
        directory = Path(settings.static_dir) / "fase2" / "figuras" / experiment.code
        figures = visualization.generate(db, experiment, directory)
    directory = Path(settings.static_dir) / "fase2" / "reports"
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"{experiment.code}.{format}"
    if format == "pdf":
        ml_reports.write_pdf(data, target, figures=figures)
    elif format == "xlsx":
        ml_reports.write_xlsx(data, target)
    else:
        ml_reports.write_csv(data, target)
    log_event(
        db, user=current, module="entrenamiento", action="exportación de reporte de experimento",
        operation_type="consulta", entity="ml_experiments", entity_id=experiment.id,
        ip_address=client_ip(request), detail=f"{experiment.code} · {format}", commit=True,
    )
    media = {
        "pdf": "application/pdf",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "csv": "text/csv",
    }[format]
    return FileResponse(target, media_type=media, filename=f"{experiment.code}.{format}")


@router.get("/compare", summary="Comparación de experimentos por resultados externos")
def compare(
    ids: str = Query(..., description="Identificadores separados por coma"),
    db: Session = Depends(get_db),
    user: User = Depends(require("training:read")),
):
    try:
        experiment_ids = [int(value) for value in ids.split(",") if value.strip()][:8]
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Los identificadores deben ser numéricos") from exc
    if not experiment_ids:
        raise HTTPException(status_code=400, detail="Indique al menos un experimento")
    return ml_results.comparison(db, experiment_ids)
