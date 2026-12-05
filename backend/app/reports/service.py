"""Servicio de generación de reportes de la Fase 5.

Orquesta el ciclo completo: plantar plantillas, integrar resultados, construir tablas y
figuras, generar interpretaciones, exportar PDF/Word/Excel y conservar versiones e historial.

Un reporte generado no se sobrescribe: cada regeneración crea una versión nueva y conserva
los archivos anteriores.
"""
from __future__ import annotations

import hashlib
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import User
from app.models_rpt import (
    REPORT_TYPES,
    RptConfig,
    RptExport,
    RptFile,
    RptFigure,
    RptInterpretation,
    RptReport,
    RptSection,
    RptTable,
    RptTemplate,
    RptUser,
    RptVersion,
)
from app.reports import docx_report, figures as figures_module, interpretations as interp, integrator, pdf_report, tables as tables_module, xlsx_report

TYPE_LABELS = {
    "tecnico": "Informe técnico",
    "estadistico": "Informe estadístico",
    "cientifico": "Informe científico",
    "evaluacion": "Informe de evaluación de modelos",
    "explicabilidad": "Informe de explicabilidad",
    "ejecutivo": "Informe ejecutivo",
}

TEMPLATES: list[dict] = [
    {
        "code": "TPL-TECNICO", "name": "Informe técnico", "report_type": "tecnico",
        "description": "Resultados operativos, tablas, gráficos, hallazgos y recomendaciones.",
        "sections": ["resumen", "objetivos", "dataset", "metodologia", "descriptivos", "entrenamiento",
                     "evaluacion", "limitaciones", "conclusiones", "recomendaciones"],
    },
    {
        "code": "TPL-ESTADISTICO", "name": "Informe estadístico", "report_type": "estadistico",
        "description": "Metodología, descriptiva, inferencia, tablas y figuras.",
        "sections": ["resumen", "metodologia", "descriptivos", "entrenamiento", "evaluacion",
                     "estadistica", "limitaciones", "conclusiones"],
    },
    {
        "code": "TPL-CIENTIFICO", "name": "Informe científico", "report_type": "cientifico",
        "description": "Estructura de artículo: introducción, métodos, resultados, discusión y referencias.",
        "sections": ["resumen", "introduccion", "objetivos", "dataset", "metodologia", "descriptivos",
                     "entrenamiento", "evaluacion", "estadistica", "explicabilidad", "discusion",
                     "limitaciones", "conclusiones", "recomendaciones", "referencias", "anexos"],
    },
    {
        "code": "TPL-EVALUACION", "name": "Informe de evaluación de modelos", "report_type": "evaluacion",
        "description": "Modelos, métricas, matrices, ROC y PR, pruebas estadísticas y selección.",
        "sections": ["resumen", "metodologia", "evaluacion", "estadistica", "limitaciones",
                     "conclusiones", "recomendaciones"],
    },
    {
        "code": "TPL-EXPLICABILIDAD", "name": "Informe de explicabilidad", "report_type": "explicabilidad",
        "description": "Grad-CAM++, atención, máscaras, comparaciones e interpretación visual.",
        "sections": ["resumen", "metodologia", "explicabilidad", "discusion", "limitaciones",
                     "conclusiones", "anexos"],
    },
    {
        "code": "TPL-EJECUTIVO", "name": "Informe ejecutivo", "report_type": "ejecutivo",
        "description": "Resumen de hallazgos, indicadores principales y recomendaciones.",
        "sections": ["resumen", "objetivos", "descriptivos", "evaluacion", "limitaciones",
                     "conclusiones", "recomendaciones"],
    },
]

TABLE_SECTION = {
    "T01": "dataset", "T02": "descriptivos", "T03": "descriptivos", "T04": "descriptivos",
    "T05": "descriptivos", "T06": "descriptivos",
    "T07": "entrenamiento", "T08": "entrenamiento", "T09": "entrenamiento", "T10": "entrenamiento",
    "T11": "entrenamiento",
    "T12": "evaluacion", "T13": "evaluacion", "T14": "evaluacion", "T17": "evaluacion",
    "T15": "estadistica", "T16": "estadistica",
    "T18": "explicabilidad", "T19": "explicabilidad", "T20": "explicabilidad",
    "T21": "explicabilidad", "T22": "explicabilidad",
}

FIGURE_SECTION = {
    "F01": "descriptivos", "F02": "descriptivos", "F03": "descriptivos",
    "F04": "entrenamiento", "F05": "entrenamiento", "F06": "entrenamiento", "F07": "entrenamiento",
    "F08": "evaluacion", "F09": "evaluacion", "F10": "evaluacion", "F13": "evaluacion",
    "F11": "estadistica", "F12": "estadistica",
    "F14": "explicabilidad", "F15": "explicabilidad", "F16": "explicabilidad",
}

