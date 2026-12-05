"""Exportación de metadatos y reportes del análisis estadístico (Fase 1).

Genera:
* metadatos en CSV y Excel (Módulo 02);
* reporte del análisis en Excel (una hoja por tabla + descriptiva + interpretaciones),
  CSV consolidado y PDF con tablas, figuras e interpretaciones (Módulo 05).

Los reportes incluyen fecha de generación, dataset, número de registros, tablas,
gráficos, interpretaciones y notas metodológicas.
"""
from __future__ import annotations

import csv
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from openpyxl import Workbook  # noqa: E402
from openpyxl.styles import Alignment, Font, PatternFill  # noqa: E402
from openpyxl.utils import get_column_letter  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.enums import TA_CENTER  # noqa: E402
from reportlab.lib.pagesizes import A4, landscape  # noqa: E402
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # noqa: E402
from reportlab.lib.units import cm  # noqa: E402
from reportlab.platypus import (  # noqa: E402
    Image as RLImage,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

GREEN = colors.HexColor("#1a3d2b")
GREEN_MID = colors.HexColor("#2d6a4f")
PALE = colors.HexColor("#e8f0ea")
GREY = colors.HexColor("#5a6b7b")

METADATA_COLUMNS: list[tuple[str, str]] = [
    ("uid", "ID"),
    ("filename", "Archivo"),
    ("dataset_code", "Dataset"),
    ("category", "Categoría"),
    ("subcategory", "Subcategoría"),
    ("group", "Grupo"),
    ("label", "Etiqueta"),
    ("description", "Descripción"),
    ("capture_date", "Fecha de captura"),
    ("added_at", "Fecha de incorporación"),
    ("source", "Fuente"),
    ("territory", "Territorio"),
    ("latitude", "Latitud"),
    ("longitude", "Longitud"),
    ("altitude", "Altitud"),
    ("crs", "CRS"),
    ("spatial_resolution", "Resolución espacial"),
    ("satellite_date", "Fecha satelital"),
    ("platform", "Plataforma / sensor"),
    ("observations", "Observaciones"),
    ("validation_status", "Estado de validación"),
    ("completeness_pct", "Completitud (%)"),
    ("format", "Formato"),
    ("width", "Ancho (px)"),
    ("height", "Alto (px)"),
    ("size_kb", "Peso (KB)"),
    ("sha256", "SHA-256"),
]


def metadata_rows(items: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{key: item.get(key) for key, _ in METADATA_COLUMNS} for item in items]


def write_metadata_csv(rows: list[dict[str, Any]], target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow([label for _, label in METADATA_COLUMNS])
        for row in rows:
            writer.writerow([row.get(key, "") for key, _ in METADATA_COLUMNS])
    return target


def write_metadata_xlsx(rows: list[dict[str, Any]], target: Path, title: str) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Metadatos"
    sheet.append([title])
    sheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(METADATA_COLUMNS))
    sheet["A1"].font = Font(bold=True, size=13, color="1A3D2B")
    sheet["A1"].alignment = Alignment(horizontal="center")
    sheet.append([f"Generado el {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} · {len(rows)} registros"])
    sheet.merge_cells(start_row=2, start_column=1, end_row=2, end_column=len(METADATA_COLUMNS))
    sheet["A2"].font = Font(italic=True, size=9, color="5A6B7B")
    header_row = 4
    sheet.append([])
    sheet.append([label for _, label in METADATA_COLUMNS])
    for cell in sheet[header_row]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="2D6A4F")
        cell.alignment = Alignment(horizontal="center", wrap_text=True)
    for row in rows:
        sheet.append([row.get(key, "") for key, _ in METADATA_COLUMNS])
    for index, (_, label) in enumerate(METADATA_COLUMNS, start=1):
        width = max(12, min(45, len(label) + 4))
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.freeze_panes = f"A{header_row + 1}"
    workbook.save(target)
    return target


