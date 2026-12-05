"""Generación de reportes operacionales y gerenciales (PDF, Word y Excel).

Cada reporte se construye como una estructura de datos común (título, filtros,
tablas, figuras, fuentes e interpretación) y luego se renderiza en el formato
solicitado, de modo que los tres formatos contengan exactamente la misma
información.
"""
from __future__ import annotations

import io
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.constants import DOCUMENT_TYPES, EVENT_TYPES, RISK_LEVELS, RISK_LEVEL_LABELS
from app.ml.features import build_feature_frame, rule_flags
from app.models import (
    Alert,
    AuditLog,
    ChainEvent,
    Document,
    FarmUnit,
    Plot,
    Producer,
    RiskAssessment,
)
from app.services.dashboard import build_dashboard

REPORT_TYPES: dict[str, dict[str, str]] = {
    "productores": {"label": "Reporte general de productores", "scope": "operacional"},
    "unidades_lotes": {"label": "Reporte de unidades productivas y lotes", "scope": "operacional"},
    "trazabilidad_lote": {"label": "Reporte de trazabilidad por lote", "scope": "operacional"},
    "eventos": {"label": "Reporte de eventos de la cadena productiva", "scope": "operacional"},
    "riesgos": {"label": "Reporte de riesgos ambientales", "scope": "ambiental"},
    "alertas_ia": {"label": "Reporte de alertas generadas por IA", "scope": "ambiental"},
    "inconsistencias": {"label": "Reporte de inconsistencias detectadas", "scope": "auditoría"},
    "indicadores": {"label": "Reporte de indicadores de gestión", "scope": "gerencial"},
    "geoespacial": {"label": "Reporte geoespacial", "scope": "operacional"},
    "auditoria": {"label": "Reporte de auditoría y actividad de usuarios", "scope": "auditoría"},
    "comparativo": {"label": "Reporte comparativo por periodos", "scope": "gerencial"},
    "ejecutivo": {"label": "Reporte ejecutivo de gestión", "scope": "gerencial"},
}

DATA_SOURCES = [
    "Registros de trazabilidad SYMOS (datos semilla de demostración)",
    "GeoBosques / pérdida de cobertura forestal (capa de referencia demostrativa)",
    "SERNANP / áreas naturales protegidas (capa de referencia demostrativa)",
    "MIDAGRI — referencia metodológica de cadenas productivas",
]


# ---------------------------------------------------------------------------
# Utilidades comunes
# ---------------------------------------------------------------------------
def _fmt(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "Sí" if value else "No"
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    if isinstance(value, date):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, float):
        return f"{value:,.2f}".replace(",", " ")
    return str(value)


def _filters_text(filters: dict[str, Any]) -> str:
    if not filters or all(v in (None, "", [], {}) for v in filters.values()):
        return "Sin filtros: se incluye la totalidad de los registros disponibles."
    parts = []
    labels = {
        "department": "Departamento",
        "crop": "Cultivo",
        "date_from": "Desde",
        "date_to": "Hasta",
        "risk_level": "Nivel de riesgo",
        "status": "Estado",
        "period_a": "Periodo A",
        "period_b": "Periodo B",
    }
    for key, value in filters.items():
        if value in (None, "", [], {}):
            continue
        parts.append(f"{labels.get(key, key)}: {value}")
    return " · ".join(parts)


def _table(
    ident: str,
    title: str,
    columns: list[str],
    rows: list[list[Any]],
    *,
    unit: str = "registros",
    source: str = "Registros SYMOS",
    interpretation: str = "",
) -> dict[str, Any]:
    return {
        "id": ident,
        "title": title,
        "columns": columns,
        "rows": [[_fmt(cell) for cell in row] for row in rows],
        "unit": unit,
        "source": source,
        "interpretation": interpretation,
    }


def _plot_scope(db: Session, filters: dict[str, Any]) -> list[Plot]:
    stmt = select(Plot).join(FarmUnit, Plot.farm_unit_id == FarmUnit.id)
    if filters.get("department"):
        stmt = stmt.where(FarmUnit.department == filters["department"])
    if filters.get("crop"):
        stmt = stmt.where(Plot.crop == filters["crop"])
    return db.execute(stmt.order_by(Plot.code)).scalars().all()


def _latest_risk_map(db: Session, plot_ids: list[int]) -> dict[int, RiskAssessment]:
    if not plot_ids:
        return {}
    subq = (
        select(func.max(RiskAssessment.id).label("max_id"))
        .where(RiskAssessment.plot_id.in_(plot_ids))
        .group_by(RiskAssessment.plot_id)
        .subquery()
    )
    rows = db.execute(select(RiskAssessment).where(RiskAssessment.id.in_(select(subq.c.max_id)))).scalars()
    return {row.plot_id: row for row in rows}


# ---------------------------------------------------------------------------
# Construcción de cada reporte
# ---------------------------------------------------------------------------
def build_report(db: Session, kind: str, filters: dict[str, Any] | None = None) -> dict[str, Any]:
    filters = filters or {}
    if kind not in REPORT_TYPES:
        raise ValueError(f"Tipo de reporte desconocido: {kind}")
    builder = globals().get(f"_report_{kind}")
    if builder is None:
        raise ValueError(f"Reporte no implementado: {kind}")
    payload = builder(db, filters)
    payload.update(
        {
            "kind": kind,
            "report_label": REPORT_TYPES[kind]["label"],
            "generated_at": datetime.now(timezone.utc),
            "filters_text": _filters_text(filters),
            "filters": filters,
            "sources": DATA_SOURCES,
            "disclaimer": (
                "Documento generado sobre datos semilla de demostración. No debe interpretarse "
                "como certificación de origen ni como conclusión de infracción ambiental. "
                "Las alertas requieren revisión humana (SYMOS)."
            ),
        }
    )
    return payload


