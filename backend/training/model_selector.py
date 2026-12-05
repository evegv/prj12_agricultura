"""Construcción de las arquitecturas con transfer learning desde ImageNet."""
from __future__ import annotations

import time
from typing import Any

import torch
from torch import nn

#: Arquitectura -> (constructor, enum de pesos, tipo de cabeza)
_REGISTRY: dict[str, dict[str, Any]] = {}


def _register() -> None:
    import torchvision.models as models

    _REGISTRY.update(
        {
            "resnet50": {
                "builder": models.resnet50,
                "weights": models.ResNet50_Weights.IMAGENET1K_V2,
                "head": "fc",
                "backbone_attr": None,
            },
            "efficientnet_b0": {
                "builder": models.efficientnet_b0,
                "weights": models.EfficientNet_B0_Weights.IMAGENET1K_V1,
                "head": "classifier",
                "backbone_attr": "features",
            },
            "mobilenet_v3_large": {
                "builder": models.mobilenet_v3_large,
                "weights": models.MobileNet_V3_Large_Weights.IMAGENET1K_V2,
                "head": "classifier",
                "backbone_attr": "features",
            },
            "densenet121": {
                "builder": models.densenet121,
                "weights": models.DenseNet121_Weights.IMAGENET1K_V1,
                "head": "classifier",
                "backbone_attr": "features",
            },
            "convnext_tiny": {
                "builder": models.convnext_tiny,
                "weights": models.ConvNeXt_Tiny_Weights.IMAGENET1K_V1,
                "head": "classifier_sequential",
                "backbone_attr": "features",
            },
            "vit_b_16": {
                "builder": models.vit_b_16,
                "weights": models.ViT_B_16_Weights.IMAGENET1K_V1,
                "head": "vit_head",
                "backbone_attr": None,
            },
        }
    )


def available_models() -> list[str]:
    if not _REGISTRY:
        _register()
    return sorted(_REGISTRY)


def _replace_head(model: nn.Module, code: str, n_classes: int, dropout: float) -> nn.Module:
    info = _REGISTRY[code]
    kind = info["head"]
    if kind == "fc":
        in_features = model.fc.in_features
        model.fc = nn.Sequential(nn.Dropout(dropout), nn.Linear(in_features, n_classes))
        return model.fc
    if kind == "classifier":
        last = model.classifier[-1]
        in_features = last.in_features
        model.classifier[-1] = nn.Linear(in_features, n_classes)
        # El dropout del clasificador se ajusta si existe
        for module in model.classifier:
            if isinstance(module, nn.Dropout):
                module.p = dropout
        return model.classifier[-1]
    if kind == "classifier_sequential":
        last = model.classifier[-1]
        in_features = last.in_features
        model.classifier[-1] = nn.Linear(in_features, n_classes)
        return model.classifier[-1]
    if kind == "vit_head":
        in_features = model.heads.head.in_features
        model.heads.head = nn.Linear(in_features, n_classes)
        return model.heads.head
    raise ValueError(f"Cabeza desconocida para {code}")


def _backbone_children(model: nn.Module, code: str) -> list[tuple[str, nn.Module]]:
    attr = _REGISTRY[code]["backbone_attr"]
    if not attr:
        return []
    module = getattr(model, attr, None)
    if module is None:
        return []
    return list(module.named_children())


def build_model(
    code: str,
    n_classes: int,
    dropout: float = 0.3,
    use_pretrained: bool = True,
    strategy: str = "partial",
    unfreeze_blocks: int = 2,
) -> tuple[nn.Module, nn.Module, dict]:
    """Crea el modelo con la estrategia de transfer learning indicada.

    Devuelve (modelo, cabeza clasificadora, informe). El informe indica parámetros
    totales y entrenables, si se pudo cargar el peso preentrenado y advertencias.
    """
    if not _REGISTRY:
        _register()
    if code not in _REGISTRY:
        raise ValueError(f"Modelo no soportado: {code}")
    info = _REGISTRY[code]
    warnings: list[str] = []
    pretrained_used = False
    started = time.perf_counter()
    if use_pretrained:
        try:
            model = info["builder"](weights=info["weights"])
            pretrained_used = True
        except Exception as exc:  # noqa: BLE001 - sin red se entrena desde cero
            warnings.append(
                f"No se pudieron descargar los pesos preentrenados ({type(exc).__name__}); "
                "el modelo se inicializa aleatoriamente."
            )
            model = info["builder"](weights=None)
    else:
        model = info["builder"](weights=None)

    head = _replace_head(model, code, n_classes, dropout)

    total_params = sum(p.numel() for p in model.parameters())
    trainable = 0
    if strategy == "full" or not pretrained_used:
        for parameter in model.parameters():
            parameter.requires_grad = True
    else:
        for parameter in model.parameters():
            parameter.requires_grad = False
        for parameter in head.parameters():
            parameter.requires_grad = True
        if strategy == "partial":
            children = _backbone_children(model, code)
            for _name, module in children[-int(unfreeze_blocks):] if unfreeze_blocks else []:
                for parameter in module.parameters():
                    parameter.requires_grad = True
        # La normalización por lotes se mantiene congelada si su bloque está congelado.
    for parameter in model.parameters():
        if parameter.requires_grad:
            trainable += parameter.numel()

    return model, head, {
        "model": code,
        "classes": n_classes,
        "total_parameters": int(total_params),
        "trainable_parameters": int(trainable),
        "pretrained_used": pretrained_used,
        "strategy": strategy,
        "unfreeze_blocks": unfreeze_blocks,
        "dropout": dropout,
        "warnings": warnings,
        "build_seconds": round(time.perf_counter() - started, 3),
    }


def param_groups(model: nn.Module, head: nn.Module, lr: float, backbone_factor: float, weight_decay: float):
    """Learning rate diferenciado entre backbone y clasificador."""
    head_ids = {id(parameter) for parameter in head.parameters()}
    backbone = [p for p in model.parameters() if p.requires_grad and id(p) not in head_ids]
    classifier = [p for p in model.parameters() if p.requires_grad and id(p) in head_ids]
    groups = []
    if backbone:
        groups.append({"params": backbone, "lr": lr * backbone_factor, "weight_decay": weight_decay})
    if classifier:
        groups.append({"params": classifier, "lr": lr, "weight_decay": weight_decay})
    if not groups:
        raise ValueError("El modelo no tiene parámetros entrenables con la estrategia elegida")
    return groups


def find_gradcam_target(model: nn.Module, code: str) -> nn.Module:
    """Última capa convolucional útil para Grad-CAM."""
    candidate_attrs = {
        "resnet50": "layer4",
        "efficientnet_b0": "features",
        "mobilenet_v3_large": "features",
        "densenet121": "features",
        "convnext_tiny": "features",
        "vit_b_16": "encoder",
    }
    attr = candidate_attrs.get(code)
    module = getattr(model, attr, None)
    if module is None:
        raise ValueError(f"No se encontró una capa objetivo para Grad-CAM en {code}")
    if isinstance(module, nn.Sequential) and len(module) > 0:
        return module[-1]
    return module