FALLBACK = ["evaluacion", "descriptivos", "entrenamiento", "estadistica", "explicabilidad", "resumen",
            "metodologia", "discusion", "anexos", "conclusiones"]


# ---------------------------------------------------------------------------
# Plantillas
# ---------------------------------------------------------------------------
def seed_templates(db: Session, user: User | None = None) -> int:
    created = 0
    for template in TEMPLATES:
        exists = db.execute(select(RptTemplate).where(RptTemplate.code == template["code"])).scalars().first()
        if exists:
            continue
        db.add(
            RptTemplate(
                code=template["code"],
                name=template["name"],
                report_type=template["report_type"],
                description=template["description"],
                sections=template["sections"],
                default_config={"figure_dpi": 600, "figure_formats": ["png", "tiff", "svg", "pdf"],
                                "page_orientation": "vertical", "style": "institucional"},
                is_system=True,
                created_by=user.id if user else None,
            )
        )
        created += 1
    if created:
        db.commit()
    return created


def list_templates(db: Session) -> list[dict]:
    rows = db.execute(select(RptTemplate).order_by(RptTemplate.id)).scalars().all()
    return [
        {
            "id": row.id,
            "code": row.code,
            "name": row.name,
            "report_type": row.report_type,
            "type_label": TYPE_LABELS.get(row.report_type, row.report_type),
            "description": row.description,
            "sections": row.sections,
            "default_config": row.default_config,
        }
        for row in rows
    ]


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
def _next_code(db: Session) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    base = f"RPT-{stamp}"
    candidate = base
    index = 1
    while db.execute(select(RptReport.id).where(RptReport.code == candidate)).scalar_one_or_none():
        index += 1
        candidate = f"{base}-{index}"
    return candidate


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _resolve_section(preferred: str, available: list[str]) -> str:
    if preferred in available:
        return preferred
    for candidate in FALLBACK:
        if candidate in available:
            return candidate
    return available[-1] if available else "resumen"


# ---------------------------------------------------------------------------
# Creación
# ---------------------------------------------------------------------------
def create_report(db: Session, payload: dict, user: User) -> dict:
    seed_templates(db, user)
    report_type = payload.get("report_type") or "tecnico"
    if report_type not in REPORT_TYPES:
        raise HTTPException(status_code=400, detail="Tipo de informe no válido")
    phases = sorted({int(value) for value in payload.get("phases") or [1, 2, 3, 4]})
    if not phases:
        raise HTTPException(status_code=400, detail="Seleccione al menos una fase")
    template = None
    if payload.get("template_id"):
        template = db.get(RptTemplate, int(payload["template_id"]))
    if template is None:
        template = db.execute(
            select(RptTemplate).where(RptTemplate.report_type == report_type)
        ).scalars().first()

    dpi = int(payload.get("figure_dpi") or 600)
    formats = payload.get("figure_formats") or ["png", "tiff", "svg", "pdf"]
    formats = [fmt for fmt in formats if fmt in {"png", "tiff", "svg", "pdf"}] or ["png"]
    config = RptConfig(
        name=payload.get("title") or f"{TYPE_LABELS[report_type]} · SYMOS",
        template_id=template.id if template else None,
        phases=phases,
        experiment_ids=payload.get("experiment_ids") or [],
        dataset_ids=payload.get("dataset_ids") or [],
        evaluation_run_ids=payload.get("evaluation_run_ids") or [],
        metrics=payload.get("metrics") or [],
        categories=payload.get("categories") or [],
        figure_dpi=dpi,
        figure_formats=formats,
        page_orientation=payload.get("page_orientation") or "vertical",
        font_family=payload.get("font_family") or "Helvetica",
        font_size=int(payload.get("font_size") or 10),
        margins_mm=float(payload.get("margins_mm") or 20),
        style=payload.get("style") or "institucional",
        include_xai=bool(payload.get("include_xai", True)),
        include_raw_data=bool(payload.get("include_raw_data", False)),
        logo_path=payload.get("logo_path") or "",
        author=payload.get("author") or "",
        institution=payload.get("institution") or "",
        created_by=user.id,
    )
    db.add(config)
    db.flush()

    code = _next_code(db)
    report = RptReport(
        code=code,
        title=payload.get("title") or f"{TYPE_LABELS[report_type]} de resultados PRJ-12",
        report_type=report_type,
        template_id=template.id if template else None,
        config_id=config.id,
        status="generando",
        version=1,
        phases=phases,
        created_by=user.id,
        output_dir=str(Path(settings.static_dir) / "fase5" / code),
    )
    db.add(report)
    db.flush()
    db.add(RptUser(report_id=report.id, user_id=user.id, role="autor"))

    context = integrator.build_context(
        db,
        phases,
        experiment_ids=payload.get("experiment_ids") or None,
        dataset_ids=payload.get("dataset_ids") or None,
        evaluation_run_ids=payload.get("evaluation_run_ids") or None,
    )
    if not context["integrity"]["ok"]:
        report.status = "error"
        report.error_message = "; ".join(
            f"{check['code']}: {check['detail']}" for check in context["integrity"]["checks"] if check["blocking"]
        )
        report.integrity = context["integrity"]
        db.commit()
        raise HTTPException(
            status_code=400,
            detail=(
                "El informe no puede generarse: "
                + report.error_message
                + ". No se generan conclusiones con datos insuficientes."
            ),
        )

    output_dir = Path(report.output_dir)
    figures_dir = output_dir / "figuras"
    payload_report = _compose(
        db, report, config, context, template, figures_dir, phases, dpi, formats,
        include_tables=payload.get("include_tables") or None,
        include_figures=payload.get("include_figures") or None,
        edited_sections=payload.get("edited_sections") or {},
        edited_interpretations=payload.get("edited_interpretations") or {},
    )
    _persist(db, report, payload_report)
    _export(db, report, payload_report, output_dir, formats_docs=payload.get("document_formats") or ["pdf", "docx", "xlsx"])
    report.status = "revision"
    report.generated_at = datetime.now(timezone.utc)
    db.commit()
    return detail(db, report.id)


