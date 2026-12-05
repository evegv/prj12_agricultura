"""Mantenimiento periódico: actualización de datos derivados y ciclo de alertas.

Responde al requisito de despliegue «incorporar mecanismos de actualización de
datos»: recalcula el estado de trazabilidad, reevalúa lotes cuya última
evaluación de riesgo está vencida, regenera alertas y cierra las que dejaron de
tener sustento.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Alert, Plot, RiskAssessment
from app.services.alerts import generate_alerts
from app.services.risk_engine import latest_assessments
from app.services.traceability import compute_traceability

LEVEL_ORDER = {"bajo": 0, "medio": 1, "alto": 2, "critico": 3}


def recalculate_traceability(db: Session) -> int:
    updated = 0
    for plot in db.execute(select(Plot)).scalars():
        status, _ = compute_traceability(plot)
        if plot.traceability_status != status:
            plot.traceability_status = status
            updated += 1
    db.commit()
    return updated


def stale_plot_ids(db: Session, days: int, limit: int) -> list[int]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    last: dict[int, datetime] = {}
    for plot_id, assessed_at in db.execute(
        select(RiskAssessment.plot_id, RiskAssessment.assessed_at)
    ).all():
        moment = assessed_at
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        if plot_id not in last or moment > last[plot_id]:
            last[plot_id] = moment
    stale: list[int] = []
    for plot_id in db.execute(select(Plot.id).where(Plot.status == "activo").order_by(Plot.id)).scalars():
        moment = last.get(plot_id)
        if moment is None or moment < cutoff:
            stale.append(plot_id)
        if len(stale) >= limit:
            break
    return stale


def close_unsupported_alerts(db: Session) -> int:
    """Cierra alertas de riesgo que ya no se sostienen tras una reevaluación."""
    latest = latest_assessments(db)
    closed = 0
    open_alerts = (
        db.execute(
            select(Alert).where(
                Alert.alert_type == "riesgo_ambiental",
                Alert.status.in_(["abierta", "en_revision"]),
            )
        )
        .scalars()
        .all()
    )
    now = datetime.now(timezone.utc)
    for alert in open_alerts:
        risk = latest.get(alert.plot_id) if alert.plot_id else None
        if risk is None:
            continue
        if LEVEL_ORDER.get(risk.risk_level, 0) <= 1:
            alert.status = "resuelta"
            alert.resolved_at = now
            alert.description = (
                f"{alert.description}\n\nCerrada automáticamente por mantenimiento: la evaluación "
                f"más reciente ({risk.risk_level}, puntaje {risk.risk_score:.1f}) ya no sostiene la alerta."
            )
            closed += 1
    db.commit()
    return closed


def run_maintenance(db: Session, *, stale_days: int = 90, limit: int = 200) -> dict:
    started = datetime.now(timezone.utc)
    traceability_updated = recalculate_traceability(db)

    plot_ids = stale_plot_ids(db, stale_days, limit)
    evaluated = 0
    errors = 0
    if plot_ids:
        from app.services.risk_engine import evaluate_plot

        for plot_id in plot_ids:
            try:
                evaluate_plot(db, plot_id, persist=True)
                evaluated += 1
            except Exception:  # noqa: BLE001 - un lote con datos incompletos no detiene el proceso
                errors += 1

    created = generate_alerts(db, None)
    closed = close_unsupported_alerts(db)
    finished = datetime.now(timezone.utc)

    return {
        "traceability_updated": traceability_updated,
        "plots_evaluated": evaluated,
        "alerts_created": len(created),
        "alerts_closed": closed,
        "started_at": started,
        "finished_at": finished,
        "details": {
            "stale_days": stale_days,
            "limit": limit,
            "errors": errors,
            "duration_seconds": round((finished - started).total_seconds(), 2),
        },
    }


def maintenance_status(db: Session) -> dict:
    now = datetime.now(timezone.utc)
    latest = latest_assessments(db)
    ages = []
    for risk in latest.values():
        assessed = risk.assessed_at
        if assessed.tzinfo is None:
            assessed = assessed.replace(tzinfo=timezone.utc)
        ages.append((now - assessed).days)
    total_plots = db.execute(select(Plot.id)).scalars().all()
    open_alerts = db.execute(
        select(Alert.id).where(Alert.status.in_(["abierta", "en_revision"]))
    ).scalars().all()
    return {
        "plots_total": len(total_plots),
        "plots_evaluated": len(latest),
        "plots_without_assessment": len(total_plots) - len(latest),
        "average_age_days": round(sum(ages) / len(ages), 1) if ages else 0,
        "oldest_assessment_days": max(ages) if ages else None,
        "open_alerts": len(open_alerts),
        "recommended_review_days": 90,
    }