def _report_productores(db: Session, filters: dict[str, Any]) -> dict[str, Any]:
    stmt = select(Producer).order_by(Producer.full_name)
    if filters.get("department"):
        stmt = stmt.where(Producer.department == filters["department"])
    producers = db.execute(stmt).scalars().all()
    plots = _plot_scope(db, filters)
    plots_by_producer: dict[int, int] = {}
    for plot in plots:
        unit = plot.farm_unit
        if unit:
            plots_by_producer[unit.producer_id] = plots_by_producer.get(unit.producer_id, 0) + 1
    rows = [
        [
            p.code, p.full_name, p.doc_type, p.doc_number, p.organization or "—",
            f"{p.department} / {p.province} / {p.district}", p.activity,
            float(p.total_area_ha), plots_by_producer.get(p.id, 0), p.status,
        ]
        for p in producers
    ]
    total_area = sum(float(p.total_area_ha) for p in producers)
    return {
        "title": "Reporte general de productores",
        "subtitle": f"{len(producers)} productores registrados",
        "kpis": [
            {"label": "Productores", "value": len(producers)},
            {"label": "Superficie declarada (ha)", "value": round(total_area, 2)},
            {"label": "Lotes vinculados", "value": len(plots)},
        ],
        "tables": [
            _table(
                "T1", "Productores registrados",
                ["Código", "Nombre", "Doc.", "Número", "Organización", "Ubicación", "Actividad", "Superficie (ha)", "Lotes", "Estado"],
                rows,
                interpretation=(
                    "La superficie declarada corresponde a la suma de las áreas informadas por cada "
                    "productor; no sustituye la verificación catastral."
                ),
            )
        ],
        "figures": [],
        "interpretation": (
            "El padrón muestra la distribución de productores y su vínculo con lotes registrados. "
            "Los registros con superficie declarada alta y pocos lotes requieren verificación de "
            "correspondencia entre área y georreferenciación."
        ),
    }


def _report_unidades_lotes(db: Session, filters: dict[str, Any]) -> dict[str, Any]:
    plots = _plot_scope(db, filters)
    rows = []
    for plot in plots:
        unit = plot.farm_unit
        rows.append(
            [
                unit.code if unit else "—",
                unit.name if unit else "—",
                plot.code, plot.name, plot.crop, float(plot.area_ha),
                float(plot.latitude), float(plot.longitude),
                plot.traceability_status, plot.verification_status,
            ]
        )
    total_area = sum(float(p.area_ha) for p in plots)
    return {
        "title": "Reporte de unidades productivas y lotes",
        "subtitle": f"{len(plots)} lotes · {round(total_area, 2)} ha",
        "kpis": [
            {"label": "Lotes", "value": len(plots)},
            {"label": "Superficie (ha)", "value": round(total_area, 2)},
            {"label": "Trazabilidad completa", "value": sum(1 for p in plots if p.traceability_status == "completa")},
        ],
        "tables": [
            _table(
                "T1", "Inventario de lotes georreferenciados",
                ["Unidad", "Nombre de unidad", "Lote", "Nombre del lote", "Cultivo", "Área (ha)", "Latitud", "Longitud", "Trazabilidad", "Verificación"],
                rows,
                unit="lotes",
                interpretation=(
                    "Las coordenadas están en WGS84. Diferencias entre área declarada y polígono "
                    "superiores a 25% se rechazan en el registro del lote."
                ),
            )
        ],
        "figures": [],
        "interpretation": (
            "El inventario permite contrastar la superficie registrada con la georreferencia y "
            "detectar unidades con lotes sin verificación."
        ),
    }


def _report_trazabilidad_lote(db: Session, filters: dict[str, Any]) -> dict[str, Any]:
    plots = _plot_scope(db, filters)
    rows = []
    complete = 0
    for plot in plots:
        types = {e.event_type for e in plot.events}
        docs = {d.doc_type for d in plot.documents if d.status in {"validado", "pendiente"}}
        if plot.traceability_status == "completa":
            complete += 1
        missing_events = [
            EVENT_TYPES[t] for t in ("siembra", "cosecha", "transporte") if t not in types
        ]
        missing_docs = [
            DOCUMENT_TYPES[t] for t in ("origen", "propiedad") if t not in docs
        ]
        rows.append(
            [
                plot.code, plot.crop, len(plot.events), len(plot.documents),
                ", ".join(missing_events) or "—", ", ".join(missing_docs) or "—",
                plot.traceability_status, plot.verification_status,
            ]
        )
    return {
        "title": "Reporte de trazabilidad por lote",
        "subtitle": f"{complete} de {len(plots)} lotes con trazabilidad completa",
        "kpis": [
            {"label": "Lotes evaluados", "value": len(plots)},
            {"label": "Trazabilidad completa", "value": complete},
            {"label": "Trazabilidad incompleta", "value": len(plots) - complete},
            {
                "label": "Cumplimiento (%)",
                "value": round(complete / len(plots) * 100, 1) if plots else 0,
            },
        ],
        "tables": [
            _table(
                "T1", "Estado de trazabilidad y brechas por lote",
                ["Lote", "Cultivo", "Eventos", "Documentos", "Eventos faltantes", "Documentos faltantes", "Trazabilidad", "Verificación"],
                rows,
                unit="lotes",
                interpretation=(
                    "Se exige siembra, cosecha y transporte como eventos mínimos, y documentos de "
                    "origen y propiedad vigentes. Una brecha impide acreditar el recorrido completo."
                ),
            )
        ],
        "figures": [],
        "interpretation": (
            "Los lotes con trazabilidad incompleta concentran el riesgo de verificación: la "
            "ausencia de eventos o documentos impide reconstruir el recorrido del producto."
        ),
    }


