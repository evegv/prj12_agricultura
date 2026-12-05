"""Lanza el tercer experimento de comparación (EfficientNet-B0) por la API."""
from __future__ import annotations

import json
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8000/api"


def call(method, path, body=None, token=None, expect=(200, 201)):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Accept": "application/json"}
    if body is not None:
        headers["Content-Type"] = "application/json; charset=utf-8"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(f"{BASE}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            payload = response.read()
            status = response.status
    except urllib.error.HTTPError as exc:
        payload = exc.read()
        status = exc.code
    if status not in expect:
        raise SystemExit(f"{method} {path} -> {status}: {payload[:500]!r}")
    return json.loads(payload) if payload else None


login = call("POST", "/auth/login", {"email": "admin@symos.pe", "password": "Symos.Admin2025"}, expect=(200,))
token = login["access_token"]

payload = {
    "name": "EfficientNet-B0 · configuración de comparación",
    "description": (
        "Tercer experimento para la Fase 3: misma validación anidada 5×3 y mismas particiones, "
        "con EfficientNet-B0 para comparar arquitecturas."
    ),
    "dataset_id": 2,
    "model": "efficientnet_b0",
    "mode": "manual",
    "seed": 42,
    "hyperparameters": {
        "image_size": {"space": "fixed", "value": 96},
        "epochs": {"space": "int", "low": 10, "high": 12, "value": 10},
        "batch_size": {"space": "categorical", "choices": [16, 32], "value": 32},
        "lr": {"space": "float", "low": 0.001, "high": 0.003, "value": 0.002},
        "weight_decay": {"space": "float", "low": 1e-6, "high": 1e-2, "value": 1e-4},
        "dropout": {"space": "float", "low": 0.1, "high": 0.5, "value": 0.2},
        "early_stopping": {"space": "int", "low": 5, "high": 10, "value": 10},
        "optimizer": {"space": "categorical", "choices": ["adamw", "adam", "sgd"], "value": "adamw"},
        "scheduler": {"space": "categorical", "choices": ["cosine", "plateau", "none"], "value": "cosine"},
        "label_smoothing": {"space": "float", "low": 0, "high": 0.2, "value": 0},
    },
    "transfer_learning": {
        "use_pretrained": True,
        "strategy": "partial",
        "unfreeze_blocks": 2,
        "backbone_lr_factor": 0.1,
    },
    "augmentation": {
        "horizontal_flip": True,
        "rotation": 0,
        "color_jitter": 0.0,
        "random_crop": False,
        "normalize": True,
    },
    "resources": {"n_trials": 1, "device": "cpu", "num_workers": 0},
    "nested_cv": {
        "outer_folds": 5,
        "inner_folds": 3,
        "objective": "f1_macro",
        "min_class_samples": 5,
        "splitter": "auto",
    },
}
experiment = call("POST", "/training/experiments", payload, token=token)
print(f"experimento {experiment['id']} · {experiment['code']} · {experiment['status']}")
