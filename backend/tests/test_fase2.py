"""Pruebas de la Fase 2 (entrenamiento de modelos).

Cubren configuración, métricas, estrategia de partición, checkpoints, explicabilidad,
interpretación automática y reportes sin necesidad de entrenar una red completa.
El flujo HTTP con un experimento real se prueba en tests/smoke_fase2.py.
"""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest
import torch

from app.services import ml_reports, ml_results
from training import checkpoint_manager, dataset_loader, metrics, model_selector
from training.config import ConfigError, default_config, normalize_config


# ---------------------------------------------------------------------------
# Configuración
# ---------------------------------------------------------------------------
def _payload(**overrides):
    base = {
        "name": "Experimento de prueba",
        "dataset_id": 2,
        "model": "mobilenet_v3_large",
        "mode": "auto",
        "seed": 42,
    }
    base.update(overrides)
    return base


def test_config_por_defecto():
    config = default_config(2, "resnet50")
    assert config["nested_cv"]["outer_folds"] == 5
    assert config["nested_cv"]["inner_folds"] == 3
    assert config["nested_cv"]["objective"] == "f1_macro"
    assert config["hyperparameters"]["epochs"]["low"] == 10
    assert config["hyperparameters"]["epochs"]["high"] == 50


def test_normaliza_y_conserva_rangos():
    config = normalize_config(_payload())
    assert config["hyperparameters"]["lr"]["low"] == pytest.approx(1e-5)
    assert config["hyperparameters"]["lr"]["high"] == pytest.approx(1e-2)
    assert config["hyperparameters"]["batch_size"]["choices"] == [16, 32, 64]
    assert config["transfer_learning"]["strategy"] == "partial"


def test_mode_manual_fuerza_un_trial():
    config = normalize_config(_payload(mode="manual", resources={"n_trials": 5}))
    assert config["resources"]["n_trials"] == 1


def test_rechaza_epochs_fuera_de_rango():
    with pytest.raises(ConfigError):
        normalize_config(
            _payload(hyperparameters={"epochs": {"space": "int", "low": 10, "high": 50, "value": 5}})
        )


def test_rechaza_rango_invertido():
    with pytest.raises(ConfigError):
        normalize_config(
            _payload(hyperparameters={"lr": {"space": "float", "low": 0.1, "high": 0.001}})
        )


def test_rechaza_estrategia_desconocida():
    with pytest.raises(ConfigError):
        normalize_config(_payload(transfer_learning={"strategy": "magia"}))


def test_rechaza_sin_dataset():
    with pytest.raises(ConfigError):
        normalize_config({"model": "resnet50"})


# ---------------------------------------------------------------------------
# Métricas
# ---------------------------------------------------------------------------
def test_metricas_multiclase():
    y_true = [0, 0, 1, 1, 2, 2, 0, 1, 2]
    y_pred = [0, 1, 1, 1, 2, 0, 0, 1, 2]
    proba = np.array(
        [
            [0.8, 0.1, 0.1], [0.4, 0.5, 0.1], [0.1, 0.8, 0.1],
            [0.1, 0.7, 0.2], [0.1, 0.2, 0.7], [0.5, 0.2, 0.3],
            [0.7, 0.2, 0.1], [0.2, 0.7, 0.1], [0.1, 0.2, 0.7],
        ]
    )
    result = metrics.compute_metrics(y_true, y_pred, proba, ["a", "b", "c"])
    values = result["metrics"]
    assert values["accuracy"] == pytest.approx(7 / 9, abs=0.01)
    assert 0 <= values["f1_macro"] <= 1
    assert 0 <= values["specificity"] <= 1
    assert values["roc_auc_ovr"] is not None and values["roc_auc_ovr"] > 0.5
    assert values["pr_auc"] is not None
    assert len(result["confusion"]) == 3
    assert result["per_class"]["support"] == [3, 3, 3]


def test_metricas_sin_probabilidades():
    result = metrics.compute_metrics([0, 1, 0, 1], [0, 0, 0, 1], None, ["a", "b"])
    assert result["metrics"]["roc_auc_ovr"] is None
    assert result["metrics"]["pr_auc"] is None


