"""Métricas de calidad, consistencia e interpretabilidad de las explicaciones.

* **Fidelidad (faithfulness)**: curvas de borrado e inserción sobre las probabilidades del
  modelo real. Un buen mapa, al borrar primero sus regiones, hunde la probabilidad de la
  clase objetivo; al insertarlas primero, la recupera.
* **Estabilidad**: se repite la explicación con perturbaciones pequeñas y se mide la
  correlación de rangos entre mapas.
* **Dispersión**: proporción de píxeles que concentran la atribución.
* **Localización**: solo se calcula si existe una máscara de referencia; si no, queda
  declarada como no disponible.
* **Similitud**: Pearson, coseno, SSIM e IoU entre explicaciones de dos modelos.
"""
from __future__ import annotations

import numpy as np
import torch
from scipy import ndimage
from scipy import stats as scipy_stats


def _softmax_probability(model, tensor, class_index: int) -> float:
    with torch.no_grad():
        output = model(tensor)
        probabilities = torch.softmax(output, dim=1)
    return float(probabilities[0, class_index].item())


def _rank_order(heatmap: np.ndarray, descending: bool) -> np.ndarray:
    flat = heatmap.ravel()
    order = np.argsort(flat)[::-1] if descending else np.argsort(flat)
    return np.array(order, dtype=np.int64)  # copia: evita strides negativos en torch


def deletion_insertion(
    model,
    tensor: torch.Tensor,
    heatmap: np.ndarray,
    class_index: int,
    steps: int = 12,
    baseline: str = "blur",
) -> dict:
    """Curvas de borrado e inserción y su AUC; faithfulness = AUC_inserción − AUC_borrado.

    El mapa se lleva a la resolución espacial del tensor y la selección se aplica a
    **todos los canales**, de modo que borrar una región la elimina en color completo.
    """
    from xai.masks import resize_map

    array = np.asarray(heatmap, dtype=np.float32)
    height, width = tensor.shape[-2], tensor.shape[-1]
    spatial = resize_map(array, (width, height)) if array.shape != (height, width) else array
    order = _rank_order(spatial, True)  # índices espaciales de mayor a menor atribución
    total = spatial.size
    original = tensor.detach().clone()
    blurred = torch.nn.functional.avg_pool2d(
        original, kernel_size=5, stride=1, padding=2, count_include_pad=False
    )
    fill = blurred if baseline == "blur" else torch.zeros_like(original)
    fractions = [index / steps for index in range(steps + 1)]

    deletion_curve: list[dict] = []
    insertion_curve: list[dict] = []
    for fraction in fractions:
        count = int(round(total * fraction))
        selected = np.zeros(total, dtype=bool)
        if count:
            selected[order[:count]] = True
        selection = (
            torch.from_numpy(selected.reshape(height, width).copy())
            .unsqueeze(0)
            .unsqueeze(0)
            .expand_as(original)
        )
        deletion = torch.where(selection, fill, original)
        probability_deletion = _softmax_probability(model, deletion, class_index)
        insertion = torch.where(selection, original, fill)
        probability_insertion = _softmax_probability(model, insertion, class_index)
        deletion_curve.append({"fraction": round(fraction, 3), "probability": round(probability_deletion, 5)})
        insertion_curve.append({"fraction": round(fraction, 3), "probability": round(probability_insertion, 5)})

    def _auc(curve: list[dict]) -> float:
        x = np.array([point["fraction"] for point in curve], dtype=float)
        y = np.array([point["probability"] for point in curve], dtype=float)
        return float(np.trapezoid(y, x)) if hasattr(np, "trapezoid") else float(np.trapz(y, x))

    deletion_auc = _auc(deletion_curve)
    insertion_auc = _auc(insertion_curve)
    return {
        "deletion_curve": deletion_curve,
        "insertion_curve": insertion_curve,
        "deletion_auc": round(deletion_auc, 4),
        "insertion_auc": round(insertion_auc, 4),
        "faithfulness": round(insertion_auc - deletion_auc, 4),
        "steps": steps,
        "baseline": baseline,
        "note": (
            "Faithfulness = AUC de inserción − AUC de borrado. Un valor positivo indica que las "
            "regiones señaladas son más relevantes que el resto para la clase objetivo."
        ),
    }


