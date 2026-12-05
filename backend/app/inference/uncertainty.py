"""Cuantificación de la incertidumbre de una predicción individual.

Se calculan la entropía predictiva, el margen entre las dos clases principales, la variabilidad
con Monte Carlo Dropout (si el modelo tiene capas de dropout) y un conjunto de predicción
conformal a partir de un conjunto de calibración independiente.
"""
from __future__ import annotations

import numpy as np
import torch
from torch import nn


def entropy(probabilities: np.ndarray) -> float:
    values = np.asarray(probabilities, dtype=np.float64)
    values = values[values > 0]
    if values.size == 0:
        return 0.0
    return float(-(values * np.log(values)).sum())


def normalized_entropy(probabilities: np.ndarray) -> float:
    classes = len(probabilities)
    if classes <= 1:
        return 0.0
    return float(entropy(probabilities) / np.log(classes))


def margin(probabilities: np.ndarray) -> float:
    ordered = np.sort(np.asarray(probabilities, dtype=np.float64))[::-1]
    if len(ordered) < 2:
        return float(ordered[0]) if len(ordered) else 0.0
    return float(ordered[0] - ordered[1])


def _has_dropout(model: nn.Module) -> bool:
    return any(isinstance(module, nn.modules.dropout._DropoutNd) for module in model.modules())


def enable_dropout(model: nn.Module) -> list[nn.Module]:
    """Activa solo las capas de dropout, dejando el resto en modo evaluación."""
    enabled = []
    for module in model.modules():
        if isinstance(module, nn.modules.dropout._DropoutNd):
            module.train()
            enabled.append(module)
    return enabled


def mc_dropout(model: nn.Module, tensor: torch.Tensor, passes: int = 20, seed: int = 42) -> dict:
    """Media y desviación de las probabilidades con dropout activo."""
    if not _has_dropout(model):
        return {"available": False, "samples": 0, "note": "El modelo no tiene capas de dropout: no se aplica MC Dropout."}
    torch.manual_seed(seed)
    was_training = model.training
    enabled = enable_dropout(model)
    samples = []
    try:
        with torch.no_grad():
            for _ in range(passes):
                probabilities = torch.softmax(model(tensor), dim=1)[0].cpu().numpy()
                samples.append(probabilities)
    finally:
        for module in enabled:
            module.eval()
        model.train(was_training)
    stacked = np.stack(samples)
    mean = stacked.mean(axis=0)
    std = stacked.std(axis=0)
    return {
        "available": True,
        "samples": passes,
        "mean": [round(float(value), 4) for value in mean],
        "std": [round(float(value), 4) for value in std],
        "mean_probability": round(float(mean.max()), 4),
        "std_max": round(float(std.max()), 4),
        "mean_std": round(float(std.mean()), 4),
        "note": (
            "MC Dropout con {passes} pasadas. La desviación mide la variabilidad de la predicción "
            "ante la desactivación aleatoria de neuronas; un valor alto indica mayor incertidumbre."
        ).format(passes=passes),
    }


def conformal_quantile(calibration_probabilities: np.ndarray, calibration_labels: np.ndarray,
                       alpha: float = 0.1) -> dict:
    """Cuantil conformal para construir conjuntos de predicción con cobertura 1 − α."""
    if len(calibration_labels) == 0:
        return {"available": False, "note": "Sin conjunto de calibración: no se calcula el conjunto conformal."}
    true_probability = calibration_probabilities[np.arange(len(calibration_labels)), calibration_labels]
    scores = 1.0 - true_probability
    level = min(1.0, np.ceil((len(scores) + 1) * (1 - alpha)) / len(scores))
    quantile = float(np.quantile(scores, level, method="higher"))
    return {
        "available": True,
        "alpha": alpha,
        "quantile": round(quantile, 4),
        "calibration_size": int(len(scores)),
        "coverage_target": round(1 - alpha, 2),
        "note": (
            "Conjunto conformal: se incluyen las clases con probabilidad ≥ 1 − q. El cuantil se "
            "obtiene de un conjunto de calibración independiente."
        ),
    }


def conformal_set(probabilities: np.ndarray, classes: list[str], quantile: float) -> list[str]:
    threshold = 1.0 - quantile
    return [name for name, probability in zip(classes, probabilities) if probability >= threshold]


def summarize(probabilities: np.ndarray, classes: list[str], mc: dict | None = None,
              conformal: dict | None = None) -> dict:
    values = np.asarray(probabilities, dtype=np.float64)
    ordered = np.argsort(values)[::-1]
    top = ordered[0]
    high = bool(normalized_entropy(values) > 0.5 or margin(values) < 0.15)
    result = {
        "entropy": round(entropy(values), 4),
        "normalized_entropy": round(normalized_entropy(values), 4),
        "margin": round(margin(values), 4),
        "top_class": classes[top] if top < len(classes) else str(top),
        "top_probability": round(float(values[top]), 4),
        "high_uncertainty": high,
        "notes": (
            "Umbral de incertidumbre elevada: entropía normalizada > 0,5 o margen < 0,15. "
            "Es un criterio operativo configurable, no una probabilidad de error."
        ),
    }
    if mc and mc.get("available"):
        result["mc_samples"] = mc["samples"]
        result["mc_std"] = mc["std_max"]
        result["mc_mean_probability"] = mc["mean_probability"]
        if mc["std_max"] > 0.10:
            result["high_uncertainty"] = True
    if conformal and conformal.get("available"):
        result["conformal_set"] = conformal_set(values, classes, conformal["quantile"])
        result["conformal_alpha"] = conformal["alpha"]
        result["conformal_quantile"] = conformal["quantile"]
    return result
