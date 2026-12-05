"""Servicio de inferencia de la Fase 6: persistencia, severidad, validación y dashboard."""
from __future__ import annotations

import hashlib
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
from fastapi import HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import User
from app.models_images import Image
from app.models_inf import (
    SEVERITY_LEVELS,
    Inference,
    InferenceActivationMap,
    InferenceExplanation,
    InferenceHistory,
    InferenceMask,
    InferenceModel,
    InferenceModelVersion,
    InferenceOod,
    InferencePrediction,
    InferenceProbability,
    InferenceRecommendation,
    InferenceRobustness,
    InferenceUncertainty,
    InferenceValidation,
    SeverityCriterion,
    SeverityLevel,
    SeverityScore,
)
from app.inference import drift as drift_module
from app.inference import engine, narrative, registry, severity as severity_module

STORE = Path(settings.static_dir) / "fase6"


# ---------------------------------------------------------------------------
# Semilla de la configuración de severidad
# ---------------------------------------------------------------------------
def seed_severity(db: Session, user: User | None = None) -> int:
    created = 0
    for item in SEVERITY_LEVELS:
        exists = db.execute(select(SeverityLevel).where(SeverityLevel.level == item[0])).scalars().first()
        if exists:
            continue
        config = next((row for row in severity_module.LEVELS if row["level"] == item[0]), {})
        db.add(
            SeverityLevel(
                level=item[0], label=item[1], description=item[2],
                min_score=float(config.get("min_score", 0.0)),
                max_score=float(config.get("max_score", 1.0)),
                action=config.get("action", ""), priority=config.get("priority", ""),
            )
        )
        created += 1
    for criterion in severity_module.DEFAULT_CRITERIA:
        exists = db.execute(
            select(SeverityCriterion).where(SeverityCriterion.code == criterion["code"])
        ).scalars().first()
        if exists:
            continue
        db.add(SeverityCriterion(**criterion))
        created += 1
    if created:
        db.commit()
    return created


def severity_config(db: Session) -> dict:
    levels = db.execute(select(SeverityLevel).order_by(SeverityLevel.level)).scalars().all()
    criteria = db.execute(select(SeverityCriterion).order_by(SeverityCriterion.id)).scalars().all()
    total_weight = sum(row.weight for row in criteria if row.is_active)
    return {
        "levels": [
            {"level": row.level, "label": row.label, "description": row.description,
             "min_score": row.min_score, "max_score": row.max_score,
             "action": row.action, "priority": row.priority}
            for row in levels
        ],
        "criteria": [
            {"code": row.code, "name": row.name, "description": row.description, "source": row.source,
             "variable": row.variable, "unit": row.unit, "rule": row.rule, "weight": row.weight,
             "thresholds": row.thresholds, "justification": row.justification,
             "evidence_quality": row.evidence_quality, "is_active": row.is_active}
            for row in criteria
        ],
        "total_weight": round(total_weight, 4),
        "weights_normalized": abs(total_weight - 1.0) < 1e-6,
        "disclaimer": (
            "Los pesos y umbrales son parámetros iniciales configurables, no una clasificación "
            "oficial ni una equivalencia automática con categorías normativas."
        ),
    }


def _db_criteria(db: Session) -> list[SeverityCriterion]:
    return list(db.execute(select(SeverityCriterion).order_by(SeverityCriterion.id)).scalars())


def _db_levels(db: Session) -> list[dict]:
    rows = db.execute(select(SeverityLevel).order_by(SeverityLevel.level)).scalars().all()
    return [
        {"level": row.level, "label": row.label, "min_score": row.min_score, "max_score": row.max_score,
         "action": row.action, "priority": row.priority, "description": row.description}
        for row in rows
    ] or severity_module.LEVELS


# ---------------------------------------------------------------------------
# Ejecución de una inferencia
# ---------------------------------------------------------------------------
def _next_code(db: Session) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    base = f"INF-{stamp}"
    candidate = base
    index = 1
    while db.execute(select(Inference.id).where(Inference.code == candidate)).scalar_one_or_none():
        index += 1
        candidate = f"{base}-{index}"
    return candidate


def _public(path: Path) -> str:
    try:
        return "/static/" + str(Path(path).resolve().relative_to(Path(settings.static_dir).resolve())).replace("\\", "/")
    except ValueError:
        return str(path)


def _case_completeness(case: dict) -> float:
    fields = ["latitude", "longitude", "capture_date", "sensor", "crs", "area_ha"]
    present = sum(1 for field in fields if case.get(field) not in (None, ""))
    return round(present / len(fields), 4)


