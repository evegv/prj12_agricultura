"""Mide el coste real de entrenamiento en este equipo (CPU) por arquitectura.

Uso: python tools/bench_models.py
"""
from __future__ import annotations

import os
import time

import torch
import torchvision

torch.set_num_threads(max(1, (os.cpu_count() or 2)))

MODELS = {
    "resnet50": (torchvision.models.resnet50, torchvision.models.ResNet50_Weights),
    "efficientnet_b0": (torchvision.models.efficientnet_b0, torchvision.models.EfficientNet_B0_Weights),
    "mobilenet_v3_large": (torchvision.models.mobilenet_v3_large, torchvision.models.MobileNet_V3_Large_Weights),
    "densenet121": (torchvision.models.densenet121, torchvision.models.DenseNet121_Weights),
    "convnext_tiny": (torchvision.models.convnext_tiny, torchvision.models.ConvNeXt_Tiny_Weights),
}


def bench(builder, size: int, batch: int, classes: int, steps: int = 3) -> tuple[float, float]:
    model = builder(weights=None)
    if hasattr(model, "fc"):
        model.fc = torch.nn.Linear(model.fc.in_features, classes)
    elif hasattr(model, "classifier"):
        last = model.classifier[-1]
        model.classifier[-1] = torch.nn.Linear(last.in_features, classes)
    model.train()
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-4)
    criterion = torch.nn.CrossEntropyLoss()
    x = torch.randn(batch, 3, size, size)
    y = torch.randint(0, classes, (batch,))
    start = time.perf_counter()
    for _ in range(steps):
        optimizer.zero_grad()
        loss = criterion(model(x), y)
        loss.backward()
        optimizer.step()
    elapsed = (time.perf_counter() - start) / steps
    params = sum(p.numel() for p in model.parameters()) / 1e6
    return params, elapsed


if __name__ == "__main__":
    print(f"hilos={torch.get_num_threads()} cuda={torch.cuda.is_available()}")
    for name, (builder, _weights) in MODELS.items():
        for size in (96, 128):
            params, seconds = bench(builder, size, 32, 4)
            print(f"{name:20s} {size}px  {params:7.2f} M params  {seconds:6.3f} s/paso (batch 32)")
