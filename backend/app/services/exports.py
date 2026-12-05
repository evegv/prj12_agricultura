"""Exportación individual de tablas a Excel (sección 7 del prompt maestro).

Reutiliza los constructores de los reportes: la tabla exportada es exactamente la
misma que se muestra en pantalla y en el reporte, con numeración, unidad, fuente
e interpretación.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.reports import REPORT_TYPES, build_report, render_xlsx

#: Reportes cuyas tablas se pueden exportar individualmente.
EXPORTABLE: dict[str, str] = {
    "productores": "Productores",
    "unidades_lotes": "Unidades productivas y lotes",
    "trazabilidad_lote": "Trazabilidad por lote",
    "eventos": "Eventos de la cadena productiva",
    "riesgos": "Evaluaciones de riesgo ambiental",
    "alertas_ia": "Alertas generadas por IA",
    "inconsistencias": "Inconsistencias detectadas",
    "indicadores": "Indicadores de gestión",
    "geoespacial": "Lotes georreferenciados",
    "auditoria": "Bitácora de auditoría",
}


def export_tables(
    db: Session,
    kind: str,
    filters: dict[str, Any] | None = None,
    table_id: str | None = None,
    title_suffix: str = "Exportación de tabla",
) -> tuple[Path, dict[str, Any]]:
    """Genera un XLSX con una tabla (o todas las del reporte) y devuelve su ruta."""
    if kind not in EXPORTABLE:
        raise ValueError(f"Conjunto de datos no exportable: {kind}")

    payload = build_report(db, kind, filters or {})
    tables = payload["tables"]
    if table_id:
        tables = [table for table in tables if table["id"] == table_id]
        if not tables:
            raise ValueError(f"La tabla {table_id} no existe en {kind}")

    export_payload = {
        **payload,
        "title": f"{payload['title']} — {title_suffix}",
        "report_label": f"{REPORT_TYPES[kind]['label']} · exportación XLSX",
        "kpis": [],
        "tables": tables,
        "figures": [],
        "generated_at": datetime.now(timezone.utc),
    }

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    settings.reports_dir.mkdir(parents=True, exist_ok=True)
    suffix = f"-{table_id}" if table_id else ""
    target = settings.reports_dir / f"tabla-{kind}{suffix}-{stamp}.xlsx"
    render_xlsx(export_payload, target)
    return target, export_payload


def export_catalog() -> list[dict[str, str]]:
    return [
        {"code": code, "label": label, "report": REPORT_TYPES[code]["label"]}
        for code, label in EXPORTABLE.items()
    ]
