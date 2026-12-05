"""Configuración de un experimento de la Fase 2 (normalización y validación).

El experimento se persiste completo en ``ml_experiments.config`` como JSON; este
módulo lo normaliza, aplica valores por defecto y valida los rangos del prompt.
"""
from __future__ import annotations

from typing import Any

OBJECTIVES = {
    "f1_macro": "F1 Macro",
    "balanced_accuracy": "Balanced Accuracy",
    "accuracy": "Accuracy",
    "roc_auc_ovr": "ROC-AUC (one-vs-rest)",
}

SPLITTERS = {"auto": "Automático", "stratified_group": "StratifiedGroupKFold", "stratified": "StratifiedKFold"}

OPTIMIZERS = ("adamw", "adam", "sgd")
SCHEDULERS = ("cosine", "plateau", "none")
STRATEGIES = ("head", "partial", "full")


class ConfigError(ValueError):
    """Configuración inválida; el mensaje se muestra tal cual al usuario."""


def _hyper(field: str, space: str, default: Any, **kwargs) -> dict:
    item = {"field": field, "space": space, "value": default}
    item.update(kwargs)
    return item


DEFAULT_HYPERPARAMETERS: dict[str, dict] = {
    "lr": _hyper("lr", "float", 1e-3, low=1e-5, high=1e-2, log=True),
    "batch_size": _hyper("batch_size", "categorical", 32, choices=[16, 32, 64]),
    "epochs": _hyper("epochs", "int", 10, low=10, high=50),
    "optimizer": _hyper("optimizer", "categorical", "adamw", choices=list(OPTIMIZERS)),
    "weight_decay": _hyper("weight_decay", "float", 1e-4, low=1e-6, high=1e-2, log=True),
    "dropout": _hyper("dropout", "float", 0.3, low=0.1, high=0.5),
    "scheduler": _hyper("scheduler", "categorical", "cosine", choices=list(SCHEDULERS)),
    "label_smoothing": _hyper("label_smoothing", "float", 0.0, low=0.0, high=0.2),
    "early_stopping": _hyper("early_stopping", "int", 5, low=5, high=10),
    "image_size": _hyper("image_size", "fixed", 224),
}

DEFAULT_TRANSFER_LEARNING: dict[str, Any] = {
    "use_pretrained": True,
    "strategy": "partial",
    "unfreeze_blocks": 2,
    "backbone_lr_factor": 0.1,
    "head": "dropout_linear",
}

DEFAULT_AUGMENTATION: dict[str, Any] = {
    "horizontal_flip": True,
    "rotation": 10,
    "random_crop": True,
    "color_jitter": 0.2,
    "normalize": True,
}

DEFAULT_RESOURCES: dict[str, Any] = {
    "device": "cpu",
    "num_workers": 0,
    "mixed_precision": False,
    "n_trials": 3,
    "checkpoint_dir": "",
}

DEFAULT_NESTED_CV: dict[str, Any] = {
    "outer_folds": 5,
    "inner_folds": 3,
    "splitter": "auto",
    "min_class_samples": 5,
    "objective": "f1_macro",
}


def default_config(dataset_id: int, model_code: str, name: str = "") -> dict:
    return {
        "name": name or f"Experimento {model_code}",
        "description": "",
        "dataset_id": dataset_id,
        "model": model_code,
        "mode": "auto",
        "seed": 42,
        "hyperparameters": {key: dict(value) for key, value in DEFAULT_HYPERPARAMETERS.items()},
        "transfer_learning": dict(DEFAULT_TRANSFER_LEARNING),
        "augmentation": dict(DEFAULT_AUGMENTATION),
        "resources": dict(DEFAULT_RESOURCES),
        "nested_cv": dict(DEFAULT_NESTED_CV),
    }


def _number(value: Any, name: str, minimum: float, maximum: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"{name} debe ser numérico") from exc
    if not minimum <= number <= maximum:
        raise ConfigError(f"{name} debe estar entre {minimum} y {maximum}")
    return number