# ---------------------------------------------------------------------------
# Reporte del análisis estadístico
# ---------------------------------------------------------------------------
def write_analysis_xlsx(analysis: dict[str, Any], target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    cover = workbook.active
    cover.title = "Portada"
    cover["A1"] = "SYMOS · Fase 1 · Análisis estadístico descriptivo"
    cover["A1"].font = Font(bold=True, size=15, color="1A3D2B")
    dataset = analysis["dataset"]
    rows = [
        ("Dataset", f"{dataset['code']} — {dataset['name']}"),
        ("Registros analizados", analysis["records"]),
        ("Generado el", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")),
        ("Fuente de los datos", analysis["notes"]["source"]),
        ("Tipo de dato", analysis["dataset_meta"]["source_type"]),
        ("Advertencia", "Resultados descriptivos; no demuestran causalidad ni riesgos ambientales."),
    ]
    for index, (label, value) in enumerate(rows, start=3):
        cover[f"A{index}"] = label
        cover[f"A{index}"].font = Font(bold=True)
        cover[f"B{index}"] = value
    cover.column_dimensions["A"].width = 26
    cover.column_dimensions["B"].width = 80

    for table in analysis["tables"]:
        sheet = workbook.create_sheet(title=table["id"])
        sheet.append([f"{table['id']}. {table['title']}"])
        sheet["A1"].font = Font(bold=True, size=12, color="1A3D2B")
        sheet.append([f"Unidad: {table['unit']} · Fuente: {table['source']} · Total: {table['total']}"])
        sheet["A2"].font = Font(italic=True, size=9, color="5A6B7B")
        sheet.append([])
        sheet.append(table["columns"])
        for cell in sheet[4]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="2D6A4F")
        for row in table["rows"]:
            sheet.append(list(row))
        for index in range(1, len(table["columns"]) + 1):
            sheet.column_dimensions[get_column_letter(index)].width = 22

    stats = workbook.create_sheet(title="Descriptiva")
    stats.append(["Variable", "Unidad", "n", "Media", "Mediana", "Moda", "Mín.", "Máx.", "Desv.", "Varianza", "Q1", "Q3", "IQR", "Atípicos"])
    for cell in stats[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="2D6A4F")
    for row in analysis["descriptive"]:
        stats.append([
            row["label"], row["unit"], row["n"], row["mean"], row["median"], row["mode"],
            row["min"], row["max"], row["std"], row["variance"], row["q1"], row["q3"],
            row["iqr"], row["outliers"],
        ])

    interp = workbook.create_sheet(title="Interpretaciones")
    interp.append(["ID", "Título", "Tablas", "Interpretación"])
    for cell in interp[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="2D6A4F")
    for item in analysis["interpretations"]:
        interp.append([item["id"], item["title"], ", ".join(item["tables"]), item["text"]])
    interp.column_dimensions["A"].width = 8
    interp.column_dimensions["B"].width = 30
    interp.column_dimensions["C"].width = 18
    interp.column_dimensions["D"].width = 110
    for row in interp.iter_rows(min_row=2, min_col=4, max_col=4):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")

    method = workbook.create_sheet(title="Metodología")
    explain = analysis["explainability"]
    method.append(["Fórmulas utilizadas"])
    method["A1"].font = Font(bold=True, size=12)
    for formula in explain["formulas"]:
        method.append([formula["name"], formula["formula"]])
    method.append([])
    method.append(["Tratamiento de valores faltantes", explain["missing_handling"]])
    method.append(["Método de agrupamiento", explain["grouping"]])
    method.append(["Justificación de alertas", explain["alert_justification"]])
    for limitation in explain["limitations"]:
        method.append(["Limitación", limitation])
    method.column_dimensions["A"].width = 34
    method.column_dimensions["B"].width = 100

    workbook.save(target)
    return target


def write_analysis_csv(analysis: dict[str, Any], target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(["Reporte", "Tabla", "Título", "Valor", "Frecuencia", "Porcentaje"])
        for table in analysis["tables"]:
            for row in table["rows"]:
                padded = list(row) + [""] * (3 - len(row))
                writer.writerow([analysis["dataset"]["code"], table["id"], table["title"], *padded[:3]])
        writer.writerow([])
        writer.writerow(["Descr.", "Variable", "n", "Media", "Mediana", "Desv. estándar"])
        for row in analysis["descriptive"]:
            writer.writerow(["descriptiva", row["label"], row["n"], row["mean"], row["median"], row["std"]])
    return target


# ---------------------------------------------------------------------------
# Figuras para el PDF
# ---------------------------------------------------------------------------
def render_figures(analysis: dict[str, Any], directory: Path, limit: int = 4) -> list[dict[str, str]]:
    """Dibuja con Matplotlib las figuras principales del análisis."""
    directory.mkdir(parents=True, exist_ok=True)
    figures: list[dict[str, str]] = []
    for chart in analysis["charts"]:
        if len(figures) >= limit:
            break
        data = chart.get("data") or []
        if not data:
            continue
        path = directory / f"{analysis['dataset']['code']}_{chart['id']}.png"
        try:
            fig, axis = plt.subplots(figsize=(7.4, 3.4), dpi=170)
            if chart["kind"] == "bar":
                names = [item["name"] for item in data]
                values = [item["value"] for item in data]
                axis.bar(names, values, color="#2d6a4f")
                axis.set_ylabel("Imágenes")
                axis.tick_params(axis="x", rotation=20)
            elif chart["kind"] == "pie":
                names = [item["name"] for item in data]
                values = [item["value"] for item in data]
                axis.pie(values, labels=names, autopct="%1.1f%%", colors=plt.cm.Greens(range(40, 200, 40)))
                axis.axis("equal")
            elif chart["kind"] == "histogram":
                names = [item["name"] for item in data]
                values = [item["value"] for item in data]
                axis.bar(names, values, color="#58a377")
                axis.set_ylabel("Frecuencia")
                axis.tick_params(axis="x", rotation=25)
                axis.set_xlabel("KB")
            elif chart["kind"] == "boxplot":
                names = [item["name"] for item in data]
                axis.boxplot(
                    [[item["min"], item["q1"], item["median"], item["q3"], item["max"]] for item in data],
                    tick_labels=names,
                    patch_artist=True,
                    boxprops={"facecolor": "#8bc3a0"},
                    medianprops={"color": "#1a3d2b"},
                )
                axis.set_ylabel("KB")
                axis.tick_params(axis="x", rotation=20)
            else:
                plt.close(fig)
                continue
            axis.set_title(f"{chart['id']}. {chart['title']}", fontsize=9, color="#1a3d2b")
            axis.grid(axis="y", alpha=0.25)
            fig.tight_layout()
            fig.savefig(path, bbox_inches="tight", facecolor="white")
            plt.close(fig)
            figures.append({"id": chart["id"], "title": chart["title"], "path": str(path)})
        except Exception:  # noqa: BLE001 - una figura fallida no invalida el reporte
            plt.close("all")
            continue
    return figures


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------
def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("t", parent=base["Title"], fontName="Helvetica-Bold", fontSize=16, textColor=GREEN, alignment=TA_CENTER),
        "sub": ParagraphStyle("s", parent=base["Normal"], fontName="Helvetica", fontSize=9, textColor=GREY, alignment=TA_CENTER),
        "h1": ParagraphStyle("h1", parent=base["Heading1"], fontName="Helvetica-Bold", fontSize=11.5, textColor=GREEN, spaceBefore=8, spaceAfter=4),
        "h2": ParagraphStyle("h2", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=9.5, textColor=GREEN_MID, spaceBefore=6, spaceAfter=2),
        "body": ParagraphStyle("b", parent=base["BodyText"], fontName="Helvetica", fontSize=8.4, leading=11.2, alignment=0),
        "note": ParagraphStyle("n", parent=base["BodyText"], fontName="Helvetica-Oblique", fontSize=7.6, leading=10, textColor=GREY),
        "cell": ParagraphStyle("c", parent=base["BodyText"], fontName="Helvetica", fontSize=7.4, leading=9),
        "cellh": ParagraphStyle("ch", parent=base["BodyText"], fontName="Helvetica-Bold", fontSize=7.4, leading=9, textColor=colors.white),
    }


def _table_flowable(table: dict[str, Any], styles: dict[str, ParagraphStyle]) -> Table:
    header = [Paragraph(str(column), styles["cellh"]) for column in table["columns"]]
    body = [[Paragraph(str(cell), styles["cell"]) for cell in row] for row in table["rows"][:60]]
    widths = None
    flowable = Table([header] + body, colWidths=widths, repeatRows=1)
    flowable.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), GREEN_MID),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#c9d6ce")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    return flowable


