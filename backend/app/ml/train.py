"""Entrenamiento, evaluación y selección de los cinco modelos de IA (CRISP-DM).

Ejecución:
    python -m app.ml.train[--require-real-labels]

Origen de la etiqueta
---------------------
`load_or_build_labels` usa `backend/ml_artifacts/real_labels.csv` cuando existe
y está validado (columnas `plot_id,inconsistencia`, cobertura total y ambas
clases). Esa tabla debe provenir de revisión experta; este módulo no la genera.
Si no existe, el generador `build_labels` queda como fallback **demostrativo**
y todas las métricas se marcan como tales. La partición es 70/15/15 con
estrategia temporal/agrupada cuando aplica; la prueba se evalúa sólo después
de fijar el modelo con entrenamiento + validación.
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.base import BaseEstimator, ClassifierMixin, clone
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import RandomizedSearchCV, StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy import delete, select

from app.core.config import settings
from app.core.db import SessionLocal
from app.ml.features import FEATURES, FEATURE_METADATA, build_feature_frame
from app.ml.labels import REAL_LABELS_PATH, load_real_labels, read_real_labels
from app.ml.split import partition_70_15_15
from app.models import ModelRegistry

RANDOM_STATE = 42
# El sandbox de este equipo deniega tuber�as con nombre usadas por loky/multiprocessing,
# por lo que el entrenamiento se ejecuta en un solo proceso (suficiente para este volumen).
N_JOBS = 1
TARGET = "inconsistencia"
FIGURE_DIR = settings.figures_dir
ML_DIR = settings.ml_dir
VERSION = "1.0.0"

LATENT_WEIGHTS: dict[str, float] = {
    "document_coverage": -2.4,
    "has_siembra": -1.1,
    "has_cosecha": -1.3,
    "has_transporte": -0.9,
    "sequence_violations": 1.25,
    "declared_gps_km": 0.55,
    "unverified_ratio": 1.35,
    "n_invalid_documents": 0.85,
    "n_expired_documents": 0.6,
    "max_event_gap_days": 0.5,
    "quantity_balance": 1.15,
    "n_transfers": 0.35,
    "n_events": -0.25,
    "days_since_last_event": 0.35,
    "forest_loss_rate": 0.45,
    "dist_protected_km": -0.2,
}

LABEL_NOTE = (
    "Etiquetas sintéticas generadas con un proceso latente documentado "
    "(LATENT_WEIGHTS, ruido gaussiano sigma=1.05, umbral de probabilidad 0.5) "
    "sobre datos semilla de demostración. Sustituir por etiquetas de revisión "
    "experta antes de usar las métricas como evidencia científica."
)
REAL_LABEL_NOTE = (
    "Etiquetas de revisión experta cargadas desde backend/ml_artifacts/"
    "real_labels.csv. La validez científica depende del protocolo de revisión, "
    "la cobertura y la trazabilidad del dataset activo."
)


# ---------------------------------------------------------------------------
# Modelos (clases definidas en app.ml.models para que joblib las cargue
# desde el servidor y no desde __main__)
# ---------------------------------------------------------------------------
from app.ml.models import (  # noqa: E402
    HybridRFIsolationForest,
    HybridXGBGeo,
    IsolationForestWrapper,
)


# Etiquetas sintéticas
# ---------------------------------------------------------------------------
def build_labels(frame: pd.DataFrame) -> pd.DataFrame:
    rng = np.random.default_rng(RANDOM_STATE)
    z = pd.DataFrame(index=frame.index)
    for name in FEATURES:
        series = frame[name].astype(float)
        std = series.std(ddof=0) or 1.0
        z[name] = (series - series.mean()) / std
    latent = np.full(len(frame), -0.55)
    for name, weight in LATENT_WEIGHTS.items():
        if name in z.columns:
            latent = latent + weight * z[name].to_numpy()
    latent = latent + rng.normal(0, 1.05, len(frame))
    probability = 1 / (1 + np.exp(-latent))
    labels = (probability > 0.5).astype(int)

    # Nivel de riesgo latente (para el reporte multiclase de contexto)
    pressure = (
        0.45 * z["forest_loss_rate"].to_numpy()
        + 0.25 * z["forest_loss_yoy"].to_numpy()
        - 0.30 * np.clip(z["dist_protected_km"].to_numpy(), -3, 3)
        + 0.35 * z["area_ha"].to_numpy()
        + 0.40 * labels
        + rng.normal(0, 0.5, len(frame))
    )
    level = pd.cut(
        pressure,
        bins=[-np.inf, -0.45, 0.25, 0.95, np.inf],
        labels=["bajo", "medio", "alto", "critico"],
    ).astype(str)
    return pd.DataFrame(
        {
            "plot_id": frame["plot_id"].astype(int),
            "inconsistencia": labels,
            "probabilidad_latente": probability.round(4),
            "nivel_riesgo_latente": level,
        }
    )


def load_or_build_labels(
    frame: pd.DataFrame, *, allow_demo: bool = True
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Devuelve etiquetas reales validadas o, si se permite, etiquetas demo.

    Un archivo real presente pero inválido produce error: nunca se sustituye
    silenciosamente por etiquetas sintéticas.
    """
    if read_real_labels() is not None:
        labels = load_real_labels(frame)
        if labels is None:  # pragma: no cover - read_real_labels ya garantiza el archivo
            raise ValueError("No fue posible alinear las etiquetas reales con el dataset")
        info: dict[str, Any] = {
            "real": True,
            "source": "expert_review",
            "path": str(REAL_LABELS_PATH),
            "note": REAL_LABEL_NOTE,
            "dataset_source": "Dataset activo con etiquetas de revisión experta",
            "label_weights": None,
        }
        return labels, info

    if not allow_demo:
        raise FileNotFoundError(
            f"No existe {REAL_LABELS_PATH}. Entregue etiquetas de revisión experta "
            "o ejecute sin --require-real-labels para usar el fallback demostrativo."
        )
    return build_labels(frame), {
        "real": False,
        "source": "demo_latent",
        "path": None,
        "note": LABEL_NOTE,
        "dataset_source": "Datos semilla sintéticos de demostración (SYMOS)",
        "label_weights": LATENT_WEIGHTS,
    }


