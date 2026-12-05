"""Motor de inferencia individual de la Fase 6.

Ejecuta una predicción real sobre una imagen con el ensemble de folds del modelo aprobado y
calcula probabilidades calibradas, incertidumbre, OOD, regiones de activación y máscara de
atribución. No modifica ningún checkpoint ni reentrena.
"""
from __future__ import annotations

import hashlib
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import torch
from fastapi import HTTPException
from PIL import Image

from app.inference import calibration as calibration_module
from app.inference import ood as ood_module
from app.inference import registry
from app.inference import uncertainty as uncertainty_module
from training import explainability
from xai import attention as attention_module
from xai import gradcam_plus_plus, masks, quality, visuals

ALLOWED_FORMATS = {"JPEG", "PNG", "TIFF", "MPO"}


def validate_image(path: Path) -> dict:
    """Comprueba formato, integridad y dimensiones antes de predecir."""
    if not path.is_file():
        raise HTTPException(status_code=400, detail="El archivo de imagen no existe")
    try:
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            fmt = (image.format or "").upper()
            width, height = image.size
            mode = image.mode
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"La imagen no es válida: {exc}") from exc
    if fmt not in ALLOWED_FORMATS:
        raise HTTPException(status_code=400, detail=f"Formato no admitido: {fmt}. Use JPG, PNG o TIFF.")
    if width < 32 or height < 32:
        raise HTTPException(status_code=400, detail="La imagen es demasiado pequeña (mínimo 32×32 px).")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return {
        "format": fmt, "width": width, "height": height, "mode": mode,
        "size_bytes": path.stat().st_size, "sha256": digest,
    }


def _regions(heatmap: np.ndarray, top: int = 5) -> list[dict]:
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
    result = []
    for row_index, row in enumerate(rows):
        for column_index, column in enumerate(columns):
            block = array[np.ix_(row, column)]
            result.append({
                "region": names[(row_index, column_index)],
                "share": round(float(block.sum()) / total, 4),
                "mean": round(float(block.mean()), 4),
                "max": round(float(block.max()), 4),
            })
    result.sort(key=lambda item: item["share"], reverse=True)
    return result[:top]


