"""Calibración de probabilidades para la Fase 6.

Métricas sobre un conjunto externo y **temperature scaling** ajustado en un subconjunto
independiente del de evaluación, tal como exige el enunciado: el calibrador nunca se ajusta
con el mismo conjunto con el que se informa.
"""
from __future__ import annotations

import numpy as np
from scipy import optimize


def _one_hot(labels: np.ndarray, classes: int) -> np.ndarray:
    matrix = np.zeros((len(labels), classes))
    matrix[np.arange(len(labels)), labels] = 1.0
    return matrix


def reliability_bins(probabilities: np.ndarray, labels: np.ndarray, bins: int = 10) -> list[dict]:
    """Diagrama de fiabilidad: confianza media frente a exactitud por intervalo."""
    confidence = probabilities.max(axis=1)
    predicted = probabilities.argmax(axis=1)
    correct = (predicted == labels).astype(float)
    edges = np.linspace(0.0, 1.0, bins + 1)
    rows = []
    for index in range(bins):
        lower, upper = edges[index], edges[index + 1]
        mask = (confidence >= lower) & (confidence < upper if index < bins - 1 else confidence <= upper)
        count = int(mask.sum())
        if count == 0:
            rows.append({"bin": index, "lower": round(float(lower), 2), "upper": round(float(upper), 2),
                         "count": 0, "confidence": None, "accuracy": None, "gap": None})
            continue
        mean_confidence = float(confidence[mask].mean())
        mean_accuracy = float(correct[mask].mean())
        rows.append({
            "bin": index, "lower": round(float(lower), 2), "upper": round(float(upper), 2),
            "count": count, "confidence": round(mean_confidence, 4),
            "accuracy": round(mean_accuracy, 4), "gap": round(abs(mean_confidence - mean_accuracy), 4),
        })
    return rows


def expected_calibration_error(probabilities: np.ndarray, labels: np.ndarray, bins: int = 10) -> dict:
    rows = reliability_bins(probabilities, labels, bins)
    total = sum(row["count"] for row in rows)
    if total == 0:
        return {"ece": None, "mce": None, "bins": rows, "n": 0}
    ece = sum(row["count"] / total * row["gap"] for row in rows if row["count"])
    mce = max((row["gap"] for row in rows if row["count"]), default=0.0)
    return {
        "ece": round(float(ece), 4),
        "mce": round(float(mce), 4),
        "bins": rows,
        "n": int(total),
        "interpretation": (
            "ECE es la diferencia media ponderada entre confianza y exactitud; MCE es la mayor "
            "diferencia observada en un intervalo. Valores menores indican mejor calibración."
        ),
    }


def brier_score(probabilities: np.ndarray, labels: np.ndarray) -> float:
    one_hot = _one_hot(labels, probabilities.shape[1])
    return float(np.mean(np.sum((probabilities - one_hot) ** 2, axis=1)))


def log_loss(probabilities: np.ndarray, labels: np.ndarray, epsilon: float = 1e-12) -> float:
    clipped = np.clip(probabilities, epsilon, 1.0)
    return float(-np.mean(np.log(clipped[np.arange(len(labels)), labels])))


def fit_temperature(logits: np.ndarray, labels: np.ndarray) -> float:
    """Ajusta una temperatura única minimizando la entropía cruzada.

    La temperatura se acota a [0,5; 3,0]: fuera de ese rango la recalibración produce
    probabilidades saturadas (0 o 1) que no representan incertidumbre real.
    """
    def objective(value: float) -> float:
        temperature = np.exp(value)
        scaled = _softmax(logits / temperature)
        return log_loss(scaled, labels)

    result = optimize.minimize_scalar(objective, bounds=(-0.69, 1.10), method="bounded")
    return float(np.clip(np.exp(result.x), 0.5, 3.0))


def _softmax(values: np.ndarray) -> np.ndarray:
    shifted = values - values.max(axis=1, keepdims=True)
    exponent = np.exp(shifted)
    return exponent / exponent.sum(axis=1, keepdims=True)


def apply_temperature(probabilities: np.ndarray, temperature: float) -> np.ndarray:
    """Recalibra a partir de probabilidades aplicando la temperatura sobre los logits."""
    clipped = np.clip(probabilities, 1e-12, 1.0)
    logits = np.log(clipped)
    return _softmax(logits / max(temperature, 1e-6))


def evaluate(probabilities: np.ndarray, labels: np.ndarray, logits: np.ndarray | None = None) -> dict:
    """Bloque completo de calibración con ajuste y validación separados por folds."""
    result = {
        "ece": expected_calibration_error(probabilities, labels),
        "brier": round(brier_score(probabilities, labels), 4),
        "log_loss": round(log_loss(probabilities, labels), 4),
        "n": int(len(labels)),
    }
    if logits is not None and len(labels) > 20:
        # Ajuste en folds impares, validación en pares: nunca el mismo conjunto.
        indices = np.arange(len(labels))
        fit_mask = indices % 2 == 1
        eval_mask = indices % 2 == 0
        if fit_mask.sum() >= 10 and eval_mask.sum() >= 10:
            temperature = fit_temperature(logits[fit_mask], labels[fit_mask])
            calibrated = apply_temperature(probabilities[eval_mask], temperature)
            raw_ece = expected_calibration_error(probabilities[eval_mask], labels[eval_mask])
            calibrated_ece = expected_calibration_error(calibrated, labels[eval_mask])
            result["temperature"] = round(temperature, 4)
            result["protocol"] = (
                "Temperature scaling ajustado en los folds impares y evaluado en los pares; "
                "el conjunto de evaluación informado no se usa para ajustar."
            )
            result["split"] = {
                "fit": int(fit_mask.sum()),
                "eval": int(eval_mask.sum()),
                "ece_raw": raw_ece["ece"],
                "ece_calibrated": calibrated_ece["ece"],
                "brier_raw": round(brier_score(probabilities[eval_mask], labels[eval_mask]), 4),
                "brier_calibrated": round(brier_score(calibrated, labels[eval_mask]), 4),
                "log_loss_calibrated": round(log_loss(calibrated, labels[eval_mask]), 4),
            }
    return result
