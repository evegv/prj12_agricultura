"""Modelo de datos de la Fase 5: generación de reportes científicos, estadísticos y técnicos.

Once tablas que conservan la trazabilidad completa de un informe: plantilla, configuración,
reporte, secciones, tablas, figuras, interpretaciones, archivos generados, versiones,
historial de exportaciones y usuarios implicados.

Principio de diseño: un reporte generado **no se actualiza en silencio**. Cada regeneración
crea una versión nueva con una instantánea de lo que se usó; el archivo anterior permanece.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base

REPORT_TYPES: tuple[str, ...] = (
    "tecnico",
    "estadistico",
    "cientifico",
    "evaluacion",
    "explicabilidad",
    "ejecutivo",
)

REPORT_STATUS: tuple[str, ...] = ("borrador", "generando", "revision", "aprobado", "error")

INTERPRETATION_KINDS: tuple[str, ...] = (
    "estadistica",
    "modelo",
    "inferencial",
    "xai",
    "conclusion",
)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class RptTemplate(Base, TimestampMixin):
    """Plantilla de informe: tipo, secciones y configuración por defecto."""

    __tablename__ = "rpt_templates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    report_type: Mapped[str] = mapped_column(String(20), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    sections: Mapped[list] = mapped_column(JSONB, default=list)
    default_config: Mapped[dict] = mapped_column(JSONB, default=dict)
    is_system: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    __table_args__ = (
        CheckConstraint(
            "report_type IN ('tecnico','estadistico','cientifico','evaluacion','explicabilidad','ejecutivo')",
            name="ck_rpt_template_type",
        ),
    )


class RptConfig(Base, TimestampMixin):
    """Configuración concreta: fases, experimentos, métricas, estilo y exportación."""

    __tablename__ = "rpt_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), default="")
    template_id: Mapped[int | None] = mapped_column(ForeignKey("rpt_templates.id", ondelete="SET NULL"))
    phases: Mapped[list] = mapped_column(JSONB, default=list)
    experiment_ids: Mapped[list] = mapped_column(JSONB, default=list)
    dataset_ids: Mapped[list] = mapped_column(JSONB, default=list)
    evaluation_run_ids: Mapped[list] = mapped_column(JSONB, default=list)
    metrics: Mapped[list] = mapped_column(JSONB, default=list)
    categories: Mapped[list] = mapped_column(JSONB, default=list)
    period_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    figure_dpi: Mapped[int] = mapped_column(Integer, default=600)
    figure_formats: Mapped[list] = mapped_column(JSONB, default=list)
    page_orientation: Mapped[str] = mapped_column(String(20), default="vertical")
    font_family: Mapped[str] = mapped_column(String(80), default="Helvetica")
    font_size: Mapped[int] = mapped_column(Integer, default=10)
    margins_mm: Mapped[float] = mapped_column(Float, default=20.0)
    style: Mapped[str] = mapped_column(String(30), default="institucional")
    include_xai: Mapped[bool] = mapped_column(Boolean, default=True)
    include_raw_data: Mapped[bool] = mapped_column(Boolean, default=False)
    logo_path: Mapped[str] = mapped_column(String(400), default="")
    author: Mapped[str] = mapped_column(String(160), default="")
    institution: Mapped[str] = mapped_column(String(160), default="")
    extra: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    __table_args__ = (
        CheckConstraint("figure_dpi BETWEEN 72 AND 1200", name="ck_rpt_config_dpi"),
    )


class RptReport(Base, TimestampMixin):
    """Reporte: entidad central que vincula resultados, documentos y versiones."""

    __tablename__ = "rpt_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    report_type: Mapped[str] = mapped_column(String(20), nullable=False)
    template_id: Mapped[int | None] = mapped_column(ForeignKey("rpt_templates.id", ondelete="SET NULL"))
    config_id: Mapped[int | None] = mapped_column(ForeignKey("rpt_configs.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(20), default="borrador", nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("rpt_reports.id", ondelete="SET NULL"))
    phases: Mapped[list] = mapped_column(JSONB, default=list)
    experiments: Mapped[list] = mapped_column(JSONB, default=list)
    models: Mapped[list] = mapped_column(JSONB, default=list)
    dataset_versions: Mapped[list] = mapped_column(JSONB, default=list)
    evaluation_runs: Mapped[list] = mapped_column(JSONB, default=list)
    integrity: Mapped[dict] = mapped_column(JSONB, default=dict)
    summary: Mapped[str] = mapped_column(Text, default="")
    output_dir: Mapped[str] = mapped_column(String(400), default="")
    tables_count: Mapped[int] = mapped_column(Integer, default=0)
    figures_count: Mapped[int] = mapped_column(Integer, default=0)
    interpretations_count: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_message: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")

    sections: Mapped[list["RptSection"]] = relationship(
        back_populates="report", cascade="all, delete-orphan", order_by="RptSection.position"
    )

    __table_args__ = (
        CheckConstraint(
            "report_type IN ('tecnico','estadistico','cientifico','evaluacion','explicabilidad','ejecutivo')",
            name="ck_rpt_report_type",
        ),
        CheckConstraint(
            "status IN ('borrador','generando','revision','aprobado','error')", name="ck_rpt_report_status"
        ),
        Index("ix_rpt_reports_type_status", "report_type", "status"),
    )


class RptSection(Base, TimestampMixin):
    """Sección del informe con su texto generado y la versión editada por el usuario."""

    __tablename__ = "rpt_sections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    report_id: Mapped[int] = mapped_column(
        ForeignKey("rpt_reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(60), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    position: Mapped[int] = mapped_column(Integer, default=1)
    body: Mapped[str] = mapped_column(Text, default="")
    body_edited: Mapped[str | None] = mapped_column(Text)
    edited_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: generada | revisada | editada | aprobada
    review_status: Mapped[str] = mapped_column(String(20), default="generada")

    report: Mapped[RptReport] = relationship(back_populates="sections")

    __table_args__ = (
        UniqueConstraint("report_id", "code", name="uq_rpt_section_code"),
        CheckConstraint(
            "review_status IN ('generada','revisada','editada','aprobada')", name="ck_rpt_section_review"
        ),
    )


class RptTable(Base, TimestampMixin):
    """Tabla científica con metadatos, datos e interpretación."""

    __tablename__ = "rpt_tables"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    report_id: Mapped[int] = mapped_column(
        ForeignKey("rpt_reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    section_id: Mapped[int | None] = mapped_column(ForeignKey("rpt_sections.id", ondelete="SET NULL"))
    number: Mapped[int] = mapped_column(Integer, default=1)
    code: Mapped[str] = mapped_column(String(60), nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    variables: Mapped[list] = mapped_column(JSONB, default=list)
    units: Mapped[str] = mapped_column(String(120), default="")
    sample_size: Mapped[int] = mapped_column(Integer, default=0)
    source: Mapped[str] = mapped_column(String(240), default="")
    procedure: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    interpretation: Mapped[str] = mapped_column(Text, default="")
    style: Mapped[str] = mapped_column(String(30), default="academico")
    headers: Mapped[list] = mapped_column(JSONB, default=list)
    rows: Mapped[list] = mapped_column(JSONB, default=list)
    evidence: Mapped[dict] = mapped_column(JSONB, default=dict)
    position: Mapped[int] = mapped_column(Integer, default=1)

    __table_args__ = (
        UniqueConstraint("report_id", "code", name="uq_rpt_table_code"),
    )


class RptFigure(Base, TimestampMixin):
    """Figura científica con metadatos y archivos en varios formatos y 600 DPI."""

    __tablename__ = "rpt_figures"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    report_id: Mapped[int] = mapped_column(
        ForeignKey("rpt_reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    section_id: Mapped[int | None] = mapped_column(ForeignKey("rpt_sections.id", ondelete="SET NULL"))
    number: Mapped[int] = mapped_column(Integer, default=1)
    code: Mapped[str] = mapped_column(String(60), nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    legend: Mapped[str] = mapped_column(Text, default="")
    axes: Mapped[dict] = mapped_column(JSONB, default=dict)
    color_scale: Mapped[str] = mapped_column(String(120), default="")
    source: Mapped[str] = mapped_column(String(240), default="")
    procedure: Mapped[str] = mapped_column(Text, default="")
    interpretation: Mapped[str] = mapped_column(Text, default="")
    limitations: Mapped[str] = mapped_column(Text, default="")
    dpi: Mapped[int] = mapped_column(Integer, default=600)
    width_px: Mapped[int] = mapped_column(Integer, default=0)
    height_px: Mapped[int] = mapped_column(Integer, default=0)
    formats: Mapped[list] = mapped_column(JSONB, default=list)
    paths: Mapped[dict] = mapped_column(JSONB, default=dict)
    evidence: Mapped[dict] = mapped_column(JSONB, default=dict)
    position: Mapped[int] = mapped_column(Integer, default=1)

    __table_args__ = (
        UniqueConstraint("report_id", "code", name="uq_rpt_figure_code"),
        CheckConstraint("dpi BETWEEN 72 AND 1200", name="ck_rpt_figure_dpi"),
    )


class RptInterpretation(Base, TimestampMixin):
    """Interpretación automática con su evidencia y estado de revisión."""

    __tablename__ = "rpt_interpretations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    report_id: Mapped[int] = mapped_column(
        ForeignKey("rpt_reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    #: tabla | figura | seccion | conclusion
    target_type: Mapped[str] = mapped_column(String(20), nullable=False)
    target_code: Mapped[str] = mapped_column(String(60), default="")
    target_id: Mapped[int | None] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    method: Mapped[str] = mapped_column(String(60), default="reglas estadísticas")
    evidence: Mapped[dict] = mapped_column(JSONB, default=dict)
    version: Mapped[int] = mapped_column(Integer, default=1)
    #: generada | revisada | editada | aprobada
    review_status: Mapped[str] = mapped_column(String(20), default="generada")
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    __table_args__ = (
        CheckConstraint(
            "kind IN ('estadistica','modelo','inferencial','xai','conclusion')", name="ck_rpt_interpretation_kind"
        ),
        CheckConstraint(
            "target_type IN ('tabla','figura','seccion','conclusion')", name="ck_rpt_interpretation_target"
        ),
    )


class RptFile(Base):
    """Archivo generado (PDF, DOCX o XLSX) con su huella de integridad."""

    __tablename__ = "rpt_files"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    report_id: Mapped[int] = mapped_column(
        ForeignKey("rpt_reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    format: Mapped[str] = mapped_column(String(10), nullable=False)
    path: Mapped[str] = mapped_column(String(400), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    sha256: Mapped[str] = mapped_column(String(64), default="")
    figure_dpi: Mapped[int] = mapped_column(Integer, default=600)
    pages: Mapped[int | None] = mapped_column(Integer)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )

    __table_args__ = (
        CheckConstraint("format IN ('pdf','docx','xlsx')", name="ck_rpt_file_format"),
    )


class RptVersion(Base):
    """Instantánea de una versión del reporte para comparar y reproducir."""

    __tablename__ = "rpt_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    report_id: Mapped[int] = mapped_column(
        ForeignKey("rpt_reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot: Mapped[dict] = mapped_column(JSONB, default=dict)
    files: Mapped[list] = mapped_column(JSONB, default=list)
    tables_count: Mapped[int] = mapped_column(Integer, default=0)
    figures_count: Mapped[int] = mapped_column(Integer, default=0)
    interpretations_count: Mapped[int] = mapped_column(Integer, default=0)
    change_note: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("report_id", "version", name="uq_rpt_version"),
    )


class RptExport(Base):
    """Historial de exportaciones, descargas y regeneraciones."""

    __tablename__ = "rpt_exports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    report_id: Mapped[int] = mapped_column(
        ForeignKey("rpt_reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    file_id: Mapped[int | None] = mapped_column(ForeignKey("rpt_files.id", ondelete="SET NULL"))
    #: exportacion | descarga | regeneracion | duplicacion | aprobacion
    action: Mapped[str] = mapped_column(String(30), nullable=False)
    format: Mapped[str] = mapped_column(String(10), default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    ip_address: Mapped[str] = mapped_column(String(60), default="")
    detail: Mapped[str] = mapped_column(Text, default="")
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )


class RptUser(Base, TimestampMixin):
    """Usuarios vinculados a un reporte (autor, revisor, aprobador)."""

    __tablename__ = "rpt_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    report_id: Mapped[int] = mapped_column(
        ForeignKey("rpt_reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    role: Mapped[str] = mapped_column(String(30), default="autor")
    notes: Mapped[str] = mapped_column(Text, default="")

    __table_args__ = (
        UniqueConstraint("report_id", "user_id", "role", name="uq_rpt_user_role"),
        CheckConstraint("role IN ('autor','revisor','aprobador')", name="ck_rpt_user_role"),
    )


# Claves foráneas a tablas de fases anteriores.
import app.models  # noqa: E402,F401
import app.models_eval  # noqa: E402,F401
import app.models_images  # noqa: E402,F401
import app.models_ml  # noqa: E402,F401
import app.models_xai  # noqa: E402,F401