def write_analysis_pdf(analysis: dict[str, Any], target: Path, figures: list[dict[str, str]] | None = None) -> Path:
    """Reporte PDF con tablas, figuras, interpretaciones y metodología."""
    target.parent.mkdir(parents=True, exist_ok=True)
    styles = _styles()
    document = SimpleDocTemplate(
        str(target),
        pagesize=landscape(A4),
        leftMargin=1.6 * cm,
        rightMargin=1.6 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.4 * cm,
        title=f"SYMOS · Análisis descriptivo · {analysis['dataset']['code']}",
        author="SYMOS",
    )
    dataset = analysis["dataset"]
    story: list[Any] = [
        Paragraph("SYMOS · Fase 1 · Reporte de análisis estadístico descriptivo", styles["title"]),
        Paragraph(
            f"Dataset {dataset['code']} — {dataset['name']} · {analysis['records']} registros · "
            f"generado el {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
            styles["sub"],
        ),
        Spacer(1, 6),
    ]
    warnings = analysis["notes"].get("warnings") or []
    for warning in warnings + [analysis["dataset_meta"].get("license") or ""]:
        if warning:
            story.append(Paragraph(f"<b>Aviso:</b> {warning}", styles["note"]))
    story.append(Spacer(1, 4))

    interpretations = analysis["interpretations"]
    for table in analysis["tables"]:
        story.append(Paragraph(f"Tabla {table['id']}. {table['title']}", styles["h1"]))
        story.append(
            Paragraph(
                f"Unidad: {table['unit']} · Fuente: {table['source']} · Total: {table['total']} registros",
                styles["note"],
            )
        )
        story.append(Spacer(1, 2))
        story.append(_table_flowable(table, styles))
        for item in interpretations:
            if table["id"] in item["tables"]:
                story.append(Paragraph(f"<b>Interpretación {item['id']}.</b> {item['text']}", styles["body"]))
                break
        story.append(Spacer(1, 8))

    if figures:
        story.append(PageBreak())
        story.append(Paragraph("Figuras del análisis", styles["h1"]))
        for figure in figures:
            story.append(Paragraph(f"Figura {figure['id']}. {figure['title']}", styles["h2"]))
            story.append(RLImage(figure["path"], width=17 * cm, height=7.8 * cm, kind="proportional"))
            story.append(Paragraph("Fuente: elaboración propia sobre el dataset analizado.", styles["note"]))
            story.append(Spacer(1, 6))

    story.append(PageBreak())
    story.append(Paragraph("Interpretación de resultados", styles["h1"]))
    for item in interpretations:
        story.append(Paragraph(f"<b>{item['id']}. {item['title']}.</b> {item['text']}", styles["body"]))
        story.append(Spacer(1, 3))

    explain = analysis["explainability"]
    story.append(Paragraph("Explicabilidad: cómo se obtuvieron los resultados", styles["h1"]))
    formula_rows = [[Paragraph("Medida", styles["cellh"]), Paragraph("Fórmula", styles["cellh"])]] + [
        [Paragraph(item["name"], styles["cell"]), Paragraph(item["formula"], styles["cell"])]
        for item in explain["formulas"]
    ]
    formula_table = Table(formula_rows, colWidths=[5 * cm, 20 * cm], repeatRows=1)
    formula_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), GREEN_MID),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#c9d6ce")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]),
            ]
        )
    )
    story.append(formula_table)
    story.append(Spacer(1, 4))
    for label, value in (
        ("Registros analizados", explain["records"]),
        ("Tratamiento de valores faltantes", explain["missing_handling"]),
        ("Criterios de exclusión", "; ".join(explain["exclusions"])),
        ("Método de agrupamiento", explain["grouping"]),
        ("Justificación de las alertas", explain["alert_justification"]),
    ):
        story.append(Paragraph(f"<b>{label}:</b> {value}", styles["body"]))
    story.append(Paragraph("Limitaciones de la interpretación", styles["h2"]))
    for limitation in explain["limitations"]:
        story.append(Paragraph(f"• {limitation}", styles["body"]))

    def footer(canvas, doc_obj):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(GREY)
        canvas.drawString(1.6 * cm, 0.8 * cm, "SYMOS · Fase 1 · reporte generado automáticamente")
        canvas.drawRightString(A4[1] - 1.6 * cm, 0.8 * cm, f"Página {doc_obj.page}")
        canvas.restoreState()

    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return target


