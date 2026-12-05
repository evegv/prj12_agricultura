"""Monitoreo de deriva (drift) de la Fase 6.

Compara la distribución de las predicciones de dos periodos con PSI, Kolmogorov-Smirnov y
divergencia de Jensen-Shannon. Se usa como indicador de degradación potencial, no como prueba de
validez del modelo.
"""
from __future__ import annotations

import numpy as np
from scipy import stats


def psi(reference: np.ndarray, current: np.ndarray, bins: int = 10) -> float:
    reference = np.asarray(reference, dtype=float)
    current = np.asarray(current, dtype=float)
    if reference.size == 0 or current.size == 0:
        return 0.0
    edges = np.quantile(reference, np.linspace(0, 1, bins + 1))
    edges[0], edges[-1] = -np.inf, np.inf
    reference_counts = np.histogram(reference, bins=edges)[0] / reference.size
    current_counts = np.histogram(current, bins=edges)[0] / current.size
    reference_counts = np.clip(reference_counts, 1e-6, None)
    current_counts = np.clip(current_counts, 1e-6, None)
    return float(np.sum((current_counts - reference_counts) * np.log(current_counts / reference_counts)))


def ks_test(reference: np.ndarray, current: np.ndarray) -> dict:
    if len(reference) < 5 or len(current) < 5:
        return {"statistic": None, "p_value": None, "note": "Muestra insuficiente para KS."}
    result = stats.ks_2samp(reference, current)
    return {
        "statistic": round(float(result.statistic), 4),
        "p_value": round(float(result.pvalue), 4),
        "note": "KS compara las funciones de distribución acumuladas de ambos periodos.",
    }


def jensen_shannon(reference: np.ndarray, current: np.ndarray, bins: int = 20) -> float:
    reference = np.asarray(reference, dtype=float)
    current = np.asarray(current, dtype=float)
    if reference.size == 0 or current.size == 0:
        return 0.0
    edges = np.linspace(0, 1, bins + 1)
    first = np.histogram(reference, bins=edges)[0] + 1e-9
    second = np.histogram(current, bins=edges)[0] + 1e-9
    first = first / first.sum()
    second = second / second.sum()
    middle = 0.5 * (first + second)
    return float(0.5 * stats.entropy(first, middle) + 0.5 * stats.entropy(second, middle))


def class_distribution_drift(reference_classes: list[str], current_classes: list[str]) -> dict:
    reference = {name: reference_classes.count(name) / max(1, len(reference_classes)) for name in set(reference_classes)}
    current = {name: current_classes.count(name) / max(1, len(current_classes)) for name in set(current_classes)}
    names = sorted(set(reference) | set(current))
    rows = []
    for name in names:
        before = reference.get(name, 0.0)
        after = current.get(name, 0.0)
        rows.append({
            "class_name": name,
            "reference_share": round(before, 4),
            "current_share": round(after, 4),
            "delta": round(after - before, 4),
        })
    shift = sum(abs(row["delta"]) for row in rows) / 2 if rows else 0.0
    return {
        "rows": rows,
        "total_variation": round(float(shift), 4),
        "note": "La variación total mide la mitad de la suma de las diferencias absolutas por clase.",
    }


def compare(reference_scores: np.ndarray, current_scores: np.ndarray,
            reference_classes: list[str] | None = None, current_classes: list[str] | None = None) -> dict:
    reference_scores = np.asarray(reference_scores, dtype=float)
    current_scores = np.asarray(current_scores, dtype=float)
    psi_value = psi(reference_scores, current_scores)
    if psi_value < 0.10:
        reading = "Sin deriva apreciable (PSI < 0,10)."
    elif psi_value < 0.25:
        reading = "Deriva moderada (0,10 ≤ PSI < 0,25): conviene vigilar el periodo."
    else:
        reading = "Deriva significativa (PSI ≥ 0,25): revisar la calidad y la representatividad de los datos."
    result = {
        "psi": round(psi_value, 4),
        "ks": ks_test(reference_scores, current_scores),
        "jensen_shannon": round(jensen_shannon(reference_scores, current_scores), 4),
        "reference_size": int(reference_scores.size),
        "current_size": int(current_scores.size),
        "reading": reading,
        "note": (
            "La deriva describe cambios en la distribución de entrada o de las predicciones; no "
            "demuestra por sí sola una pérdida de rendimiento."
        ),
    }
    if reference_classes and current_classes:
        result["classes"] = class_distribution_drift(reference_classes, current_classes)
    return result
