"""Cálculo del estado de trazabilidad y de verificación de un lote."""
from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from app.core.constants import DOCUMENT_REQUIRED_TYPES, REQUIRED_EVENT_TYPES
from app.models import Plot

VALID_DOCUMENT_STATES = {"validado", "pendiente"}


def compute_traceability(plot: Plot) -> tuple[str, dict]:
    event_types = {event.event_type for event in plot.events}
    missing_events = [t for t in REQUIRED_EVENT_TYPES if t not in event_types]
    doc_types = {
        doc.doc_type
        for doc in plot.documents
        if doc.doc_type and doc.status in VALID_DOCUMENT_STATES
    }
    missing_docs = [t for t in DOCUMENT_REQUIRED_TYPES if t not in doc_types]
    expired = [
        doc.doc_type
        for doc in plot.documents
        if doc.expiry_date is not None and doc.expiry_date < date.today()
    ]
    complete = not missing_events and not missing_docs and not expired
    details = {
        "missing_event_types": missing_events,
        "missing_document_types": missing_docs,
        "expired_document_types": expired,
        "event_count": len(plot.events),
        "document_count": len(plot.documents),
        "completeness": round(
            (
                (len(REQUIRED_EVENT_TYPES) - len(missing_events)) / len(REQUIRED_EVENT_TYPES)
                + (len(DOCUMENT_REQUIRED_TYPES) - len(missing_docs)) / len(DOCUMENT_REQUIRED_TYPES)
            )
            / 2,
            3,
        ),
    }
    return ("completa" if complete else "incompleta"), details


def recalc_plot(db: Session, plot: Plot) -> str:
    status, _ = compute_traceability(plot)
    plot.traceability_status = status
    db.flush()
    return status