def _data_note(label_info: dict[str, Any] | None) -> str:
    if label_info and label_info.get("real"):
        return " (etiquetas de revisión experta)"
    return " (etiquetas demostrativas)"


# ---------------------------------------------------------------------------
# Métricas
# ---------------------------------------------------------------------------
def specificity(y_true, y_pred) -> float:
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    tn, fp = cm[0, 0], cm[0, 1]
    return float(tn / (tn + fp)) if (tn + fp) else 0.0


def compute_metrics(y_true, y_pred, y_score) -> dict[str, float]:
    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "specificity": round(specificity(y_true, y_pred), 4),
        "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, y_score)), 4),
        "average_precision": round(float(average_precision_score(y_true, y_score)), 4),
    }


def bootstrap_ci(y_true, y_pred, y_score, n_boot: int = 800) -> dict[str, list[float]]:
    rng = np.random.default_rng(RANDOM_STATE)
    n = len(y_true)
    f1s, aucs = [], []
    for _ in range(n_boot):
        idx = rng.integers(0, n, n)
        if len(np.unique(y_true[idx])) < 2:
            continue
        f1s.append(f1_score(y_true[idx], y_pred[idx], zero_division=0))
        aucs.append(roc_auc_score(y_true[idx], y_score[idx]))
    def interval(values):
        arr = np.asarray(values)
        return [round(float(np.percentile(arr, 2.5)), 4), round(float(np.percentile(arr, 97.5)), 4)]
    return {"f1_ci95": interval(f1s), "roc_auc_ci95": interval(aucs), "n_boot": len(f1s)}


def mcnemar_test(y_true, pred_a, pred_b) -> dict[str, Any]:
    correct_a = pred_a == y_true
    correct_b = pred_b == y_true
    b = int(np.sum(correct_a & ~correct_b))
    c = int(np.sum(~correct_a & correct_b))
    if b + c == 0:
        return {"b": b, "c": c, "p_value": 1.0, "note": "Sin discordancias"}
    result = stats.binomtest(min(b, c), b + c, 0.5)
    return {
        "b": b,
        "c": c,
        "statistic": float(min(b, c)),
        "p_value": round(float(result.pvalue), 5),
        "method": "McNemar exacto (binomial)",
    }