# ---------------------------------------------------------------------------
# Reporte de validación (Módulo 04)
# ---------------------------------------------------------------------------
def write_validation_xlsx(report: dict[str, Any], target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Resumen"
    dataset = report.get("dataset", {})
    sheet["A1"] = "SYMOS · Fase 1 · Reporte de validación de grupos y calidad"
    sheet["A1"].font = Font(bold=True, size=14, color="1A3D2B")
    rows = [
        ("Dataset", f"{dataset.get('code', '')} — {dataset.get('name', '')}"),
        ("Generado el", report.get("generated_at", "")),
    ]
    totals = report.get("totals", {})
    rows += [
        ("Registros evaluados", totals.get("evaluated", 0)),
        ("Válidos", totals.get("valid", 0)),
        ("Observados", totals.get("observed", 0)),
        ("Inválidos", totals.get("invalid", 0)),
        ("Porcentaje válido", f"{totals.get('valid_pct', 0) * 100:.2f}%"),
        ("Grupos", totals.get("groups", 0)),
        ("Categorías", totals.get("categories", 0)),
        ("Hallazgos", totals.get("findings", 0)),
    ]
    for index, (label, value) in enumerate(rows, start=3):
        sheet[f"A{index}"] = label
        sheet[f"A{index}"].font = Font(bold=True)
        sheet[f"B{index}"] = value
    sheet.column_dimensions["A"].width = 26
    sheet.column_dimensions["B"].width = 70

    problems = workbook.create_sheet(title="Problemas")
    problems.append(["Regla", "Descripción", "Registros", "Recomendación"])
    for cell in problems[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="2D6A4F")
    for item in report.get("problems", []):
        problems.append([item["rule"], item["label"], item["count"], item["recommendation"]])
    for column, width in (("A", 34), ("B", 52), ("C", 12), ("D", 80)):
        problems.column_dimensions[column].width = width

    groups_sheet = workbook.create_sheet(title="Grupos")
    groups_sheet.append(["Grupo", "Imágenes", "Participación (%)", "Estado", "Categoría esperada (id)"])
    for cell in groups_sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="2D6A4F")
    for group in report.get("groups", []):
        groups_sheet.append([
            group["name"], group["images"], round(group["share"] * 100, 2),
            group["status"], group.get("expected_category_id"),
        ])
    for column, width in (("A", 34), ("B", 12), ("C", 18), ("D", 14), ("E", 24)):
        groups_sheet.column_dimensions[column].width = width

    method = workbook.create_sheet(title="Criterios")
    method.append(["Criterios de validación", report.get("criteria", "")])
    method.append(["Limitaciones", report.get("limitations", "")])
    method.append([])
    method.append(["Umbral", "Valor"])
    for key, value in (report.get("thresholds") or {}).items():
        method.append([key, value])
    method.column_dimensions["A"].width = 34
    method.column_dimensions["B"].width = 110
    workbook.save(target)
    return target


