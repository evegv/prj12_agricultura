"""Integración con Optuna: espacios de búsqueda, sampler y pruner.

En modo automático cada trial propone una configuración dentro de los rangos
configurados. En modo manual hay un único trial con los valores fijados por el
usuario: el procedimiento de validación anidada es idéntico.
"""
from __future__ import annotations

from typing import Any

import optuna

optuna.logging.set_verbosity(optuna.logging.WARNING)


def create_study(seed: int, direction: str = "maximize", sampler_name: str = "tpe", pruner_name: str = "median"):
    sampler = optuna.samplers.TPESampler(seed=seed, n_startup_trials=3)
    pruner = None
    if pruner_name == "median":
        pruner = optuna.pruners.MedianPruner(n_startup_trials=3, n_warmup_steps=0)
    return optuna.create_study(direction=direction, sampler=sampler, pruner=pruner)


def suggest_hyperparameters(trial: optuna.Trial, hyperparameters: dict, mode: str) -> dict[str, Any]:
    """Devuelve la configuración efectiva del trial."""
    params: dict[str, Any] = {}
    for key, spec in hyperparameters.items():
        if mode == "manual" or spec.get("space") == "fixed":
            params[key] = spec.get("value")
            continue
        space = spec.get("space")
        if space == "float":
            params[key] = trial.suggest_float(
                key, float(spec["low"]), float(spec["high"]), log=bool(spec.get("log"))
            )
        elif space == "int":
            params[key] = trial.suggest_int(key, int(spec["low"]), int(spec["high"]))
        elif space == "categorical":
            params[key] = trial.suggest_categorical(key, list(spec["choices"]))
        else:
            params[key] = spec.get("value")
    return params


def describe_space(hyperparameters: dict, mode: str) -> list[dict]:
    """Representación del espacio para mostrarlo en la interfaz y en el reporte."""
    rows = []
    for key, spec in hyperparameters.items():
        if mode == "manual" or spec.get("space") == "fixed":
            rows.append({"field": key, "mode": "fijo", "value": spec.get("value")})
        elif spec["space"] == "categorical":
            rows.append({"field": key, "mode": "categórico", "value": spec["choices"]})
        else:
            rows.append(
                {
                    "field": key,
                    "mode": spec["space"],
                    "value": f"{spec['low']}–{spec['high']}" + (" (log)" if spec.get("log") else ""),
                }
            )
    return rows
