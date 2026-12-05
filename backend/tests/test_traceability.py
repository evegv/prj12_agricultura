"""Pruebas de las reglas de trazabilidad (sin base de datos)."""
from __future__ import annotations

from datetime import date, timedelta
from types import SimpleNamespace

from app.services.traceability import compute_traceability


def _plot(event_types, doc_types, expiry_days=365):
    today = date.today()
    events = [
        SimpleNamespace(event_type=event_type, event_date=today - timedelta(days=30 - index))
        for index, event_type in enumerate(event_types)
    ]
    documents = [
        SimpleNamespace(
            doc_type=doc_type,
            status="validado",
            expiry_date=today + timedelta(days=expiry_days),
        )
        for doc_type in doc_types
    ]
    return SimpleNamespace(events=events, documents=documents)


def test_lote_completo():
    plot = _plot(
        ["siembra", "cosecha", "transporte"],
        ["origen", "propiedad"],
    )
    status, details = compute_traceability(plot)
    assert status == "completa"
    assert details["missing_event_types"] == []
    assert details["missing_document_types"] == []
    assert details["completeness"] == 1.0


def test_falta_evento_obligatorio():
    plot = _plot(["siembra", "cosecha"], ["origen", "propiedad"])
    status, details = compute_traceability(plot)
    assert status == "incompleta"
    assert details["missing_event_types"] == ["transporte"]


def test_falta_documento_obligatorio():
    plot = _plot(["siembra", "cosecha", "transporte"], ["origen"])
    status, details = compute_traceability(plot)
    assert status == "incompleta"
    assert details["missing_document_types"] == ["propiedad"]


def test_documento_vencido_rompe_la_trazabilidad():
    plot = _plot(["siembra", "cosecha", "transporte"], ["origen", "propiedad"], expiry_days=-1)
    status, details = compute_traceability(plot)
    assert status == "incompleta"
    assert details["expired_document_types"]


def test_documento_rechazado_no_cuenta():
    plot = _plot(["siembra", "cosecha", "transporte"], ["origen", "propiedad"])
    plot.documents[1].status = "rechazado"
    status, details = compute_traceability(plot)
    assert status == "incompleta"
    assert details["missing_document_types"] == ["propiedad"]


def test_completitud_parcial_se_calcula():
    plot = _plot(["siembra"], ["origen"])
    status, details = compute_traceability(plot)
    assert status == "incompleta"
    assert 0 < details["completeness"] < 1
