"""Generador de documentos PDF de la Fase 5 con ReportLab.

Incluye portada, índice automático (con números de página reales mediante ``multiBuild``),
encabezados y pies con numeración, tablas numeradas, figuras a 600 DPI y referencias
cruzadas desde el texto.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm, mm
from reportlab.platypus import (
    BaseDocTemplate,
    CondPageBreak,
    Frame,
    Image as RLImage,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.platypus.tableofcontents import TableOfContents

GREEN = colors.HexColor("#1a3d2b")
GREEN_MID = colors.HexColor("#2d6a4f")
PALE = colors.HexColor("#eef4f0")
GREY = colors.HexColor("#5a6b7b")


def _styles(font: str, size: int) -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("cover-title", parent=base["Title"], fontName="Helvetica-Bold",
                                fontSize=22, leading=27, textColor=GREEN, alignment=TA_CENTER),
        "subtitle": ParagraphStyle("cover-sub", parent=base["Normal"], fontName="Helvetica",
                                   fontSize=12, leading=16, textColor=GREEN_MID, alignment=TA_CENTER),
        "meta": ParagraphStyle("cover-meta", parent=base["Normal"], fontName="Helvetica",
                               fontSize=9.5, leading=14, textColor=GREY, alignment=TA_CENTER),
        "h1": ParagraphStyle("h1", parent=base["Heading1"], fontName="Helvetica-Bold", fontSize=13,
                             leading=16, textColor=GREEN, spaceBefore=10, spaceAfter=6),
        "h2": ParagraphStyle("h2", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=10.5,
                             leading=13, textColor=GREEN_MID, spaceBefore=8, spaceAfter=4),
        "body": ParagraphStyle("body", parent=base["BodyText"], fontName=font, fontSize=size, leading=size * 1.35,
                               alignment=TA_JUSTIFY, spaceAfter=4),
        "caption": ParagraphStyle("caption", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=8.2,
                                  leading=10.5, textColor=GREEN, spaceBefore=6, spaceAfter=2),
        "note": ParagraphStyle("note", parent=base["Normal"], fontName="Helvetica-Oblique", fontSize=7.2,
                               leading=9.4, textColor=GREY, spaceAfter=6),
        "cell": ParagraphStyle("cell", parent=base["Normal"], fontName=font, fontSize=6.9, leading=8.4),
        "cellh": ParagraphStyle("cellh", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=6.9,
                                leading=8.4, textColor=colors.white),
        "toc1": ParagraphStyle("toc1", parent=base["Normal"], fontName="Helvetica", fontSize=9.5, leading=15),
        "toc2": ParagraphStyle("toc2", parent=base["Normal"], fontName="Helvetica", fontSize=8.5, leading=12),
    }


class ReportDoc(BaseDocTemplate):
    """Documento con índice automático y numeración de tablas y figuras."""

    def __init__(self, filename, orientation="vertical", margins_mm=20, **kwargs):
        size = landscape(A4) if orientation == "horizontal" else A4
        super().__init__(
            filename, pagesize=size,
            leftMargin=margins_mm * mm, rightMargin=margins_mm * mm,
            topMargin=(margins_mm + 8) * mm, bottomMargin=(margins_mm + 6) * mm,
            title=kwargs.pop("title", "Informe"), author=kwargs.pop("author", "SYMOS"),
        )
        self.orientation = orientation
        self.report_title = kwargs.pop("report_title", "Informe")
        frame = Frame(self.leftMargin, self.bottomMargin, self.width, self.height, id="body")
        self.addPageTemplates([
            PageTemplate(id="portada", frames=[frame], onPage=self._cover_page),
            PageTemplate(id="cuerpo", frames=[frame], onPage=self._body_page),
        ])
        self.toc_entries: list[str] = []

    def _cover_page(self, canvas, doc):
        canvas.saveState()
        canvas.setFillColor(GREEN)
        canvas.rect(0, doc.pagesize[1] - 9 * mm, doc.pagesize[0], 9 * mm, stroke=0, fill=1)
        canvas.restoreState()

    def _body_page(self, canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor("#c9d6ce"))
        canvas.setLineWidth(0.6)
        width = doc.pagesize[0]
        canvas.line(doc.leftMargin, doc.pagesize[1] - 14 * mm, width - doc.rightMargin, doc.pagesize[1] - 14 * mm)
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(GREY)
        canvas.drawString(doc.leftMargin, doc.pagesize[1] - 12 * mm, self.report_title[:90])
        canvas.drawRightString(width - doc.rightMargin, doc.pagesize[1] - 12 * mm, "SYMOS · PRJ-12")
        canvas.line(doc.leftMargin, 12 * mm, width - doc.rightMargin, 12 * mm)
        canvas.drawString(doc.leftMargin, 8 * mm, "Documento generado automáticamente · Fase 5")
        canvas.drawRightString(width - doc.rightMargin, 8 * mm, f"Página {doc.page}")
        canvas.restoreState()

    def afterFlowable(self, flowable):
        if isinstance(flowable, Paragraph):
            style = flowable.style.name
            if style in {"h1", "h2"}:
                text = flowable.getPlainText()
                if text.strip().lower() in {"índice", "indice"}:
                    return
                level = 0 if style == "h1" else 1
                # Clave estable entre pasadas: si cambiara, el índice nunca convergería.
                key = f"{style}-{text[:70]}"
                self.canv.bookmarkPage(key)
                self.canv.addOutlineEntry(text, key, level=level, closed=False)
                self.notify("TOCEntry", (level, text, self.page, key))


def _table_flowable(table: dict, styles, available_width: float) -> Table:
    headers = [Paragraph(str(value), styles["cellh"]) for value in table["headers"]]
    rows = [[Paragraph(str(value), styles["cell"]) for value in row] for row in table["rows"]]
    flowable = Table([headers] + rows, repeatRows=1, colWidths=[available_width / len(headers)] * len(headers))
    flowable.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), GREEN_MID),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#c9d6ce")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 2.5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 2.5),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    return flowable


def build(report: dict, target: Path) -> Path:
    """Construye el PDF a partir del diccionario del reporte."""
    target.parent.mkdir(parents=True, exist_ok=True)
    styles = _styles(report.get("font_family", "Helvetica"), report.get("font_size", 10))
    document = ReportDoc(
        str(target),
        orientation=report.get("page_orientation", "vertical"),
        margins_mm=report.get("margins_mm", 20),
        title=report["title"],
        author=report.get("author", "SYMOS"),
        report_title=report["title"],
    )
    width = document.width
    story: list = []

    # Portada
    story.append(Spacer(1, 22 * mm))
    if report.get("logo_path") and Path(report["logo_path"]).is_file():
        try:
            story.append(RLImage(report["logo_path"], width=42 * mm, height=18 * mm, kind="proportional"))
            story.append(Spacer(1, 8 * mm))
        except Exception:  # noqa: BLE001
            pass
    story.append(Paragraph("SYMOS · PRJ-12", styles["meta"]))
    story.append(Spacer(1, 3 * mm))
    story.append(Paragraph("Trazabilidad digital y evaluación de riesgos ambientales", styles["subtitle"]))
    story.append(Spacer(1, 12 * mm))
    story.append(Paragraph(report["title"], styles["title"]))
    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph(report.get("subtitle", ""), styles["subtitle"]))
    story.append(Spacer(1, 18 * mm))
    meta = [
        ["Autor", report.get("author") or "—"],
        ["Institución", report.get("institution") or "—"],
        ["Tipo de informe", report.get("type_label", "")],
        ["Versión", f"v{report.get('version', 1)}"],
        ["Fases incluidas", ", ".join(str(value) for value in report.get("phases", []))],
        ["Fecha", report.get("generated_at", "")],
        ["Código", report.get("code", "")],
    ]
    meta_table = Table(
        [[Paragraph(f"<b>{key}</b>", styles["cell"]), Paragraph(str(value), styles["cell"])] for key, value in meta],
        colWidths=[38 * mm, 92 * mm],
    )
    meta_table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    story.append(meta_table)
    story.append(NextPageTemplate("cuerpo"))
    story.append(PageBreak())

    # Índice
    story.append(Paragraph("Índice", styles["h1"]))
    toc = TableOfContents()
    toc.levelStyles = [styles["toc1"], styles["toc2"]]
    toc.dotsMinLevel = 0
    story.append(toc)
    story.append(PageBreak())

    table_by_section: dict[str, list[dict]] = {}
    for table in report["tables"]:
        table_by_section.setdefault(table.get("section", ""), []).append(table)
    figure_by_section: dict[str, list[dict]] = {}
    for figure in report["figures"]:
        figure_by_section.setdefault(figure.get("section", ""), []).append(figure)

    for section in report["sections"]:
        story.append(Paragraph(section["title"], styles["h1"]))
        body = section.get("body_edited") or section["body"]
        if body:
            for paragraph in body.split("\n\n"):
                story.append(Paragraph(paragraph.replace("\n", " "), styles["body"]))
        for table in table_by_section.get(section["code"], []):
            story.append(CondPageBreak(60 * mm))
            story.append(Paragraph(f"Tabla {table['number']}. {table['title']}", styles["caption"]))
            story.append(_table_flowable(table, styles, width))
            note = (
                f"<b>Descripción:</b> {table['description']} "
                f"<b>Unidad:</b> {table['units']}. <b>n:</b> {table['sample_size']}. "
                f"<b>Fuente:</b> {table['source']}. <b>Procedimiento:</b> {table['procedure']}"
            )
            story.append(Paragraph(note, styles["note"]))
            if table.get("interpretation"):
                story.append(Paragraph(f"<b>Interpretación.</b> {table['interpretation']}", styles["body"]))
            story.append(Spacer(1, 4 * mm))
        for figure in figure_by_section.get(section["code"], []):
            story.append(CondPageBreak(70 * mm))
            story.append(Paragraph(f"Figura {figure['number']}. {figure['title']}", styles["caption"]))
            path = figure["paths"].get("png") or next(iter(figure["paths"].values()))
            if Path(path).is_file() and figure.get("width_px"):
                ratio = figure["height_px"] / figure["width_px"] if figure["width_px"] else 0.55
                fig_width = min(width, 165 * mm)
                fig_height = fig_width * ratio
                if fig_height > 110 * mm:
                    fig_height = 110 * mm
                    fig_width = fig_height / ratio if ratio else fig_width
                story.append(RLImage(path, width=fig_width, height=fig_height))
            else:
                story.append(Paragraph("(figura no disponible)", styles["note"]))
            legend = (
                f"<b>Leyenda:</b> {figure['legend']} <b>Ejes:</b> x = {figure['axes'].get('x', '—')}, "
                f"y = {figure['axes'].get('y', '—')}. <b>Unidades:</b> x = "
                f"{figure['units'].get('x', '—')}, y = {figure['units'].get('y', '—')}. "
                f"<b>Escala de color:</b> {figure['color_scale']}. <b>Fuente:</b> {figure['source']}. "
                f"<b>Exportación:</b> {figure.get('dpi', 600)} DPI."
            )
            story.append(Paragraph(legend, styles["note"]))
            if figure.get("interpretation"):
                story.append(Paragraph(f"<b>Interpretación.</b> {figure['interpretation']}", styles["body"]))
            if figure.get("limitations"):
                story.append(Paragraph(f"<b>Limitaciones.</b> {figure['limitations']}", styles["note"]))
            story.append(Spacer(1, 4 * mm))

    # Anexo: integridad
    story.append(Paragraph("Registro de integridad del informe", styles["h1"]))
    story.append(
        Paragraph(
            "Controles ejecutados antes de generar el documento. Un bloqueo impide la exportación; "
            "una advertencia se conserva y se informa.", styles["body"]
        )
    )
    checks = report.get("integrity", {}).get("checks", [])
    if checks:
        header = [Paragraph(value, styles["cellh"]) for value in ["Código", "Control", "Estado", "Detalle"]]
        rows = [[Paragraph(str(check["code"]), styles["cell"]), Paragraph(check["name"], styles["cell"]),
                 Paragraph(check["status"], styles["cell"]), Paragraph(check["detail"], styles["cell"])]
                for check in checks]
        integrity_table = Table([header] + rows, colWidths=[16 * mm, 48 * mm, 20 * mm, width - 84 * mm], repeatRows=1)
        integrity_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), GREEN_MID),
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#c9d6ce")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        story.append(integrity_table)
    story.append(Spacer(1, 4 * mm))
    story.append(
        Paragraph(
            f"Documento generado el {datetime.now().strftime('%Y-%m-%d %H:%M')} por el módulo de reportes "
            f"de la Fase 5. Versión {report.get('version', 1)}. Las cifras provienen de la base de datos de "
            "la plataforma; este documento no se actualiza automáticamente si cambian los resultados.",
            styles["note"],
        )
    )

    document.multiBuild(story)
    return target