def _report_eventos(db: Session, filters: dict[str, Any]) -> dict[str, Any]:
    plots = _plot_scope(db, filters)
    by_id = {p.id: p for p in plots}
    stmt = select(ChainEvent).where(ChainEvent.plot_id.in_(list(by_id)))
    if filters.get("date_from"):
        stmt = stmt.where(ChainEvent.event_date >= filters["date_from"])
    if filters.get("date_to"):
        stmt = stmt.where(ChainEvent.event_date <= filters["date_to"])
    events = db.execute(stmt.order_by(ChainEvent.event_date)).scalars().all()
    rows = [
        [
            e.event_date.isoformat(), by_id[e.plot_id].code if e.plot_id in by_id else "—",
            EVENT_TYPES.get(e.event_type, e.event_type), e.responsible,
            e.location_name or "—", float(e.quantity_kg) if e.quantity_kg else "—",
            e.counterpart or "—", "Sí" if e.is_verified else "No",
        ]
        for e in events
    ]
    verified = sum(1 for e in events if e.is_verified)
    return {
        "title": "Reporte de eventos de la cadena productiva",
        "subtitle": f"{len(events)} eventos registrados",
        "kpis": [
            {"label": "Eventos", "value": len(events)},
            {"label": "Verificados", "value": verified},
            {"label": "Sin verificar", "value": len(events) - verified},
        ],
        "tables": [
            _table(
                "T1", "Eventos de la cadena de suministro",
                ["Fecha", "Lote", "Evento", "Responsable", "Ubicación", "Cantidad (kg)", "Contraparte", "Verificado"],
                rows,
                unit="eventos",
                interpretation=(
                    "Los eventos sin verificación no cuentan como evidencia validada. Las cantidades "
                    "corresponden a los registros declarados por el operador."
                ),
            )
        ],
        "figures": [],
        "interpretation": (
            "La secuencia de eventos permite reconstruir el recorrido del producto; los eventos "
            "sin verificar reducen la confiabilidad de la cadena."
        ),
    }


def _report_riesgos(db: Session, filters: dict[str, Any]) -> dict[str, Any]:
    plots = _plot_scope(db, filters)
    risks = _latest_risk_map(db, [p.id for p in plots])
    codes = {p.id: p.code for p in plots}
    rows = []
    counts = {level: 0 for level in RISK_LEVELS}
    for plot_id, risk in risks.items():
        if filters.get("risk_level") and risk.risk_level != filters["risk_level"]:
            continue
        counts[risk.risk_level] = counts.get(risk.risk_level, 0) + 1
        rows.append(
            [
                codes.get(plot_id, "—"), risk.risk_level.capitalize(), risk.risk_score,
                risk.confidence, risk.model_name, risk.model_version,
                risk.assessed_at.strftime("%Y-%m-%d") if risk.assessed_at else "—", risk.status,
            ]
        )
    return {
        "title": "Reporte de riesgos ambientales",
        "subtitle": f"{len(rows)} lotes con evaluación vigente",
        "kpis": [
            {"label": "Evaluados", "value": len(rows)},
            {"label": "Riesgo alto", "value": counts["alto"]},
            {"label": "Riesgo crítico", "value": counts["critico"]},
            {
                "label": "Puntaje promedio",
                "value": round(sum(r.risk_score for r in risks.values()) / len(risks), 2) if risks else 0,
            },
        ],
        "tables": [
            _table(
                "T1", "Evaluaciones de riesgo ambiental por lote",
                ["Lote", "Nivel", "Puntaje (0-100)", "Confianza", "Modelo", "Versión", "Evaluado", "Estado"],
                rows,
                unit="evaluaciones",
                interpretation=(
                    "El puntaje integra presión ambiental territorial, probabilidad de "
                    "inconsistencia y brecha documental. Todos los casos requieren revisión humana; "
                    "una alerta no acredita infracción ambiental."
                ),
            )
        ],
        "figures": [],
        "interpretation": (
            "Los niveles alto y crítico concentran los casos que deben priorizarse en la revisión "
            "humana y en la verificación documental en campo."
        ),
    }


def _report_alertas_ia(db: Session, filters: dict[str, Any]) -> dict[str, Any]:
    plots = _plot_scope(db, filters)
    by_id = {p.id: p for p in plots}
    stmt = select(Alert).where(Alert.plot_id.in_(list(by_id)))
    if filters.get("status"):
        stmt = stmt.where(Alert.status == filters["status"])
    alerts = db.execute(stmt.order_by(Alert.created_at.desc())).scalars().all()
    rows = [
        [
            by_id[a.plot_id].code if a.plot_id in by_id else "—", a.alert_type, a.severity,
            a.title, a.model_name or "—",
            round(a.score, 2) if a.score is not None else "—",
            a.created_at.strftime("%Y-%m-%d") if a.created_at else "—", a.status,
        ]
        for a in alerts
    ]
    return {
        "title": "Reporte de alertas generadas por IA",
        "subtitle": f"{len(alerts)} alertas",
        "kpis": [
            {"label": "Alertas", "value": len(alerts)},
            {"label": "Abiertas", "value": sum(1 for a in alerts if a.status in {"abierta", "en_revision"})},
            {"label": "Críticas", "value": sum(1 for a in alerts if a.severity == "critica")},
        ],
        "tables": [
            _table(
                "T1", "Alertas y su estado de revisión",
                ["Lote", "Tipo", "Severidad", "Título", "Modelo", "Puntaje", "Fecha", "Estado"],
                rows,
                unit="alertas",
                interpretation=(
                    "Cada alerta documenta la evidencia y el modelo que la originó. El estado "
                    "permite auditar si hubo revisión humana y su resultado."
                ),
            )
        ],
        "figures": [],
        "interpretation": (
            "Las alertas críticas abiertas indican casos pendientes de revisión; su acumulación "
            "sugiere reforzar la capacidad de verificación."
        ),
    }


