"""Pruebas de la Fase 3: métricas, estadística, ranking y reportes.

No requieren base de datos ni entrenamiento: trabajan con predicciones sintéticas y
comprueban los cálculos contra implementaciones de referencia de scikit-learn y
resultados analíticos conocidos. El flujo HTTP se prueba en tests/smoke_fase3.py.
"""
from __future__ import annotations

import csv
import json

import numpy as np
import pytest
from sklearn.metrics import accuracy_score, f1_score

from app.services import eval_metrics as m
from app.services import eval_reports, eval_stats as st


def _predictions(seed: int = 3, per_class: int = 8, noise: float = 0.25) -> list[dict]:
    rng = np.random.default_rng(seed)
    classes = ["bosque", "agua", "suelo"]
    items = []
    for position, name in enumerate(classes):
        for index in range(per_class):
            proba = rng.dirichlet(np.ones(3) * 4)
            true_index = position
            predicted_index = true_index if rng.random() > noise else (true_index + 1) % 3
            proba[predicted_index] += 0.6
            proba = proba / proba.sum()
            items.append(
                {
                    "image_uid": f"IMG-{position}-{index}",
                    "fold": (index % 5) + 1,
                    "y_true": name,
                    "y_pred": classes[predicted_index],
                    "correct": predicted_index == true_index,
                    "confidence": float(proba[predicted_index]),
                    "proba": {clase: float(proba[idx]) for idx, clase in enumerate(classes)},
                }
            )
    return items


# ---------------------------------------------------------------------------
# Métricas
# ---------------------------------------------------------------------------
def test_bloque_de_metricas_coincide_con_sklearn():
    items = _predictions()
    classes = ["bosque", "agua", "suelo"]
    proba = m.probabilities_matrix(items, classes)
    block = m.compute_block([i["y_true"] for i in items], [i["y_pred"] for i in items], proba, classes)
    y_true = [classes.index(i["y_true"]) for i in items]
    y_pred = [classes.index(i["y_pred"]) for i in items]
    assert block["metrics"]["accuracy"] == pytest.approx(accuracy_score(y_true, y_pred), abs=1e-4)
    assert block["metrics"]["f1_macro"] == pytest.approx(
        f1_score(y_true, y_pred, average="macro", zero_division=0), abs=1e-4
    )
    assert block["n"] == len(items)


def test_matriz_confusion_y_normalizacion():
    items = _predictions()
    classes = ["bosque", "agua", "suelo"]
    block = m.compute_block([i["y_true"] for i in items], [i["y_pred"] for i in items],
                            m.probabilities_matrix(items, classes), classes)
    matrix = np.asarray(block["confusion"])
    assert matrix.sum() == len(items)
    assert int(np.trace(matrix)) == block["totals"]["correct"]
    for row in block["normalized"]:
        assert sum(row) == pytest.approx(1.0, abs=1e-3)
    assert sum(item["support"] for item in block["per_class"]) == len(items)


def test_metricas_complementarias():
    items = _predictions()
    classes = ["bosque", "agua", "suelo"]
    block = m.compute_block([i["y_true"] for i in items], [i["y_pred"] for i in items],
                            m.probabilities_matrix(items, classes), classes)
    metrics = block["metrics"]
    assert -1 <= metrics["kappa"] <= 1
    assert -1 <= metrics["mcc"] <= 1
    assert metrics["log_loss"] > 0
    assert 0 <= metrics["brier"] <= 2
    assert 0 <= metrics["roc_auc_ovr"] <= 1
    assert 0 <= metrics["pr_auc_macro"] <= 1


def test_curvas_roc_y_pr():
    items = _predictions()
    classes = ["bosque", "agua", "suelo"]
    proba = m.probabilities_matrix(items, classes)
    roc = m.roc_curves([i["y_true"] for i in items], proba, classes)
    pr = m.pr_curves([i["y_true"] for i in items], proba, classes)
    assert len(roc) == 3 and len(pr) == 3
    for curve in roc:
        assert curve["fpr"][0] == 0.0 and curve["fpr"][-1] == 1.0
        assert curve["tpr"][-1] == 1.0
        assert 0 <= curve["auc"] <= 1
        assert all(value is None or np.isfinite(value) for value in curve["thresholds"])
    for curve in pr:
        assert 0 <= curve["ap"] <= 1
        assert 0 <= curve["baseline"] <= 1


def test_resumen_de_folds():
    folds = [{"f1_macro": 0.5}, {"f1_macro": 0.7}, {"f1_macro": 0.6}]
    summary = m.summarize_folds(folds)
    assert summary["f1_macro"]["mean"] == pytest.approx(0.6, abs=1e-3)
    assert summary["f1_macro"]["min"] == 0.5
    assert summary["f1_macro"]["max"] == 0.7
    assert summary["f1_macro"]["n"] == 3
    assert summary["accuracy"]["mean"] is None


