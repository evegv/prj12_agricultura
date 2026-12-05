"""Transformaciones de aumento de datos: solo se aplican al conjunto de entrenamiento."""
from __future__ import annotations

import torch
from torchvision.transforms import v2


def build_train_transform(image_size: int, augmentation: dict, mean, std):
    steps = []
    if augmentation.get("random_crop", True):
        steps.append(v2.RandomResizedCrop(image_size, scale=(0.75, 1.0), antialias=True))
    else:
        steps.append(v2.Resize(image_size, antialias=True))
    if augmentation.get("horizontal_flip", True):
        steps.append(v2.RandomHorizontalFlip(p=0.5))
    rotation = float(augmentation.get("rotation") or 0)
    if rotation > 0:
        steps.append(v2.RandomRotation(degrees=rotation))
    jitter = float(augmentation.get("color_jitter") or 0)
    if jitter > 0:
        steps.append(
            v2.ColorJitter(brightness=jitter, contrast=jitter, saturation=jitter, hue=min(0.05, jitter / 4))
        )
    steps.extend([v2.ToDtype(torch.float32, scale=True), v2.Normalize(mean=mean, std=std)])
    return v2.Compose(steps)


def build_eval_transform(image_size: int, mean, std):
    return v2.Compose(
        [
            v2.Resize(image_size, antialias=True),
            v2.CenterCrop(image_size),
            v2.ToDtype(torch.float32, scale=True),
            v2.Normalize(mean=mean, std=std),
        ]
    )


def describe(augmentation: dict, image_size: int) -> dict:
    """Resumen legible de las transformaciones aplicadas (para el reporte)."""
    return {
        "image_size": image_size,
        "random_resized_crop": bool(augmentation.get("random_crop", True)),
        "horizontal_flip": bool(augmentation.get("horizontal_flip", True)),
        "rotation_degrees": float(augmentation.get("rotation") or 0),
        "color_jitter": float(augmentation.get("color_jitter") or 0),
        "normalize": True,
        "note": (
            "El aumento se aplica únicamente a las imágenes de entrenamiento. La validación "
            "externa usa redimensionado y recorte central, sin transformaciones aleatorias."
        ),
    }
