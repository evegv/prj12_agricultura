"""Resultados, series para gráficos e interpretación automática de un experimento."""
from __future__ import annotations

import numpy as np
from sklearn.metrics import auc, average_precision_score, precision_recall_curve, roc_curve
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models_ml import (
    MLCheckpoint,
    MLEvalMetric,
    MLExperiment,
    MLExplanation,
    MLModel,
    MLOuterFold,
    MLPrediction,
    MLResourceSample,
    MLTrial,
    MLTrainMetric,
)
from training.metrics import AGGREGATED_METRICS, METRIC_LABELS


def _metric_row(metrics: dict) -> dict:
    return {key: metrics.get(key) for key in AGGREGATED_METRICS}


def _aggregate(rows: list[MLEvalMetric]) -> dict:
    result = {}
    for metric in AGGREGATED_METRICS:
        values = [getattr(row, metric) for row in rows if getattr(row, metric) is not None]
        if not values:
            result[metric] = {"mean": None, "std": None, "min": None, "max": None, "n": 0}
            continue
        array = np.asarray(values, dtype=float)
        result[metric] = {
            "mean": round(float(array.mean()), 4),
            "std": round(float(array.std(ddof=1)), 4) if len(array) > 1 else 0.0,
            "min": round(float(array.min()), 4),
            "max": round(float(array.max()), 4),
            "n": int(len(array)),
            "label": METRIC_LABELS[metric],
        }
    return result


