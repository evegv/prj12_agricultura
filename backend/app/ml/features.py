"""Ingeniería de características compartida por entrenamiento y servicio.

Un único constructor de características garantiza que el modelo entrenado y las
predicciones en producción usen exactamente las mismas variables (evita
*training/serving skew* y fuga de información).
"""
from __future__ import annotations

from datetime import date
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.constants import DOCUMENT_REQUIRED_TYPES, REQUIRED_EVENT_TYPES
from app.models import ChainEvent, Document, ForestLossRecord, Plot, ProtectedArea
from app.services.geo import haversine_km, nearest_distance_km, polygon_area_ha

#: Orden canónico de las variables usadas por todos los modelos.
FEATURES: list[str] = [
    "area_ha",
    "altitude_m",
    "harvest_year",
    "n_events",
    "n_event_types",
    "max_event_gap_days",
    "days_since_last_event",
    "has_siembra",
    "has_cosecha",
    "has_transporte",
    "has_comercializacion",
    "n_unverified_events",
    "unverified_ratio",
    "sequence_violations",
    "quantity_balance",
    "n_transfers",
    "n_documents",
    "document_coverage",
    "n_invalid_documents",
    "n_expired_documents",
    "declared_gps_km",
    "forest_loss_ha",
    "forest_loss_rate",
    "forest_loss_yoy",
    "dist_protected_km",
    "inside_protected_buffer",
    "area_per_event",
]

FEATURE_METADATA: dict[str, dict[str, str]] = {
    "area_ha": {"label": "Área del lote", "unit": "ha", "group": "producción"},
    "altitude_m": {"label": "Altitud", "unit": "m s. n. m.", "group": "territorio"},
    "harvest_year": {"label": "Año de cosecha", "unit": "año", "group": "producción"},
    "n_events": {"label": "Eventos registrados", "unit": "eventos", "group": "trazabilidad"},
    "n_event_types": {"label": "Tipos de evento distintos", "unit": "tipos", "group": "trazabilidad"},
    "max_event_gap_days": {"label": "Brecha máxima entre eventos", "unit": "días", "group": "trazabilidad"},
    "days_since_last_event": {"label": "Días desde el último evento", "unit": "días", "group": "trazabilidad"},
    "has_siembra": {"label": "Registra siembra", "unit": "0/1", "group": "trazabilidad"},
    "has_cosecha": {"label": "Registra cosecha", "unit": "0/1", "group": "trazabilidad"},
    "has_transporte": {"label": "Registra transporte", "unit": "0/1", "group": "trazabilidad"},
    "has_comercializacion": {"label": "Registra comercialización", "unit": "0/1", "group": "trazabilidad"},
    "n_unverified_events": {"label": "Eventos sin verificar", "unit": "eventos", "group": "trazabilidad"},
    "unverified_ratio": {"label": "Proporción de eventos sin verificar", "unit": "0-1", "group": "trazabilidad"},
    "sequence_violations": {"label": "Violaciones del orden de eventos", "unit": "casos", "group": "trazabilidad"},
    "quantity_balance": {"label": "Balance de cantidad cosecha/comercialización", "unit": "0-1", "group": "trazabilidad"},
    "n_transfers": {"label": "Transferencias de custodia", "unit": "eventos", "group": "trazabilidad"},
    "n_documents": {"label": "Documentos asociados", "unit": "documentos", "group": "documentos"},
    "document_coverage": {"label": "Cobertura documental obligatoria", "unit": "0-1", "group": "documentos"},
    "n_invalid_documents": {"label": "Documentos observados o rechazados", "unit": "documentos", "group": "documentos"},
    "n_expired_documents": {"label": "Documentos vencidos", "unit": "documentos", "group": "documentos"},
    "declared_gps_km": {"label": "Distancia ubicación declarada vs GPS", "unit": "km", "group": "geolocalización"},
    "forest_loss_ha": {"label": "Pérdida de bosque en el distrito", "unit": "ha", "group": "ambiente"},
    "forest_loss_rate": {"label": "Tasa de pérdida sobre cobertura", "unit": "0-1", "group": "ambiente"},
    "forest_loss_yoy": {"label": "Variación interanual de pérdida", "unit": "0-1", "group": "ambiente"},
    "dist_protected_km": {"label": "Distancia a área natural protegida", "unit": "km", "group": "ambiente"},
    "inside_protected_buffer": {"label": "Dentro del buffer de área protegida", "unit": "0/1", "group": "ambiente"},
    "area_per_event": {"label": "Hectáreas por evento registrado", "unit": "ha/evento", "group": "producción"},
}