def _compose(db: Session, report: RptReport, config: RptConfig, context: dict, template,
             figures_dir: Path, phases: list[int], dpi: int, formats: list[str],
             include_tables: list[str] | None = None,
             include_figures: list[str] | None = None,
             edited_sections: dict | None = None,
             edited_interpretations: dict | None = None) -> dict:
    sections = interp.sections(context, [], [], report.report_type)
    available = [section["code"] for section in sections]
    table_list = tables_module.build(context, phases, include_tables)
    for table in table_list:
        table["section"] = _resolve_section(TABLE_SECTION.get(table["code"], "resultados"), available)
        table["interpretation"] = interp.interpret_table(table)["text"]
    figure_list = figures_module.build(context, phases, figures_dir, formats, include_figures, dpi)
    for figure in figure_list:
        figure["section"] = _resolve_section(FIGURE_SECTION.get(figure["code"], "resultados"), available)
        figure["interpretation"] = interp.interpret_figure(figure)["text"]

    interpretations = []
    for table in table_list:
        payload = interp.interpret_table(table)
        payload["section"] = table["section"]
        interpretations.append(payload)
    for figure in figure_list:
        payload = interp.interpret_figure(figure)
        payload["section"] = figure["section"]
        interpretations.append(payload)
    interpretations.extend(interp.conclusions(context, table_list, figure_list))

    if edited_interpretations:
        for item in interpretations:
            key = item["target_code"]
            if key in edited_interpretations:
                item["text"] = edited_interpretations[key]
                item["review_status"] = "editada"

    # Cuerpo de las secciones: narrativa + referencia cruzada a tablas y figuras
    for section in sections:
        tables_here = [table["number"] for table in table_list if table["section"] == section["code"]]
        figures_here = [figure["number"] for figure in figure_list if figure["section"] == section["code"]]
        references = []
        if tables_here:
            references.append("tabla" + ("s " if len(tables_here) > 1 else " ") + ", ".join(f"T{n}" if False else str(n) for n in tables_here))
        if figures_here:
            references.append("figura" + ("s " if len(figures_here) > 1 else " ") + ", ".join(str(n) for n in figures_here))
        if references:
            section["body"] = (section["body"] + " " if section["body"] else "") + (
                "Los resultados de esta sección se presentan en " + " y ".join(references) + "."
            )
        if edited_sections and section["code"] in edited_sections:
            section["body_edited"] = edited_sections[section["code"]]

    return {
        "code": report.code,
        "title": report.title,
        "subtitle": "Trazabilidad digital y evaluación de riesgos ambientales en cadenas agroproductivas",
        "type_label": TYPE_LABELS.get(report.report_type, report.report_type),
        "version": report.version,
        "phases": phases,
        "author": config.author,
        "institution": config.institution,
        "logo_path": config.logo_path,
        "font_family": config.font_family,
        "font_size": config.font_size,
        "page_orientation": config.page_orientation,
        "margins_mm": config.margins_mm,
        "figure_dpi": dpi,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "integrity": context["integrity"],
        "sections": sections,
        "tables": table_list,
        "figures": figure_list,
        "interpretations": interpretations,
        "context_available": context["available"],
    }


