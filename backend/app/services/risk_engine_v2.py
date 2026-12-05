"""Segunda mejora del motor de riesgo (v2): calibración por fiabilidad, abstención y procedencia.

Este módulo NO sustituye a :mod:`app.services.risk_engine` (v1). Conserva su
puntuación transparente y añade tres capacidades auditables:

1. **Calibración por contracción**: la puntuación v1 se acerca a una prior de
   50 en proporción inversa a la fiabilidad disponible (confianza informada por
   v1, `0,45 + 0,5·confianza_modelo`, y completitud de la evidencia). Es una regla declarada, no un calibrador
   entrenado: no se presenta como probabilidad ni como estimación validada.
2. **Abstención**: el motor devuelve ``no_determinada`` cuando la evidencia es
   insuficiente, la incertidumbre excede el umbral o llega una distancia OOD
   superior al umbral declarado por el usuario.
3. **Procedencia y prioridad de revisión**: cada factor se vincula a la tabla
   y campo de origen, y se calcula un orden de prioridad para revisión humana.

Todas las cifras se calculan sobre registros persistidos. No se generan datos
sintéticos y, por omisión, las evaluaciones no se escriben en la base.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.constants import RISK_LEVEL_LABELS
from app.models import Plot
from app.services.risk_engine import LEVEL_THRESHOLDS, evaluate_plot

ENGINE_VERSION = "2.0.0"
PRIOR_SCORE = 50.0
MAX_UNCERTAINTY = 0.45
MIN_COMPLETENESS = 0.50

LIMITATIONS_V2 = (
    "La calibración es una contracción heurística por fiabilidad, no un calibrador "
    "ajustado con desenlaces verificados. La abstención indica insuficiencia de "
    "evidencia o entrada fuera de distribución; no afirma ausencia de riesgo. "
    "Las capas forestales y de áreas protegidas son referencia demostrativa. "
    "Toda evaluación, incluida la v2, requiere revisión humana."
)

# Origen declarado de cada señal; se muestra en la interfaz y en el informe.
SOURCE_MAP: dict[str, dict[str, str]] = {
    "presion_ambiental": {
        "source": "forest_loss + protected_areas",
        "fields": "forest_loss_rate, forest_loss_yoy, dist_protected_km",
        "kind": "referencia demostrativa",
    },
    "inconsistencia_trazabilidad": {
        "source": "risk_assessments + ml_models",
        "fields": "factors.probabilities.inconsistencia, model_name, model_version",
        "kind": "modelo activo persistido",
    },
    "calidad_documental": {
        "source": "documents + chain_events",
        "fields": "document_coverage, n_invalid_documents, n_expired_documents, eventos_sin_verificar",
        "kind": "registro operativo",
    },
    "falta_evento_obligatorio": {"source": "chain_events", "fields": "event_type", "kind": "regla dura"},
    "secuencia_invalida": {"source": "chain_events", "fields": "event_date", "kind": "regla dura"},
    "documentacion_incompleta": {"source": "documents", "fields": "document_type, status", "kind": "regla dura"},
    "desvio_geografico": {"source": "plots + chain_events", "fields": "declared_gps_km", "kind": "regla dura"},
    "balance_cantidades": {"source": "chain_events", "fields": "quantity_balance", "kind": "regla dura"},
}

_EVIDENCE_FIELDS = (
    "forest_loss_rate",
    "forest_loss_yoy",
    "dist_protected_km",
    "declared_gps_km",
    "document_coverage",
    "events",
    "sources",
    "inside_protected_buffer",
)


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


def _level(score: float) -> str:
    for limit, level in LEVEL_THRESHOLDS:
        if score < limit:
            return level
    return "critico"


def evidence_completeness(evidence: dict[str, Any]) -> float:
    """Fracción de campos de evidencia disponibles en el registro real."""
    if not evidence:
        return 0.0
    available = 0
    for field in _EVIDENCE_FIELDS:
        value = evidence.get(field)
        if value is None or value == "" or value == 0 and field == "events":
            continue
        available += 1
    return round(_clamp(available / len(_EVIDENCE_FIELDS)), 4)


def reliability(confidence: float, completeness: float) -> float:
    """Fiabilidad declarada de la señal; acotada a [0, 1].

    ``confidence`` es la confianza ya informada por v1, no la probabilidad
    cruda del modelo activo.
    """
    return round(_clamp(0.25 + 0.35 * _clamp(confidence) + 0.40 * _clamp(completeness)), 4)


def calibrate(
    score: float,
    confidence: float,
    completeness: float,
    *,
    ood_distance: float | None = None,
    ood_threshold: float | None = None,
) -> dict[str, Any]:
    """Aplica contracción hacia la prior y decide abstención.

    La contracción nunca aumenta la distancia respecto de 50: si la fiabilidad
    es baja, la señal se acerca al valor neutro y la incertidumbre crece.
    """
    raw = _clamp(float(score), 0.0, 100.0)
    rel = reliability(confidence, completeness)
    uncertainty = round(1.0 - rel, 4)
    calibrated = PRIOR_SCORE + rel * (raw - PRIOR_SCORE)

    ood = False
    if ood_distance is not None and ood_threshold is not None:
        ood = float(ood_distance) > float(ood_threshold)
        if ood:
            uncertainty = max(uncertainty, 0.90)

    abstain = bool(
        ood or uncertainty > MAX_UNCERTAINTY or completeness < MIN_COMPLETENESS
    )
    level = "no_determinada" if abstain else _level(calibrated)

    reasons: list[str] = []
    if completeness < MIN_COMPLETENESS:
        reasons.append(f"evidencia incompleta ({completeness:.2f} < {MIN_COMPLETENESS:.2f})")
    if uncertainty > MAX_UNCERTAINTY and not ood:
        reasons.append(f"incertidumbre alta ({uncertainty:.2f} > {MAX_UNCERTAINTY:.2f})")
    if ood:
        reasons.append(
            f"entrada fuera de distribución ({ood_distance:.4f} > {ood_threshold:.4f})"
        )
    if not reasons:
        reasons.append("evidencia suficiente y señal dentro de distribución")

    return {
        "raw_score": round(raw, 2),
        "calibrated_score": round(calibrated, 2),
        "shift": round(calibrated - raw, 2),
        "reliability": rel,
        "uncertainty": uncertainty,
        "completeness": completeness,
        "ood": ood,
        "ood_distance": ood_distance,
        "ood_threshold": ood_threshold,
        "abstain": abstain,
        "level": level,
        "level_label": "No determinada" if abstain else RISK_LEVEL_LABELS[level],
        "reasons": reasons,
    }


def provenance(factors: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Vincula cada factor con su origen persistido."""
    rows: list[dict[str, str]] = []
    for factor in factors:
        meta = SOURCE_MAP.get(factor.get("code", ""), {})
        rows.append(
            {
                "factor": str(factor.get("code", "")),
                "source": meta.get("source", "no declarado"),
                "fields": meta.get("fields", "—"),
                "kind": meta.get("kind", "no declarado"),
                "value": str(factor.get("value", "")),
                "weight": str(factor.get("weight", "")),
            }
        )
    return rows


