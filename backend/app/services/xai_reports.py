"""Reportes científicos del módulo XAI: PDF, Excel, CSV y JSON.

Se generan cuatro ámbitos: una explicación, un modelo completo, una categoría o el informe
consolidado del módulo. Todas las cifras provienen de la base; no se inventan resultados.
"""
from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image as RLImage
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

GREEN = colors.HexColor("#1a3d2b")
GREEN_MID = colors.HexColor("#2d6a4f")
PALE = colors.HexColor("#eef4f0")
GREY = colors.HexColor("#5a6b7b")
FILL = PatternFill("solid", fgColor="2D6A4F")

SECTIONS = [
    "Identificación de la explicación",
    "Objetivo y alcance",
    "Modelo e imagen analizados",
    "Configuración de la explicación",
    "Resultados de Grad-CAM++",
    "Mapas de atención",
    "Máscaras de atribución y referencia",
    "Métricas de calidad e interpretabilidad",
    "Comparación entre modelos",
    "Análisis global por categoría",
    "Interpretación",
    "Limitaciones",
    "Conclusiones",
    "Reproducibilidad",
]


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("t", parent=base["Title"], fontName="Helvetica-Bold", fontSize=15,
                                textColor=GREEN, alignment=TA_CENTER),
        "sub": ParagraphStyle("s", parent=base["Normal"], fontName="Helvetica", fontSize=8.5,
                              textColor=GREY, alignment=TA_CENTER),
        "h1": ParagraphStyle("h1", parent=base["Heading1"], fontName="Helvetica-Bold", fontSize=11,
                             textColor=GREEN, spaceBefore=8, spaceAfter=4),
        "body": ParagraphStyle("b", parent=base["BodyText"], fontName="Helvetica", fontSize=8.2, leading=10.8),
        "note": ParagraphStyle("n", parent=base["BodyText"], fontName="Helvetica-Oblique", fontSize=7.4,
                               leading=9.6, textColor=GREY),
        "cell": ParagraphStyle("c", parent=base["BodyText"], fontName="Helvetica", fontSize=7.1, leading=8.8),
        "cellh": ParagraphStyle("ch", parent=base["BodyText"], fontName="Helvetica-Bold", fontSize=7.1,
                                leading=8.8, textColor=colors.white),
    }


def _fmt(value) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def _table(header: list[str], rows: list[list], styles) -> Table:
    head = [Paragraph(str(item), styles["cellh"]) for item in header]
    body = [[Paragraph(_fmt(cell), styles["cell"]) for cell in row] for row in rows]
    table = Table([head] + body, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), GREEN_MID),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#c9d6ce")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    return table


