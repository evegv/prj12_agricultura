"""Reportes de un experimento de la Fase 2 en PDF, Excel y CSV."""
from __future__ import annotations

import csv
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

from training.metrics import AGGREGATED_METRICS, METRIC_LABELS

GREEN = colors.HexColor("#1a3d2b")
GREEN_MID = colors.HexColor("#2d6a4f")
PALE = colors.HexColor("#eef4f0")
GREY = colors.HexColor("#5a6b7b")
HEADER_FILL = PatternFill("solid", fgColor="2D6A4F")


def _fmt(value) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def write_csv(results: dict, target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    aggregate = results["aggregate"]
    with target.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        experiment = results["experiment"]
        writer.writerow(["Experimento", experiment["code"], experiment["name"]])
        writer.writerow(["Modelo", experiment["model"], "Estado", experiment["status"]])
        writer.writerow(["Generado", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")])
        writer.writerow([])
        writer.writerow(["Fold", *[METRIC_LABELS[m] for m in AGGREGATED_METRICS]])
        for fold in results["folds"]:
            writer.writerow([f"Outer {fold['fold']}", *[_fmt(fold["metrics"].get(m)) for m in AGGREGATED_METRICS]])
        writer.writerow(
            ["Media", *[_fmt(aggregate[m]["mean"]) for m in AGGREGATED_METRICS]]
        )
        writer.writerow(
            ["Desv. estándar", *[_fmt(aggregate[m]["std"]) for m in AGGREGATED_METRICS]]
        )
        writer.writerow([])
        writer.writerow(["Interpretaciones"])
        for item in results["interpretations"]:
            writer.writerow([item["title"], item["text"]])
    return target


def write_xlsx(results: dict, target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    cover = workbook.active
    cover.title = "Portada"
    experiment = results["experiment"]
    cover["A1"] = "SYMOS · Fase 2 · Reporte de experimento"
    cover["A1"].font = Font(bold=True, size=14, color="1A3D2B")
    rows = [
        ("Experimento", f"{experiment['code']} — {experiment['name']}"),
        ("Modelo", experiment["model"]),
        ("Dataset", str(experiment["dataset_id"])),
        ("Estado", experiment["status"]),
        ("Duración (s)", experiment["duration_s"]),
        ("Semilla", experiment["seed"]),
        ("Generado", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")),
    ]
    for index, (label, value) in enumerate(rows, start=3):
        cover[f"A{index}"] = label
        cover[f"A{index}"].font = Font(bold=True)
        cover[f"B{index}"] = value
    cover.column_dimensions["A"].width = 24
    cover.column_dimensions["B"].width = 80

    folds_sheet = workbook.create_sheet("Folds externos")
    folds_sheet.append(["Fold", *[METRIC_LABELS[m] for m in AGGREGATED_METRICS]])
    for cell in folds_sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = HEADER_FILL
    for fold in results["folds"]:
        folds_sheet.append([f"Outer {fold['fold']}", *[fold["metrics"].get(m) for m in AGGREGATED_METRICS]])
    aggregate = results["aggregate"]
    folds_sheet.append(["Media", *[aggregate[m]["mean"] for m in AGGREGATED_METRICS]])
    folds_sheet.append(["Desv. estándar", *[aggregate[m]["std"] for m in AGGREGATED_METRICS]])
    folds_sheet.append(["Mínimo", *[aggregate[m]["min"] for m in AGGREGATED_METRICS]])
    folds_sheet.append(["Máximo", *[aggregate[m]["max"] for m in AGGREGATED_METRICS]])
    for index in range(1, len(AGGREGATED_METRICS) + 2):
        folds_sheet.column_dimensions[get_column_letter(index)].width = 18

    trials_sheet = workbook.create_sheet("Trials Optuna")
    trials_sheet.append(["Fold", "Trial", "Estado", "Valor interno", "Duración (s)", "Parámetros"])
    for cell in trials_sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = HEADER_FILL
    for row in results["trials"]:
        trials_sheet.append([
            row["fold"], row["trial"], row["state"], row["value"], row["duration_s"],
            ", ".join(f"{key}={value}" for key, value in (row["params"] or {}).items()),
        ])
    trials_sheet.column_dimensions["F"].width = 90

    if results["classes"]:
        class_sheet = workbook.create_sheet("Por clase")
        class_sheet.append(["Fold", "Clase", "Precisión", "Recall", "F1", "Soporte"])
        for cell in class_sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = HEADER_FILL
        for fold in results["folds"]:
            per_class = fold.get("per_class") or {}
            labels = per_class.get("labels") or []
            for index, name in enumerate(labels):
                class_sheet.append([
                    f"Outer {fold['fold']}", name,
                    (per_class.get("precision") or [None])[index],
                    (per_class.get("recall") or [None])[index],
                    (per_class.get("f1") or [None])[index],
                    (per_class.get("support") or [None])[index],
                ])
        for index in range(1, 7):
            class_sheet.column_dimensions[get_column_letter(index)].width = 16

    interp = workbook.create_sheet("Interpretaciones")
    interp.append(["ID", "Título", "Interpretación"])
    for cell in interp[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = HEADER_FILL
    for item in results["interpretations"]:
        interp.append([item["id"], item["title"], item["text"]])
    interp.column_dimensions["A"].width = 8
    interp.column_dimensions["B"].width = 34
    interp.column_dimensions["C"].width = 110
    for row in interp.iter_rows(min_row=2, min_col=3, max_col=3):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")

    env = workbook.create_sheet("Entorno")
    env.append(["Variable", "Valor"])
    for key, value in (experiment.get("environment") or {}).items():
        if isinstance(value, dict):
            continue
        env.append([key, str(value)])
    env.column_dimensions["A"].width = 24
    env.column_dimensions["B"].width = 70

    workbook.save(target)
    return target


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("t", parent=base["Title"], fontName="Helvetica-Bold", fontSize=15, textColor=GREEN, alignment=TA_CENTER),
        "sub": ParagraphStyle("s", parent=base["Normal"], fontName="Helvetica", fontSize=8.5, textColor=GREY, alignment=TA_CENTER),
        "h1": ParagraphStyle("h1", parent=base["Heading1"], fontName="Helvetica-Bold", fontSize=11.5, textColor=GREEN, spaceBefore=8, spaceAfter=4),
        "body": ParagraphStyle("b", parent=base["BodyText"], fontName="Helvetica", fontSize=8.4, leading=11.2),
        "note": ParagraphStyle("n", parent=base["BodyText"], fontName="Helvetica-Oblique", fontSize=7.6, leading=10, textColor=GREY),
        "cell": ParagraphStyle("c", parent=base["BodyText"], fontName="Helvetica", fontSize=7.3, leading=9),
        "cellh": ParagraphStyle("ch", parent=base["BodyText"], fontName="Helvetica-Bold", fontSize=7.3, leading=9, textColor=colors.white),
    }


def write_pdf(results: dict, target: Path, figures: list[dict] | None = None) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    styles = _styles()
    document = SimpleDocTemplate(
        str(target), pagesize=landscape(A4), leftMargin=1.6 * cm, rightMargin=1.6 * cm,
        topMargin=1.4 * cm, bottomMargin=1.3 * cm,
        title=f"SYMOS · Fase 2 · {results['experiment']['code']}", author="SYMOS",
    )
    experiment = results["experiment"]
    story: list = [
        Paragraph("SYMOS · Fase 2 · Informe técnico del experimento de entrenamiento", styles["title"]),
        Paragraph(
            f"{experiment['code']} · {experiment['name']} · modelo {experiment['model']} · "
            f"{len(results['folds'])} folds externos · generado el "
            f"{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
            styles["sub"],
        ),
        Spacer(1, 8),
        Paragraph("1. Configuración y entorno", styles["h1"]),
    ]
    config = experiment.get("config") or {}
    environment = experiment.get("environment") or {}
    summary_rows = [
        ["Dataset", str(experiment["dataset_id"])],
        ["Semilla", str(experiment["seed"])],
        ["Modo de hiperparámetros", str(config.get("mode", "auto"))],
        ["Folds", f"{config.get('nested_cv', {}).get('outer_folds', 5)} externos × {config.get('nested_cv', {}).get('inner_folds', 3)} internos"],
        ["Objetivo de Optuna", str(config.get("nested_cv", {}).get("objective", "f1_macro"))],
        ["Dispositivo", str(environment.get("device", "cpu"))],
        ["PyTorch", str(environment.get("torch", ""))],
        ["Duración (s)", str(experiment["duration_s"])],
    ]
    table = Table(
        [[Paragraph(a, styles["cell"]), Paragraph(b, styles["cell"])] for a, b in summary_rows],
        colWidths=[5 * cm, 20 * cm],
    )
    table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#c9d6ce")),
        ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, PALE]),
    ]))
    story += [table, Spacer(1, 8)]

    story.append(Paragraph("2. Resultados de la evaluación externa", styles["h1"]))
    header = [Paragraph("Fold", styles["cellh"])] + [
        Paragraph(METRIC_LABELS[m], styles["cellh"]) for m in AGGREGATED_METRICS
    ]
    body = [
        [Paragraph(f"Outer {fold['fold']}", styles["cell"])]
        + [Paragraph(_fmt(fold["metrics"].get(m)), styles["cell"]) for m in AGGREGATED_METRICS]
        for fold in results["folds"]
    ]
    aggregate = results["aggregate"]
    body.append([Paragraph("Media", styles["cell"])] + [Paragraph(_fmt(aggregate[m]["mean"]), styles["cell"]) for m in AGGREGATED_METRICS])
    body.append([Paragraph("Desv. est.", styles["cell"])] + [Paragraph(_fmt(aggregate[m]["std"]), styles["cell"]) for m in AGGREGATED_METRICS])
    results_table = Table([header] + body, repeatRows=1)
    results_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), GREEN_MID),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#c9d6ce")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
    ]))
    story += [results_table, Spacer(1, 6)]
    story.append(Paragraph(
        "Cada fila es una evaluación externa independiente. La media y la desviación resumen los cinco "
        "folds; no son cinco muestras independientes y no deben usarse para pruebas de significancia.",
        styles["note"],
    ))

    if results["interpretations"]:
        story.append(Paragraph("3. Interpretación automática de resultados", styles["h1"]))
        for item in results["interpretations"]:
            story.append(Paragraph(f"<b>{item['id']}. {item['title']}.</b> {item['text']}", styles["body"]))
            story.append(Spacer(1, 3))

    if figures:
        story.append(PageBreak())
        story.append(Paragraph("4. Figuras del experimento", styles["h1"]))
        for figure in figures:
            story.append(Paragraph(f"{figure['title']}", styles["h1"]))
            story.append(Paragraph(figure["description"], styles["note"]))
            try:
                story.append(RLImage(figure["file"], width=15 * cm, height=8 * cm, kind="proportional"))
            except Exception:  # noqa: BLE001
                pass
            story.append(Paragraph(f"Interpretación: {figure['interpretation']}", styles["body"]))
            story.append(Paragraph(f"Limitaciones: {figure['limitations']}", styles["note"]))
            story.append(Spacer(1, 8))

    story.append(Paragraph("Limitaciones generales", styles["h1"]))
    for limitation in (
        "Los resultados corresponden a un dataset de demostración; no describen explotaciones reales.",
        "Cinco folds externos no constituyen evidencia de significancia estadística entre modelos.",
        "La reproducibilidad exacta depende del dispositivo, las bibliotecas y operaciones no deterministas.",
        "La clasificación visual no equivale a verificación de trazabilidad ni a evaluación de riesgos ambientales.",
    ):
        story.append(Paragraph(f"• {limitation}", styles["body"]))

    def footer(canvas, doc_obj):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(GREY)
        canvas.drawString(1.6 * cm, 0.8 * cm, "SYMOS · Fase 2 · informe generado automáticamente")
        canvas.drawRightString(A4[1] - 1.6 * cm, 0.8 * cm, f"Página {doc_obj.page}")
        canvas.restoreState()

    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return target
