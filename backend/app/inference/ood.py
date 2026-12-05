"""Detección de datos fuera de distribución (OOD).

Se usan las activaciones de la penúltima capa y la **distancia del coseno** al centroide del
conjunto de referencia (1 − similitud). Es una métrica acotada en [0, 2], estable ante
diferencias de escala de las activaciones y fácil de interpretar; la distancia de Mahalanobis
diagonal se conserva como indicador secundario, pero no se usa para decidir porque con
dimensiones casi constantes se dispara.

La alerta OOD **no** invalida la probabilidad del modelo, pero impide presentar la predicción
como confiable sin revisión.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import torch


def extract_embedding(model, tensor: torch.Tensor) -> np.ndarray:
    """Activa la salida del pooling global (penúltima capa) y devuelve el vector."""
    captured: dict[str, torch.Tensor] = {}

    def hook(_module, _inputs, output):
        captured["value"] = output.detach()

    target = None
    for name in ("avgpool", "global_pool", "pool"):
        candidate = getattr(model, name, None)
        if candidate is not None:
            target = candidate
            break
    if target is None:
        target = model
    handle = target.register_forward_hook(hook)
    try:
        with torch.no_grad():
            model(tensor)
    finally:
        handle.remove()
    value = captured.get("value")
    if value is None:
        raise ValueError("No se pudo extraer la activación para la detección OOD")
    return value.flatten().cpu().numpy().astype(np.float64)


def _normalize(matrix: np.ndarray) -> np.ndarray:
    """Normaliza cada vector a norma unitaria: elimina las diferencias de escala."""
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    return matrix / np.clip(norms, 1e-12, None)


def _standardized(matrix: np.ndarray, mean: np.ndarray, variance: np.ndarray) -> np.ndarray:
    """Z-scores por dimensión sobre vectores normalizados."""
    return (_normalize(matrix) - mean) / np.sqrt(variance)


def _rms_distance(matrix: np.ndarray, mean: np.ndarray, variance: np.ndarray) -> np.ndarray:
    """Raíz de la media de los z²: desviación media en desviaciones estándar."""
    z = _standardized(matrix, mean, variance)
    return np.sqrt(np.mean(z ** 2, axis=1))


def _mahalanobis_diagonal(matrix: np.ndarray, mean: np.ndarray, variance: np.ndarray) -> np.ndarray:
    z = _standardized(matrix, mean, variance)
    return np.sqrt((z ** 2).sum(axis=1))


def fit_reference(embeddings: np.ndarray, percentile: float = 95.0) -> dict:
    """Ajusta media, varianza y umbral sobre las activaciones normalizadas."""
    matrix = _normalize(np.asarray(embeddings, dtype=np.float64))
    center = matrix.mean(axis=0)
    variance = matrix.var(axis=0)
    floor = max(float(variance.mean()) * 0.05, 1e-6)
    variance = np.maximum(variance, floor)
    distances = _rms_distance(matrix, center, variance)
    threshold = float(np.percentile(distances, percentile))
    mahalanobis = _mahalanobis_diagonal(matrix, center, variance)
    return {
        "mean": center.tolist(),
        "variance": variance.tolist(),
        "threshold": round(threshold, 4),
        "percentile": percentile,
        "size": int(matrix.shape[0]),
        "dimension": int(matrix.shape[1]),
        "mean_distance": round(float(distances.mean()), 4),
        "max_distance": round(float(distances.max()), 4),
        "mahalanobis_mean": round(float(mahalanobis.mean()), 4),
        "mahalanobis_threshold": round(float(np.percentile(mahalanobis, percentile)), 4),
        "variance_floor": round(float(floor), 8),
        "method": "RMS del z-score de activaciones normalizadas",
    }


def score(embedding: np.ndarray, reference: dict) -> dict:
    center = np.asarray(reference["mean"], dtype=np.float64)
    variance = np.asarray(reference["variance"], dtype=np.float64)
    vector = np.asarray(embedding, dtype=np.float64)[None, :]
    distance = float(_rms_distance(vector, center, variance)[0])
    threshold = float(reference.get("threshold", 0.0))
    ratio = float(distance / threshold) if threshold > 0 else None
    is_ood = bool(distance > threshold)
    if ratio is None:
        note = "Sin umbral de referencia no se puede clasificar la entrada como OOD."
    elif is_ood:
        note = (
            f"La distancia estandarizada ({distance:.3f}) supera el umbral de referencia "
            f"({threshold:.3f}, percentil {reference.get('percentile', 95)}). La imagen difiere de la "
            "distribución de entrenamiento: la predicción no debe presentarse como confiable sin revisión."
        )
    else:
        note = (
            f"La distancia estandarizada ({distance:.3f}) está dentro del rango de referencia "
            f"(umbral {threshold:.3f}). No se detecta fuera de distribución."
        )
    mahalanobis = round(float(_mahalanobis_diagonal(vector, center, variance)[0]), 4)
    return {
        "distance": round(distance, 4),
        "threshold": round(threshold, 4),
        "ratio": round(ratio, 4) if ratio is not None else None,
        "is_ood": is_ood,
        "reference_size": int(reference.get("size", 0)),
        "mahalanobis": mahalanobis,
        "mahalanobis_threshold": reference.get("mahalanobis_threshold"),
        "method": "RMS del z-score de activaciones vs referencia",
        "note": note,
    }


def save_reference(reference: dict, path: Path) -> Path:
    import json

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(reference), encoding="utf-8")
    return path


def load_reference(path: Path) -> dict | None:
    import json

    if not Path(path).is_file():
        return None
    return json.loads(Path(path).read_text(encoding="utf-8"))