def write_validation_csv(report: dict[str, Any], target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    dataset = report.get("dataset", {})
    totals = report.get("totals", {})
    with target.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(["Dataset", dataset.get("code", ""), dataset.get("name", "")])
        writer.writerow(["Generado el", report.get("generated_at", "")])
        writer.writerow(["Registros evaluados", totals.get("evaluated", 0)])
        writer.writerow(["Válidos", totals.get("valid", 0)])
        writer.writerow(["Observados", totals.get("observed", 0)])
        writer.writerow(["Inválidos", totals.get("invalid", 0)])
        writer.writerow([])
        writer.writerow(["Problema", "Registros", "Recomendación"])
        for item in report.get("problems", []):
            writer.writerow([item["label"], item["count"], item["recommendation"]])
        writer.writerow([])
        writer.writerow(["Grupo", "Imágenes", "Participación (%)", "Estado"])
        for group in report.get("groups", []):
            writer.writerow([group["name"], group["images"], round(group["share"] * 100, 2), group["status"]])
    return target


def write_validation_pdf(report: dict[str, Any], target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    styles = _styles()
    document = SimpleDocTemplate(
        str(target),
        pagesize=A4,
        leftMargin=1.8 * cm,
        rightMargin=1.8 * cm,
        topMargin=1.6 * cm,
        bottomMargin=1.5 * cm,
        title="SYMOS · Reporte de validación",
        author="SYMOS",
    )
    dataset = report.get("dataset", {})
    totals = report.get("totals", {})
    story: list[Any] = [
        Paragraph("SYMOS · Fase 1 · Reporte de validación de grupos y calidad de datos", styles["title"]),
        Paragraph(
            f"Dataset {dataset.get('code', '')} — {dataset.get('name', '')} · "
            f"generado el {report.get('generated_at', '')[:19].replace('T', ' ')} UTC",
            styles["sub"],
        ),
        Spacer(1, 8),
        Paragraph("Resumen de la evaluación", styles["h1"]),
    ]
    summary_rows = [
        ["Registros evaluados", str(totals.get("evaluated", 0))],
        ["Válidos", f"{totals.get('valid', 0)} ({totals.get('valid_pct', 0) * 100:.1f}%)"],
        ["Observados", str(totals.get("observed", 0))],
        ["Inválidos", str(totals.get("invalid", 0))],
        ["Grupos / categorías", f"{totals.get('groups', 0)} / {totals.get('categories', 0)}"],
        ["Hallazgos registrados", str(totals.get("findings", 0))],
    ]
    table = Table([[Paragraph(a, styles["cell"]), Paragraph(b, styles["cell"])] for a, b in summary_rows], colWidths=[6 * cm, 9 * cm])
    table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#c9d6ce")),
                ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, PALE]),
            ]
        )
    )
    story += [table, Spacer(1, 8), Paragraph("Principales problemas identificados", styles["h1"])]

    problems = report.get("problems", [])
    if problems:
        header = [Paragraph(str(label), styles["cellh"]) for label in ("Problema", "Registros", "Recomendación")]
        body = [
            [Paragraph(item["label"], styles["cell"]), Paragraph(str(item["count"]), styles["cell"]), Paragraph(item["recommendation"], styles["cell"])]
            for item in problems
        ]
        problem_table = Table([header] + body, colWidths=[5.6 * cm, 2 * cm, 9.4 * cm], repeatRows=1)
        problem_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), GREEN_MID),
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#c9d6ce")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        story.append(problem_table)
    else:
        story.append(Paragraph("No se identificaron problemas: todos los registros cumplen las reglas.", styles["body"]))

    story.append(Paragraph("Validación de grupos", styles["h1"]))
    groups = report.get("groups", [])
    if groups:
        header = [Paragraph(text, styles["cellh"]) for text in ("Grupo", "Imágenes", "Participación", "Estado")]
        body = [
            [
                Paragraph(group["name"], styles["cell"]),
                Paragraph(str(group["images"]), styles["cell"]),
                Paragraph(f"{group['share'] * 100:.1f}%", styles["cell"]),
                Paragraph(group["status"], styles["cell"]),
            ]
            for group in groups
        ]
        group_table = Table([header] + body, colWidths=[6.4 * cm, 2.4 * cm, 3 * cm, 3.2 * cm], repeatRows=1)
        group_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), GREEN_MID),
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#c9d6ce")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]),
                ]
            )
        )
        story.append(group_table)

    story.append(Paragraph("Recomendaciones de corrección", styles["h1"]))
    for recommendation in report.get("recommendations", []):
        story.append(Paragraph(f"• {recommendation}", styles["body"]))
    story.append(Paragraph("Criterios y limitaciones", styles["h1"]))
    story.append(Paragraph(report.get("criteria", ""), styles["body"]))
    story.append(Paragraph(report.get("limitations", ""), styles["body"]))

    def footer(canvas, doc_obj):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(GREY)
        canvas.drawString(1.8 * cm, 0.9 * cm, "SYMOS · Fase 1 · reporte de validación generado automáticamente")
        canvas.drawRightString(A4[0] - 1.8 * cm, 0.9 * cm, f"Página {doc_obj.page}")
        canvas.restoreState()

    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return target
