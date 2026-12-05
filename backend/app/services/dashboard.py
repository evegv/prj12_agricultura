"""Cálculo de indicadores y series del panel principal."""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.core.constants import RISK_LEVELS, RISK_LEVEL_LABELS
from app.models import (
    Alert,
    ChainEvent,
    Document,
    FarmUnit,
    Plot,
    Producer,
    RiskAssessment,
)

MONTHS_ES = {
    1: "ene", 2: "feb", 3: "mar", 4: "abr", 5: "may", 6: "jun",
    7: "jul", 8: "ago", 9: "sep", 10: "oct", 11: "nov", 12: "dic",
}


def _plot_filter(department: str | None, crop: str | None):
    stmt = select(Plot.id).join(FarmUnit, Plot.farm_unit_id == FarmUnit.id)
    if department:
        stmt = stmt.where(FarmUnit.department == department)
    if crop:
        stmt = stmt.where(Plot.crop == crop)
    return stmt


def latest_risk_rows(db: Session, plot_ids) -> list[RiskAssessment]:
    """Última evaluación por lote (ventana por id máximo, más reciente)."""
    subq = (
        select(func.max(RiskAssessment.id).label("max_id"))
        .where(RiskAssessment.plot_id.in_(plot_ids))
        .group_by(RiskAssessment.plot_id)
        .subquery()
    )
    return (
        db.execute(select(RiskAssessment).where(RiskAssessment.id.in_(select(subq.c.max_id))))
        .scalars()
        .all()
    )