def _report_inconsistencias(db: Session, filters: dict[str, Any]) -> dict[str, Any]:
    plots = _plot_scope(db, filters)
    frame = build_feature_frame(db, [p.id for p in plots]) if plots else None
    if frame is None or frame.empty:
        return {
            "title": "Reporte de inconsistencias detectadas",
            "subtitle": "Sin datos",
            "kpis": [], "tables": [], "figures": [],
            "interpretation": "No hay lotes en el alcance de los filtros.",
        }
    flags = rule_flags(frame)
    merged = frame[["plot_code", "declared_gps_km", "document_coverage", "sequence_violations"]].merge(
        flags, left_index=True, right_index=True
    )
    rows = []
    for _, row in merged.iterrows():
        active = [
            label for key, label in (
                ("falta_evento_obligatorio", "Evento obligatorio faltante"),
                ("documentacion_incompleta", "Documentación incompleta"),
                ("documento_invalido", "Documento inválido/vencido"),
                ("secuencia_invalida", "Secuencia inválida"),
                ("desvio_geografico", "Desvío geográfico"),
                ("eventos_sin_verificar", "Eventos sin verificar"),
                ("balance_cantidades", "Balance de cantidades"),
            ) if bool(row[key])
        ]
        if not active:
            continue
        rows.append(
            [
                row["plot_code"], round(float(row["declared_gps_km"]), 2),
                round(float(row["document_coverage"]), 2), int(row["sequence_violations"]),
                "; ".join(active), len(active),
            ]
        )
    rows.sort(key=lambda r: -r[-1])
    return {
        "title": "Reporte de inconsistencias detectadas",
        "subtitle": f"{len(rows)} lotes con al menos una inconsistencia",
        "kpis": [
            {"label": "Lotes con inconsistencias", "value": len(rows)},
            {"label": "Total de lotes", "value": len(merged)},
            {
                "label": "Tasa (%)",
                "value": round(len(rows) / len(merged) * 100, 1) if len(merged) else 0,
            },
        ],
        "tables": [
            _table(
                "T1", "Inconsistencias por lote (reglas de auditoría)",
                ["Lote", "Desvío GPS (km)", "Cobertura documental", "Violaciones de secuencia", "Reglas activadas", "Total"],
                rows,
                unit="lotes",
                interpretation=(
                    "Las reglas son deterministas y auditables. Una regla activada indica una señal "
                    "que debe verificarse; no constituye por sí sola una conclusión sobre el origen."
                ),
            )
        ],
        "figures": [],
        "interpretation": (
            "Los lotes con mayor número de reglas activadas son candidatos prioritarios para "
            "inspección documental y de campo."
        ),
    }


def _report_indicadores(db: Session, filters: dict[str, Any]) -> dict[str, Any]:
    data = build_dashboard(
        db,
        department=filters.get("department"),
        crop=filters.get("crop"),
        date_from=filters.get("date_from"),
        date_to=filters.get("date_to"),
    )
    kpis = data["kpis"]
    rows = [[key.replace("_", " ").capitalize(), value] for key, value in kpis.items()]
    return {
        "title": "Reporte de indicadores de gestión",
        "subtitle": "Indicadores consolidados del panel principal",
        "kpis": [
            {"label": "Productores", "value": kpis["producers"]},
            {"label": "Lotes", "value": kpis["plots"]},
            {"label": "Trazabilidad completa (%)", "value": kpis["traceability_rate"]},
            {"label": "Alertas abiertas", "value": kpis["alerts_open"]},
        ],
        "tables": [
            _table(
                "T1", "Indicadores de gestión",
                ["Indicador", "Valor"], rows, unit="indicadores",
                interpretation=(
                    "Los indicadores se recalculan con cada consulta y respetan los filtros "
                    "aplicados. Las tasas se expresan en porcentaje sobre el total del alcance."
                ),
            ),
            _table(
                "T2", "Distribución de riesgo por nivel",
                ["Nivel", "Lotes"],
                [[item["label"], item["count"]] for item in data["risk_distribution"]],
                unit="lotes",
                interpretation="Distribución de la última evaluación de riesgo de cada lote.",
            ),
        ],
        "figures": [],
        "interpretation": (
            "La lectura conjunta de trazabilidad, verificación y riesgo permite priorizar "
            "territorios y lotes para auditoría."
        ),
    }


def _report_geoespacial(db: Session, filters: dict[str, Any]) -> dict[str, Any]:
    plots = _plot_scope(db, filters)
    risks = _latest_risk_map(db, [p.id for p in plots])
    rows = [
        [
            p.code, p.crop, float(p.latitude), float(p.longitude), float(p.area_ha),
            p.farm_unit.department if p.farm_unit else "—",
            p.farm_unit.district if p.farm_unit else "—",
            RISK_LEVEL_LABELS.get(risks[p.id].risk_level, "Sin evaluar") if p.id in risks else "Sin evaluar",
            p.geometry_wkt[:40] + "…" if p.geometry_wkt else "—",
        ]
        for p in plots
    ]
    return {
        "title": "Reporte geoespacial",
        "subtitle": f"{len(plots)} lotes con coordenadas",
        "kpis": [
            {"label": "Lotes georreferenciados", "value": len(plots)},
            {"label": "Con polígono", "value": sum(1 for p in plots if p.geometry_wkt)},
            {"label": "Superficie total (ha)", "value": round(sum(float(p.area_ha) for p in plots), 2)},
        ],
        "tables": [
            _table(
                "T1", "Lotes y coordenadas (WGS84)",
                ["Lote", "Cultivo", "Latitud", "Longitud", "Área (ha)", "Departamento", "Distrito", "Riesgo", "Geometría"],
                rows,
                unit="lotes",
                interpretation=(
                    "Coordenadas en WGS84 (EPSG:4326). El polígono se almacena en WKT; si PostGIS "
                    "está disponible se materializa como columna geography con índice GiST."
                ),
            )
        ],
        "figures": [],
        "interpretation": (
            "La distribución espacial permite identificar concentraciones de lotes en zonas con "
            "pérdida de cobertura forestal o próximas a áreas protegidas."
        ),
    }