# ---------------------------------------------------------------------------
# Figuras
# ---------------------------------------------------------------------------
def _save(fig, name: str, title: str) -> dict[str, str]:
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    png = FIGURE_DIR / f"{name}.png"
    svg = FIGURE_DIR / f"{name}.svg"
    fig.tight_layout()
    fig.savefig(png, dpi=300, bbox_inches="tight", facecolor="white")
    fig.savefig(svg, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return {"id": name, "title": title, "png": f"/static/figures/{name}.png", "svg": f"/static/figures/{name}.svg"}


def figure_eda(
    frame: pd.DataFrame, labels: pd.DataFrame, data_note: str = ""
) -> list[dict[str, str]]:
    figures: list[dict[str, str]] = []
    fig, axes = plt.subplots(1, 3, figsize=(15, 4))
    axes[0].hist(frame["area_ha"], bins=24, color="#2f855a", edgecolor="white")
    axes[0].set_title("Distribución del área de los lotes (ha)")
    axes[0].set_xlabel("Hectáreas")
    counts = labels["inconsistencia"].value_counts().sort_index()
    axes[1].bar(["Consistente", "Con inconsistencia"], counts.values, color=["#2f855a", "#c53030"])
    axes[1].set_title(f"Balance de clases{data_note}")
    for value, color in ((0, "#2f855a"), (1, "#c53030")):
        subset = frame.loc[labels["inconsistencia"] == value, "document_coverage"]
        axes[2].hist(subset, bins=12, alpha=0.6, color=color, label=f"clase {value}")
    axes[2].set_title("Cobertura documental por clase")
    axes[2].legend()
    figures.append(_save(fig, "eda_balance", "Distribuciones y balance de clases"))

    corr = frame[FEATURES].astype(float).corr(method="spearman")
    fig, ax = plt.subplots(figsize=(10, 8))
    im = ax.imshow(corr, cmap="RdBu_r", vmin=-1, vmax=1)
    ax.set_xticks(range(len(corr.columns)))
    ax.set_yticks(range(len(corr.columns)))
    ax.set_xticklabels(corr.columns, rotation=90, fontsize=7)
    ax.set_yticklabels(corr.columns, fontsize=7)
    ax.set_title(f"Correlación de Spearman entre variables{data_note}")
    fig.colorbar(im, ax=ax, shrink=0.8)
    figures.append(_save(fig, "eda_correlacion", "Matriz de correlación de Spearman"))
    return figures


def figure_geo(db) -> dict[str, str]:
    """Análisis geoespacial del EDA: distribución territorial por nivel de riesgo."""
    from sqlalchemy import select

    from app.models import Plot
    from app.services.risk_engine import latest_assessments

    plots = db.execute(select(Plot)).scalars().all()
    if not plots:
        return {}
    risks = latest_assessments(db, [p.id for p in plots])
    palette = {"bajo": "#2d6a4f", "medio": "#d69e2e", "alto": "#dd6b20", "critico": "#c53030"}

    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))
    ax = axes[0]
    for level, color in palette.items():
        subset = [p for p in plots if risks.get(p.id) and risks[p.id].risk_level == level]
        if not subset:
            continue
        ax.scatter(
            [float(p.longitude) for p in subset],
            [float(p.latitude) for p in subset],
            s=[max(12.0, float(p.area_ha) * 6) for p in subset],
            c=color, alpha=0.75, edgecolors="white", linewidths=0.4,
            label=f"Riesgo {level} ({len(subset)})",
        )
    pending = [p for p in plots if p.id not in risks]
    if pending:
        ax.scatter(
            [float(p.longitude) for p in pending],
            [float(p.latitude) for p in pending],
            s=10, c="#a0aec0", alpha=0.6, label=f"Sin evaluar ({len(pending)})",
        )
    ax.set_xlabel("Longitud (WGS84)")
    ax.set_ylabel("Latitud (WGS84)")
    ax.set_title("Distribución territorial de lotes por nivel de riesgo")
    ax.legend(fontsize=7, loc="lower left")
    ax.grid(alpha=0.25)

    ax2 = axes[1]
    frame = build_feature_frame(db, [p.id for p in plots])
    level_by_plot = {p.id: (risks[p.id].risk_level if p.id in risks else None) for p in plots}
    if not frame.empty:
        frame = frame.assign(level=frame["plot_id"].map(level_by_plot))
        for level, color in palette.items():
            subset = frame[frame["level"] == level]
            if subset.empty:
                continue
            ax2.scatter(
                subset["dist_protected_km"].clip(upper=150),
                subset["forest_loss_rate"] * 100,
                c=color, alpha=0.75, s=24, label=level, edgecolors="white", linewidths=0.3,
            )
    ax2.set_xlabel("Distancia al área protegida más cercana (km, truncada a 150)")
    ax2.set_ylabel("Tasa de pérdida de bosque distrital (%)")
    ax2.set_title("Plano de presión ambiental: proximidad × pérdida de bosque")
    ax2.legend(fontsize=7, title="Riesgo", title_fontsize=7)
    ax2.grid(alpha=0.25)

    return _save(fig, "eda_geoespacial", "Análisis geoespacial del EDA")


def figure_confusion(name: str, label: str, y_true, y_pred) -> dict[str, str]:
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    fig, ax = plt.subplots(figsize=(5, 4.2))
    im = ax.imshow(cm, cmap="Greens")
    for (i, j), value in np.ndenumerate(cm):
        ax.text(j, i, f"{value}", ha="center", va="center",
                color="white" if value > cm.max() / 2 else "#1a202c", fontsize=13)
    ax.set_xticks([0, 1], ["Pred. consistente", "Pred. inconsistente"], fontsize=9)
    ax.set_yticks([0, 1], ["Real consistente", "Real inconsistente"], fontsize=9)
    ax.set_title(f"Matriz de confusión — {label}", fontsize=10)
    fig.colorbar(im, ax=ax, shrink=0.8)
    return _save(fig, f"confusion_{name}", f"Matriz de confusión — {label}")


def figure_curves(
    results: dict[str, dict], y_test, data_note: str = ""
) -> list[dict[str, str]]:
    fig, ax = plt.subplots(figsize=(7, 5.5))
    for name, data in results.items():
        fpr, tpr, _ = roc_curve(y_test, data["y_score"])
        ax.plot(fpr, tpr, label=f"{data['label']} (AUC={data['metrics']['roc_auc']:.3f})")
    ax.plot([0, 1], [0, 1], "--", color="#a0aec0", label="Azar")
    ax.set_xlabel("Tasa de falsos positivos")
    ax.set_ylabel("Tasa de verdaderos positivos (sensibilidad)")
    ax.set_title(f"Curvas ROC — evaluación final de los cinco modelos{data_note}")
    ax.legend(fontsize=7, loc="lower right")
    ax.grid(alpha=0.3)
    roc_fig = _save(fig, "roc_curves", "Curvas ROC de los cinco modelos")

    fig, ax = plt.subplots(figsize=(7, 5.5))
    for name, data in results.items():
        precision, recall, _ = precision_recall_curve(y_test, data["y_score"])
        ap = data["metrics"]["average_precision"]
        ax.plot(recall, precision, label=f"{data['label']} (AP={ap:.3f})")
    ax.set_xlabel("Sensibilidad (recall)")
    ax.set_ylabel("Precisión")
    ax.set_title(f"Curvas Precisión-Recall{data_note}")
    ax.legend(fontsize=7)
    ax.grid(alpha=0.3)
    pr_fig = _save(fig, "pr_curves", "Curvas Precisión-Recall")
    return [roc_fig, pr_fig]


