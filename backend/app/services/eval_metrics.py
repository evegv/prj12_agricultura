"""Motor de métricas de la Fase 3.

Calcula, a partir de las predicciones externas congeladas, el bloque completo de
métricas, las métricas por clase, la matriz de confusión (absoluta y normalizada) y
las curvas ROC y Precision-Recall por clase.

Se distinguen dos ámbitos, que no deben mezclarse:

* ``pooled``: métricas calculadas sobre **todas las predicciones externas
  concatenadas** (una fila por imagen, sin repetir);
* ``fold``: métricas calculadas dentro de cada fold externo, que después se resumen
  como media ± desviación para medir la variabilidad entre particiones.
"""
from __future__ import annotations

from collections import OrderedDict

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    cohen_kappa_score,
    confusion_matrix,
    f1_score,
    log_loss,
    matthews_corrcoef,
    precision_recall_fscore_support,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)

#: Métricas principales (las que la interfaz muestra y compara).
CORE_METRICS: tuple[str, ...] = (
    "accuracy",
    "precision_macro",
    "recall_macro",
    "f1_macro",
    "f1_weighted",
    "balanced_accuracy",
    "specificity",
    "roc_auc_ovr",
    "pr_auc_macro",
)

#: Bloque completo que se persiste por modelo y ámbito.
ALL_METRICS: tuple[str, ...] = (
    "accuracy",
    "precision_macro",
    "recall_macro",
    "f1_macro",
    "precision_weighted",
    "recall_weighted",
    "f1_weighted",
    "f1_micro",
    "balanced_accuracy",
    "specificity",
    "sensitivity",
    "roc_auc_ovr",
    "roc_auc_weighted",
    "pr_auc_macro",
    "pr_auc_weighted",
    "kappa",
    "mcc",
    "log_loss",
    "brier",
)

METRIC_LABELS: dict[str, str] = {
    "accuracy": "Accuracy",
    "precision_macro": "Precisión macro",
    "recall_macro": "Recall macro",
    "f1_macro": "F1 macro",
    "precision_weighted": "Precisión ponderada",
    "recall_weighted": "Recall ponderado",
    "f1_weighted": "F1 ponderado",
    "f1_micro": "F1 micro",
    "balanced_accuracy": "Balanced accuracy",
    "specificity": "Especificidad",
    "sensitivity": "Sensibilidad",
    "roc_auc_ovr": "ROC-AUC (OvR)",
    "roc_auc_weighted": "ROC-AUC ponderado",
    "pr_auc_macro": "PR-AUC macro",
    "pr_auc_weighted": "PR-AUC ponderado",
    "kappa": "Cohen's kappa",
    "mcc": "MCC",
    "log_loss": "Log loss",
    "brier": "Brier score",
}

#: Métricas donde un valor menor es mejor.
LOWER_IS_BETTER: frozenset[str] = frozenset({"log_loss", "brier"})


def _safe(value, digits: int = 4):
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if np.isnan(number) or np.isinf(number):
        return None
    return round(number, digits)