def _report_auditoria(db: Session, filters: dict[str, Any]) -> dict[str, Any]:
    stmt = select(AuditLog).order_by(AuditLog.id.desc()).limit(500)
    if filters.get("module"):
        stmt = stmt.where(AuditLog.module == filters["module"])
    logs = db.execute(stmt).scalars().all()
    rows = [
        [
            log.occurred_at.strftime("%Y-%m-%d %H:%M:%S") if log.occurred_at else "—",
            log.user_email or "anónimo", log.module, log.action, log.operation_type,
            log.entity or "—", log.entity_id or "—", log.ip_address or "—", log.result,
        ]
        for log in logs
    ]
    return {
        "title": "Reporte de auditoría y actividad de usuarios",
        "subtitle": f"{len(logs)} registros más recientes",
        "kpis": [
            {"label": "Registros", "value": len(logs)},
            {"label": "Fallidos", "value": sum(1 for log in logs if log.result != "exito")},
            {"label": "Usuarios distintos", "value": len({log.user_email for log in logs if log.user_email})},
        ],
        "tables": [
            _table(
                "T1", "Bitácora de auditoría",
                ["Fecha", "Usuario", "Módulo", "Acción", "Operación", "Entidad", "ID", "IP", "Resultado"],
                rows,
                unit="registros",
                interpretation=(
                    "Cada registro incluye el hash del registro anterior; alterar un registro rompe "
                    "la cadena y se detecta con la verificación de integridad."
                ),
            )
        ],
        "figures": [],
        "interpretation": (
            "La bitácora permite reconstruir accesos y operaciones. Los resultados fallidos "
            "concentrados en un usuario sugieren revisar credenciales o permisos."
        ),
    }