def figure_comparison(
    results: dict[str, dict], data_note: str = ""
) -> dict[str, str]:
    names = [data["label"] for data in results.values()]
    metric_keys = ["accuracy", "precision", "recall", "specificity", "f1", "roc_auc"]
    x = np.arange(len(metric_keys))
    width = 0.15
    fig, ax = plt.subplots(figsize=(11, 5))
    for i, (key, data) in enumerate(results.items()):
        values = [data["metrics"][m] for m in metric_keys]
        ax.bar(x + i * width, values, width, label=data["label"])
    ax.set_xticks(x + width * 2, [m.upper() for m in metric_keys])
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("Valor de la métrica")
    ax.set_title(f"Comparación de métricas por modelo (conjunto de prueba{data_note})")
    ax.legend(fontsize=7, ncol=3)
    ax.grid(axis="y", alpha=0.3)
    return _save(fig, "model_comparison", "Comparación de métricas por modelo")


def figure_importance(feature_names: list[str], importances: np.ndarray) -> dict[str, str]:
    order = np.argsort(importances)[::-1][:15]
    fig, ax = plt.subplots(figsize=(8, 5.5))
    labels = [FEATURE_METADATA.get(feature_names[i], {}).get("label", feature_names[i]) for i in order]
    ax.barh(range(len(order)), importances[order][::-1], color="#2b6cb0")
    ax.set_yticks(range(len(order)), labels[::-1], fontsize=8)
    ax.set_xlabel("Importancia (permutación, caída de ROC-AUC)")
    ax.set_title("Importancia de variables del modelo seleccionado")
    ax.grid(axis="x", alpha=0.3)
    return _save(fig, "feature_importance", "Importancia de variables (permutación)")


def figure_shap(
    bundle_model, X_sample: np.ndarray, data_note: str = ""
) -> dict[str, str]:
    values = None
    exact = False
    try:
        import xgboost

        target = getattr(bundle_model, "model_", bundle_model)
        if isinstance(target, xgboost.XGBClassifier):
            matrix = (
                bundle_model.transform_features(X_sample)
                if hasattr(bundle_model, "transform_features")
                else X_sample
            )
            contribs = target.get_booster().predict(
                xgboost.DMatrix(matrix), pred_contribs=True
            )
            values = np.abs(contribs[:, :-1]).mean(axis=0)[: len(FEATURES)]
            exact = True
    except Exception:  # noqa: BLE001
        values = None
    if values is None:
        importances = getattr(bundle_model, "feature_importances_", None)
        if importances is None:
            return {}
        values = np.asarray(importances, dtype=float)[: len(FEATURES)]
    order = np.argsort(values)[::-1][:12]
    fig, ax = plt.subplots(figsize=(8, 5))
    labels = [FEATURE_METADATA.get(FEATURES[i], {}).get("label", FEATURES[i]) for i in order]
    ax.barh(range(len(order)), values[order][::-1], color="#6b46c1")
    ax.set_yticks(range(len(order)), labels[::-1], fontsize=8)
    ax.set_xlabel(
        "|SHAP| medio (impacto sobre la predicción)" if exact
        else "Importancia del modelo (magnitud relativa)"
    )
    title = (
        "Resumen SHAP (TreeSHAP exacto) del modelo seleccionado"
        if exact
        else "Importancia de variables del modelo seleccionado"
    )
    ax.set_title(f"{title}{data_note}", fontsize=10)
    ax.grid(axis="x", alpha=0.3)
    return _save(fig, "shap_summary", title)


def figure_cv(cv_scores: dict[str, list[float]]) -> dict[str, str]:
    fig, ax = plt.subplots(figsize=(8, 4.5))
    labels = list(cv_scores.keys())
    ax.boxplot([cv_scores[k] for k in labels], tick_labels=labels, showmeans=True)
    ax.set_ylabel("F1 en validación cruzada (5 particiones)")
    ax.set_title("Estabilidad de los modelos en validación cruzada estratificada")
    ax.tick_params(axis="x", labelrotation=15, labelsize=8)
    ax.grid(axis="y", alpha=0.3)
    return _save(fig, "cv_stability", "Estabilidad en validación cruzada")


