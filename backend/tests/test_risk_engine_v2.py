"""Pruebas de la segunda mejora del motor de riesgo (v2).

Las pruebas puras no requieren base de datos; las de integración usan los
registros ya persistidos y no crean datos semilla.
"""
from __future__ import annotations

from sqlalchemy import func, select

from app.core.db import SessionLocal
from app.models import Plot
from app.services.risk_engine import evaluate_plot
from app.services.risk_engine_v2 import (
    ENGINE_VERSION,
    assess_plot_v2,
    calibrate,
    compare_plots,
    evidence_completeness,
    provenance,
    reliability,
    review_priority,
)


def test_reliability_is_bounded_and_monotonic():
    low = reliability(0.0, 0.0)
    high = reliability(1.0, 1.0)
    assert low == 0.25
    assert high == 1.0
    assert reliability(0.6, 0.6) > low
    assert reliability(0.6, 0.6) < high


def test_calibrate_shrinks_towards_prior():
    result = calibrate(90.0, 0.2, 0.9)
    assert 50.0 < result["calibrated_score"] < 90.0
    assert result["shift"] < 0
    assert result["abstain"] is False


def test_calibrate_preserves_score_with_full_reliability():
    result = calibrate(73.4, 1.0, 1.0)
    assert result["calibrated_score"] == 73.4
    assert result["reliability"] == 1.0
    assert result["uncertainty"] == 0.0
    assert not result["abstain"]


def test_calibrate_abstains_on_low_completeness():
    result = calibrate(80.0, 0.9, 0.2)
    assert result["abstain"] is True
    assert result["level"] == "no_determinada"
    assert any("evidencia incompleta" in reason for reason in result["reasons"])


def test_calibrate_abstains_on_out_of_distribution():
    result = calibrate(80.0, 0.9, 0.9, ood_distance=1.4, ood_threshold=1.1)
    assert result["ood"] is True
    assert result["abstain"] is True
    assert result["uncertainty"] >= 0.90


def test_evidence_completeness_counts_real_fields():
    evidence = {
        "forest_loss_rate": 0.01,
        "forest_loss_yoy": 0.1,
        "dist_protected_km": 12.0,
        "declared_gps_km": 1.2,
        "document_coverage": 1.0,
        "events": 8,
        "sources": ["a"],
        "inside_protected_buffer": False,
    }
    assert evidence_completeness(evidence) == 1.0
    assert evidence_completeness({}) == 0.0


def test_provenance_maps_known_and_unknown_factors():
    rows = provenance(
        [
            {"code": "presion_ambiental", "value": 0.4, "weight": 0.4},
            {"code": "factor_no_declarado", "value": 1, "weight": 0.1},
        ]
    )
    assert rows[0]["source"].startswith("forest_loss")
    assert rows[1]["source"] == "no declarado"
    assert all({"factor", "source", "fields", "kind", "value", "weight"} <= set(r) for r in rows)


def test_review_priority_is_bounded():
    assert review_priority(100.0, 1.0, 10) == 100.0
    assert review_priority(0.0, 0.0, 0) == 0.0
    assert 0 <= review_priority(46.0, 0.2, 2) <= 100


def test_assess_plot_v2_preserves_v1_and_adds_provenance():
    with SessionLocal() as db:
        plot_id = db.execute(select(Plot.id).order_by(Plot.id).limit(1)).scalar_one()
        result = assess_plot_v2(db, plot_id, persist=False)
        v1 = evaluate_plot(db, plot_id, persist=False)
    assert result["engine_version"] == ENGINE_VERSION
    assert result["v1"]["risk_score"] == v1["risk_score"]
    assert result["v1"]["risk_level"] == v1["risk_level"]
    assert 0 <= result["v2"]["calibrated_score"] <= 100
    assert result["v2"]["level"] in {
        "bajo", "medio", "alto", "critico", "no_determinada"
    }
    assert result["provenance"]
    assert result["limitations"]


def test_compare_plots_counts_every_real_plot():
    with SessionLocal() as db:
        total = db.execute(select(func.count()).select_from(Plot)).scalar_one()
        summary = compare_plots(db)
    assert summary["plots"] == total
    assert sum(summary["distribution_v1"].values()) == total
    assert sum(summary["distribution_v2"].values()) == total
    assert 0 <= summary["mean_calibrated_score"] <= 100
    assert summary["abstentions"] >= 0