def _report_comparativo(db: Session, filters: dict[str, Any]) -> dict[str, Any]:
    period_a = filters.get("period_a") or "2023-01-01"
    period_b = filters.get("period_b") or "2024-01-01"
    pa = date.fromisoformat(period_a) if isinstance(period_a, str) else period_a
    pb = date.fromisoformat(period_b) if isinstance(period_b, str) else period_b

    def window(start: date, months: int = 12) -> tuple[date, date]:
        end = date(start.year + (start.month - 1 + months) // 12, (start.month - 1 + months) % 12 + 1, 1)
        return start, end

    def stats(start: date, end: date) -> dict[str, Any]:
        events = db.execute(
            select(func.count(ChainEvent.id)).where(
                ChainEvent.event_date >= start, ChainEvent.event_date < end
            )
        ).scalar_one()
        risks = db.execute(
            select(func.count(RiskAssessment.id)).where(
                RiskAssessment.assessed_at >= start, RiskAssessment.assessed_at < end
            )
        ).scalar_one()
        alerts = db.execute(
            select(func.count(Alert.id)).where(Alert.created_at >= start, Alert.created_at < end)
        ).scalar_one()
        docs = db.execute(
            select(func.count(Document.id)).where(
                Document.created_at >= start, Document.created_at < end
            )
        ).scalar_one()
        high = db.execute(
            select(func.count(RiskAssessment.id)).where(
                RiskAssessment.assessed_at >= start,
                RiskAssessment.assessed_at < end,
                RiskAssessment.risk_level.in_(["alto", "critico"]),
            )
        ).scalar_one()
        return {"eventos": events, "evaluaciones": risks, "alertas": alerts, "documentos": docs, "riesgo_alto": high}

    a_start, a_end = window(pa)
    b_start, b_end = window(pb)
    stats_a, stats_b = stats(a_start, a_end), stats(b_start, b_end)
    rows = []
    for key in stats_a:
        va, vb = stats_a[key], stats_b[key]
        variation = round((vb - va) / va * 100, 1) if va else None
        rows.append([key.capitalize(), va, vb, variation if variation is not None else "—"])
    return {
        "title": "Reporte comparativo por periodos",
        "subtitle": f"{a_start} → {a_end} frente a {b_start} → {b_end}",
        "kpis": [
            {"label": "Periodo A", "value": f"{a_start} / {a_end}"},
            {"label": "Periodo B", "value": f"{b_start} / {b_end}"},
            {"label": "Variación de alertas (%)", "value": rows[2][3]},
        ],
        "tables": [
            _table(
                "T1", "Comparación de indicadores entre periodos",
                ["Indicador", "Periodo A", "Periodo B", "Variación (%)"],
                rows,
                unit="comparación",
                interpretation=(
                    "La variación se calcula sobre el periodo A. Una variación porcentual alta en "
                    "riesgo alto merece revisión de causas; el reporte no atribuye causalidad."
                ),
            )
        ],
        "figures": [],
        "interpretation": (
            "El comparativo permite observar tendencia de actividad y de riesgo entre periodos, "
            "con el alcance y las limitaciones de los datos declarados."
        ),
    }


def _report_ejecutivo(db: Session, filters: dict[str, Any]) -> dict[str, Any]:
    data = build_dashboard(
        db,
        department=filters.get("department"),
        crop=filters.get("crop"),
        date_from=filters.get("date_from"),
        date_to=filters.get("date_to"),
    )
    kpis = data["kpis"]
    summary_rows = [
        ["Productores registrados", kpis["producers"]],
        ["Unidades productivas", kpis["farm_units"]],
        ["Lotes registrados", kpis["plots"]],
        ["Lotes con trazabilidad completa", kpis["plots_complete"]],
        ["Lotes con trazabilidad incompleta", kpis["plots_incomplete"]],
        ["Tasa de trazabilidad (%)", kpis["traceability_rate"]],
        ["Registros verificados (%)", kpis["verified_records_rate"]],
        ["Eventos de la cadena", kpis["events"]],
        ["Lotes con riesgo alto o crítico", kpis["high_risk_plots"]],
        ["Evaluaciones pendientes de revisión", kpis["pending_review"]],
        ["Alertas abiertas", kpis["alerts_open"]],
    ]
    figures = []
    comparison = settings.figures_dir / "model_comparison.png"
    if comparison.exists():
        figures.append(
            {
                "id": "F1",
                "title": "Comparación de métricas de los cinco modelos de IA",
                "path": str(comparison),
                "source": "Entrenamiento SYMOS sobre datos demostrativos",
                "interpretation": (
                    "Las métricas provienen de etiquetas sintéticas; su valor es metodológico y "
                    "no constituye evidencia sobre datos reales."
                ),
            }
        )
    return {
        "title": "Reporte ejecutivo de gestión",
        "subtitle": "Síntesis para la toma de decisiones",
        "kpis": [
            {"label": "Productores", "value": kpis["producers"]},
            {"label": "Lotes", "value": kpis["plots"]},
            {"label": "Trazabilidad (%)", "value": kpis["traceability_rate"]},
            {"label": "Riesgo alto/crítico", "value": kpis["high_risk_plots"]},
            {"label": "Alertas abiertas", "value": kpis["alerts_open"]},
        ],
        "tables": [
            _table(
                "T1", "Indicadores ejecutivos",
                ["Indicador", "Valor"], summary_rows, unit="indicadores",
                interpretation=(
                    "Los indicadores resumen el estado de la plataforma en el alcance de los filtros "
                    "aplicados y son la base del seguimiento gerencial."
                ),
            )
        ],
        "figures": figures,
        "interpretation": (
            "La combinación de brechas de trazabilidad y riesgo ambiental alto define las "
            "prioridades operativas. El reporte no certifica origen ni acredita infracciones: "
            "toda alerta requiere revisión humana documentada."
        ),
    }


# ---------------------------------------------------------------------------
# Renderizadores
# ---------------------------------------------------------------------------
def render_pdf(payload: dict[str, Any], target: Path) -> Path:
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle("Cover", parent=styles["Title"], fontSize=26, leading=30,
                              textColor=colors.HexColor("#1a3d2b"), alignment=TA_CENTER))
    styles.add(ParagraphStyle("Sub", parent=styles["Normal"], fontSize=11, textColor=colors.HexColor("#4a5568"),
                              alignment=TA_CENTER))
    styles.add(ParagraphStyle("H2", parent=styles["Heading2"], fontSize=13,
                              textColor=colors.HexColor("#1a3d2b"), spaceBefore=14, spaceAfter=6))
    styles.add(ParagraphStyle("Body2", parent=styles["Normal"], fontSize=9, leading=13, alignment=TA_JUSTIFY))
    styles.add(ParagraphStyle("Small", parent=styles["Normal"], fontSize=7.5, leading=10,
                              textColor=colors.HexColor("#4a5568")))
    styles.add(ParagraphStyle("Cell", parent=styles["Normal"], fontSize=6.8, leading=8.4))
    styles.add(ParagraphStyle("CellHead", parent=styles["Normal"], fontSize=6.8, leading=8.4,
                              textColor=colors.white, fontName="Helvetica-Bold"))

    doc = SimpleDocTemplate(
        str(target), pagesize=A4,
        leftMargin=1.8 * cm, rightMargin=1.8 * cm, topMargin=1.6 * cm, bottomMargin=1.6 * cm,
        title=payload["title"], author="SYMOS",
    )
    story: list[Any] = []

    story.append(Spacer(1, 3.5 * cm))
    story.append(Paragraph("SYMOS", styles["Cover"]))
    story.append(Paragraph("Plataforma Inteligente de Trazabilidad Agroproductiva<br/>y Evaluación de Riesgos Ambientales", styles["Sub"]))
    story.append(Spacer(1, 1.2 * cm))
    story.append(Paragraph(payload["title"], styles["H2"]))
    story.append(Paragraph(payload["subtitle"], styles["Sub"]))
    story.append(Spacer(1, 0.6 * cm))
    meta = [
        ["Tipo de reporte", payload["report_label"]],
        ["Fecha de generación", payload["generated_at"].strftime("%Y-%m-%d %H:%M UTC")],
        ["Filtros aplicados", payload["filters_text"]],
        ["Carácter de los datos", "Datos semilla de demostración (sintéticos)"],
    ]
    table = Table([[Paragraph(f"<b>{k}</b>", styles["Cell"]), Paragraph(str(v), styles["Cell"])] for k, v in meta],
                  colWidths=[4.6 * cm, 11 * cm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#e6f0e9")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#a0aec0")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(table)
    story.append(PageBreak())

    if payload["kpis"]:
        story.append(Paragraph("1. Indicadores principales", styles["H2"]))
        kpi_rows = [[Paragraph(f"<b>{k['label']}</b>", styles["Cell"]), Paragraph(str(k["value"]), styles["Cell"])]
                    for k in payload["kpis"]]
        kpi_table = Table(kpi_rows, colWidths=[9 * cm, 6.6 * cm])
        kpi_table.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e0")),
            ("BACKGROUND", (1, 0), (1, -1), colors.HexColor("#f0f7f2")),
        ]))
        story.append(kpi_table)

    section = 2
    for table_spec in payload["tables"]:
        story.append(Paragraph(f"{section}. Tabla {table_spec['id']}. {table_spec['title']}", styles["H2"]))
        rows = [[Paragraph(f"<b>{c}</b>", styles["CellHead"]) for c in table_spec["columns"]]]
        for row in table_spec["rows"]:
            rows.append([Paragraph(str(cell), styles["Cell"]) for cell in row])
        widths = None
        ncols = len(table_spec["columns"])
        available = 17.4 * cm
        widths = [available / ncols] * ncols
        body = Table(rows, colWidths=widths, repeatRows=1)
        body.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2d6a4f")),
            ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e0")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f7fafc")]),
            ("LEFTPADDING", (0, 0), (-1, -1), 3),
            ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ]))
        story.append(body)
        story.append(Spacer(1, 0.15 * cm))
        story.append(Paragraph(f"Unidad: {table_spec['unit']} · Fuente: {table_spec['source']}", styles["Small"]))
        if table_spec["interpretation"]:
            story.append(Paragraph(f"<b>Interpretación.</b> {table_spec['interpretation']}", styles["Body2"]))
        section += 1

    for figure in payload["figures"]:
        path = Path(figure["path"])
        if not path.exists():
            continue
        story.append(Paragraph(f"{section}. Figura {figure['id']}. {figure['title']}", styles["H2"]))
        img = Image(str(path))
        max_width = 16.5 * cm
        ratio = min(1.0, max_width / img.imageWidth)
        img.drawWidth = img.imageWidth * ratio
        img.drawHeight = img.imageHeight * ratio
        story.append(img)
        story.append(Paragraph(f"Fuente: {figure['source']}", styles["Small"]))
        story.append(Paragraph(f"<b>Interpretación.</b> {figure['interpretation']}", styles["Body2"]))
        section += 1

    story.append(Paragraph(f"{section}. Interpretación general", styles["H2"]))
    story.append(Paragraph(payload["interpretation"], styles["Body2"]))
    story.append(Spacer(1, 0.4 * cm))
    story.append(Paragraph("Fuentes de información", styles["H2"]))
    for source in payload["sources"]:
        story.append(Paragraph(f"• {source}", styles["Body2"]))
    story.append(Spacer(1, 0.3 * cm))
    story.append(Paragraph(payload["disclaimer"], styles["Small"]))

    def _footer(canvas, doc_obj):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#718096"))
        canvas.drawString(1.8 * cm, 1.0 * cm, "SYMOS · Documento demostrativo")
        canvas.drawRightString(A4[0] - 1.8 * cm, 1.0 * cm, f"Página {doc_obj.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return target


def render_docx(payload: dict[str, Any], target: Path) -> Path:
    from docx import Document as DocxDocument
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt, RGBColor

    document = DocxDocument()
    document.add_heading("SYMOS", level=0)
    subtitle = document.add_paragraph("Plataforma Inteligente de Trazabilidad Agroproductiva y Evaluación de Riesgos Ambientales")
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER

    document.add_heading(payload["title"], level=1)
    meta = document.add_paragraph()
    meta.add_run("Tipo de reporte: ").bold = True
    meta.add_run(f"{payload['report_label']}\n")
    meta.add_run("Fecha de generación: ").bold = True
    meta.add_run(f"{payload['generated_at'].strftime('%Y-%m-%d %H:%M UTC')}\n")
    meta.add_run("Filtros aplicados: ").bold = True
    meta.add_run(f"{payload['filters_text']}\n")
    meta.add_run("Carácter de los datos: ").bold = True
    meta.add_run("Datos semilla de demostración (sintéticos)")

    if payload["kpis"]:
        document.add_heading("1. Indicadores principales", level=2)
        table = document.add_table(rows=1, cols=2)
        table.style = "Light Grid Accent 1"
        table.rows[0].cells[0].text = "Indicador"
        table.rows[0].cells[1].text = "Valor"
        for item in payload["kpis"]:
            cells = table.add_row().cells
            cells[0].text = item["label"]
            cells[1].text = str(item["value"])

    section = 2
    for table_spec in payload["tables"]:
        document.add_heading(f"{section}. Tabla {table_spec['id']}. {table_spec['title']}", level=2)
        table = document.add_table(rows=1, cols=len(table_spec["columns"]))
        table.style = "Light Grid Accent 1"
        for index, column in enumerate(table_spec["columns"]):
            cell = table.rows[0].cells[index]
            cell.text = column
            for run in cell.paragraphs[0].runs:
                run.bold = True
                run.font.size = Pt(8)
        for row in table_spec["rows"]:
            cells = table.add_row().cells
            for index, value in enumerate(row):
                cells[index].text = str(value)
                for paragraph in cells[index].paragraphs:
                    for run in paragraph.runs:
                        run.font.size = Pt(8)
        note = document.add_paragraph(f"Unidad: {table_spec['unit']} · Fuente: {table_spec['source']}")
        note.runs[0].font.size = Pt(7.5)
        note.runs[0].font.color.rgb = RGBColor(0x4A, 0x55, 0x68)
        if table_spec["interpretation"]:
            paragraph = document.add_paragraph()
            paragraph.add_run("Interpretación. ").bold = True
            paragraph.add_run(table_spec["interpretation"])
        section += 1

    for figure in payload["figures"]:
        path = Path(figure["path"])
        if not path.exists():
            continue
        document.add_heading(f"{section}. Figura {figure['id']}. {figure['title']}", level=2)
        document.add_picture(str(path))
        note = document.add_paragraph(f"Fuente: {figure['source']}")
        note.runs[0].font.size = Pt(7.5)
        paragraph = document.add_paragraph()
        paragraph.add_run("Interpretación. ").bold = True
        paragraph.add_run(figure["interpretation"])
        section += 1

    document.add_heading(f"{section}. Interpretación general", level=2)
    document.add_paragraph(payload["interpretation"])
    document.add_heading("Fuentes de información", level=2)
    for source in payload["sources"]:
        document.add_paragraph(source, style="List Bullet")
    disclaimer = document.add_paragraph(payload["disclaimer"])
    disclaimer.runs[0].font.size = Pt(7.5)
    disclaimer.runs[0].italic = True

    document.save(str(target))
    return target


def render_xlsx(payload: dict[str, Any], target: Path) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    workbook = Workbook()
    cover = workbook.active
    cover.title = "Portada"
    cover["A1"] = "SYMOS"
    cover["A1"].font = Font(size=22, bold=True, color="1A3D2B")
    cover["A2"] = "Plataforma Inteligente de Trazabilidad Agroproductiva y Evaluación de Riesgos Ambientales"
    cover["A4"] = payload["title"]
    cover["A4"].font = Font(size=14, bold=True)
    rows = [
        ("Tipo de reporte", payload["report_label"]),
        ("Fecha de generación", payload["generated_at"].strftime("%Y-%m-%d %H:%M UTC")),
        ("Filtros aplicados", payload["filters_text"]),
        ("Carácter de los datos", "Datos semilla de demostración (sintéticos)"),
        ("Advertencia", payload["disclaimer"]),
    ]
    row_index = 6
    for key, value in rows:
        cover.cell(row=row_index, column=1, value=key).font = Font(bold=True)
        cover.cell(row=row_index, column=2, value=value).alignment = Alignment(wrap_text=True, vertical="top")
        row_index += 1
    cover.column_dimensions["A"].width = 26
    cover.column_dimensions["B"].width = 95

    if payload["kpis"]:
        sheet = workbook.create_sheet("Indicadores")
        sheet.append(["Indicador", "Valor"])
        for item in payload["kpis"]:
            sheet.append([item["label"], item["value"]])
        _style_sheet(sheet, 2)

    for index, table_spec in enumerate(payload["tables"], start=1):
        title = f"T{index}"
        sheet = workbook.create_sheet(title[:31])
        sheet.append([f"Tabla {table_spec['id']}. {table_spec['title']}"])
        sheet["A1"].font = Font(bold=True, size=12, color="1A3D2B")
        sheet.append([])
        sheet.append(table_spec["columns"])
        for row in table_spec["rows"]:
            sheet.append([_to_number(cell) for cell in row])
        header_row = 3
        for column in range(1, len(table_spec["columns"]) + 1):
            cell = sheet.cell(row=header_row, column=column)
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="2D6A4F")
            cell.alignment = Alignment(wrap_text=True, vertical="center")
        sheet.append([])
        sheet.append([f"Unidad: {table_spec['unit']} · Fuente: {table_spec['source']}"])
        last = sheet.max_row
        sheet.cell(row=last, column=1).font = Font(size=8, italic=True)
        if table_spec["interpretation"]:
            sheet.append([f"Interpretación: {table_spec['interpretation']}"])
            sheet.cell(row=sheet.max_row, column=1).font = Font(size=8, italic=True)
        sheet.freeze_panes = f"A{header_row + 1}"
        _autosize(sheet)

    conclusion = workbook.create_sheet("Interpretación")
    conclusion["A1"] = "Interpretación general"
    conclusion["A1"].font = Font(bold=True, size=13)
    conclusion["A2"] = payload["interpretation"]
    conclusion["A2"].alignment = Alignment(wrap_text=True, vertical="top")
    conclusion["A4"] = "Fuentes de información"
    conclusion["A4"].font = Font(bold=True)
    for index, source in enumerate(payload["sources"], start=5):
        conclusion.cell(row=index, column=1, value=f"• {source}")
    conclusion.column_dimensions["A"].width = 110

    workbook.save(str(target))
    return target