# ---------------------------------------------------------------------------
# Entrenamiento
# ---------------------------------------------------------------------------
def model_zoo() -> dict[str, dict[str, Any]]:
    from xgboost import XGBClassifier

    return {
        "rf": {
            "label": "Random Forest",
            "family": "individual",
            "estimator": RandomForestClassifier(random_state=RANDOM_STATE, n_jobs=N_JOBS),
            "param_dist": {
                "n_estimators": [200, 350, 500],
                "max_depth": [None, 6, 10, 14],
                "min_samples_leaf": [1, 2, 4],
                "max_features": ["sqrt", 0.5],
                "class_weight": ["balanced", "balanced_subsample"],
            },
            "interpretability": 0.9,
        },
        "xgb": {
            "label": "XGBoost",
            "family": "individual",
            "estimator": XGBClassifier(
                random_state=RANDOM_STATE, n_jobs=N_JOBS, eval_metric="logloss", tree_method="hist"
            ),
            "param_dist": {
                "n_estimators": [250, 400, 600],
                "max_depth": [3, 4, 6],
                "learning_rate": [0.03, 0.06, 0.12],
                "subsample": [0.8, 0.9, 1.0],
                "colsample_bytree": [0.7, 0.9, 1.0],
            },
            "interpretability": 0.85,
        },
        "iforest": {
            "label": "Isolation Forest",
            "family": "individual",
            "estimator": IsolationForestWrapper(),
            "param_dist": {"contamination": [0.12, 0.2, 0.3, 0.4], "n_estimators": [200, 300]},
            "interpretability": 0.55,
        },
        "hybrid_rf_iforest": {
            "label": "Híbrido RF + Isolation Forest",
            "family": "hibrido",
            "estimator": HybridRFIsolationForest(),
            "param_dist": {"n_estimators": [200, 300, 450], "contamination": [0.12, 0.18, 0.25]},
            "interpretability": 0.7,
        },
        "hybrid_xgb_geo": {
            "label": "Híbrido XGBoost + geoespacial",
            "family": "hibrido",
            "estimator": HybridXGBGeo(),
            "param_dist": {
                "n_estimators": [300, 450, 600],
                "max_depth": [3, 4, 5],
                "learning_rate": [0.04, 0.08, 0.12],
            },
            "interpretability": 0.75,
        },
    }


