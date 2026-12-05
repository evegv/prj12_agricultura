"""Analítica de estudios Optuna (Fase 7).

Calcula estadísticas, series de optimización, importancia de hiperparámetros, coordenadas
paralelas, contornos, dispersión, EDF y comparación de estudios.

Regla: si una visualización no puede calcularse (pocos trials, un solo parámetro, espacio
categórico), se devuelve un mensaje explicativo y `available=False`. Nunca se generan datos
artificiales para rellenar un gráfico.
"""
from __future__ import annotations

from itertools import combinations

import numpy as np


def _trials(optuna_study):
    return optuna_study.get_trials(deepcopy=False)


def _complete(optuna_study):
    return [trial for trial in _trials(optuna_study) if trial.value is not None and trial.state.name == "COMPLETE"]


def stats(optuna_study) -> dict:
    trials = _trials(optuna_study)
    complete = _complete(optuna_study)
    pruned = [trial for trial in trials if trial.state.name == "PRUNED"]
    failed = [trial for trial in trials if trial.state.name == "FAIL"]
    running = [trial for trial in trials if trial.state.name == "RUNNING"]
    waiting = [trial for trial in trials if trial.state.name == "WAITING"]
    values = np.asarray([trial.value for trial in complete], dtype=float)
    durations = [trial.duration.total_seconds() for trial in complete if trial.duration]
    best = optuna_study.best_trial if complete else None
    return {
        "trials": len(trials),
        "complete": len(complete),
        "pruned": len(pruned),
        "failed": len(failed),
        "running": len(running),
        "waiting": len(waiting),
        "best_value": float(values.max() if optuna_study.direction.name == "MAXIMIZE" else values.min()) if values.size else None,
        "worst_value": float(values.min() if optuna_study.direction.name == "MAXIMIZE" else values.max()) if values.size else None,
        "mean": round(float(values.mean()), 4) if values.size else None,
        "median": round(float(np.median(values)), 4) if values.size else None,
        "std": round(float(values.std(ddof=1)), 4) if values.size > 1 else 0.0 if values.size else None,
        "mean_duration_s": round(float(np.mean(durations)), 2) if durations else None,
        "total_duration_s": round(float(sum(trial.duration.total_seconds() for trial in trials if trial.duration)), 2),
        "best_trial": best.number if best else None,
        "best_params": best.params if best else {},
        "direction": optuna_study.direction.name.lower(),
        "note": (
            "Las estadísticas describen únicamente los trials COMPLETE. Los trials PRUNED se "
            "detuvieron por estrategia y no son fallos; los FAIL sí requieren revisión."
        ),
    }


def history(optuna_study) -> dict:
    complete = sorted(_complete(optuna_study), key=lambda trial: trial.number)
    if not complete:
        return {"available": False, "reason": "Aún no hay trials completados."}
    maximize = optuna_study.direction.name == "MAXIMIZE"
    best = None
    series = []
    for trial in complete:
        value = float(trial.value)
        if best is None:
            best = value
        elif maximize:
            best = max(best, value)
        else:
            best = min(best, value)
        series.append({
            "trial": trial.number,
            "value": round(value, 6),
            "best": round(best, 6),
            "duration": round(trial.duration.total_seconds(), 2) if trial.duration else None,
            "state": trial.state.name,
        })
    return {
        "available": True,
        "series": series,
        "best": round(best, 6),
        "direction": "maximize" if maximize else "minimize",
        "note": "La línea escalonada muestra el mejor valor acumulado; la dispersión, el valor de cada trial.",
    }