def _to_number(cell: str) -> Any:
    text = str(cell).replace(" ", "")
    try:
        if "." in text:
            return float(text)
        return int(text)
    except ValueError:
        return cell


def _style_sheet(sheet, header_row: int) -> None:
    from openpyxl.styles import Alignment, Font, PatternFill

    for column in range(1, sheet.max_column + 1):
        cell = sheet.cell(row=header_row, column=column)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="2D6A4F")
        cell.alignment = Alignment(wrap_text=True)
    _autosize(sheet)


def _autosize(sheet) -> None:
    from openpyxl.utils import get_column_letter

    for column_cells in sheet.columns:
        length = 0
        letter = get_column_letter(column_cells[0].column)
        for cell in column_cells:
            value = str(cell.value) if cell.value is not None else ""
            length = max(length, min(len(value), 60))
        sheet.column_dimensions[letter].width = max(10, length + 2)


def generate(db: Session, kind: str, fmt: str, filters: dict[str, Any], title: str | None = None) -> tuple[Path, dict]:
    payload = build_report(db, kind, filters)
    if title:
        payload["title"] = title
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    filename = f"{kind}-{stamp}.{fmt}"
    target = settings.reports_dir / filename
    settings.reports_dir.mkdir(parents=True, exist_ok=True)
    if fmt == "pdf":
        render_pdf(payload, target)
    elif fmt == "docx":
        render_docx(payload, target)
    elif fmt == "xlsx":
        render_xlsx(payload, target)
    else:
        raise ValueError(f"Formato no soportado: {fmt}")
    return target, payload
