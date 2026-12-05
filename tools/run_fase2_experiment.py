"""Lanza un experimento real de la Fase 2 por la API y sigue su progreso (herramienta de operación)."""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8000/api"
TOKEN = None


def call(method: str, path: str, body=None, expect=200):
    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    request = urllib.request.Request(f"{BASE}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            payload = response.read()
            status = response.status
    except urllib.error.HTTPError as exc:
        payload = exc.read()
        status = exc.code
    if status != expect:
        print(f"ERROR {method} {path} -> {status}: {payload[:400]!r}")
        return None
    return json.loads(payload) if payload else None


PRESETS = {
    "referencia": {
        "name": "MobileNetV3-Large · validación anidada 5×3 (automática)",
        "description": (
            "Experimento de referencia de la Fase 2 sobre el dataset DEMO-COBERTURA: cinco folds "
            "externos, tres internos por fold y optimización con Optuna (2 trials), con aumento "
            "de datos completo y 64 px."
        ),
        "model": "mobilenet_v3_large",
        "mode": "auto",
        "hyperparameters": {
            "image_size": {"space": "fixed", "value": 64},
            "epochs": {"space": "int", "low": 10, "high": 12, "value": 10},
            "batch_size": {"space": "categorical", "choices": [16, 32], "value": 32},
            "lr": {"space": "float", "low": 0.0005, "high": 0.003, "log": True, "value": 0.001},
        },
        "resources": {"n_trials": 2, "device": "cpu"},
        "augmentation": {"horizontal_flip": True, "rotation": 10, "color_jitter": 0.2, "random_crop": True},
    },
    "limpio": {
        "name": "MobileNetV3-Large · configuración manual sin aumento agresivo",
        "description": (
            "Segundo experimento para comparar: misma validación anidada 5×3 pero con valores fijos, "
            "96 px, sin rotación ni color jitter y con early stopping amplio. Sirve para medir el "
            "efecto del aumento de datos sobre un dataset pequeño."
        ),
        "model": "mobilenet_v3_large",
        "mode": "manual",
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
        },
        "resources": {"n_trials": 1, "device": "cpu"},
        "augmentation": {"horizontal_flip": True, "rotation": 0, "color_jitter": 0.0, "random_crop": False},
    },
}


def main() -> int:
    global TOKEN
    login = call("POST", "/auth/login", {"email": "admin@symos.pe", "password": "Symos.Admin2025"})
    TOKEN = login["access_token"]

    preset_name = next((arg.split("=", 1)[1] for arg in sys.argv if arg.startswith("--preset=")), "referencia")
    preset = PRESETS.get(preset_name)
    if preset is None:
        print(f"Preset desconocido: {preset_name}")
        return 2

    payload = {
        "name": preset["name"],
        "description": preset["description"],
        "dataset_id": 2,
        "model": preset["model"],
        "mode": preset["mode"],
        "seed": 42,
        "hyperparameters": preset["hyperparameters"],
        "resources": preset["resources"],
        "nested_cv": {"outer_folds": 5, "inner_folds": 3, "objective": "f1_macro", "min_class_samples": 5},
        "transfer_learning": {"use_pretrained": True, "strategy": "partial", "unfreeze_blocks": 2},
        "augmentation": {**preset["augmentation"], "normalize": True},
    }
    experiment = call("POST", "/training/experiments", payload, expect=201)
    if not experiment:
        return 1
    print(f"experimento {experiment['id']} · {experiment['code']} · estado {experiment['status']}")
    follow = "--follow" in sys.argv
    if not follow:
        return 0
    while True:
        progress = call("GET", f"/training/experiments/{experiment['id']}/progress")
        print(
            f"{progress['status']:26s} {progress['progress']:5.1f}% · fold {progress['current_outer_fold']}"
            f" · trial {progress['current_trial']} · {progress['stage_detail'][:70]}"
        )
        if progress["terminal"]:
            break
        time.sleep(10)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