def _severity_input(case: dict, result: dict) -> dict:
    return {
        "predicted_class": result["predicted"],
        "probability": result["probability"],
        "calibrated_probability": result["calibrated_probability"],
        "normalized_entropy": result["uncertainty"].get("normalized_entropy"),
        "is_ood": result["ood"]["is_ood"],
        "high_uncertainty": result["uncertainty"].get("high_uncertainty"),
        "area_ha": case.get("area_ha"),
        "near_sensitive": case.get("near_sensitive"),
        "sensitive_distance_km": case.get("sensitive_distance_km"),
        "metadata_completeness": case.get("metadata_completeness"),
    }


def execute(db: Session, payload: dict, user: User) -> dict:
    """Ejecuta la inferencia, calcula severidad, explicación y recomendación."""
    seed_severity(db, user)
    model_row, version = registry.active_model(db, payload.get("model_id"))
    code = _next_code(db)
    output_dir = STORE / "inferencias" / code
    output_dir.mkdir(parents=True, exist_ok=True)
    image_path, image_row, stored_path = _resolve_image(db, payload, output_dir)
    if image_path is None:
        raise HTTPException(status_code=400, detail="Debe indicar una imagen del dataset o subir un archivo")

    case = {
        "latitude": payload.get("latitude"), "longitude": payload.get("longitude"),
        "altitude": payload.get("altitude"), "capture_date": payload.get("capture_date"),
        "sensor": payload.get("sensor"), "area_ha": payload.get("area_ha"),
        "near_sensitive": payload.get("near_sensitive"),
        "sensitive_distance_km": payload.get("sensitive_distance_km"),
        "plot_id": payload.get("plot_id"), "metadata_completeness": None,
        "stem": code,
    }
    case["metadata_completeness"] = _case_completeness(case)

    result = engine.run(db, model_row, version, image_path, case, output_dir, Path(settings.static_dir))
    criteria = _db_criteria(db)
    levels = _db_levels(db)
    severity = severity_module.evaluate(_severity_input(case, result), criteria, levels)
    recommendation = severity_module.recommendation(
        severity.get("level"), severity.get("status"),
        result["uncertainty"].get("high_uncertainty", False), result["ood"]["is_ood"],
    )
    texts = narrative.full(case, {"predicted_class": result["predicted"],
                                  "probability": result["probability"],
                                  "calibrated_probability": result["calibrated_probability"]},
                           result["uncertainty"], result["ood"], result["regions"],
                           result["attention"]["kind"] or None, severity, recommendation)

    inference = Inference(
        code=code,
        model_id=model_row.id,
        version_id=version.id,
        image_id=image_row.id if image_row else None,
        image_uid=image_row.uid if image_row else "",
        source=payload.get("source") or "dataset",
        original_path=_public(Path(result["paths"]["original"])),
        file_sha256=result["metadata"]["sha256"],
        plot_id=payload.get("plot_id"),
        latitude=payload.get("latitude"),
        longitude=payload.get("longitude"),
        altitude=payload.get("altitude"),
        capture_date=payload.get("capture_date"),
        sensor=payload.get("sensor") or "",
        spatial_resolution=payload.get("spatial_resolution") or "",
        crs=payload.get("crs") or "",
        area_ha=payload.get("area_ha"),
        near_sensitive=payload.get("near_sensitive"),
        sensitive_distance_km=payload.get("sensitive_distance_km"),
        extra_metadata=payload.get("extra_metadata") or {},
        preprocess={**result["preprocess"], "metadata": result["metadata"]},
        elapsed_ms=result["elapsed_ms"],
        status="completado",
        created_by=user.id,
        supersedes_id=payload.get("supersedes_id"),
    )
    db.add(inference)
    db.flush()

    db.add(
        InferencePrediction(
            inference_id=inference.id,
            predicted_class=result["predicted"],
            predicted_index=result["predicted_index"],
            probability=round(result["probability"], 6),
            calibrated_probability=round(result["calibrated_probability"], 6),
            temperature=result["temperature"],
            margin=result["uncertainty"]["margin"],
            confidence_label=narrative.confidence_band(result["calibrated_probability"]),
        )
    )
    for name, probability, calibrated in zip(result["classes"], result["probabilities"], result["calibrated"]):
        db.add(InferenceProbability(inference_id=inference.id, class_name=name,
                                    probability=round(float(probability), 6),
                                    calibrated=round(float(calibrated), 6)))
    db.add(
        InferenceUncertainty(
            inference_id=inference.id,
            entropy=result["uncertainty"]["entropy"],
            normalized_entropy=result["uncertainty"]["normalized_entropy"],
            margin=result["uncertainty"]["margin"],
            mc_samples=int(result["uncertainty"].get("mc_samples") or 0),
            mc_std=result["uncertainty"].get("mc_std"),
            mc_mean_probability=result["uncertainty"].get("mc_mean_probability"),
            conformal_set=result["uncertainty"].get("conformal_set") or [],
            conformal_alpha=float(result["uncertainty"].get("conformal_alpha") or 0.1),
            high_uncertainty=bool(result["uncertainty"].get("high_uncertainty")),
            notes=(
                f"Desviación entre folds: {result['uncertainty'].get('fold_std')}. "
                f"Folds del ensemble: {result['uncertainty'].get('ensemble_folds')}. "
                + (result["uncertainty"].get("notes") or "")
            ),
        )
    )
    db.add(
        InferenceOod(
            inference_id=inference.id,
            distance=result["ood"]["distance"],
            threshold=result["ood"]["threshold"],
            is_ood=bool(result["ood"]["is_ood"]),
            method=result["ood"]["method"],
            reference_size=int(result["ood"].get("reference_size") or 0),
            notes=result["ood"]["note"],
        )
    )
    db.add(
        InferenceActivationMap(
            inference_id=inference.id,
            kind="grad_cam_plus_plus",
            layer=result["gradcam"]["layer"],
            heatmap_path=_public(Path(result["paths"]["heatmap"])),
            overlay_path=_public(Path(result["paths"]["overlay"])),
            attention_path=_public(Path(result["attention"]["path"])) if result["attention"]["path"] else "",
            attention_kind=result["attention"]["kind"],
            entropy=result["gradcam"]["entropy"],
            stats={"heatmap": result["gradcam"]["stats"], "attention": {
                "note": result["attention"]["note"], "layers": result["attention"]["layers"],
                "heads": result["attention"]["heads"]}},
        )
    )
    db.add(
        InferenceMask(
            inference_id=inference.id, kind="atribucion",
            path=_public(Path(result["paths"]["mask"])),
            overlay_path=_public(Path(result["paths"]["mask_overlay"])),
            area_ratio=result["mask"]["area_ratio"],
            notes=(
                f"Umbral {result['mask']['threshold']}, {result['mask']['components']} componentes. "
                "Máscara derivada de la atribución: no es una segmentación verificada."
            ),
        )
    )
    db.add(
        InferenceExplanation(
            inference_id=inference.id,
            method="grad_cam_plus_plus",
            layer=result["gradcam"]["layer"],
            what=texts["what"], confidence_text=texts["confidence_text"],
            regions=result["regions"], regions_text=texts["regions_text"],
            evidence_text=texts["evidence_text"], limitations_text=texts["limitations_text"],
            recommendation_text=texts["recommendation_text"],
            severity_explanation=texts["severity_explanation"],
            model_vs_severity=texts["model_vs_severity"],
        )
    )
    db.add(
        SeverityScore(
            inference_id=inference.id,
            score=severity.get("score"), level=severity.get("level"), label=severity.get("label", ""),
            status=severity.get("status", "determinada"),
            criteria=severity.get("criteria") or [], alerts=severity.get("alerts") or [],
            missing=severity.get("missing") or [], justification=severity.get("justification", ""),
            rules_applied=severity.get("rules_applied") or [],
            config_snapshot=severity.get("config_snapshot") or {},
        )
    )
    db.add(
        InferenceRecommendation(
            inference_id=inference.id,
            action=recommendation["action"], priority=recommendation["priority"],
            pending=recommendation["pending"], next_step=recommendation["next_step"],
            disclaimer=recommendation["disclaimer"],
        )
    )
    db.add(
        InferenceValidation(
            inference_id=inference.id, state="pendiente",
            observations="Pendiente de revisión por especialista.",
        )
    )
    db.add(
        InferenceHistory(
            inference_id=inference.id, action="inferencia",
            detail=f"{result['predicted']} · severidad {severity.get('label')}",
            params={"model_id": model_row.id, "version": version.version,
                    "elapsed_ms": result["elapsed_ms"], "ood": result["ood"]["is_ood"]},
            user_id=user.id,
        )
    )
    db.commit()
    return detail(db, inference.id)


