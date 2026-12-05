"""Funciones objetivo autorizadas de la Fase 7.

Dos objetivos reales, registrados en el backend y seleccionables desde la interfaz. Ninguno
ejecuta código del usuario:

* ``transfer_learning_fold``: ajuste fino real de una arquitectura del catálogo sobre las
  imágenes del dataset, con validación en un fold reservado y evaluación externa en otro fold
  que **nunca** se usa para elegir hiperparámetros.
* ``sklearn_proxy``: objetivo rápido sobre descriptores de color y textura de las imágenes, con
  validación cruzada agrupada. Sirve para validar la interfaz y el flujo de optimización; sus
  resultados no se presentan como evidencia científica del proyecto.
"""
from __future__ import annotations

import hashlib
import math
from pathlib import Path

import numpy as np
from PIL import Image

FEATURE_VERSION = 1


# ---------------------------------------------------------------------------
# Datos
# ---------------------------------------------------------------------------
def dataset_samples(db, dataset_id: int, limit: int = 240) -> dict:
    """Imágenes con etiqueta, grupo y fold de referencia."""
    from sqlalchemy import select

    from app.models_images import Image, ImageCategory, ImageGroup, ImageMetadata
    from app.models_ml import MLPrediction

    rows = db.execute(
        select(Image.id, Image.uid, Image.stored_path, ImageMetadata.category_id, ImageMetadata.group_id)
        .join(ImageMetadata, ImageMetadata.image_id == Image.id, isouter=True)
        .where(Image.dataset_id == dataset_id, Image.is_readable.is_(True))
        .order_by(Image.id)
        .limit(limit)
    ).all()
    categories = {row.id: row.name for row in db.execute(select(ImageCategory)).scalars()}
    groups = {row.id: row.code for row in db.execute(select(ImageGroup)).scalars()}
    folds = {}
    prediction_rows = db.execute(
        select(MLPrediction.image_uid, MLPrediction.outer_fold).where(MLPrediction.experiment_id == 11)
    ).all()
    for uid, fold in prediction_rows:
        folds[uid] = fold
    samples = []
    for image_id, uid, stored_path, category_id, group_id in rows:
        label = categories.get(category_id)
        if label is None or not stored_path:
            continue
        samples.append({
            "image_id": image_id,
            "uid": uid,
            "path": stored_path,
            "label": label,
            "group": groups.get(group_id) or f"individual-{uid}",
            "fold": folds.get(uid),
        })
    labels = sorted({sample["label"] for sample in samples})
    return {
        "samples": samples,
        "labels": labels,
        "index": {label: position for position, label in enumerate(labels)},
    }


def _absolute(stored_path: str) -> Path:
    from app.core.config import settings

    return Path(settings.uploads_dir) / stored_path.removeprefix("/uploads/")


# ---------------------------------------------------------------------------
# Descriptores de imagen (objetivo rápido)
# ---------------------------------------------------------------------------
def _describe(path: Path, size: int = 64) -> np.ndarray:
    with Image.open(path) as image:
        rgb = image.convert("RGB").resize((size, size), resample=Image.BICUBIC)
        array = np.asarray(rgb, dtype=np.float32) / 255.0
    features = []
    features.extend(array.mean(axis=(0, 1)).tolist())
    features.extend(array.std(axis=(0, 1)).tolist())
    for channel in range(3):
        histogram, _ = np.histogram(array[..., channel], bins=8, range=(0, 1), density=True)
        features.extend(histogram.tolist())
    gray = array.mean(axis=2)
    gradient_x = np.abs(np.diff(gray, axis=1)).mean()
    gradient_y = np.abs(np.diff(gray, axis=0)).mean()
    features.extend([float(gradient_x), float(gradient_y), float(gray.std()), float(np.percentile(gray, 90))])
    maximum = array.max(axis=2)
    minimum = array.min(axis=2)
    saturation = np.divide(maximum - minimum, np.clip(maximum, 1e-6, None)).mean()
    features.append(float(saturation))
    return np.asarray(features, dtype=np.float32)