def compute_block(y_true: list[str], y_pred: list[str], proba: np.ndarray, classes: list[str]) -> dict:
    """Métricas completas + por clase + matriz de confusión."""
    labels = list(range(len(classes)))
    index = {name: position for position, name in enumerate(classes)}
    y_true_idx = np.array([index.get(value, -1) for value in y_true])
    y_pred_idx = np.array([index.get(value, -1) for value in y_pred])
    mask = (y_true_idx >= 0) & (y_pred_idx >= 0)
    y_true_idx, y_pred_idx = y_true_idx[mask], y_pred_idx[mask]
    probabilities = proba[mask] if proba is not None else None

    metrics: dict[str, float | None] = {}
    if len(y_true_idx) == 0:
        return {"metrics": {key: None for key in ALL_METRICS}, "per_class": [], "confusion": [], "normalized": [], "n": 0}

    metrics["accuracy"] = accuracy_score(y_true_idx, y_pred_idx)
    metrics["precision_macro"] = precision_score(y_true_idx, y_pred_idx, labels=labels, average="macro", zero_division=0)
    metrics["recall_macro"] = recall_score(y_true_idx, y_pred_idx, labels=labels, average="macro", zero_division=0)
    metrics["f1_macro"] = f1_score(y_true_idx, y_pred_idx, labels=labels, average="macro", zero_division=0)
    metrics["precision_weighted"] = precision_score(y_true_idx, y_pred_idx, labels=labels, average="weighted", zero_division=0)
    metrics["recall_weighted"] = recall_score(y_true_idx, y_pred_idx, labels=labels, average="weighted", zero_division=0)
    metrics["f1_weighted"] = f1_score(y_true_idx, y_pred_idx, labels=labels, average="weighted", zero_division=0)
    metrics["f1_micro"] = f1_score(y_true_idx, y_pred_idx, labels=labels, average="micro", zero_division=0)
    present = np.unique(y_true_idx)
    metrics["balanced_accuracy"] = (
        balanced_accuracy_score(y_true_idx, y_pred_idx) if len(present) > 1 else 0.0
    )
    metrics["sensitivity"] = metrics["recall_macro"]
    metrics["kappa"] = cohen_kappa_score(y_true_idx, y_pred_idx, labels=labels) if len(present) > 1 else None
    metrics["mcc"] = matthews_corrcoef(y_true_idx, y_pred_idx) if len(present) > 1 else None

    matrix = confusion_matrix(y_true_idx, y_pred_idx, labels=labels)
    specificities = []
    for position in range(len(classes)):
        tp = matrix[position, position]
        fn = matrix[position, :].sum() - tp
        fp = matrix[:, position].sum() - tp
        tn = matrix.sum() - tp - fn - fp
        specificities.append(float(tn / (tn + fp)) if (tn + fp) else 0.0)
    metrics["specificity"] = float(np.mean(specificities)) if specificities else 0.0

    metrics["roc_auc_ovr"] = None
    metrics["roc_auc_weighted"] = None
    metrics["pr_auc_macro"] = None
    metrics["pr_auc_weighted"] = None
    metrics["log_loss"] = None
    metrics["brier"] = None
    if probabilities is not None and probabilities.shape[1] == len(classes) and len(present) > 1:
        try:
            metrics["roc_auc_ovr"] = roc_auc_score(
                y_true_idx, probabilities, multi_class="ovr", average="macro", labels=labels
            )
            support = np.array([(y_true_idx == position).sum() for position in range(len(classes))], dtype=float)
            weights = support / support.sum() if support.sum() else None
            per_class_auc = []
            for position in range(len(classes)):
                binary = (y_true_idx == position).astype(int)
                if binary.sum() in (0, len(binary)):
                    per_class_auc.append(np.nan)
                    continue
                per_class_auc.append(roc_auc_score(binary, probabilities[:, position]))
            per_class_auc = np.array(per_class_auc, dtype=float)
            if weights is not None and not np.isnan(per_class_auc).all():
                valid = ~np.isnan(per_class_auc)
                metrics["roc_auc_weighted"] = float((per_class_auc[valid] * weights[valid]).sum() / weights[valid].sum())
        except ValueError:
            metrics["roc_auc_ovr"] = None
        try:
            aps, supports = [], []
            for position in range(len(classes)):
                binary = (y_true_idx == position).astype(int)
                if binary.sum() in (0, len(binary)):
                    continue
                aps.append(average_precision_score(binary, probabilities[:, position]))
                supports.append(binary.sum())
            if aps:
                metrics["pr_auc_macro"] = float(np.mean(aps))
                supports = np.array(supports, dtype=float)
                metrics["pr_auc_weighted"] = float(np.average(aps, weights=supports))
        except ValueError:
            metrics["pr_auc_macro"] = None
        try:
            metrics["log_loss"] = log_loss(y_true_idx, probabilities, labels=labels)
        except ValueError:
            metrics["log_loss"] = None
        one_hot = np.zeros_like(probabilities)
        one_hot[np.arange(len(y_true_idx)), y_true_idx] = 1.0
        metrics["brier"] = float(np.mean(np.sum((probabilities - one_hot) ** 2, axis=1)))

    precision, recall, f1, support = precision_recall_fscore_support(
        y_true_idx, y_pred_idx, labels=labels, zero_division=0
    )
    per_class = []
    for position, name in enumerate(classes):
        tp = matrix[position, position]
        fn = matrix[position, :].sum() - tp
        fp = matrix[:, position].sum() - tp
        tn = matrix.sum() - tp - fn - fp
        per_class.append(
            {
                "class_name": name,
                "precision": _safe(precision[position]),
                "recall": _safe(recall[position]),
                "f1": _safe(f1[position]),
                "support": int(support[position]),
                "specificity": _safe(tn / (tn + fp)) if (tn + fp) else 0.0,
            }
        )

    row_totals = matrix.sum(axis=1, keepdims=True)
    normalized = np.divide(matrix, row_totals, out=np.zeros_like(matrix, dtype=float), where=row_totals > 0)
    totals = {
        "n": int(matrix.sum()),
        "correct": int(np.trace(matrix)),
        "errors": int(matrix.sum() - np.trace(matrix)),
        "per_class": {
            name: {
                "tp": int(matrix[position, position]),
                "fp": int(matrix[:, position].sum() - matrix[position, position]),
                "fn": int(matrix[position, :].sum() - matrix[position, position]),
            }
            for position, name in enumerate(classes)
        },
    }
    return {
        "metrics": {key: _safe(metrics.get(key)) for key in ALL_METRICS},
        "per_class": per_class,
        "confusion": matrix.tolist(),
        "normalized": [[round(float(value), 4) for value in row] for row in normalized],
        "totals": totals,
        "n": int(matrix.sum()),
    }