def _resolve_image(db: Session, payload: dict, output_dir: Path):
    if payload.get("image_id"):
        image_row = db.get(Image, int(payload["image_id"]))
        if image_row is None:
            raise HTTPException(status_code=404, detail="La imagen no existe en el dataset")
        path = Path(settings.uploads_dir) / (image_row.stored_path or "").removeprefix("/uploads/")
        if not path.is_file():
            raise HTTPException(status_code=404, detail="El archivo de la imagen no está en disco")
        return path, image_row, image_row.stored_path
    if payload.get("upload_path"):
        path = Path(payload["upload_path"])
        if not path.is_file():
            raise HTTPException(status_code=404, detail="El archivo cargado no está disponible")
        return path, None, ""
    return None, None, ""


def save_upload(upload: UploadFile, user: User) -> dict:
    """Guarda una imagen cargada para inferencia y valida su formato."""
    suffix = Path(upload.filename or "imagen.png").suffix.lower()
    if suffix not in {".png", ".jpg", ".jpeg", ".tif", ".tiff"}:
        raise HTTPException(status_code=400, detail="Formato no admitido. Use PNG, JPG o TIFF.")
    directory = STORE / "entradas"
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")[:20]
    target = directory / f"{stamp}{suffix}"
    with target.open("wb") as handle:
        shutil.copyfileobj(upload.file, handle)
    metadata = engine.validate_image(target)
    return {
        "path": str(target),
        "url": _public(target),
        "metadata": metadata,
        "note": "Imagen validada: formato, integridad y dimensiones verificados antes de predecir.",
    }