TARGET_INCONSISTENCY = "inconsistencia"
TARGET_RISK = "nivel_riesgo"


def _safe_div(a: float, b: float) -> float:
    return float(a) / float(b) if b else 0.0


def build_feature_frame(db: Session, plot_ids: list[int] | None = None) -> pd.DataFrame:
    """Construye la matriz de características a partir de la base de datos."""
    plot_stmt = select(Plot)
    if plot_ids:
        plot_stmt = plot_stmt.where(Plot.id.in_(plot_ids))
    plots = db.execute(plot_stmt).scalars().all()
    if not plots:
        return pd.DataFrame(columns=FEATURES)

    plot_id_list = [p.id for p in plots]
    events = (
        db.execute(select(ChainEvent).where(ChainEvent.plot_id.in_(plot_id_list)))
        .scalars()
        .all()
    )
    documents = (
        db.execute(select(Document).where(Document.plot_id.in_(plot_id_list))).scalars().all()
    )
    protected = db.execute(select(ProtectedArea)).scalars().all()
    losses = db.execute(select(ForestLossRecord)).scalars().all()

    loss_by_scope: dict[tuple[str, str, str, int], ForestLossRecord] = {
        (r.department, r.province, r.district, r.year): r for r in losses
    }
    years = sorted({r.year for r in losses}) or [date.today().year]
    latest_year = years[-1]

    events_by_plot: dict[int, list[ChainEvent]] = {}
    for e in events:
        events_by_plot.setdefault(e.plot_id, []).append(e)
    docs_by_plot: dict[int, list[Document]] = {}
    for d in documents:
        if d.plot_id is not None:
            docs_by_plot.setdefault(d.plot_id, []).append(d)
    protected_points = [(float(a.latitude), float(a.longitude)) for a in protected]
    protected_radii = [(float(a.radius_km), float(a.latitude), float(a.longitude)) for a in protected]

    today = date.today()
    rows: list[dict[str, Any]] = []
    for plot in plots:
        farm = plot.farm_unit
        producer = farm.producer if farm else None
        plot_events = sorted(events_by_plot.get(plot.id, []), key=lambda e: e.event_date)
        plot_docs = docs_by_plot.get(plot.id, [])
        types = {e.event_type for e in plot_events}

        gaps = [
            (plot_events[i + 1].event_date - plot_events[i].event_date).days
            for i in range(len(plot_events) - 1)
        ]
        max_gap = float(max(gaps)) if gaps else 0.0

        seq_violations = 0
        order_map = {
            "preparacion_terreno": 1,
            "siembra": 2,
            "aplicacion_insumos": 3,
            "mantenimiento": 4,
            "cosecha": 5,
            "almacenamiento": 6,
            "transporte": 7,
            "comercializacion": 8,
            "transferencia": 9,
        }
        last_rank = 0
        for event in plot_events:
            rank = order_map.get(event.event_type, 0)
            if rank and rank < last_rank:
                seq_violations += 1
            last_rank = max(last_rank, rank)

        harvest_qty = sum(float(e.quantity_kg) for e in plot_events if e.event_type == "cosecha" and e.quantity_kg)
        sale_qty = sum(float(e.quantity_kg) for e in plot_events if e.event_type == "comercializacion" and e.quantity_kg)
        quantity_balance = min(1.0, _safe_div(abs(harvest_qty - sale_qty), harvest_qty or 1.0))

        present_doc_types = {d.doc_type for d in plot_docs}
        doc_coverage = _safe_div(
            len([t for t in DOCUMENT_REQUIRED_TYPES if t in present_doc_types]),
            len(DOCUMENT_REQUIRED_TYPES),
        )
        invalid_docs = sum(1 for d in plot_docs if d.status in {"observado", "rechazado"})
        expired_docs = sum(1 for d in plot_docs if d.expiry_date and d.expiry_date < today)

        declared_km = 0.0
        if farm and producer and producer.latitude is not None and producer.longitude is not None:
            declared_km = haversine_km(
                float(producer.latitude), float(producer.longitude), float(plot.latitude), float(plot.longitude)
            )

        district_key = (
            farm.department if farm else "",
            farm.province if farm else "",
            farm.district if farm else "",
        )
        year = plot.harvest_year or latest_year
        record = loss_by_scope.get((*district_key, year)) or loss_by_scope.get((*district_key, latest_year))
        prev = loss_by_scope.get((*district_key, (record.year if record else year) - 1))
        forest_loss_ha = float(record.loss_ha) if record else 0.0
        cover = float(record.forest_cover_ha) if record and record.forest_cover_ha else 0.0
        forest_loss_rate = _safe_div(forest_loss_ha, cover) if cover else 0.0
        forest_loss_yoy = (
            _safe_div(forest_loss_ha - float(prev.loss_ha), float(prev.loss_ha))
            if prev and prev.loss_ha
            else 0.0
        )

        dist_protected = 999.0
        inside_buffer = 0.0
        nearest = nearest_distance_km(float(plot.latitude), float(plot.longitude), protected_points)
        if nearest is not None:
            dist_protected = nearest
            for radius, plat, plon in protected_radii:
                if haversine_km(plat, plon, float(plot.latitude), float(plot.longitude)) <= radius:
                    inside_buffer = 1.0
                    break

        polygon_ha = polygon_area_ha(plot.geometry_wkt) if plot.geometry_wkt else None
        area_ha = float(plot.area_ha)
        rows.append(
            {
                "plot_id": plot.id,
                "plot_code": plot.code,
                "area_ha": area_ha,
                "altitude_m": float(farm.altitude_m) if farm and farm.altitude_m else 0.0,
                "harvest_year": float(year),
                "n_events": float(len(plot_events)),
                "n_event_types": float(len(types)),
                "max_event_gap_days": max_gap,
                "days_since_last_event": float((today - plot_events[-1].event_date).days) if plot_events else 365.0,
                "has_siembra": float("siembra" in types),
                "has_cosecha": float("cosecha" in types),
                "has_transporte": float("transporte" in types),
                "has_comercializacion": float("comercializacion" in types),
                "n_unverified_events": float(sum(1 for e in plot_events if not e.is_verified)),
                "unverified_ratio": _safe_div(sum(1 for e in plot_events if not e.is_verified), len(plot_events)),
                "sequence_violations": float(seq_violations),
                "quantity_balance": float(quantity_balance),
                "n_transfers": float(sum(1 for e in plot_events if e.event_type == "transferencia")),
                "n_documents": float(len(plot_docs)),
                "document_coverage": doc_coverage,
                "n_invalid_documents": float(invalid_docs),
                "n_expired_documents": float(expired_docs),
                "declared_gps_km": declared_km,
                "forest_loss_ha": forest_loss_ha,
                "forest_loss_rate": forest_loss_rate,
                "forest_loss_yoy": forest_loss_yoy,
                "dist_protected_km": dist_protected,
                "inside_protected_buffer": inside_buffer,
                "area_per_event": _safe_div(area_ha, max(1, len(plot_events))),
                "polygon_area_ha": float(polygon_ha) if polygon_ha else np.nan,
            }
        )

    frame = pd.DataFrame(rows)
    frame = frame.sort_values("plot_id").reset_index(drop=True)
    return frame