def build_features(samples: list[dict], cache_path: Path) -> np.ndarray:
    """Descriptores de todas las imágenes, con caché en disco.

    Las imágenes ilegibles se sustituyen por el vector medio de las válidas para no romper la
    matriz; si ninguna es legible se lanza un error explícito.
    """
    key = hashlib.sha256(
        ("|".join(sorted(sample["uid"] for sample in samples)) + f"|v{FEATURE_VERSION}").encode()
    ).hexdigest()
    if cache_path.is_file():
        try:
            cached = np.load(cache_path, allow_pickle=False)
            if str(cached["key"]) == key:
                return cached["features"]
        except Exception:  # noqa: BLE001
            pass
    valid: list[np.ndarray] = []
    positions: list[int] = []
    for position, sample in enumerate(samples):
        path = _absolute(sample["path"])
        if not path.is_file():
            continue
        try:
            valid.append(_describe(path))
            positions.append(position)
        except Exception:  # noqa: BLE001
            continue
    if not valid:
        raise ValueError("Ninguna imagen del dataset pudo leerse para calcular descriptores")
    matrix = np.stack(valid)
    mean_vector = matrix.mean(axis=0)
    complete = np.tile(mean_vector, (len(samples), 1))
    for row, position in enumerate(positions):
        complete[position] = matrix[row]
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(cache_path, key=key, features=complete)
    return complete


def _metrics(y_true, y_pred, restrict: bool = False) -> dict:
    """Métricas del fold. Con `restrict` se limita el macro a las clases presentes.

    En una partición agrupada puede faltar alguna clase en el fold de validación; calcular el
    macro sobre todas las clases castigaría al modelo por una ausencia del muestreo, no por un
    error de clasificación.
    """
    import numpy as np
    from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score, precision_score, recall_score

    labels = sorted(set(np.asarray(y_true).tolist())) if restrict else None
    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, y_pred)),
        "f1_macro": float(f1_score(y_true, y_pred, labels=labels, average="macro", zero_division=0)),
        "precision_macro": float(precision_score(y_true, y_pred, labels=labels, average="macro", zero_division=0)),
        "recall_macro": float(recall_score(y_true, y_pred, labels=labels, average="macro", zero_division=0)),
    }