# ---------------------------------------------------------------------------
# Robustez
# ---------------------------------------------------------------------------
def run_robustness(db: Session, inference_id: int, user: User) -> dict:
    inference = db.get(Inference, inference_id)
    if inference is None:
        raise HTTPException(status_code=404, detail="Inferencia no encontrada")
    model_row, version = registry.active_model(db, inference.model_id)
    image_path = Path(settings.uploads_dir) / (inference.original_path or "").replace("/static/", "").removeprefix("/")
    if not image_path.is_file():
        candidate = Path(settings.static_dir) / (inference.original_path or "").removeprefix("/static/")
        image_path = candidate
    if not image_path.is_file():
        raise HTTPException(status_code=404, detail="No se encontró la imagen original de la inferencia")
    criteria = _db_criteria(db)
    levels = _db_levels(db)

    def severity_fn(predicted: str, probability: float) -> int | None:
        evaluation = severity_module.evaluate(
            {
                "predicted_class": predicted, "probability": probability,
                "calibrated_probability": probability,
                "normalized_entropy": None, "is_ood": False,
                "area_ha": inference.area_ha, "near_sensitive": inference.near_sensitive,
                "sensitive_distance_km": inference.sensitive_distance_km,
                "metadata_completeness": _case_completeness({
                    "latitude": inference.latitude, "longitude": inference.longitude,
                    "capture_date": inference.capture_date, "sensor": inference.sensor,
                    "crs": inference.crs, "area_ha": inference.area_ha,
                }),
            },
            criteria, levels,
        )
        return evaluation.get("level")

    tests, summary = engine.robustness(db, model_row, version, image_path, {}, severity_fn)
    for row in tests:
        existing = db.execute(
            select(InferenceRobustness).where(
                InferenceRobustness.inference_id == inference_id,
                InferenceRobustness.perturbation == row["perturbation"],
            )
        ).scalars().first()
        payload = {
            "inference_id": inference_id,
            "perturbation": row["perturbation"],
            "magnitude": float(row["magnitude"]),
            "predicted_class": row["predicted_class"],
            "probability": row["probability"],
            "probability_delta": row["probability_delta"],
            "class_changed": row["class_changed"],
            "severity_level": row.get("severity_level"),
            "notes": row["kind"],
        }
        if existing:
            for key, value in payload.items():
                if key != "inference_id":
                    setattr(existing, key, value)
        else:
            db.add(InferenceRobustness(**payload))
    db.add(InferenceHistory(
        inference_id=inference_id, action="prueba de robustez",
        detail=f"{len(tests)} perturbaciones · inestabilidad {summary['unstable_rate']}",
        params=summary, user_id=user.id,
    ))
    db.commit()
    return {"inference_id": inference_id, "tests": tests, "summary": summary}


