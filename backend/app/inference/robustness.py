"""Pruebas de robustez de la Fase 6.

Aplica perturbaciones controladas que **no alteran el significado geográfico o temporal** de la
imagen (brillo, contraste, ruido, resolución, compresión, rotación pequeña y oclusión) y mide el
efecto sobre la clase, la probabilidad y la severidad.
"""
from __future__ import annotations

import io

import numpy as np
import torch
from PIL import Image

PERTURBATIONS = [
    ("brillo_-20", "brillo", -0.2),
    ("brillo_+20", "brillo", 0.2),
    ("contraste_0.7", "contraste", 0.7),
    ("contraste_1.3", "contraste", 1.3),
    ("ruido_gaussiano", "ruido", 0.05),
    ("resolucion_50%", "resolucion", 0.5),
    ("compresion_jpeg_50", "compresion", 50.0),
    ("rotacion_10", "rotacion", 10.0),
    ("oclusion_10%", "oclusion", 0.10),
]


def _to_image(tensor: torch.Tensor, mean: tuple, std: tuple) -> Image.Image:
    array = tensor[0].detach().cpu().numpy().transpose(1, 2, 0)
    array = array * np.asarray(std) + np.asarray(mean)
    return Image.fromarray((np.clip(array, 0, 1) * 255).astype(np.uint8))


def _to_tensor(image: Image.Image, mean: tuple, std: tuple, size: int) -> torch.Tensor:
    resized = image.convert("RGB").resize((size, size), resample=Image.BICUBIC)
    array = np.asarray(resized, dtype=np.float32) / 255.0
    normalized = (array - np.asarray(mean)) / np.asarray(std)
    return torch.from_numpy(normalized.transpose(2, 0, 1)[None, ...].astype(np.float32))


def apply(tensor: torch.Tensor, kind: str, magnitude: float, mean: tuple, std: tuple, size: int) -> torch.Tensor:
    image = _to_image(tensor, mean, std)
    if kind == "brillo":
        array = np.asarray(image, dtype=np.float32) / 255.0
        array = np.clip(array * (1.0 + magnitude), 0, 1)
        image = Image.fromarray((array * 255).astype(np.uint8))
    elif kind == "contraste":
        array = np.asarray(image, dtype=np.float32) / 255.0
        mean_value = array.mean()
        array = np.clip((array - mean_value) * magnitude + mean_value, 0, 1)
        image = Image.fromarray((array * 255).astype(np.uint8))
    elif kind == "ruido":
        array = np.asarray(image, dtype=np.float32) / 255.0
        generator = np.random.default_rng(42)
        noise = generator.normal(0.0, magnitude, size=array.shape)
        array = np.clip(array + noise, 0, 1)
        image = Image.fromarray((array * 255).astype(np.uint8))
    elif kind == "resolucion":
        reduced = image.resize(
            (max(8, int(image.width * magnitude)), max(8, int(image.height * magnitude))),
            resample=Image.BICUBIC,
        )
        image = reduced.resize((size, size), resample=Image.BICUBIC)
    elif kind == "compresion":
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=int(magnitude))
        buffer.seek(0)
        image = Image.open(buffer).convert("RGB")
    elif kind == "rotacion":
        image = image.rotate(magnitude, resample=Image.BICUBIC, expand=False)
    elif kind == "oclusion":
        array = np.asarray(image).copy()
        side = int(round(image.width * np.sqrt(magnitude)))
        start_x = (image.width - side) // 2
        start_y = (image.height - side) // 2
        array[start_y:start_y + side, start_x:start_x + side] = 128
        image = Image.fromarray(array)
    return _to_tensor(image, mean, std, size)


def run(model, tensor: torch.Tensor, classes: list[str], mean: tuple, std: tuple, size: int,
        severity_fn=None) -> list[dict]:
    """Ejecuta todas las perturbaciones y devuelve su efecto."""
    with torch.no_grad():
        base = torch.softmax(model(tensor), dim=1)[0].cpu().numpy()
    base_index = int(base.argmax())
    base_class = classes[base_index]
    base_probability = float(base[base_index])
    results = []
    for code, kind, magnitude in PERTURBATIONS:
        perturbed = apply(tensor, kind, magnitude, mean, std, size)
        with torch.no_grad():
            probabilities = torch.softmax(model(perturbed), dim=1)[0].cpu().numpy()
        index = int(probabilities.argmax())
        predicted = classes[index] if index < len(classes) else str(index)
        probability = float(probabilities[index])
        row = {
            "perturbation": code,
            "kind": kind,
            "magnitude": magnitude,
            "predicted_class": predicted,
            "probability": round(probability, 4),
            "probability_delta": round(probability - base_probability, 4),
            "class_changed": bool(predicted != base_class),
            "severity_level": None,
        }
        if severity_fn is not None:
            try:
                row["severity_level"] = severity_fn(predicted, probability)
            except Exception:  # noqa: BLE001
                row["severity_level"] = None
        results.append(row)
    changed = sum(1 for row in results if row["class_changed"])
    deltas = [abs(row["probability_delta"]) for row in results]
    return results, {
        "base_class": base_class,
        "base_probability": round(base_probability, 4),
        "tests": len(results),
        "class_changes": changed,
        "unstable_rate": round(changed / len(results), 4) if results else 0.0,
        "mean_abs_delta": round(float(np.mean(deltas)), 4) if deltas else 0.0,
        "max_abs_delta": round(float(np.max(deltas)), 4) if deltas else 0.0,
        "conclusion": (
            "Sistema estable ante las perturbaciones probadas."
            if changed == 0 and (np.mean(deltas) if deltas else 0) < 0.10
            else "Se observan cambios ante perturbaciones controladas: revisar la estabilidad antes de "
                 "usar la predicción como evidencia."
        ),
    }
