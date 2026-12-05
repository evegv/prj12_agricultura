"""Generador de documentos Word (.docx) editables de la Fase 5 con python-docx.

El documento resultante es completamente editable: títulos con estilos de Word, índice
automático actualizable, encabezado y pie con numeración de página, tablas reales (no
imágenes) y figuras insertadas a 600 DPI.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Mm, Pt, RGBColor

GREEN = RGBColor(0x1A, 0x3D, 0x2B)
GREEN_MID = RGBColor(0x2D, 0x6A, 0x4F)
GREY = RGBColor(0x5A, 0x6B, 0x7B)


def _field(paragraph, instruction: str) -> None:
    """Inserta un campo de Word (TOC, PAGE, NUMPAGES)."""
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instruction_element = OxmlElement("w:instrText")
    instruction_element.set(qn("xml:space"), "preserve")
    instruction_element.text = instruction
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    placeholder = OxmlElement("w:t")
    placeholder.text = "Actualice el campo para ver el resultado"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.append(begin)
    run._r.append(instruction_element)
    run._r.append(separate)
    run._r.append(placeholder)
    run._r.append(end)


def _shade(cell, color: str = "2D6A4F") -> None:
    shading = OxmlElement("w:shd")
    shading.set(qn("w:val"), "clear")
    shading.set(qn("w:color"), "auto")
    shading.set(qn("w:fill"), color)
    cell._tc.get_or_add_tcPr().append(shading)


def _configure(document: Document, font: str, size: int, orientation: str, margins_mm: float) -> None:
    section = document.sections[0]
    if orientation == "horizontal":
        section.orientation = WD_ORIENT.LANDSCAPE
        section.page_width, section.page_height = Mm(297), Mm(210)
    else:
        section.orientation = WD_ORIENT.PORTRAIT
        section.page_width, section.page_height = Mm(210), Mm(297)
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(section, side, Mm(margins_mm))
    if font in {"Helvetica", "Arial", "DejaVu Sans"}:
        font = "Calibri"  # Word no incluye Helvetica; se usa su equivalente métrico
    style = document.styles["Normal"]
    style.font.name = font
    style.font.size = Pt(size)
    style.paragraph_format.space_after = Pt(4)
    style.paragraph_format.line_spacing = 1.2
    for name, size_pt, color in (("Heading 1", 14, GREEN), ("Heading 2", 11.5, GREEN_MID), ("Title", 24, GREEN)):
        heading = document.styles[name]
        heading.font.name = font
        heading.font.size = Pt(size_pt)
        heading.font.color.rgb = color
        heading.font.bold = True


def _header_footer(document: Document, report: dict) -> None:
    section = document.sections[0]
    header = section.header.paragraphs[0]
    header.text = f"SYMOS · PRJ-12 · {report['title'][:70]}"
    header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    for run in header.runs:
        run.font.size = Pt(8)
        run.font.color.rgb = GREY
    footer = section.footer.paragraphs[0]
    footer.text = "Documento generado automáticamente · Fase 5 · página "
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _field(footer, "PAGE")
    for run in footer.runs:
        run.font.size = Pt(8)
        run.font.color.rgb = GREY


def _add_table(document: Document, table: dict) -> None:
    caption = document.add_paragraph()
    run = caption.add_run(f"Tabla {table['number']}. {table['title']}")
    run.bold = True
    run.font.size = Pt(9.5)
    run.font.color.rgb = GREEN
    caption.paragraph_format.space_before = Pt(8)
    rows = len(table["rows"]) + 1
    columns = len(table["headers"])
    word_table = document.add_table(rows=rows, cols=columns)
    word_table.style = "Table Grid"
    word_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for index, header in enumerate(table["headers"]):
        cell = word_table.cell(0, index)
        cell.text = ""
        paragraph = cell.paragraphs[0]
        run = paragraph.add_run(str(header))
        run.bold = True
        run.font.size = Pt(8)
        run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        _shade(cell)
    for row_index, row in enumerate(table["rows"], start=1):
        for column_index, value in enumerate(row):
            cell = word_table.cell(row_index, column_index)
            cell.text = ""
            run = cell.paragraphs[0].add_run(str(value))
            run.font.size = Pt(8)
    note = document.add_paragraph()
    note_run = note.add_run(
        f"Descripción: {table['description']} · Unidad: {table['units']} · n = {table['sample_size']} · "
        f"Fuente: {table['source']} · Procedimiento: {table['procedure']}"
    )
    note_run.italic = True
    note_run.font.size = Pt(7.5)
    note_run.font.color.rgb = GREY
    if table.get("interpretation"):
        interpretation = document.add_paragraph()
        interpretation.add_run("Interpretación. ").bold = True
        interpretation.add_run(table["interpretation"]).font.size = Pt(9)
    document.add_paragraph()


def _add_figure(document: Document, figure: dict) -> None:
    caption = document.add_paragraph()
    run = caption.add_run(f"Figura {figure['number']}. {figure['title']}")
    run.bold = True
    run.font.size = Pt(9.5)
    run.font.color.rgb = GREEN
    path = figure["paths"].get("png") or next(iter(figure["paths"].values()))
    if Path(path).is_file() and figure.get("width_px"):
        width_cm = 15.5
        if path.lower().endswith((".png", ".tif", ".tiff", ".jpg", ".jpeg")):
            document.add_picture(path, width=Cm(width_cm))
            document.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    legend = document.add_paragraph()
    legend_run = legend.add_run(
        f"Leyenda: {figure['legend']} · Ejes: x = {figure['axes'].get('x', '—')}, "
        f"y = {figure['axes'].get('y', '—')} · Exportación: {figure.get('dpi', 600)} DPI · Fuente: {figure['source']}"
    )
    legend_run.italic = True
    legend_run.font.size = Pt(7.5)
    legend_run.font.color.rgb = GREY
    if figure.get("interpretation"):
        interpretation = document.add_paragraph()
        interpretation.add_run("Interpretación. ").bold = True
        interpretation.add_run(figure["interpretation"]).font.size = Pt(9)
    if figure.get("limitations"):
        limitations = document.add_paragraph()
        limitations.add_run("Limitaciones. ").bold = True
        limitations.add_run(figure["limitations"]).font.size = Pt(8)
        limitations.runs[-1].font.color.rgb = GREY
    document.add_paragraph()


def build(report: dict, target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    document = Document()
    _configure(
        document,
        report.get("font_family", "Calibri"),
        report.get("font_size", 10),
        report.get("page_orientation", "vertical"),
        report.get("margins_mm", 20),
    )
    _header_footer(document, report)

    # Portada
    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run("SYMOS · PRJ-12")
    run.bold = True
    run.font.size = Pt(11)
    run.font.color.rgb = GREEN_MID
    document.add_paragraph()
    cover = document.add_paragraph()
    cover.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cover_run = cover.add_run(report["title"])
    cover_run.bold = True
    cover_run.font.size = Pt(24)
    cover_run.font.color.rgb = GREEN
    subtitle = document.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.add_run(report.get("subtitle", "")).font.size = Pt(12)
    document.add_paragraph()
    for label, value in (
        ("Autor", report.get("author") or "—"),
        ("Institución", report.get("institution") or "—"),
        ("Tipo de informe", report.get("type_label", "")),
        ("Versión", f"v{report.get('version', 1)}"),
        ("Fases incluidas", ", ".join(str(item) for item in report.get("phases", []))),
        ("Fecha", report.get("generated_at", "")),
        ("Código", report.get("code", "")),
    ):
        paragraph = document.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        label_run = paragraph.add_run(f"{label}: ")
        label_run.bold = True
        label_run.font.size = Pt(10)
        paragraph.add_run(str(value)).font.size = Pt(10)
    document.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    # Índice
    document.add_heading("Índice", level=1)
    toc_paragraph = document.add_paragraph()
    _field(toc_paragraph, 'TOC \\o "1-2" \\h \\z \\u')
    document.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    table_by_section: dict[str, list[dict]] = {}
    for table in report["tables"]:
        table_by_section.setdefault(table.get("section", ""), []).append(table)
    figure_by_section: dict[str, list[dict]] = {}
    for figure in report["figures"]:
        figure_by_section.setdefault(figure.get("section", ""), []).append(figure)

    for section in report["sections"]:
        document.add_heading(section["title"], level=1)
        body = section.get("body_edited") or section["body"]
        for paragraph in body.split("\n\n"):
            if paragraph.strip():
                document.add_paragraph(paragraph.replace("\n", " "))
        for table in table_by_section.get(section["code"], []):
            _add_table(document, table)
        for figure in figure_by_section.get(section["code"], []):
            _add_figure(document, figure)

    document.add_heading("Registro de integridad del informe", level=1)
    for check in report.get("integrity", {}).get("checks", []):
        paragraph = document.add_paragraph(style="List Bullet")
        paragraph.add_run(f"{check['code']} · {check['name']} — {check['status']}: ").bold = True
        paragraph.add_run(check["detail"]).font.size = Pt(9)
    note = document.add_paragraph()
    note_run = note.add_run(
        f"Documento generado el {datetime.now().strftime('%Y-%m-%d %H:%M')} · versión "
        f"{report.get('version', 1)} · las cifras provienen de la base de datos de la plataforma."
    )
    note_run.italic = True
    note_run.font.size = Pt(8)
    note_run.font.color.rgb = GREY

    document.save(target)
    return target