# ---------------------------------------------------------------------------
# Validación y consulta
# ---------------------------------------------------------------------------
def validate(db: Session, inference_id: int, payload: dict, user: User) -> dict:
    inference = db.get(Inference, inference_id)
    if inference is None:
        raise HTTPException(status_code=404, detail="Inferencia no encontrada")
    state = payload.get("state", "pendiente")
    if state not in {"pendiente", "confirmado", "no_confirmado", "requiere_informacion"}:
        raise HTTPException(status_code=400, detail="Estado de validación no válido")
    row = db.execute(
        select(InferenceValidation).where(InferenceValidation.inference_id == inference_id)
    ).scalars().first()
    if row is None:
        row = InferenceValidation(inference_id=inference_id)
        db.add(row)
        db.flush()
    row.state = state
    row.reviewer_id = user.id
    row.observations = payload.get("observations") or ""
    row.reviewed_at = datetime.now(timezone.utc)
    db.add(InferenceHistory(
        inference_id=inference_id, action="validación del especialista",
        detail=f"{state}: {(payload.get('observations') or '')[:160]}",
        params={"state": state}, user_id=user.id,
    ))
    db.commit()
    return {"inference_id": inference_id, "state": state, "reviewed_at": row.reviewed_at.isoformat()}


def detail(db: Session, inference_id: int) -> dict:
    inference = db.get(Inference, inference_id)
    if inference is None:
        raise HTTPException(status_code=404, detail="Inferencia no encontrada")
    prediction = db.execute(
        select(InferencePrediction).where(InferencePrediction.inference_id == inference_id)
    ).scalars().first()
    probabilities = db.execute(
        select(InferenceProbability).where(InferenceProbability.inference_id == inference_id)
        .order_by(InferenceProbability.probability.desc())
    ).scalars().all()
    severity_row = db.execute(
        select(SeverityScore).where(SeverityScore.inference_id == inference_id)
    ).scalars().first()
    uncertainty = db.execute(
        select(InferenceUncertainty).where(InferenceUncertainty.inference_id == inference_id)
    ).scalars().first()
    ood_row = db.execute(
        select(InferenceOod).where(InferenceOod.inference_id == inference_id)
    ).scalars().first()
    explanation = db.execute(
        select(InferenceExplanation).where(InferenceExplanation.inference_id == inference_id)
    ).scalars().first()
    maps = db.execute(
        select(InferenceActivationMap).where(InferenceActivationMap.inference_id == inference_id)
    ).scalars().first()
    mask = db.execute(
        select(InferenceMask).where(InferenceMask.inference_id == inference_id,
                                   InferenceMask.kind == "atribucion")
    ).scalars().first()
    validation = db.execute(
        select(InferenceValidation).where(InferenceValidation.inference_id == inference_id)
    ).scalars().first()
    recommendation = db.execute(
        select(InferenceRecommendation).where(InferenceRecommendation.inference_id == inference_id)
    ).scalars().first()
    robustness = db.execute(
        select(InferenceRobustness).where(InferenceRobustness.inference_id == inference_id)
        .order_by(InferenceRobustness.id)
    ).scalars().all()
    history = db.execute(
        select(InferenceHistory).where(InferenceHistory.inference_id == inference_id)
        .order_by(InferenceHistory.id)
    ).scalars().all()
    model_row = db.get(InferenceModel, inference.model_id)
    version = db.get(InferenceModelVersion, inference.version_id) if inference.version_id else None
    return {
        "id": inference.id,
        "code": inference.code,
        "created_at": inference.created_at.isoformat() if inference.created_at else None,
        "status": inference.status,
        "elapsed_ms": inference.elapsed_ms,
        "source": inference.source,
        "image": {
            "image_id": inference.image_id,
            "image_uid": inference.image_uid,
            "original_path": inference.original_path,
            "sha256": inference.file_sha256,
        },
        "case": {
            "plot_id": inference.plot_id,
            "latitude": inference.latitude,
            "longitude": inference.longitude,
            "altitude": inference.altitude,
            "capture_date": inference.capture_date.isoformat() if inference.capture_date else None,
            "sensor": inference.sensor,
            "spatial_resolution": inference.spatial_resolution,
            "crs": inference.crs,
            "area_ha": inference.area_ha,
            "near_sensitive": inference.near_sensitive,
            "sensitive_distance_km": inference.sensitive_distance_km,
            "georeferenced": inference.latitude is not None and inference.longitude is not None,
        },
        "model": {
            "id": model_row.id, "code": model_row.code, "name": model_row.name,
            "architecture": model_row.architecture, "status": model_row.status,
            "version": version.version if version else None,
            "checkpoint": version.checkpoint_path if version else "",
            "checkpoint_sha256": version.checkpoint_sha256 if version else "",
            "classes": model_row.classes, "metrics": model_row.metrics,
            "calibration": model_row.calibration, "preprocessing": model_row.preprocessing,
        },
        "prediction": {
            "predicted_class": prediction.predicted_class if prediction else "",
            "probability": prediction.probability if prediction else None,
            "calibrated_probability": prediction.calibrated_probability if prediction else None,
            "temperature": prediction.temperature if prediction else None,
            "margin": prediction.margin if prediction else None,
            "confidence_label": prediction.confidence_label if prediction else "",
            "probabilities": [
                {"class_name": row.class_name, "probability": row.probability, "calibrated": row.calibrated}
                for row in probabilities
            ],
        },
        "uncertainty": {
            "entropy": uncertainty.entropy, "normalized_entropy": uncertainty.normalized_entropy,
            "margin": uncertainty.margin, "mc_samples": uncertainty.mc_samples,
            "mc_std": uncertainty.mc_std, "conformal_set": uncertainty.conformal_set,
            "conformal_alpha": uncertainty.conformal_alpha,
            "high_uncertainty": uncertainty.high_uncertainty, "notes": uncertainty.notes,
        } if uncertainty else None,
        "ood": {
            "distance": ood_row.distance, "threshold": ood_row.threshold, "is_ood": ood_row.is_ood,
            "method": ood_row.method, "reference_size": ood_row.reference_size, "notes": ood_row.notes,
        } if ood_row else None,
        "severity": {
            "score": severity_row.score, "level": severity_row.level, "label": severity_row.label,
            "status": severity_row.status, "criteria": severity_row.criteria,
            "alerts": severity_row.alerts, "missing": severity_row.missing,
            "justification": severity_row.justification, "rules_applied": severity_row.rules_applied,
            "config_snapshot": severity_row.config_snapshot,
        } if severity_row else None,
        "explanation": {
            "method": explanation.method, "layer": explanation.layer,
            "what": explanation.what, "confidence": explanation.confidence_text,
            "regions": explanation.regions, "regions_text": explanation.regions_text,
            "evidence": explanation.evidence_text, "limitations": explanation.limitations_text,
            "recommendation": explanation.recommendation_text,
            "severity_explanation": explanation.severity_explanation,
            "model_vs_severity": explanation.model_vs_severity,
        } if explanation else None,
        "maps": {
            "layer": maps.layer, "heatmap": maps.heatmap_path, "overlay": maps.overlay_path,
            "attention": maps.attention_path, "attention_kind": maps.attention_kind,
            "entropy": maps.entropy, "stats": maps.stats,
        } if maps else None,
        "mask": {
            "path": mask.path, "overlay": mask.overlay_path, "area_ratio": mask.area_ratio,
            "iou": mask.iou, "dice": mask.dice, "notes": mask.notes,
        } if mask else None,
        "validation": {
            "state": validation.state if validation else "pendiente",
            "reviewer_id": validation.reviewer_id if validation else None,
            "observations": validation.observations if validation else "",
            "reviewed_at": validation.reviewed_at.isoformat() if validation and validation.reviewed_at else None,
        },
        "recommendation": {
            "action": recommendation.action, "priority": recommendation.priority,
            "pending": recommendation.pending, "next_step": recommendation.next_step,
            "disclaimer": recommendation.disclaimer,
        } if recommendation else None,
        "robustness": [
            {"perturbation": row.perturbation, "magnitude": row.magnitude,
             "predicted_class": row.predicted_class, "probability": row.probability,
             "delta": row.probability_delta, "class_changed": row.class_changed,
             "severity_level": row.severity_level, "notes": row.notes}
            for row in robustness
        ],
        "history": [
            {"action": row.action, "detail": row.detail,
             "created_at": row.created_at.isoformat() if row.created_at else None}
            for row in history
        ],
    }


