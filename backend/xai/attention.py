"""Mapas de atención para arquitecturas que los exponen realmente.

Se soportan dos familias:

* **Vision Transformer**: se recomputan las matrices de atención de cada capa a partir
  de la entrada capturada con un hook y de los pesos del módulo ``self_attention``;
  después se aplica *attention rollout* (Abnar y Zuidema, 2020) para obtener la
  atención efectiva del token CLS sobre los parches.
* **Atención por canal (Squeeze-and-Excitation)**: MobileNetV3 y EfficientNet exponen
  un vector de pesos por canal. Se devuelve ese vector como gráfico de barras; **no se
  convoluciona en un mapa espacial** porque no lo es.

Si la arquitectura no tiene mecanismos de atención identificables, la función devuelve
``None`` y el módulo lo declara: no se fabrican mapas.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import torch
import torch.nn.functional as F
from torch import nn

ATTENTION_MODELS = {"vit_b_16": "vit", "mobilenet_v3_large": "se", "efficientnet_b0": "se"}


@dataclass
class AttentionResult:
    kind: str                      # vit_rollout | vit_layer | vit_head | se_channel
    grid: np.ndarray               # [h, w] para ViT; [C] para SE
    layers: list[dict] = field(default_factory=list)
    heads: list[dict] = field(default_factory=list)
    stats: dict = field(default_factory=dict)
    note: str = ""


def attention_kind(model_code: str) -> str | None:
    return ATTENTION_MODELS.get(model_code)


def _entropy(values: np.ndarray) -> float:
    array = np.asarray(values, dtype=float).ravel()
    total = array.sum()
    if total <= 0:
        return 0.0
    probabilities = array / total
    probabilities = probabilities[probabilities > 0]
    return float(-(probabilities * np.log2(probabilities)).sum())


def _stats(grid: np.ndarray) -> dict:
    array = np.asarray(grid, dtype=float)
    return {
        "min": round(float(array.min()), 4),
        "max": round(float(array.max()), 4),
        "mean": round(float(array.mean()), 4),
        "std": round(float(array.std()), 4),
        "entropy": round(_entropy(array), 4),
        "size": int(array.size),
    }


def _attention_from_module(module: nn.MultiheadAttention, x: torch.Tensor) -> torch.Tensor:
    """Recomputa la matriz de atención (media por cabeza) a partir de la entrada."""
    embed_dim = module.embed_dim
    heads = module.num_heads
    head_dim = embed_dim // heads
    qkv = F.linear(x, module.in_proj_weight, module.in_proj_bias)
    query, key, _value = qkv.chunk(3, dim=-1)
    length, batch, _ = query.shape
    query = query.reshape(length, batch, heads, head_dim).permute(2, 1, 0, 3)
    key = key.reshape(length, batch, heads, head_dim).permute(2, 1, 0, 3)
    scores = torch.matmul(query, key.transpose(-2, -1)) / math.sqrt(head_dim)
    weights = torch.softmax(scores, dim=-1)          # (H, N, L, L)
    return weights


def _per_head_attention(module: nn.MultiheadAttention, x: torch.Tensor) -> torch.Tensor:
    embed_dim = module.embed_dim
    heads = module.num_heads
    head_dim = embed_dim // heads
    qkv = F.linear(x, module.in_proj_weight, module.in_proj_bias)
    query, key, _value = qkv.chunk(3, dim=-1)
    length, batch, _ = query.shape
    query = query.reshape(length, batch, heads, head_dim).permute(2, 1, 0, 3)
    key = key.reshape(length, batch, heads, head_dim).permute(2, 1, 0, 3)
    scores = torch.matmul(query, key.transpose(-2, -1)) / math.sqrt(head_dim)
    return torch.softmax(scores, dim=-1)             # (H, N, L, L)


def compute_vit(model: nn.Module, tensor: torch.Tensor) -> AttentionResult:
    """Attention rollout y atención por capa/cabeza para un Vision Transformer."""
    encoder = getattr(model, "encoder", None)
    if encoder is None or not hasattr(encoder, "layers"):
        raise ValueError("El modelo no es un Vision Transformer compatible")

    captured: dict[int, torch.Tensor] = {}
    handles = []
    for index, layer in enumerate(encoder.layers):
        module = getattr(layer, "self_attention", None)
        if module is None:
            continue
        def make_hook(position: int):
            def hook(_module, inputs, _output):
                captured[position] = inputs[0].detach()
            return hook
        handles.append(module.register_forward_hook(make_hook(index)))
    try:
        model.zero_grad(set_to_none=True)
        with torch.no_grad():
            model(tensor)
    finally:
        for handle in handles:
            handle.remove()

    length = next(iter(captured.values())).shape[0] if captured else 0
    patch_tokens = length - 1
    side = int(round(math.sqrt(patch_tokens))) if patch_tokens > 0 else 0
    if side <= 0:
        raise ValueError("No se pudieron recuperar los tokens del transformer")
    if side * side != patch_tokens:
        raise ValueError(
            f"El número de parches ({patch_tokens}) no forma una rejilla cuadrada: no se puede "
            "reconstruir el mapa espacial de atención"
        )

    identity = torch.eye(length)
    rollout = torch.eye(length)
    layers: list[dict] = []
    heads_info: list[dict] = []
    for index in sorted(captured):
        module = getattr(encoder.layers[index], "self_attention")
        weights = _attention_from_module(module, captured[index])[0].mean(dim=0)  # (L,L)
        augmented = weights + identity
        augmented = augmented / augmented.sum(dim=-1, keepdim=True)
        rollout = augmented @ rollout
        layer_map = weights[0, 1:].detach().cpu().numpy().reshape(side, side)
        layer_map = layer_map / layer_map.max() if layer_map.max() > 0 else layer_map
        layers.append(
            {
                "layer_index": index,
                "grid": layer_map,
                "stats": _stats(layer_map),
            }
        )
        heads = _per_head_attention(module, captured[index])  # (H, N, L, L)
        for head_index in range(heads.shape[0]):
            head_map = heads[head_index, 0, 0, 1:].detach().cpu().numpy().reshape(side, side)
            if head_map.max() > 0:
                head_map = head_map / head_map.max()
            heads_info.append(
                {
                    "layer_index": index,
                    "head_index": head_index,
                    "grid": head_map,
                    "stats": _stats(head_map),
                }
            )

    effective = rollout[0, 1:].detach().cpu().numpy().reshape(side, side)
    if effective.max() > effective.min():
        effective = (effective - effective.min()) / (effective.max() - effective.min())
    return AttentionResult(
        kind="vit_rollout",
        grid=effective,
        layers=layers,
        heads=heads_info,
        stats=_stats(effective),
        note=(
            "Attention rollout de todas las capas: atención efectiva del token CLS sobre los "
            "parches de la imagen. Se muestran además la atención por capa y por cabeza."
        ),
    )


def compute_se_channels_with_input(model: nn.Module, tensor: torch.Tensor) -> AttentionResult:
    """Ejecuta el modelo y devuelve los vectores de atención por canal de cada bloque SE.

    El peso por canal se obtiene de forma exacta: en un bloque Squeeze-and-Excitation la
    salida es ``scale * input`` con ``scale`` constante en el espacio, de modo que
    ``sum(output_c) / sum(input_c) = scale_c``. Así funciona con cualquier versión de
    torchvision, sin depender del nombre de los submódulos internos.
    """
    from torchvision.ops.misc import SqueezeExcitation

    captured: list[dict] = []
    handles = []
    for name, module in model.named_modules():
        if not isinstance(module, SqueezeExcitation):
            continue

        def make_hook(layer_name: str):
            def hook(_module, inputs, output):
                source = inputs[0].detach().float()
                result = output.detach().float()
                if source.dim() != 4 or result.dim() != 4:
                    return
                numerator = result.sum(dim=(0, 2, 3))
                denominator = source.sum(dim=(0, 2, 3)).abs().clamp_min(1e-6)
                values = (numerator / denominator).cpu().numpy()
                captured.append({"layer": layer_name, "channels": values})
            return hook

        handles.append(module.register_forward_hook(make_hook(name)))
    if not handles:
        raise ValueError("La arquitectura no expone módulos Squeeze-and-Excitation")
    try:
        model.zero_grad(set_to_none=True)
        with torch.no_grad():
            model(tensor)
    finally:
        for handle in handles:
            handle.remove()

    layers = []
    for item in captured:
        values = np.asarray(item["channels"], dtype=float)
        layers.append(
            {
                "layer": item["layer"],
                "channels": values,
                "stats": _stats(values),
                "active_channels": int((values > values.mean()).sum()),
                "total_channels": int(values.size),
            }
        )
    first = layers[0]["channels"] if layers else np.zeros(0)
    return AttentionResult(
        kind="se_channel",
        grid=first,
        layers=layers,
        heads=[],
        stats=_stats(first) if first.size else {},
        note=(
            "Atención por canal (Squeeze-and-Excitation): indica qué canales se amplifican, "
            "no qué regiones espaciales. No se convierte en mapa espacial porque no lo es."
        ),
    )


def compute(model: nn.Module, tensor: torch.Tensor, model_code: str) -> AttentionResult | None:
    kind = attention_kind(model_code)
    if kind == "vit":
        return compute_vit(model, tensor)
    if kind == "se":
        return compute_se_channels_with_input(model, tensor)
    return None