def write_json(data: dict, target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return target


def write_csv(data: dict, target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(["Módulo XAI · Fase 4", data.get("scope_label", "")])
        writer.writerow(["Generado", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")])
        writer.writerow([])
        writer.writerow(["Explicación", "Modelo", "Imagen", "Método", "Clase real", "Predicción",
                         "Confianza", "Acierto", "Fidelidad", "Estabilidad", "Dispersión (Gini)",
                         "IoU", "Dice", "Estado de localización"])
        for row in data.get("explanations", []):
            quality = row.get("quality") or {}
            writer.writerow([
                row.get("code"), row.get("model_code"), row.get("image_uid"), row.get("method_label"),
                row.get("real_class"), row.get("predicted_class"), row.get("confidence"),
                row.get("correct"), quality.get("faithfulness"), quality.get("stability"),
                quality.get("sparsity"), quality.get("localization_iou"),
                quality.get("localization_dice"), quality.get("localization_status"),
            ])
        writer.writerow([])
        writer.writerow(["Comparación", "Modelo A", "Modelo B", "Pearson", "SSIM", "IoU", "Coseno"])
        for row in data.get("comparisons", []):
            writer.writerow([row.get("image_uid"), row.get("experiment_a"), row.get("experiment_b"),
                             row.get("pearson"), row.get("ssim"), row.get("iou"), row.get("cosine")])
    return target


def write_xlsx(data: dict, target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    cover = workbook.active
    cover.title = "Portada"
    cover["A1"] = "SYMOS · Fase 4 · Reporte de explicabilidad (XAI)"
    cover["A1"].font = Font(bold=True, size=14, color="1A3D2B")
    info = [
        ("Ámbito", data.get("scope_label", "")),
        ("Generado", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")),
        ("Explicaciones", len(data.get("explanations", []))),
        ("Comparaciones", len(data.get("comparisons", []))),
    ]
    for index, (label, value) in enumerate(info, start=3):
        cover[f"A{index}"] = label
        cover[f"A{index}"].font = Font(bold=True)
        cover[f"B{index}"] = value
    cover.column_dimensions["A"].width = 22
    cover.column_dimensions["B"].width = 80

    sheet = workbook.create_sheet("Explicaciones")
    sheet.append(["Código", "Modelo", "Imagen", "Fold", "Método", "Capa", "Clase real", "Predicción",
                  "Confianza", "Acierto", "Fidelidad", "Estabilidad", "Gini", "IoU", "Dice", "Localización"])
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = FILL
    for row in data.get("explanations", []):
        quality = row.get("quality") or {}
        sheet.append([row.get("code"), row.get("model_code"), row.get("image_uid"), row.get("fold"),
                      row.get("method_label"), row.get("layer"), row.get("real_class"),
                      row.get("predicted_class"), row.get("confidence"), row.get("correct"),
                      quality.get("faithfulness"), quality.get("stability"), quality.get("sparsity"),
                      quality.get("localization_iou"), quality.get("localization_dice"),
                      quality.get("localization_status")])
    for index in range(1, 17):
        sheet.column_dimensions[get_column_letter(index)].width = 16

    stats = workbook.create_sheet("Calidad")
    stats.append(["Métrica", "Valor", "Interpretación"])
    for cell in stats[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = FILL
    for key, value, note in data.get("quality_summary", []):
        stats.append([key, value, note])
    stats.column_dimensions["C"].width = 90

    comparisons = workbook.create_sheet("Comparaciones")
    comparisons.append(["Imagen", "Modelo A", "Modelo B", "Pearson", "SSIM", "IoU", "Coseno", "Interpretación"])
    for cell in comparisons[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = FILL
    for row in data.get("comparisons", []):
        comparisons.append([row.get("image_uid"), row.get("experiment_a"), row.get("experiment_b"),
                            row.get("pearson"), row.get("ssim"), row.get("iou"), row.get("cosine"),
                            row.get("interpretation")])
    comparisons.column_dimensions["H"].width = 90

    categories = workbook.create_sheet("Categorías")
    categories.append(["Categoría", "Explicaciones", "Consistencia", "Dispersión", "Concentración", "Región del pico"])
    for cell in categories[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = FILL
    for row in data.get("categories", []):
        categories.append([row.get("category"), row.get("explanations"), row.get("consistency"),
                           row.get("dispersion"), row.get("concentration"), row.get("peak_region")])
    for index in range(1, 7):
        categories.column_dimensions[get_column_letter(index)].width = 18

    reproducible = workbook.create_sheet("Reproducibilidad")
    reproducible.append(["Explicación", "Parámetro", "Valor"])
    for cell in reproducible[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = FILL
    for row in data.get("explanations", []):
        for key, value in (row.get("reproducible") or {}).items():
            reproducible.append([row.get("code"), key, json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value])
    reproducible.column_dimensions["C"].width = 80
    for row in reproducible.iter_rows(min_row=2, min_col=3, max_col=3):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    workbook.save(target)
    return target


def write_pdf(data: dict, target: Path, images: list[tuple[str, str]] | None = None) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    styles = _styles()
    document = SimpleDocTemplate(
        str(target), pagesize=landscape(A4), leftMargin=1.6 * cm, rightMargin=1.6 * cm,
        topMargin=1.4 * cm, bottomMargin=1.3 * cm,
        title="SYMOS · Fase 4 · Reporte de explicabilidad", author="SYMOS",
    )
    story: list = [
        Paragraph("SYMOS · Fase 4 · Informe de explicabilidad e interpretabilidad (XAI)", styles["title"]),
        Paragraph(
            f"{data.get('scope_label', '')} · {len(data.get('explanations', []))} explicaciones · "
            f"{len(data.get('comparisons', []))} comparaciones · generado el "
            f"{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
            styles["sub"],
        ),
        Spacer(1, 8),
        Paragraph("1. Objetivo y alcance", styles["h1"]),
        Paragraph(
            "Este informe documenta las explicaciones generadas sobre los modelos entrenados y "
            "evaluados en las fases anteriores. Su objetivo es identificar qué regiones de la imagen "
            "influyen en la predicción, comparar explicaciones entre modelos y valorar su consistencia "
            "e interpretabilidad. Las explicaciones describen el comportamiento del modelo: no "
            "demuestran causalidad ni la existencia de un riesgo ambiental.", styles["body"]),
    ]

    if data.get("explanations"):
        story.append(Paragraph("2. Explicaciones registradas", styles["h1"]))
        header = ["Código", "Modelo", "Imagen", "Método", "Real", "Predicción", "Confianza", "Fidelidad", "Estabilidad"]
        rows = []
        for row in data["explanations"]:
            quality = row.get("quality") or {}
            rows.append([row.get("code"), row.get("model_code"), row.get("image_uid"),
                         row.get("method_label"), row.get("real_class"), row.get("predicted_class"),
                         _fmt(row.get("confidence")), _fmt(quality.get("faithfulness")),
                         _fmt(quality.get("stability"))])
        story.append(_table(header, rows, styles))

    if images:
        story.append(PageBreak())
        story.append(Paragraph("3. Evidencia visual", styles["h1"]))
        per_row = 3
        for start in range(0, len(images), per_row):
            chunk = images[start:start + per_row]
            cells = []
            for title, path in chunk:
                cell_content = []
                if Path(path).is_file():
                    try:
                        cell_content.append(RLImage(path, width=6.4 * cm, height=6.4 * cm, kind="proportional"))
                    except Exception:  # noqa: BLE001
                        pass
                cell_content.append(Paragraph(title, styles["note"]))
                cells.append(cell_content)
            table = Table([cells], colWidths=[7.0 * cm] * len(cells))
            table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                                       ("LEFTPADDING", (0, 0), (-1, -1), 2),
                                       ("RIGHTPADDING", (0, 0), (-1, -1), 2)]))
            story.append(table)
            story.append(Spacer(1, 6))

    story.append(Paragraph("4. Métricas de calidad e interpretabilidad", styles["h1"]))
    summary = data.get("quality_summary", [])
    if summary:
        story.append(_table(["Métrica", "Valor"], [[key, _fmt(value)] for key, value, _note in summary], styles))
        for key, value, note in summary:
            if note:
                story.append(Paragraph(f"<b>{key}.</b> {note}", styles["body"]))
                story.append(Spacer(1, 2))
    else:
        story.append(Paragraph("No se registraron métricas de calidad para este ámbito.", styles["body"]))

    if data.get("categories"):
        story.append(Paragraph("5. Análisis global por categoría", styles["h1"]))
        rows = [[row.get("category"), row.get("explanations"), _fmt(row.get("consistency")),
                 _fmt(row.get("dispersion")), _fmt(row.get("concentration")), row.get("peak_region")]
                for row in data["categories"]]
        story.append(_table(["Categoría", "Explicaciones", "Consistencia", "Dispersión", "Concentración",
                             "Región del pico"], rows, styles))

    if data.get("comparisons"):
        story.append(Paragraph("6. Comparación entre modelos", styles["h1"]))
        rows = [[row.get("image_uid"), row.get("experiment_a"), row.get("experiment_b"),
                 _fmt(row.get("pearson")), _fmt(row.get("ssim")), _fmt(row.get("iou")), _fmt(row.get("cosine"))]
                for row in data["comparisons"]]
        story.append(_table(["Imagen", "Modelo A", "Modelo B", "Pearson", "SSIM", "IoU", "Coseno"], rows, styles))
        for row in data["comparisons"][:3]:
            if row.get("interpretation"):
                story.append(Paragraph(row["interpretation"], styles["body"]))
                story.append(Spacer(1, 2))

    story.append(Paragraph("7. Interpretación", styles["h1"]))
    for text in data.get("interpretations", []):
        story.append(Paragraph(text, styles["body"]))
        story.append(Spacer(1, 2))

    story.append(Paragraph("8. Limitaciones", styles["h1"]))
    for limitation in data.get("limitations", []):
        story.append(Paragraph(f"• {limitation}", styles["body"]))

    story.append(Paragraph("9. Conclusiones", styles["h1"]))
    for title, text in data.get("conclusions", []):
        story.append(Paragraph(f"<b>{title}.</b> {text}", styles["body"]))
        story.append(Spacer(1, 2))

    story.append(Paragraph("10. Reproducibilidad", styles["h1"]))
    if data.get("explanations"):
        row = data["explanations"][0]
        story.append(Paragraph(
            f"Checkpoint: {row.get('reproducible', {}).get('checkpoint', '—')} · capa: "
            f"{row.get('layer', '—')} · tamaño de entrada: {row.get('reproducible', {}).get('image_size', '—')} · "
            f"semilla: {row.get('reproducible', {}).get('seed', '—')} · torch: "
            f"{row.get('reproducible', {}).get('torch', '—')}", styles["body"]))

    def footer(canvas, doc_obj):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(GREY)
        canvas.drawString(1.6 * cm, 0.8 * cm, "SYMOS · Fase 4 · informe XAI generado automáticamente")
        canvas.drawRightString(A4[1] - 1.6 * cm, 0.8 * cm, f"Página {doc_obj.page}")
        canvas.restoreState()

    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return target