def list_inferences(db: Session, filters: dict, page: int, page_size: int) -> dict:
    stmt = select(Inference).order_by(Inference.id.desc())
    if filters.get("model_id"):
        stmt = stmt.where(Inference.model_id == int(filters["model_id"]))
    if filters.get("status"):
        stmt = stmt.where(Inference.status == filters["status"])
    if filters.get("validation"):
        sub = select(InferenceValidation.inference_id).where(InferenceValidation.state == filters["validation"])
        stmt = stmt.where(Inference.id.in_(sub))
    if filters.get("severity") is not None:
        sub = select(SeverityScore.inference_id).where(SeverityScore.level == int(filters["severity"]))
        stmt = stmt.where(Inference.id.in_(sub))
    if filters.get("ood") is not None:
        sub = select(InferenceOod.inference_id).where(InferenceOod.is_ood.is_(bool(filters["ood"])))
        stmt = stmt.where(Inference.id.in_(sub))
    if filters.get("plot_id"):
        stmt = stmt.where(Inference.plot_id == int(filters["plot_id"]))
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).scalars().all()
    items = []
    for row in rows:
        prediction = db.execute(
            select(InferencePrediction).where(InferencePrediction.inference_id == row.id)
        ).scalars().first()
        severity_row = db.execute(
            select(SeverityScore).where(SeverityScore.inference_id == row.id)
        ).scalars().first()
        validation = db.execute(
            select(InferenceValidation).where(InferenceValidation.inference_id == row.id)
        ).scalars().first()
        ood_row = db.execute(select(InferenceOod).where(InferenceOod.inference_id == row.id)).scalars().first()
        maps = db.execute(
            select(InferenceActivationMap).where(InferenceActivationMap.inference_id == row.id)
        ).scalars().first()
        items.append({
            "id": row.id, "code": row.code, "created_at": row.created_at.isoformat() if row.created_at else None,
            "image_uid": row.image_uid, "original_path": row.original_path,
            "predicted_class": prediction.predicted_class if prediction else "",
            "probability": prediction.probability if prediction else None,
            "calibrated_probability": prediction.calibrated_probability if prediction else None,
            "severity_level": severity_row.level if severity_row else None,
            "severity_label": severity_row.label if severity_row else "",
            "severity_status": severity_row.status if severity_row else "",
            "is_ood": ood_row.is_ood if ood_row else False,
            "validation": validation.state if validation else "pendiente",
            "overlay": maps.overlay_path if maps else "",
            "plot_id": row.plot_id,
        })
    return {"items": items, "total": total, "page": page, "page_size": page_size}