def train_all(frame: pd.DataFrame, labels: pd.DataFrame) -> dict[str, Any]:
    X_all = frame[FEATURES].astype(float).fillna(0.0).to_numpy()
    y_all = labels[TARGET].to_numpy()
    group_col = next(
        (name for name in ("farm_unit_id", "producer_id", "group_id") if name in frame.columns),
        None,
    )
    time_col = "harvest_year" if "harvest_year" in frame.columns else None
    partition = partition_70_15_15(
        frame, labels, target=TARGET, group_col=group_col, time_col=time_col, seed=RANDOM_STATE
    )
    idx_train = np.asarray(partition["indices"]["train"], dtype=int)
    idx_val = np.asarray(partition["indices"]["validation"], dtype=int)
    idx_test = np.asarray(partition["indices"]["test"], dtype=int)
    X_train, y_train = X_all[idx_train], y_all[idx_train]
    X_val, y_val = X_all[idx_val], y_all[idx_val]
    X_test, y_test = X_all[idx_test], y_all[idx_test]

    # La validación cruzada y la búsqueda ocurren sólo dentro del 70 % de entrenamiento.
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE)
    results: dict[str, dict[str, Any]] = {}
    cv_scores: dict[str, list[float]] = {}
    models: dict[str, Any] = {}
    pipelines: dict[str, Any] = {}

    for key, spec in model_zoo().items():
        started = time.perf_counter()
        base = spec["estimator"]
        # Los modelos de �rboles no requieren normalizaci�n; el h�brido geoespacial
        # necesita valores en escala original para sus interacciones.
        needs_scaling = key in {"iforest", "hybrid_rf_iforest"}
        steps = [("imputer", SimpleImputer(strategy="median"))]
        if needs_scaling:
            steps.append(("scaler", StandardScaler()))
        steps.append(("model", base))
        pipeline = Pipeline(steps)

        param_grid = {f"model__{k}": v for k, v in spec["param_dist"].items()}
        search = RandomizedSearchCV(
            pipeline,
            param_distributions=param_grid,
            n_iter=min(10, max(4, int(np.prod([len(v) for v in spec["param_dist"].values()]) ** (1 / 3)))),
            scoring="f1",
            cv=3,
            random_state=RANDOM_STATE,
            n_jobs=N_JOBS,
            refit=True,
        )
        search.fit(X_train, y_train)
        best = search.best_estimator_

        scores = []
        for train_idx, val_idx in cv.split(X_train, y_train):
            fold_model = clone(best)
            fold_model.fit(X_train[train_idx], y_train[train_idx])
            pred = fold_model.predict(X_train[val_idx])
            scores.append(float(f1_score(y_train[val_idx], pred, zero_division=0)))
        cv_scores[spec["label"]] = [round(s, 4) for s in scores]

        # La comparación y selección usan el 15 % de validación; la prueba sigue aislada.
        y_score_val = best.predict_proba(X_val)[:, 1]
        y_pred_val = (y_score_val >= 0.5).astype(int)
        selection_metrics = compute_metrics(y_val, y_pred_val, y_score_val)
        elapsed = time.perf_counter() - started
        results[key] = {
            "label": spec["label"],
            "family": spec["family"],
            "selection_metrics": selection_metrics,
            "metrics": selection_metrics,  # se sustituye por la evaluación final tras seleccionar
            "ci": bootstrap_ci(y_val, y_pred_val, y_score_val),
            "cv_f1_mean": round(float(np.mean(scores)), 4),
            "cv_f1_std": round(float(np.std(scores)), 4),
            "cv_folds": [round(s, 4) for s in scores],
            "seconds": round(elapsed, 2),
            "false_positives": int(np.sum((y_pred_val == 1) & (y_val == 0))),
            "false_negatives": int(np.sum((y_pred_val == 0) & (y_val == 1))),
            "hyperparams": {k.split("__", 1)[1]: v for k, v in search.best_params_.items()},
            "interpretability": spec["interpretability"],
            "y_score_val": y_score_val,
            "y_pred_val": y_pred_val,
            "confusion_matrix": confusion_matrix(y_val, y_pred_val, labels=[0, 1]).tolist(),
        }
        models[key] = best
        pipelines[key] = best

    # --- Pruebas estadísticas ---------------------------------------------
    fold_matrix = np.array([cv_scores[label] for label in cv_scores])
    friedman_p = None
    try:
        friedman_p = round(float(stats.friedmanchisquare(*fold_matrix).pvalue), 5)
    except ValueError:
        friedman_p = None

    ordered = sorted(results.items(), key=lambda kv: kv[1]["selection_metrics"]["f1"], reverse=True)
    best_key = ordered[0][0]
    post_hoc = []
    for key, data in ordered[1:]:
        try:
            wil = stats.wilcoxon(
                results[best_key]["cv_folds"], data["cv_folds"], zero_method="zsplit"
            )
            post_hoc.append(
                {
                    "comparison": f"{results[best_key]['label']} vs {data['label']}",
                    "p_value": round(float(wil.pvalue), 5),
                    "statistic": round(float(wil.statistic), 4),
                    "test": "Wilcoxon signed-rank (F1 por partición)",
                }
            )
        except ValueError:
            continue

    # McNemar se calcula después de la evaluación final sobre el 15 % de prueba.

    # --- Selección multicriterio ------------------------------------------
    def score_model(key: str) -> float:
        m = results[key]["selection_metrics"]
        fpr = 1 - m["specificity"]
        stability = 1 - min(1.0, results[key]["cv_f1_std"] * 4)
        speed = 1 / (1 + results[key]["seconds"] / 15)
        interpretability = results[key]["interpretability"]
        return round(
            0.30 * m["f1"]
            + 0.20 * m["roc_auc"]
            + 0.15 * m["recall"]
            + 0.10 * stability
            + 0.10 * (1 - fpr)
            + 0.05 * speed
            + 0.10 * interpretability,
            4,
        )

    ranking = sorted(
        (
            {
                "key": key,
                "label": data["label"],
                "selection_score": score_model(key),
                "metrics": data["metrics"],
                "selection_metrics": data["selection_metrics"],
                "cv_f1_mean": data["cv_f1_mean"],
                "cv_f1_std": data["cv_f1_std"],
                "seconds": data["seconds"],
                "interpretability": data["interpretability"],
                "false_positives": data["false_positives"],
                "false_negatives": data["false_negatives"],
            }
            for key, data in results.items()
        ),
        key=lambda item: item["selection_score"],
        reverse=True,
    )
    selected_key = ranking[0]["key"]

    # --- Evaluación final única sobre el 15 % de prueba ---------------------
    # Se ejecuta después de congelar el ranking; no alimenta selección ni CV.
    for key, data in results.items():
        y_score = models[key].predict_proba(X_test)[:, 1]
        y_pred = (y_score >= 0.5).astype(int)
        data["metrics"] = compute_metrics(y_test, y_pred, y_score)
        data["ci"] = bootstrap_ci(y_test, y_pred, y_score)
        data["y_score"] = y_score
        data["y_pred"] = y_pred
        data["confusion_matrix"] = confusion_matrix(y_test, y_pred, labels=[0, 1]).tolist()
        data["false_positives"] = int(np.sum((y_pred == 1) & (y_test == 0)))
        data["false_negatives"] = int(np.sum((y_pred == 0) & (y_test == 1)))
    for item in ranking:
        final = results[item["key"]]
        item["metrics"] = final["metrics"]
        item["false_positives"] = final["false_positives"]
        item["false_negatives"] = final["false_negatives"]

    mcnemar = mcnemar_test(
        y_test, results[best_key]["y_pred"], results[ordered[1][0]]["y_pred"]
    )

    return {
        "results": results,
        "cv_scores": cv_scores,
        "models": models,
        "ranking": ranking,
        "selected_key": selected_key,
        "X_train": X_train,
        "X_val": X_val,
        "X_test": X_test,
        "y_train": y_train,
        "y_val": y_val,
        "y_test": y_test,
        "idx_train": idx_train,
        "idx_val": idx_val,
        "idx_test": idx_test,
        "partition": partition,
        "friedman_p": friedman_p,
        "post_hoc": post_hoc,
        "mcnemar": mcnemar,
    }