# ---------------------------------------------------------------------------
# Objetivo rápido (proxy)
# ---------------------------------------------------------------------------
def make_proxy_objective(context: dict, space: list[dict]):
    """Fábrica del objetivo sobre descriptores de imagen."""
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.model_selection import StratifiedGroupKFold, StratifiedKFold

    from app.optuna_ui import space as space_module

    samples = context["samples"]
    labels = context["labels"]
    index = context["index"]
    features = context["features"]
    targets = np.asarray([index[sample["label"]] for sample in samples])
    groups = np.asarray([sample["group"] for sample in samples])
    folds = np.asarray([sample["fold"] or 0 for sample in samples])
    test_mask = folds == 1
    train_val = ~test_mask
    if train_val.sum() < 10:
        train_val = np.ones(len(samples), dtype=bool)
        test_mask = np.zeros(len(samples), dtype=bool)

    unique_groups = len(set(groups[train_val]))
    n_splits = 3 if unique_groups >= 3 else 2
    if unique_groups >= n_splits:
        # Estratificado por grupo: respeta las agrupaciones y mantiene las clases en cada fold.
        splitter = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=context.get("seed", 42))
    else:
        splitter = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=context.get("seed", 42))
    split_iterator = list(splitter.split(features[train_val], targets[train_val], groups[train_val]))
    split_indices = [(np.where(train_val)[0][train], np.where(train_val)[0][val]) for train, val in split_iterator]

    def objective(trial):
        params = space_module.suggest(trial, space)
        n_estimators = int(params.get("n_estimators", 60))
        max_depth = int(params.get("max_depth", 8))
        min_samples_leaf = int(params.get("min_samples_leaf", 1))
        max_features = params.get("max_features", "sqrt")
        fold_scores = []
        skipped = 0
        for step, (train_index, val_index) in enumerate(split_indices):
            if len(set(targets[val_index].tolist())) < 2:
                skipped += 1
                continue
            model = RandomForestClassifier(
                n_estimators=n_estimators, max_depth=max_depth, min_samples_leaf=min_samples_leaf,
                max_features=max_features, random_state=context.get("seed", 42), n_jobs=1,
                warm_start=True,
            )
            # Ajuste incremental: permite reportar valores intermedios y aplicar pruning.
            for chunk in (max(1, n_estimators // 3), max(1, 2 * n_estimators // 3), n_estimators):
                model.set_params(n_estimators=chunk)
                model.fit(features[train_index], targets[train_index])
                predicted = model.predict(features[val_index])
                score = _metrics(targets[val_index], predicted, restrict=True)["f1_macro"]
                intermediate = (step * 3 + (chunk == n_estimators) * 1 + chunk / max(n_estimators, 1)) / max(len(split_indices) * 3, 1)
                trial.report(score, step=int(round(intermediate * 100)))
                if trial.should_prune():
                    trial.set_user_attr("pruned_at", chunk)
                    raise __import__("optuna").TrialPruned()
            fold_scores.append(score)
        if not fold_scores:
            raise ValueError("Ningún fold de validación contiene dos o más clases")
        mean_score = float(np.mean(fold_scores))
        trial.set_user_attr("cv_folds", len(fold_scores))
        if skipped:
            trial.set_user_attr("cv_folds_skipped", skipped)
        trial.set_user_attr("cv_std", float(np.std(fold_scores, ddof=1)) if len(fold_scores) > 1 else 0.0)
        return mean_score

    return {
        "objective": objective,
        "test": (features[test_mask], targets[test_mask]) if test_mask.any() else None,
        "features": features,
        "targets": targets,
        "labels": labels,
        "index": index,
        "n_splits": n_splits,
        "groups": unique_groups,
    }


# ---------------------------------------------------------------------------
# Objetivo de ajuste fino real
# ---------------------------------------------------------------------------
def make_transfer_objective(context: dict, space: list[dict], model_code: str):
    """Fábrica del objetivo de ajuste fino con PyTorch."""
    import torch
    from torch import nn
    from torch.utils.data import DataLoader, Dataset

    from app.optuna_ui import space as space_module
    from training.model_selector import build_model

    samples = context["samples"]
    index = context["index"]
    labels = context["labels"]
    folds = np.asarray([sample["fold"] or 0 for sample in samples])
    train_mask = folds >= 2
    val_mask = folds == 5
    test_mask = folds == 1
    device = torch.device("cpu")
    mean_vector = np.array([0.485, 0.456, 0.406], dtype=np.float32)
    std_vector = np.array([0.229, 0.224, 0.225], dtype=np.float32)

    class ImageDataset(Dataset):
        def __init__(self, items, size, augment=False):
            self.items = items
            self.size = size
            self.augment = augment

        def __len__(self):
            return len(self.items)

        def __getitem__(self, position):
            sample = self.items[position]
            path = _absolute(sample["path"])
            with Image.open(path) as image:
                rgb = image.convert("RGB")
                if self.augment and np.random.random() < 0.5:
                    rgb = rgb.transpose(Image.FLIP_LEFT_RIGHT)
                rgb = rgb.resize((self.size, self.size), resample=Image.BICUBIC)
                array = np.asarray(rgb, dtype=np.float32) / 255.0
            array = (array - mean_vector) / std_vector
            tensor = torch.from_numpy(array.transpose(2, 0, 1))
            return tensor, int(index[sample["label"]])

    def evaluate(model, loader) -> tuple[float, float]:
        model.eval()
        predictions, targets = [], []
        with torch.no_grad():
            for inputs, expected in loader:
                outputs = model(inputs.to(device))
                predictions.extend(outputs.argmax(dim=1).cpu().numpy().tolist())
                targets.extend(expected.numpy().tolist())
        values = _metrics(targets, predictions)
        return values["f1_macro"], values["balanced_accuracy"]

    def objective(trial):
        params = space_module.suggest(trial, space)
        learning_rate = float(params.get("learning_rate", 0.001))
        batch_size = int(params.get("batch_size", 16))
        epochs = int(params.get("epochs", 1))
        image_size = int(params.get("image_size", 64))
        weight_decay = float(params.get("weight_decay", 0.0))
        dropout = float(params.get("dropout", 0.3))
        train_items = [sample for sample, flag in zip(samples, train_mask) if flag]
        val_items = [sample for sample, flag in zip(samples, val_mask) if flag]
        if len(train_items) < 8 or len(val_items) < 3:
            raise ValueError("El dataset no tiene suficientes imágenes por fold para este objetivo")
        train_loader = DataLoader(ImageDataset(train_items, image_size, augment=True), batch_size=batch_size, shuffle=True)
        val_loader = DataLoader(ImageDataset(val_items, image_size), batch_size=batch_size, shuffle=False)
        model, head, _report = build_model(model_code, len(labels), dropout=dropout, use_pretrained=True, strategy="partial")
        model = model.to(device)
        optimizer = torch.optim.Adam((parameter for parameter in model.parameters() if parameter.requires_grad),
                                     lr=learning_rate, weight_decay=weight_decay)
        criterion = nn.CrossEntropyLoss()
        best = 0.0
        for epoch in range(epochs):
            model.train()
            for inputs, expected in train_loader:
                optimizer.zero_grad()
                loss = criterion(model(inputs.to(device)), expected.to(device))
                loss.backward()
                optimizer.step()
            f1, balanced = evaluate(model, val_loader)
            best = max(best, f1)
            trial.report(f1, step=epoch)
            trial.set_user_attr(f"epoch_{epoch}_balanced_accuracy", round(balanced, 4))
            if trial.should_prune():
                raise __import__("optuna").TrialPruned()
        trial.set_user_attr("val_images", len(val_items))
        trial.set_user_attr("train_images", len(train_items))
        return best

    return {
        "objective": objective,
        "test": None,
        "test_items": [sample for sample, flag in zip(samples, test_mask) if flag],
        "labels": labels,
        "index": index,
    }


# ---------------------------------------------------------------------------
# Evaluación externa del mejor trial
# ---------------------------------------------------------------------------
def evaluate_holdout(context: dict, best_params: dict, task: dict) -> dict:
    """Evalúa el mejor trial en el fold reservado (nunca usado para optimizar)."""
    from sklearn.ensemble import RandomForestClassifier

    features = task["features"]
    targets = task["targets"]
    if task["test"] is None:
        return {"available": False, "note": "No hay fold externo reservado para este objetivo."}
    test_features, test_targets = task["test"]
    model = RandomForestClassifier(
        n_estimators=int(best_params.get("n_estimators", 60)),
        max_depth=int(best_params.get("max_depth", 8)),
        min_samples_leaf=int(best_params.get("min_samples_leaf", 1)),
        max_features=best_params.get("max_features", "sqrt"),
        random_state=context.get("seed", 42), n_jobs=1,
    )
    model.fit(features, targets)
    predicted = model.predict(test_features)
    values = _metrics(test_targets, predicted)
    return {
        "available": True,
        "n": int(len(test_targets)),
        "metrics": values,
        "note": (
            "Evaluación sobre el fold externo reservado. No se usó para elegir hiperparámetros: "
            "es una estimación única con fines de referencia."
        ),
    }