# ---------------------------------------------------------------------------
# Drift y dashboard
# ---------------------------------------------------------------------------
def drift(db: Session, days: int = 7) -> dict:
    now = datetime.now(timezone.utc)
    current_start = now - timedelta(days=days)
    reference_start = now - timedelta(days=days * 2)
    rows = db.execute(select(Inference).where(Inference.status == "completado")).scalars().all()
    reference, current = [], []
    reference_classes, current_classes = [], []
    for row in rows:
        prediction = db.execute(
            select(InferencePrediction).where(InferencePrediction.inference_id == row.id)
        ).scalars().first()
        if prediction is None or row.created_at is None:
            continue
        created = row.created_at if row.created_at.tzinfo else row.created_at.replace(tzinfo=timezone.utc)
        if created >= current_start:
            current.append(prediction.probability)
            current_classes.append(prediction.predicted_class)
        elif created >= reference_start:
            reference.append(prediction.probability)
            reference_classes.append(prediction.predicted_class)
    if len(reference) < 5 or len(current) < 5:
        return {
            "available": False,
            "note": (
                "Se necesitan al menos cinco inferencias en cada periodo para calcular deriva. "
                f"Periodo de referencia: {len(reference)}; periodo actual: {len(current)}."
            ),
            "days": days,
        }
    result = drift_module.compare(np.asarray(reference), np.asarray(current), reference_classes, current_classes)
    result["available"] = True
    result["days"] = days
    return result


