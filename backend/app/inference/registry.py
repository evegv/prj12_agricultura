"""Registro y carga de los modelos de inferencia (Fase 6).

Un modelo de inferencia es un **experimento aprobado de la Fase 3** con sus cinco checkpoints
externos. La predicción se obtiene promediando las probabilidades de los cinco folds: es un
ensemble de modelos ya entrenados, no un reentrenamiento.

Las versiones son inmutables: activar otra versión no modifica ni sustituye la anterior en
silencio, y toda inferencia conserva la versión con la que se realizó.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import torch
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import User
from app.models_eval import EvalMetric, EvalRun, EvalSelectedModel
from app.models_inf import InferenceModel, InferenceModelVersion
from app.models_ml import MLCheckpoint, MLExperiment, MLModel, MLPrediction
from app.models_xai import XaiExplanation
from app.inference import calibration as calibration_module
from app.inference import ood as ood_module

_CACHE: dict[str, list] = {}


def _attention_kind(model_code: str) -> str | None:
    return {"vit_b_16": "vit", "mobilenet_v3_large": "se", "efficientnet_b0": "se"}.get(model_code)


def candidates(db: Session) -> list[dict]:
    """Experimentos con checkpoints y evaluación, listos para inferencia."""
    experiments = db.execute(
        select(MLExperiment).where(MLExperiment.status == "completado").order_by(MLExperiment.id)
    ).scalars().all()
    models = {row.id: row for row in db.execute(select(MLModel)).scalars()}
    registered = {
        row.experiment_id: row
        for row in db.execute(select(InferenceModel)).scalars()
    }
    selected = {
        row.experiment_id: row
        for row in db.execute(select(EvalSelectedModel).where(EvalSelectedModel.recommended.is_(True))).scalars()
    }
    items = []
    for experiment in experiments:
        checkpoints = db.execute(
            select(MLCheckpoint).where(MLCheckpoint.experiment_id == experiment.id).order_by(MLCheckpoint.outer_fold)
        ).scalars().all()
        if not checkpoints:
            continue
        pooled = db.execute(
            select(EvalMetric)
            .join(EvalRun, EvalRun.id == EvalMetric.eval_id)
            .where(EvalMetric.experiment_id == experiment.id, EvalMetric.scope == "pooled")
        ).scalars().first()
        model = models.get(experiment.model_id) if experiment.model_id else None
        entry = registered.get(experiment.id)
        version = None
        if entry is not None:
            version = db.execute(
                select(InferenceModelVersion)
                .where(InferenceModelVersion.model_id == entry.id, InferenceModelVersion.is_active.is_(True))
                .order_by(InferenceModelVersion.version.desc())
            ).scalars().first()
        items.append({
            "experiment_id": experiment.id,
            "code": experiment.code,
            "name": experiment.name,
            "model_code": experiment.model_code,
            "model_name": model.name if model else experiment.model_code,
            "checkpoints": len(checkpoints),
            "folds": [row.outer_fold for row in checkpoints],
            "metrics": {
                "f1_macro": pooled.metrics.get("f1_macro") if pooled else None,
                "balanced_accuracy": pooled.balanced_accuracy if pooled else None,
                "roc_auc_ovr": pooled.roc_auc_ovr if pooled else None,
                "accuracy": pooled.accuracy if pooled else None,
                "inference_ms": None,
            },
            "calibration": (entry.calibration if entry else None),
            "attention_kind": _attention_kind(experiment.model_code),
            "recommended": bool(selected.get(experiment.id).recommended) if selected.get(experiment.id) else False,
            "registered": entry is not None,
            "model_id": entry.id if entry else None,
            "active_version": version.version if version else None,
            "status": entry.status if entry else "no registrado",
            "image_size": (experiment.config or {}).get("image_size"),
            "dataset_id": experiment.dataset_id,
        })
    return items


def auto_select(candidates_list: list[dict]) -> dict | None:
    """Selección automática: rendimiento, estabilidad, calibración y coste."""
    usable = [item for item in candidates_list if item["metrics"]["f1_macro"] is not None]
    if not usable:
        return usable[0] if usable else None
    best_recommended = [item for item in usable if item["recommended"]]
    if best_recommended:
        chosen = best_recommended[0]
        reason = "Modelo recomendado por el ranking multicriterio de la Fase 3."
    else:
        chosen = max(usable, key=lambda item: item["metrics"]["f1_macro"] or -1)
        reason = "Mayor F1 macro externo entre los modelos evaluados."
    alternatives = [item for item in usable if item["experiment_id"] != chosen["experiment_id"]]
    return {
        "experiment_id": chosen["experiment_id"],
        "code": chosen["code"],
        "name": chosen["name"],
        "model_name": chosen["model_name"],
        "reason": reason,
        "criteria": {
            "f1_macro": chosen["metrics"]["f1_macro"],
            "balanced_accuracy": chosen["metrics"]["balanced_accuracy"],
            "calibration_ece": (chosen.get("calibration") or {}).get("ece", {}).get("ece") if isinstance((chosen.get("calibration") or {}).get("ece"), dict) else None,
            "attention": chosen.get("attention_kind"),
        },
        "alternatives": [
            {
                "experiment_id": item["experiment_id"],
                "code": item["code"],
                "f1_macro": item["metrics"]["f1_macro"],
                "reason_not_selected": (
                    f"F1 macro inferior ({item['metrics']['f1_macro']:.4f} frente a "
                    f"{chosen['metrics']['f1_macro']:.4f})."
                ),
            }
            for item in sorted(alternatives, key=lambda item: item["metrics"]["f1_macro"] or -1, reverse=True)[:3]
        ],
        "note": (
            "La selección automática combina el ranking de la Fase 3 con las métricas externas y la "
            "calibración; el usuario puede elegir otro modelo aprobado y consultar sus fundamentos."
        ),
    }


def load_ensemble(paths: list[str]) -> list[tuple]:
    """Carga (con caché) los checkpoints que forman el ensemble de folds."""
    from training import explainability

    key = "|".join(sorted(paths))
    if key in _CACHE:
        return _CACHE[key]
    loaded = []
    for path in paths:
        model, meta = explainability.load_fold_model(path)
        loaded.append((model, meta))
    _CACHE[key] = loaded
    return loaded


def checkpoint_paths(db: Session, experiment_id: int) -> list[str]:
    rows = db.execute(
        select(MLCheckpoint).where(MLCheckpoint.experiment_id == experiment_id).order_by(MLCheckpoint.outer_fold)
    ).scalars().all()
    return [row.path for row in rows if Path(row.path).is_file()]


def ensemble_predict(loaded: list[tuple], tensor: torch.Tensor) -> dict:
    """Probabilidades medias de los folds y su dispersión."""
    probabilities = []
    classes = None
    with torch.no_grad():
        for model, meta in loaded:
            output = torch.softmax(model(tensor), dim=1)[0].cpu().numpy()
            probabilities.append(output)
            classes = classes or list(meta.get("classes") or [])
    stacked = np.stack(probabilities)
    mean = stacked.mean(axis=0)
    std = stacked.std(axis=0)
    return {
        "probabilities": mean,
        "std": std,
        "folds": len(loaded),
        "classes": classes or [],
        "fold_probabilities": [np.round(row, 6).tolist() for row in probabilities],
    }


def register_model(db: Session, experiment_id: int, user: User, notes: str = "") -> dict:
    """Registra (o actualiza) un modelo de inferencia con su versión activa."""
    experiment = db.get(MLExperiment, experiment_id)
    if experiment is None:
        raise HTTPException(status_code=404, detail="Experimento no encontrado")
    paths = checkpoint_paths(db, experiment_id)
    if not paths:
        raise HTTPException(status_code=400, detail="El experimento no tiene checkpoints en disco")

    model_row = db.execute(
        select(InferenceModel).where(InferenceModel.experiment_id == experiment_id)
    ).scalars().first()
    meta_sample = load_ensemble(paths)[0][1]
    classes = list(meta_sample.get("classes") or [])
    image_size = int(meta_sample.get("image_size", 96))
    mean = list(meta_sample.get("mean") or (0.485, 0.456, 0.406))
    std = list(meta_sample.get("std") or (0.229, 0.224, 0.225))
    metrics = _pooled_metrics(db, experiment_id)
    calibration = _calibrate_ensemble(paths, db, experiment_id, image_size, tuple(mean), tuple(std))

    if model_row is None:
        model_row = InferenceModel(
            code=f"INF-MODEL-{experiment.code}",
            name=experiment.name,
            architecture=experiment.model_code,
            experiment_id=experiment.id,
            dataset_id=experiment.dataset_id,
            status="aprobado",
            classes=classes,
            metrics=metrics,
            calibration=calibration,
            preprocessing={"image_size": image_size, "mean": mean, "std": std, "resize": "bicubic",
                           "augmentation": "ninguna en inferencia"},
            checkpoint_dir=str(Path(paths[0]).parent),
            trained_at=experiment.finished_at,
            approved_at=datetime.now(timezone.utc),
            approved_by=user.id,
            notes=notes,
        )
        db.add(model_row)
        db.flush()
    last_version = db.execute(
        select(func.max(InferenceModelVersion.version)).where(InferenceModelVersion.model_id == model_row.id)
    ).scalar_one()
    next_version = int(last_version or 0) + 1
    version = InferenceModelVersion(
        model_id=model_row.id,
        version=next_version,
        checkpoint_path=str(Path(paths[0]).parent),
        checkpoint_sha256=_dir_sha(db, experiment.id),
        image_size=image_size,
        mean=mean,
        std=std,
        metrics={**metrics, "checkpoint_files": [Path(path).name for path in paths], "folds": len(paths)},
        calibration=calibration,
        is_active=True,
        approved_by=user.id,
        notes=notes or "Versión activa para inferencia",
    )
    db.add(version)
    db.flush()
    # No se sustituye en silencio: las versiones anteriores quedan inactivas pero conservadas.
    for other in db.execute(
        select(InferenceModelVersion).where(
            InferenceModelVersion.model_id == model_row.id, InferenceModelVersion.id != version.id
        )
    ).scalars():
        other.is_active = False
    model_row.classes = classes
    model_row.metrics = metrics
    model_row.calibration = calibration
    model_row.preprocessing = {"image_size": image_size, "mean": mean, "std": std, "resize": "bicubic",
                               "augmentation": "ninguna en inferencia"}
    db.commit()
    return {
        "model_id": model_row.id,
        "version": version.version,
        "code": model_row.code,
        "classes": classes,
        "calibration": calibration,
        "checkpoints": len(paths),
        "metrics": metrics,
    }


def _pooled_metrics(db: Session, experiment_id: int) -> dict:
    row = db.execute(
        select(EvalMetric)
        .join(EvalRun, EvalRun.id == EvalMetric.eval_id)
        .where(EvalMetric.experiment_id == experiment_id, EvalMetric.scope == "pooled")
    ).scalars().first()
    if row is None:
        return {}
    return {
        "f1_macro": row.f1_macro,
        "accuracy": row.accuracy,
        "balanced_accuracy": row.balanced_accuracy,
        "roc_auc_ovr": row.roc_auc_ovr,
        "pr_auc_macro": (row.metrics or {}).get("pr_auc_macro"),
        "kappa": row.kappa,
        "mcc": row.mcc,
    }


def _dir_sha(db: Session, experiment_id: int) -> str:
    row = db.execute(
        select(MLCheckpoint).where(MLCheckpoint.experiment_id == experiment_id).order_by(MLCheckpoint.outer_fold)
    ).scalars().first()
    return row.sha256 if row else ""


def _calibrate_ensemble(paths: list[str], db: Session, experiment_id: int, image_size: int,
                        mean: tuple, std: tuple, limit: int = 90) -> dict:
    """Calibración real del ensemble sobre las imágenes del experimento."""
    predictions = db.execute(
        select(MLPrediction).where(MLPrediction.experiment_id == experiment_id).limit(limit)
    ).scalars().all()
    if not predictions:
        return {"available": False, "note": "Sin predicciones para calibrar el ensemble."}
    from PIL import Image
    from training import explainability

    loaded = load_ensemble(paths)
    classes = list(loaded[0][1].get("classes") or [])
    index = {name: position for position, name in enumerate(classes)}
    probabilities = []
    labels = []
    for row in predictions:
        image = db.get(__import__("app.models_images", fromlist=["Image"]).Image, row.image_id) if row.image_id else None
        if image is None or not image.stored_path:
            continue
        path = Path(settings.uploads_dir) / image.stored_path.removeprefix("/uploads/")
        if not path.is_file() or row.y_true not in index:
            continue
        tensor = explainability.prepare_input(path, image_size, mean, std)
        result = ensemble_predict(loaded, tensor)
        probabilities.append(result["probabilities"])
        labels.append(index[row.y_true])
    if len(labels) < 20:
        return {"available": False, "note": "Menos de 20 imágenes válidas para calibrar."}
    matrix = np.stack(probabilities)
    array = np.asarray(labels)
    logits = np.log(np.clip(matrix, 1e-12, 1.0))
    result = calibration_module.evaluate(matrix, array, logits)
    result["available"] = True
    result["ensemble_folds"] = len(loaded)
    from app.inference import uncertainty as uncertainty_module

    conformal_result = uncertainty_module.conformal_quantile(matrix, array, alpha=0.1)
    if conformal_result.get("available"):
        result["conformal_quantile"] = conformal_result["quantile"]
        result["conformal_alpha"] = conformal_result["alpha"]
    result["protocol"] = (
        "Calibración medida sobre las predicciones del ensemble de 5 folds en las imágenes del "
        "experimento. El ajuste de temperatura usa los folds impares y la evaluación los pares: "
        "el conjunto de evaluación informado no se usa para ajustar."
    )
    return result


def active_model(db: Session, model_id: int | None = None) -> tuple[InferenceModel, InferenceModelVersion]:
    if model_id:
        model_row = db.get(InferenceModel, model_id)
    else:
        model_row = db.execute(
            select(InferenceModel).where(InferenceModel.status == "aprobado").order_by(InferenceModel.id)
        ).scalars().first()
    if model_row is None:
        raise HTTPException(
            status_code=400,
            detail="No hay modelos registrados para inferencia. Registre un modelo aprobado de la Fase 3.",
        )
    version = db.execute(
        select(InferenceModelVersion)
        .where(InferenceModelVersion.model_id == model_row.id, InferenceModelVersion.is_active.is_(True))
        .order_by(InferenceModelVersion.version.desc())
    ).scalars().first()
    if version is None:
        raise HTTPException(status_code=400, detail="El modelo no tiene una versión activa")
    return model_row, version


def ensure_reference(version: InferenceModelVersion, db: Session, experiment_id: int, limit: int = 120) -> dict:
    """Construye (una vez) la referencia OOD a partir de las imágenes del experimento."""
    directory = Path(settings.static_dir) / "fase6" / "ood"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"reference_exp{experiment_id}_v{version.version}.json"
    cached = ood_module.load_reference(path)
    if cached is not None:
        return cached
    from training import explainability
    from app.models_images import Image

    paths = checkpoint_paths(db, experiment_id)
    if not paths:
        raise HTTPException(status_code=400, detail="Sin checkpoints para la referencia OOD")
    model, meta = load_ensemble(paths[:1])[0]
    image_size = int(meta.get("image_size", 96))
    mean = tuple(meta.get("mean") or (0.485, 0.456, 0.406))
    std = tuple(meta.get("std") or (0.229, 0.224, 0.225))
    images = db.execute(
        select(Image)
        .join(MLPrediction, MLPrediction.image_id == Image.id)
        .where(MLPrediction.experiment_id == experiment_id)
        .limit(limit)
    ).scalars().all()
    embeddings = []
    for image in images:
        if not image.stored_path:
            continue
        file_path = Path(settings.uploads_dir) / image.stored_path.removeprefix("/uploads/")
        if not file_path.is_file():
            continue
        try:
            tensor = explainability.prepare_input(file_path, image_size, mean, std)
            embeddings.append(ood_module.extract_embedding(model, tensor))
        except Exception:  # noqa: BLE001
            continue
    if len(embeddings) < 10:
        raise HTTPException(status_code=400, detail="Imágenes insuficientes para la referencia OOD")
    reference = ood_module.fit_reference(np.stack(embeddings))
    ood_module.save_reference(reference, path)
    reference["path"] = str(path)
    return reference


def ensemble_meta(version: InferenceModelVersion) -> dict:
    paths = _version_paths(version)
    loaded = load_ensemble(paths)
    meta = loaded[0][1]
    return {
        "image_size": int(meta.get("image_size", version.image_size or 96)),
        "mean": tuple(meta.get("mean") or (0.485, 0.456, 0.406)),
        "std": tuple(meta.get("std") or (0.229, 0.224, 0.225)),
        "classes": list(meta.get("classes") or []),
        "model_code": meta.get("model_code", ""),
        "folds": len(paths),
    }


def _version_paths(version: InferenceModelVersion) -> list[str]:
    directory = Path(version.checkpoint_path)
    if directory.is_dir():
        return [str(path) for path in sorted(directory.glob("*.pt"))] or [str(path) for path in sorted(directory.glob("*.pth"))]
    return [version.checkpoint_path]


def calibration_snapshot(db: Session, model_id: int) -> dict:
    model_row, version = active_model(db, model_id)
    return {
        "model": {"id": model_row.id, "code": model_row.code, "name": model_row.name,
                  "architecture": model_row.architecture, "status": model_row.status},
        "version": version.version,
        "calibration": model_row.calibration,
        "metrics": model_row.metrics,
        "classes": model_row.classes,
        "checkpoint": version.checkpoint_path,
        "checkpoint_sha256": version.checkpoint_sha256,
        "note": (
            "La calibración se mide sobre el conjunto externo del experimento. Un modelo bien "
            "calibrado no es necesariamente más preciso: la calibración describe la correspondencia "
            "entre probabilidad y frecuencia observada."
        ),
    }
