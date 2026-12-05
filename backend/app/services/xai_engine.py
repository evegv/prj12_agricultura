"""Servicio de explicabilidad de la Fase 4.

Orquesta la generación de explicaciones, su persistencia, la comparación entre modelos,
el análisis global por categoría y el dashboard. Toda la evidencia visual se guarda en
``backend/static/fase4/``; en la base solo quedan rutas y metadatos.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from fastapi import HTTPException, UploadFile
from PIL import Image as PILImage
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import User
from app.models_eval import EvalPrediction
from app.models_images import Image, ImageDataset
from app.models_ml import MLCheckpoint, MLExperiment, MLModel, MLPrediction
from app.models_xai import (
    METHOD_FAMILIES,
    METHODS,
    XaiAttentionHead,
    XaiAttentionLayer,
    XaiAttentionMap,
    XaiAttributionMask,
    XaiComparison,
    XaiConfig,
    XaiExplanation,
    XaiGradcamMap,
    XaiHistory,
    XaiPredictionMask,
    XaiQualityMetric,
    XaiReferenceMask,
)
from app.services import xai_reports
from xai import attention as attention_module
from xai import gradcam_plus_plus, interpreter, masks, quality, visuals

METHOD_LABELS = {
    "grad_cam_plus_plus": "Grad-CAM++",
    "grad_cam": "Grad-CAM",
    "attention_rollout": "Attention Rollout (ViT)",
    "attention_layer": "Atención por capa (ViT)",
    "attention_head": "Atención por cabeza (ViT)",
}


def _static_root() -> Path:
    return Path(settings.static_dir)


def _output_dir(experiment_id: int, image_uid: str) -> Path:
    return _static_root() / "fase4" / "explicaciones" / str(experiment_id) / image_uid


def _public(path: Path) -> str:
    try:
        return "/static/" + str(path.resolve().relative_to(_static_root().resolve())).replace("\\", "/")
    except ValueError:
        return str(path)


def _resolve_public(url: str) -> Path:
    """Convierte una URL /static/... en su ruta real en disco."""
    relative = url.removeprefix("/static/").lstrip("/")
    return _static_root() / relative


# ---------------------------------------------------------------------------
# Catálogos
# ---------------------------------------------------------------------------
def list_models(db: Session) -> list[dict]:
    experiments = db.execute(
        select(MLExperiment).where(MLExperiment.status == "completado").order_by(MLExperiment.id.desc())
    ).scalars().all()
    models = {row.id: row for row in db.execute(select(MLModel)).scalars()}
    datasets = {row.id: row for row in db.execute(select(ImageDataset)).scalars()}
    items = []
    for experiment in experiments:
        checkpoints = db.execute(
            select(MLCheckpoint).where(MLCheckpoint.experiment_id == experiment.id)
        ).scalars().all()
        if not checkpoints:
            continue
        kind = attention_module.attention_kind(experiment.model_code)
        explanations = db.execute(
            select(func.count(XaiExplanation.id)).where(XaiExplanation.experiment_id == experiment.id)
        ).scalar_one()
        model = models.get(experiment.model_id) if experiment.model_id else None
        dataset = datasets.get(experiment.dataset_id)
        items.append(
            {
                "experiment_id": experiment.id,
                "code": experiment.code,
                "name": experiment.name,
                "model_code": experiment.model_code,
                "model_name": model.name if model else experiment.model_code,
                "dataset_id": experiment.dataset_id,
                "dataset_code": dataset.code if dataset else "",
                "checkpoints": len(checkpoints),
                "attention_kind": kind,
                "attention_label": {
                    "vit": "Vision Transformer · attention rollout",
                    "se": "Atención por canal (Squeeze-and-Excitation)",
                    None: "Sin mecanismos de atención identificables",
                }[kind],
                "methods": (
                    ["grad_cam_plus_plus"]
                    + (["attention_rollout", "attention_layer", "attention_head"] if kind == "vit" else [])
                    + (["se_channel"] if kind == "se" else [])
                ),
                "explanations": int(explanations),
                "image_size": (experiment.config or {}).get("image_size"),
            }
        )
    return items


def list_layers(db: Session, experiment_id: int) -> dict:
    experiment = db.get(MLExperiment, experiment_id)
    if experiment is None:
        raise HTTPException(status_code=404, detail="Experimento no encontrado")
    checkpoint = db.execute(
        select(MLCheckpoint).where(MLCheckpoint.experiment_id == experiment_id).order_by(MLCheckpoint.outer_fold)
    ).scalars().first()
    if checkpoint is None:
        raise HTTPException(status_code=400, detail="El experimento no tiene checkpoints")
    from training import explainability

    model, meta = explainability.load_fold_model(checkpoint.path)
    image_size = int(meta.get("image_size", 224))
    module, chosen = gradcam_plus_plus.pick_layer(model, experiment.model_code, image_size)
    return {
        "experiment_id": experiment_id,
        "model_code": experiment.model_code,
        "image_size": image_size,
        "automatic": chosen,
        "options": gradcam_plus_plus.available_layers(model, experiment.model_code),
    }


def list_images(
    db: Session,
    experiment_id: int,
    real_class: str | None = None,
    correct: bool | None = None,
    limit: int = 40,
) -> dict:
    stmt = select(MLPrediction).where(MLPrediction.experiment_id == experiment_id)
    if real_class:
        stmt = stmt.where(MLPrediction.y_true == real_class)
    if correct is not None:
        stmt = stmt.where(MLPrediction.correct == bool(correct))
    rows = db.execute(stmt.order_by(MLPrediction.outer_fold, MLPrediction.image_uid).limit(limit)).scalars().all()
    images = {}
    ids = [row.image_id for row in rows if row.image_id]
    if ids:
        images = {row.id: row for row in db.execute(select(Image).where(Image.id.in_(ids))).scalars()}
    explained = {
        row[0]
        for row in db.execute(
            select(XaiExplanation.image_uid).where(XaiExplanation.experiment_id == experiment_id)
        ).all()
    }
    return {
        "items": [
            {
                "image_uid": row.image_uid,
                "image_id": row.image_id,
                "fold": row.outer_fold,
                "real": row.y_true,
                "predicted": row.y_pred,
                "correct": row.correct,
                "confidence": row.confidence,
                "thumbnail_path": images[row.image_id].thumbnail_path if row.image_id in images else "",
                "stored_path": images[row.image_id].stored_path if row.image_id in images else "",
                "explained": row.image_uid in explained,
            }
            for row in rows
        ],
        "total": len(rows),
    }


def catalog(db: Session) -> dict:
    return {
        "methods": [{"value": key, "label": METHOD_LABELS[key], "family": METHOD_FAMILIES[key]} for key in METHODS],
        "models": list_models(db),
        "notes": [
            "Grad-CAM++ requiere gradientes y funciona con cualquier arquitectura convolucional.",
            "Los mapas de atención solo se generan si la arquitectura los expone realmente: ViT (rollout) "
            "o bloques Squeeze-and-Excitation (atención por canal, no espacial).",
            "No se fabrican mapas de atención para arquitecturas que no los tienen.",
        ],
    }


# ---------------------------------------------------------------------------
# Creación de explicaciones
# ---------------------------------------------------------------------------
def _next_code(db: Session, prefix: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    base = f"{prefix}-{stamp}"
    candidate = base
    index = 1
    while db.execute(select(XaiExplanation.id).where(XaiExplanation.code == candidate)).scalar_one_or_none():
        index += 1
        candidate = f"{base}-{index}"
    return candidate


def create_config(db: Session, payload: dict, user: User) -> XaiConfig:
    experiment = db.get(MLExperiment, int(payload["experiment_id"]))
    if experiment is None:
        raise HTTPException(status_code=404, detail="Experimento no encontrado")
    method = payload.get("method", "grad_cam_plus_plus")
    if method not in METHODS:
        raise HTTPException(status_code=400, detail="Método no soportado")
    code = f"XAICFG-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f')[:19]}"
    config = XaiConfig(
        code=code,
        name=payload.get("name") or f"{METHOD_LABELS[method]} · {experiment.code}",
        experiment_id=experiment.id,
        model_code=experiment.model_code,
        method=method,
        layer=payload.get("layer") or "auto",
        target_layer_kind=payload.get("target_layer_kind") or "auto",
        params={
            "mask": {
                "method": payload.get("mask_method", "percentile"),
                "value": payload.get("mask_value", 80.0),
            },
            "quality": bool(payload.get("with_quality", True)),
            "attention": bool(payload.get("with_attention", True)),
            "seed": int(payload.get("seed", 42)),
        },
        library_versions={"torch": __import__("torch").__version__, "numpy": np.__version__},
        notes=payload.get("notes", ""),
        created_by=user.id,
    )
    db.add(config)
    db.commit()
    db.refresh(config)
    return config


def create_explanation(db: Session, payload: dict, user: User) -> dict:
    experiment = db.get(MLExperiment, int(payload["experiment_id"]))
    if experiment is None:
        raise HTTPException(status_code=404, detail="Experimento no encontrado")
    image_uid = payload.get("image_uid")
    prediction = None
    if image_uid:
        prediction = db.execute(
            select(MLPrediction).where(
                MLPrediction.experiment_id == experiment.id, MLPrediction.image_uid == image_uid
            )
        ).scalars().first()
        if prediction is None:
            raise HTTPException(status_code=404, detail="La imagen no tiene predicción en ese experimento")
    else:
        prediction = db.execute(
            select(MLPrediction)
            .where(MLPrediction.experiment_id == experiment.id)
            .order_by(MLPrediction.confidence)
            .limit(1)
        ).scalars().first()
        if prediction is None:
            raise HTTPException(status_code=400, detail="El experimento no tiene predicciones")
        image_uid = prediction.image_uid

    image = db.get(Image, prediction.image_id) if prediction.image_id else None
    if image is None or not image.stored_path:
        raise HTTPException(status_code=404, detail="No se encontró la imagen original")
    image_path = Path(settings.uploads_dir) / image.stored_path.removeprefix("/uploads/")
    if not image_path.is_file():
        raise HTTPException(status_code=404, detail="El archivo de la imagen no existe")

    checkpoint = db.execute(
        select(MLCheckpoint).where(
            MLCheckpoint.experiment_id == experiment.id, MLCheckpoint.outer_fold == prediction.outer_fold
        )
    ).scalars().first()
    if checkpoint is None:
        checkpoint = db.execute(
            select(MLCheckpoint)
            .where(MLCheckpoint.experiment_id == experiment.id)
            .order_by(MLCheckpoint.outer_fold)
        ).scalars().first()
    if checkpoint is None:
        raise HTTPException(status_code=400, detail="El experimento no tiene checkpoints")

    method = payload.get("method", "grad_cam_plus_plus")
    if method not in METHODS:
        raise HTTPException(status_code=400, detail="Método no soportado")
    if method != "grad_cam_plus_plus" and attention_module.attention_kind(experiment.model_code) is None:
        raise HTTPException(
            status_code=400,
            detail=(
                "La arquitectura no expone mecanismos de atención: no se generan mapas de atención "
                "para no fabricar evidencia."
            ),
        )

    reference_path = None
    if payload.get("reference_mask_id"):
        reference = db.get(XaiReferenceMask, int(payload["reference_mask_id"]))
        if reference:
            reference_path = reference.path

    stamp = datetime.now(timezone.utc).strftime("%H%M%S")
    stem = f"{image_uid}_f{prediction.outer_fold}_{stamp}"
    result = interpreter.explain(
        experiment,
        checkpoint.path,
        image_path,
        image,
        prediction.y_true,
        _static_root(),
        _output_dir(experiment.id, image_uid),
        stem,
        layer=payload.get("layer") or "auto",
        target_class=payload.get("target_class"),
        mask_method=payload.get("mask_method", "percentile"),
        mask_value=float(payload.get("mask_value", 80.0)),
        reference_mask_path=reference_path,
        with_quality=bool(payload.get("with_quality", True)),
        with_attention=bool(payload.get("with_attention", True)),
        seed=int(payload.get("seed", 42)),
    )

    code = _next_code(db, "XAI")
    explanation = XaiExplanation(
        code=code,
        config_id=payload.get("config_id"),
        eval_run_id=payload.get("eval_run_id"),
        experiment_id=experiment.id,
        model_code=experiment.model_code,
        dataset_id=experiment.dataset_id,
        image_id=image.id,
        image_uid=image_uid,
        outer_fold=prediction.outer_fold,
        method=method,
        method_family=METHOD_FAMILIES[method],
        target_class=payload.get("target_class") or result.predicted_class,
        predicted_class=result.predicted_class,
        real_class=result.real_class,
        confidence=round(result.confidence, 4),
        proba=result.proba,
        correct=bool(result.predicted_class == result.real_class),
        layer=result.layer,
        checkpoint_path=checkpoint.path,
        checkpoint_sha256=checkpoint.sha256 or "",
        original_path=result.paths.get("original", ""),
        overlay_path=result.paths.get("overlay", ""),
        interpretation=result.interpretation,
        warnings=result.warnings,
        reproducible=result.reproducible,
        status="completado",
        created_by=user.id,
    )
    db.add(explanation)
    db.flush()

    array_path = _static_root() / "fase4" / "explicaciones" / str(experiment.id) / image_uid / f"{stem}_heatmap.npy"
    array_path.parent.mkdir(parents=True, exist_ok=True)
    np.save(array_path, result.heatmap.astype(np.float32))
    db.add(
        XaiGradcamMap(
            explanation_id=explanation.id,
            algorithm="grad_cam_plus_plus",
            layer=result.layer,
            target_class=explanation.target_class,
            heatmap_path=result.paths.get("heatmap", ""),
            overlay_path=result.paths.get("overlay", ""),
            highlighted_path=result.paths.get("mask_overlay", ""),
            width=int(result.heatmap.shape[1]),
            height=int(result.heatmap.shape[0]),
            min_value=round(float(result.heatmap.min()), 4),
            max_value=round(float(result.heatmap.max()), 4),
            mean_value=round(float(result.heatmap.mean()), 4),
            entropy=round(attention_module._entropy(result.heatmap), 4),
            params={"array_path": str(array_path), "regions": result.regions},
        )
    )
    db.add(
        XaiAttributionMask(
            explanation_id=explanation.id,
            threshold_method=result.mask.params["method"],
            threshold=result.mask.threshold,
            smoothing_sigma=float(result.mask.params["sigma"]),
            min_area=int(result.mask.params["min_area"]),
            morphology=result.mask.params["morphology"],
            path=result.paths.get("mask", ""),
            overlay_path=result.paths.get("mask_overlay", ""),
            area_ratio=result.mask.area_ratio,
            components=result.mask.components,
            params={**result.mask.params, "bbox": result.mask.bbox},
        )
    )
    db.add(
        XaiPredictionMask(
            explanation_id=explanation.id,
            model_code=experiment.model_code,
            path="",
            available=False,
            note=(
                "No existe un modelo de segmentación entrenado en fases anteriores: la única máscara "
                "disponible es la de atribución. No se simula una máscara de predicción."
            ),
        )
    )

    if result.attention is not None:
        if result.attention.kind == "se_channel":
            db.add(
                XaiAttentionMap(
                    explanation_id=explanation.id,
                    kind="se_channel",
                    layer_index=None,
                    head_index=None,
                    path=result.paths.get("attention", ""),
                    overlay_path="",
                    stats={
                        **result.attention.stats,
                        "layers": len(result.attention.layers),
                        "channels": int(result.attention.grid.size),
                        "note": result.attention.note,
                        "detail": [
                            {
                                "layer": layer["layer"],
                                "active_channels": layer["active_channels"],
                                "total_channels": layer["total_channels"],
                                "stats": layer["stats"],
                            }
                            for layer in result.attention.layers
                        ],
                    },
                )
            )
        else:
            db.add(
                XaiAttentionMap(
                    explanation_id=explanation.id,
                    kind="vit_rollout",
                    path=result.paths.get("attention", ""),
                    overlay_path=result.paths.get("overlay", ""),
                    width=int(result.attention.grid.shape[1]),
                    height=int(result.attention.grid.shape[0]),
                    stats={**result.attention.stats, "note": result.attention.note},
                )
            )
            for layer in result.attention.layers:
                db.add(
                    XaiAttentionLayer(
                        explanation_id=explanation.id,
                        layer_index=layer["layer_index"],
                        mean_attention=layer["stats"].get("mean", 0.0),
                        max_attention=layer["stats"].get("max", 0.0),
                        entropy=layer["stats"].get("entropy", 0.0),
                        stats=layer["stats"],
                    )
                )
            for head in result.attention.heads[: 4 * 4]:
                db.add(
                    XaiAttentionHead(
                        explanation_id=explanation.id,
                        layer_index=head["layer_index"],
                        head_index=head["head_index"],
                        mean_attention=head["stats"].get("mean", 0.0),
                        max_attention=head["stats"].get("max", 0.0),
                        entropy=head["stats"].get("entropy", 0.0),
                        stats=head["stats"],
                    )
                )

    if result.quality:
        db.add(
            XaiQualityMetric(
                explanation_id=explanation.id,
                faithfulness=result.quality.get("faithfulness"),
                deletion_auc=result.quality.get("deletion_auc"),
                insertion_auc=result.quality.get("insertion_auc"),
                deletion_curve=result.quality.get("deletion_curve", []),
                insertion_curve=result.quality.get("insertion_curve", []),
                stability=result.quality.get("stability"),
                stability_std=result.quality.get("stability_std"),
                sparsity=result.quality.get("sparsity"),
                localization_iou=result.localization.get("iou"),
                localization_dice=result.localization.get("dice"),
                localization_status=result.localization.get("status", "sin_referencia"),
                notes=" ".join(
                    filter(
                        None,
                        [
                            result.quality.get("note", ""),
                            result.quality.get("sparsity_note", ""),
                            result.localization.get("note", ""),
                        ],
                    )
                ),
            )
        )

    db.add(
        XaiHistory(
            explanation_id=explanation.id,
            action="creación",
            detail=f"{METHOD_LABELS[method]} sobre {image_uid}",
            params={
                "layer": result.layer,
                "mask": result.mask.params,
                "seed": payload.get("seed", 42),
                "checkpoint": checkpoint.path,
            },
            user_id=user.id,
        )
    )
    db.commit()
    return detail(db, explanation.id)


# ---------------------------------------------------------------------------
# Consulta
# ---------------------------------------------------------------------------
def _explanation_payload(db: Session, explanation: XaiExplanation) -> dict:
    gradcam = db.execute(
        select(XaiGradcamMap).where(XaiGradcamMap.explanation_id == explanation.id)
    ).scalars().first()
    attribution = db.execute(
        select(XaiAttributionMask).where(XaiAttributionMask.explanation_id == explanation.id)
    ).scalars().first()
    prediction = db.execute(
        select(XaiPredictionMask).where(XaiPredictionMask.explanation_id == explanation.id)
    ).scalars().first()
    attention = db.execute(
        select(XaiAttentionMap).where(XaiAttentionMap.explanation_id == explanation.id)
    ).scalars().first()
    quality_row = db.execute(
        select(XaiQualityMetric).where(XaiQualityMetric.explanation_id == explanation.id)
    ).scalars().first()
    references = db.execute(
        select(XaiReferenceMask).where(XaiReferenceMask.image_uid == explanation.image_uid)
    ).scalars().all()
    return {
        "id": explanation.id,
        "code": explanation.code,
        "experiment_id": explanation.experiment_id,
        "model_code": explanation.model_code,
        "image_uid": explanation.image_uid,
        "image_id": explanation.image_id,
        "fold": explanation.outer_fold,
        "method": explanation.method,
        "method_label": METHOD_LABELS.get(explanation.method, explanation.method),
        "method_family": explanation.method_family,
        "target_class": explanation.target_class,
        "predicted_class": explanation.predicted_class,
        "real_class": explanation.real_class,
        "confidence": explanation.confidence,
        "proba": explanation.proba,
        "correct": explanation.correct,
        "layer": explanation.layer,
        "original_path": explanation.original_path,
        "overlay_path": explanation.overlay_path,
        "interpretation": explanation.interpretation,
        "warnings": explanation.warnings or [],
        "reproducible": explanation.reproducible or {},
        "created_at": explanation.created_at.isoformat() if explanation.created_at else None,
        "regions": (gradcam.params or {}).get("regions", []) if gradcam else [],
        "gradcam": {
            "algorithm": gradcam.algorithm,
            "layer": gradcam.layer,
            "heatmap_path": gradcam.heatmap_path,
            "overlay_path": gradcam.overlay_path,
            "highlighted_path": gradcam.highlighted_path,
            "width": gradcam.width,
            "height": gradcam.height,
            "min": gradcam.min_value,
            "max": gradcam.max_value,
            "mean": gradcam.mean_value,
            "entropy": gradcam.entropy,
        } if gradcam else None,
        "mask": {
            "threshold_method": attribution.threshold_method,
            "threshold": attribution.threshold,
            "smoothing_sigma": attribution.smoothing_sigma,
            "min_area": attribution.min_area,
            "morphology": attribution.morphology,
            "path": attribution.path,
            "overlay_path": attribution.overlay_path,
            "area_ratio": attribution.area_ratio,
            "components": attribution.components,
            "params": attribution.params,
        } if attribution else None,
        "prediction_mask": {
            "available": prediction.available,
            "note": prediction.note,
        } if prediction else None,
        "attention": {
            "kind": attention.kind,
            "path": attention.path,
            "overlay_path": attention.overlay_path,
            "stats": attention.stats,
        } if attention else None,
        "quality": {
            "faithfulness": quality_row.faithfulness,
            "deletion_auc": quality_row.deletion_auc,
            "insertion_auc": quality_row.insertion_auc,
            "deletion_curve": quality_row.deletion_curve,
            "insertion_curve": quality_row.insertion_curve,
            "stability": quality_row.stability,
            "stability_std": quality_row.stability_std,
            "sparsity": quality_row.sparsity,
            "localization_iou": quality_row.localization_iou,
            "localization_dice": quality_row.localization_dice,
            "localization_status": quality_row.localization_status,
            "precision": quality_row.localization_precision,
            "recall": quality_row.localization_recall,
            "notes": quality_row.notes,
        } if quality_row else None,
        "reference_masks": [
            {"id": row.id, "name": row.name, "path": row.path, "source": row.source,
             "synthetic": row.is_synthetic, "width": row.width, "height": row.height}
            for row in references
        ],
    }


def detail(db: Session, explanation_id: int) -> dict:
    explanation = db.get(XaiExplanation, explanation_id)
    if explanation is None:
        raise HTTPException(status_code=404, detail="Explicación no encontrada")
    payload = _explanation_payload(db, explanation)
    payload["history"] = [
        {
            "action": row.action,
            "detail": row.detail,
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "user_id": row.user_id,
        }
        for row in db.execute(
            select(XaiHistory).where(XaiHistory.explanation_id == explanation_id).order_by(XaiHistory.id)
        ).scalars()
    ]
    return payload


def list_explanations(db: Session, filters: dict, page: int, page_size: int) -> dict:
    stmt = select(XaiExplanation).order_by(XaiExplanation.id.desc())
    if filters.get("experiment_id"):
        stmt = stmt.where(XaiExplanation.experiment_id == int(filters["experiment_id"]))
    if filters.get("image_uid"):
        stmt = stmt.where(XaiExplanation.image_uid == filters["image_uid"])
    if filters.get("method"):
        stmt = stmt.where(XaiExplanation.method == filters["method"])
    if filters.get("real_class"):
        stmt = stmt.where(XaiExplanation.real_class == filters["real_class"])
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).scalars().all()
    items = []
    for row in rows:
        quality_row = db.execute(
            select(XaiQualityMetric).where(XaiQualityMetric.explanation_id == row.id)
        ).scalars().first()
        items.append(
            {
                "id": row.id,
                "code": row.code,
                "experiment_id": row.experiment_id,
                "model_code": row.model_code,
                "image_uid": row.image_uid,
                "method": row.method,
                "method_label": METHOD_LABELS.get(row.method, row.method),
                "real_class": row.real_class,
                "predicted_class": row.predicted_class,
                "confidence": row.confidence,
                "correct": row.correct,
                "layer": row.layer,
                "overlay_path": row.overlay_path,
                "created_at": row.created_at.isoformat() if row.created_at else None,
                "faithfulness": quality_row.faithfulness if quality_row else None,
                "stability": quality_row.stability if quality_row else None,
                "localization_status": quality_row.localization_status if quality_row else None,
            }
        )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def delete_explanation(db: Session, explanation_id: int) -> dict:
    explanation = db.get(XaiExplanation, explanation_id)
    if explanation is None:
        raise HTTPException(status_code=404, detail="Explicación no encontrada")
    db.delete(explanation)
    db.commit()
    return {"deleted": explanation_id}


# ---------------------------------------------------------------------------
# Comparación entre modelos
# ---------------------------------------------------------------------------
def compare(db: Session, payload: dict, user: User) -> dict:
    image_uid = payload["image_uid"]
    experiment_ids = [int(value) for value in payload["experiment_ids"]]
    if len(experiment_ids) < 2:
        raise HTTPException(status_code=400, detail="Seleccione al menos dos modelos")
    if len(experiment_ids) > 4:
        raise HTTPException(status_code=400, detail="Máximo cuatro modelos por comparación")
    dataset = payload.get("dataset_id")
    existing = {
        row.experiment_id: row
        for row in db.execute(
            select(XaiExplanation).where(
                XaiExplanation.image_uid == image_uid,
                XaiExplanation.experiment_id.in_(experiment_ids),
                XaiExplanation.method == payload.get("method", "grad_cam_plus_plus"),
            )
        ).scalars()
    }
    explanations = []
    for experiment_id in experiment_ids:
        if experiment_id in existing:
            explanations.append(existing[experiment_id])
            continue
        created = create_explanation(
            db,
            {
                "experiment_id": experiment_id,
                "image_uid": image_uid,
                "method": payload.get("method", "grad_cam_plus_plus"),
                "target_class": payload.get("target_class"),
                "mask_method": payload.get("mask_method", "percentile"),
                "mask_value": payload.get("mask_value", 80.0),
                "with_quality": True,
                "with_attention": payload.get("with_attention", True),
                "dataset_id": dataset,
            },
            user,
        )
        explanations.append(db.get(XaiExplanation, created["id"]))

    arrays = []
    for explanation in explanations:
        gradcam = db.execute(
            select(XaiGradcamMap).where(XaiGradcamMap.explanation_id == explanation.id)
        ).scalars().first()
        path = (gradcam.params or {}).get("array_path") if gradcam else None
        if path and Path(path).is_file():
            arrays.append(np.load(path))
        else:
            arrays.append(None)
    if any(array is None for array in arrays):
        raise HTTPException(status_code=400, detail="No se pudieron recuperar los mapas para comparar")

    size = int(payload.get("size", 32))
    resized = [masks.resize_map(array, (size, size)) for array in arrays]
    pairs = []
    for first in range(len(explanations)):
        for second in range(first + 1, len(explanations)):
            similarity = quality.similarity(resized[first], resized[second])
            mask_a = masks.threshold_map(resized[first], method="percentile", value=80, sigma=0).mask
            mask_b = masks.threshold_map(resized[second], method="percentile", value=80, sigma=0).mask
            overlap = masks.overlap_metrics(mask_a, mask_b)
            pairs.append(
                {
                    "experiment_a": explanations[first].experiment_id,
                    "experiment_b": explanations[second].experiment_id,
                    "explanation_a": explanations[first].id,
                    "explanation_b": explanations[second].id,
                    **similarity,
                    **overlap,
                }
            )

    panel_dir = _static_root() / "fase4" / "comparaciones"
    panel_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{image_uid}_{'_'.join(str(value) for value in experiment_ids)}"
    panel_images = []
    for explanation in explanations:
        if not explanation.overlay_path:
            continue
        path = _resolve_public(explanation.overlay_path)
        if path.is_file():
            panel_images.append((f"EXP {explanation.experiment_id}", PILImage.open(path).convert("RGB")))
    panel = visuals.comparison_panel(panel_images)
    panel_path = visuals.save(panel, panel_dir / f"{stem}.png")

    top = pairs[0] if pairs else {}
    interpretation = _comparison_interpretation(pairs, explanations)
    warnings = [
        "Dos modelos pueden coincidir en sus regiones por azar o por sesgos compartidos del dataset: "
        "la similitud no demuestra que la explicación sea correcta.",
    ]
    main = XaiComparison(
        image_uid=image_uid,
        target_class=explanations[0].target_class,
        explanation_a=explanations[0].id,
        explanation_b=explanations[1].id,
        experiment_a=explanations[0].experiment_id,
        experiment_b=explanations[1].experiment_id,
        pearson=top.get("pearson"),
        ssim=top.get("ssim"),
        iou=top.get("iou"),
        cosine=top.get("cosine"),
        common_ratio=top.get("common_ratio"),
        divergent_ratio=top.get("divergent_ratio"),
        comparison_path=_public(panel_path),
        interpretation=interpretation,
        warnings=warnings,
        created_by=user.id,
    )
    db.add(main)
    db.commit()
    return {
        "id": main.id,
        "image_uid": image_uid,
        "target_class": explanations[0].target_class,
        "panel_path": _public(panel_path),
        "pairs": pairs,
        "explanations": [_explanation_payload(db, explanation) for explanation in explanations],
        "interpretation": interpretation,
        "warnings": warnings,
        "criteria": {
            "pearson": "Correlación lineal entre mapas (1 = idénticos).",
            "ssim": "Similitud estructural (1 = idénticos).",
            "iou": "Solapamiento de las regiones activas tras umbralizar.",
            "cosine": "Similitud de orientación de los vectores de atribución.",
        },
    }


def _comparison_interpretation(pairs: list[dict], explanations: list[XaiExplanation]) -> str:
    if not pairs:
        return "No hay pares comparables."
    strongest = max(pairs, key=lambda item: item.get("pearson") or -1)
    weakest = min(pairs, key=lambda item: item.get("pearson") or 1)
    parts = [
        f"Se compararon {len(explanations)} explicaciones sobre la misma imagen y clase objetivo.",
        f"La mayor coincidencia se da entre los experimentos {strongest['experiment_a']} y "
        f"{strongest['experiment_b']} (Pearson = {strongest.get('pearson')}, IoU = {strongest.get('iou')}).",
        f"La menor corresponde a {weakest['experiment_a']} y {weakest['experiment_b']} "
        f"(Pearson = {weakest.get('pearson')}, IoU = {weakest.get('iou')}).",
    ]
    if (strongest.get("pearson") or 0) > 0.7:
        parts.append("La coincidencia alta sugiere que ambos modelos atienden a zonas parecidas de la imagen.")
    elif (strongest.get("pearson") or 0) < 0.3:
        parts.append(
            "La coincidencia baja indica que los modelos usan evidencia visual distinta, aunque acierten."
        )
    parts.append(
        "La similitud entre explicaciones no valida su corrección: solo describe cuánto coinciden."
    )
    return " ".join(parts)


def list_comparisons(db: Session, page: int, page_size: int) -> dict:
    rows = db.execute(
        select(XaiComparison).order_by(XaiComparison.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).scalars().all()
    total = db.execute(select(func.count(XaiComparison.id))).scalar_one()
    return {
        "items": [
            {
                "id": row.id,
                "image_uid": row.image_uid,
                "target_class": row.target_class,
                "experiment_a": row.experiment_a,
                "experiment_b": row.experiment_b,
                "pearson": row.pearson,
                "ssim": row.ssim,
                "iou": row.iou,
                "cosine": row.cosine,
                "panel_path": row.comparison_path,
                "interpretation": row.interpretation,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in rows
        ],
        "total": total,
    }


# ---------------------------------------------------------------------------
# Análisis global por categoría
# ---------------------------------------------------------------------------
def global_analysis(db: Session, experiment_id: int, size: int = 32) -> dict:
    experiment = db.get(MLExperiment, experiment_id)
    if experiment is None:
        raise HTTPException(status_code=404, detail="Experimento no encontrado")
    rows = db.execute(
        select(XaiExplanation).where(XaiExplanation.experiment_id == experiment_id)
    ).scalars().all()
    if not rows:
        raise HTTPException(
            status_code=400,
            detail="No hay explicaciones de este experimento: genere al menos una por clase para el análisis global.",
        )
    grouped: dict[str, list[np.ndarray]] = {}
    for explanation in rows:
        gradcam = db.execute(
            select(XaiGradcamMap).where(XaiGradcamMap.explanation_id == explanation.id)
        ).scalars().first()
        path = (gradcam.params or {}).get("array_path") if gradcam else None
        if not path or not Path(path).is_file():
            continue
        array = np.asarray(np.load(path), dtype=np.float32)
        grid = masks.resize_map(array, (size, size))
        grouped.setdefault(explanation.real_class, []).append(grid)

    categories = []
    directory = _static_root() / "fase4" / "globales" / str(experiment_id)
    directory.mkdir(parents=True, exist_ok=True)
    for category, grids in sorted(grouped.items()):
        stack = np.stack(grids)
        mean_map = stack.mean(axis=0)
        if mean_map.max() > mean_map.min():
            normalized = (mean_map - mean_map.min()) / (mean_map.max() - mean_map.min())
        else:
            normalized = np.zeros_like(mean_map)
        correlations = []
        for first in range(len(grids)):
            for second in range(first + 1, len(grids)):
                value = quality.similarity(grids[first], grids[second]).get("pearson")
                if value is not None:
                    correlations.append(value)
        path = visuals.save(
            visuals.to_heatmap_image(normalized, (320, 320)),
            directory / f"{category.replace(' ', '_')}_media.png",
        )
        categories.append(
            {
                "category": category,
                "explanations": len(grids),
                "mean_map_path": _public(path),
                "dispersion": round(float(stack.std(axis=0).mean()), 4),
                "consistency": round(float(np.mean(correlations)), 4) if correlations else None,
                "peak_region": _peak_region(normalized),
                "concentration": round(float(quality.sparsity(normalized)["gini"]), 4),
            }
        )

    global_correlation = []
    names = [item["category"] for item in categories]
    for first in range(len(names)):
        for second in range(first + 1, len(names)):
            a = np.stack(grouped[names[first]]).mean(axis=0)
            b = np.stack(grouped[names[second]]).mean(axis=0)
            global_correlation.append(
                {
                    "category_a": names[first],
                    "category_b": names[second],
                    "pearson": quality.similarity(a, b).get("pearson"),
                }
            )
    return {
        "experiment_id": experiment_id,
        "model_code": experiment.model_code,
        "categories": categories,
        "category_similarity": global_correlation,
        "interpretation": _global_interpretation(categories, global_correlation),
        "notes": [
            "Los mapas medios se calculan sobre las explicaciones existentes; con pocas imágenes por "
            "clase son inestables.",
            "Una consistencia alta indica que el modelo mira zonas parecidas dentro de la clase, no que "
            "esas zonas sean la causa de la etiqueta.",
        ],
    }


def _peak_region(grid: np.ndarray) -> str:
    height, width = grid.shape
    row = int(np.argmax(grid) // width)
    column = int(np.argmax(grid) % width)
    vertical = "superior" if row < height / 3 else ("central" if row < 2 * height / 3 else "inferior")
    horizontal = "izquierda" if column < width / 3 else ("centro" if column < 2 * width / 3 else "derecha")
    return f"{vertical} {horizontal}"


def _global_interpretation(categories: list[dict], similarity: list[dict]) -> str:
    if not categories:
        return "No hay categorías con explicaciones suficientes."
    evaluable = [item for item in categories if item.get("consistency") is not None]
    if not evaluable:
        counts = ", ".join(f"{item['category']}: {item['explanations']}" for item in categories)
        return (
            "Ninguna categoría tiene dos o más explicaciones, por lo que no se puede medir la "
            f"consistencia interna (explicaciones por categoría — {counts}). El mapa medio y la "
            "región del pico se muestran igualmente, pero con una sola imagen son descriptivos y "
            "no permiten afirmar que el modelo mire siempre las mismas zonas. Genere al menos dos "
            "explicaciones por categoría para obtener consistencia y dispersión."
        )
    strongest = max(evaluable, key=lambda item: item["consistency"] or 0)
    weakest = min(evaluable, key=lambda item: item["consistency"] if item["consistency"] is not None else 1)
    parts = [
        f"Se analizaron {len(categories)} categorías con explicaciones agrupadas.",
        f"La categoría «{strongest['category']}» es la más consistente (correlación media "
        f"{strongest['consistency']}), con el pico en la región {strongest['peak_region']}.",
        f"La categoría «{weakest['category']}» es la menos consistente "
        f"({weakest['consistency']}): el modelo usa zonas distintas según la imagen.",
    ]
    if similarity:
        top = max(similarity, key=lambda item: item["pearson"] or -1)
        parts.append(
            f"Las categorías «{top['category_a']}» y «{top['category_b']}» comparten patrones de "
            f"atención (Pearson = {top['pearson']}), lo que puede indicar que el modelo no las "
            "distingue por regiones distintas."
        )
    return " ".join(parts)


# ---------------------------------------------------------------------------
# Máscaras de referencia
# ---------------------------------------------------------------------------
def upload_reference_mask(
    db: Session, image_uid: str, upload: UploadFile, user: User, name: str = "", notes: str = "",
    is_synthetic: bool = False,
) -> dict:
    image = db.execute(select(Image).where(Image.uid == image_uid)).scalars().first()
    directory = _static_root() / "fase4" / "referencias"
    directory.mkdir(parents=True, exist_ok=True)
    suffix = Path(upload.filename or "mask.png").suffix.lower() or ".png"
    if suffix not in {".png", ".tif", ".tiff", ".jpg", ".jpeg"}:
        raise HTTPException(status_code=400, detail="Formato de máscara no soportado")
    target = directory / f"{image_uid}_{datetime.now(timezone.utc).strftime('%H%M%S')}{suffix}"
    content = upload.file.read()
    target.write_bytes(content)
    try:
        with PILImage.open(target) as mask_image:
            width, height = mask_image.size
    except Exception as exc:  # noqa: BLE001
        target.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"La máscara no es una imagen válida: {exc}") from exc
    row = XaiReferenceMask(
        image_id=image.id if image else None,
        image_uid=image_uid,
        name=name or upload.filename or f"Máscara {image_uid}",
        source="ejemplo_sintetico" if is_synthetic else "importada",
        path=str(target),
        file_format=suffix.lstrip(".").upper(),
        width=width,
        height=height,
        is_synthetic=is_synthetic,
        notes=notes,
        created_by=user.id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "image_uid": row.image_uid,
        "name": row.name,
        "path": _public(Path(row.path)),
        "width": row.width,
        "height": row.height,
        "source": row.source,
        "synthetic": row.is_synthetic,
    }


def list_reference_masks(db: Session) -> dict:
    rows = db.execute(select(XaiReferenceMask).order_by(XaiReferenceMask.id.desc())).scalars().all()
    return {
        "items": [
            {
                "id": row.id,
                "image_uid": row.image_uid,
                "name": row.name,
                "path": _public(Path(row.path)),
                "width": row.width,
                "height": row.height,
                "source": row.source,
                "synthetic": row.is_synthetic,
                "notes": row.notes,
            }
            for row in rows
        ],
        "total": len(rows),
    }


def evaluate_localization(db: Session, explanation_id: int, reference_id: int) -> dict:
    explanation = db.get(XaiExplanation, explanation_id)
    reference = db.get(XaiReferenceMask, reference_id)
    if explanation is None or reference is None:
        raise HTTPException(status_code=404, detail="Explicación o máscara no encontrada")
    attribution = db.execute(
        select(XaiAttributionMask).where(XaiAttributionMask.explanation_id == explanation_id)
    ).scalars().first()
    if attribution is None:
        raise HTTPException(status_code=400, detail="La explicación no tiene máscara de atribución")
    predicted_path = _resolve_public(attribution.path)
    predicted = masks.load_mask(predicted_path)
    reference_mask = masks.load_mask(reference.path, (predicted.shape[1], predicted.shape[0]))
    values = masks.mask_metrics(reference_mask, predicted)
    quality_row = db.execute(
        select(XaiQualityMetric).where(XaiQualityMetric.explanation_id == explanation_id)
    ).scalars().first()
    if quality_row is not None:
        quality_row.localization_iou = values["iou"]
        quality_row.localization_dice = values["dice"]
        quality_row.localization_precision = values["precision"]
        quality_row.localization_recall = values["recall"]
        quality_row.localization_status = "con_referencia"
        quality_row.notes = (
            f"Localización calculada contra la máscara {reference.name} "
            f"({reference.source}). {values['iou']} de IoU."
        )
        db.commit()
    return {
        "explanation_id": explanation_id,
        "reference": {
            "id": reference.id,
            "name": reference.name,
            "source": reference.source,
            "synthetic": reference.is_synthetic,
        },
        "metrics": values,
        "note": (
            "Mide el solapamiento con la anotación de referencia. Si la máscara es un ejemplo "
            "sintético, el valor no representa precisión sobre el dataset real."
        ),
    }


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
def dashboard(db: Session) -> dict:
    explanations = db.execute(select(XaiExplanation)).scalars().all()
    comparisons = db.execute(select(XaiComparison)).scalars().all()
    quality_rows = db.execute(select(XaiQualityMetric)).scalars().all()
    references = db.execute(select(func.count(XaiReferenceMask.id))).scalar_one()
    by_method: dict[str, int] = {}
    by_model: dict[str, int] = {}
    by_class: dict[str, int] = {}
    for row in explanations:
        by_method[row.method] = by_method.get(row.method, 0) + 1
        by_model[row.model_code] = by_model.get(row.model_code, 0) + 1
        by_class[row.real_class] = by_class.get(row.real_class, 0) + 1
    with_reference = sum(1 for row in quality_rows if row.localization_status == "con_referencia")
    kpis = {
        "explanations": len(explanations),
        "models": len(by_model),
        "categories": len(by_class),
        "comparisons": len(comparisons),
        "reference_masks": int(references),
        "with_reference": with_reference,
        "coverage": round(with_reference / len(quality_rows), 4) if quality_rows else 0.0,
        "mean_faithfulness": round(
            float(np.mean([row.faithfulness for row in quality_rows if row.faithfulness is not None])), 4
        ) if any(row.faithfulness is not None for row in quality_rows) else None,
        "mean_stability": round(
            float(np.mean([row.stability for row in quality_rows if row.stability is not None])), 4
        ) if any(row.stability is not None for row in quality_rows) else None,
        "mean_sparsity": round(
            float(np.mean([row.sparsity for row in quality_rows if row.sparsity is not None])), 4
        ) if any(row.sparsity is not None for row in quality_rows) else None,
        "mean_similarity": round(float(np.mean([row.pearson for row in comparisons if row.pearson is not None])), 4)
        if any(row.pearson is not None for row in comparisons) else None,
    }
    method_by_explanation = {row.id: row.method for row in explanations}
    table = []
    for method, count in sorted(by_method.items(), key=lambda item: item[1], reverse=True):
        values = [
            row.faithfulness for row in quality_rows
            if row.faithfulness is not None and method_by_explanation.get(row.explanation_id) == method
        ]
        table.append(
            {
                "method": method,
                "method_label": METHOD_LABELS.get(method, method),
                "explanations": count,
                "mean_faithfulness": round(float(np.mean(values)), 4) if values else None,
            }
        )
    return {
        "kpis": kpis,
        "by_method": table,
        "by_model": [{"model_code": key, "explanations": value} for key, value in by_model.items()],
        "by_class": [{"category": key, "explanations": value} for key, value in sorted(by_class.items())],
        "latest": [
            {
                "id": row.id,
                "code": row.code,
                "image_uid": row.image_uid,
                "model_code": row.model_code,
                "method": row.method,
                "overlay_path": row.overlay_path,
                "real_class": row.real_class,
                "predicted_class": row.predicted_class,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in sorted(explanations, key=lambda item: item.id, reverse=True)[:8]
        ],
        "interpretations": _dashboard_interpretations(kpis, table, references),
        "limitations": [
            "Una explicación visual describe el comportamiento del modelo, no una relación causal.",
            "Las regiones activadas no demuestran la existencia de un riesgo ambiental.",
            "Sin máscaras de referencia no se calculan IoU ni Dice; la ausencia se declara.",
            "Los mapas de atención por canal (SE) no son espaciales y no se presentan como tales.",
            "Con pocas imágenes por clase, el análisis global es inestable.",
        ],
    }


def _dashboard_interpretations(kpis: dict, table: list[dict], references: int) -> list[dict]:
    items = []
    if kpis["explanations"] == 0:
        return [
            {
                "id": "I0",
                "title": "Sin explicaciones todavía",
                "text": (
                    "Genere al menos una explicación por modelo y clase para que el dashboard muestre "
                    "indicadores y comparaciones."
                ),
            }
        ]
    items.append(
        {
            "id": "I1",
            "title": "Cobertura de explicaciones",
            "text": (
                f"Se registraron {kpis['explanations']} explicaciones sobre {kpis['models']} modelos y "
                f"{kpis['categories']} categorías. La cobertura de máscaras de referencia es "
                f"{kpis['coverage'] * 100:.1f} % ({kpis['with_reference']} de {kpis['explanations']}), "
                "por lo que la localización solo se informa donde existe anotación."
            ),
        }
    )
    if kpis["mean_faithfulness"] is not None:
        items.append(
            {
                "id": "I2",
                "title": "Fidelidad media",
                "text": (
                    f"La fidelidad media (inserción − borrado) es {kpis['mean_faithfulness']:+.4f}. "
                    + (
                        "En promedio, las regiones señaladas sostienen la predicción mejor de lo que "
                        "la eliminan; aun así, el valor es una media y no garantiza fidelidad en cada imagen."
                        if kpis['mean_faithfulness'] > 0 else
                        "El promedio no es positivo: los mapas no señalan de forma consistente regiones "
                        "decisivas para la clase. Debe interpretarse con cautela y no ocultarse."
                    )
                ),
            }
        )
    if kpis["mean_similarity"] is not None:
        value = kpis["mean_similarity"]
        if value >= 0.5:
            reading = (
                "La coincidencia es alta: los modelos atienden a zonas parecidas, aunque su "
                "rendimiento difiera. Conviene revisar si esa zona compartida es realmente "
                "informativa o un sesgo del dataset."
            )
        elif value >= 0.2:
            reading = "La coincidencia es moderada: comparten parte de la evidencia visual, no toda."
        elif value >= -0.2:
            reading = (
                "La coincidencia es baja: cada modelo usa evidencia visual distinta. Esto es "
                "esperable entre arquitecturas y configuraciones diferentes."
            )
        else:
            reading = (
                "La correlación media es negativa: las regiones señaladas por un modelo tienden a "
                "no coincidir con las del otro. No implica que alguna sea incorrecta, pero indica "
                "que no hay una única explicación estable entre modelos."
            )
        items.append(
            {
                "id": "I3",
                "title": "Coincidencia entre modelos",
                "text": f"La correlación media entre explicaciones comparadas es {value:.4f}. {reading}",
            }
        )
    if table:
        best = max(table, key=lambda item: item["mean_faithfulness"] or -1)
        items.append(
            {
                "id": "I4",
                "title": "Método con mejor fidelidad",
                "text": (
                    f"El método con mayor fidelidad media es {best['method_label']} "
                    f"({best['mean_faithfulness']}). La comparación entre métodos se refiere solo a "
                    "las explicaciones registradas."
                ),
            }
        )
    if references == 0:
        items.append(
            {
                "id": "I5",
                "title": "Sin máscaras de referencia",
                "text": (
                    "No hay máscaras de referencia importadas: IoU y Dice no se calculan. El sistema "
                    "lo declara en lugar de producir métricas de segmentación sin referencias válidas."
                ),
            }
        )
    return items


# ---------------------------------------------------------------------------
# Datos para reportes
# ---------------------------------------------------------------------------
def _quality_summary(explanations: list[dict], comparisons: list[dict], categories: list[dict]) -> list[tuple]:
    rows: list[tuple] = []
    faithfulness = [row["quality"]["faithfulness"] for row in explanations
                    if row.get("quality") and row["quality"].get("faithfulness") is not None]
    stability = [row["quality"]["stability"] for row in explanations
                 if row.get("quality") and row["quality"].get("stability") is not None]
    sparsity = [row["quality"]["sparsity"] for row in explanations
                if row.get("quality") and row["quality"].get("sparsity") is not None]
    with_reference = [row for row in explanations
                      if row.get("quality") and row["quality"].get("localization_status") == "con_referencia"]
    if faithfulness:
        mean = float(np.mean(faithfulness))
        rows.append((
            "Fidelidad media (inserción − borrado)",
            round(mean, 4),
            "Valores positivos indican que las regiones señaladas sostienen la predicción. "
            + ("El promedio es positivo." if mean > 0 else "El promedio es negativo: los mapas no señalan "
               "regiones decisivas y deben interpretarse con cautela."),
        ))
    if stability:
        rows.append((
            "Estabilidad media (Spearman)",
            round(float(np.mean(stability)), 4),
            "Correlación de rangos entre el mapa base y mapas con ruido leve.",
        ))
    if sparsity:
        rows.append((
            "Dispersión media (Gini)",
            round(float(np.mean(sparsity)), 4),
            "Valores altos indican atribución concentrada en pocas regiones.",
        ))
    if comparisons:
        values = [row["pearson"] for row in comparisons if row.get("pearson") is not None]
        if values:
            rows.append((
                "Coincidencia media entre modelos (Pearson)",
                round(float(np.mean(values)), 4),
                "Describe cuánto coinciden las explicaciones, no si son correctas.",
            ))
    if categories:
        values = [row["consistency"] for row in categories if row.get("consistency") is not None]
        if values:
            rows.append((
                "Consistencia media por categoría",
                round(float(np.mean(values)), 4),
                "Correlación media entre explicaciones de la misma categoría.",
            ))
    rows.append((
        "Cobertura de máscaras de referencia",
        round(len(with_reference) / len(explanations), 4) if explanations else 0.0,
        f"{len(with_reference)} de {len(explanations)} explicaciones tienen máscara de referencia. "
        "Sin referencia no se calculan IoU ni Dice.",
    ))
    return rows


def report_data(db: Session, scope: str, target_id: int | None) -> dict:
    explanations: list[dict] = []
    comparisons: list[dict] = []
    categories: list[dict] = []
    label = "Informe consolidado del módulo XAI"
    images: list[tuple[str, str]] = []

    if scope == "explanation":
        if target_id is None:
            raise HTTPException(status_code=400, detail="Indique el identificador de la explicación")
        payload = detail(db, target_id)
        explanations = [payload]
        label = f"Explicación {payload['code']} · {payload['model_code']} · {payload['image_uid']}"
        for path in (payload.get("overlay_path"), (payload.get("mask") or {}).get("overlay_path"),
                     (payload.get("attention") or {}).get("path")):
            if path:
                images.append((Path(path).name, str(_resolve_public(path))))
    elif scope == "model":
        if target_id is None:
            raise HTTPException(status_code=400, detail="Indique el identificador del experimento")
        rows = db.execute(
            select(XaiExplanation).where(XaiExplanation.experiment_id == target_id).order_by(XaiExplanation.id)
        ).scalars().all()
        explanations = [_explanation_payload(db, row) for row in rows]
        experiment = db.get(MLExperiment, target_id)
        label = f"Modelo {experiment.code if experiment else target_id} · {len(explanations)} explicaciones"
        comparisons = [
            {
                "image_uid": row.image_uid, "experiment_a": row.experiment_a, "experiment_b": row.experiment_b,
                "pearson": row.pearson, "ssim": row.ssim, "iou": row.iou, "cosine": row.cosine,
                "interpretation": row.interpretation,
            }
            for row in db.execute(
                select(XaiComparison).where(
                    (XaiComparison.experiment_a == target_id) | (XaiComparison.experiment_b == target_id)
                )
            ).scalars()
        ]
        if rows:
            try:
                categories = global_analysis(db, target_id)["categories"]
            except HTTPException:
                categories = []
        for row in explanations[:6]:
            if row.get("overlay_path"):
                images.append((f"{row['image_uid']} · {row['method_label']}",
                               str(_resolve_public(row["overlay_path"]))))
    elif scope == "category":
        if target_id is None:
            raise HTTPException(status_code=400, detail="Indique el identificador del experimento")
        analysis = global_analysis(db, target_id)
        categories = analysis["categories"]
        rows = db.execute(
            select(XaiExplanation).where(XaiExplanation.experiment_id == target_id).order_by(XaiExplanation.id)
        ).scalars().all()
        explanations = [_explanation_payload(db, row) for row in rows]
        label = f"Análisis por categoría · experimento {target_id}"
        for item in categories:
            if item.get("mean_map_path"):
                images.append((item["category"], str(_resolve_public(item["mean_map_path"]))))
    else:
        rows = db.execute(select(XaiExplanation).order_by(XaiExplanation.id)).scalars().all()
        explanations = [_explanation_payload(db, row) for row in rows]
        comparisons = [
            {
                "image_uid": row.image_uid, "experiment_a": row.experiment_a, "experiment_b": row.experiment_b,
                "pearson": row.pearson, "ssim": row.ssim, "iou": row.iou, "cosine": row.cosine,
                "interpretation": row.interpretation,
            }
            for row in db.execute(select(XaiComparison)).scalars()
        ]
        label = f"Informe consolidado · {len(explanations)} explicaciones"
        for row in explanations[:6]:
            if row.get("overlay_path"):
                images.append((f"{row['image_uid']} · {row['method_label']}",
                               str(_resolve_public(row["overlay_path"]))))

    interpretations = [row["interpretation"] for row in explanations[:3] if row.get("interpretation")]
    if categories:
        try:
            interpretations.append(global_analysis(db, target_id or explanations[0]["experiment_id"])["interpretation"])
        except HTTPException:
            pass
    conclusions = [
        ("Resultados descriptivos", interpretations[0] if interpretations else "Sin explicaciones registradas."),
        ("Evidencia de calidad", " ".join(
            f"{key}: {value}." for key, value, _note in _quality_summary(explanations, comparisons, categories)[:3]
        )),
        ("Alcance", "Las explicaciones describen el comportamiento del modelo sobre las imágenes analizadas; "
                    "no demuestran causalidad ni la existencia de un riesgo ambiental."),
    ]
    return {
        "scope": scope,
        "target_id": target_id,
        "scope_label": label,
        "explanations": explanations,
        "comparisons": comparisons,
        "categories": categories,
        "quality_summary": _quality_summary(explanations, comparisons, categories),
        "interpretations": interpretations,
        "conclusions": conclusions,
        "images": images,
        "limitations": dashboard(db)["limitations"],
        "sections": xai_reports.SECTIONS,
    }
