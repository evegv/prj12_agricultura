"""Motor de explicabilidad de la Fase 4.

Carga el checkpoint real de un experimento, prepara la imagen y produce:

* un mapa **Grad-CAM++** de la capa seleccionada;
* un mapa de **atención** si la arquitectura lo expone (ViT o Squeeze-and-Excitation);
* una **máscara de atribución** derivada del mapa;
* las **métricas de calidad** (fidelidad, estabilidad, dispersión y localización);
* una comparación con la **máscara de referencia** si existe.

Nunca inventa mapas de atención ni métricas de segmentación.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import torch
from PIL import Image

from training import explainability
from xai import attention as attention_module
from xai import gradcam_plus_plus, masks, quality, visuals

from app.core.config import settings


@dataclass
class ExplanationResult:
    image: object
    predicted_class: str
    predicted_index: int
    real_class: str
    confidence: float
    proba: dict
    heatmap: np.ndarray
    layer: str
    layer_label: str
    attention: attention_module.AttentionResult | None
    attention_note: str
    mask: masks.MaskResult
    quality: dict
    localization: dict
    regions: list[dict]
    interpretation: str
    warnings: list[str] = field(default_factory=list)
    paths: dict = field(default_factory=dict)
    reproducible: dict = field(default_factory=dict)


def _load(experiment_row, checkpoint_path: str):
    trained, meta = explainability.load_fold_model(checkpoint_path)
    image_size = int(meta.get("image_size", 224))
    mean = tuple(meta.get("mean") or (0.485, 0.456, 0.406))
    std = tuple(meta.get("std") or (0.229, 0.224, 0.225))
    return trained, meta, image_size, mean, std


def _regions(heatmap: np.ndarray, top: int = 5) -> list[dict]:
    """Regiones por cuadrantes y banda central con su participación en la atribución."""
    array = np.asarray(heatmap, dtype=np.float32)
    total = float(array.sum()) or 1.0
    height, width = array.shape
    rows = np.array_split(np.arange(height), 3)
    columns = np.array_split(np.arange(width), 3)
    names = {
        (0, 0): "superior izquierda", (0, 1): "superior centro", (0, 2): "superior derecha",
        (1, 0): "central izquierda", (1, 1): "centro", (1, 2): "central derecha",
        (2, 0): "inferior izquierda", (2, 1): "inferior centro", (2, 2): "inferior derecha",
    }
    regions = []
    for row_index, row in enumerate(rows):
        for column_index, column in enumerate(columns):
            block = array[np.ix_(row, column)]
            share = float(block.sum()) / total
            regions.append(
                {
                    "region": names[(row_index, column_index)],
                    "share": round(share, 4),
                    "mean": round(float(block.mean()), 4),
                    "max": round(float(block.max()), 4),
                }
            )
    regions.sort(key=lambda item: item["share"], reverse=True)
    return regions[:top]


def _interpretation(predicted: str, real: str, confidence: float, regions: list[dict],
                    attention: attention_module.AttentionResult | None, quality_values: dict) -> str:
    top = regions[0] if regions else None
    parts = [
        f"El modelo predijo «{predicted}» con una confianza de {confidence * 100:.1f} %"
        + (f" y la clase real era «{real}»." if real else ".")
    ]
    if top:
        parts.append(
            f"La mayor parte de la atribución se concentra en la región {top['region']} "
            f"({top['share'] * 100:.1f} % del total)."
        )
    if quality_values.get("sparsity") is not None:
        parts.append(
            f"El mapa es {'concentrado' if quality_values['sparsity'] > 0.6 else 'difuso'} "
            f"(Gini = {quality_values['sparsity']:.3f})."
        )
    if quality_values.get("faithfulness") is not None:
        parts.append(
            f"Fidelidad medida con borrado/inserción: {quality_values['faithfulness']:+.3f} "
            "(positivo indica que las regiones señaladas son relevantes para la clase)."
        )
    if attention is not None:
        parts.append(
            "Se incluye además el mapa de atención del modelo, que es una señal interna distinta "
            "de la atribución por gradientes."
        )
    else:
        parts.append(
            "La arquitectura no expone mecanismos de atención identificables: no se genera mapa "
            "de atención."
        )
    parts.append(
        "Esta explicación describe el comportamiento del modelo sobre esta imagen; no demuestra "
        "causalidad ni la existencia de un fenómeno ambiental."
    )
    return " ".join(parts)


def explain(
    experiment,
    checkpoint_path: str,
    image_path: Path,
    image_row,
    real_class: str,
    static_root: Path,
    output_dir: Path,
    stem: str,
    layer: str = "auto",
    target_class: str | None = None,
    mask_method: str = "percentile",
    mask_value: float = 80.0,
    reference_mask_path: str | None = None,
    with_quality: bool = True,
    with_attention: bool = True,
    seed: int = 42,
) -> ExplanationResult:
    trained, meta, image_size, mean, std = _load(experiment, checkpoint_path)
    classes = list(meta.get("classes") or [])
    tensor = explainability.prepare_input(image_path, image_size, mean, std)
    original = Image.open(image_path).convert("RGB")

    with torch.no_grad():
        logits = trained(tensor)
        probabilities = torch.softmax(logits, dim=1)[0].cpu().numpy()
    predicted_index = int(np.argmax(probabilities))
    predicted_class = classes[predicted_index] if predicted_index < len(classes) else str(predicted_index)
    confidence = float(probabilities[predicted_index])

    class_index = predicted_index
    if target_class and target_class in classes:
        class_index = classes.index(target_class)
    target_label = classes[class_index] if class_index < len(classes) else predicted_class

    target_layer, layer_label = gradcam_plus_plus.resolve_layer(
        trained, experiment.model_code, layer, image_size=image_size
    )
    result = gradcam_plus_plus.compute(trained, tensor, target_layer, layer_label, class_index=class_index)

    attention = None
    attention_note = ""
    if with_attention:
        try:
            attention = attention_module.compute(trained, tensor, experiment.model_code)
        except Exception as exc:  # noqa: BLE001 - se informa, no se oculta
            attention = None
            attention_note = f"No se pudo calcular la atención: {exc}"
        if attention is None and not attention_note:
            attention_note = (
                "La arquitectura no dispone de mecanismos de atención identificables; no se genera "
                "mapa de atención para no fabricar evidencia."
            )

    heatmap = masks.resize_map(result.heatmap, original.size)
    mask_result = masks.threshold_map(heatmap, method=mask_method, value=mask_value, sigma=1.0, min_area=32)

    quality_values: dict = {}
    if with_quality:
        curves = quality.deletion_insertion(trained, tensor, result.heatmap, class_index)
        stability_values = quality.stability(
            lambda model, value: gradcam_plus_plus.compute(model, value, target_layer, layer_label, class_index=class_index),
            trained,
            tensor,
            result.heatmap,
            seed=seed,
        )
        sparse = quality.sparsity(heatmap)
        quality_values = {
            **curves,
            **stability_values,
            "sparsity": sparse["gini"],
            "active_ratio": sparse["active_ratio"],
            "sparsity_note": sparse["note"],
        }

    reference = None
    if reference_mask_path:
        reference = masks.load_mask(reference_mask_path, original.size)
    localization = quality.localization(mask_result.mask, reference)

    regions = _regions(heatmap)
    warnings = []
    if original.width < 128 or original.height < 128:
        warnings.append("La imagen tiene baja resolución: el mapa es menos fiable.")
    if mask_result.area_ratio < 0.02:
        warnings.append("La máscara de atribución cubre menos del 2 % de la imagen.")
    if mask_result.area_ratio > 0.6:
        warnings.append("La máscara de atribución cubre más del 60 % de la imagen: mapa poco selectivo.")
    if not predicted_class == real_class:
        warnings.append(
            "La predicción es incorrecta: el mapa describe el comportamiento del modelo, no la causa del error."
        )
    if reference is None:
        warnings.append(
            "No existe máscara de referencia para esta imagen: IoU y Dice no se calculan."
        )

    interpretation = _interpretation(
        predicted_class,
        real_class,
        confidence,
        regions,
        attention,
        {
            "sparsity": quality_values.get("sparsity"),
            "faithfulness": quality_values.get("faithfulness"),
        },
    )

    paths = render(
        original,
        heatmap,
        mask_result.mask,
        attention,
        static_root,
        output_dir,
        stem,
    )

    reproducible = {
        "checkpoint": checkpoint_path,
        "model_code": experiment.model_code,
        "image_size": image_size,
        "mean": list(mean),
        "std": list(std),
        "layer": layer_label,
        "algorithm": "grad_cam_plus_plus",
        "target_class": target_label,
        "seed": seed,
        "mask": mask_result.params,
        "torch": torch.__version__,
        "numpy": np.__version__,
        "quality": {"steps": quality_values.get("steps"), "perturbations": quality_values.get("replicates")},
    }

    return ExplanationResult(
        image=original,
        predicted_class=predicted_class,
        predicted_index=predicted_index,
        real_class=real_class,
        confidence=confidence,
        proba={name: round(float(probabilities[index]), 4) for index, name in enumerate(classes)},
        heatmap=heatmap,
        layer=layer_label,
        layer_label=layer_label,
        attention=attention,
        attention_note=attention_note,
        mask=mask_result,
        quality=quality_values,
        localization=localization,
        regions=regions,
        interpretation=interpretation,
        warnings=warnings,
        paths=paths,
        reproducible=reproducible,
    )


def render(original, heatmap, mask, attention, static_root: Path, output_dir: Path, stem: str) -> dict:
    """Guarda original, mapa, superposición, máscara y mapas de atención."""
    output_dir.mkdir(parents=True, exist_ok=True)
    paths: dict = {}
    paths["original"] = _public(
        visuals.save(original, output_dir / f"{stem}_original.png"), static_root
    )
    heatmap_image = visuals.to_heatmap_image(heatmap, original.size)
    paths["heatmap"] = _public(visuals.save(heatmap_image, output_dir / f"{stem}_gradcam.png"), static_root)
    paths["overlay"] = _public(
        visuals.save(visuals.overlay(original, heatmap), output_dir / f"{stem}_overlay.png"), static_root
    )
    paths["mask"] = _public(
        visuals.save(visuals.mask_image(mask), output_dir / f"{stem}_mask.png"), static_root
    )
    paths["mask_overlay"] = _public(
        visuals.save(visuals.mask_overlay(original, mask), output_dir / f"{stem}_mask_overlay.png"), static_root
    )
    if attention is not None:
        if attention.kind == "se_channel":
            chart = visuals.channel_attention_chart(attention.grid, output_dir / f"{stem}_attention_channels.png")
            paths["attention"] = _public(chart, static_root)
        else:
            paths["attention"] = _public(
                visuals.save(
                    visuals.overlay(original, masks.resize_map(attention.grid, original.size)),
                    output_dir / f"{stem}_attention.png",
                ),
                static_root,
            )
    return paths


def _public(path: Path, static_root: Path) -> str:
    try:
        relative = path.resolve().relative_to(static_root.resolve())
        return "/static/" + str(relative).replace("\\", "/")
    except ValueError:
        return str(path)
