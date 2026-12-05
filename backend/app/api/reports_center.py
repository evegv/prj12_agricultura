"""API de la Fase 5: generación de reportes científicos, estadísticos y técnicos."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.common import Pagination, paginate
from app.core.db import get_db
from app.core.security import client_ip, require
from app.models import User
from app.models_rpt import REPORT_TYPES, RptFile, RptReport
from app.reports import figures as figures_module
from app.reports import integrator, interpretations, service, tables as tables_module
from app.services.audit import log_event

router = APIRouter(prefix="/reports-center", tags=["Fase 5 · Reportes"])

MEDIA = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


class ReportCreate(BaseModel):
    title: str | None = Field(default=None, max_length=240)
    report_type: str = "tecnico"
    template_id: int | None = None
    phases: list[int] = Field(default_factory=lambda: [1, 2, 3, 4])
    experiment_ids: list[int] = Field(default_factory=list)
    dataset_ids: list[int] = Field(default_factory=list)
    evaluation_run_ids: list[int] = Field(default_factory=list)
    figure_dpi: int = Field(default=600, ge=72, le=1200)
    figure_formats: list[str] = Field(default_factory=lambda: ["png", "tiff", "svg", "pdf"])
    document_formats: list[str] = Field(default_factory=lambda: ["pdf", "docx", "xlsx"])
    page_orientation: str = Field(default="vertical", pattern="^(vertical|horizontal)$")
    font_family: str = "Helvetica"
    font_size: int = Field(default=10, ge=8, le=14)
    margins_mm: float = Field(default=20, ge=10, le=40)
    style: str = "institucional"
    author: str = ""
    institution: str = ""
    include_xai: bool = True
    include_tables: list[str] | None = None
    include_figures: list[str] | None = None


class IntegrityPayload(BaseModel):
    phases: list[int] = Field(default_factory=lambda: [1, 2, 3, 4])
    experiment_ids: list[int] = Field(default_factory=list)
    dataset_ids: list[int] = Field(default_factory=list)
    evaluation_run_ids: list[int] = Field(default_factory=list)


class SectionUpdate(BaseModel):
    body: str = Field(min_length=1)


class InterpretationUpdate(BaseModel):
    text: str = Field(min_length=1)


class RegeneratePayload(BaseModel):
    change_note: str = ""


class ApprovePayload(BaseModel):
    note: str = ""


class PreviewPayload(BaseModel):
    phases: list[int] = Field(default_factory=lambda: [1, 2, 3, 4])
    report_type: str = "tecnico"
    experiment_ids: list[int] = Field(default_factory=list)
    dataset_ids: list[int] = Field(default_factory=list)
    evaluation_run_ids: list[int] = Field(default_factory=list)


@router.get("/catalog", summary="Qué se puede incluir en un informe")
def catalog(db: Session = Depends(get_db), user: User = Depends(require("rpt:read"))):
    service.seed_templates(db)
    return {
        **integrator.catalog(db),
        "report_types": [{"value": key, "label": service.TYPE_LABELS[key]} for key in REPORT_TYPES],
        "templates": service.list_templates(db),
        "table_catalog": [
            {"code": code, "title": f"Tabla {index}", "phase": phase}
            for index, (code, phase) in enumerate(tables_module.PHASE_BY_TABLE.items(), start=1)
        ],
        "notes": [
            "El informe se construye solo con resultados ya calculados en las fases 1 a 4.",
            "La integridad se comprueba antes de generar: si hay bloqueos no se generan conclusiones.",
            "Cada regeneración crea una versión nueva y conserva los archivos anteriores.",
        ],
    }


@router.get("/templates", summary="Plantillas de informe")
def templates(db: Session = Depends(get_db), user: User = Depends(require("rpt:read"))):
    service.seed_templates(db)
    return {"items": service.list_templates(db)}


@router.post("/check", summary="Control de integridad previo")
def check(payload: IntegrityPayload, db: Session = Depends(get_db), user: User = Depends(require("rpt:read"))):
    return service.check_integrity(db, payload.model_dump())


@router.post("/preview", summary="Vista previa del contenido sin generar archivos")
def preview(payload: PreviewPayload, db: Session = Depends(get_db), user: User = Depends(require("rpt:read"))):
    phases = sorted(set(payload.phases))
    context = integrator.build_context(
        db, phases,
        experiment_ids=payload.experiment_ids or None,
        dataset_ids=payload.dataset_ids or None,
        evaluation_run_ids=payload.evaluation_run_ids or None,
    )
    table_list = tables_module.build(context, phases)
    for table in table_list:
        table["interpretation"] = interpretations.interpret_table(table)["text"]
    sections = interpretations.sections(context, table_list, [], payload.report_type)
    return {
        "can_generate": context["integrity"]["ok"],
        "integrity": context["integrity"],
        "available": context["available"],
        "tables": [
            {"code": table["code"], "title": table["title"], "rows": len(table["rows"]),
             "sample_size": table["sample_size"], "interpretation": table["interpretation"],
             "headers": table["headers"]}
            for table in table_list
        ],
        "sections": [
            {"code": section["code"], "title": section["title"], "body": section["body"][:600]}
            for section in sections
        ],
        "figure_plan": [
            {"code": code, "phase": phase, "dpi": 600}
            for code, phase in sorted(figures_module.PHASE_BY_FIGURE.items())
        ],
    }


@router.post("", status_code=status.HTTP_201_CREATED, summary="Crear y generar un reporte")
def create(
    payload: ReportCreate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("rpt:write")),
):
    if payload.report_type not in REPORT_TYPES:
        raise HTTPException(status_code=400, detail="Tipo de informe no válido")
    data = payload.model_dump()
    if "pdf" not in data["document_formats"]:
        data["document_formats"] = ["pdf"] + list(data["document_formats"])
    report = service.create_report(db, data, current)
    log_event(
        db, user=current, module="reportes", action="reporte generado",
        operation_type="creacion", entity="rpt_reports", entity_id=report["id"],
        ip_address=client_ip(request),
        detail=f"{report['code']} · {report['type_label']} · {report['tables_count']} tablas · "
               f"{report['figures_count']} figuras",
        commit=True,
    )
    return report


@router.get("", summary="Listar reportes")
def list_reports(
    report_type: str | None = None,
    status_filter: str | None = Query(None, alias="status"),
    db: Session = Depends(get_db),
    pagination: Pagination = Depends(),
    user: User = Depends(require("rpt:read")),
):
    return service.list_reports(
        db, {"report_type": report_type, "status": status_filter}, pagination.page, pagination.page_size
    )


@router.get("/dashboard", summary="Dashboard del módulo de reportes")
def dashboard(db: Session = Depends(get_db), user: User = Depends(require("rpt:read"))):
    return service.dashboard(db)


@router.get("/{report_id}", summary="Detalle del reporte con tablas, figuras e interpretaciones")
def get_report(report_id: int, db: Session = Depends(get_db), user: User = Depends(require("rpt:read"))):
    return service.detail(db, report_id)


@router.patch("/{report_id}/sections/{section_code}", summary="Editar el texto de una sección")
def update_section(
    report_id: int,
    section_code: str,
    payload: SectionUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("rpt:write")),
):
    result = service.update_section(db, report_id, section_code, payload.body, current)
    log_event(
        db, user=current, module="reportes", action="edición de sección del informe",
        operation_type="modificacion", entity="rpt_sections", entity_id=report_id,
        ip_address=client_ip(request), detail=f"{section_code} · {len(payload.body)} caracteres", commit=True,
    )
    return result


@router.patch("/{report_id}/interpretations/{interpretation_id}", summary="Editar una interpretación")
def update_interpretation(
    report_id: int,
    interpretation_id: int,
    payload: InterpretationUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("rpt:write")),
):
    result = service.update_interpretation(db, interpretation_id, payload.text, current)
    log_event(
        db, user=current, module="reportes", action="edición de interpretación",
        operation_type="modificacion", entity="rpt_interpretations", entity_id=interpretation_id,
        ip_address=client_ip(request), detail=f"{len(payload.text)} caracteres", commit=True,
    )
    return result


@router.post("/{report_id}/regenerate", summary="Regenerar el reporte como nueva versión")
def regenerate(
    report_id: int,
    payload: RegeneratePayload,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("rpt:write")),
):
    result = service.regenerate(db, report_id, current, payload.change_note)
    log_event(
        db, user=current, module="reportes", action="reporte regenerado",
        operation_type="modificacion", entity="rpt_reports", entity_id=report_id,
        ip_address=client_ip(request), detail=f"versión {result['version']}", commit=True,
    )
    return result


@router.post("/{report_id}/duplicate", status_code=status.HTTP_201_CREATED, summary="Duplicar un reporte")
def duplicate(
    report_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("rpt:write")),
):
    result = service.duplicate(db, report_id, current)
    log_event(
        db, user=current, module="reportes", action="reporte duplicado",
        operation_type="creacion", entity="rpt_reports", entity_id=result["id"],
        ip_address=client_ip(request), detail=f"origen {result['origin']}", commit=True,
    )
    return result


@router.post("/{report_id}/approve", summary="Aprobar el reporte")
def approve(
    report_id: int,
    payload: ApprovePayload,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("rpt:approve")),
):
    result = service.approve(db, report_id, current, payload.note)
    log_event(
        db, user=current, module="reportes", action="aprobación de reporte",
        operation_type="modificacion", entity="rpt_reports", entity_id=report_id,
        ip_address=client_ip(request), detail=payload.note[:200], commit=True,
    )
    return result


@router.get("/{report_id}/versions/compare", summary="Comparar dos versiones del reporte")
def compare_versions(
    report_id: int,
    first: int = Query(..., ge=1),
    second: int = Query(..., ge=1),
    db: Session = Depends(get_db),
    user: User = Depends(require("rpt:read")),
):
    return service.compare_versions(db, report_id, first, second)


@router.get("/{report_id}/files/{file_id}", summary="Descargar un archivo generado")
def download(
    report_id: int,
    file_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("rpt:export")),
):
    report = db.get(RptReport, report_id)
    row = db.get(RptFile, file_id)
    if report is None or row is None or row.report_id != report_id:
        raise HTTPException(status_code=404, detail="Archivo no encontrado")
    path = Path(row.path)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="El archivo no existe en disco")
    from app.models_rpt import RptExport

    db.add(
        RptExport(
            report_id=report.id, file_id=row.id, action="descarga", format=row.format,
            user_id=current.id, ip_address=client_ip(request),
            detail=f"versión {row.version}",
        )
    )
    db.commit()
    log_event(
        db, user=current, module="reportes", action="descarga de reporte",
        operation_type="consulta", entity="rpt_files", entity_id=row.id,
        ip_address=client_ip(request), detail=f"{report.code} · {row.format}", commit=True,
    )
    return FileResponse(path, media_type=MEDIA.get(row.format, "application/octet-stream"),
                        filename=f"{report.code}_v{row.version}.{row.format}")
