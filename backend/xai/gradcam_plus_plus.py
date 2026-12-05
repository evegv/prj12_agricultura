"""Grad-CAM++ (Chattopadhyay et al., 2018) implementado sobre hooks de PyTorch.

Se calcula la ponderación por píxel de la región de la última capa convolucional:

    α_ij^kc = g_ij^kc / (2·g_ij^kc² + Σ_ab A_ab^kc · g_ab^kc³)
    w_k^c   = Σ_ij relu(α_ij^kc) · relu(g_ij^kc)
    L^c     = relu(Σ_k w_k^c · A^k)

El resultado se normaliza a [0,1] y se devuelve junto con las activaciones para poder
generar máscaras. No se modifica ningún peso del modelo.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import torch
from torch import nn


@dataclass
class GradCamResult:
    heatmap: np.ndarray          # [H, W] en [0, 1]
    raw: np.ndarray              # valores sin normalizar
    activations: np.ndarray      # [C, h, w]
    gradients: np.ndarray        # [C, h, w]
    class_index: int
    layer_name: str
    algorithm: str


def _activation_map(tensor: torch.Tensor) -> torch.Tensor:
    if tensor.dim() == 4:
        return tensor
    tokens = tensor[:, 1:, :]
    side = int(round(tokens.shape[1] ** 0.5))
    side = max(1, side)
    tokens = tokens[:, : side * side, :]
    batch, _n, channels = tokens.shape
    return tokens.reshape(batch, side, side, channels).permute(0, 3, 1, 2).contiguous()


def compute(
    model: nn.Module,
    tensor: torch.Tensor,
    target_layer: nn.Module,
    layer_name: str,
    class_index: int | None = None,
) -> GradCamResult:
    """Calcula el mapa Grad-CAM++ para la clase indicada (o la predicha)."""
    store: dict[str, torch.Tensor] = {}

    def forward_hook(_module, _inputs, output):
        store["activations"] = output.detach()

    def backward_hook(_module, _grad_input, grad_output):
        store["gradients"] = grad_output[0].detach()

    handle_forward = target_layer.register_forward_hook(forward_hook)
    handle_backward = target_layer.register_full_backward_hook(backward_hook)
    try:
        model.zero_grad(set_to_none=True)
        output = model(tensor)
        predicted = int(output.argmax(dim=1).item()) if class_index is None else int(class_index)
        score = output[0, predicted]
        score.backward(retain_graph=False)
        activations = _activation_map(store["activations"])[0]      # [C,h,w]
        gradients = _activation_map(store["gradients"])[0]          # [C,h,w]
    finally:
        handle_forward.remove()
        handle_backward.remove()

    activations = torch.relu(activations)
    gradients = gradients
    grad2 = gradients ** 2
    grad3 = gradients ** 3
    spatial_sum = (activations * grad3).sum(dim=(1, 2), keepdim=True)
    denominator = 2 * grad2 + spatial_sum
    denominator = torch.where(
        denominator.abs() < 1e-8, torch.full_like(denominator, 1e-8), denominator
    )
    alpha = gradients / denominator
    weights = (alpha * torch.relu(gradients)).sum(dim=(1, 2))       # [C]
    cam = torch.relu((weights[:, None, None] * activations).sum(dim=0))  # [h,w]
    raw = cam.detach().cpu().numpy()
    if raw.max() > raw.min():
        normalized = (raw - raw.min()) / (raw.max() - raw.min())
    else:
        normalized = np.zeros_like(raw)
    return GradCamResult(
        heatmap=normalized.astype(np.float32),
        raw=raw.astype(np.float32),
        activations=activations.detach().cpu().numpy(),
        gradients=gradients.detach().cpu().numpy(),
        class_index=predicted,
        layer_name=layer_name,
        algorithm="grad_cam_plus_plus",
    )


def _candidates(model: nn.Module, model_code: str) -> list[tuple[str, nn.Module]]:
    if model_code == "resnet50":
        return [(name, getattr(model, name)) for name in ("layer2", "layer3", "layer4") if hasattr(model, name)]
    if model_code == "vit_b_16":
        encoder = getattr(model, "encoder", None)
        if encoder is not None and hasattr(encoder, "layers"):
            return [(f"encoder.layers.{index}", layer) for index, layer in enumerate(encoder.layers)]
        return []
    module = getattr(model, "features", None)
    if isinstance(module, nn.Sequential):
        return [(f"features.{index}", block) for index, block in enumerate(module)]
    return []


def pick_layer(model: nn.Module, model_code: str, image_size: int, min_side: int = 6) -> tuple[nn.Module, str]:
    """Elige la capa más profunda que conserve al menos ``min_side`` píxeles de lado.

    Con imágenes pequeñas la última capa convolucional puede quedar en 3×3, lo que produce
    mapas ilegibles; en ese caso se retrocede hasta la capa con resolución suficiente.
    """
    candidates = _candidates(model, model_code)
    if not candidates:
        return target_layer_for(model, model_code)
    shapes: dict[str, tuple[int, int] | None] = {}
    handles = []
    for name, module in candidates:
        handles.append(
            module.register_forward_hook(
                lambda _m, _i, output, _n=name: shapes.__setitem__(
                    _n, tuple(output.shape[-2:]) if hasattr(output, "shape") and output.dim() == 4 else None
                )
            )
        )
    try:
        with torch.no_grad():
            model(torch.zeros(1, 3, image_size, image_size))
    except Exception:  # noqa: BLE001 - si falla la sonda se usa la capa por defecto
        pass
    finally:
        for handle in handles:
            handle.remove()
    chosen: tuple[str, nn.Module] | None = None
    for name, module in candidates:
        shape = shapes.get(name)
        if shape and min(shape) >= min_side:
            chosen = (name, module)
    if chosen is None:
        return candidates[-1][1], candidates[-1][0]
    return chosen[1], chosen[0]


def target_layer_for(model: nn.Module, model_code: str) -> tuple[nn.Module, str]:
    """Devuelve la última capa convolucional útil y su nombre legible."""
    mapping = {
        "resnet50": ("layer4", "layer4 (último bloque residual)"),
        "efficientnet_b0": ("features", "features[-1] (último bloque MBConv)"),
        "mobilenet_v3_large": ("features", "features[-1] (último bloque)"),
        "densenet121": ("features", "features[-1] (transición final)"),
        "convnext_tiny": ("features", "features[-1] (último stage)"),
        "vit_b_16": ("encoder", "encoder (última capa del transformer)"),
    }
    attribute, label = mapping.get(model_code, ("features", "features"))
    module = getattr(model, attribute, None)
    if module is None:
        raise ValueError(f"No se encontró una capa objetivo para {model_code}")
    if isinstance(module, nn.Sequential) and len(module) > 0:
        return module[-1], label
    if model_code == "vit_b_16" and isinstance(module, nn.Sequential) and len(module) > 0:
        return module[-1], label
    return module, label


def available_layers(model: nn.Module, model_code: str) -> list[dict]:
    """Capas candidatas para el selector de la interfaz."""
    options = [
        {"value": "auto", "label": "Automática (última capa convolucional)"},
    ]
    if model_code == "resnet50":
        for name in ("layer2", "layer3", "layer4"):
            options.append({"value": name, "label": name})
    elif model_code in {"efficientnet_b0", "mobilenet_v3_large", "densenet121", "convnext_tiny"}:
        module = getattr(model, "features", None)
        if isinstance(module, nn.Sequential):
            for index in range(len(module)):
                options.append({"value": f"features.{index}", "label": f"features[{index}]"})
    elif model_code == "vit_b_16":
        module = getattr(model, "encoder", None)
        if module is not None and hasattr(module, "layers"):
            for index in range(len(module.layers)):
                options.append({"value": f"encoder.layers.{index}", "label": f"Encoder layer {index}"})
    return options


def resolve_layer(
    model: nn.Module, model_code: str, value: str, image_size: int | None = None
) -> tuple[nn.Module, str]:
    if not value or value == "auto":
        if image_size:
            return pick_layer(model, model_code, image_size)
        return target_layer_for(model, model_code)
    current: nn.Module = model
    for part in value.split("."):
        if part.isdigit():
            current = current[int(part)]  # type: ignore[index]
        else:
            current = getattr(current, part)
    return current, value