# ---------------------------------------------------------------------------
# Estadística
# ---------------------------------------------------------------------------
def test_ajuste_de_pvalores():
    values = [0.01, 0.02, 0.03, 0.04]
    bonferroni = st.adjust_pvalues(values, "bonferroni")
    assert bonferroni[0] == pytest.approx(0.04)
    holm = st.adjust_pvalues(values, "holm")
    assert holm[0] == pytest.approx(0.04)
    assert all(a >= b - 1e-9 for a, b in zip(holm, values))
    bh = st.adjust_pvalues(values, "bh")
    assert all(a >= b - 1e-9 for a, b in zip(bh, values))
    assert st.adjust_pvalues([0.5, 0.5], "holm") == [1.0, 1.0]


def test_p_minimo_de_wilcoxon():
    assert st.minimal_wilcoxon_p(5) == pytest.approx(0.0625)
    result = st.wilcoxon_paired([0.9, 0.8, 0.85, 0.95, 0.9], [0.5, 0.4, 0.45, 0.55, 0.5])
    assert result["applicable"] is True
    assert result["p_value"] == pytest.approx(0.0625, abs=1e-6)
    assert result["min_attainable_p"] == pytest.approx(0.0625)
    assert "p mínimo alcanzable" in result["interpretation"]


def test_wilcoxon_iguales():
    result = st.wilcoxon_paired([0.5] * 5, [0.5] * 5)
    assert result["p_value"] == 1.0
    assert result["decision"] == "no se rechaza H0"


def test_mcnemar_detecta_diferencia():
    a = np.array([True] * 20 + [False] * 5 + [True] * 5)
    b = np.array([True] * 20 + [True] * 5 + [False] * 5)
    result = st.mcnemar_test(a, b)
    assert result["a_only"] == 5 and result["b_only"] == 5
    assert result["p_value"] == 1.0
    strong = st.mcnemar_test(np.array([True] * 30), np.array([True] * 15 + [False] * 15))
    assert strong["p_value"] < 0.001
    # A acierta 30, B acierta 15: los 15 casos que solo acierta A son "a_only".
    assert strong["a_only"] == 15 and strong["b_only"] == 0


def test_friedman_y_nemenyi():
    result = st.friedman_test([[0.9, 0.8, 0.85, 0.9, 0.88], [0.5, 0.4, 0.45, 0.55, 0.5], [0.7, 0.6, 0.65, 0.72, 0.68]])
    assert result["applicable"] is True
    assert result["df"] == 2
    assert 0 <= result["kendall_w"] <= 1
    two = st.friedman_test([[0.9, 0.8], [0.5, 0.4]])
    assert two["applicable"] is False
    posthoc = st.nemenyi_posthoc({"a": 1.0, "b": 3.0, "c": 2.0}, 5)
    assert posthoc["applicable"] is True
    assert posthoc["critical_difference"] > 0
    assert len(posthoc["pairs"]) == 3


def test_shapiro():
    result = st.shapiro_test([0.01, 0.02, 0.015, 0.012, 0.018])
    assert result["test"] == "Shapiro-Wilk"
    assert result["p_value"] is not None
    assert "potencia" in result["interpretation"]
    assert st.shapiro_test([1.0, 2.0])["decision"] == "no aplicable"


def test_bootstrap_y_fold_ci():
    items = _predictions()
    classes = ["bosque", "agua", "suelo"]
    truth = np.array([classes.index(i["y_true"]) for i in items])
    predicted = np.array([classes.index(i["y_pred"]) for i in items])
    result = st.bootstrap_ci(lambda idx: float((predicted[idx] == truth[idx]).mean()), len(items), n_boot=200)
    assert result["lower"] <= result["mean"] <= result["upper"]
    assert result["replicates"] > 100
    fold = st.fold_ci([0.5, 0.6, 0.7, 0.55, 0.65])
    assert fold["lower"] <= fold["mean"] <= fold["upper"]


# ---------------------------------------------------------------------------
# Ranking y reportes
# ---------------------------------------------------------------------------
def test_normalizacion_para_el_ranking():
    from app.services.eval_engine import _normalize

    assert _normalize(10, [0, 5, 10], True) == 1.0
    assert _normalize(0, [0, 5, 10], True) == 0.0
    assert _normalize(0, [0, 5, 10], False) == 1.0
    assert _normalize(5, [5, 5], True) == 1.0
    assert _normalize(None, [1, 2], True) == 0.0


