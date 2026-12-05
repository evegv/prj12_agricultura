"""Espacio de búsqueda de la Fase 7: definición, validación y distribución de hiperparámetros.

El espacio se valida **antes** de crear el estudio: tipos, límites coherentes, opciones
categóricas no vacías, nombres únicos, condiciones que apunten a parámetros existentes y
compatibilidad con la función objetivo autorizada.

Optuna no ejecuta código del usuario: aquí solo se traducen filas de la base a objetos
`suggest_*` con nombre y rango controlados.
"""
from __future__ import annotations

from typing import Any

PARAM_TYPES = ("float", "int", "categorical", "log_float", "log_int")

SAMPLERS = {
    "tpe": {
        "label": "TPE (Tree-structured Parzen Estimator)",
        "description": "Modelo bayesiano que propone valores a partir de los mejores y peores ensayos.",
        "recommendation": "Opción por defecto: buena con espacios mixtos y pocos ensayos.",
        "params": ["n_startup_trials", "multivariate", "group"],
    },
    "random": {
        "label": "Random Sampler",
        "description": "Muestreo aleatorio independiente del espacio.",
        "recommendation": "Útil como línea base y con espacios categóricos grandes.",
        "params": ["n_startup_trials", "seed"],
    },
    "cmaes": {
        "label": "CMA-ES Sampler",
        "description": "Estrategia evolutiva para espacios continuos.",
        "recommendation": "Solo con parámetros numéricos continuos y presupuesto suficiente.",
        "params": ["n_startup_trials", "sigma0", "restart_strategy"],
    },
    "grid": {
        "label": "Grid Sampler",
        "description": "Exploración exhaustiva de una rejilla de valores.",
        "recommendation": "Con espacios pequeños y discretos; requiere definir la rejilla.",
        "params": ["search_space"],
    },
}

PRUNERS = {
    "none": {
        "label": "Sin pruning",
        "description": "Todos los ensayos se ejecutan completos.",
        "recommendation": "Cuando no hay evaluaciones intermedias fiables.",
        "params": [],
    },
    "median": {
        "label": "Median Pruner",
        "description": "Detiene un ensayo si su valor intermedio es peor que la mediana de los anteriores.",
        "recommendation": "Sencillo y robusto con pocas evaluaciones intermedias.",
        "params": ["n_startup_trials", "n_warmup_steps", "interval_steps"],
    },
    "successive_halving": {
        "label": "Successive Halving",
        "description": "Elimina la peor fracción de ensayos en cada ronda.",
        "recommendation": "Cuando los ensayos son costosos y se pueden comparar por pasos.",
        "params": ["min_resource", "reduction_factor", "min_early_stopping_rate"],
    },
    "hyperband": {
        "label": "Hyperband",
        "description": "Combina muestreo aleatorio y halving sucesivo en varias rondas.",
        "recommendation": "Con presupuesto amplio y evaluaciones intermedias estables.",
        "params": ["min_resource", "max_resource", "reduction_factor"],
    },
}

METRICS = {
    "f1_macro": {"label": "F1 macro", "direction": "maximize", "note": "Adecuada con desbalance de clases."},
    "balanced_accuracy": {"label": "Balanced accuracy", "direction": "maximize", "note": "Media del recall por clase."},
    "accuracy": {"label": "Accuracy", "direction": "maximize", "note": "Engañosa con clases desbalanceadas."},
    "precision_macro": {"label": "Precisión macro", "direction": "maximize", "note": "Coste de falsos positivos."},
    "recall_macro": {"label": "Recall macro", "direction": "maximize", "note": "Coste de falsos negativos."},
    "roc_auc_ovr": {"label": "ROC-AUC (OvR)", "direction": "maximize", "note": "Capacidad de discriminación."},
    "log_loss": {"label": "Log loss", "direction": "minimize", "note": "Calidad de las probabilidades."},
}

#: Parámetros sugeridos por la función objetivo (no se imponen: el usuario decide).
SUGGESTED_PARAMS = {
    "transfer_learning": [
        {"name": "learning_rate", "param_type": "log_float", "low": 0.00005, "high": 0.005},
        {"name": "batch_size", "param_type": "categorical", "choices": [8, 16, 32]},
        {"name": "epochs", "param_type": "int", "low": 1, "high": 3},
        {"name": "image_size", "param_type": "categorical", "choices": [64, 96]},
        {"name": "weight_decay", "param_type": "log_float", "low": 0.000001, "high": 0.001},
        {"name": "dropout", "param_type": "float", "low": 0.0, "high": 0.5},
    ],
    "sklearn_proxy": [
        {"name": "n_estimators", "param_type": "int", "low": 20, "high": 200},
        {"name": "max_depth", "param_type": "int", "low": 2, "high": 16},
        {"name": "min_samples_leaf", "param_type": "int", "low": 1, "high": 10},
        {"name": "max_features", "param_type": "categorical", "choices": ["sqrt", "log2", 0.5]},
    ],
}