def persist(
    frame: pd.DataFrame,
    labels: pd.DataFrame,
    trained: dict[str, Any],
    figures: list[dict],
    label_info: dict[str, Any] | None = None,
) -> dict[str, Any]:
    label_info = label_info or {}
    data_note = _data_note(label_info)
    selected_key = trained["selected_key"]
    best_pipeline = trained["models"][selected_key]
    label_table = dict(zip([r["key"] for r in trained["ranking"]], [r["label"] for r in trained["ranking"]]))
    selected_name = label_table[selected_key]

    X_test = trained["X_test"]
    y_test = trained["y_test"]

    # Importancia por permutación sobre el conjunto de prueba (modelo seleccionado)
    perm = permutation_importance(
        best_pipeline, X_test, y_test, n_repeats=12, random_state=RANDOM_STATE, scoring="roc_auc"
    )
    importances = np.clip(perm.importances_mean, 0, None)
    fig_imp = figure_importance(FEATURES, importances)
    figures.append(fig_imp)

    baseline = {
        name: {
            "mean": round(float(frame[name].astype(float).mean()), 4),
            "std": round(float(frame[name].astype(float).std(ddof=0)) or 1.0, 4),
            "median": round(float(frame[name].astype(float).median()), 4),
        }
        for name in FEATURES
    }
    importance_map = {
        name: round(float(value), 6) for name, value in zip(FEATURES, importances)
    }

    estimator = best_pipeline.named_steps["model"]
    shap_fig = figure_shap(estimator, X_test, data_note)
    if shap_fig:
        figures.append(shap_fig)

    figures.append(figure_cv(trained["cv_scores"]))

    bundle = {
        "model": best_pipeline,
        "imputer": best_pipeline.named_steps.get("imputer"),
        "scaler": best_pipeline.named_steps.get("scaler"),
        "features": FEATURES,
        "name": selected_name,
        "version": VERSION,
        "holdout_auc": trained["results"][selected_key]["metrics"]["roc_auc"],
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "importances": importance_map,
        "baseline": baseline,
    }
    ML_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, ML_DIR / "active_model.joblib")

    partition = trained["partition"]
    is_real = bool(label_info.get("real"))
    dataset_info = {
        "source": label_info.get("dataset_source", LABEL_NOTE),
        "rows": int(len(frame)),
        "train_rows": int(len(trained["X_train"])),
        "validation_rows": int(len(trained["X_val"])),
        "test_rows": int(len(trained["X_test"])),
        "features": len(FEATURES),
        "class_balance": {
            "positivos": int(labels[TARGET].sum()),
            "negativos": int((1 - labels[TARGET]).sum()),
            "tasa_positivos": round(float(labels[TARGET].mean()), 4),
        },
        "label_source": label_info.get("source"),
        "label_path": label_info.get("path"),
        # Se conserva `label_generation` por compatibilidad con /modelos (frontend).
        "label_generation": label_info.get("note", LABEL_NOTE),
        "label_note": label_info.get("note", LABEL_NOTE),
        "label_weights": label_info.get("label_weights"),
        "partition": {
            "strategy": partition["strategy"],
            "reason": partition["reason"],
            "target_ratios": partition["target_ratios"],
            "effective_ratios": partition["effective_ratios"],
            "rows": partition["rows"],
            "class_balance": partition["class_balance"],
            "time_ranges": partition["time_ranges"],
            "group_column": partition["group_column"],
            "time_column": partition["time_column"],
            "test_isolated": partition["test_isolated"],
        },
        "random_state": RANDOM_STATE,
        "generated_on": date.today().isoformat(),
    }

    selection_meta = {
        "criterion": (
            "Índice multicriterio: 30% F1, 20% ROC-AUC, 15% recall, 10% estabilidad (CV), "
            "10% especificidad, 5% velocidad, 10% interpretabilidad. No se selecciona "
            "exclusivamente por accuracy."
        ),
        "ranking": trained["ranking"],
        "selected_on": "validación (15 %) + validación cruzada dentro del 70 % de entrenamiento",
        "test_used_only_after_selection": True,
        "friedman_p_value": trained["friedman_p"],
        "post_hoc": trained["post_hoc"],
        "mcnemar_top2": trained["mcnemar"],
    }

    models_payload = []
    for item in trained["ranking"]:
        data = trained["results"][item["key"]]
        models_payload.append(
            {
                "key": item["key"],
                "name": data["label"],
                "family": data["family"],
                "metrics": data["metrics"],
                "selection_metrics": data["selection_metrics"],
                "ci": data["ci"],
                "cv_f1_mean": data["cv_f1_mean"],
                "cv_f1_std": data["cv_f1_std"],
                "cv_folds": data["cv_folds"],
                "seconds": data["seconds"],
                "false_positives": data["false_positives"],
                "false_negatives": data["false_negatives"],
                "confusion_matrix": data["confusion_matrix"],
                "hyperparams": data["hyperparams"],
                "selection_score": item["selection_score"],
                "is_selected": item["key"] == selected_key,
            }
        )

    meta = {
        "selected": selected_name,
        "selected_key": selected_key,
        "version": VERSION,
        "target": TARGET,
        "trained_at": bundle["trained_at"],
        "selected_metrics": trained["results"][selected_key]["metrics"],
        "dataset": dataset_info,
        "models": models_payload,
        "selection": selection_meta,
        "figures": figures,
        "feature_importance": importance_map,
        "explanation_note": (
            "El modelo seleccionado es un ensamble de árboles sin SHAP exacto instalado: "
            "las contribuciones individuales se aproximan con importancia por permutación "
            "ponderada por la desviación estandarizada de la variable (método documentado). "
            "Para los modelos XGBoost se dispone de TreeSHAP exacto."
        ),
        "limitations": (
            (
                "Métricas calculadas sobre etiquetas de revisión experta. La generalización "
                "depende del protocolo de revisión y de la cobertura del dataset activo; "
                "no se afirma superioridad científica sin contrastes estadísticos y efecto práctico."
            )
            if is_real
            else (
                "Métricas demostrativas: provienen de etiquetas sintéticas. En detección de "
                "inconsistencias los falsos negativos implican registros sospechosos no "
                "detectados, por lo que la revisión humana sigue siendo obligatoria. La "
                "capacidad de generalización debe reevaluarse con un conjunto piloto etiquetado."
            )
        ),
    }
    (ML_DIR / "active_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    (ML_DIR / "registry.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    (ML_DIR / "split_indices.json").write_text(
        json.dumps(
            {
                "strategy": partition["strategy"],
                "reason": partition["reason"],
                "seed": partition["seed"],
                "target_ratios": partition["target_ratios"],
                "effective_ratios": partition["effective_ratios"],
                "rows": partition["rows"],
                "class_balance": partition["class_balance"],
                "indices": partition["indices"],
                "plot_ids": partition["plot_ids"],
                "time_ranges": partition["time_ranges"],
                "generated_on": date.today().isoformat(),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    labels_filename = "labels_reviewed_snapshot.csv" if is_real else "labels_demo.csv"
    labels.to_csv(ML_DIR / labels_filename, index=False, encoding="utf-8")

    # Registro en base de datos
    with SessionLocal() as db:
        db.execute(delete(ModelRegistry))
        for payload in models_payload:
            db.add(
                ModelRegistry(
                    name=payload["name"],
                    version=VERSION,
                    algorithm=payload["name"],
                    family=payload["family"],
                    target=TARGET,
                    is_active=payload["is_selected"],
                    metrics={**payload["metrics"], "ci": payload["ci"], "cv": payload["cv_folds"],
                             "selection_score": payload["selection_score"]},
                    hyperparams=payload["hyperparams"],
                    features=FEATURES,
                    dataset_info=dataset_info,
                    artifact_path=str(ML_DIR / "active_model.joblib") if payload["is_selected"] else None,
                    notes=(
                        label_info.get("note", LABEL_NOTE) if is_real else "Métricas demostrativas sobre etiquetas sintéticas"
                    )
                    if payload["is_selected"]
                    else None,
                )
            )
        db.commit()

    from app.ml.service import touch_reload

    touch_reload()
    meta["figures"] = figures
    return meta


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Entrena y registra los cinco modelos de SYMOS")
    parser.add_argument("--figures-only", action="store_true", help="Solo regenerar figuras del EDA")
    parser.add_argument(
        "--require-real-labels",
        action="store_true",
        help="Fallar si no existe un archivo de etiquetas de revisión experta",
    )
    args = parser.parse_args(argv)

    with SessionLocal() as db:
        frame = build_feature_frame(db)
    if frame.empty:
        print("No hay lotes registrados. Ejecute primero el sembrado de datos (python -m app.seed_demo).")
        return 1

    labels, label_info = load_or_build_labels(frame, allow_demo=not args.require_real_labels)
    labels_snapshot = labels.copy()
    data_note = _data_note(label_info)
    print(f"Origen de la etiqueta: {label_info['note']}")
    figures = figure_eda(frame, labels, data_note)
    with SessionLocal() as db:
        geo_figure = figure_geo(db)
    if geo_figure:
        figures.append(geo_figure)

    if args.figures_only:
        print("Figuras EDA regeneradas (incluye análisis geoespacial).")
        return 0

    trained = train_all(frame, labels_snapshot)
    partition = trained["partition"]
    print(
        f"Partición {partition['strategy']}: entrenamiento={partition['rows']['train']}, "
        f"validación={partition['rows']['validation']}, prueba={partition['rows']['test']} "
        f"(efectiva={partition['effective_ratios']})"
    )
    for key, data in trained["results"].items():
        figures.append(
            figure_confusion(key, data["label"], trained["y_test"], data["y_pred"])
        )
    figures.extend(figure_curves(trained["results"], trained["y_test"], data_note))
    figures.append(figure_comparison(trained["results"], data_note))

    meta = persist(frame, labels_snapshot, trained, figures, label_info)

    print("\n=== RANKING DE SELECCIÓN ===")
    for item in meta["selection"]["ranking"]:
        print(
            f"{item['selection_score']:.4f}  {item['label']:<32} "
            f"F1={item['metrics']['f1']:.3f} AUC={item['metrics']['roc_auc']:.3f} "
            f"RF1CV={item['cv_f1_mean']:.3f}±{item['cv_f1_std']:.3f}"
        )
    print(f"\nModelo seleccionado: {meta['selected']}")
    print(f"Registro: {settings.ml_dir / 'active_meta.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