def test_agregacion_media_y_desviacion():
    folds = [{"f1_macro": 0.5}, {"f1_macro": 0.7}, {"f1_macro": 0.6}]
    aggregate = metrics.aggregate(folds)
    assert aggregate["f1_macro"]["mean"] == pytest.approx(0.6, abs=1e-3)
    assert aggregate["f1_macro"]["min"] == 0.5
    assert aggregate["f1_macro"]["max"] == 0.7
    assert aggregate["accuracy"]["mean"] is None


# ---------------------------------------------------------------------------
# Particiones y fuga de información
# ---------------------------------------------------------------------------
def _labels(values):
    return torch.tensor(values, dtype=torch.long)


def test_particion_estratificada_sin_grupos():
    strategy, reason = dataset_loader.choose_splitter(_labels([0, 1] * 10), None, 5, 42, "auto")
    assert strategy == "stratified"
    assert "no declara grupos" in reason


def test_particion_por_grupos_cuando_es_viable():
    labels = _labels([0, 1] * 12)
    groups = [f"g{index % 6}" for index in range(24)]
    strategy, _reason = dataset_loader.choose_splitter(labels, groups, 5, 42, "auto")
    assert strategy == "stratified_group"
    splits = dataset_loader.make_splits(labels, groups, 5, 42, "stratified_group")
    for train, val in splits:
        train_groups = {groups[index] for index in train}
        val_groups = {groups[index] for index in val}
        assert not (train_groups & val_groups), "un grupo aparece en entrenamiento y validación"


def test_particion_por_grupos_inviable_cae_a_estratificada():
    labels = _labels([0] * 10 + [1] * 10)
    groups = ["g0"] * 10 + ["g1"] * 10
    strategy, reason = dataset_loader.choose_splitter(labels, groups, 5, 42, "auto")
    assert strategy == "stratified"
    assert "anidadas" in reason


def test_particion_por_grupos_inviable_y_exigida():
    labels = _labels([0] * 10 + [1] * 10)
    groups = ["g0"] * 10 + ["g1"] * 10
    with pytest.raises(dataset_loader.DatasetError):
        dataset_loader.choose_splitter(labels, groups, 5, 42, "stratified_group")


def test_rechaza_clase_con_pocas_muestras():
    labels = _labels([0] * 10 + [1] * 2)
    with pytest.raises(dataset_loader.DatasetError):
        dataset_loader.make_splits(labels, None, 5, 42, "stratified")


# ---------------------------------------------------------------------------
# Checkpoints
# ---------------------------------------------------------------------------
def test_checkpoint_guarda_y_carga(tmp_path):
    model = torch.nn.Sequential(torch.nn.Flatten(), torch.nn.Linear(4, 3))
    path = tmp_path / "fold_1.pt"
    saved = checkpoint_manager.save_checkpoint(
        model, path, {"epoch": 3, "val_loss": 0.5, "val_f1_macro": 0.7, "classes": ["a", "b", "c"]}
    )
    assert saved["size_bytes"] > 0
    assert len(saved["sha256"]) == 64
    restored = torch.nn.Sequential(torch.nn.Flatten(), torch.nn.Linear(4, 3))
    meta = checkpoint_manager.load_checkpoint(path, restored, torch.device("cpu"))
    assert meta["epoch"] == 3
    for original, copy in zip(model.parameters(), restored.parameters()):
        assert torch.allclose(original, copy)


# ---------------------------------------------------------------------------
# Modelos
# ---------------------------------------------------------------------------
def test_construccion_de_modelo_con_cabeza_propia():
    model, head, report = model_selector.build_model(
        "mobilenet_v3_large", n_classes=4, dropout=0.3, use_pretrained=False, strategy="full"
    )
    assert report["total_parameters"] > 1_000_000
    assert report["pretrained_used"] is False
    assert any(parameter.requires_grad for parameter in head.parameters())
    output = model(torch.zeros(2, 3, 64, 64))
    assert output.shape == (2, 4)


def test_catalogo_incluye_las_cinco_arquitecturas():
    from app.core.ml_catalog import MODEL_CATALOG, MODEL_CODES

    codes = set(MODEL_CODES)
    assert {"resnet50", "efficientnet_b0", "mobilenet_v3_large", "densenet121", "convnext_tiny"} <= codes
    assert any(item["is_optional"] for item in MODEL_CATALOG)