def validate(param: dict) -> list[str]:
    """Devuelve la lista de errores del parámetro (vacía si es válido)."""
    errors: list[str] = []
    name = (param.get("name") or "").strip()
    kind = param.get("param_type")
    if not name:
        errors.append("El parámetro necesita un nombre.")
    if not name.replace("_", "").isalnum() or name != name.lower():
        errors.append(f"«{name}»: use minúsculas, dígitos y guion bajo.")
    if kind not in PARAM_TYPES:
        errors.append(f"«{name}»: tipo no admitido ({kind}).")
    if kind in {"float", "int", "log_float", "log_int"}:
        low, high = param.get("low"), param.get("high")
        if low is None or high is None:
            errors.append(f"«{name}»: debe indicar mínimo y máximo.")
        elif float(low) >= float(high):
            errors.append(f"«{name}»: el mínimo debe ser menor que el máximo.")
        if kind in {"log_float", "log_int"} and (low is None or float(low) <= 0):
            errors.append(f"«{name}»: la escala logarítmica exige valores mayores que cero.")
        if kind == "int" and low is not None and high is not None:
            if float(low) != int(float(low)) or float(high) != int(float(high)):
                errors.append(f"«{name}»: en tipo entero los límites deben ser enteros.")
        step = param.get("step")
        if step is not None and float(step) <= 0:
            errors.append(f"«{name}»: el paso debe ser positivo.")
    if kind == "categorical":
        choices = param.get("choices") or []
        if len(choices) < 2:
            errors.append(f"«{name}»: una variable categórica necesita al menos dos opciones.")
        if len({str(value) for value in choices}) != len(choices):
            errors.append(f"«{name}»: hay opciones repetidas.")
    condition = param.get("condition_param")
    if condition:
        if condition == name:
            errors.append(f"«{name}»: no puede depender de sí mismo.")
        if not param.get("condition_value"):
            errors.append(f"«{name}»: indique el valor que activa la condición.")
    return errors


def validate_space(params: list[dict]) -> list[str]:
    """Valida el espacio completo: errores por parámetro, nombres duplicados y condiciones."""
    errors: list[str] = []
    names: set[str] = set()
    for index, param in enumerate(params, start=1):
        for error in validate(param):
            errors.append(f"Parámetro {index}: {error}")
        name = (param.get("name") or "").strip()
        if name in names:
            errors.append(f"«{name}» está definido más de una vez.")
        names.add(name)
    for param in params:
        condition = param.get("condition_param")
        if condition and condition not in names:
            errors.append(f"«{param.get('name')}» depende de «{condition}», que no está en el espacio.")
        if condition:
            parent = next((item for item in params if (item.get("name") or "") == condition), None)
            if parent is not None:
                allowed = [str(value) for value in (parent.get("choices") or [])]
                if parent.get("param_type") != "categorical":
                    errors.append(
                        f"«{condition}» debe ser categórico para servir de condición a «{param.get('name')}»."
                    )
                elif allowed and str(param.get("condition_value")) not in allowed:
                    errors.append(
                        f"«{param.get('name')}»: el valor de condición «{param.get('condition_value')}» "
                        f"no está entre las opciones de «{condition}»."
                    )
    return errors


def check_sampler_compatibility(sampler: str, params: list[dict]) -> list[str]:
    """Avisos o errores según el sampler elegido y el tipo de espacio."""
    issues: list[str] = []
    if sampler == "cmaes":
        for param in params:
            if param.get("param_type") == "categorical":
                issues.append(
                    "CMA-ES solo admite parámetros numéricos continuos; "
                    f"«{param.get('name')}» es categórico."
                )
    if sampler == "grid":
        issues.append(
            "Grid Sampler requiere una rejilla explícita; con rangos continuos la interfaz "
            "genera una rejilla de tres valores por parámetro."
        )
    return issues


def suggest(trial, params: list[dict]) -> dict[str, Any]:
    """Traduce el espacio validado a llamadas de Optuna y devuelve la configuración sugerida."""
    values: dict[str, Any] = {}
    for param in params:
        name = param["name"]
        condition = param.get("condition_param")
        if condition:
            parent_value = values.get(condition)
            if str(parent_value) != str(param.get("condition_value")):
                continue
        kind = param["param_type"]
        if kind == "float":
            values[name] = trial.suggest_float(name, float(param["low"]), float(param["high"]),
                                               step=param.get("step"))
        elif kind == "int":
            values[name] = trial.suggest_int(name, int(param["low"]), int(param["high"]),
                                             step=int(param.get("step") or 1))
        elif kind == "log_float":
            values[name] = trial.suggest_float(name, float(param["low"]), float(param["high"]), log=True)
        elif kind == "log_int":
            values[name] = trial.suggest_int(name, int(param["low"]), int(param["high"]), log=True)
        else:
            values[name] = trial.suggest_categorical(name, list(param["choices"]))
    return values


def distribution(param: dict, random_state=None):
    """Distribución de Optuna para un parámetro (reutilizada por la rejilla)."""
    from optuna.distributions import CategoricalDistribution, FloatDistribution, IntDistribution

    kind = param["param_type"]
    if kind == "float":
        return FloatDistribution(float(param["low"]), float(param["high"]), step=param.get("step"))
    if kind == "int":
        return IntDistribution(int(param["low"]), int(param["high"]), step=int(param.get("step") or 1))
    if kind == "log_float":
        return FloatDistribution(float(param["low"]), float(param["high"]), log=True)
    if kind == "log_int":
        return IntDistribution(int(param["low"]), int(param["high"]), log=True)
    return CategoricalDistribution(list(param["choices"]))


def grid_space(params: list[dict]) -> dict:
    """Rejilla explícita para el Grid Sampler (tres valores por parámetro numérico)."""
    space = {}
    for param in params:
        if param.get("condition_param"):
            continue
        kind = param["param_type"]
        if kind == "categorical":
            space[param["name"]] = list(param["choices"])
        elif kind == "int":
            low, high = int(param["low"]), int(param["high"])
            values = sorted({low, (low + high) // 2, high})
            space[param["name"]] = values
        else:
            low, high = float(param["low"]), float(param["high"])
            values = sorted({low, (low + high) / 2, high})
            space[param["name"]] = values
    return space
