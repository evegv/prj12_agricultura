"""Generación automática de alertas a partir de evaluaciones y reglas de auditoría."""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.constants import RISK_LEVEL_LABELS
from app.ml.features import build_feature_frame, rule_flags
from app.models import Alert, Document, Plot
from app.services.risk_engine import latest_assessments

SEVERITY_BY_LEVEL = {"bajo": "baja", "medio": "media", "alto": "alta", "critico": "critica"}


def _open_alert_exists(db: Session, plot_id: int, alert_type: str) -> bool:
    return (
        db.execute(
            select(Alert.id).where(
                Alert.plot_id == plot_id,
                Alert.alert_type == alert_type,
                Alert.status.in_(["abierta", "en_revision"]),
            )
        ).scalar_one_or_none()
        is not None
    )


def generate_alerts(db: Session, plot_ids: list[int] | None = None) -> list[Alert]:
    """Crea alertas nuevas evitando duplicados abiertos. Devuelve las creadas."""
    created: list[Alert] = []
    stmt = select(Plot)
    if plot_ids:
        stmt = stmt.where(Plot.id.in_(plot_ids))
    plots = db.execute(stmt).scalars().all()
    if not plots:
        return created

    frame = build_feature_frame(db, [p.id for p in plots])
    if frame.empty:
        return created
    flags = rule_flags(frame).set_index("plot_id")
    risks = latest_assessments(db, [p.id for p in plots])
    expired_docs = {
        row[0]
        for row in db.execute(
            select(Document.plot_id).where(
                Document.plot_id.is_not(None), Document.expiry_date < date.today()
            )
        ).all()
    }

    for plot in plots:
        if plot.id not in flags.index:
            continue
        row = flags.loc[plot.id]
        risk = risks.get(plot.id)

        if risk and risk.risk_level in {"alto", "critico"} and not _open_alert_exists(
            db, plot.id, "riesgo_ambiental"
        ):
            alert = Alert(
                plot_id=plot.id,
                alert_type="riesgo_ambiental",
                severity=SEVERITY_BY_LEVEL[risk.risk_level],
                title=f"Riesgo ambiental {RISK_LEVEL_LABELS[risk.risk_level].lower()} en {plot.code}",
                description=(
                    f"El modelo {risk.model_name} v{risk.model_version} estimó un riesgo "
                    f"{RISK_LEVEL_LABELS[risk.risk_level].lower()} (puntaje {risk.risk_score:.1f}/100, "
                    f"confianza {risk.confidence:.0%}). Requiere revisión humana antes de cualquier "
                    "decisión; la alerta no acredita una infracción ambiental."
                ),
                evidence={"factors": risk.factors, "evidence": risk.evidence},
                model_name=risk.model_name,
                score=risk.risk_score,
                status="abierta",
            )
            db.add(alert)
            created.append(alert)

        hard = [
            key
            for key in (
                "falta_evento_obligatorio",
                "secuencia_invalida",
                "balance_cantidades",
            )
            if bool(row[key])
        ]
        if hard and not _open_alert_exists(db, plot.id, "inconsistencia_trazabilidad"):
            alert = Alert(
                plot_id=plot.id,
                alert_type="inconsistencia_trazabilidad",
                severity="alta",
                title=f"Inconsistencia de trazabilidad detectada en {plot.code}",
                description=(
                    "Reglas de auditoría activadas: " + ", ".join(hard) + ". "
                    "Verifique la secuencia y los volúmenes registrados."
                ),
                evidence={"flags": hard, "traceability_status": plot.traceability_status},
                model_name="reglas-auditoria",
                score=None,
                status="abierta",
            )
            db.add(alert)
            created.append(alert)

        if (bool(row["documentacion_incompleta"]) or plot.id in expired_docs) and not _open_alert_exists(
            db, plot.id, "documento_invalido"
        ):
            alert = Alert(
                plot_id=plot.id,
                alert_type="documento_invalido",
                severity="media",
                title=f"Documentación incompleta o vencida en {plot.code}",
                description=(
                    "Falta documentación obligatoria (origen/propiedad) o existen documentos "
                    "vencidos. La trazabilidad del lote no puede considerarse completa."
                ),
                evidence={
                    "documentacion_incompleta": bool(row["documentacion_incompleta"]),
                    "documentos_vencidos": plot.id in expired_docs,
                },
                model_name="reglas-auditoria",
                status="abierta",
            )
            db.add(alert)
            created.append(alert)

        if bool(row["desvio_geografico"]) and not _open_alert_exists(db, plot.id, "geolocalizacion"):
            distance = float(
                frame.loc[frame["plot_id"] == plot.id, "declared_gps_km"].iloc[0]
            )
            alert = Alert(
                plot_id=plot.id,
                alert_type="geolocalizacion",
                severity="media",
                title=f"Desvío geográfico en {plot.code}",
                description=(
                    f"La ubicación declarada del productor está a {distance:.1f} km del punto "
                    "GPS del lote (umbral de referencia: 5 km). Verifique coordenadas y polígono."
                ),
                evidence={"declared_gps_km": round(distance, 3), "threshold_km": 5},
                model_name="reglas-auditoria",
                status="abierta",
            )
            db.add(alert)
            created.append(alert)

    db.commit()
    for alert in created:
        db.refresh(alert)
    return created


def alert_metrics(db: Session) -> dict[str, int]:
    rows = db.execute(select(Alert.status)).all()
    counts: dict[str, int] = {}
    for (status_value,) in rows:
        counts[status_value] = counts.get(status_value, 0) + 1
    return counts


def now_utc() -> datetime:
    return datetime.now(timezone.utc)
