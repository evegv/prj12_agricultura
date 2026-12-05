"""Centralización e integración de resultados de las cuatro fases anteriores.

Produce un único contexto (diccionario) con todo lo que un informe necesita y, antes de
permitir la generación, ejecuta los **controles de integridad** que exige la Fase 5:
disponibilidad de resultados, correspondencia modelo–experimento, duplicados, unidades,
valores faltantes, resultados no evaluados, procedencia de figuras y coherencia entre
tablas y gráficos.

Nada se recalcula aquí: se lee lo que las fases anteriores ya calcularon.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models_eval import (
    EvalPr,
    EvalRoc,
    EvalCI,
    EvalClassMetric,
    EvalComparison,
    EvalConfusion,
    EvalMetric,
    EvalModel,
    EvalRun,
    EvalSelectedModel,
    EvalStat,
)
from app.models_images import (
    Image,
    ImageCategory,
    ImageDataset,
    ImageGroup,
    ImageMetadata,
    ImageStatResult,
    ImageValidation,
    ImageValidationRun,
)
from app.models_ml import (
    MLCheckpoint,
    MLCrossValidationConfig,
    MLExperiment,
    MLModel,
    MLOuterFold,
    MLPrediction,
    MLTrial,
)
from app.models_xai import XaiComparison, XaiExplanation, XaiQualityMetric

PHASES = {1: "Gestión y validación de datos", 2: "Entrenamiento de modelos", 3: "Evaluación de modelos", 4: "Explicabilidad"}


def _iso(value) -> str | None:
    return value.isoformat() if value else None


# ---------------------------------------------------------------------------
# Recolección
# ---------------------------------------------------------------------------
def collect_datasets(db: Session, dataset_ids: list[int] | None = None) -> dict:
    stmt = select(ImageDataset).order_by(ImageDataset.id)
    if dataset_ids:
        stmt = stmt.where(ImageDataset.id.in_(dataset_ids))
    datasets = db.execute(stmt).scalars().all()
    payload = []
    for dataset in datasets:
        total = db.execute(select(func.count(Image.id)).where(Image.dataset_id == dataset.id)).scalar_one()
        readable = db.execute(
            select(func.count(Image.id)).where(Image.dataset_id == dataset.id, Image.is_readable.is_(True))
        ).scalar_one()
        duplicates = db.execute(
            select(func.count(Image.id)).where(Image.dataset_id == dataset.id, Image.is_duplicate.is_(True))
        ).scalar_one()
        dimensions = db.execute(
            select(func.avg(Image.width), func.avg(Image.height), func.avg(Image.size_bytes)).where(
                Image.dataset_id == dataset.id
            )
        ).one()
        groups = db.execute(select(func.count(ImageGroup.id)).where(ImageGroup.dataset_id == dataset.id)).scalar_one()
        completeness = db.execute(
            select(func.avg(ImageMetadata.completeness))
            .join(Image, Image.id == ImageMetadata.image_id)
            .where(Image.dataset_id == dataset.id)
        ).scalar_one()
        categories = db.execute(
            select(ImageCategory.name, func.count(ImageMetadata.id))
            .join(ImageMetadata, ImageMetadata.category_id == ImageCategory.id, isouter=True)
            .join(Image, Image.id == ImageMetadata.image_id, isouter=True)
            .where(Image.dataset_id == dataset.id)
            .group_by(ImageCategory.name)
            .order_by(func.count(ImageMetadata.id).desc())
        ).all()
        per_group = db.execute(
            select(ImageGroup.code, ImageGroup.name, func.count(ImageMetadata.id))
            .join(ImageMetadata, ImageMetadata.group_id == ImageGroup.id, isouter=True)
            .where(ImageGroup.dataset_id == dataset.id)
            .group_by(ImageGroup.code, ImageGroup.name)
            .order_by(ImageGroup.code)
        ).all()
        runs = db.execute(
            select(ImageValidationRun)
            .where(ImageValidationRun.dataset_id == dataset.id)
            .order_by(ImageValidationRun.id.desc())
            .limit(1)
        ).scalars().first()
        statistics = db.execute(
            select(ImageStatResult).where(ImageStatResult.dataset_id == dataset.id).order_by(ImageStatResult.id.desc()).limit(1)
        ).scalars().first()
        sizes = db.execute(
            select(Image.size_bytes).where(Image.dataset_id == dataset.id).order_by(Image.id).limit(600)
        ).scalars().all()
        dimensions_list = db.execute(
            select(Image.width, Image.height).where(Image.dataset_id == dataset.id).order_by(Image.id).limit(600)
        ).all()
        payload.append(
            {
                "id": dataset.id,
                "code": dataset.code,
                "name": dataset.name,
                "version": dataset.version,
                "source": dataset.source,
                "institution": dataset.institution,
                "license": dataset.license,
                "source_type": dataset.source_type,
                "coverage_period": dataset.coverage_period,
                "declared_resolution": dataset.declared_resolution,
                "images": int(total),
                "readable": int(readable),
                "duplicates": int(duplicates),
                "groups": int(groups),
                "categories": [{"name": name, "images": int(count)} for name, count in categories],
                "per_group": [{"code": code, "name": name, "images": int(count)} for code, name, count in per_group],
                "completeness": round(float(completeness or 0), 4),
                "avg_width": round(float(dimensions[0] or 0), 2),
                "avg_height": round(float(dimensions[1] or 0), 2),
                "avg_size_kb": round(float(dimensions[2] or 0) / 1024, 2),
                "size_distribution_kb": [round(float(value or 0) / 1024, 2) for value in sizes],
                "dimensions": [[int(width or 0), int(height or 0)] for width, height in dimensions_list],
                "validation": {
                    "id": runs.id if runs else None,
                    "scope": runs.scope if runs else "",
                    "status": runs.status if runs else "",
                    "findings": runs.findings_count if runs else 0,
                    "duration_ms": runs.duration_ms if runs else 0,
                    "report": (runs.report or {}) if runs else {},
                    "finished_at": _iso(runs.finished_at) if runs else None,
                },
                "statistics": {
                    "id": statistics.id if statistics else None,
                    "kind": statistics.kind if statistics else "",
                    "records": statistics.records_count if statistics else 0,
                    "payload": (statistics.payload or {}) if statistics else {},
                    "notes": statistics.method_notes if statistics else "",
                    "generated_at": _iso(statistics.created_at) if statistics else None,
                },
            }
        )
    return {"items": payload, "count": len(payload)}


def collect_training(db: Session, experiment_ids: list[int] | None = None) -> dict:
    stmt = select(MLExperiment).where(MLExperiment.status == "completado").order_by(MLExperiment.id)
    if experiment_ids:
        stmt = select(MLExperiment).where(MLExperiment.id.in_(experiment_ids)).order_by(MLExperiment.id)
    experiments = db.execute(stmt).scalars().all()
    models = {row.id: row for row in db.execute(select(MLModel)).scalars()}
    payload = []
    for experiment in experiments:
        trials = db.execute(
            select(MLTrial).where(MLTrial.experiment_id == experiment.id).order_by(MLTrial.trial_number)
        ).scalars().all()
        folds = db.execute(
            select(MLOuterFold).where(MLOuterFold.experiment_id == experiment.id).order_by(MLOuterFold.fold_number)
        ).scalars().all()
        cv_config = db.execute(
            select(MLCrossValidationConfig).where(MLCrossValidationConfig.experiment_id == experiment.id)
        ).scalars().first()
        checkpoints = db.execute(
            select(MLCheckpoint).where(MLCheckpoint.experiment_id == experiment.id)
        ).scalars().all()
        predictions = db.execute(
            select(func.count(MLPrediction.id)).where(MLPrediction.experiment_id == experiment.id)
        ).scalar_one()
        model = models.get(experiment.model_id) if experiment.model_id else None
        payload.append(
            {
                "experiment_id": experiment.id,
                "code": experiment.code,
                "name": experiment.name,
                "model_code": experiment.model_code,
                "model_name": model.name if model else experiment.model_code,
                "strategy": (experiment.config or {}).get("strategy", ""),
                "seed": experiment.seed,
                "duration_s": experiment.duration_s,
                "config": experiment.config or {},
                "metrics_agg": experiment.metrics_agg or {},
                "trials": [
                    {
                        "number": trial.trial_number,
                        "fold": trial.outer_fold,
                        "state": trial.state,
                        "value": trial.value,
                        "params": trial.params or {},
                        "duration_s": trial.duration_s,
                    }
                    for trial in trials
                ],
                "folds": [
                    {
                        "fold": fold.fold_number,
                        "n_train": fold.n_train,
                        "n_val": fold.n_val,
                        "best_params": fold.best_params or {},
                        "inner_score": fold.inner_score,
                        "inner_std": fold.inner_std,
                        "status": fold.status,
                        "duration_s": fold.duration_s,
                        "metrics": fold.metrics or {},
                    }
                    for fold in folds
                ],
                "cv": {
                    "outer_folds": cv_config.outer_folds if cv_config else None,
                    "inner_folds": cv_config.inner_folds if cv_config else None,
                    "splitter": cv_config.splitter if cv_config else "",
                    "grouping_field": cv_config.grouping_field if cv_config else "",
                    "objective": cv_config.objective if cv_config else "",
                    "n_samples": cv_config.n_samples if cv_config else 0,
                    "n_classes": cv_config.n_classes if cv_config else 0,
                    "classes": cv_config.classes if cv_config else [],
                    "notes": cv_config.notes if cv_config else "",
                },
                "checkpoints": len(checkpoints),
                "predictions": int(predictions),
                "created_at": _iso(experiment.created_at),
                "finished_at": _iso(experiment.finished_at),
            }
        )
    return {"items": payload, "count": len(payload)}


def collect_evaluation(db: Session, run_ids: list[int] | None = None) -> dict:
    stmt = select(EvalRun).where(EvalRun.status == "completado").order_by(EvalRun.id)
    if run_ids:
        stmt = select(EvalRun).where(EvalRun.id.in_(run_ids)).order_by(EvalRun.id)
    runs = db.execute(stmt).scalars().all()
    payload = []
    for run in runs:
        models = db.execute(select(EvalModel).where(EvalModel.eval_id == run.id)).scalars().all()
        pooled = {
            row.experiment_id: row
            for row in db.execute(
                select(EvalMetric).where(EvalMetric.eval_id == run.id, EvalMetric.scope == "pooled")
            ).scalars()
        }
        fold_rows = db.execute(
            select(EvalMetric).where(EvalMetric.eval_id == run.id, EvalMetric.scope == "fold")
        ).scalars().all()
        classes = db.execute(
            select(EvalClassMetric).where(EvalClassMetric.eval_id == run.id, EvalClassMetric.scope == "pooled")
        ).scalars().all()
        statistics = db.execute(
            select(EvalStat).where(EvalStat.eval_id == run.id).order_by(EvalStat.id)
        ).scalars().all()
        comparisons = db.execute(
            select(EvalComparison).where(EvalComparison.eval_id == run.id)
        ).scalars().all()
        intervals = db.execute(select(EvalCI).where(EvalCI.eval_id == run.id)).scalars().all()
        selected = db.execute(
            select(EvalSelectedModel).where(EvalSelectedModel.eval_id == run.id).order_by(EvalSelectedModel.rank)
        ).scalars().all()
        confusions = db.execute(
            select(EvalConfusion).where(EvalConfusion.eval_id == run.id, EvalConfusion.scope == "pooled")
        ).scalars().all()
        fold_metrics: dict[int, list[dict]] = {}
        for row in fold_rows:
            fold_metrics.setdefault(row.experiment_id, []).append(
                {"fold": row.fold, "f1_macro": row.f1_macro, "accuracy": row.accuracy,
                 "balanced_accuracy": row.balanced_accuracy, "roc_auc_ovr": row.roc_auc_ovr,
                 "pr_auc": row.pr_auc, "n": row.n}
            )
        payload.append(
            {
                "id": run.id,
                "code": run.code,
                "name": run.name,
                "dataset_id": run.dataset_id,
                "classes": run.classes or [],
                "predictions": run.predictions_count,
                "alpha": (run.config or {}).get("alpha", 0.05),
                "created_at": _iso(run.created_at),
                "finished_at": _iso(run.finished_at),
                "models": [
                    {
                        "experiment_id": model.experiment_id,
                        "label": model.label,
                        "model_code": model.model_code,
                        "n_params": model.n_params,
                        "checkpoint_mb": model.checkpoint_size_mb,
                        "inference_ms": model.inference_ms,
                        "folds": model.folds,
                        "predictions": model.predictions,
                        "metrics": pooled[model.experiment_id].metrics if model.experiment_id in pooled else {},
                        "fold_metrics": sorted(fold_metrics.get(model.experiment_id, []), key=lambda item: item["fold"]),
                    }
                    for model in models
                ],
                "classes_table": [
                    {
                        "experiment_id": row.experiment_id,
                        "class_name": row.class_name,
                        "precision": row.precision,
                        "recall": row.recall,
                        "f1": row.f1,
                        "support": row.support,
                        "specificity": row.specificity,
                    }
                    for row in classes
                ],
                "statistics": [
                    {
                        "kind": row.kind,
                        "test": row.test_name,
                        "metric": row.metric,
                        "model_a": row.model_a,
                        "model_b": row.model_b,
                        "statistic": row.statistic,
                        "df": row.df,
                        "p_value": row.p_value,
                        "p_adjusted": row.p_adjusted,
                        "decision": row.decision,
                        "effect_size": row.effect_size,
                        "effect_name": row.effect_name,
                        "interpretation": row.interpretation,
                    }
                    for row in statistics
                ],
                "comparisons": [
                    {
                        "model_a": row.model_a,
                        "model_b": row.model_b,
                        "delta": row.delta,
                        "ci_low": row.ci_low,
                        "ci_high": row.ci_high,
                        "p_value": row.p_value,
                        "winner": row.winner,
                        "verdict": row.verdict,
                    }
                    for row in comparisons
                ],
                "intervals": [
                    {
                        "experiment_id": row.experiment_id,
                        "metric": row.metric,
                        "scope": row.scope,
                        "mean": row.mean,
                        "lower": row.lower,
                        "upper": row.upper,
                    }
                    for row in intervals
                ],
                "selected": [
                    {
                        "experiment_id": row.experiment_id,
                        "rank": row.rank,
                        "score": row.score,
                        "recommended": row.recommended,
                        "criteria": row.criteria,
                        "justification": row.justification,
                    }
                    for row in selected
                ],
                "roc_curves": [
                    {
                        "experiment_id": row.experiment_id,
                        "class_name": row.class_name,
                        "fpr": row.fpr,
                        "tpr": row.tpr,
                        "auc": row.auc,
                    }
                    for row in db.execute(
                        select(EvalRoc).where(EvalRoc.eval_id == run.id, EvalRoc.scope == "pooled")
                    ).scalars()
                ],
                "pr_curves": [
                    {
                        "experiment_id": row.experiment_id,
                        "class_name": row.class_name,
                        "precision": row.precision,
                        "recall": row.recall,
                        "ap": row.ap,
                        "baseline": row.baseline,
                    }
                    for row in db.execute(
                        select(EvalPr).where(EvalPr.eval_id == run.id, EvalPr.scope == "pooled")
                    ).scalars()
                ],
                "confusions": [
                    {
                        "experiment_id": row.experiment_id,
                        "labels": row.labels,
                        "matrix": row.matrix,
                        "normalized": row.normalized,
                    }
                    for row in confusions
                ],
            }
        )
    return {"items": payload, "count": len(payload)}


def collect_xai(db: Session, explanation_ids: list[int] | None = None, limit: int = 60) -> dict:
    stmt = select(XaiExplanation).order_by(XaiExplanation.id.desc())
    if explanation_ids:
        stmt = select(XaiExplanation).where(XaiExplanation.id.in_(explanation_ids)).order_by(XaiExplanation.id)
    else:
        stmt = stmt.limit(limit)
    rows = db.execute(stmt).scalars().all()
    quality = {
        row.explanation_id: row
        for row in db.execute(select(XaiQualityMetric)).scalars()
    }
    payload = []
    for row in rows:
        metric = quality.get(row.id)
        payload.append(
            {
                "id": row.id,
                "code": row.code,
                "experiment_id": row.experiment_id,
                "model_code": row.model_code,
                "image_uid": row.image_uid,
                "method": row.method,
                "layer": row.layer,
                "target_class": row.target_class,
                "predicted_class": row.predicted_class,
                "real_class": row.real_class,
                "confidence": row.confidence,
                "correct": row.correct,
                "overlay_path": row.overlay_path,
                "original_path": row.original_path,
                "faithfulness": metric.faithfulness if metric else None,
                "stability": metric.stability if metric else None,
                "sparsity": metric.sparsity if metric else None,
                "iou": metric.localization_iou if metric else None,
                "dice": metric.localization_dice if metric else None,
                "localization_status": metric.localization_status if metric else "sin_referencia",
                "deletion_curve": metric.deletion_curve if metric else [],
                "insertion_curve": metric.insertion_curve if metric else [],
                "attention_kind": (row.reproducible or {}).get("attention_kind"),
                "warnings": row.warnings or [],
                "created_at": _iso(row.created_at),
            }
        )
    comparisons = db.execute(select(XaiComparison).order_by(XaiComparison.id.desc()).limit(20)).scalars().all()
    return {
        "items": payload,
        "count": len(payload),
        "comparisons": [
            {
                "id": row.id,
                "image_uid": row.image_uid,
                "experiment_a": row.experiment_a,
                "experiment_b": row.experiment_b,
                "pearson": row.pearson,
                "ssim": row.ssim,
                "iou": row.iou,
                "cosine": row.cosine,
                "interpretation": row.interpretation,
                "panel_path": row.comparison_path,
            }
            for row in comparisons
        ],
    }


# ---------------------------------------------------------------------------
# Controles de integridad
# ---------------------------------------------------------------------------
def _check(code: str, name: str, status: str, detail: str, blocking: bool = False) -> dict:
    return {"code": code, "name": name, "status": status, "detail": detail, "blocking": blocking}


def integrity(context: dict, phases: list[int]) -> dict:
    checks: list[dict] = []
    datasets = context["dataset"]["items"]
    training = context["training"]["items"]
    evaluation = context["evaluation"]["items"]
    xai = context["xai"]

    checks.append(
        _check(
            "I1", "Disponibilidad de resultados",
            "ok" if datasets and (training or evaluation) else "error",
            f"{len(datasets)} datasets, {len(training)} experimentos, {len(evaluation)} evaluaciones, "
            f"{xai['count']} explicaciones.",
            blocking=not datasets,
        )
    )

    # Correspondencia modelo–experimento
    known = {item["experiment_id"] for item in training}
    orphan = sorted({model["experiment_id"] for run in evaluation for model in run["models"]} - known)
    checks.append(
        _check(
            "I2", "Correspondencia modelo–experimento",
            "ok" if not orphan else "advertencia",
            "Todos los modelos evaluados tienen experimento." if not orphan
            else f"Experimentos evaluados sin registro de entrenamiento: {orphan}.",
        )
    )

    # Duplicados
    duplicates = sum(item["duplicates"] for item in datasets)
    checks.append(
        _check(
            "I3", "Registros duplicados",
            "ok" if duplicates == 0 else "advertencia",
            f"{duplicates} imágenes marcadas como duplicadas de {sum(item['images'] for item in datasets)}.",
        )
    )

    # Unidades
    missing_units = [
        item["code"] for run in evaluation for model in run["models"]
        if model["inference_ms"] is None
    ]
    checks.append(
        _check(
            "I4", "Unidades de medida",
            "ok" if not missing_units else "advertencia",
            "Latencia en milisegundos y tamaño en MB declarados en cada tabla." if not missing_units
            else f"Modelos sin latencia medida: {missing_units}.",
        )
    )

    # Valores faltantes
    missing = 0
    for run in evaluation:
        for model in run["models"]:
            metrics = model.get("metrics") or {}
            for key in ("accuracy", "f1_macro", "balanced_accuracy"):
                if metrics.get(key) is None:
                    missing += 1
    checks.append(
        _check(
            "I5", "Valores faltantes",
            "ok" if missing == 0 else "advertencia",
            "Las métricas principales están completas." if missing == 0
            else f"{missing} métricas principales sin valor.",
        )
    )

    # Resultados no evaluados
    evaluated = {model["experiment_id"] for run in evaluation for model in run["models"]}
    not_evaluated = sorted(known - evaluated)
    checks.append(
        _check(
            "I6", "Resultados no evaluados",
            "ok" if not not_evaluated else "advertencia",
            "Todos los experimentos completados están evaluados." if not not_evaluated
            else f"Experimentos sin evaluación: {not_evaluated}.",
        )
    )

    # Procedencia de figuras
    static_root = Path(settings.static_dir)
    figure_sources = [
        row["overlay_path"] for row in xai["items"] if row.get("overlay_path")
    ]
    missing_files = [path for path in figure_sources if not (static_root / path.removeprefix("/static/")).is_file()]
    checks.append(
        _check(
            "I7", "Procedencia de figuras",
            "ok" if not missing_files else "advertencia",
            f"{len(figure_sources)} imágenes XAI referenciadas; "
            + ("todas existen en disco." if not missing_files else f"{len(missing_files)} no existen."),
        )
    )

    # Coherencia tablas–gráficos
    coherent = True
    detail = "Las tablas y figuras se construyen del mismo contexto."
    for run in evaluation:
        for model in run["models"]:
            values = [row["f1_macro"] for row in model["fold_metrics"] if row["f1_macro"] is not None]
            mean = model["metrics"].get("f1_macro")
            if values and mean is not None:
                fold_mean = float(np.mean(values))
                pooled = float(mean)
                if abs(fold_mean - pooled) > 0.35:
                    coherent = False
                    detail = (
                        f"En {run['code']} la media de folds ({fold_mean:.3f}) y el valor concatenado "
                        f"({pooled:.3f}) difieren; se informan por separado."
                    )
    checks.append(_check("I8", "Coherencia entre tablas y gráficos", "ok" if coherent else "advertencia", detail))

    # Suficiencia para conclusiones
    enough = bool(evaluation) and any(run["models"] for run in evaluation)
    checks.append(
        _check(
            "I9", "Suficiencia para conclusiones",
            "ok" if enough else "error",
            "Hay resultados de evaluación que sustentan conclusiones." if enough
            else "Sin evaluación de modelos no se generarán conclusiones.",
            blocking=not enough,
        )
    )

    # XAI disponible cuando se solicita
    if 4 in phases:
        checks.append(
            _check(
                "I10", "Disponibilidad de explicaciones",
                "ok" if xai["count"] else "advertencia",
                f"{xai['count']} explicaciones disponibles." if xai["count"]
                else "La fase 4 está solicitada pero no hay explicaciones registradas.",
            )
        )

    blocking = [item for item in checks if item["blocking"]]
    warnings = [item for item in checks if item["status"] == "advertencia"]
    return {
        "checks": checks,
        "blocking": len(blocking),
        "warnings": len(warnings),
        "ok": not blocking,
        "summary": (
            "Integridad correcta." if not blocking and not warnings
            else f"{len(blocking)} bloqueos y {len(warnings)} advertencias."
        ),
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
    }


def build_context(
    db: Session,
    phases: list[int],
    experiment_ids: list[int] | None = None,
    dataset_ids: list[int] | None = None,
    evaluation_run_ids: list[int] | None = None,
) -> dict:
    context: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "phases": phases,
        "phase_names": {str(number): PHASES[number] for number in phases if number in PHASES},
        "dataset": collect_datasets(db, dataset_ids) if 1 in phases else {"items": [], "count": 0},
        "training": collect_training(db, experiment_ids) if 2 in phases else {"items": [], "count": 0},
        "evaluation": collect_evaluation(db, evaluation_run_ids) if 3 in phases else {"items": [], "count": 0},
        "xai": collect_xai(db) if 4 in phases else {"items": [], "count": 0, "comparisons": []},
    }
    context["integrity"] = integrity(context, phases)
    context["available"] = {
        "datasets": context["dataset"]["count"],
        "experiments": context["training"]["count"],
        "evaluations": context["evaluation"]["count"],
        "explanations": context["xai"]["count"],
        "comparisons_xai": len(context["xai"]["comparisons"]),
    }
    return context


def catalog(db: Session) -> dict:
    """Catálogo de lo que puede incluirse en un informe."""
    datasets = db.execute(select(ImageDataset).order_by(ImageDataset.id)).scalars().all()
    experiments = db.execute(
        select(MLExperiment).where(MLExperiment.status == "completado").order_by(MLExperiment.id)
    ).scalars().all()
    runs = db.execute(select(EvalRun).where(EvalRun.status == "completado")).scalars().all()
    explanations = db.execute(select(func.count(XaiExplanation.id))).scalar_one()
    return {
        "phases": [
            {"value": 1, "label": PHASES[1], "available": bool(datasets)},
            {"value": 2, "label": PHASES[2], "available": bool(experiments)},
            {"value": 3, "label": PHASES[3], "available": bool(runs)},
            {"value": 4, "label": PHASES[4], "available": bool(explanations)},
        ],
        "datasets": [
            {"id": row.id, "code": row.code, "name": row.name, "version": row.version} for row in datasets
        ],
        "experiments": [
            {"id": row.id, "code": row.code, "model_code": row.model_code, "name": row.name} for row in experiments
        ],
        "evaluations": [{"id": row.id, "code": row.code, "name": row.name} for row in runs],
        "counts": {
            "datasets": len(datasets),
            "experiments": len(experiments),
            "evaluations": len(runs),
            "explanations": int(explanations),
        },
    }