def importance(optuna_study, params: list[dict]) -> dict:
    candidates = [param["name"] for param in params if not param.get("condition_param")]
    complete = _complete(optuna_study)
    if len(candidates) < 2:
        return {
            "available": False,
            "reason": "La importancia requiere al menos dos hiperparámetros en el espacio de búsqueda.",
        }
    if len(complete) < 4:
        return {
            "available": False,
            "reason": f"Se necesitan al menos 4 trials completados; hay {len(complete)}.",
        }
    try:
        from optuna.importance import get_param_importances

        values = get_param_importances(optuna_study)
        rows = [
            {"param": name, "importance": round(float(value), 4)}
            for name, value in sorted(values.items(), key=lambda pair: pair[1], reverse=True)
        ]
        return {
            "available": True,
            "items": rows,
            "method": "Mean Decrease Impurity (Optuna)",
            "note": (
                "La importancia mide cuánto contribuye cada hiperparámetro a la variación del objetivo "
                "según el evaluador de Optuna. No es una relación causal ni un efecto aislado: los "
                "hiperparámetros pueden estar correlacionados entre sí."
            ),
        }
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "reason": f"No se pudo calcular la importancia: {exc}"}


def parallel_coordinates(optuna_study, params: list[dict], max_trials: int = 40) -> dict:
    complete = sorted(_complete(optuna_study), key=lambda trial: trial.number)[:max_trials]
    names = [param["name"] for param in params if not param.get("condition_param")]
    if not complete or not names:
        return {"available": False, "reason": "No hay trials completados o el espacio está vacío."}
    rows = []
    for trial in complete:
        row = {"trial": trial.number, "value": round(float(trial.value), 6)}
        for name in names:
            value = trial.params.get(name)
            if isinstance(value, (int, float, np.integer, np.floating)):
                row[name] = float(value)
            else:
                row[name] = str(value) if value is not None else None
        rows.append(row)
    return {
        "available": True,
        "params": names,
        "rows": rows,
        "note": "Cada línea es un trial; los ejes son hiperparámetros y el color representa el valor objetivo.",
    }


def scatter(optuna_study, param_name: str) -> dict:
    complete = _complete(optuna_study)
    if not complete:
        return {"available": False, "reason": "No hay trials completados."}
    points = []
    for trial in complete:
        value = trial.params.get(param_name)
        if value is None:
            continue
        points.append({
            "param": float(value) if isinstance(value, (int, float, np.integer, np.floating)) else str(value),
            "value": round(float(trial.value), 6),
            "trial": trial.number,
            "numeric": isinstance(value, (int, float, np.integer, np.floating)),
        })
    if not points:
        return {"available": False, "reason": f"Ningún trial completado usó «{param_name}»."}
    return {"available": True, "param": param_name, "points": points}


def contour(optuna_study, x_param: str, y_param: str, resolution: int = 10) -> dict:
    complete = _complete(optuna_study)
    pairs = []
    for trial in complete:
        x_value = trial.params.get(x_param)
        y_value = trial.params.get(y_param)
        if isinstance(x_value, (int, float, np.integer, np.floating)) and isinstance(y_value, (int, float, np.integer, np.floating)):
            pairs.append((float(x_value), float(y_value), float(trial.value)))
    if len(pairs) < 6:
        return {
            "available": False,
            "reason": (
                f"El contorno requiere al menos 6 trials con ambos parámetros numéricos; "
                f"hay {len(pairs)}."
            ),
        }
    x_values = np.asarray([pair[0] for pair in pairs])
    y_values = np.asarray([pair[1] for pair in pairs])
    objective = np.asarray([pair[2] for pair in pairs])
    x_edges = np.linspace(x_values.min(), x_values.max(), resolution + 1)
    y_edges = np.linspace(y_values.min(), y_values.max(), resolution + 1)
    grid = np.full((resolution, resolution), np.nan)
    for row in range(resolution):
        for column in range(resolution):
            mask = (
                (x_values >= x_edges[column]) & (x_values <= x_edges[column + 1])
                & (y_values >= y_edges[row]) & (y_values <= y_edges[row + 1])
            )
            if mask.sum():
                grid[row, column] = float(objective[mask].mean())
    return {
        "available": True,
        "x_param": x_param,
        "y_param": y_param,
        "x_edges": [round(float(value), 6) for value in x_edges],
        "y_edges": [round(float(value), 6) for value in y_edges],
        "grid": [[None if np.isnan(value) else round(float(value), 6) for value in line] for line in grid],
        "note": "Cada celda es el valor medio del objetivo de los trials que caen en ese intervalo; vacío = sin trials.",
    }