# ---------------------------------------------------------------------------
# Explicabilidad
# ---------------------------------------------------------------------------
def test_regiones_e_interpretacion():
    from training import explainability

    heatmap = np.zeros((9, 9))
    heatmap[6:9, 0:3] = 1.0  # esquina inferior izquierda
    regions = explainability.regions(heatmap)
    assert regions[0]["region"] == "inferior izquierda"
    assert regions[0]["share"] > 0.8
    text = explainability.interpret("Bosque", "Bosque", 0.91, regions, "grad_cam")
    assert "Grad-CAM" in text
    assert "91.0 %" in text
    assert "no una prueba causal" in text


def test_interpretacion_de_error():
    from training import explainability

    regions = [{"region": "centro", "share": 0.5}]
    text = explainability.interpret("Agua", "Bosque", 0.4, regions, "integrated_gradients")
    assert "error de clasificación" in text
    assert "Integrated Gradients" in text


# ---------------------------------------------------------------------------
# Interpretación automática y reportes
# ---------------------------------------------------------------------------
def _folds():
    return [
        {
            "fold": index + 1,
            "n_samples": 24,
            "metrics": {
                "accuracy": 0.8 - index * 0.02,
                "precision_macro": 0.78,
                "recall_macro": 0.76,
                "f1_macro": 0.77 - index * 0.01,
                "f1_weighted": 0.79,
                "balanced_accuracy": 0.75,
                "roc_auc_ovr": 0.9,
                "pr_auc": 0.85,
                "sensitivity": 0.76,
                "specificity": 0.94,
            },
            "confusion": [[5, 1], [1, 4]],
            "per_class": {"labels": ["bosque", "agua"], "precision": [0.8, 0.7], "recall": [0.75, 0.8], "f1": [0.77, 0.74], "support": [6, 5]},
        }
        for index in range(5)
    ]


def test_interpretaciones_con_datos_reales():
    folds = _folds()
    aggregate = metrics.aggregate([fold["metrics"] for fold in folds])
    predictions = [
        SimpleNamespace(correct=(index % 3 != 0), y_true="bosque", y_pred="agua" if index % 3 == 0 else "bosque", confidence=0.5 + index * 0.03, image_uid=f"IMG-{index}")
        for index in range(20)
    ]
    trials = [SimpleNamespace(state="complete", value=0.7 + index * 0.02, outer_fold=1) for index in range(3)]
    items = ml_results.interpretations(SimpleNamespace(), folds, aggregate, ["bosque", "agua"], predictions, trials)
    assert len(items) >= 4
    assert any("F1 macro externo" in item["text"] for item in items)
    assert any("Confusión" in item["title"] for item in items)


def _results_dict():
    folds = _folds()
    aggregate = metrics.aggregate([fold["metrics"] for fold in folds])
    return {
        "experiment": {
            "id": 1, "code": "EXP-TEST", "name": "Experimento", "model": "mobilenet_v3_large",
            "dataset_id": 2, "status": "completado", "duration_s": 12.5, "seed": 42,
            "config": {"mode": "auto", "nested_cv": {"outer_folds": 5, "inner_folds": 3, "objective": "f1_macro"}},
            "environment": {"torch": "2.15.0", "device": "cpu"},
        },
        "classes": ["bosque", "agua"],
        "folds": folds,
        "aggregate": aggregate,
        "trials": [
            {"fold": 1, "trial": 1, "state": "complete", "value": 0.7, "duration_s": 3.2, "params": {"lr": 0.001}}
        ],
        "interpretations": [
            {"id": "I1", "title": "Rendimiento", "text": "Texto de prueba con números 0.77."}
        ],
    }


def test_reporte_csv(tmp_path):
    target = ml_reports.write_csv(_results_dict(), tmp_path / "r.csv")
    content = target.read_text(encoding="utf-8-sig")
    assert "Outer 1" in content
    assert "Media" in content


def test_reporte_excel(tmp_path):
    from openpyxl import load_workbook

    target = ml_reports.write_xlsx(_results_dict(), tmp_path / "r.xlsx")
    workbook = load_workbook(target)
    assert {"Portada", "Folds externos", "Trials Optuna", "Interpretaciones", "Entorno"} <= set(workbook.sheetnames)


def test_reporte_pdf(tmp_path):
    target = ml_reports.write_pdf(_results_dict(), tmp_path / "r.pdf")
    assert target.read_bytes()[:4] == b"%PDF"
    assert target.stat().st_size > 3000