def stability(
    explain_fn,
    model,
    tensor: torch.Tensor,
    base_map: np.ndarray,
    perturbations: int = 3,
    sigma: float = 0.03,
    seed: int = 42,
) -> dict:
    """Correlación de rangos entre el mapa base y mapas con ruido leve."""
    rng = np.random.default_rng(seed)
    correlations = []
    for _ in range(perturbations):
        noise = torch.from_numpy(rng.normal(0.0, sigma, size=tensor.shape).astype(np.float32))
        perturbed = (tensor + noise).clamp(-3.0, 3.0)
        result = explain_fn(model, perturbed)
        candidate = np.asarray(result.heatmap if hasattr(result, "heatmap") else result, dtype=np.float32)
        base = np.asarray(base_map, dtype=np.float32).ravel()
        candidate = candidate.ravel()
        if candidate.shape != base.shape:
            continue
        correlation = scipy_stats.spearmanr(base, candidate).statistic
        if correlation is not None and np.isfinite(correlation):
            correlations.append(float(correlation))
    if not correlations:
        return {"stability": None, "stability_std": None, "replicates": 0}
    return {
        "stability": round(float(np.mean(correlations)), 4),
        "stability_std": round(float(np.std(correlations, ddof=1)), 4) if len(correlations) > 1 else 0.0,
        "replicates": len(correlations),
        "correlations": [round(value, 4) for value in correlations],
        "note": (
            "Correlación de Spearman entre el mapa base y los mapas obtenidos con ruido gaussiano "
            "leve. Valores altos indican que la explicación no depende de una perturbación mínima."
        ),
    }


def sparsity(heatmap: np.ndarray, percentile: float = 80.0) -> dict:
    values = np.asarray(heatmap, dtype=np.float32).ravel()
    threshold = np.percentile(values, percentile)
    active = float((values >= threshold).mean())
    sorted_values = np.sort(values)
    cumulative = np.cumsum(sorted_values)
    if cumulative[-1] <= 0:
        gini = 0.0
    else:
        count = len(values)
        gini = float((count + 1 - 2 * np.sum(cumulative) / cumulative[-1]) / count)
    return {
        "active_ratio": round(active, 4),
        "threshold": round(float(threshold), 4),
        "gini": round(gini, 4),
        "note": (
            "Proporción de píxeles por encima del percentil indicado y coeficiente de Gini de la "
            "atribución: valores altos de Gini indican concentración de la evidencia."
        ),
    }


def localization(mask_predicted: np.ndarray, mask_reference: np.ndarray | None) -> dict:
    if mask_reference is None:
        return {
            "iou": None,
            "dice": None,
            "status": "sin_referencia",
            "note": (
                "No hay máscara de referencia para esta imagen: no se calculan IoU ni Dice. "
                "No se generan métricas de segmentación sin referencias válidas."
            ),
        }
    from xai.masks import mask_metrics

    values = mask_metrics(mask_reference, mask_predicted)
    return {
        "iou": values["iou"],
        "dice": values["dice"],
        "precision": values["precision"],
        "recall": values["recall"],
        "status": "con_referencia",
        "note": (
            "Comparación con máscara de referencia. Mide solapamiento con la anotación, no "
            "corrección causal de la explicación."
        ),
    }


def _ssim(first: np.ndarray, second: np.ndarray, sigma: float = 1.5) -> float:
    first = np.asarray(first, dtype=np.float64)
    second = np.asarray(second, dtype=np.float64)
    c1 = (0.01 * 1.0) ** 2
    c2 = (0.03 * 1.0) ** 2
    mu_first = ndimage.gaussian_filter(first, sigma)
    mu_second = ndimage.gaussian_filter(second, sigma)
    sigma_first = ndimage.gaussian_filter(first * first, sigma) - mu_first ** 2
    sigma_second = ndimage.gaussian_filter(second * second, sigma) - mu_second ** 2
    sigma_both = ndimage.gaussian_filter(first * second, sigma) - mu_first * mu_second
    numerator = (2 * mu_first * mu_second + c1) * (2 * sigma_both + c2)
    denominator = (mu_first ** 2 + mu_second ** 2 + c1) * (sigma_first + sigma_second + c2)
    return float((numerator / denominator).mean())


def similarity(first: np.ndarray, second: np.ndarray) -> dict:
    a = np.asarray(first, dtype=np.float64).ravel()
    b = np.asarray(second, dtype=np.float64).ravel()
    if a.shape != b.shape:
        return {"pearson": None, "cosine": None, "ssim": None, "note": "Mapas de tamaño distinto"}
    pearson = float(np.corrcoef(a, b)[0, 1]) if a.std() > 0 and b.std() > 0 else None
    denominator = float(np.linalg.norm(a) * np.linalg.norm(b))
    cosine = float(np.dot(a, b) / denominator) if denominator > 0 else None
    shape = np.asarray(first, dtype=np.float64).shape
    ssim_value = _ssim(np.asarray(first, dtype=np.float64).reshape(shape), np.asarray(second, dtype=np.float64).reshape(shape))
    return {
        "pearson": round(pearson, 4) if pearson is not None else None,
        "cosine": round(cosine, 4) if cosine is not None else None,
        "ssim": round(ssim_value, 4),
        "note": (
            "Pearson mide correlación lineal; coseno, orientación; SSIM, similitud estructural. "
            "Ninguna de las tres demuestra que las explicaciones sean correctas."
        ),
    }