def _report_data() -> dict:
    return {
        "dashboard": {
            "run": {"id": 1, "code": "EVAL-TEST", "name": "Evaluación", "dataset_code": "DEMO",
                    "dataset_name": "Dataset", "dataset_version": "1.0", "status": "completado",
                    "created_at": "2026-01-01T00:00:00", "classes": ["bosque", "agua"], "config": {"alpha": 0.05}},
            "kpis": {"models": 2, "predictions": 20, "classes": 2, "best_model": {"experiment_id": 1, "label": "A", "f1_macro": 0.8},
                     "lowest_variability": {"label": "A", "std": 0.01}, "mean_inference_ms": 10, "explanations": 0},
            "table": [
                {"experiment_id": 1, "label": "Modelo A", "code": "EXP-A", "accuracy": 0.8, "precision_macro": 0.8,
                 "recall_macro": 0.8, "f1_macro_pooled": 0.8, "f1_macro_mean": 0.8, "f1_macro_std": 0.02,
                 "balanced_accuracy": 0.78, "roc_auc_ovr": 0.85, "pr_auc": 0.8, "kappa": 0.7, "mcc": 0.7,
                 "inference_ms": 10.0, "n_params": 1000, "checkpoint_size_mb": 1.0, "folds": 5},
                {"experiment_id": 2, "label": "Modelo B", "code": "EXP-B", "accuracy": 0.6, "precision_macro": 0.6,
                 "recall_macro": 0.6, "f1_macro_pooled": 0.6, "f1_macro_mean": 0.6, "f1_macro_std": 0.05,
                 "balanced_accuracy": 0.58, "roc_auc_ovr": 0.65, "pr_auc": 0.6, "kappa": 0.5, "mcc": 0.5,
                 "inference_ms": 5.0, "n_params": 500, "checkpoint_size_mb": 0.5, "folds": 5},
            ],
            "ranking": [
                {"rank": 1, "experiment_id": 1, "score": 0.9, "recommended": True, "justification": "Modelo A obtiene la mayor puntuación", "conditions": "Uso general", "statistical_evidence": "p = 0.01"},
                {"rank": 2, "experiment_id": 2, "score": 0.5, "recommended": False, "justification": "", "conditions": "", "statistical_evidence": ""},
            ],
            "interpretations": [{"id": "I1", "title": "Rendimiento", "text": "Texto con 0.8."}],
            "limitations": ["Limitación de prueba."],
        },
        "results": {
            "models": [
                {"experiment_id": 1, "label": "Modelo A", "confusion": [{"scope": "pooled", "labels": ["bosque", "agua"],
                    "matrix": [[8, 2], [1, 9]], "normalized": [[0.8, 0.2], [0.1, 0.9]], "totals": {"n": 20, "correct": 17, "errors": 3}}],
                 "roc": [{"scope": "pooled", "class_name": "bosque", "fpr": [0, 1], "tpr": [0, 1], "auc": 0.9}],
                 "pr": [{"scope": "pooled", "class_name": "bosque", "precision": [1, 0.8], "recall": [0.8, 1], "ap": 0.85, "baseline": 0.5}],
                 "classes": [{"class_name": "bosque", "precision": 0.8, "recall": 0.8, "f1": 0.8, "support": 10, "specificity": 0.9}],
                 "ci": [{"metric": "f1_macro", "scope": "pooled", "mean": 0.8, "lower": 0.7, "upper": 0.9, "method": "bootstrap", "n": 20}],
                 "metrics_folds": [{"fold": 1, "n": 4, "metrics": {"f1_macro": 0.8, "accuracy": 0.8, "balanced_accuracy": 0.8, "roc_auc_ovr": 0.9, "pr_auc_macro": 0.8, "kappa": 0.7, "mcc": 0.7}}],
                 "metrics_pooled": {"accuracy": 0.8, "f1_macro": 0.8}},
            ],
            "statistics": [{"test_name": "McNemar", "kind": "mcnemar", "metric": "accuracy", "statistic": 4.0, "p_value": 0.04,
                            "p_adjusted": None, "decision": "se rechaza H0", "interpretation": "Diferencia significativa.", "df": None, "effect_size": 0.1}],
            "comparisons": [{"mean_a": 0.8, "mean_b": 0.6, "delta": 0.2, "ci_low": 0.05, "ci_high": 0.35, "p_value": 0.04, "verdict": "diferencia significativa"}],
            "hypotheses": {"alpha": 0.05},
        },
    }


def test_reporte_csv(tmp_path):
    target = eval_reports.write_csv(_report_data(), tmp_path / "r.csv")
    content = target.read_text(encoding="utf-8-sig")
    assert "Modelo A" in content
    assert "McNemar" in content


def test_reporte_excel(tmp_path):
    from openpyxl import load_workbook

    target = eval_reports.write_xlsx(_report_data(), tmp_path / "r.xlsx")
    sheets = set(load_workbook(target).sheetnames)
    assert {"Portada", "Modelos", "Por clase", "Estadística", "Recomendación", "Interpretaciones"} <= sheets


def test_reporte_json(tmp_path):
    target = eval_reports.write_json(_report_data(), tmp_path / "r.json")
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert payload["dashboard"]["run"]["code"] == "EVAL-TEST"


def test_reporte_pdf(tmp_path):
    target = eval_reports.write_pdf(_report_data(), tmp_path / "r.pdf")
    assert target.read_bytes()[:4] == b"%PDF"
    assert target.stat().st_size > 3000