def _curves(predictions: list[MLPrediction], classes: list[str]) -> tuple[dict, dict, list]:
    roc: dict = {}
    pr: dict = {}
    calibration_bins: list = []
    if not predictions or not classes:
        return roc, pr, calibration_bins
    for name in classes:
        y_true = np.array([1 if row.y_true == name else 0 for row in predictions])
        y_score = np.array([float((row.proba or {}).get(name, 0.0)) for row in predictions])
        if len(set(y_true.tolist())) > 1:
            fpr, tpr, _ = roc_curve(y_true, y_score)
            roc[name] = {
                "fpr": [round(float(value), 4) for value in fpr[:: max(1, len(fpr) // 40)]],
                "tpr": [round(float(value), 4) for value in tpr[:: max(1, len(fpr) // 40)]],
                "auc": round(float(auc(fpr, tpr)), 4),
            }
            precision, recall, _ = precision_recall_curve(y_true, y_score)
            pr[name] = {
                "recall": [round(float(value), 4) for value in recall[:: max(1, len(recall) // 40)]],
                "precision": [round(float(value), 4) for value in precision[:: max(1, len(precision) // 40)]],
                "ap": round(float(average_precision_score(y_true, y_score)), 4),
            }
    confidences = np.array([row.confidence for row in predictions])
    if len(confidences) > 5:
        edges = np.linspace(0, 1, 6)
        for index in range(len(edges) - 1):
            mask = (confidences >= edges[index]) & (confidences < edges[index + 1] if index < 4 else confidences <= 1.0)
            if mask.sum() == 0:
                continue
            calibration_bins.append(
                {
                    "range": f"{edges[index]:.2f}–{edges[index + 1]:.2f}",
                    "predicted": round(float(confidences[mask].mean()), 4),
                    "observed": round(float(np.mean([row.correct for row, keep in zip(predictions, mask) if keep])), 4),
                    "count": int(mask.sum()),
                }
            )
    return roc, pr, calibration_bins


def build_results(db: Session, experiment: MLExperiment) -> dict:
    rows = db.execute(
        select(MLEvalMetric).where(MLEvalMetric.experiment_id == experiment.id).order_by(MLEvalMetric.outer_fold)
    ).scalars().all()
    outer_rows = {
        row.fold_number: row
        for row in db.execute(
            select(MLOuterFold).where(MLOuterFold.experiment_id == experiment.id)
        ).scalars()
    }
    predictions = db.execute(
        select(MLPrediction).where(MLPrediction.experiment_id == experiment.id)
    ).scalars().all()
    trials = db.execute(
        select(MLTrial).where(MLTrial.experiment_id == experiment.id).order_by(MLTrial.outer_fold, MLTrial.trial_number)
    ).scalars().all()
    train_metrics = db.execute(
        select(MLTrainMetric).where(
            MLTrainMetric.experiment_id == experiment.id, MLTrainMetric.phase == "retrain"
        )
    ).scalars().all()
    checkpoints = db.execute(
        select(MLCheckpoint).where(MLCheckpoint.experiment_id == experiment.id).order_by(MLCheckpoint.outer_fold)
    ).scalars().all()
    explanations = db.execute(
        select(MLExplanation).where(MLExplanation.experiment_id == experiment.id)
    ).scalars().all()
    classes: list[str] = []
    for outer in outer_rows.values():
        if outer.class_labels:
            classes = list(outer.class_labels)
            break

    folds = []
    for row in rows:
        outer = outer_rows.get(row.outer_fold)
        folds.append(
            {
                "fold": row.outer_fold,
                "n_samples": row.n_samples,
                "metrics": _metric_row(row.metrics or {}),
                "confusion": (outer.confusion if outer else []) or [],
                "per_class": (outer.per_class if outer else {}) or {},
                "inner_score": outer.inner_score if outer else None,
                "inner_std": outer.inner_std if outer else None,
                "best_params": outer.best_params if outer else {},
                "duration_s": outer.duration_s if outer else None,
            }
        )
    aggregate = _aggregate(rows)

    # Matriz de confusión agregada y errores
    matrix = None
    if folds and folds[0]["confusion"]:
        size = len(folds[0]["confusion"])
        matrix = [[0] * size for _ in range(size)]
        for fold in folds:
            for i, line in enumerate(fold["confusion"]):
                for j, value in enumerate(line):
                    matrix[i][j] += int(value)

    false_positives = [
        {
            "uid": row.image_uid,
            "fold": row.outer_fold,
            "real": row.y_true,
            "predicted": row.y_pred,
            "confidence": row.confidence,
        }
        for row in predictions
        if not row.correct
    ]
    low_confidence = sorted(
        [
            {
                "uid": row.image_uid,
                "fold": row.outer_fold,
                "confidence": row.confidence,
                "real": row.y_true,
                "predicted": row.y_pred,
                "correct": row.correct,
            }
            for row in predictions
        ],
        key=lambda item: item["confidence"],
    )[:10]

    roc, pr, calibration = _curves(predictions, classes)

    learning = []
    for fold_number in sorted({row.outer_fold for row in train_metrics}):
        points = [
            {
                "epoch": row.epoch,
                "loss": row.loss,
                "accuracy": row.accuracy,
            }
            for row in train_metrics
            if row.outer_fold == fold_number and row.split == "train"
        ]
        learning.append({"fold": fold_number, "points": sorted(points, key=lambda item: item["epoch"])})

    optuna_series = []
    for fold_number in sorted({row.outer_fold for row in trials}):
        fold_trials = [row for row in trials if row.outer_fold == fold_number]
        points, best = [], None
        for row in fold_trials:
            if row.value is not None:
                best = row.value if best is None else max(best, row.value)
            points.append(
                {
                    "trial": row.trial_number + 1,
                    "value": row.value,
                    "best": best,
                    "duration_s": row.duration_s,
                    "state": row.state,
                }
            )
        optuna_series.append(
            {
                "fold": fold_number,
                "points": points,
                "best_value": round(float(best), 4) if best is not None else None,
                "trials": len(fold_trials),
            }
        )

    return {
        "experiment": {
            "id": experiment.id,
            "code": experiment.code,
            "name": experiment.name,
            "description": experiment.description,
            "model": experiment.model_code,
            "dataset_id": experiment.dataset_id,
            "status": experiment.status,
            "progress": experiment.progress,
            "stage_detail": experiment.stage_detail,
            "seed": experiment.seed,
            "duration_s": experiment.duration_s,
            "started_at": experiment.started_at.isoformat() if experiment.started_at else None,
            "finished_at": experiment.finished_at.isoformat() if experiment.finished_at else None,
            "error_message": experiment.error_message,
            "environment": experiment.environment,
            "config": experiment.config,
        },
        "classes": classes,
        "folds": folds,
        "aggregate": aggregate,
        "confusion": matrix,
        "curves": {"roc": roc, "pr": pr, "calibration": calibration},
        "learning": learning,
        "optuna": optuna_series,
        "trials": [
            {
                "fold": row.outer_fold,
                "trial": row.trial_number + 1,
                "value": row.value,
                "state": row.state,
                "params": row.params,
                "duration_s": row.duration_s,
            }
            for row in trials
        ],
        "checkpoints": [
            {
                "fold": row.outer_fold,
                "epoch": row.epoch,
                "size_bytes": row.size_bytes,
                "sha256": row.sha256,
                "path": row.path,
            }
            for row in checkpoints
        ],
        "errors": {
            "false_positives": false_positives[:10],
            "low_confidence": low_confidence,
            "total_errors": len(false_positives),
            "total_predictions": len(predictions),
        },
        "explanations": len(explanations),
        "interpretations": interpretations(experiment, folds, aggregate, classes, predictions, trials),
    }


def interpretations(
    experiment: MLExperiment,
    folds: list[dict],
    aggregate: dict,
    classes: list[str],
    predictions: list[MLPrediction],
    trials: list[MLTrial],
) -> list[dict]:
    """Conclusiones generadas solo con los números calculados."""
    if not folds:
        return []
    items: list[dict] = []
    f1_values = [fold["metrics"]["f1_macro"] for fold in folds if fold["metrics"]["f1_macro"] is not None]
    if f1_values:
        best = max(folds, key=lambda fold: fold["metrics"]["f1_macro"] or 0)
        worst = min(folds, key=lambda fold: fold["metrics"]["f1_macro"] or 1)
        mean = aggregate["f1_macro"]["mean"]
        std = aggregate["f1_macro"]["std"]
        items.append(
            {
                "id": "I1",
                "title": "Rendimiento externo y estabilidad",
                "text": (
                    f"El F1 macro externo medio fue {mean:.4f} con desviación estándar {std:.4f} "
                    f"entre los {len(f1_values)} folds. El mejor fold fue el {best['fold']} "
                    f"({best['metrics']['f1_macro']:.4f}) y el peor el {worst['fold']} "
                    f"({worst['metrics']['f1_macro']:.4f}). "
                    + (
                        "La dispersión es alta: el rendimiento depende notablemente de la partición, "
                        "por lo que no conviene presentar un único valor como resultado del modelo."
                        if std > 0.1
                        else "La dispersión entre folds es moderada, lo que sugiere un comportamiento "
                        "razonablemente estable en distintas particiones."
                    )
                ),
                "evidence": {"f1_macro_mean": mean, "f1_macro_std": std},
            }
        )
    acc = aggregate.get("accuracy", {})
    if acc.get("mean") is not None and f1_values:
        gap = acc["mean"] - mean
        items.append(
            {
                "id": "I2",
                "title": "Accuracy frente a F1 macro",
                "text": (
                    f"La accuracy media ({acc['mean']:.4f}) y el F1 macro ({mean:.4f}) difieren en "
                    f"{abs(gap):.4f}. "
                    + (
                        "La accuracy es mayor porque las clases mayoritarias pesan más: conviene mirar "
                        "el F1 macro y la balanced accuracy para evaluar el efecto del desbalance."
                        if gap > 0.02
                        else "Ambas métricas coinciden, lo que indica clases razonablemente equilibradas "
                        "en estos folds."
                    )
                ),
                "evidence": {"accuracy": acc["mean"], "f1_macro": mean},
            }
        )
    if classes and predictions:
        per_class_f1: dict[str, list[float]] = {}
        for fold in folds:
            per_class = fold.get("per_class") or {}
            labels = per_class.get("labels") or []
            f1_list = per_class.get("f1") or []
            for index, name in enumerate(labels):
                if index < len(f1_list):
                    per_class_f1.setdefault(name, []).append(float(f1_list[index]))
        if per_class_f1:
            weakest = min(per_class_f1.items(), key=lambda item: np.mean(item[1]))
            items.append(
                {
                    "id": "I3",
                    "title": "Clase con menor rendimiento",
                    "text": (
                        f"La clase «{weakest[0]}» obtiene el F1 medio más bajo "
                        f"({np.mean(weakest[1]):.4f} ± {np.std(weakest[1], ddof=1) if len(weakest[1]) > 1 else 0:.4f}). "
                        "Si esa clase es relevante para el objetivo, conviene revisar su número de muestras "
                        "y la separabilidad visual de sus ejemplos."
                    ),
                    "evidence": {"class": weakest[0], "f1_mean": round(float(np.mean(weakest[1])), 4)},
                }
            )
        errors = [row for row in predictions if not row.correct]
        if errors:
            pairs: dict[tuple[str, str], int] = {}
            for row in errors:
                pairs[(row.y_true, row.y_pred)] = pairs.get((row.y_true, row.y_pred), 0) + 1
            (real, predicted), count = max(pairs.items(), key=lambda item: item[1])
            items.append(
                {
                    "id": "I4",
                    "title": "Confusión más frecuente",
                    "text": (
                        f"El error más repetido es clasificar «{real}» como «{predicted}» "
                        f"({count} de {len(errors)} errores). Esa confusión es el punto de partida "
                        "para revisar etiquetas o ampliar ejemplos de ambas clases."
                    ),
                    "evidence": {"real": real, "predicted": predicted, "count": count},
                }
            )
        confidence = np.array([row.confidence for row in predictions]) if predictions else np.array([])
        if confidence.size:
            low = float(np.mean(confidence < 0.6))
            items.append(
                {
                    "id": "I5",
                    "title": "Confianza de las predicciones",
                    "text": (
                        f"El {low * 100:.1f} % de las predicciones externas tienen confianza inferior a 0,6 "
                        f"(confianza media {confidence.mean():.3f}). "
                        + (
                            "Una proporción alta de predicciones poco confiables indica que el modelo no "
                            "separa bien algunas clases."
                            if low > 0.3
                            else "La mayoría de las predicciones son confiadas, aunque la confianza no "
                            "garantiza que sean correctas."
                        )
                    ),
                    "evidence": {"low_confidence_share": round(low, 4), "mean_confidence": round(float(confidence.mean()), 4)},
                }
            )
    if trials:
        completed = [row for row in trials if row.state == "complete" and row.value is not None]
        if completed:
            values = [row.value for row in completed]
            items.append(
                {
                    "id": "I6",
                    "title": "Comportamiento de la optimización",
                    "text": (
                        f"Se ejecutaron {len(trials)} trials en {len({row.outer_fold for row in trials})} folds. "
                        f"El mejor valor interno fue {max(values):.4f} y el peor {min(values):.4f} "
                        f"(amplitud {max(values) - min(values):.4f}). "
                        + (
                            "Una amplitud grande indica que la elección de hiperparámetros afecta mucho al "
                            "resultado; un rango estrecho sugiere que el modelo es poco sensible a ellos."
                            if (max(values) - min(values)) > 0.1
                            else "La amplitud es pequeña: las configuraciones probadas producen resultados similares."
                        )
                    ),
                    "evidence": {"trials": len(trials), "best": round(max(values), 4), "worst": round(min(values), 4)},
                }
            )
    return items


def comparison(db: Session, experiment_ids: list[int]) -> dict:
    """Tabla comparativa construida solo con métricas externas agregadas."""
    rows = db.execute(
        select(MLExperiment).where(MLExperiment.id.in_(experiment_ids))
    ).scalars().all()
    models = {row.id: row.name for row in db.execute(select(MLModel)).scalars()}
    items = []
    for experiment in sorted(rows, key=lambda item: item.id):
        aggregate = (experiment.metrics_agg or {}).get("metrics") or {}
        f1 = aggregate.get("f1_macro") or {}
        items.append(
            {
                "id": experiment.id,
                "code": experiment.code,
                "name": experiment.name,
                "model": experiment.model_code,
                "model_name": models.get(experiment.model_id, experiment.model_code),
                "dataset_id": experiment.dataset_id,
                "status": experiment.status,
                "status_label": experiment.status,
                "f1_macro": f1.get("mean"),
                "f1_macro_std": f1.get("std"),
                "accuracy": (aggregate.get("accuracy") or {}).get("mean"),
                "balanced_accuracy": (aggregate.get("balanced_accuracy") or {}).get("mean"),
                "precision_macro": (aggregate.get("precision_macro") or {}).get("mean"),
                "recall_macro": (aggregate.get("recall_macro") or {}).get("mean"),
                "roc_auc_ovr": (aggregate.get("roc_auc_ovr") or {}).get("mean"),
                "folds": len((experiment.metrics_agg or {}).get("folds") or []),
                "duration_s": experiment.duration_s,
                "created_at": experiment.created_at.isoformat() if experiment.created_at else None,
            }
        )
    completed = [item for item in items if item["f1_macro"] is not None]
    conclusion = ""
    if len(completed) >= 2:
        best = max(completed, key=lambda item: item["f1_macro"])
        conclusion = (
            f"«{best['name']}» ({best['model']}) obtiene el F1 macro externo medio más alto "
            f"({best['f1_macro']:.4f} ± {best['f1_macro_std'] or 0:.4f}). "
            "La comparación usa exclusivamente los resultados de evaluación externa; con cinco folds "
            "por modelo no se aplican pruebas de significancia entre modelos."
        )
    elif len(completed) == 1:
        conclusion = (
            "Solo hay un experimento con resultados externos: no es posible comparar arquitecturas todavía."
        )
    return {
        "items": items,
        "conclusion": conclusion,
        "note": (
            "Cada fila resume la media de los cinco folds externos de su experimento. "
            "Las columnas vacías corresponden a métricas no calculables en ese experimento."
        ),
    }