def rule_flags(frame: pd.DataFrame) -> pd.DataFrame:
    """Banderas deterministas de trazabilidad (auditoría explicable)."""
    out = frame[["plot_id"]].copy()
    out["falta_evento_obligatorio"] = (
        (frame["has_siembra"] < 1) | (frame["has_cosecha"] < 1) | (frame["has_transporte"] < 1)
    )
    out["documentacion_incompleta"] = frame["document_coverage"] < 1.0
    out["documento_invalido"] = (frame["n_invalid_documents"] > 0) | (frame["n_expired_documents"] > 0)
    out["secuencia_invalida"] = frame["sequence_violations"] > 0
    out["desvio_geografico"] = frame["declared_gps_km"] > 5.0
    out["eventos_sin_verificar"] = frame["unverified_ratio"] > 0.5
    out["balance_cantidades"] = frame["quantity_balance"] > 0.15
    return out


def feature_row(db: Session, plot_id: int) -> dict[str, float]:
    frame = build_feature_frame(db, [plot_id])
    if frame.empty:
        raise ValueError(f"El lote {plot_id} no existe")
    return {name: float(frame.iloc[0][name]) for name in FEATURES}


def missing_features_report(frame: pd.DataFrame) -> dict[str, Any]:
    """Resumen de valores faltantes y atípicos (usado en el EDA de la app)."""
    report: dict[str, Any] = {}
    for name in FEATURES:
        if name not in frame.columns:
            continue
        series = frame[name].astype(float)
        q1, q3 = series.quantile([0.25, 0.75])
        iqr = q3 - q1
        outliers = int(((series < q1 - 1.5 * iqr) | (series > q3 + 1.5 * iqr)).sum())
        report[name] = {
            "mean": round(float(series.mean()), 4),
            "std": round(float(series.std(ddof=0)), 4),
            "min": round(float(series.min()), 4),
            "max": round(float(series.max()), 4),
            "missing": int(series.isna().sum()),
            "outliers_iqr": outliers,
        }
    return report