def run(db, model_row, version, image_path: Path, case: dict, output_dir: Path, static_root: Path,
        methods: dict | None = None) -> dict:
    """Ejecuta la inferencia completa y devuelve el resultado sin persistir."""
    started = time.perf_counter()
    metadata = validate_image(image_path)
    meta = registry.ensemble_meta(version)
    classes = meta["classes"]
    loaded = registry.load_ensemble(registry._version_paths(version))
    tensor = explainability.prepare_input(image_path, meta["image_size"], meta["mean"], meta["std"])

    ensemble = registry.ensemble_predict(loaded, tensor)
    raw = ensemble["probabilities"]
    index = int(np.argmax(raw))
    predicted = classes[index] if index < len(classes) else str(index)

    temperature = None
    calibrated = raw
    calibration_data = model_row.calibration or {}
    if calibration_data.get("available"):
        candidate = calibration_data.get("temperature")
        if candidate:
            temperature = float(candidate)
            calibrated = calibration_module.apply_temperature(raw[None, :], temperature)[0]
            # La calibración no debe producir certeza absoluta: se acota a [0,001; 0,999].
            calibrated = np.clip(calibrated, 0.001, 0.999)
            calibrated = calibrated / calibrated.sum()

    mc = uncertainty_module.mc_dropout(loaded[0][0], tensor, passes=20)
    quantile = calibration_data.get("conformal_quantile")
    if quantile is None:
        conformal = {"available": False, "note": "Sin conjunto de calibración no se calcula el conjunto conformal."}
    else:
        conformal = {
            "available": True,
            "alpha": 0.1,
            "quantile": float(quantile),
            "note": "Conjunto conformal a partir del cuantil del conjunto de calibración del modelo.",
        }

    uncertainty = uncertainty_module.summarize(calibrated, classes, mc, conformal)
    uncertainty["fold_std"] = round(float(ensemble["std"].max()), 4)
    uncertainty["ensemble_folds"] = ensemble["folds"]
    if uncertainty["fold_std"] > 0.10:
        uncertainty["high_uncertainty"] = True

    reference = registry.ensure_reference(version, db, model_row.experiment_id)
    embedding = ood_module.extract_embedding(loaded[0][0], tensor)
    ood_result = ood_module.score(embedding, reference)

    target_layer, layer_name = gradcam_plus_plus.resolve_layer(
        loaded[0][0], meta["model_code"], "auto", image_size=meta["image_size"]
    )
    gradcam = gradcam_plus_plus.compute(loaded[0][0], tensor, target_layer, layer_name, class_index=index)
    original = Image.open(image_path).convert("RGB")
    heatmap = masks.resize_map(gradcam.heatmap, original.size)
    mask_result = masks.threshold_map(heatmap, method="percentile", value=80, sigma=1.0, min_area=16)
    attention = None
    attention_path = ""
    try:
        attention = attention_module.compute(loaded[0][0], tensor, meta["model_code"])
    except Exception:  # noqa: BLE001
        attention = None

    output_dir.mkdir(parents=True, exist_ok=True)
    stem = case.get("stem", "inferencia")
    paths = {
        "original": visuals.save(original, output_dir / f"{stem}_original.png"),
        "heatmap": visuals.save(visuals.to_heatmap_image(heatmap, original.size), output_dir / f"{stem}_gradcam.png"),
        "overlay": visuals.save(visuals.overlay(original, heatmap), output_dir / f"{stem}_overlay.png"),
        "mask": visuals.save(visuals.mask_image(mask_result.mask), output_dir / f"{stem}_mask.png"),
        "mask_overlay": visuals.save(visuals.mask_overlay(original, mask_result.mask), output_dir / f"{stem}_mask_overlay.png"),
    }
    if attention is not None:
        if attention.kind == "se_channel":
            attention_path = visuals.channel_attention_chart(attention.grid, output_dir / f"{stem}_attention.png")
        else:
            attention_path = visuals.save(
                visuals.overlay(original, masks.resize_map(attention.grid, original.size)),
                output_dir / f"{stem}_attention.png",
            )

    regions = _regions(heatmap)
    elapsed = int((time.perf_counter() - started) * 1000)
    return {
        "metadata": metadata,
        "classes": classes,
        "probabilities": raw,
        "calibrated": calibrated,
        "predicted": predicted,
        "predicted_index": index,
        "probability": float(raw[index]),
        "calibrated_probability": float(calibrated[index]),
        "temperature": temperature,
        "margin": uncertainty["margin"],
        "uncertainty": uncertainty,
        "ood": ood_result,
        "regions": regions,
        "gradcam": {
            "layer": layer_name,
            "entropy": round(attention_module._entropy(gradcam.heatmap), 4),
            "stats": {"min": round(float(gradcam.heatmap.min()), 4),
                      "max": round(float(gradcam.heatmap.max()), 4),
                      "mean": round(float(gradcam.heatmap.mean()), 4)},
        },
        "attention": {
            "kind": attention.kind if attention else "",
            "path": str(attention_path) if attention_path else "",
            "note": attention.note if attention else "La arquitectura no expone atención: no se genera mapa.",
            "layers": len(attention.layers) if attention else 0,
            "heads": len(attention.heads) if attention else 0,
        },
        "mask": {
            "area_ratio": mask_result.area_ratio,
            "components": mask_result.components,
            "threshold": mask_result.threshold,
        },
        "paths": {key: str(value) for key, value in paths.items()},
        "elapsed_ms": elapsed,
        "preprocess": {
            "image_size": meta["image_size"], "mean": list(meta["mean"]), "std": list(meta["std"]),
            "resize": "bicubic", "augmentation": "ninguna", "ensemble_folds": ensemble["folds"],
            "fold_probabilities": ensemble["fold_probabilities"],
        },
        "reproducible": {
            "checkpoint_dir": version.checkpoint_path,
            "checkpoint_sha256": version.checkpoint_sha256,
            "version": version.version,
            "model_code": model_row.architecture,
            "torch": torch.__version__,
            "numpy": np.__version__,
            "inference_at": datetime.now(timezone.utc).isoformat(),
        },
    }


def robustness(db, model_row, version, image_path: Path, base: dict, severity_fn) -> tuple[list[dict], dict]:
    from app.inference import robustness as robustness_module

    meta = registry.ensemble_meta(version)
    loaded = registry.load_ensemble(registry._version_paths(version))
    tensor = explainability.prepare_input(image_path, meta["image_size"], meta["mean"], meta["std"])

    def ensemble_step(perturbed: torch.Tensor) -> tuple[str, float]:
        result = registry.ensemble_predict(loaded, perturbed)
        classes = result["classes"]
        index = int(np.argmax(result["probabilities"]))
        return classes[index] if index < len(classes) else str(index), float(result["probabilities"][index])

    tests, summary = robustness_module.run(
        _EnsembleWrapper(loaded), tensor, meta["classes"], meta["mean"], meta["std"],
        meta["image_size"], severity_fn=severity_fn,
    )
    return tests, summary


class _EnsembleWrapper(torch.nn.Module):
    """Envuelve el ensemble de folds para reutilizar las perturbaciones."""

    def __init__(self, loaded: list[tuple]):
        super().__init__()
        self.models = [model for model, _meta in loaded]

    def forward(self, tensor: torch.Tensor) -> torch.Tensor:
        outputs = []
        for model in self.models:
            logits = model(tensor)
            outputs.append(torch.log_softmax(logits, dim=1))
        return torch.stack(outputs).mean(dim=0)
