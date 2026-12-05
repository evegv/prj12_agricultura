"""Línea base «registro convencional» (reglas) frente al modelo de IA.

Replica exactamente la partición del entrenamiento (random_state=42) para que la
comparación sea sobre las mismas observaciones y calcula McNemar apareado.
"""
from __future__ import annotations

import json
from pathlib import Path

from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split

from app.core.db import SessionLocal
from app.ml.features import FEATURES, build_feature_frame, rule_flags
from app.ml.service import active_model_service
from app.ml.train import RANDOM_STATE, build_labels

ROOT = Path(__file__).resolve().parent.parent

OUT = ROOT / "docs" / "articulo" / "datos_articulo.json"

with SessionLocal() as db:
    frame = build_feature_frame(db)

labels = build_labels(frame)
y = labels["inconsistencia"].to_numpy()
flags = rule_flags(frame)

X = frame[FEATURES].astype(float).fillna(0.0).to_numpy()
X_train, X_test, y_train, y_test, idx_train, idx_test = train_test_split(
    X, y, range(len(X)), test_size=0.3, stratify=y, random_state=RANDOM_STATE
)
# columnas de reglas alineadas con el mismo índice
flag_matrix = flags.drop(columns=["plot_id"]).to_numpy().astype(int)

hard = [
    "falta_evento_obligatorio",
    "secuencia_invalida",
    "documentacion_incompleta",
    "desvio_geografico",
    "balance_cantidades",
]
hard_idx = [list(flags.columns).index(c) - 1 for c in hard]  # -1 por la columna plot_id

rules_test = flag_matrix[list(idx_test)]
rules_score = rules_test.sum(axis=1)
rules_pred = (rules_score >= 1).astype(int)

def metrics(y_true, y_pred, y_score):
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "specificity": round(float(tn / (tn + fp)), 4) if (tn + fp) else 0.0,
        "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, y_score)), 4)
        if len(set(y_true)) > 1 else 0.0,
        "average_precision": round(float(average_precision_score(y_true, y_score)), 4)
        if len(set(y_true)) > 1 else 0.0,
        "confusion_matrix": confusion_matrix(y_true, y_pred, labels=[0, 1]).tolist(),
        "false_positives": int(fp),
        "false_negatives": int(fn),
    }

rules_metrics = metrics(y_test, rules_pred, rules_score / max(rules_score.max(), 1))

# --- modelo activo sobre la misma partición -----------------------------
model_proba = []
for row in X_test:
    features = {name: float(value) for name, value in zip(FEATURES, row)}
    probability, *_ = active_model_service.predict(None, features)
    model_proba.append(probability)
model_pred = [1 if p >= 0.5 else 0 for p in model_proba]
model_metrics = metrics(y_test, model_pred, model_proba)

# --- McNemar apareado (reglas vs modelo) --------------------------------
correct_rules = rules_pred == y_test
correct_model = (model_pred == y_test)
b = int((correct_rules & ~correct_model).sum())  # acierta reglas y falla el modelo
c = int((~correct_rules & correct_model).sum())  # acierta el modelo y fallan las reglas
from scipy import stats

mcnemar_p = float(stats.binomtest(min(b, c), b + c, 0.5).pvalue) if (b + c) else 1.0

data = json.loads(OUT.read_text(encoding="utf-8"))
data["baseline"] = {
    "descripcion": (
        "Registro convencional: clasifica como inconsistente todo lote con al menos una "
        "regla de auditoría activa (evento obligatorio faltante, secuencia inválida, "
        "documentación incompleta, desvío geográfico > 5 km o desbalance de cantidades)."
    ),
    "reglas": hard,
    "metricas": rules_metrics,
    "modelo_metricas": model_metrics,
    "mcnemar": {"b": b, "c": c, "p_value": round(mcnemar_p, 5)},
    "test_rows": int(len(y_test)),
    "test_positives": int(y_test.sum()),
}
OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

print("REGLAS  :", {k: v for k, v in rules_metrics.items() if k not in {"confusion_matrix"}})
print("MODELO  :", {k: v for k, v in model_metrics.items() if k not in {"confusion_matrix"}})
print("McNemar :", data["baseline"]["mcnemar"], "| test:", len(y_test), "positivos:", int(y_test.sum()))
