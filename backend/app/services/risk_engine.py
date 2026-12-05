"""Motor de evaluación de riesgo ambiental y de trazabilidad.

El resultado es una **señal de apoyo a la decisión**, no una conclusión
jurídica: toda evaluación queda en estado `pendiente_revision` y requiere
revisión humana (principio establecido en el PRJ-12 y en el PROMPT MAESTRO).

Combinación transparente:
    score = 100 * (0.40 * presión_ambiental + 0.45 * inconsistencia_trazabilidad
                   + 0.15 * calidad_documental)
donde `inconsistencia_trazabilidad` proviene del modelo de IA activo
(probabilidad calibrada) y el resto de reglas auditables sobre los datos.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.constants import RISK_LEVEL_LABELS
from app.ml.features import FEATURES, build_feature_frame, rule_flags
from app.models import RiskAssessment

WEIGHTS = {"ambiental": 0.40, "trazabilidad": 0.45, "documental": 0.15}

LEVEL_THRESHOLDS = ((25.0, "bajo"), (50.0, "medio"), (75.0, "alto"), (101.0, "critico"))

LIMITATIONS = (
    "La señal se calcula con datos declarados y capas de referencia demostrativas; "
    "no prueba la existencia de una infracción ambiental ni la veracidad del origen. "
    "La proximidad a un área protegida o la pérdida de bosque en el distrito no implican "
    "responsabilidad del productor. Toda alerta requiere revisión humana y verificación "
    "documental antes de cualquier decisión."
)


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def _level(score: float) -> str:
    for limit, level in LEVEL_THRESHOLDS:
        if score < limit:
            return level
    return "critico"


def _factor(
    code: str,
    label: str,
    value: Any,
    weight: float,
    contribution: float,
    explanation: str,
    *,
    direction: str | None = None,
) -> dict[str, Any]:
    if direction is None:
        direction = "aumenta" if contribution > 0.05 else ("neutral" if contribution > 0 else "reduce")
    return {
        "code": code,
        "label": label,
        "value": round(value, 4) if isinstance(value, (int, float)) else value,
        "weight": round(weight, 3),
        "contribution": round(contribution, 3),
        "direction": direction,
        "explanation": explanation,
    }


def _model_probability(db: Session, features: dict[str, float]) -> tuple[float, float, str, str]:
    """Probabilidad de inconsistencia según el modelo activo (o heurística)."""
    try:
        from app.ml.service import active_model_service

        return active_model_service.predict(db, features)
    except Exception:  # noqa: BLE001 - degradación controlada
        heuristic = _clamp(
            0.55 * (1 - features.get("document_coverage", 0))
            + 0.25 * _clamp(features.get("sequence_violations", 0) / 2)
            + 0.20 * _clamp(features.get("declared_gps_km", 0) / 10)
        )
        return heuristic, 0.55, "heuristic-rules", "1.0.0"


def evaluate_plot(db: Session, plot_id: int, persist: bool = True) -> dict[str, Any]:
    frame = build_feature_frame(db, [plot_id])
    if frame.empty:
        raise ValueError(f"El lote {plot_id} no existe")
    row = frame.iloc[0]
    features = {name: float(row[name]) for name in FEATURES}
    flags = rule_flags(frame).iloc[0]

    probability, confidence, model_name, model_version = _model_probability(db, features)

    # --- Presión ambiental (capas de referencia) --------------------------
    forest_rate = features["forest_loss_rate"]
    forest_yoy = features["forest_loss_yoy"]
    dist_prot = features["dist_protected_km"]
    inside = features["inside_protected_buffer"] > 0

    s_forest = _clamp(forest_rate / 0.02)
    s_yoy = _clamp(forest_yoy / 0.30)
    s_prox = 1.0 if inside else _clamp(1 - dist_prot / 25.0)
    ambiental = _clamp(0.45 * s_forest + 0.25 * s_yoy + 0.30 * s_prox)

    # --- Calidad documental ------------------------------------------------
    s_docs = _clamp(
        0.6 * (1 - features["document_coverage"])
        + 0.2 * _clamp(features["n_invalid_documents"] / 2)
        + 0.2 * _clamp(features["n_expired_documents"] / 2)
    )
    s_docs = _clamp(s_docs + 0.15 * float(flags["eventos_sin_verificar"]))

    environment_risk = 100 * (
        WEIGHTS["ambiental"] * ambiental
        + WEIGHTS["trazabilidad"] * probability
        + WEIGHTS["documental"] * s_docs
    )

    # Ajuste por gravedad de reglas duras (no sustituye la revisión humana).
    hard_flags = {
        "falta_evento_obligatorio": "No se registran todos los eventos obligatorios de la cadena",
        "secuencia_invalida": "El orden cronológico de los eventos es inconsistente",
        "documentacion_incompleta": "Falta documentación obligatoria de origen o propiedad",
        "desvio_geografico": "La ubicación declarada difiere más de 5 km de la geolocalización del lote",
        "balance_cantidades": "Las cantidades cosechadas y comercializadas no son consistentes",
    }
    penalties = sum(1 for key in hard_flags if bool(flags[key]))
    score = _clamp(environment_risk / 100 + 0.04 * penalties, 0.0, 1.0) * 100

    factors = [
        _factor(
            "presion_ambiental",
            "Presión ambiental del territorio",
            round(ambiental, 3),
            WEIGHTS["ambiental"],
            WEIGHTS["ambiental"] * ambiental,
            "Combina pérdida de bosque distrital, su variación interanual y la proximidad "
            "a áreas naturales protegidas de la capa de referencia.",
        ),
        _factor(
            "inconsistencia_trazabilidad",
            "Probabilidad de inconsistencia de trazabilidad",
            round(probability, 3),
            WEIGHTS["trazabilidad"],
            WEIGHTS["trazabilidad"] * probability,
            f"Estimada por el modelo {model_name} v{model_version} a partir de "
            f"{len(FEATURES)} variables de trazabilidad, documentos y geolocalización.",
        ),
        _factor(
            "calidad_documental",
            "Brecha documental y de verificación",
            round(s_docs, 3),
            WEIGHTS["documental"],
            WEIGHTS["documental"] * s_docs,
            "Penaliza documentación faltante, observada, vencida o eventos sin verificar.",
        ),
    ]
    for key, label in hard_flags.items():
        if bool(flags[key]):
            factors.append(
                _factor(
                    key,
                    label,
                    True,
                    0.04,
                    0.04,
                    "Regla determinista de auditoría activada; requiere revisión humana.",
                )
            )

    evidence = {
        "forest_loss_ha": round(features["forest_loss_ha"], 2),
        "forest_loss_rate": round(forest_rate, 4),
        "forest_loss_yoy": round(forest_yoy, 4),
        "dist_protected_km": None if dist_prot >= 999 else round(dist_prot, 2),
        "inside_protected_buffer": inside,
        "declared_gps_km": round(features["declared_gps_km"], 3),
        "document_coverage": round(features["document_coverage"], 3),
        "events": int(features["n_events"]),
        "sources": [
            "Registros de trazabilidad SYMOS (datos demostrativos)",
            "GeoBosques / pérdida de cobertura forestal (capa de referencia)",
            "SERNANP / áreas naturales protegidas (capa de referencia)",
        ],
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }

    result = {
        "plot_id": plot_id,
        "plot_code": str(row["plot_code"]),
        "risk_level": _level(score),
        "risk_level_label": RISK_LEVEL_LABELS[_level(score)],
        "risk_score": round(score, 2),
        "confidence": round(_clamp(0.45 + 0.5 * confidence), 3),
        "factors": factors,
        "evidence": evidence,
        "model_name": model_name,
        "model_version": model_version,
        "probabilities": {
            "inconsistencia": round(probability, 4),
            "presion_ambiental": round(ambiental, 4),
            "brecha_documental": round(s_docs, 4),
        },
        "limitations": LIMITATIONS,
        "assessed_at": datetime.now(timezone.utc).isoformat(),
    }

    if persist:
        record = RiskAssessment(
            plot_id=plot_id,
            risk_level=result["risk_level"],
            risk_score=result["risk_score"],
            confidence=result["confidence"],
            factors={"items": factors, "probabilities": result["probabilities"]},
            evidence=evidence,
            model_name=model_name,
            model_version=model_version,
            status="pendiente_revision",
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        result["id"] = record.id
        result["status"] = record.status
    return result


def latest_assessments(db: Session, plot_ids: list[int] | None = None) -> dict[int, RiskAssessment]:
    stmt = select(RiskAssessment).order_by(RiskAssessment.assessed_at.desc())
    if plot_ids:
        stmt = stmt.where(RiskAssessment.plot_id.in_(plot_ids))
    latest: dict[int, RiskAssessment] = {}
    for record in db.execute(stmt).scalars():
        latest.setdefault(record.plot_id, record)
    return latest


def assessment_age_days(record: RiskAssessment) -> int:
    assessed = record.assessed_at
    if assessed.tzinfo is None:
        assessed = assessed.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - assessed).days


def needs_reassessment(record: RiskAssessment | None, max_age_days: int = 90) -> bool:
    return record is None or assessment_age_days(record) > max_age_days


__all__ = [
    "evaluate_plot",
    "latest_assessments",
    "needs_reassessment",
    "LIMITATIONS",
    "date",
]
