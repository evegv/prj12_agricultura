"""Cálculo de métricas de evaluación externa.

Se calculan diez métricas sobre la predicción agregada del fold externo; las de
clase se obtienen con promedio macro para no ocultar el efecto de las clases
minoritarias. ROC-AUC y PR-AUC usan estrategia one-vs-rest y devuelven ``None``
cuando no son calculables (por ejemplo, si falta una clase en el fold).
"""
from __future__ import annotations

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
    precision_score,
    recall_score,
    roc_auc_score,
)

METRIC_LABELS: dict[str, str] = {
    "accuracy": "Accuracy",
    "precision_macro": "Precision macro",
    "recall_macro": "Recall macro",
    "f1_macro": "F1 macro",
    "f1_weighted": "F1 weighted",
    "balanced_accuracy": "Balanced accuracy",
    "roc_auc_ovr": "ROC-AUC (OvR)",
    "pr_auc": "PR-AUC",
    "sensitivity": "Sensibilidad",
    "specificity": "Especificidad",
}

#: Métricas que se agregan con media ± desviación entre los cinco folds.
AGGREGATED_METRICS: tuple[str, ...] = tuple(METRIC_LABELS)


def compute_metrics(
    y_true: list[int],
    y_pred: list[int],
    proba: np.ndarray | None,
    classes: list[str],
) -> dict:
    n_classes = len(classes)
    y_true_array = np.asarray(y_true)
    y_pred_array = np.asarray(y_pred)
    labels = list(range(n_classes))

    metrics: dict[str, float | None] = {}
    metrics["accuracy"] = float(accuracy_score(y_true_array, y_pred_array))
    metrics["precision_macro"] = float(
        precision_score(y_true_array, y_pred_array, labels=labels, average="macro", zero_division=0)
    )
    metrics["recall_macro"] = float(
        recall_score(y_true_array, y_pred_array, labels=labels, average="macro", zero_division=0)
    )
    metrics["f1_macro"] = float(
        f1_score(y_true_array, y_pred_array, labels=labels, average="macro", zero_division=0)
    )
    metrics["f1_weighted"] = float(
        f1_score(y_true_array, y_pred_array, labels=labels, average="weighted", zero_division=0)
    )
    present = np.unique(y_true_array)
    metrics["balanced_accuracy"] = (
        float(balanced_accuracy_score(y_true_array, y_pred_array)) if len(present) > 1 else 0.0
    )
    metrics["sensitivity"] = metrics["recall_macro"]

    matrix = confusion_matrix(y_true_array, y_pred_array, labels=labels)
    specificities = []
    for index in range(n_classes):
        tp = matrix[index, index]
        fn = matrix[index, :].sum() - tp
        fp = matrix[:, index].sum() - tp
        tn = matrix.sum() - tp - fn - fp
        specificities.append(float(tn / (tn + fp)) if (tn + fp) else 0.0)
    metrics["specificity"] = float(np.mean(specificities)) if specificities else 0.0

    metrics["roc_auc_ovr"] = None
    metrics["pr_auc"] = None
    if proba is not None and len(present) > 1 and n_classes > 1:
        try:
            metrics["roc_auc_ovr"] = float(
                roc_auc_score(y_true_array, proba, multi_class="ovr", average="macro", labels=labels)
            )
        except ValueError:
            metrics["roc_auc_ovr"] = None
        try:
            scores = []
            for index in range(n_classes):
                binary = (y_true_array == index).astype(int)
                if binary.sum() == 0 or binary.sum() == len(binary):
                    continue
                scores.append(average_precision_score(binary, proba[:, index]))
            metrics["pr_auc"] = float(np.mean(scores)) if scores else None
        except ValueError:
            metrics["pr_auc"] = None

    precision, recall, f1, support = precision_recall_fscore_support(
        y_true_array, y_pred_array, labels=labels, zero_division=0
    )
    per_class = {
        "labels": classes,
        "precision": [round(float(value), 4) for value in precision],
        "recall": [round(float(value), 4) for value in recall],
        "f1": [round(float(value), 4) for value in f1],
        "support": [int(value) for value in support],
    }
    return {
        "metrics": {key: (round(value, 4) if isinstance(value, float) else value) for key, value in metrics.items()},
        "confusion": matrix.tolist(),
        "per_class": per_class,
    }


def objective_value(metrics: dict, objective: str) -> float:
    value = metrics.get(objective)
    if value is None:
        # Sin probabilidades no hay ROC-AUC: se recurre a F1 macro para no invalidar el trial.
        value = metrics.get("f1_macro", 0.0)
    return float(value)


def aggregate(fold_metrics: list[dict]) -> dict:
    """Media, desviación, mínimo y máximo de cada métrica entre los folds externos."""
    result: dict[str, dict] = {}
    for metric in AGGREGATED_METRICS:
        values = [fold.get(metric) for fold in fold_metrics if fold.get(metric) is not None]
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
        }
    return result
