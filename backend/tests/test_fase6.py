"""Pruebas de la Fase 6: calibración, incertidumbre, OOD, severidad, deriva y ficha PDF.

Trabajan con datos sintéticos: no requieren base de datos ni servidor.
El flujo HTTP se prueba en tests/smoke_fase6.py.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import torch
from torch import nn

from app.inference import calibration, drift, narrative, ood, report, robustness, severity, uncertainty


@pytest.fixture()
def tmp_dir():
    import shutil
    import uuid

    base = Path(__file__).resolve().parent / ".tmp_fase6" / uuid.uuid4().hex
    base.mkdir(parents=True, exist_ok=True)
    try:
        yield base
    finally:
        shutil.rmtree(base, ignore_errors=True)


# ---------------------------------------------------------------------------
# Calibración
# ---------------------------------------------------------------------------
def test_ece_cero_con_predicciones_perfectas():
    labels = np.array([0, 1, 2, 0, 1, 2] * 10)
    probabilities = np.eye(3)[labels] * 0.98 + 0.0067
    probabilities = probabilities / probabilities.sum(axis=1, keepdims=True)
    result = calibration.expected_calibration_error(probabilities, labels, bins=10)
    assert result["ece"] < 0.05
    assert result["n"] == len(labels)


def test_ece_detecta_sobreconfianza():
    labels = np.array([0, 1] * 50)
    probabilities = np.tile([0.9, 0.1], (50, 1))
    labels = np.array([0] * 50 + [1] * 0 if False else labels)
    result = calibration.expected_calibration_error(np.tile([0.95, 0.05], (100, 1)),
                                                    np.array([0] * 50 + [1] * 50), bins=10)
    assert result["ece"] > 0.4
    assert result["mce"] >= result["ece"]


def test_brier_y_log_loss():
    labels = np.array([0, 1, 1])
    probabilities = np.array([[0.8, 0.2], [0.3, 0.7], [0.1, 0.9]])
    brier = calibration.brier_score(probabilities, labels)
    loss = calibration.log_loss(probabilities, labels)
    assert 0 < brier < 1
    assert loss > 0
    perfect = np.eye(2)[labels]
    assert calibration.brier_score(perfect, labels) == pytest.approx(0.0, abs=1e-9)


def test_temperatura_acotada():
    rng = np.random.default_rng(3)
    logits = rng.normal(0, 4, size=(200, 3))
    labels = logits.argmax(axis=1)
    temperature = calibration.fit_temperature(logits, labels)
    assert 0.5 <= temperature <= 3.0


def test_protocolo_de_calibracion_separa_conjuntos():
    rng = np.random.default_rng(5)
    logits = rng.normal(0, 2, size=(120, 3))
    probabilities = np.exp(logits) / np.exp(logits).sum(axis=1, keepdims=True)
    labels = logits.argmax(axis=1)
    result = calibration.evaluate(probabilities, labels, logits)
    assert result["split"]["fit"] > 0 and result["split"]["eval"] > 0
    assert "no se usa para ajustar" in result["protocol"]


# ---------------------------------------------------------------------------
# Incertidumbre
# ---------------------------------------------------------------------------
def test_entropia_y_margen():
    uniform = np.array([0.25, 0.25, 0.25, 0.25])
    peaked = np.array([0.97, 0.01, 0.01, 0.01])
    assert uncertainty.entropy(uniform) == pytest.approx(np.log(4), abs=1e-6)
    assert uncertainty.normalized_entropy(uniform) == pytest.approx(1.0, abs=1e-6)
    assert uncertainty.normalized_entropy(peaked) < 0.2
    assert uncertainty.margin(peaked) == pytest.approx(0.96, abs=1e-6)


def test_resumen_marca_incertidumbre():
    classes = ["a", "b", "c"]
    high = uncertainty.summarize(np.array([0.4, 0.3, 0.3]), classes)
    low = uncertainty.summarize(np.array([0.9, 0.05, 0.05]), classes)
    assert high["high_uncertainty"] is True
    assert low["high_uncertainty"] is False
    assert low["top_class"] == "a"


def test_conformal():
    rng = np.random.default_rng(7)
    probabilities = rng.dirichlet(np.ones(3), size=80)
    labels = probabilities.argmax(axis=1)
    result = uncertainty.conformal_quantile(probabilities, labels, alpha=0.1)
    assert result["available"] is True
    assert 0 <= result["quantile"] <= 1
    selected = uncertainty.conformal_set(np.array([0.6, 0.3, 0.1]), ["a", "b", "c"], 0.5)
    assert "a" in selected
    assert "c" not in selected


def test_mc_dropout_sin_dropout():
    model = nn.Sequential(nn.Conv2d(3, 4, 3, padding=1), nn.ReLU(), nn.AdaptiveAvgPool2d(1), nn.Flatten(), nn.Linear(4, 3))
    result = uncertainty.mc_dropout(model, torch.zeros(1, 3, 16, 16), passes=3)
    assert result["available"] is False


def test_mc_dropout_con_dropout():
    model = nn.Sequential(
        nn.Conv2d(3, 4, 3, padding=1), nn.ReLU(), nn.Dropout(0.5),
        nn.AdaptiveAvgPool2d(1), nn.Flatten(), nn.Linear(4, 3),
    )
    result = uncertainty.mc_dropout(model, torch.ones(1, 3, 16, 16), passes=5)
    assert result["available"] is True
    assert result["samples"] == 5
    assert result["std_max"] >= 0


# ---------------------------------------------------------------------------
# OOD
# ---------------------------------------------------------------------------
def test_referencia_y_puntuacion():
    # Referencia concentrada, como las activaciones reales del modelo.
    rng = np.random.default_rng(11)
    reference = rng.normal(1.0, 0.05, size=(60, 8))
    fitted = ood.fit_reference(reference, percentile=95)
    inside = ood.score(reference[0], fitted)
    outside = ood.score(np.zeros(8), fitted)
    assert fitted["mean_distance"] == pytest.approx(1.0, abs=0.30)
    assert fitted["threshold"] >= fitted["mean_distance"]
    assert fitted["dimension"] == 8 and fitted["size"] == 60
    assert inside["is_ood"] is False
    assert outside["distance"] > inside["distance"]
    assert "umbral" in outside["note"]


def test_extraccion_de_activacion():
    model = nn.Sequential(nn.Conv2d(3, 6, 3, padding=1), nn.ReLU(), nn.AdaptiveAvgPool2d(1))
    embedding = ood.extract_embedding(model, torch.zeros(1, 3, 32, 32))
    assert embedding.shape == (6,)


# ---------------------------------------------------------------------------
# Severidad
# ---------------------------------------------------------------------------
def _case(**overrides) -> dict:
    base = {
        "predicted_class": "Deforestación",
        "probability": 0.9,
        "calibrated_probability": 0.88,
        "normalized_entropy": 0.2,
        "is_ood": False,
        "high_uncertainty": False,
        "area_ha": 50.0,
        "near_sensitive": True,
        "sensitive_distance_km": 1.0,
        "metadata_completeness": 1.0,
    }
    base.update(overrides)
    return base


def test_severidad_alta_con_deforestacion():
    result = severity.evaluate(_case(), severity.DEFAULT_CRITERIA)
    assert result["status"] == "determinada"
    assert result["score"] > 0.6
    assert result["level"] >= 3
    assert len(result["criteria"]) == 6
    assert result["justification"]


def test_severidad_baja_con_bosque():
    result = severity.evaluate(_case(predicted_class="Bosque", area_ha=0.5, near_sensitive=False,
                                     sensitive_distance_km=10), severity.DEFAULT_CRITERIA)
    assert result["status"] == "determinada"
    assert result["level"] <= 1


def test_confianza_en_clase_benigna_no_suma_riesgo():
    high = severity.evaluate(_case(predicted_class="Bosque"), severity.DEFAULT_CRITERIA)
    low = severity.evaluate(_case(predicted_class="Bosque", calibrated_probability=0.5,
                                  probability=0.5), severity.DEFAULT_CRITERIA)
    assert high["score"] <= low["score"] + 1e-6


def test_ood_limita_el_nivel():
    result = severity.evaluate(_case(is_ood=True), severity.DEFAULT_CRITERIA)
    assert result["level"] <= 2
    assert any("OOD" in alert or "distribución" in alert for alert in result["alerts"])


def test_datos_insuficientes_no_determinan_severidad():
    result = severity.evaluate(
        _case(area_ha=None, near_sensitive=None, sensitive_distance_km=None,
              metadata_completeness=None, normalized_entropy=None, calibrated_probability=None),
        severity.DEFAULT_CRITERIA,
    )
    assert result["status"] == "no_determinada"
    assert result["level"] is None
    assert "insuficiente" in result["label"].lower()


def test_sin_prediccion_no_hay_severidad():
    result = severity.evaluate({"predicted_class": ""}, severity.DEFAULT_CRITERIA)
    assert result["status"] == "no_determinada"


def test_falta_de_metadatos_impide_nivel_cero():
    result = severity.evaluate(_case(predicted_class="Bosque", metadata_completeness=0.0,
                                     near_sensitive=False, area_ha=None,
                                     sensitive_distance_km=None), severity.DEFAULT_CRITERIA)
    assert result["level"] >= 1
    assert result["missing"]


def test_recomendacion_por_nivel():
    for level in range(5):
        recommendation = severity.recommendation(level, "determinada", False, False)
        assert recommendation["action"] and recommendation["disclaimer"]
        assert "orientativa" in recommendation["disclaimer"]
    undetermined = severity.recommendation(None, "no_determinada", False, False)
    assert "información" in undetermined["action"].lower()


# ---------------------------------------------------------------------------
# Deriva y robustez
# ---------------------------------------------------------------------------
def test_deriva_sin_cambios():
    rng = np.random.default_rng(13)
    values = rng.normal(0.7, 0.1, size=80)
    result = drift.compare(values, values + 1e-6)
    assert result["psi"] < 0.05
    assert result["jensen_shannon"] < 0.05


def test_deriva_con_cambio():
    rng = np.random.default_rng(17)
    reference = rng.normal(0.7, 0.05, size=100)
    current = rng.normal(0.4, 0.05, size=100)
    result = drift.compare(reference, current)
    assert result["psi"] > 0.25
    assert result["ks"]["p_value"] < 0.05
    assert "Deriva" in result["reading"]


def test_perturbaciones_cambian_el_tensor():
    tensor = torch.ones(1, 3, 32, 32) * 0.5
    mean, std = (0.5, 0.5, 0.5), (0.5, 0.5, 0.5)
    bright = robustness.apply(tensor, "brillo", 0.2, mean, std, 32)
    assert not torch.allclose(bright, tensor)
    noise = robustness.apply(tensor, "ruido", 0.05, mean, std, 32)
    assert not torch.allclose(noise, tensor)


def test_robustez_con_modelo_simple():
    class Fixed(nn.Module):
        def forward(self, x):
            return torch.stack([x.mean(dim=(1, 2, 3)) * 4, torch.zeros(len(x))], dim=1)

    tensor = torch.ones(1, 3, 32, 32) * 0.5
    tests, summary = robustness.run(Fixed(), tensor, ["a", "b"], (0.5,) * 3, (0.5,) * 3, 32)
    assert len(tests) == 9
    assert summary["tests"] == 9
    assert 0 <= summary["unstable_rate"] <= 1
    assert summary["conclusion"]


# ---------------------------------------------------------------------------
# Narrativa y ficha
# ---------------------------------------------------------------------------
def test_narrativa_estructurada():
    case = {"latitude": -12.0, "longitude": -77.0, "area_ha": 4.0, "plot_id": 7,
            "capture_date": "2026-01-01"}
    prediction = {"predicted_class": "Deforestación", "probability": 0.82, "calibrated_probability": 0.78}
    uncertainty_values = {"normalized_entropy": 0.3, "margin": 0.5, "high_uncertainty": False}
    ood_values = {"is_ood": False}
    regions = [{"region": "centro", "share": 0.4}]
    severity_result = severity.evaluate(_case(), severity.DEFAULT_CRITERIA)
    recommendation = severity.recommendation(severity_result["level"], "determinada", False, False)
    texts = narrative.full(case, prediction, uncertainty_values, ood_values, regions, "se",
                           severity_result, recommendation)
    for key in ("what", "confidence_text", "regions_text", "evidence_text", "limitations_text",
                "severity_explanation", "recommendation_text", "model_vs_severity"):
        assert texts[key] and len(texts[key]) > 20
    assert len(texts["structured"]) == 6
    assert "no justifica" in texts["model_vs_severity"] or "distintas" in texts["model_vs_severity"]


def test_ficha_pdf(tmp_dir):
    payload = {
        "code": "INF-TEST",
        "created_at": "2026-01-01T00:00:00",
        "source": "dataset",
        "image": {"image_uid": "IMG-1", "original_path": "", "sha256": "a" * 64},
        "case": {"plot_id": 1, "latitude": -12.0, "longitude": -77.0, "area_ha": 5.0,
                 "georeferenced": True, "capture_date": None, "sensor": "Sentinel-2", "crs": "EPSG:32718"},
        "model": {"name": "EfficientNet-B0", "architecture": "efficientnet_b0", "version": 1},
        "prediction": {"predicted_class": "Deforestación", "probability": 0.82,
                       "calibrated_probability": 0.78, "confidence_label": "media",
                       "probabilities": [{"class_name": "Deforestación", "probability": 0.82, "calibrated": 0.78},
                                         {"class_name": "Bosque", "probability": 0.18, "calibrated": 0.22}]},
        "uncertainty": {"normalized_entropy": 0.3, "margin": 0.64, "conformal_set": ["Deforestación"]},
        "ood": {"is_ood": False, "distance": 10.0, "threshold": 20.0},
        "severity": {
            "score": 0.72, "level": 3, "label": "Alto", "status": "determinada",
            "criteria": [{"name": "Clase identificada", "value": "Deforestación", "score": 1.0,
                          "weight": 0.3, "contribution": 0.3, "available": True}],
            "alerts": [], "missing": [], "justification": "Justificación de prueba.",
            "rules_applied": [], "config_snapshot": {},
        },
        "explanation": {"what": "Texto", "confidence": "Texto", "regions_text": "Texto",
                        "evidence": "Texto", "limitations": "Texto", "recommendation": "Texto",
                        "severity_explanation": "Texto", "model_vs_severity": "Texto"},
        "maps": {"overlay": "", "attention_kind": "", "layer": "features.5"},
        "mask": {"overlay": "", "area_ratio": 0.2},
        "validation": {"state": "pendiente", "reviewed_at": None, "observations": "", "reviewer_id": None},
        "recommendation": {"action": "Verificar", "priority": "alta", "pending": ["x"],
                           "next_step": "Revisión", "disclaimer": "Orientativa."},
        "robustness": [],
    }
    target = report.build(payload, tmp_dir / "ficha.pdf", tmp_dir)
    assert target.read_bytes()[:4] == b"%PDF"
    assert target.stat().st_size > 2000
