"""Exportación de resultados de Optuna (Fase 7): CSV, Excel, JSON, gráficos y PDF."""
from __future__ import annotations

import csv
import hashlib
import json
from datetime import datetime
from pathlib import Path

import numpy as np

from app.optuna_ui import analytics

GREEN = "#1a3d2b"
GREEN_MID = "#2d6a4f"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _param_names(params: list[dict]) -> list[str]:
    return [param["name"] for param in params if not param.get("condition_param")]


def write_csv(optuna_study, params: list[dict], target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    names = _param_names(params)
    trials = optuna_study.get_trials(deepcopy=False)
    with target.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(["trial", "estado", "valor_objetivo", *names, "duracion_s", "inicio", "fin"])
        for trial in trials:
            writer.writerow([
                trial.number,
                trial.state.name,
                "" if trial.value is None else round(float(trial.value), 6),
                *[trial.params.get(name, "") for name in names],
                round(trial.duration.total_seconds(), 2) if trial.duration else "",
                trial.datetime_start.isoformat() if trial.datetime_start else "",
                trial.datetime_complete.isoformat() if trial.datetime_complete else "",
            ])
    return target


def write_xlsx(optuna_study, params: list[dict], study: dict, target: Path) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    target.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    fill = PatternFill("solid", fgColor="2D6A4F")
    header_font = Font(bold=True, color="FFFFFF")

    summary = workbook.active
    summary.title = "Resumen"
    stats = analytics.stats(optuna_study)
    summary["A1"] = f"Estudio {study['code']} — {study['name']}"
    summary["A1"].font = Font(bold=True, size=13, color="1A3D2B")
    rows = [
        ("Modelo", study.get("model_code")),
        ("Dataset", study.get("dataset_id")),
        ("Objetivo", study.get("objective_code")),
        ("Métrica", study.get("metric")),
        ("Dirección", study.get("direction")),
        ("Sampler", study.get("sampler")),
        ("Pruner", study.get("pruner")),
        ("Trials planificados", study.get("max_trials")),
        ("Trials completados", stats["complete"]),
        ("Trials descartados (pruned)", stats["pruned"]),
        ("Trials fallidos", stats["failed"]),
        ("Mejor valor", stats["best_value"]),
        ("Peor valor", stats["worst_value"]),
        ("Media", stats["mean"]),
        ("Mediana", stats["median"]),
        ("Desviación estándar", stats["std"]),
        ("Tiempo medio por trial (s)", stats["mean_duration_s"]),
        ("Tiempo total (s)", stats["total_duration_s"]),
    ]
    for index, (label, value) in enumerate(rows, start=3):
        summary[f"A{index}"] = label
        summary[f"A{index}"].font = Font(bold=True)
        summary[f"B{index}"] = value
    summary.column_dimensions["A"].width = 30
    summary.column_dimensions["B"].width = 40

    trials_sheet = workbook.create_sheet("Trials")
    names = _param_names(params)
    header = ["Trial", "Estado", "Valor objetivo", *names, "Duración (s)", "Inicio", "Fin"]
    trials_sheet.append(header)
    for cell in trials_sheet[1]:
        cell.font = header_font
        cell.fill = fill
    for trial in optuna_study.get_trials(deepcopy=False):
        trials_sheet.append([
            trial.number, trial.state.name,
            None if trial.value is None else round(float(trial.value), 6),
            *[trial.params.get(name) for name in names],
            round(trial.duration.total_seconds(), 2) if trial.duration else None,
            trial.datetime_start.isoformat() if trial.datetime_start else None,
            trial.datetime_complete.isoformat() if trial.datetime_complete else None,
        ])
    if trials_sheet.max_row > 1:
        trials_sheet.auto_filter.ref = f"A1:{get_column_letter(len(header))}{trials_sheet.max_row}"
    for index in range(1, len(header) + 1):
        trials_sheet.column_dimensions[get_column_letter(index)].width = 16

    space_sheet = workbook.create_sheet("Espacio de búsqueda")
    space_sheet.append(["Parámetro", "Tipo", "Mínimo", "Máximo", "Paso", "Opciones", "Condición"])
    for cell in space_sheet[1]:
        cell.font = header_font
        cell.fill = fill
    for param in params:
        space_sheet.append([
            param.get("name"), param.get("param_type"), param.get("low"), param.get("high"),
            param.get("step"), ", ".join(str(value) for value in (param.get("choices") or [])) or None,
            f"{param.get('condition_param')} = {param.get('condition_value')}" if param.get("condition_param") else None,
        ])
    for index in range(1, 8):
        space_sheet.column_dimensions[get_column_letter(index)].width = 20

    ranking = workbook.create_sheet("Mejores configuraciones")
    ranking.append(["Posición", "Trial", "Valor", *names, "Duración (s)"])
    for cell in ranking[1]:
        cell.font = header_font
        cell.fill = fill
    for row in analytics.best_configurations(optuna_study).get("rows", []):
        ranking.append([row["rank"], row["trial"], row["value"], *[row["params"].get(name) for name in names], row["duration"]])
    ranking.column_dimensions["A"].width = 10
    workbook.save(target)
    return target


def write_json(optuna_study, params: list[dict], study: dict, target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "study": {key: study.get(key) for key in (
            "id", "code", "name", "description", "objective_code", "model_code", "dataset_id",
            "experiment_id", "metric", "direction", "max_trials", "timeout_s", "seed", "sampler",
            "sampler_params", "pruner", "pruner_params", "validation", "status", "best_value",
            "best_trial", "trials_planned", "elapsed_s",
        )},
        "search_space": params,
        "statistics": analytics.stats(optuna_study),
        "trials": [
            {
                "number": trial.number, "state": trial.state.name, "value": trial.value,
                "params": trial.params, "duration_s": round(trial.duration.total_seconds(), 2) if trial.duration else None,
                "started_at": trial.datetime_start.isoformat() if trial.datetime_start else None,
                "finished_at": trial.datetime_complete.isoformat() if trial.datetime_complete else None,
                "user_attrs": trial.user_attrs,
            }
            for trial in optuna_study.get_trials(deepcopy=False)
        ],
        "importance": analytics.importance(optuna_study, params),
        "best_configurations": analytics.best_configurations(optuna_study),
        "exported_at": datetime.now().isoformat(),
        "limitations": [
            "La reproducibilidad no es absoluta: influyen el hardware, el paralelismo y las fuentes de aleatoriedad.",
            "La importancia de hiperparámetros no demuestra causalidad.",
            "Un trial PRUNED no es un fallo: fue detenido por la estrategia de pruning.",
        ],
    }
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return target


def _chart_setup():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({
        "font.size": 8, "axes.titlesize": 9, "axes.titleweight": "bold",
        "axes.edgecolor": "#4b5563", "axes.grid": True, "grid.color": "#e5e7eb",
        "grid.linewidth": 0.6, "figure.facecolor": "white", "savefig.facecolor": "white",
        "savefig.bbox": "tight", "legend.frameon": False,
    })
    return plt


def write_charts(optuna_study, params: list[dict], target_dir: Path, dpi: int = 200) -> list[dict]:
    plt = _chart_setup()
    target_dir.mkdir(parents=True, exist_ok=True)
    charts: list[dict] = []

    history = analytics.history(optuna_study)
    if history.get("available"):
        figure, axis = plt.subplots(figsize=(6.6, 3.4))
        trials = [row["trial"] for row in history["series"]]
        axis.scatter(trials, [row["value"] for row in history["series"]], s=18, color=GREEN_MID,
                     label="Valor del trial", alpha=0.85)
        axis.step(trials, [row["best"] for row in history["series"]], where="post", color="#c97b4a",
                  linewidth=1.6, label="Mejor acumulado")
        axis.set_xlabel("Trial")
        axis.set_ylabel("Valor objetivo")
        axis.set_title("Historia de optimización")
        axis.legend()
        charts.append(_save_chart(figure, target_dir, "historia", dpi))

    importance = analytics.importance(optuna_study, params)
    if importance.get("available"):
        figure, axis = plt.subplots(figsize=(6.2, max(2.2, 0.45 * len(importance["items"]) + 1)))
        names = [row["param"] for row in importance["items"]][::-1]
        values = [row["importance"] for row in importance["items"]][::-1]
        axis.barh(names, values, color=GREEN_MID)
        axis.set_xlabel("Importancia relativa")
        axis.set_title("Importancia de hiperparámetros")
        charts.append(_save_chart(figure, target_dir, "importancia", dpi))

    parallel = analytics.parallel_coordinates(optuna_study, params)
    if parallel.get("available") and parallel["params"]:
        numeric = [name for name in parallel["params"]
                   if all(isinstance(row.get(name), (int, float)) for row in parallel["rows"])]
        if len(numeric) >= 2:
            figure, axis = plt.subplots(figsize=(6.8, 3.4))
            values = [row["value"] for row in parallel["rows"]]
            low, high = min(values), max(values)
            for row in parallel["rows"]:
                ys = [row[name] for name in numeric]
                position = 0 if high == low else (row["value"] - low) / (high - low)
                axis.plot(range(len(numeric)), ys, color=plt.cm.viridis(position), alpha=0.7, linewidth=0.9)
            axis.set_xticks(range(len(numeric)), numeric, rotation=20, ha="right")
            axis.set_title("Coordenadas paralelas")
            charts.append(_save_chart(figure, target_dir, "paralelas", dpi))

    edf = analytics.edf(optuna_study)
    if edf.get("available"):
        figure, axis = plt.subplots(figsize=(5.6, 3.2))
        axis.step([row["value"] for row in edf["points"]], [row["fraction"] for row in edf["points"]],
                  where="post", color=GREEN)
        axis.set_xlabel("Valor objetivo")
        axis.set_ylabel("Proporción acumulada")
        axis.set_title("Distribución empírica (EDF)")
        charts.append(_save_chart(figure, target_dir, "edf", dpi))

    return charts


def _save_chart(figure, directory: Path, name: str, dpi: int) -> dict:
    import matplotlib.pyplot as plt

    png = directory / f"{name}.png"
    svg = directory / f"{name}.svg"
    figure.savefig(png, dpi=dpi)
    figure.savefig(svg, format="svg")
    plt.close(figure)
    from PIL import Image

    with Image.open(png) as image:
        width, height = image.size
    return {"name": name, "png": str(png), "svg": str(svg), "width": width, "height": height, "dpi": dpi}


def write_pdf(optuna_study, params: list[dict], study: dict, target: Path, charts: list[dict]) -> Path:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Image as RLImage
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    target.parent.mkdir(parents=True, exist_ok=True)
    base = getSampleStyleSheet()
    styles = {
        "title": ParagraphStyle("t", parent=base["Title"], fontName="Helvetica-Bold", fontSize=15,
                                textColor=colors.HexColor(GREEN), alignment=TA_CENTER),
        "sub": ParagraphStyle("s", parent=base["Normal"], fontName="Helvetica", fontSize=8.5,
                              textColor=colors.HexColor("#5a6b7b"), alignment=TA_CENTER),
        "h1": ParagraphStyle("h1", parent=base["Heading1"], fontName="Helvetica-Bold", fontSize=11,
                             textColor=colors.HexColor(GREEN), spaceBefore=8, spaceAfter=4),
        "body": ParagraphStyle("b", parent=base["BodyText"], fontName="Helvetica", fontSize=8.4, leading=11),
        "note": ParagraphStyle("n", parent=base["BodyText"], fontName="Helvetica-Oblique", fontSize=7.4,
                               leading=9.5, textColor=colors.HexColor("#5a6b7b")),
        "cell": ParagraphStyle("c", parent=base["BodyText"], fontName="Helvetica", fontSize=7.4, leading=9),
        "cellh": ParagraphStyle("ch", parent=base["BodyText"], fontName="Helvetica-Bold", fontSize=7.4,
                                leading=9, textColor=colors.white),
    }

    def table(rows, widths=None):
        data = [[Paragraph(str(cell), styles["cellh"] if index == 0 else styles["cell"]) for cell in row]
                for index, row in enumerate(rows)]
        flowable = Table(data, colWidths=widths, repeatRows=1)
        flowable.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(GREEN_MID)),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#c9d6ce")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        return flowable

    stats = analytics.stats(optuna_study)
    document = SimpleDocTemplate(str(target), pagesize=A4, leftMargin=1.6 * cm, rightMargin=1.6 * cm,
                                 topMargin=1.4 * cm, bottomMargin=1.3 * cm,
                                 title=f"Estudio {study['code']}", author="SYMOS")
    story = [
        Paragraph("SYMOS · PRJ-12 · Reporte de optimización de hiperparámetros", styles["title"]),
        Paragraph(f"{study['code']} · {study['name']} · generado el {datetime.now().strftime('%Y-%m-%d %H:%M')}",
                  styles["sub"]),
        Spacer(1, 8),
        Paragraph("1. Identificación del experimento", styles["h1"]),
        table([
            ["Campo", "Valor"],
            ["Código", study["code"]],
            ["Estudio", study["name"]],
            ["Objetivo", study.get("objective_code")],
            ["Modelo", study.get("model_code")],
            ["Dataset", study.get("dataset_id")],
            ["Métrica", study.get("metric")],
            ["Dirección", study.get("direction")],
            ["Sampler", study.get("sampler")],
            ["Pruner", study.get("pruner")],
            ["Semilla", study.get("seed")],
            ["Trials planificados", study.get("max_trials")],
            ["Estado", study.get("status")],
        ], widths=[5.0 * cm, 12.4 * cm]),
        Paragraph("2. Configuración del espacio de búsqueda", styles["h1"]),
    ]
    space_rows = [["Parámetro", "Tipo", "Rango / opciones", "Condición"]]
    for param in params:
        if param.get("choices"):
            detail = ", ".join(str(value) for value in param["choices"])
        else:
            detail = f"{param.get('low')} – {param.get('high')}"
        space_rows.append([
            param["name"], param["param_type"], detail,
            f"{param.get('condition_param')} = {param.get('condition_value')}" if param.get("condition_param") else "—",
        ])
    story.append(table(space_rows, widths=[4.4 * cm, 2.6 * cm, 8.4 * cm, 2.0 * cm]))
    story.append(Paragraph("3. Resultados de los trials", styles["h1"]))
    story.append(table([
        ["Métrica", "Valor"],
        ["Trials totales", stats["trials"]],
        ["Completados", stats["complete"]],
        ["Descartados (pruned)", stats["pruned"]],
        ["Fallidos", stats["failed"]],
        ["Mejor valor", stats["best_value"]],
        ["Peor valor", stats["worst_value"]],
        ["Media", stats["mean"]],
        ["Mediana", stats["median"]],
        ["Desviación estándar", stats["std"]],
        ["Tiempo medio por trial (s)", stats["mean_duration_s"]],
        ["Tiempo total (s)", stats["total_duration_s"]],
    ], widths=[7.0 * cm, 10.4 * cm]))
    best = analytics.best_configurations(optuna_study).get("rows", [])
    if best:
        story.append(Paragraph("4. Mejor configuración encontrada", styles["h1"]))
        rows = [["Posición", "Trial", "Valor", "Hiperparámetros"]]
        for row in best[:5]:
            params_text = ", ".join(f"{key}={value}" for key, value in row["params"].items())
            rows.append([row["rank"], row["trial"], row["value"], params_text])
        story.append(table(rows, widths=[1.8 * cm, 1.6 * cm, 2.2 * cm, 11.8 * cm]))
    if charts:
        story.append(Paragraph("5. Gráficos de optimización", styles["h1"]))
        for chart in charts:
            try:
                story.append(RLImage(chart["png"], width=15.5 * cm, height=15.5 * cm * chart["height"] / max(chart["width"], 1)))
                story.append(Paragraph(chart["name"].replace("_", " ").capitalize(), styles["note"]))
            except Exception:  # noqa: BLE001
                continue
    story.append(Paragraph("6. Observaciones y limitaciones", styles["h1"]))
    for line in (
        "Los trials PRUNED se detuvieron por la estrategia de pruning: no son fallos.",
        "La importancia de hiperparámetros describe asociación con el objetivo, no causalidad.",
        "La reproducibilidad no es absoluta: influyen hardware, paralelismo y fuentes de aleatoriedad.",
        "El conjunto de prueba no se usó para seleccionar hiperparámetros; la evaluación externa se "
        "informa por separado cuando está disponible.",
        "Los resultados de un estudio de prueba no constituyen evidencia científica del proyecto.",
    ):
        story.append(Paragraph(f"• {line}", styles["body"]))
    document.build(story)
    return target