def _persist(db: Session, report: RptReport, payload: dict) -> None:
    # Al regenerar se reemplaza el contenido del reporte; las versiones anteriores conservan
    # su instantánea y sus archivos, de modo que nada se pierde en silencio.
    from sqlalchemy import delete as sql_delete

    db.execute(sql_delete(RptTable).where(RptTable.report_id == report.id))
    db.execute(sql_delete(RptFigure).where(RptFigure.report_id == report.id))
    db.execute(sql_delete(RptInterpretation).where(RptInterpretation.report_id == report.id))
    db.execute(sql_delete(RptSection).where(RptSection.report_id == report.id))
    db.flush()

    section_rows: dict[str, RptSection] = {}
    for section in payload["sections"]:
        row = RptSection(
            report_id=report.id,
            code=section["code"],
            title=section["title"],
            position=section["position"],
            body=section["body"],
            body_edited=section.get("body_edited"),
            review_status="editada" if section.get("body_edited") else "generada",
        )
        db.add(row)
        section_rows[section["code"]] = row
    db.flush()

    for table in payload["tables"]:
        db.add(
            RptTable(
                report_id=report.id,
                section_id=section_rows[table["section"]].id if table["section"] in section_rows else None,
                number=table["number"],
                code=table["code"],
                title=table["title"],
                description=table["description"],
                variables=table["variables"],
                units=table["units"],
                sample_size=table["sample_size"],
                source=table["source"],
                procedure=table["procedure"],
                notes=table["notes"],
                interpretation=table["interpretation"],
                style=table.get("style", "academico"),
                headers=table["headers"],
                rows=table["rows"],
                evidence=table.get("evidence", {}),
                position=table["position"],
            )
        )
    for figure in payload["figures"]:
        db.add(
            RptFigure(
                report_id=report.id,
                section_id=section_rows[figure["section"]].id if figure["section"] in section_rows else None,
                number=figure["number"],
                code=figure["code"],
                title=figure["title"],
                description=figure["description"],
                legend=figure["legend"],
                axes=figure["axes"],
                color_scale=figure["color_scale"],
                source=figure["source"],
                procedure=figure["procedure"],
                interpretation=figure["interpretation"],
                limitations=figure["limitations"],
                dpi=figure.get("dpi", 600),
                width_px=figure.get("width_px", 0),
                height_px=figure.get("height_px", 0),
                formats=figure.get("formats", []),
                paths=figure.get("paths", {}),
                evidence=figure.get("evidence", {}),
                position=figure["position"],
            )
        )
    for item in payload["interpretations"]:
        db.add(
            RptInterpretation(
                report_id=report.id,
                target_type=item["target_type"],
                target_code=item.get("target_code", ""),
                kind=item["kind"],
                text=item["text"],
                method=interp.METHOD,
                evidence=item.get("evidence", {}),
                review_status=item.get("review_status", "generada"),
            )
        )
    report.tables_count = len(payload["tables"])
    report.figures_count = len(payload["figures"])
    report.interpretations_count = len(payload["interpretations"])
    report.integrity = payload["integrity"]
    report.phases = payload["phases"]
    report.experiments = [table["code"] for table in []] if False else report.experiments
    report.summary = payload["sections"][0]["body"][:900] if payload["sections"] else ""
    db.flush()