def edf(optuna_study) -> dict:
    complete = _complete(optuna_study)
    values = np.asarray([float(trial.value) for trial in complete])
    if values.size < 3:
        return {"available": False, "reason": "La EDF requiere al menos 3 trials completados."}
    ordered = np.sort(values)
    cumulative = np.arange(1, values.size + 1) / values.size
    return {
        "available": True,
        "points": [{"value": round(float(value), 6), "fraction": round(float(fraction), 4)} for value, fraction in zip(ordered, cumulative)],
        "note": "La función de distribución empírica muestra qué proporción de trials queda por debajo de cada valor.",
    }


def best_configurations(optuna_study, limit: int = 10) -> dict:
    complete = _complete(optuna_study)
    if not complete:
        return {"available": False, "reason": "No hay trials completados."}
    reverse = optuna_study.direction.name == "MAXIMIZE"
    ordered = sorted(complete, key=lambda trial: trial.value, reverse=reverse)[:limit]
    return {
        "available": True,
        "rows": [
            {
                "rank": position,
                "trial": trial.number,
                "value": round(float(trial.value), 6),
                "params": trial.params,
                "duration": round(trial.duration.total_seconds(), 2) if trial.duration else None,
                "state": trial.state.name,
            }
            for position, trial in enumerate(ordered, start=1)
        ],
        "note": "El ranking se ordena por el valor objetivo en la dirección del estudio.",
    }


def trial_detail(optuna_study, number: int) -> dict | None:
    trial = optuna_study.get_trials(deepcopy=False)[number] if number < len(optuna_study.get_trials(deepcopy=False)) else None
    if trial is None:
        return None
    return {
        "number": trial.number,
        "state": trial.state.name,
        "value": trial.value,
        "params": trial.params,
        "distributions": {name: str(distribution) for name, distribution in trial.distributions.items()},
        "user_attrs": trial.user_attrs,
        "intermediate": [{"step": step, "value": round(float(value), 6)} for step, value in sorted(trial.intermediate_values.items())],
        "started_at": trial.datetime_start.isoformat() if trial.datetime_start else None,
        "finished_at": trial.datetime_complete.isoformat() if trial.datetime_complete else None,
        "duration": round(trial.duration.total_seconds(), 2) if trial.duration else None,
    }


def comparison(studies: list[dict]) -> dict:
    if len(studies) < 2:
        return {"available": False, "reason": "Seleccione al menos dos estudios para comparar."}
    rows = [
        {
            "id": study["id"],
            "code": study["code"],
            "name": study["name"],
            "model_code": study["model_code"],
            "dataset_id": study["dataset_id"],
            "metric": study["metric"],
            "direction": study["direction"],
            "sampler": study["sampler"],
            "max_trials": study["max_trials"],
            "complete": study.get("trials_done", 0),
            "best_value": study.get("best_value"),
            "elapsed_s": study.get("elapsed_s"),
            "best_params": study.get("best_params") or {},
        }
        for study in studies
    ]
    warnings = []
    if len({row["dataset_id"] for row in rows}) > 1:
        warnings.append("Los estudios usan datasets distintos: no son directamente comparables.")
    if len({row["metric"] for row in rows}) > 1:
        warnings.append("La métrica objetivo difiere entre estudios.")
    if len({row["direction"] for row in rows}) > 1:
        warnings.append("La dirección de optimización difiere (maximizar y minimizar no son comparables).")
    if len({row["model_code"] for row in rows}) > 1:
        warnings.append("Los estudios optimizan modelos distintos.")
    return {
        "available": True,
        "rows": rows,
        "warnings": warnings,
        "comparable": not warnings,
        "note": (
            "Dos estudios solo son comparables si coinciden el dataset, la métrica, la dirección y el "
            "protocolo de validación."
        ),
    }


def parameter_pairs(params: list[dict]) -> list[tuple[str, str]]:
    numeric = [
        param["name"] for param in params
        if not param.get("condition_param") and param["param_type"] in {"float", "int", "log_float", "log_int"}
    ]
    return list(combinations(numeric, 2))
