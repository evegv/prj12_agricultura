"""Máscaras del módulo XAI.

Tres tipos, deliberadamente separados para no confundir su significado:

* **atribución**: derivada del mapa Grad-CAM++ por umbralización, suavizado y limpieza
  morfológica. No es una segmentación semántica;
* **referencia**: anotación externa (humana o de una fuente confiable) importada por el
  usuario. Solo con ella se calculan IoU y Dice;
* **predicción**: máscara de un modelo de segmentación. No se inventa: si no existe el
  modelo, queda marcada como no disponible.

Toda la morfología se implementa con ``scipy.ndimage`` (no se asume OpenCV).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage


@dataclass
class MaskResult:
    mask: np.ndarray            # bool [H, W]
    threshold: float
    area_ratio: float
    components: int
    bbox: tuple[int, int, int, int] | None
    params: dict


def resize_map(grid: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    """Amplía un mapa de baja resolución al tamaño de la imagen."""
    array = np.asarray(grid, dtype=np.float32)
    if array.ndim != 2:
        raise ValueError("El mapa debe ser bidimensional")
    image = Image.fromarray((array * 255).clip(0, 255).astype(np.uint8), mode="L")
    resized = image.resize(size, resample=Image.BICUBIC)
    return np.asarray(resized, dtype=np.float32) / 255.0


def threshold_map(
    heatmap: np.ndarray,
    method: str = "percentile",
    value: float = 75.0,
    sigma: float = 1.0,
    min_area: int = 24,
    morphology: str = "open_close",
) -> MaskResult:
    """Convierte un mapa de atribución en máscara binaria limpia."""
    array = np.asarray(heatmap, dtype=np.float32)
    if array.max() > 1.0 or array.min() < 0.0:
        span = array.max() - array.min()
        array = (array - array.min()) / span if span > 0 else np.zeros_like(array)
    if sigma > 0:
        array = ndimage.gaussian_filter(array, sigma=sigma)

    if method == "fixed":
        threshold = float(value)
    elif method in {"percentile", "quantile"}:
        threshold = float(np.percentile(array, np.clip(value, 0, 100)))
    elif method == "otsu":
        threshold = _otsu(array)
    else:
        raise ValueError(f"Método de umbral desconocido: {method}")

    mask = array >= threshold
    if morphology in {"open_close", "open"}:
        mask = ndimage.binary_opening(mask, structure=np.ones((3, 3)))
    if morphology in {"open_close", "close"}:
        mask = ndimage.binary_closing(mask, structure=np.ones((3, 3)))
    label, count = ndimage.label(mask)
    if count and min_area > 0:
        sizes = ndimage.sum(mask, label, range(1, count + 1))
        keep = np.zeros(count + 1, dtype=bool)
        keep[1:] = sizes >= min_area
        mask = keep[label]
        label, count = ndimage.label(mask)
    bbox = None
    if mask.any():
        rows = np.where(mask.any(axis=1))[0]
        columns = np.where(mask.any(axis=0))[0]
        bbox = (int(rows[0]), int(columns[0]), int(rows[-1]), int(columns[-1]))
    return MaskResult(
        mask=mask,
        threshold=round(threshold, 4),
        area_ratio=round(float(mask.mean()), 4),
        components=int(count),
        bbox=bbox,
        params={
            "method": method,
            "value": value,
            "sigma": sigma,
            "min_area": min_area,
            "morphology": morphology,
        },
    )


def _otsu(array: np.ndarray, bins: int = 128) -> float:
    values = array.ravel()
    histogram, edges = np.histogram(values, bins=bins, range=(0.0, 1.0))
    histogram = histogram.astype(float) / max(1, histogram.sum())
    centers = (edges[:-1] + edges[1:]) / 2
    weight_background = np.cumsum(histogram)
    weight_foreground = 1 - weight_background
    mean_background = np.cumsum(histogram * centers)
    mean_total = mean_background[-1]
    with np.errstate(divide="ignore", invalid="ignore"):
        mean_foreground = (mean_total - mean_background) / np.where(weight_foreground == 0, 1, weight_foreground)
        variance = weight_background * weight_foreground * (mean_background / np.where(weight_background == 0, 1, weight_background) - mean_foreground) ** 2
    variance = np.nan_to_num(variance, nan=0.0, posinf=0.0, neginf=0.0)
    index = int(np.argmax(variance))
    return float(centers[index])


def mask_metrics(reference: np.ndarray, predicted: np.ndarray) -> dict:
    """IoU, Dice, precisión, recall, especificidad y exactitud entre dos máscaras."""
    reference = np.asarray(reference, dtype=bool)
    predicted = np.asarray(predicted, dtype=bool)
    if reference.shape != predicted.shape:
        raise ValueError("Las máscaras deben tener el mismo tamaño")
    tp = int(np.logical_and(reference, predicted).sum())
    fp = int(np.logical_and(~reference, predicted).sum())
    fn = int(np.logical_and(reference, ~predicted).sum())
    tn = int(np.logical_and(~reference, ~predicted).sum())
    union = tp + fp + fn
    iou = tp / union if union else None
    dice = 2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) else None
    precision = tp / (tp + fp) if (tp + fp) else None
    recall = tp / (tp + fn) if (tp + fn) else None
    specificity = tn / (tn + fp) if (tn + fp) else None
    accuracy = (tp + tn) / (tp + tn + fp + fn) if (tp + tn + fp + fn) else None
    return {
        "iou": _round(iou),
        "dice": _round(dice),
        "precision": _round(precision),
        "recall": _round(recall),
        "specificity": _round(specificity),
        "accuracy": _round(accuracy),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "reference_area": round(float(reference.mean()), 4),
        "predicted_area": round(float(predicted.mean()), 4),
    }


def _round(value: float | None) -> float | None:
    return None if value is None else round(float(value), 4)


def load_mask(path: str | Path, size: tuple[int, int] | None = None) -> np.ndarray:
    """Carga una máscara desde PNG o TIFF y la convierte en booleana."""
    image = Image.open(path)
    if image.mode in {"P", "LA"}:
        image = image.convert("L")
    array = np.asarray(image)
    if array.ndim == 3:
        array = array[..., 0]
    mask = array > 0
    if size is not None and (mask.shape[1], mask.shape[0]) != size:
        resized = Image.fromarray((mask * 255).astype(np.uint8)).resize(size, resample=Image.NEAREST)
        mask = np.asarray(resized) > 0
    return mask


def save_mask(mask: np.ndarray, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray((np.asarray(mask, dtype=bool) * 255).astype(np.uint8), mode="L").save(path)
    return path


def overlap_metrics(mask_a: np.ndarray, mask_b: np.ndarray) -> dict:
    """Regiones comunes y divergentes entre dos máscaras de atribución."""
    a = np.asarray(mask_a, dtype=bool)
    b = np.asarray(mask_b, dtype=bool)
    intersection = np.logical_and(a, b).sum()
    union = np.logical_or(a, b).sum()
    return {
        "iou": round(float(intersection / union), 4) if union else None,
        "common_ratio": round(float(intersection / max(1, union)), 4),
        "divergent_ratio": round(float((union - intersection) / union), 4) if union else None,
        "only_a_ratio": round(float(np.logical_and(a, ~b).sum() / max(1, union)), 4),
        "only_b_ratio": round(float(np.logical_and(b, ~a).sum() / max(1, union)), 4),
    }
