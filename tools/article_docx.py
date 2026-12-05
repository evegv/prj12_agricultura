"""Composición del artículo en DOCX respetando la plantilla institucional.

Toma los estilos base de Plantilla.docx (Calibri, jerarquía de títulos) y los
ajusta a un manuscrito A4 de una columna, con tablas y figuras numeradas.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent

# Plantilla institucional: se usa si está disponible en el repositorio o en la
# ruta indicada por la variable de entorno SYMOS_TEMPLATE. Sin plantilla, el
# documento se compone con el estilo por defecto de Word.
TEMPLATE = Path(
    os.environ.get("SYMOS_TEMPLATE")
    or (ROOT / "docs" / "referencias" / "Plantilla.docx")
)

INK = RGBColor(0x1A, 0x3D, 0x2B)
INK_SOFT = RGBColor(0x2D, 0x6A, 0x4F)
GREY = RGBColor(0x5A, 0x6B, 0x7B)
BODY_FONT = "Calibri"
BODY_SIZE = Pt(10.5)


def _set_cell_background(cell, hex_color: str) -> None:
    shading = OxmlElement("w:shd")
    shading.set(qn("w:val"), "clear")
    shading.set(qn("w:color"), "auto")
    shading.set(qn("w:fill"), hex_color)
    cell._tc.get_or_add_tcPr().append(shading)


def _set_cell_margins(cell, top: int = 40, bottom: int = 40, left: int = 80, right: int = 80) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    mar = OxmlElement("w:tcMar")
    for side, value in (("top", top), ("bottom", bottom), ("start", left), ("end", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")
        mar.append(node)
    tc_pr.append(mar)


def _set_table_borders(table, color: str = "C7D2CB", size: int = 4) -> None:
    tbl_pr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        element = OxmlElement(f"w:{edge}")
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), str(size))
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), color)
        borders.append(element)
    tbl_pr.append(borders)


def _repeat_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    header = OxmlElement("w:tblHeader")
    header.set(qn("w:val"), "true")
    tr_pr.append(header)


def _fixed_layout(table) -> None:
    """Fuerza el ancho de columnas (sin esto LibreOffice reparte por igual)."""
    tbl_pr = table._tbl.tblPr
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tbl_pr.append(layout)
    # ancho total de la tabla
    width = OxmlElement("w:tblW")
    width.set(qn("w:w"), str(int(sum(col.width.twips for col in table.columns))))
    width.set(qn("w:type"), "dxa")
    tbl_pr.append(width)


def _no_split(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    tr_pr.append(OxmlElement("w:cantSplit"))


def _add_page_number(paragraph) -> None:
    run = paragraph.add_run()
    field_begin = OxmlElement("w:fldChar")
    field_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = "PAGE"
    field_end = OxmlElement("w:fldChar")
    field_end.set(qn("w:fldCharType"), "end")
    run._r.append(field_begin)
    run._r.append(instr)
    run._r.append(field_end)


class ArticleBuilder:
    """Construye el documento a partir de una lista de bloques tipados."""

    def __init__(self) -> None:
        self.doc = Document(str(TEMPLATE)) if TEMPLATE.is_file() else Document()
        if not TEMPLATE.is_file():
            print(f"Aviso: no se encontró la plantilla {TEMPLATE}; se usa el estilo por defecto.")
        self._reset_body()
        self._configure_styles()
        self._configure_page()
        self.counter = {"tabla": 0, "figura": 0}

    # ------------------------------------------------------------------
    # Configuración
    # ------------------------------------------------------------------
    def _reset_body(self) -> None:
        body = self.doc.element.body
        for child in list(body):
            if child.tag == qn("w:sectPr"):
                continue
            body.remove(child)
        # conserva una sola sección con la configuración de página final
        while len(self.doc.sections) > 1:
            section = self.doc.sections[-1]
            section._sectPr.getparent().remove(section._sectPr)

    def _configure_page(self) -> None:
        section = self.doc.sections[0]
        section.orientation = 0
        section.page_width = Cm(21.0)
        section.page_height = Cm(29.7)
        section.top_margin = Cm(2.4)
        section.bottom_margin = Cm(2.4)
        section.left_margin = Cm(2.6)
        section.right_margin = Cm(2.6)
        section.header_distance = Cm(1.2)
        section.footer_distance = Cm(1.2)

        header = section.header.paragraphs[0]
        header.text = "SYMOS · Trazabilidad digital y evaluación de riesgos ambientales en cadenas agroproductivas"
        header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        for run in header.runs:
            run.font.size = Pt(7.5)
            run.font.color.rgb = GREY
            run.font.name = BODY_FONT

        footer = section.footer.paragraphs[0]
        footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = footer.add_run("Artículo de investigación · ")
        run.font.size = Pt(7.5)
        run.font.color.rgb = GREY
        page_run = footer.add_run()
        page_run.font.size = Pt(7.5)
        page_run.font.color.rgb = GREY
        _add_page_number(footer)

    def _configure_styles(self) -> None:
        styles = self.doc.styles

        normal = styles["Normal"]
        normal.font.name = BODY_FONT
        normal.font.size = BODY_SIZE
        normal.font.color.rgb = RGBColor(0x1F, 0x29, 0x33)
        normal.paragraph_format.space_before = Pt(0)
        normal.paragraph_format.space_after = Pt(6)
        normal.paragraph_format.line_spacing = 1.15

        body = styles["Body Text"]
        body.font.name = BODY_FONT
        body.font.size = BODY_SIZE
        body.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        body.paragraph_format.space_after = Pt(6)
        body.paragraph_format.line_spacing = 1.15

        h1 = styles["Heading 1"]
        h1.font.name = BODY_FONT
        h1.font.size = Pt(13)
        h1.font.bold = True
        h1.font.color.rgb = INK
        h1.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        h1.paragraph_format.left_indent = Cm(0)
        h1.paragraph_format.right_indent = Cm(0)
        h1.paragraph_format.space_before = Pt(14)
        h1.paragraph_format.space_after = Pt(5)
        h1.paragraph_format.keep_with_next = True

        h2 = styles["Heading 2"]
        h2.font.name = BODY_FONT
        h2.font.size = Pt(11.5)
        h2.font.bold = True
        h2.font.color.rgb = INK_SOFT
        h2.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        h2.paragraph_format.left_indent = Cm(0)
        h2.paragraph_format.right_indent = Cm(0)
        h2.paragraph_format.space_before = Pt(10)
        h2.paragraph_format.space_after = Pt(3)
        h2.paragraph_format.keep_with_next = True

    # ------------------------------------------------------------------
    # Utilidades de texto
    # ------------------------------------------------------------------
    @staticmethod
    def _add_runs(paragraph, text: str, base_size: Pt | None = None, italic: bool = False) -> None:
        """Interpreta **negrita** y *cursiva* simples."""
        tokens = re.split(r"(\*\*[^*]+\*\*|\*[^*]+\*)", text)
        for token in tokens:
            if not token:
                continue
            if token.startswith("**") and token.endswith("**"):
                run = paragraph.add_run(token[2:-2])
                run.bold = True
            elif token.startswith("*") and token.endswith("*") and len(token) > 2:
                run = paragraph.add_run(token[1:-1])
                run.italic = True
            else:
                run = paragraph.add_run(token)
            if italic:
                run.italic = True
            if base_size:
                run.font.size = base_size

    def p(self, text: str, style: str = "Body Text", size: Pt | None = None,
          space_after: int = 6, align=None, italic: bool = False, bold: bool = False) -> None:
        paragraph = self.doc.add_paragraph(style=style)
        self._add_runs(paragraph, text, base_size=size, italic=italic)
        if bold:
            for run in paragraph.runs:
                run.bold = True
        paragraph.paragraph_format.space_after = Pt(space_after)
        if align is not None:
            paragraph.alignment = align
        return paragraph

    def h1(self, text: str) -> None:
        paragraph = self.doc.add_heading(text, level=1)
        paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT

    def h2(self, text: str) -> None:
        paragraph = self.doc.add_heading(text, level=2)
        paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT

    def bullets(self, items: list[str], style: str = "Body Text") -> None:
        """Lista con viñeta manual (la plantilla no define estilos de lista)."""
        for item in items:
            paragraph = self.doc.add_paragraph(style=style)
            paragraph.paragraph_format.left_indent = Cm(0.75)
            paragraph.paragraph_format.first_line_indent = Cm(-0.4)
            paragraph.paragraph_format.space_after = Pt(3)
            paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            bullet = paragraph.add_run("•\u00a0")
            bullet.font.size = BODY_SIZE
            bullet.font.color.rgb = INK_SOFT
            bullet.bold = True
            self._add_runs(paragraph, item, base_size=BODY_SIZE)

    def page_break(self) -> None:
        self.doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    # ------------------------------------------------------------------
    # Elementos compuestos
    # ------------------------------------------------------------------
    def title_block(self, title: str, kicker: str, authors: list[str], affiliations: list[str],
                    corresponding: str, subtitle: str | None = None) -> None:
        kicker_paragraph = self.p(kicker, style="Normal", size=Pt(9), align=WD_ALIGN_PARAGRAPH.CENTER,
                                  space_after=2)
        for run in kicker_paragraph.runs:
            run.font.color.rgb = INK_SOFT
            run.font.bold = True

        title_paragraph = self.doc.add_paragraph()
        title_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        title_paragraph.paragraph_format.space_after = Pt(4 if subtitle else 8)
        title_paragraph.paragraph_format.line_spacing = 1.05
        run = title_paragraph.add_run(title)
        run.bold = True
        run.font.size = Pt(19)
        run.font.name = BODY_FONT
        run.font.color.rgb = INK

        if subtitle:
            subtitle_paragraph = self.doc.add_paragraph()
            subtitle_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            subtitle_paragraph.paragraph_format.space_after = Pt(8)
            subtitle_paragraph.paragraph_format.line_spacing = 1.1
            subtitle_run = subtitle_paragraph.add_run(subtitle)
            subtitle_run.font.size = Pt(13)
            subtitle_run.font.name = BODY_FONT
            subtitle_run.font.color.rgb = INK_SOFT
            subtitle_run.italic = True

        for line in authors:
            paragraph = self.p(line, style="Normal", size=Pt(10.5), align=WD_ALIGN_PARAGRAPH.CENTER,
                               space_after=1)
            for run in paragraph.runs:
                run.font.color.rgb = RGBColor(0x1F, 0x29, 0x33)

        for line in affiliations:
            paragraph = self.p(line, style="Normal", size=Pt(8.5), align=WD_ALIGN_PARAGRAPH.CENTER,
                               space_after=1, italic=True)
            for run in paragraph.runs:
                run.font.color.rgb = GREY

        paragraph = self.p(corresponding, style="Normal", size=Pt(8.5),
                           align=WD_ALIGN_PARAGRAPH.CENTER, space_after=10)
        for run in paragraph.runs:
            run.font.color.rgb = GREY

    def abstract(self, label: str, parts: list[tuple[str, str]]) -> None:
        table = self.doc.add_table(rows=1, cols=1)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_borders(table, color="D8E6DC", size=6)
        cell = table.rows[0].cells[0]
        _set_cell_background(cell, "F3F8F4")
        _set_cell_margins(cell, top=120, bottom=120, left=160, right=160)

        paragraph = cell.paragraphs[0]
        paragraph.paragraph_format.space_after = Pt(4)
        run = paragraph.add_run(label)
        run.bold = True
        run.font.size = Pt(10.5)
        run.font.color.rgb = INK
        run.font.name = BODY_FONT

        for key, value in parts:
            paragraph = cell.add_paragraph()
            paragraph.paragraph_format.space_after = Pt(3)
            paragraph.paragraph_format.line_spacing = 1.1
            paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            bold_run = paragraph.add_run(f"{key}: ")
            bold_run.bold = True
            bold_run.font.size = Pt(9)
            bold_run.font.color.rgb = INK_SOFT
            bold_run.font.name = BODY_FONT
            self._add_runs(paragraph, value, base_size=Pt(9))

        self.doc.add_paragraph().paragraph_format.space_after = Pt(2)

    def keywords(self, label: str, value: str) -> None:
        paragraph = self.doc.add_paragraph(style="Normal")
        paragraph.paragraph_format.space_after = Pt(8)
        paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        run = paragraph.add_run(f"{label}: ")
        run.bold = True
        run.font.size = Pt(9)
        run.font.color.rgb = INK
        run.font.name = BODY_FONT
        value_run = paragraph.add_run(value)
        value_run.font.size = Pt(9)
        value_run.italic = True
        value_run.font.name = BODY_FONT

    def highlights(self, title: str, items: list[str]) -> None:
        table = self.doc.add_table(rows=1, cols=1)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_borders(table, color="C7D2CB", size=6)
        cell = table.rows[0].cells[0]
        _set_cell_background(cell, "FBF9F4")
        _set_cell_margins(cell, top=110, bottom=110, left=160, right=160)

        paragraph = cell.paragraphs[0]
        paragraph.paragraph_format.space_after = Pt(3)
        run = paragraph.add_run(title)
        run.bold = True
        run.font.size = Pt(9.5)
        run.font.color.rgb = INK
        run.font.name = BODY_FONT

        for item in items:
            paragraph = cell.add_paragraph()
            paragraph.paragraph_format.space_after = Pt(1)
            paragraph.paragraph_format.left_indent = Cm(0.5)
            paragraph.paragraph_format.first_line_indent = Cm(-0.32)
            bullet = paragraph.add_run("•\u00a0")
            bullet.font.size = Pt(8.5)
            bullet.font.color.rgb = INK_SOFT
            bullet.bold = True
            self._add_runs(paragraph, item, base_size=Pt(8.5))

        self.doc.add_paragraph().paragraph_format.space_after = Pt(2)

    def table(self, caption: str, headers: list[str], rows: list[list[str]],
              widths_cm: list[float] | None = None, note: str | None = None,
              font_size: float = 8.0, first_col_bold: bool = False) -> None:
        self.counter["tabla"] += 1
        number = self.counter["tabla"]

        caption_paragraph = self.doc.add_paragraph()
        caption_paragraph.paragraph_format.space_before = Pt(8)
        caption_paragraph.paragraph_format.space_after = Pt(3)
        caption_paragraph.paragraph_format.keep_with_next = True
        run = caption_paragraph.add_run(f"Tabla {number}. ")
        run.bold = True
        run.font.size = Pt(8.5)
        run.font.color.rgb = INK
        self._add_runs(caption_paragraph, caption, base_size=Pt(8.5))
        for run in caption_paragraph.runs:
            if run.font.color.rgb is None:
                run.font.color.rgb = INK

        table = self.doc.add_table(rows=1, cols=len(headers))
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = False
        _set_table_borders(table)
        header_row = table.rows[0]
        _repeat_header(header_row)
        for index, header in enumerate(headers):
            cell = header_row.cells[index]
            cell.text = ""
            paragraph = cell.paragraphs[0]
            paragraph.paragraph_format.space_after = Pt(0)
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = paragraph.add_run(header)
            run.bold = True
            run.font.size = Pt(font_size)
            run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
            run.font.name = BODY_FONT
            _set_cell_background(cell, "1A3D2B")
            _set_cell_margins(cell)

        for row_index, row in enumerate(rows):
            cells = table.add_row().cells
            for index, value in enumerate(row):
                cell = cells[index]
                cell.text = ""
                paragraph = cell.paragraphs[0]
                paragraph.paragraph_format.space_after = Pt(0)
                paragraph.alignment = (
                    WD_ALIGN_PARAGRAPH.LEFT if index == 0 else WD_ALIGN_PARAGRAPH.CENTER
                )
                run = paragraph.add_run(str(value))
                run.font.size = Pt(font_size)
                run.font.name = BODY_FONT
                if first_col_bold and index == 0:
                    run.bold = True
                _set_cell_margins(cell)
                if row_index % 2 == 1:
                    _set_cell_background(cell, "F6FAF7")

        if widths_cm:
            for index, width in enumerate(widths_cm):
                table.columns[index].width = Cm(width)
            _fixed_layout(table)
            for row in table.rows:
                for index, width in enumerate(widths_cm):
                    row.cells[index].width = Cm(width)
        for row in table.rows:
            _no_split(row)

        if note:
            note_paragraph = self.doc.add_paragraph()
            note_paragraph.paragraph_format.space_before = Pt(2)
            note_paragraph.paragraph_format.space_after = Pt(10)
            self._add_runs(note_paragraph, note, base_size=Pt(7.2))
            for run in note_paragraph.runs:
                run.font.color.rgb = GREY
                run.italic = True
        else:
            self.doc.add_paragraph().paragraph_format.space_after = Pt(4)

    def figure(self, image_path: str, caption: str, note: str | None = None,
               width_cm: float = 15.0) -> None:
        self.counter["figura"] += 1
        number = self.counter["figura"]
        path = Path(image_path)
        if not path.exists():
            raise FileNotFoundError(f"No existe la figura: {image_path}")

        paragraph = self.doc.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.space_before = Pt(6)
        paragraph.paragraph_format.space_after = Pt(3)
        paragraph.paragraph_format.keep_with_next = True
        paragraph.add_run().add_picture(str(path), width=Cm(width_cm))

        caption_paragraph = self.doc.add_paragraph()
        caption_paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        caption_paragraph.paragraph_format.space_after = Pt(2)
        run = caption_paragraph.add_run(f"Figura {number}. ")
        run.bold = True
        run.font.size = Pt(8.5)
        run.font.color.rgb = INK
        self._add_runs(caption_paragraph, caption, base_size=Pt(8.5))
        for run in caption_paragraph.runs:
            if run.font.color.rgb is None:
                run.font.color.rgb = INK

        if note:
            note_paragraph = self.doc.add_paragraph()
            note_paragraph.paragraph_format.space_after = Pt(10)
            self._add_runs(note_paragraph, note, base_size=Pt(7.2))
            for run in note_paragraph.runs:
                run.font.color.rgb = GREY
                run.italic = True
        else:
            self.doc.add_paragraph().paragraph_format.space_after = Pt(6)

    def references(self, items: list[str]) -> None:
        for item in items:
            paragraph = self.doc.add_paragraph(style="Normal")
            paragraph.paragraph_format.left_indent = Cm(0.75)
            paragraph.paragraph_format.first_line_indent = Cm(-0.75)
            paragraph.paragraph_format.space_after = Pt(4)
            paragraph.paragraph_format.line_spacing = 1.0
            self._add_runs(paragraph, item, base_size=Pt(8.5))

    def save(self, path: str) -> str:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.doc.save(path)
        return path
