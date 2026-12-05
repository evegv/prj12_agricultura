"""Pruebas del motor de riesgo y del servicio de modelos (requieren base de datos)."""
from __future__ import annotations

from sqlalchemy import select

from app.core.db import SessionLocal
from app.ml.features import FEATURES, build_feature_frame, rule_flags
from app.ml.service import active_model_service
from app.models import Plot
from app.services.risk_engine import evaluate_plot, latest_assessments


def _any_plot_id() -> int:
    with SessionLocal() as db:
        plot_id = db.execute(select(Plot.id).order_by(Plot.id).limit(1)).scalar_one_or_none()
    assert plot_id is not None, "la base debe tener datos semilla"
    return plot_id


def test_feature_frame_has_all_features():
    with SessionLocal() as db:
        frame = build_feature_frame(db)
    assert not frame.empty
    for name in FEATURES:
        assert name in frame.columns, f"falta la variable {name}"
    assert frame[FEATURES].isna().sum().sum() == 0


def test_rule_flags_are_boolean():
    with SessionLocal() as db:
        frame = build_feature_frame(db)
    flags = rule_flags(frame)
    assert set(flags.columns) == {
        "plot_id",
        "falta_evento_obligatorio",
        "documentacion_incompleta",
        "documento_invalido",
        "secuencia_invalida",
        "desvio_geografico",
        "eventos_sin_verificar",
        "balance_cantidades",
    }
    for column in flags.columns[1:]:
        assert flags[column].dtype == bool


def test_evaluate_plot_returns_explained_result():
    plot_id = _any_plot_id()
    with SessionLocal() as db:
        result = evaluate_plot(db, plot_id, persist=False)
    assert result["risk_level"] in {"bajo", "medio", "alto", "critico"}
    assert 0 <= result["risk_score"] <= 100
    assert 0 < result["confidence"] <= 1
    assert len(result["factors"]) >= 3
    assert result["evidence"]["sources"]
    assert "revisión humana" in result["limitations"]
    for factor in result["factors"]:
        assert {"code", "label", "weight", "contribution", "direction", "explanation"} <= set(factor)


def test_evaluate_plot_is_reproducible():
    plot_id = _any_plot_id()
    with SessionLocal() as db:
        first = evaluate_plot(db, plot_id, persist=False)
        second = evaluate_plot(db, plot_id, persist=False)
    assert first["risk_score"] == second["risk_score"]
    assert first["risk_level"] == second["risk_level"]


def test_latest_assessments_returns_one_per_plot(db_ready=True):
    plot_id = _any_plot_id()
    with SessionLocal() as db:
        latest = latest_assessments(db, [plot_id])
    assert isinstance(latest, dict)
    for key, value in latest.items():
        assert value.plot_id == key


def test_active_model_predicts_and_explains():
    assert active_model_service.available, "debe existir un modelo entrenado"
    with SessionLocal() as db:
        frame = build_feature_frame(db, [_any_plot_id()])
        features = {name: float(frame.iloc[0][name]) for name in FEATURES}
        probability, confidence, name, version = active_model_service.predict(db, features)
        contributions = active_model_service.contributions(features)
    assert 0 <= probability <= 1
    assert 0 < confidence <= 1
    assert name and version
    assert contributions, "el modelo debe aportar explicaciones locales"
    total_weight = sum(abs(item["weight"]) for item in contributions)
    # Los pesos se normalizan sobre todas las variables: el subconjunto superior suma menos de 1\n    assert 0 < total_weight <= 1.05