def roc_curves(y_true: list[str], proba: np.ndarray, classes: list[str]) -> list[dict]:
    index = {name: position for position, name in enumerate(classes)}
    y_true_idx = np.array([index.get(value, -1) for value in y_true])
    curves = []
    for position, name in enumerate(classes):
        binary = (y_true_idx == position).astype(int)
        if binary.sum() in (0, len(binary)):
            continue
        fpr, tpr, thresholds = roc_curve(binary, proba[:, position])
        auc = float(np.trapezoid(tpr, fpr)) if hasattr(np, "trapezoid") else float(np.trapz(tpr, fpr))
        step = max(1, len(fpr) // 60)

        def _finite(value) -> float | None:
            # sklearn devuelve inf en el primer umbral; JSONB no admite Infinity.
            return round(float(value), 4) if np.isfinite(value) else None

        curves.append(
            {
                "class_name": name,
                "fpr": [round(float(value), 4) for value in fpr[::step]] + [1.0],
                "tpr": [round(float(value), 4) for value in tpr[::step]] + [1.0],
                "thresholds": [_finite(value) for value in thresholds[::step]] + [_finite(thresholds[-1])],
                "auc": round(auc, 4),
            }
        )
    return curves


def pr_curves(y_true: list[str], proba: np.ndarray, classes: list[str]) -> list[dict]:
    from sklearn.metrics import precision_recall_curve

    index = {name: position for position, name in enumerate(classes)}
    y_true_idx = np.array([index.get(value, -1) for value in y_true])
    curves = []
    for position, name in enumerate(classes):
        binary = (y_true_idx == position).astype(int)
        if binary.sum() in (0, len(binary)):
            continue
        precision, recall, _ = precision_recall_curve(binary, proba[:, position])
        ap = float(average_precision_score(binary, proba[:, position]))
        step = max(1, len(precision) // 60)
        curves.append(
            {
                "class_name": name,
                "precision": [round(float(value), 4) for value in precision[::step]],
                "recall": [round(float(value), 4) for value in recall[::step]],
                "ap": round(ap, 4),
                "baseline": round(float(binary.mean()), 4),
            }
        )
    return curves


def summarize_folds(fold_metrics: list[dict]) -> dict:
    """Media, desviación, mínimo, máximo y coeficiente de variación por métrica."""
    summary = {}
    for metric in ALL_METRICS:
        values = [fold.get(metric) for fold in fold_metrics if fold.get(metric) is not None]
        if not values:
            summary[metric] = {"mean": None, "std": None, "min": None, "max": None, "cv": None, "n": 0}
            continue
        array = np.asarray(values, dtype=float)
        mean = float(array.mean())
        std = float(array.std(ddof=1)) if len(array) > 1 else 0.0
        summary[metric] = {
            "mean": round(mean, 4),
            "std": round(std, 4),
            "min": round(float(array.min()), 4),
            "max": round(float(array.max()), 4),
            "cv": round(std / mean, 4) if mean else None,
            "n": int(len(array)),
        }
    return summary


def probabilities_matrix(predictions: list[dict], classes: list[str]) -> np.ndarray:
    """Matriz [n, clases] de probabilidades en el orden de ``classes``."""
    matrix = np.zeros((len(predictions), len(classes)))
    for row, prediction in enumerate(predictions):
        proba = prediction.get("proba") or {}
        for position, name in enumerate(classes):
            matrix[row, position] = float(proba.get(name, 0.0))
    total = matrix.sum(axis=1, keepdims=True)
    matrix = np.divide(matrix, total, out=np.full_like(matrix, 1 / max(1, len(classes))), where=total > 0)
    return matrix


def ordered_labels(predictions: list[dict]) -> list[str]:
    return sorted({prediction["y_true"] for prediction in predictions})


def grouped_by_fold(predictions: list[dict]) -> "OrderedDict[int, list[dict]]":
    grouped: OrderedDict[int, list[dict]] = OrderedDict()
    for prediction in sorted(predictions, key=lambda item: (item["fold"], item["image_uid"])):
        grouped.setdefault(prediction["fold"], []).append(prediction)
    return grouped