def dashboard(db: Session) -> dict:
    seed_severity(db)
    inferences = db.execute(select(Inference)).scalars().all()
    predictions = db.execute(select(InferencePrediction)).scalars().all()
    severity_rows = db.execute(select(SeverityScore)).scalars().all()
    uncertainty_rows = db.execute(select(InferenceUncertainty)).scalars().all()
    ood_rows = db.execute(select(InferenceOod)).scalars().all()
    validations = db.execute(select(InferenceValidation)).scalars().all()
    by_level: dict[int, int] = {}
    undetermined = 0
    for row in severity_rows:
        if row.status != "determinada" or row.level is None:
            undetermined += 1
            continue
        by_level[row.level] = by_level.get(row.level, 0) + 1
    by_class: dict[str, int] = {}
    for row in predictions:
        by_class[row.predicted_class] = by_class.get(row.predicted_class, 0) + 1
    kpis = {
        "inferences": len(inferences),
        "completed": sum(1 for row in inferences if row.status == "completado"),
        "level_0": by_level.get(0, 0),
        "level_1": by_level.get(1, 0),
        "level_2": by_level.get(2, 0),
        "level_3": by_level.get(3, 0),
        "level_4": by_level.get(4, 0),
        "undetermined": undetermined,
        "high_uncertainty": sum(1 for row in uncertainty_rows if row.high_uncertainty),
        "ood": sum(1 for row in ood_rows if row.is_ood),
        "pending": sum(1 for row in validations if row.state == "pendiente"),
        "confirmed": sum(1 for row in validations if row.state == "confirmado"),
        "rejected": sum(1 for row in validations if row.state == "no_confirmado"),
        "mean_probability": round(float(np.mean([row.probability for row in predictions])), 4) if predictions else None,
        "mean_entropy": round(float(np.mean([row.normalized_entropy for row in uncertainty_rows])), 4) if uncertainty_rows else None,
    }
    levels = _db_levels(db)
    distribution = [
        {"level": level["level"], "label": level["label"], "count": by_level.get(level["level"], 0)}
        for level in levels
    ]
    return {
        "kpis": kpis,
        "by_level": distribution,
        "by_class": [{"class_name": key, "count": value} for key, value in sorted(by_class.items(), key=lambda item: -item[1])],
        "latest": [
            {
                "id": row.id, "code": row.code, "created_at": row.created_at.isoformat() if row.created_at else None,
                "overlay": (db.execute(
                    select(InferenceActivationMap.overlay_path).where(InferenceActivationMap.inference_id == row.id)
                ).scalars().first() or ""),
            }
            for row in sorted(inferences, key=lambda item: item.id, reverse=True)[:8]
        ],
        "calibration": _active_calibration(db),
        "severity_config": severity_config(db),
        "interpretations": _interpretations(kpis),
        "limitations": [
            "Una predicción visual no acredita deforestación, incumplimiento normativo ni irregularidad de trazabilidad.",
            "La severidad se calcula con parámetros iniciales configurables, no validados científicamente.",
            "La ausencia de información no se interpreta como ausencia de riesgo.",
            "La detección OOD es una aproximación basada en distancias; no cubre todos los tipos de anomalía.",
            "Las pruebas estadísticas sobre una predicción individual no permiten conclusiones poblacionales.",
        ],
    }


def _active_calibration(db: Session) -> dict:
    model_row = db.execute(select(InferenceModel).where(InferenceModel.status == "aprobado")).scalars().first()
    if model_row is None:
        return {"available": False, "note": "Sin modelo registrado."}
    calibration = model_row.calibration or {}
    return {
        "available": bool(calibration.get("available")),
        "model_code": model_row.code,
        "ece": (calibration.get("ece") or {}).get("ece") if isinstance(calibration.get("ece"), dict) else None,
        "mce": (calibration.get("ece") or {}).get("mce") if isinstance(calibration.get("ece"), dict) else None,
        "brier": calibration.get("brier"),
        "log_loss": calibration.get("log_loss"),
        "temperature": calibration.get("temperature"),
        "reliability": (calibration.get("ece") or {}).get("bins") if isinstance(calibration.get("ece"), dict) else [],
        "note": calibration.get("protocol", ""),
    }


def _interpretations(kpis: dict) -> list[dict]:
    items = []
    if not kpis["inferences"]:
        return [{"id": "I0", "title": "Sin inferencias", "text": "Ejecute una inferencia para ver indicadores."}]
    items.append({
        "id": "I1", "title": "Volumen y severidad",
        "text": (
            f"Se han ejecutado {kpis['inferences']} inferencias. La distribución de severidad es: "
            f"0 = {kpis['level_0']}, 1 = {kpis['level_1']}, 2 = {kpis['level_2']}, 3 = {kpis['level_3']}, "
            f"4 = {kpis['level_4']}, no determinadas = {kpis['undetermined']}."
        ),
    })
    items.append({
        "id": "I2", "title": "Calidad de las entradas",
        "text": (
            f"{kpis['ood']} casos se detectaron fuera de distribución y {kpis['high_uncertainty']} "
            "presentan incertidumbre elevada. Estos casos no deben presentarse como predicciones "
            "confiables sin revisión."
        ),
    })
    items.append({
        "id": "I3", "title": "Revisión humana",
        "text": (
            f"{kpis['pending']} casos están pendientes de validación, {kpis['confirmed']} confirmados y "
            f"{kpis['rejected']} no confirmados. La validación del especialista es la que cierra el caso."
        ),
    })
    return items