def _export(db: Session, report: RptReport, payload: dict, output_dir: Path, formats_docs: list[str]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    exported: list[dict] = []
    builders = {"pdf": (pdf_report.build, "pdf"), "docx": (docx_report.build, "docx"), "xlsx": (xlsx_report.build, "xlsx")}
    for fmt in formats_docs:
        if fmt not in builders:
            continue
        builder, extension = builders[fmt]
        target = output_dir / f"{report.code}_v{report.version}.{extension}"
        builder(payload, target)
        row = RptFile(
            report_id=report.id,
            format=fmt,
            path=str(target),
            size_bytes=target.stat().st_size,
            sha256=_sha256(target),
            figure_dpi=payload.get("figure_dpi", 600),
            version=report.version,
        )
        db.add(row)
        db.flush()
        exported.append({"format": fmt, "path": str(target), "size": row.size_bytes, "sha256": row.sha256})
        db.add(
            RptExport(
                report_id=report.id,
                file_id=row.id,
                action="exportacion",
                format=fmt,
                user_id=report.created_by,
                detail=f"Versión {report.version}",
                duration_ms=int((time.perf_counter() - started) * 1000),
            )
        )
    db.add(
        RptVersion(
            report_id=report.id,
            version=report.version,
            snapshot={
                "config": {
                    "phases": payload["phases"],
                    "figure_dpi": payload.get("figure_dpi"),
                    "page_orientation": payload.get("page_orientation"),
                    "font": payload.get("font_family"),
                },
                "sections": [{"code": section["code"], "title": section["title"]} for section in payload["sections"]],
                "tables": [table["code"] for table in payload["tables"]],
                "figures": [figure["code"] for figure in payload["figures"]],
                "interpretations": len(payload["interpretations"]),
                "integrity": payload["integrity"].get("summary"),
            },
            files=exported,
            tables_count=len(payload["tables"]),
            figures_count=len(payload["figures"]),
            interpretations_count=len(payload["interpretations"]),
            change_note="Generación inicial" if report.version == 1 else f"Regeneración v{report.version}",
            created_by=report.created_by,
        )
    )
    db.flush()


# ---------------------------------------------------------------------------
# Consulta
# ---------------------------------------------------------------------------
def detail(db: Session, report_id: int) -> dict:
    report = db.get(RptReport, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Reporte no encontrado")
    sections = db.execute(
        select(RptSection).where(RptSection.report_id == report.id).order_by(RptSection.position)
    ).scalars().all()
    tables = db.execute(
        select(RptTable).where(RptTable.report_id == report.id).order_by(RptTable.number)
    ).scalars().all()
    figures = db.execute(
        select(RptFigure).where(RptFigure.report_id == report.id).order_by(RptFigure.number)
    ).scalars().all()
    interpretations = db.execute(
        select(RptInterpretation).where(RptInterpretation.report_id == report.id).order_by(RptInterpretation.id)
    ).scalars().all()
    files = db.execute(select(RptFile).where(RptFile.report_id == report.id).order_by(RptFile.id)).scalars().all()
    versions = db.execute(
        select(RptVersion).where(RptVersion.report_id == report.id).order_by(RptVersion.version)
    ).scalars().all()
    exports = db.execute(
        select(RptExport).where(RptExport.report_id == report.id).order_by(RptExport.id.desc()).limit(20)
    ).scalars().all()
    config = db.get(RptConfig, report.config_id) if report.config_id else None
    return {
        "id": report.id,
        "code": report.code,
        "title": report.title,
        "report_type": report.report_type,
        "type_label": TYPE_LABELS.get(report.report_type, report.report_type),
        "status": report.status,
        "version": report.version,
        "phases": report.phases,
        "summary": report.summary,
        "tables_count": report.tables_count,
        "figures_count": report.figures_count,
        "interpretations_count": report.interpretations_count,
        "created_at": report.created_at.isoformat() if report.created_at else None,
        "generated_at": report.generated_at.isoformat() if report.generated_at else None,
        "approved_at": report.approved_at.isoformat() if report.approved_at else None,
        "error_message": report.error_message,
        "integrity": report.integrity or {},
        "config": {
            "figure_dpi": config.figure_dpi if config else 600,
            "figure_formats": config.figure_formats if config else [],
            "page_orientation": config.page_orientation if config else "vertical",
            "font_family": config.font_family if config else "Helvetica",
            "font_size": config.font_size if config else 10,
            "margins_mm": config.margins_mm if config else 20,
            "style": config.style if config else "institucional",
            "author": config.author if config else "",
            "institution": config.institution if config else "",
        } if config else {},
        "sections": [
            {
                "id": row.id, "code": row.code, "title": row.title, "position": row.position,
                "body": row.body, "body_edited": row.body_edited, "review_status": row.review_status,
            }
            for row in sections
        ],
        "tables": [
            {
                "id": row.id, "number": row.number, "code": row.code, "title": row.title,
                "description": row.description, "variables": row.variables, "units": row.units,
                "sample_size": row.sample_size, "source": row.source, "procedure": row.procedure,
                "notes": row.notes, "interpretation": row.interpretation, "headers": row.headers,
                "rows": row.rows, "section_id": row.section_id, "style": row.style,
            }
            for row in tables
        ],
        "figures": [
            {
                "id": row.id, "number": row.number, "code": row.code, "title": row.title,
                "description": row.description, "legend": row.legend, "axes": row.axes,
                "color_scale": row.color_scale, "source": row.source, "procedure": row.procedure,
                "interpretation": row.interpretation, "limitations": row.limitations,
                "dpi": row.dpi, "width_px": row.width_px, "height_px": row.height_px,
                "formats": row.formats,
                "paths": {fmt: _public(Path(path)) for fmt, path in (row.paths or {}).items()},
                "section_id": row.section_id,
                "preview": _preview_url(row.paths),
            }
            for row in figures
        ],
        "interpretations": [
            {
                "id": row.id, "target_type": row.target_type, "target_code": row.target_code,
                "kind": row.kind, "text": row.text, "method": row.method,
                "review_status": row.review_status, "version": row.version,
            }
            for row in interpretations
        ],
        "files": [
            {
                "id": row.id, "format": row.format, "size": row.size_bytes, "sha256": row.sha256,
                "version": row.version, "dpi": row.figure_dpi, "url": _public(Path(row.path)),
            }
            for row in files
        ],
        "versions": [
            {
                "version": row.version, "tables": row.tables_count, "figures": row.figures_count,
                "interpretations": row.interpretations_count, "note": row.change_note,
                "created_at": row.created_at.isoformat() if row.created_at else None,
                "files": row.files,
            }
            for row in versions
        ],
        "history": [
            {
                "action": row.action, "format": row.format, "detail": row.detail,
                "created_at": row.created_at.isoformat() if row.created_at else None,
                "duration_ms": row.duration_ms,
            }
            for row in exports
        ],
    }


def _public(path: Path) -> str:
    try:
        return "/static/" + str(path.resolve().relative_to(Path(settings.static_dir).resolve())).replace("\\", "/")
    except ValueError:
        return str(path)


def _preview_url(paths: dict) -> str:
    for fmt in ("png", "svg", "pdf", "tiff"):
        if paths.get(fmt):
            return _public(Path(paths[fmt]))
    return ""


def list_reports(db: Session, filters: dict, page: int, page_size: int) -> dict:
    stmt = select(RptReport).order_by(RptReport.id.desc())
    if filters.get("report_type"):
        stmt = stmt.where(RptReport.report_type == filters["report_type"])
    if filters.get("status"):
        stmt = stmt.where(RptReport.status == filters["status"])
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).scalars().all()
    return {
        "items": [
            {
                "id": row.id, "code": row.code, "title": row.title,
                "report_type": row.report_type, "type_label": TYPE_LABELS.get(row.report_type, row.report_type),
                "status": row.status, "version": row.version, "phases": row.phases,
                "tables": row.tables_count, "figures": row.figures_count,
                "interpretations": row.interpretations_count,
                "created_at": row.created_at.isoformat() if row.created_at else None,
                "generated_at": row.generated_at.isoformat() if row.generated_at else None,
            }
            for row in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


# ---------------------------------------------------------------------------
# Edición, regeneración, duplicación y aprobación
# ---------------------------------------------------------------------------
def update_section(db: Session, report_id: int, section_code: str, body: str, user: User) -> dict:
    section = db.execute(
        select(RptSection).where(RptSection.report_id == report_id, RptSection.code == section_code)
    ).scalars().first()
    if section is None:
        raise HTTPException(status_code=404, detail="Sección no encontrada")
    section.body_edited = body
    section.edited_by = user.id
    section.edited_at = datetime.now(timezone.utc)
    section.review_status = "editada"
    db.commit()
    return {"section": section_code, "review_status": section.review_status, "edited_at": section.edited_at.isoformat()}


def update_interpretation(db: Session, interpretation_id: int, text: str, user: User) -> dict:
    row = db.get(RptInterpretation, interpretation_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Interpretación no encontrada")
    row.text = text
    row.review_status = "editada"
    row.reviewed_by = user.id
    row.version += 1
    db.commit()
    return {"id": row.id, "review_status": row.review_status, "version": row.version}


def regenerate(db: Session, report_id: int, user: User, change_note: str = "") -> dict:
    report = db.get(RptReport, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Reporte no encontrado")
    config = db.get(RptConfig, report.config_id) if report.config_id else None
    if config is None:
        raise HTTPException(status_code=400, detail="El reporte no tiene configuración")
    context = integrator.build_context(
        db, report.phases,
        experiment_ids=config.experiment_ids or None,
        dataset_ids=config.dataset_ids or None,
        evaluation_run_ids=config.evaluation_run_ids or None,
    )
    if not context["integrity"]["ok"]:
        raise HTTPException(status_code=400, detail="La integridad de los datos impide regenerar el informe")
    template = db.get(RptTemplate, report.template_id) if report.template_id else None
    report.version += 1
    report.status = "generando"
    edits = {
        row.code: row.body_edited
        for row in db.execute(select(RptSection).where(RptSection.report_id == report.id)).scalars()
        if row.body_edited
    }
    interpretation_edits = {
        row.target_code: row.text
        for row in db.execute(
            select(RptInterpretation).where(
                RptInterpretation.report_id == report.id, RptInterpretation.review_status == "editada"
            )
        ).scalars()
    }
    payload = _compose(
        db, report, config, context, template,
        Path(report.output_dir) / "figuras", report.phases,
        config.figure_dpi, config.figure_formats,
        edited_sections=edits, edited_interpretations=interpretation_edits,
    )
    _persist(db, report, payload)
    _export(db, report, payload, Path(report.output_dir), formats_docs=["pdf", "docx", "xlsx"])
    if change_note:
        version_row = db.execute(
            select(RptVersion).where(RptVersion.report_id == report.id, RptVersion.version == report.version)
        ).scalars().first()
        if version_row:
            version_row.change_note = change_note
    report.generated_at = datetime.now(timezone.utc)
    report.status = "revision"
    db.add(RptExport(report_id=report.id, action="regeneracion", user_id=user.id,
                     detail=f"Versión {report.version}", format=""))
    db.commit()
    return detail(db, report.id)


def duplicate(db: Session, report_id: int, user: User) -> dict:
    original = db.get(RptReport, report_id)
    if original is None:
        raise HTTPException(status_code=404, detail="Reporte no encontrado")
    code = _next_code(db)
    clone = RptReport(
        code=code,
        title=f"{original.title} (copia)",
        report_type=original.report_type,
        template_id=original.template_id,
        config_id=original.config_id,
        status="borrador",
        version=1,
        parent_id=original.id,
        phases=original.phases,
        experiments=original.experiments,
        models=original.models,
        dataset_versions=original.dataset_versions,
        evaluation_runs=original.evaluation_runs,
        integrity=original.integrity,
        summary=original.summary,
        output_dir=str(Path(settings.static_dir) / "fase5" / code),
        created_by=user.id,
    )
    db.add(clone)
    db.flush()
    db.add(RptUser(report_id=clone.id, user_id=user.id, role="autor"))
    db.add(RptExport(report_id=clone.id, action="duplicacion", user_id=user.id,
                     detail=f"Origen: {original.code}"))
    db.commit()
    return {"id": clone.id, "code": clone.code, "origin": original.code, "status": clone.status}


def approve(db: Session, report_id: int, user: User, note: str = "") -> dict:
    report = db.get(RptReport, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Reporte no encontrado")
    if report.status not in {"revision", "aprobado"}:
        raise HTTPException(status_code=400, detail="Solo se aprueban reportes en revisión")
    report.status = "aprobado"
    report.approved_by = user.id
    report.approved_at = datetime.now(timezone.utc)
    if note:
        report.notes = note
    for section in db.execute(select(RptSection).where(RptSection.report_id == report.id)).scalars():
        section.review_status = "aprobada"
    for interpretation in db.execute(
        select(RptInterpretation).where(RptInterpretation.report_id == report.id)
    ).scalars():
        interpretation.review_status = "aprobada"
    db.add(RptUser(report_id=report.id, user_id=user.id, role="aprobador"))
    db.add(RptExport(report_id=report.id, action="aprobacion", user_id=user.id, detail=note[:200], format=""))
    db.commit()
    return {"id": report.id, "status": report.status, "approved_at": report.approved_at.isoformat()}


def compare_versions(db: Session, report_id: int, first: int, second: int) -> dict:
    rows = db.execute(
        select(RptVersion).where(
            RptVersion.report_id == report_id, RptVersion.version.in_([first, second])
        )
    ).scalars().all()
    if len(rows) != 2:
        raise HTTPException(status_code=404, detail="Alguna de las versiones no existe")
    left, right = sorted(rows, key=lambda row: row.version)
    left_files = {item.get("format"): item for item in (left.files or [])}
    right_files = {item.get("format"): item for item in (right.files or [])}
    changes = []
    for fmt in sorted(set(left_files) | set(right_files)):
        before = left_files.get(fmt, {})
        after = right_files.get(fmt, {})
        changes.append(
            {
                "format": fmt,
                "before_sha256": before.get("sha256"),
                "after_sha256": after.get("sha256"),
                "changed": before.get("sha256") != after.get("sha256"),
                "before_size": before.get("size"),
                "after_size": after.get("size"),
            }
        )
    return {
        "report_id": report_id,
        "first": {"version": left.version, "tables": left.tables_count, "figures": left.figures_count,
                  "note": left.change_note, "created_at": left.created_at.isoformat() if left.created_at else None},
        "second": {"version": right.version, "tables": right.tables_count, "figures": right.figures_count,
                   "note": right.change_note, "created_at": right.created_at.isoformat() if right.created_at else None},
        "files": changes,
        "counts_changed": (left.tables_count, left.figures_count) != (right.tables_count, right.figures_count),
        "note": (
            "Los archivos anteriores se conservan: comparar versiones no sobrescribe nada. "
            "Un cambio en la huella SHA-256 indica que el documento se regeneró con otros datos o configuración."
        ),
    }


def check_integrity(db: Session, payload: dict) -> dict:
    phases = sorted({int(value) for value in payload.get("phases") or [1, 2, 3, 4]})
    context = integrator.build_context(
        db, phases,
        experiment_ids=payload.get("experiment_ids") or None,
        dataset_ids=payload.get("dataset_ids") or None,
        evaluation_run_ids=payload.get("evaluation_run_ids") or None,
    )
    return {
        "integrity": context["integrity"],
        "available": context["available"],
        "can_generate": context["integrity"]["ok"],
        "message": (
            "Los datos permiten generar el informe."
            if context["integrity"]["ok"]
            else "Existen bloqueos: no se generarán conclusiones con datos insuficientes."
        ),
    }


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
def dashboard(db: Session) -> dict:
    seed_templates(db)
    reports = db.execute(select(RptReport)).scalars().all()
    files = db.execute(select(RptFile)).scalars().all()
    figures = db.execute(select(RptFigure)).scalars().all()
    tables = db.execute(select(RptTable)).scalars().all()
    interpretations = db.execute(select(RptInterpretation)).scalars().all()
    by_type: dict[str, int] = {}
    by_status: dict[str, int] = {}
    for row in reports:
        by_type[row.report_type] = by_type.get(row.report_type, 0) + 1
        by_status[row.status] = by_status.get(row.status, 0) + 1
    formats = {"pdf": 0, "docx": 0, "xlsx": 0}
    for row in files:
        formats[row.format] = formats.get(row.format, 0) + 1
    dpi_values = [row.dpi for row in figures if row.dpi]
    kpis = {
        "reports": len(reports),
        "pdf": formats.get("pdf", 0),
        "docx": formats.get("docx", 0),
        "xlsx": formats.get("xlsx", 0),
        "figures": len(figures),
        "figures_600": sum(1 for value in dpi_values if value >= 600),
        "tables": len(tables),
        "interpretations": len(interpretations),
        "pending_review": sum(1 for row in reports if row.status == "revision"),
        "approved": sum(1 for row in reports if row.status == "aprobado"),
        "edited_sections": db.execute(
            select(func.count(RptSection.id)).where(RptSection.review_status == "editada")
        ).scalar_one(),
    }
    return {
        "kpis": kpis,
        "by_type": [{"type": key, "label": TYPE_LABELS.get(key, key), "reports": value} for key, value in by_type.items()],
        "by_status": by_status,
        "templates": list_templates(db),
        "latest": [
            {
                "id": row.id, "code": row.code, "title": row.title, "type_label": TYPE_LABELS.get(row.report_type, ""),
                "status": row.status, "version": row.version, "tables": row.tables_count, "figures": row.figures_count,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in sorted(reports, key=lambda item: item.id, reverse=True)[:8]
        ],
        "interpretations": _dashboard_interpretations(kpis, dpi_values),
        "limitations": [
            "El informe no se actualiza automáticamente: si cambian los resultados, debe regenerarse una versión nueva.",
            "Las interpretaciones se generan con reglas deterministas a partir de los valores registrados; el usuario debe revisarlas.",
            "Los 600 DPI son resolución de exportación y no mejoran la resolución espacial de las imágenes de origen.",
            "Un mapa de explicabilidad describe el comportamiento del modelo y no demuestra causalidad.",
            "Las conclusiones se limitan al alcance declarado en el informe y a los datos disponibles.",
        ],
    }


def _dashboard_interpretations(kpis: dict, dpi_values: list[int]) -> list[dict]:
    items = []
    items.append(
        {
            "id": "I1",
            "title": "Cobertura documental",
            "text": (
                f"Se han generado {kpis['reports']} reportes con {kpis['pdf']} PDF, {kpis['docx']} documentos Word y "
                f"{kpis['xlsx']} libros Excel. Contienen {kpis['tables']} tablas y {kpis['figures']} figuras."
            ),
        }
    )
    if dpi_values:
        below = sum(1 for value in dpi_values if value < 600)
        items.append(
            {
                "id": "I2",
                "title": "Resolución de las figuras",
                "text": (
                    f"{kpis['figures_600']} de {len(dpi_values)} figuras alcanzan 600 DPI. "
                    + ("Todas cumplen el requisito." if below == 0 else f"{below} figuras están por debajo del umbral y deben revisarse.")
                ),
            }
        )
    items.append(
        {
            "id": "I3",
            "title": "Estado de revisión",
            "text": (
                f"{kpis['pending_review']} reportes están pendientes de revisión y {kpis['approved']} aprobados. "
                f"Se han editado {kpis['edited_sections']} secciones respecto al texto automático."
            ),
        }
    )
    return items
