"""Preprocesamiento de imágenes: tamaño, normalización y lotes.

La normalización nunca se calcula con el conjunto de evaluación externa:

* con pesos preentrenados se usan las constantes de ImageNet, que no dependen de los
  datos del experimento;
* sin pesos preentrenados, la media y la desviación se calculan **solo** sobre el
  pliegue de entrenamiento correspondiente.
"""
from __future__ import annotations

import torch

IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)


def normalization_for(
    use_pretrained: bool,
    images: torch.Tensor,
    train_indices,
) -> tuple[tuple[float, float, float], tuple[float, float, float], str]:
    """Devuelve (media, desviación, procedencia) para normalizar las entradas."""
    if use_pretrained:
        return IMAGENET_MEAN, IMAGENET_STD, "Constantes de ImageNet (no dependen del dataset)"
    subset = images[list(train_indices)].to(torch.float32) / 255.0
    mean = subset.mean(dim=(0, 2, 3))
    std = subset.std(dim=(0, 2, 3)).clamp_min(1e-4)
    return (
        tuple(round(float(value), 4) for value in mean),
        tuple(round(float(value), 4) for value in std),
        "Calculadas sobre el pliegue de entrenamiento",
    )


def stack_batch(images: torch.Tensor, indices, transform, device: torch.device) -> torch.Tensor:
    """Aplica las transformaciones por muestra y apila el lote en el dispositivo."""
    if len(indices) == 0:
        raise ValueError("Lote vacío")
    batch = torch.stack([transform(images[index]) for index in indices])
    return batch.to(device, non_blocking=False)


def tensor_loader(images: torch.Tensor, indices) -> torch.Tensor:
    """Vista previa del lote sin transformar (útil para explicabilidad)."""
    return images[list(indices)].to(torch.float32) / 255.0