def normalize_config(raw: dict) -> dict:
    """Devuelve la configuración completa y validada, o lanza ``ConfigError``."""
    if not isinstance(raw, dict):
        raise ConfigError("La configuración debe ser un objeto JSON")
    dataset_id = raw.get("dataset_id")
    if not isinstance(dataset_id, int) or dataset_id <= 0:
        raise ConfigError("dataset_id es obligatorio")
    model = str(raw.get("model") or "").strip()
    if not model:
        raise ConfigError("Debe seleccionar un modelo")

    config = default_config(dataset_id, model, str(raw.get("name") or "").strip())
    config["description"] = str(raw.get("description") or "").strip()

    mode = str(raw.get("mode") or "auto").lower()
    if mode not in {"auto", "manual"}:
        raise ConfigError("mode debe ser 'auto' o 'manual'")
    config["mode"] = mode

    config["seed"] = int(_number(raw.get("seed", 42), "seed", 0, 2**31 - 1))

    # --- Hiperparámetros ---------------------------------------------------
    incoming = raw.get("hyperparameters") or {}
    for key, spec in DEFAULT_HYPERPARAMETERS.items():
        provided = incoming.get(key) or {}
        merged = {**spec, **{k: v for k, v in provided.items() if v is not None}}
        if spec["space"] == "categorical":
            if merged.get("value") not in spec["choices"]:
                raise ConfigError(f"{key}: valor no admitido ({merged.get('value')})")
            merged["choices"] = list(spec["choices"])
        elif spec["space"] in {"float", "int"}:
            low = _number(merged.get("low", spec["low"]), f"{key}.low", -1e9, 1e9)
            high = _number(merged.get("high", spec["high"]), f"{key}.high", -1e9, 1e9)
            if low >= high:
                raise ConfigError(f"{key}: el mínimo debe ser menor que el máximo")
            merged["low"], merged["high"] = low, high
            value = merged.get("value", spec["value"])
            if spec["space"] == "int":
                value = int(_number(value, key, low, high))
            else:
                value = _number(value, key, low, high)
            merged["value"] = value
        config["hyperparameters"][key] = merged

    epochs = config["hyperparameters"]["epochs"]
    if not 1 <= epochs["value"] <= 200:
        raise ConfigError("epochs debe estar entre 1 y 200")

    # --- Transfer learning -------------------------------------------------
    tl = {**DEFAULT_TRANSFER_LEARNING, **(raw.get("transfer_learning") or {})}
    if tl["strategy"] not in STRATEGIES:
        raise ConfigError("transfer_learning.strategy debe ser head, partial o full")
    tl["use_pretrained"] = bool(tl["use_pretrained"])
    tl["unfreeze_blocks"] = int(_number(tl.get("unfreeze_blocks", 2), "unfreeze_blocks", 0, 10))
    tl["backbone_lr_factor"] = _number(tl.get("backbone_lr_factor", 0.1), "backbone_lr_factor", 0.01, 1.0)
    config["transfer_learning"] = tl

    # --- Aumento de datos --------------------------------------------------
    aug = {**DEFAULT_AUGMENTATION, **(raw.get("augmentation") or {})}
    aug["horizontal_flip"] = bool(aug["horizontal_flip"])
    aug["random_crop"] = bool(aug["random_crop"])
    aug["normalize"] = True  # la normalización es obligatoria para modelos preentrenados
    aug["rotation"] = _number(aug.get("rotation", 10), "rotation", 0, 45)
    aug["color_jitter"] = _number(aug.get("color_jitter", 0.2), "color_jitter", 0.0, 1.0)
    config["augmentation"] = aug

    # --- Recursos ----------------------------------------------------------
    res = {**DEFAULT_RESOURCES, **(raw.get("resources") or {})}
    if res.get("device") not in {"cpu", "cuda", "auto"}:
        raise ConfigError("resources.device debe ser cpu, cuda o auto")
    res["n_trials"] = int(_number(res.get("n_trials", 3), "n_trials", 1, 100))
    res["num_workers"] = int(_number(res.get("num_workers", 0), "num_workers", 0, 8))
    res["mixed_precision"] = bool(res.get("mixed_precision"))
    config["resources"] = res

    # --- Validación cruzada ------------------------------------------------
    cv = {**DEFAULT_NESTED_CV, **(raw.get("nested_cv") or {})}
    cv["outer_folds"] = int(_number(cv.get("outer_folds", 5), "outer_folds", 2, 10))
    cv["inner_folds"] = int(_number(cv.get("inner_folds", 3), "inner_folds", 2, 10))
    cv["min_class_samples"] = int(_number(cv.get("min_class_samples", 5), "min_class_samples", 1, 1000))
    if cv["splitter"] not in SPLITTERS:
        raise ConfigError("nested_cv.splitter debe ser auto, stratified_group o stratified")
    if cv["objective"] not in OBJECTIVES:
        raise ConfigError("nested_cv.objective no admitido")
    config["nested_cv"] = cv

    if mode == "manual" and config["resources"]["n_trials"] != 1:
        # En modo manual no hay búsqueda: un único "trial" con los valores fijos.
        config["resources"]["n_trials"] = 1
    return config


def summarize_hyperparameters(config: dict) -> dict:
    """Valores efectivos que se usarán en modo manual (para mostrar en la interfaz)."""
    return {key: spec["value"] for key, spec in config["hyperparameters"].items()}