def build_dashboard(
    db: Session,
    *,
    department: str | None = None,
    crop: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> dict:
    plot_ids_subquery = _plot_filter(department, crop)
    plot_ids = [row[0] for row in db.execute(plot_ids_subquery).all()]
    total_plots = len(plot_ids)

    producers_total = db.execute(select(func.count(Producer.id))).scalar_one()
    units_total = db.execute(select(func.count(FarmUnit.id))).scalar_one()
    if department:
        producers_total = db.execute(
            select(func.count(func.distinct(FarmUnit.producer_id))).where(
                FarmUnit.department == department
            )
        ).scalar_one()
        units_total = db.execute(
            select(func.count(FarmUnit.id)).where(FarmUnit.department == department)
        ).scalar_one()

    event_filter = [ChainEvent.plot_id.in_(plot_ids)] if plot_ids else [ChainEvent.id == -1]
    if date_from:
        event_filter.append(ChainEvent.event_date >= date_from)
    if date_to:
        event_filter.append(ChainEvent.event_date <= date_to)
    events_total = db.execute(
        select(func.count(ChainEvent.id)).where(and_(*event_filter))
    ).scalar_one()

    verified_plots = db.execute(
        select(func.count(Plot.id)).where(Plot.id.in_(plot_ids), Plot.verification_status == "verificado")
    ).scalar_one() if plot_ids else 0
    complete = db.execute(
        select(func.count(Plot.id)).where(Plot.id.in_(plot_ids), Plot.traceability_status == "completa")
    ).scalar_one() if plot_ids else 0
    incomplete = total_plots - complete

    risks = latest_risk_rows(db, plot_ids) if plot_ids else []
    by_level = {level: 0 for level in RISK_LEVELS}
    by_status: dict[str, int] = {}
    pending_review = 0
    scores: list[float] = []
    for row in risks:
        by_level[row.risk_level] = by_level.get(row.risk_level, 0) + 1
        by_status[row.status] = by_status.get(row.status, 0) + 1
        scores.append(float(row.risk_score))
        if row.status == "pendiente_revision":
            pending_review += 1

    alerts_query = select(Alert.severity, Alert.status, Alert.alert_type)
    if plot_ids:
        alerts_query = alerts_query.where(Alert.plot_id.in_(plot_ids))
    alert_rows = db.execute(alerts_query).all()
    alerts_open = sum(1 for row in alert_rows if row.status in {"abierta", "en_revision"})
    alerts_by_severity: dict[str, int] = {}
    for row in alert_rows:
        alerts_by_severity[row.severity] = alerts_by_severity.get(row.severity, 0) + 1

    documents_total = db.execute(
        select(func.count(Document.id)).where(Document.plot_id.in_(plot_ids))
    ).scalar_one() if plot_ids else 0
    documents_expired = db.execute(
        select(func.count(Document.id)).where(
            Document.plot_id.in_(plot_ids), Document.expiry_date < date.today()
        )
    ).scalar_one() if plot_ids else 0

    # --- series -----------------------------------------------------------
    by_department = db.execute(
        select(FarmUnit.department, func.count(Plot.id))
        .join(Plot, Plot.farm_unit_id == FarmUnit.id)
        .where(Plot.id.in_(plot_ids))
        .group_by(FarmUnit.department)
        .order_by(func.count(Plot.id).desc())
    ).all() if plot_ids else []

    by_crop = db.execute(
        select(Plot.crop, func.count(Plot.id), func.sum(Plot.area_ha))
        .where(Plot.id.in_(plot_ids))
        .group_by(Plot.crop)
        .order_by(func.count(Plot.id).desc())
    ).all() if plot_ids else []

    months: list[dict] = []
    today = date.today()
    for offset in range(11, -1, -1):
        month_start = (today.replace(day=1) - timedelta(days=offset * 30)).replace(day=1)
        next_month = (month_start + timedelta(days=32)).replace(day=1)
        count = db.execute(
            select(func.count(ChainEvent.id)).where(
                ChainEvent.plot_id.in_(plot_ids),
                ChainEvent.event_date >= month_start,
                ChainEvent.event_date < next_month,
            )
        ).scalar_one() if plot_ids else 0
        months.append(
            {
                "month": f"{MONTHS_ES[month_start.month]} {month_start.year}",
                "events": int(count),
            }
        )

    by_event_type = db.execute(
        select(ChainEvent.event_type, func.count(ChainEvent.id))
        .where(ChainEvent.plot_id.in_(plot_ids))
        .group_by(ChainEvent.event_type)
        .order_by(func.count(ChainEvent.id).desc())
    ).all() if plot_ids else []

    by_verification = db.execute(
        select(Plot.verification_status, func.count(Plot.id))
        .where(Plot.id.in_(plot_ids))
        .group_by(Plot.verification_status)
    ).all() if plot_ids else []

    # --- evolución de indicadores por periodo -----------------------------
    records_by_month: list[dict] = []
    for offset in range(11, -1, -1):
        month_start = (today.replace(day=1) - timedelta(days=offset * 30)).replace(day=1)
        next_month = (month_start + timedelta(days=32)).replace(day=1)
        producers_created = db.execute(
            select(func.count(Producer.id)).where(
                Producer.created_at >= month_start, Producer.created_at < next_month
            )
        ).scalar_one()
        plots_created = db.execute(
            select(func.count(Plot.id)).where(
                Plot.id.in_(plot_ids), Plot.created_at >= month_start, Plot.created_at < next_month
            )
        ).scalar_one() if plot_ids else 0
        risks_created = db.execute(
            select(func.count(RiskAssessment.id)).where(
                RiskAssessment.plot_id.in_(plot_ids),
                RiskAssessment.assessed_at >= month_start,
                RiskAssessment.assessed_at < next_month,
            )
        ).scalar_one() if plot_ids else 0
        records_by_month.append(
            {
                "month": f"{MONTHS_ES[month_start.month]} {month_start.year}",
                "producers": int(producers_created),
                "plots": int(plots_created),
                "risk_assessments": int(risks_created),
            }
        )

    return {
        "filters": {
            "department": department,
            "crop": crop,
            "date_from": date_from.isoformat() if date_from else None,
            "date_to": date_to.isoformat() if date_to else None,
        },
        "kpis": {
            "producers": int(producers_total),
            "farm_units": int(units_total),
            "plots": int(total_plots),
            "plots_complete": int(complete),
            "plots_incomplete": int(incomplete),
            "traceability_rate": round(complete / total_plots * 100, 1) if total_plots else 0,
            "verified_records_rate": round(verified_plots / total_plots * 100, 1) if total_plots else 0,
            "events": int(events_total),
            "risk_assessments": len(risks),
            "high_risk_plots": by_level["alto"] + by_level["critico"],
            "pending_review": pending_review,
            "alerts_open": alerts_open,
            "documents": int(documents_total),
            "documents_expired": int(documents_expired),
            "average_score": round(sum(scores) / len(scores), 2) if scores else 0,
        },
        "risk_distribution": [
            {
                "level": level,
                "label": RISK_LEVEL_LABELS[level],
                "count": by_level[level],
            }
            for level in RISK_LEVELS
        ],
        "risk_by_status": by_status,
        "alerts_by_severity": alerts_by_severity,
        "plots_by_department": [
            {"department": row[0], "plots": int(row[1])} for row in by_department
        ],
        "plots_by_crop": [
            {"crop": row[0], "plots": int(row[1]), "area_ha": round(float(row[2] or 0), 2)}
            for row in by_crop
        ],
        "events_by_month": months,
        "records_by_month": records_by_month,
        "events_by_type": [{"type": row[0], "count": int(row[1])} for row in by_event_type],
        "verification_distribution": [
            {"status": row[0], "count": int(row[1])} for row in by_verification
        ],
        "data_note": (
            "Indicadores calculados sobre datos semilla de demostración. Los eventos de "
            "producción y transferencia son sintéticos; las capas ambientales de referencia "
            "no sustituyen a GeoBosques ni a los registros oficiales de MIDAGRI."
        ),
    }
