"""Evaluación de riesgos ambientales y revisión humana."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.common import Pagination, get_or_404, paginate
from app.core.constants import RISK_LEVELS, RISK_LEVEL_LABELS
from app.core.db import get_db
from app.core.security import client_ip, require
from app.models import Plot, RiskAssessment, User
from app.schemas import Message, Page, RiskAssessmentOut, RiskReview
from app.services.audit import log_event
from app.services.risk_engine import LIMITATIONS, evaluate_plot, latest_assessments
from app.services.risk_engine_v2 import (
    ENGINE_VERSION as V2_VERSION,
    LIMITATIONS_V2,
    assess_plot_v2,
    compare_plots,
)

router = APIRouter(prefix="/risks", tags=["Riesgos ambientales"])


def _decorate(db: Session, rows: list[RiskAssessment]) -> list[RiskAssessmentOut]:
    if not rows:
        return []
    codes = {
        p.id: p.code
        for p in db.execute(select(Plot).where(Plot.id.in_({r.plot_id for r in rows}))).scalars()
    }
    out = []
    for row in rows:
        payload = RiskAssessmentOut.model_validate(row)
        payload.plot_code = codes.get(row.plot_id)
        out.append(payload)
    return out


@router.get("/levels", summary="Niveles de riesgo y umbrales")
def levels(user: User = Depends(require("risks:read"))):
    return {
        "levels": [
            {"code": code, "label": RISK_LEVEL_LABELS[code], "range": rango}
            for code, rango in zip(
                RISK_LEVELS, ["0 - 24.9", "25.0 - 49.9", "50.0 - 74.9", "75.0 - 100"]
            )
        ],
        "limitations": LIMITATIONS,
        "requires_human_review": True,
    }


@router.post("/evaluate/{plot_id}", response_model=dict, summary="Evaluar riesgo de un lote")
def evaluate(
    plot_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("risks:write")),
):
    plot = get_or_404(db, Plot, plot_id, "Lote")
    result = evaluate_plot(db, plot.id, persist=True)
    log_event(
        db, user=current, module="riesgos", action="evaluación de riesgo ambiental",
        operation_type="creacion", entity="risk_assessments", entity_id=result.get("id"),
        ip_address=client_ip(request),
        detail=f"lote {plot.code} · {result['risk_level']} ({result['risk_score']})", commit=True,
    )
    return result


@router.post("/evaluate-batch", summary="Evaluar un conjunto de lotes")
def evaluate_batch(
    request: Request,
    limit: int = Query(50, ge=1, le=500),
    only_pending: bool = Query(True, description="Lotes sin evaluación reciente"),
    user: User = Depends(require("risks:write")),
    db: Session = Depends(get_db),
):
    stmt = select(Plot).where(Plot.status == "activo").order_by(Plot.id).limit(limit)
    plots = db.execute(stmt).scalars().all()
    if only_pending and plots:
        already = latest_assessments(db, [p.id for p in plots])
        plots = [plot for plot in plots if plot.id not in already]
    results = []
    errors = 0
    for plot in plots:
        try:
            results.append(evaluate_plot(db, plot.id, persist=True))
        except Exception as exc:  # noqa: BLE001
            errors += 1
            log_event(
                db, user=user, module="riesgos", action="evaluación de riesgo fallida",
                operation_type="creacion", entity="plots", entity_id=plot.id,
                result="fallido", detail=str(exc)[:200], commit=True,
            )
    log_event(
        db, user=user, module="riesgos", action="evaluación masiva de riesgos",
        operation_type="creacion", ip_address=client_ip(request),
        detail=f"{len(results)} lotes evaluados · {errors} errores", commit=True,
    )
    summary: dict[str, int] = {}
    for item in results:
        summary[item["risk_level"]] = summary.get(item["risk_level"], 0) + 1
    return {"evaluated": len(results), "errors": errors, "distribution": summary}


@router.get("", response_model=Page[RiskAssessmentOut], summary="Listar evaluaciones de riesgo")
def list_risks(
    db: Session = Depends(get_db),
    pagination: Pagination = Depends(),
    risk_level: str | None = Query(None, description="bajo|medio|alto|critico"),
    status_filter: str | None = Query(None, alias="status"),
    plot_id: int | None = None,
    user: User = Depends(require("risks:read")),
):
    stmt = select(RiskAssessment)
    if risk_level:
        stmt = stmt.where(RiskAssessment.risk_level == risk_level)
    if status_filter:
        stmt = stmt.where(RiskAssessment.status == status_filter)
    if plot_id:
        stmt = stmt.where(RiskAssessment.plot_id == plot_id)
    stmt = stmt.order_by(RiskAssessment.assessed_at.desc())
    result = paginate(db, stmt, pagination.page, pagination.page_size)
    result["items"] = _decorate(db, result["items"])
    return result


@router.get("/summary", summary="Resumen de riesgo por nivel y estado")
def risk_summary(
    db: Session = Depends(get_db),
    user: User = Depends(require("risks:read")),
):
    latest_subquery = (
        select(
            RiskAssessment.plot_id,
            func.max(RiskAssessment.assessed_at).label("last_at"),
        )
        .group_by(RiskAssessment.plot_id)
        .subquery()
    )
    latest_ids = (
        select(func.max(RiskAssessment.id))
        .join(
            latest_subquery,
            (RiskAssessment.plot_id == latest_subquery.c.plot_id)
            & (RiskAssessment.assessed_at == latest_subquery.c.last_at),
        )
        .group_by(RiskAssessment.plot_id)
        .subquery()
    )
    rows = (
        db.execute(select(RiskAssessment).where(RiskAssessment.id.in_(select(latest_ids.c[0]))))
        .scalars()
        .all()
    )
    by_level = {level: 0 for level in RISK_LEVELS}
    by_status: dict[str, int] = {}
    scores: list[float] = []
    for row in rows:
        by_level[row.risk_level] = by_level.get(row.risk_level, 0) + 1
        by_status[row.status] = by_status.get(row.status, 0) + 1
        scores.append(row.risk_score)
    return {
        "evaluated_plots": len(rows),
        "by_level": by_level,
        "by_status": by_status,
        "average_score": round(sum(scores) / len(scores), 2) if scores else 0,
        "requires_human_review": sum(
            1 for row in rows if row.status == "pendiente_revision"
        ),
        "limitations": LIMITATIONS,
    }


@router.post("/evaluate-v2/{plot_id}", response_model=dict, summary="Evaluar riesgo con el motor v2")
def evaluate_v2(
    plot_id: int,
    request: Request,
    ood_distance: float | None = Query(None, ge=0, description="Distancia OOD observada"),
    ood_threshold: float | None = Query(None, ge=0, description="Umbral OOD declarado"),
    persist: bool = Query(False, description="Persistir la evaluación v2"),
    db: Session = Depends(get_db),
    current: User = Depends(require("risks:read")),
):
    """Segunda mejora: calibración, abstención y procedencia, sin tocar v1."""
    get_or_404(db, Plot, plot_id, "Lote")
    result = assess_plot_v2(
        db,
        plot_id,
        ood_distance=ood_distance,
        ood_threshold=ood_threshold,
        persist=persist,
    )
    log_event(
        db,
        user=current,
        module="riesgos",
        action="evaluación v2 del motor",
        operation_type="creacion" if persist else "consulta",
        entity="risk_assessments",
        entity_id=result.get("persisted_id"),
        ip_address=client_ip(request),
        detail=(
            f"lote {result['plot_code']} · v1={result['v1']['risk_level']} "
            f"({result['v1']['risk_score']}) · v2={result['v2']['level']} "
            f"({result['v2']['calibrated_score']})"
        ),
        commit=True,
    )
    return result


@router.get("/v2-summary", response_model=dict, summary="Comparación v1 contra v2 sobre lotes reales")
def v2_summary(
    limit: int | None = Query(None, ge=1, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(require("risks:read")),
):
    summary = compare_plots(db, limit=limit)
    summary["engine_version"] = V2_VERSION
    summary["limitations"] = LIMITATIONS_V2
    return summary


@router.get("/{assessment_id}", response_model=RiskAssessmentOut, summary="Consultar evaluación")
def get_risk(
    assessment_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require("risks:read")),
):
    return _decorate(db, [get_or_404(db, RiskAssessment, assessment_id, "Evaluación")])[0]


@router.post("/{assessment_id}/review", response_model=RiskAssessmentOut, summary="Revisión humana")
def review_risk(
    assessment_id: int,
    payload: RiskReview,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("risks:review")),
):
    assessment = get_or_404(db, RiskAssessment, assessment_id, "Evaluación")
    if assessment.status == payload.status:
        raise HTTPException(status_code=400, detail="La evaluación ya tiene ese estado")
    assessment.status = payload.status
    assessment.reviewed_by = current.id
    assessment.reviewed_at = datetime.now(timezone.utc)
    assessment.reviewer_note = payload.reviewer_note
    db.commit()
    db.refresh(assessment)
    log_event(
        db, user=current, module="riesgos", action=f"revisión humana: {payload.status}",
        operation_type="modificacion", entity="risk_assessments", entity_id=assessment.id,
        ip_address=client_ip(request), detail=payload.reviewer_note, commit=True,
    )
    return _decorate(db, [assessment])[0]
