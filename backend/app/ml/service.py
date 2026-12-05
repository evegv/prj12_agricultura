"""Servicio de inferencia: carga el modelo activo y explica sus predicciones."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sqlalchemy.orm import Session

from app.core.config import settings
from app.ml.features import FEATURE_METADATA, FEATURES

REGISTRY_FILE = settings.ml_dir / "registry.json"
ACTIVE_MODEL_FILE = settings.ml_dir / "active_model.joblib"
ACTIVE_META_FILE = settings.ml_dir / "active_meta.json"


class ActiveModelService:
    """Envoltorio del modelo seleccionado, con carga perezosa y caché."""

    def __init__(self) -> None:
        self._bundle: dict[str, Any] | None = None
        self._meta: dict[str, Any] | None = None
        self._mtime: float | None = None

    # -- carga -------------------------------------------------------------
    def _load(self) -> dict[str, Any] | None:
        if not ACTIVE_MODEL_FILE.exists():
            return None
        mtime = ACTIVE_MODEL_FILE.stat().st_mtime
        if self._bundle is not None and self._mtime == mtime:
            return self._bundle
        self._bundle = joblib.load(ACTIVE_MODEL_FILE)
        self._mtime = mtime
        self._meta = json.loads(ACTIVE_META_FILE.read_text(encoding="utf-8")) if ACTIVE_META_FILE.exists() else {}
        return self._bundle

    @property
    def available(self) -> bool:
        return self._load() is not None

    @property
    def meta(self) -> dict[str, Any]:
        self._load()
        return self._meta or {}

    def reload(self) -> None:
        self._bundle = None
        self._mtime = None
        self._load()

    # -- inferencia --------------------------------------------------------
    def predict(self, db: Session | None, features: dict[str, float]) -> tuple[float, float, str, str]:
        bundle = self._load()
        if bundle is None:
            raise RuntimeError("No hay modelo activo")
        vector = np.array([[features.get(name, 0.0) for name in FEATURES]], dtype=float)
        imputer = bundle.get("imputer")
        if imputer is not None:
            vector = imputer.transform(vector)
        scaler = bundle.get("scaler")
        if scaler is not None:
            vector = scaler.transform(vector)
        model = bundle["model"]
        if hasattr(model, "predict_proba"):
            proba = float(model.predict_proba(vector)[0][1])
        else:  # IsolationForest: score_samples más bajo = más anómalo
            raw = float(model.decision_function(vector)[0])
            proba = float(1 / (1 + np.exp(4 * raw)))
        confidence = float(max(proba, 1 - proba) * 0.9 + 0.1 * bundle.get("holdout_auc", 0.7))
        return (
            float(np.clip(proba, 0.0, 1.0)),
            float(np.clip(confidence, 0.0, 0.99)),
            str(bundle.get("name", self.meta.get("selected", "modelo-desconocido"))),
            str(bundle.get("version", self.meta.get("version", "1.0.0"))),
        )

    def contributions(self, features: dict[str, float]) -> list[dict[str, Any]]:
        """Aporte de cada variable a la predicción (SHAP exacto cuando el modelo lo permite)."""
        bundle = self._load()
        if bundle is None:
            return []
        vector = np.array([[features.get(name, 0.0) for name in FEATURES]], dtype=float)
        if bundle.get("imputer") is not None:
            vector = bundle["imputer"].transform(vector)
        if bundle.get("scaler") is not None:
            vector = bundle["scaler"].transform(vector)
        model = bundle["model"]
        values: np.ndarray | None = None
        method = "importancia_permutacion"
        estimator = model
        if hasattr(model, "named_steps"):
            estimator = model.named_steps.get("model", model)
        target = getattr(estimator, "model_", estimator)
        try:  # TreeSHAP nativo de XGBoost (exacto)
            import xgboost

            if isinstance(target, xgboost.XGBClassifier):
                matrix = (
                    estimator.transform_features(vector)
                    if hasattr(estimator, "transform_features")
                    else vector
                )
                contribs = target.get_booster().predict(
                    xgboost.DMatrix(matrix), pred_contribs=True
                )[0]
                values = np.asarray(contribs[:-1], dtype=float)[: len(FEATURES)]
                method = "shap_tree_xgboost"
        except Exception:  # noqa: BLE001
            values = None
        if values is None:
            importances = bundle.get("importances") or {}
            baseline = bundle.get("baseline") or {}
            if importances:
                contrib = []
                for name in FEATURES:
                    importance = float(importances.get(name, 0.0))
                    stats = baseline.get(name, {})
                    std = float(stats.get("std", 1.0)) or 1.0
                    mean = float(stats.get("mean", 0.0))
                    deviation = (float(features.get(name, 0.0)) - mean) / std
                    contrib.append(importance * deviation)
                values = np.asarray(contrib, dtype=float)
                method = "importancia_permutacion_x_desviacion"
            else:
                importances_attr = getattr(estimator, "feature_importances_", None)
                if importances_attr is not None:
                    values = np.asarray(importances_attr, dtype=float) * np.sign(vector[0])
                    method = "importancia_modelo"
        if values is None:
            return []
        order = np.argsort(np.abs(values))[::-1][:8]
        total = float(np.abs(values).sum()) or 1.0
        out = []
        for idx in order:
            name = FEATURES[idx]
            meta = FEATURE_METADATA.get(name, {"label": name, "unit": "", "group": "otras"})
            value = float(values[idx])
            out.append(
                {
                    "code": name,
                    "label": meta["label"],
                    "value": round(float(features.get(name, 0.0)), 4),
                    "weight": round(abs(value) / total, 3),
                    "contribution": round(value, 4),
                    "direction": "aumenta" if value > 0 else "reduce",
                    "explanation": f"{meta['label']} ({meta['unit']}) = {features.get(name, 0.0):.3f}; "
                    f"aporte {value:+.4f} al log-odds de inconsistencia ({method}).",
                    "method": method,
                }
            )
        return out

    def summary(self) -> dict[str, Any]:
        if not self.available:
            return {"available": False, "message": "No hay modelo entrenado y activo."}
        meta = self.meta
        return {
            "available": True,
            "selected": meta.get("selected"),
            "version": meta.get("version"),
            "target": meta.get("target"),
            "trained_at": meta.get("trained_at"),
            "metrics": meta.get("selected_metrics"),
            "dataset": meta.get("dataset"),
            "features": FEATURES,
            "feature_metadata": FEATURE_METADATA,
            "models": meta.get("models", []),
            "selection": meta.get("selection"),
            "figures": meta.get("figures", []),
            "limitations": meta.get("limitations"),
        }


active_model_service = ActiveModelService()


def registry_snapshot() -> dict[str, Any]:
    if not REGISTRY_FILE.exists():
        return {"available": False}
    return json.loads(REGISTRY_FILE.read_text(encoding="utf-8"))


def touch_reload() -> str:
    active_model_service.reload()
    return datetime.now(timezone.utc).isoformat()


def artifact_path(name: str) -> Path:
    return settings.ml_dir / name