def review_priority(
    calibrated_score: float, uncertainty: float, n_hard_flags: int
) -> float:
    """Prioridad de revisión humana, en escala 0–100."""
    value = 0.55 * calibrated_score + 30.0 * uncertainty + 5.0 * min(n_hard_flags, 4)
    return round(_clamp(value, 0.0, 100.0), 2)


def assess_plot_v2(
    db: Session,
    plot_id: int,
    *,
    ood_distance: float | None = None,
    ood_threshold: float | None = None,
    persist: bool = False,
) -> dict[str, Any]:
    """Evalúa un lote con la mejora v2 sin recalcular las reglas de v1."""
    v1 = evaluate_plot(db, plot_id, persist=False)
    completeness = evidence_completeness(v1["evidence"])
    cal = calibrate(
        v1["risk_score"],
        v1["confidence"],
        completeness,
        ood_distance=ood_distance,
        ood_threshold=ood_threshold,
    )
    hard_flags = [
        f for f in v1["factors"] if f.get("code") in SOURCE_MAP and f["code"] not in
        {"presion_ambiental", "inconsistencia_trazabilidad", "calidad_documental"}
    ]
    priority = review_priority(cal["calibrated_score"], cal["uncertainty"], len(hard_flags))
    prov = provenance(v1["factors"])

    result: dict[str, Any] = {
        "engine_version": ENGINE_VERSION,
        "plot_id": plot_id,
        "plot_code": v1["plot_code"],
        "v1": {
            "risk_score": v1["risk_score"],
            "risk_level": v1["risk_level"],
            "confidence": v1["confidence"],
        },
        "v2": {**cal, "review_priority": priority, "n_hard_flags": len(hard_flags)},
        "factors": v1["factors"],
        "provenance": prov,
        "evidence": v1["evidence"],
        "limitations": LIMITATIONS_V2,
    }

    if persist:
        from app.models import RiskAssessment

        record = RiskAssessment(
            plot_id=plot_id,
            risk_level=cal["level"],
            risk_score=cal["calibrated_score"],
            confidence=cal["reliability"],
            factors={
                "items": v1["factors"],
                "probabilities": v1["probabilities"],
                "calibration": {k: cal[k] for k in (
                    "raw_score", "calibrated_score", "shift", "reliability",
                    "uncertainty", "completeness", "abstain", "reasons",
                )},
                "provenance": prov,
            },
            evidence=v1["evidence"],
            model_name="risk-engine-v2",
            model_version=ENGINE_VERSION,
            status="pendiente_revision",
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        result["persisted_id"] = record.id
    return result


def compare_plots(db: Session, *, limit: int | None = None) -> dict[str, Any]:
    """Compara v1 contra v2 sobre lotes reales persistidos."""
    stmt = select(Plot.id).order_by(Plot.id)
    if limit is not None:
        stmt = stmt.limit(limit)
    ids = list(db.execute(stmt).scalars())
    rows = [assess_plot_v2(db, plot_id) for plot_id in ids]

    dist_v1: dict[str, int] = {}
    dist_v2: dict[str, int] = {}
    shifts: list[float] = []
    reliabilities: list[float] = []
    priorities: list[float] = []
    for row in rows:
        dist_v1[row["v1"]["risk_level"]] = dist_v1.get(row["v1"]["risk_level"], 0) + 1
        dist_v2[row["v2"]["level"]] = dist_v2.get(row["v2"]["level"], 0) + 1
        shifts.append(abs(row["v2"]["shift"]))
        reliabilities.append(row["v2"]["reliability"])
        priorities.append(row["v2"]["review_priority"])

    top = sorted(rows, key=lambda r: r["v2"]["review_priority"], reverse=True)[:10]
    return {
        "engine_version": ENGINE_VERSION,
        "plots": len(rows),
        "distribution_v1": dist_v1,
        "distribution_v2": dist_v2,
        "mean_raw_score": round(sum(r["v2"]["raw_score"] for r in rows) / len(rows), 2) if rows else 0,
        "mean_calibrated_score": round(sum(r["v2"]["calibrated_score"] for r in rows) / len(rows), 2) if rows else 0,
        "mean_abs_shift": round(sum(shifts) / len(shifts), 2) if shifts else 0,
        "mean_reliability": round(sum(reliabilities) / len(reliabilities), 4) if reliabilities else 0,
        "abstentions": sum(1 for r in rows if r["v2"]["abstain"]),
        "top_review": [
            {
                "plot_id": r["plot_id"],
                "plot_code": r["plot_code"],
                "priority": r["v2"]["review_priority"],
                "level_v1": r["v1"]["risk_level"],
                "level_v2": r["v2"]["level"],
            }
            for r in top
        ],
        "limitations": LIMITATIONS_V2,
    }


__all__ = [
    "ENGINE_VERSION",
    "LIMITATIONS_V2",
    "SOURCE_MAP",
    "assess_plot_v2",
    "calibrate",
    "compare_plots",
    "evidence_completeness",
    "provenance",
    "reliability",
    "review_priority",
]
