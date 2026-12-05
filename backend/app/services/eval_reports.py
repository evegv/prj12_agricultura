"""Reportes de la Fase 3: PDF, Excel, CSV y JSON con las secciones del prompt."""
from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path

import matplotlib
import numpy as np
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.enums import TA_CENTER  # noqa: E402
from reportlab.lib.pagesizes import A4, landscape  # noqa: E402
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # noqa: E402
from reportlab.lib.units import cm  # noqa: E402
from reportlab.platypus import Image as RLImage  # noqa: E402
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle  # noqa: E402

GREEN = colors.HexColor("#1a3d2b")
GREEN_MID = colors.HexColor("#2d6a4f")
PALE = colors.HexColor("#eef4f0")
GREY = colors.HexColor("#5a6b7b")
FILL = PatternFill("solid", fgColor="2D6A4F")
PALETTE = ["#1a3d2b", "#2d6a4f", "#58a377", "#8bc3a0", "#c97b4a", "#d69e2e", "#2b6cb0", "#6b7280"]

SECTIONS = [
    "Identificación del experimento",
    "Objetivo y descripción del dataset",
    "Modelos evaluados",
    "Metodología experimental",
    "Métricas por modelo",
    "Resultados por clase",
    "Matrices de confusión",
    "Curvas ROC y Precision-Recall",
    "Pruebas estadísticas",
    "Intervalos de confianza",
    "Análisis de errores",
    "Interpretabilidad y explicabilidad",
    "Comparación de modelos",
    "Modelo recomendado",
    "Limitaciones",
    "Conclusiones y recomendaciones",
]


def _fmt(value) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("t", parent=base["Title"], fontName="Helvetica-Bold", fontSize=15, textColor=GREEN, alignment=TA_CENTER),
        "sub": ParagraphStyle("s", parent=base["Normal"], fontName="Helvetica", fontSize=8.5, textColor=GREY, alignment=TA_CENTER),
        "h1": ParagraphStyle("h1", parent=base["Heading1"], fontName="Helvetica-Bold", fontSize=11, textColor=GREEN, spaceBefore=8, spaceAfter=4),
        "body": ParagraphStyle("b", parent=base["BodyText"], fontName="Helvetica", fontSize=8.2, leading=10.8),
        "note": ParagraphStyle("n", parent=base["BodyText"], fontName="Helvetica-Oblique", fontSize=7.4, leading=9.6, textColor=GREY),
        "cell": ParagraphStyle("c", parent=base["BodyText"], fontName="Helvetica", fontSize=7.1, leading=8.8),
        "cellh": ParagraphStyle("ch", parent=base["BodyText"], fontName="Helvetica-Bold", fontSize=7.1, leading=8.8, textColor=colors.white),
    }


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


def figures(data: dict, directory: Path) -> list[dict]:
    """Genera las figuras principales del reporte."""
    directory.mkdir(parents=True, exist_ok=True)
    payload = data["dashboard"]
    table = payload["table"]
    results = data["results"]
    out: list[dict] = []

    # 1. F1 macro por modelo
    labels = [item["label"][:28] for item in table]
    values = [item["f1_macro_mean"] or 0 for item in table]
    errors = [item["f1_macro_std"] or 0 for item in table]
    fig, axis = plt.subplots(figsize=(7.0, 3.2), dpi=170)
    axis.bar(labels, values, yerr=errors, capsize=4, color="#2d6a4f")
    axis.set_ylim(0, 1)
    axis.set_ylabel("F1 macro")
    axis.set_title("F1 macro por modelo (media ± desviación entre folds)", fontsize=9, color="#1a3d2b")
    axis.grid(axis="y", alpha=0.25)
    axis.tick_params(axis="x", labelsize=7, rotation=15)
    fig.tight_layout()
    path = directory / "f1_por_modelo.png"
    fig.savefig(path, facecolor="white")
    plt.close(fig)
    out.append({"id": "F1", "title": "F1 macro por modelo", "path": str(path)})

    # 2. Boxplot de folds por modelo
    fig, axis = plt.subplots(figsize=(7.0, 3.2), dpi=170)
    series, names = [], []
    for model in results["models"]:
        values = [fold["metrics"].get("f1_macro") for fold in model["metrics_folds"] if fold["metrics"].get("f1_macro") is not None]
        if values:
            series.append(values)
            names.append(model["label"][:22])
    if series:
        axis.boxplot(series, tick_labels=names, patch_artist=True, boxprops={"facecolor": "#8bc3a0"}, medianprops={"color": "#1a3d2b"})
        axis.set_ylim(0, 1)
        axis.set_ylabel("F1 macro")
        axis.set_title("Distribución del F1 macro entre los cinco folds externos", fontsize=9, color="#1a3d2b")
        axis.tick_params(axis="x", labelsize=7, rotation=12)
        axis.grid(axis="y", alpha=0.25)
        fig.tight_layout()
        path = directory / "folds_boxplot.png"
        fig.savefig(path, facecolor="white")
        plt.close(fig)
        out.append({"id": "F2", "title": "Variabilidad entre folds", "path": str(path)})
    else:
        plt.close(fig)

    # 3. Matriz de confusión del mejor modelo
    best_id = payload["kpis"]["best_model"]["experiment_id"] if payload["kpis"].get("best_model") else None
    best_model = next((model for model in results["models"] if model["experiment_id"] == best_id), None)
    if best_model:
        confusion = next((item for item in best_model["confusion"] if item["scope"] == "pooled"), None)
        if confusion:
            matrix = np.asarray(confusion["matrix"])
            labels = confusion["labels"]
            fig, axis = plt.subplots(figsize=(5.4, 4.4), dpi=170)
            image = axis.imshow(matrix, cmap="Greens")
            axis.set_xticks(range(len(labels)), labels, rotation=30, ha="right", fontsize=7)
            axis.set_yticks(range(len(labels)), labels, fontsize=7)
            for i in range(matrix.shape[0]):
                for j in range(matrix.shape[1]):
                    axis.text(j, i, str(matrix[i, j]), ha="center", va="center", fontsize=7,
                              color="white" if matrix[i, j] > matrix.max() * 0.6 else "#1a3d2b")
            fig.colorbar(image, ax=axis, shrink=0.8)
            axis.set_title("Matriz de confusión (predicciones externas concatenadas)", fontsize=9, color="#1a3d2b")
            axis.set_xlabel("Predicción", fontsize=8)
            axis.set_ylabel("Clase real", fontsize=8)
            fig.tight_layout()
            path = directory / "confusion_mejor_modelo.png"
            fig.savefig(path, facecolor="white")
            plt.close(fig)
            out.append({"id": "F3", "title": "Matriz de confusión del modelo recomendado", "path": str(path)})

        # 4. Curvas ROC del mejor modelo
        roc = [item for item in best_model["roc"] if item["scope"] == "pooled"]
        if roc:
            fig, axis = plt.subplots(figsize=(5.4, 4.2), dpi=170)
            for index, curve in enumerate(roc):
                axis.plot(curve["fpr"], curve["tpr"], lw=1.4, color=PALETTE[index % len(PALETTE)],
                          label=f"{curve['class_name']} (AUC {curve['auc']:.3f})")
            axis.plot([0, 1], [0, 1], "--", color="#9ca3af", lw=1)
            axis.set_title("Curvas ROC one-vs-rest (predicciones concatenadas)", fontsize=9, color="#1a3d2b")
            axis.set_xlabel("Tasa de falsos positivos", fontsize=8)
            axis.set_ylabel("Tasa de verdaderos positivos", fontsize=8)
            axis.legend(fontsize=6, loc="lower right")
            axis.grid(alpha=0.25)
            fig.tight_layout()
            path = directory / "roc_mejor_modelo.png"
            fig.savefig(path, facecolor="white")
            plt.close(fig)
            out.append({"id": "F4", "title": "Curvas ROC del modelo recomendado", "path": str(path)})

        # 5. Curvas Precision-Recall
        pr = [item for item in best_model["pr"] if item["scope"] == "pooled"]
        if pr:
            fig, axis = plt.subplots(figsize=(5.4, 4.2), dpi=170)
            for index, curve in enumerate(pr):
                axis.plot(curve["recall"], curve["precision"], lw=1.4, color=PALETTE[index % len(PALETTE)],
                          label=f"{curve['class_name']} (AP {curve['ap']:.3f})")
                axis.axhline(curve["baseline"], color=PALETTE[index % len(PALETTE)], ls=":", lw=0.8, alpha=0.6)
            axis.set_title("Curvas Precision-Recall (línea punteada: prevalencia)", fontsize=9, color="#1a3d2b")
            axis.set_xlabel("Recall", fontsize=8)
            axis.set_ylabel("Precision", fontsize=8)
            axis.legend(fontsize=6, loc="lower left")
            axis.grid(alpha=0.25)
            fig.tight_layout()
            path = directory / "pr_mejor_modelo.png"
            fig.savefig(path, facecolor="white")
            plt.close(fig)
            out.append({"id": "F5", "title": "Curvas Precision-Recall del modelo recomendado", "path": str(path)})
    return out


def write_json(data: dict, target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return target


def write_csv(data: dict, target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    dashboard = data["dashboard"]
    results = data["results"]
    with target.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(["Evaluación", dashboard["run"]["code"], dashboard["run"]["name"]])
        writer.writerow(["Dataset", dashboard["run"]["dataset_code"], dashboard["run"]["dataset_version"]])
        writer.writerow(["Generado", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")])
        writer.writerow([])
        writer.writerow(["Modelo", "Accuracy", "Precisión macro", "Recall macro", "F1 macro (media)", "F1 macro (desv.)",
                         "Balanced accuracy", "ROC-AUC", "PR-AUC", "Inferencia (ms)", "Parámetros"])
        for row in dashboard["table"]:
            writer.writerow([
                row["label"], row["accuracy"], row["precision_macro"], row["recall_macro"],
                row["f1_macro_mean"], row["f1_macro_std"], row["balanced_accuracy"], row["roc_auc_ovr"],
                row["pr_auc"], row["inference_ms"], row["n_params"],
            ])
        writer.writerow([])
        writer.writerow(["Clase", "Modelo", "Precisión", "Recall", "F1", "Soporte"])
        for model in results["models"]:
            for row in model["classes"]:
                writer.writerow([row["class_name"], model["label"], row["precision"], row["recall"], row["f1"], row["support"]])
        writer.writerow([])
        writer.writerow(["Prueba", "Métrica", "Estadístico", "p", "p ajustado", "Decisión", "Interpretación"])
        for row in results["statistics"]:
            writer.writerow([row["test_name"], row["metric"], row["statistic"], row["p_value"], row["p_adjusted"],
                             row["decision"], row["interpretation"]])
    return target


def write_xlsx(data: dict, target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    dashboard = data["dashboard"]
    results = data["results"]
    workbook = Workbook()
    cover = workbook.active
    cover.title = "Portada"
    cover["A1"] = "SYMOS · Fase 3 · Reporte de evaluación de modelos"
    cover["A1"].font = Font(bold=True, size=14, color="1A3D2B")
    info = [
        ("Evaluación", f"{dashboard['run']['code']} — {dashboard['run']['name']}"),
        ("Dataset", f"{dashboard['run']['dataset_code']} (v{dashboard['run']['dataset_version']})"),
        ("Modelos", len(dashboard["table"])),
        ("Predicciones externas", dashboard["kpis"]["predictions"]),
        ("Clases", dashboard["kpis"]["classes"]),
        ("Generado", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")),
    ]
    for index, (label, value) in enumerate(info, start=3):
        cover[f"A{index}"] = label
        cover[f"A{index}"].font = Font(bold=True)
        cover[f"B{index}"] = value
    cover.column_dimensions["A"].width = 24
    cover.column_dimensions["B"].width = 80

    models_sheet = workbook.create_sheet("Modelos")
    models_sheet.append(["Modelo", "Código", "Accuracy", "Precisión macro", "Recall macro", "F1 macro (media)",
                         "F1 macro (desv.)", "Balanced accuracy", "ROC-AUC", "PR-AUC", "Kappa", "MCC",
                         "Inferencia (ms)", "Parámetros", "Checkpoint MB"])
    for cell in models_sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = FILL
    for row in dashboard["table"]:
        models_sheet.append([row["label"], row["code"], row["accuracy"], row["precision_macro"], row["recall_macro"],
                             row["f1_macro_mean"], row["f1_macro_std"], row["balanced_accuracy"], row["roc_auc_ovr"],
                             row["pr_auc"], row["kappa"], row["mcc"], row["inference_ms"], row["n_params"],
                             row["checkpoint_size_mb"]])
    for index in range(1, 16):
        models_sheet.column_dimensions[get_column_letter(index)].width = 16

    class_sheet = workbook.create_sheet("Por clase")
    class_sheet.append(["Modelo", "Clase", "Precisión", "Recall", "F1", "Soporte", "Especificidad"])
    for cell in class_sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = FILL
    for model in results["models"]:
        for row in model["classes"]:
            class_sheet.append([model["label"], row["class_name"], row["precision"], row["recall"], row["f1"],
                                row["support"], row["specificity"]])
    for index in range(1, 8):
        class_sheet.column_dimensions[get_column_letter(index)].width = 18

    stats_sheet = workbook.create_sheet("Estadística")
    stats_sheet.append(["Prueba", "Tipo", "Métrica", "Modelo A", "Modelo B", "Estadístico", "gl", "p", "p ajustado",
                        "Decisión", "Tamaño del efecto", "Interpretación"])
    for cell in stats_sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = FILL
    for row in results["statistics"]:
        stats_sheet.append([row["test_name"], row["kind"], row["metric"], row.get("model_a"), row.get("model_b"),
                            row.get("statistic"), row.get("df"), row.get("p_value"), row.get("p_adjusted"),
                            row.get("decision"), row.get("effect_size"), row.get("interpretation")])
    stats_sheet.column_dimensions["L"].width = 90

    ci_sheet = workbook.create_sheet("Intervalos")
    ci_sheet.append(["Modelo", "Métrica", "Ámbito", "Media", "Límite inferior", "Límite superior", "Método", "n"])
    for cell in ci_sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = FILL
    for model in results["models"]:
        for row in model["ci"]:
            ci_sheet.append([model["label"], row["metric"], row["scope"], row["mean"], row["lower"], row["upper"],
                             row["method"], row["n"]])
    for index in range(1, 9):
        ci_sheet.column_dimensions[get_column_letter(index)].width = 18

    recommendation = workbook.create_sheet("Recomendación")
    recommendation.append(["Ranking", "Modelo", "Puntuación", "Recomendado", "Justificación"])
    for cell in recommendation[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = FILL
    for row in dashboard["ranking"]:
        label = next((item["label"] for item in dashboard["table"] if item["experiment_id"] == row["experiment_id"]), row["experiment_id"])
        recommendation.append([row["rank"], label, row["score"], "sí" if row["recommended"] else "no", row["justification"]])
    recommendation.column_dimensions["E"].width = 110
    for row in recommendation.iter_rows(min_row=2, min_col=5, max_col=5):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")

    interp = workbook.create_sheet("Interpretaciones")
    interp.append(["ID", "Título", "Interpretación"])
    for cell in interp[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = FILL
    for item in dashboard["interpretations"]:
        interp.append([item["id"], item["title"], item["text"]])
    interp.column_dimensions["C"].width = 110
    workbook.save(target)
    return target


def write_pdf(data: dict, target: Path, figure_list: list[dict] | None = None) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    styles = _styles()
    dashboard = data["dashboard"]
    results = data["results"]
    run = dashboard["run"]
    document = SimpleDocTemplate(
        str(target), pagesize=landscape(A4), leftMargin=1.6 * cm, rightMargin=1.6 * cm,
        topMargin=1.4 * cm, bottomMargin=1.3 * cm,
        title=f"SYMOS · Fase 3 · {run['code']}", author="SYMOS",
    )
    story: list = [
        Paragraph("SYMOS · Fase 3 · Informe de evaluación y validación estadística de modelos", styles["title"]),
        Paragraph(
            f"{run['code']} · {run['name']} · dataset {run['dataset_code']} (v{run['dataset_version']}) · "
            f"{len(dashboard['table'])} modelos · {dashboard['kpis']['predictions']} predicciones externas · "
            f"generado el {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
            styles["sub"],
        ),
        Spacer(1, 8),
        Paragraph("1. Identificación del experimento", styles["h1"]),
    ]
    identity = [
        ["Evaluación", run["code"]],
        ["Estado", run["status"]],
        ["Dataset", f"{run['dataset_code']} — {run['dataset_name']} (v{run['dataset_version']})"],
        ["Clases evaluadas", str(dashboard["kpis"]["classes"])],
        ["Modelos", str(dashboard["kpis"]["models"])],
        ["Predicciones externas", str(dashboard["kpis"]["predictions"])],
        ["Fecha", run["created_at"] or ""],
    ]
    story.append(_table(["Campo", "Valor"], identity, styles))

    story.append(Paragraph("2. Objetivo y metodología", styles["h1"]))
    alpha = results["hypotheses"]["alpha"]
    story.append(Paragraph(
        "Objetivo: evaluar y comparar el rendimiento de los modelos entrenados en la Fase 2 sobre las "
        "predicciones de evaluación externa, determinar si las diferencias observadas tienen evidencia "
        "estadística y recomendar un modelo con criterios transparentes.", styles["body"]))
    story.append(Paragraph(
        f"Metodología: validación cruzada anidada de 5 folds externos y 3 internos; las métricas se calculan "
        f"sobre las predicciones externas congeladas (una por imagen) y, por separado, por fold. "
        f"Nivel de significancia α = {alpha}, correcciones por comparaciones múltiples (Holm, Bonferroni y "
        f"Benjamini-Hochberg) e intervalos de confianza por bootstrap. No se reentrena ni se reoptimiza.", styles["body"]))

    story.append(Paragraph("3. Modelos evaluados", styles["h1"]))
    header = ["Modelo", "Accuracy", "Precisión macro", "Recall macro", "F1 macro (media)", "Desv.", "Balanced acc.",
              "ROC-AUC", "PR-AUC", "Inferencia (ms)"]
    rows = [
        [row["label"], _fmt(row["accuracy"]), _fmt(row["precision_macro"]), _fmt(row["recall_macro"]),
         _fmt(row["f1_macro_mean"]), _fmt(row["f1_macro_std"]), _fmt(row["balanced_accuracy"]),
         _fmt(row["roc_auc_ovr"]), _fmt(row["pr_auc"]), f"{row['inference_ms']:.1f}"]
        for row in dashboard["table"]
    ]
    story.append(_table(header, rows, styles))
    story.append(Paragraph(
        "La media y la desviación corresponden a los cinco folds externos; las demás métricas se calculan "
        "sobre las predicciones concatenadas. Ambas perspectivas se informan por separado y no se mezclan.",
        styles["note"]))
    story.append(Spacer(1, 6))

    story.append(Paragraph("4. Resultados por clase (mejor modelo)", styles["h1"]))
    best_id = dashboard["kpis"]["best_model"]["experiment_id"] if dashboard["kpis"].get("best_model") else None
    best_model = next((model for model in results["models"] if model["experiment_id"] == best_id), results["models"][0])
    class_rows = [[row["class_name"], _fmt(row["precision"]), _fmt(row["recall"]), _fmt(row["f1"]),
                   row["support"], _fmt(row["specificity"])] for row in best_model["classes"]]
    story.append(_table(["Clase", "Precisión", "Recall", "F1", "Soporte", "Especificidad"], class_rows, styles))

    story.append(Paragraph("5. Pruebas estadísticas", styles["h1"]))
    stats_rows = []
    for row in results["statistics"]:
        stats_rows.append([row["test_name"], row["metric"], _fmt(row["statistic"]), _fmt(row["p_value"]),
                           _fmt(row["p_adjusted"]), row["decision"]])
    if stats_rows:
        story.append(_table(["Prueba", "Métrica", "Estadístico", "p", "p ajustado", "Decisión"], stats_rows, styles))
    for row in results["statistics"]:
        if row["kind"] in {"global", "pairwise", "mcnemar"}:
            story.append(Paragraph(f"<b>{row['test_name']} ({row['metric']}).</b> {row['interpretation']}", styles["body"]))
            story.append(Spacer(1, 2))

    story.append(Paragraph("6. Intervalos de confianza", styles["h1"]))
    ci_rows = []
    for model in results["models"]:
        for row in model["ci"]:
            ci_rows.append([model["label"], row["metric"], row["scope"], _fmt(row["mean"]), _fmt(row["lower"]),
                            _fmt(row["upper"]), row["method"]])
    if ci_rows:
        story.append(_table(["Modelo", "Métrica", "Ámbito", "Media", "Inferior", "Superior", "Método"], ci_rows, styles))
    story.append(Paragraph(
        "Se distinguen los intervalos sobre las predicciones externas (bootstrap por imagen) de los "
        "relacionados con la variabilidad entre folds, que con n = 5 son solo orientativos.", styles["note"]))

    story.append(Paragraph("7. Comparación de modelos", styles["h1"]))
    comparison_rows = [
        [_fmt(row["mean_a"]), _fmt(row["mean_b"]), f"{row['delta']:+.4f}",
         f"[{_fmt(row['ci_low'])}, {_fmt(row['ci_high'])}]", _fmt(row["p_value"]), row["verdict"]]
        for row in results["comparisons"]
    ]
    if comparison_rows:
        story.append(_table(["Media A", "Media B", "Delta F1", "IC 95 %", "p (McNemar)", "Veredicto"], comparison_rows, styles))

    story.append(Paragraph("8. Modelo recomendado", styles["h1"]))
    if dashboard["ranking"]:
        top = dashboard["ranking"][0]
        label = next((item["label"] for item in dashboard["table"] if item["experiment_id"] == top["experiment_id"]), "")
        story.append(Paragraph(f"<b>Recomendación:</b> {label} (puntuación {top['score']:.4f}, rango 1).", styles["body"]))
        story.append(Paragraph(top["justification"], styles["body"]))
        story.append(Paragraph(top["conditions"], styles["body"]))
    ranking_rows = [
        [row["rank"], next((item["label"] for item in dashboard["table"] if item["experiment_id"] == row["experiment_id"]), ""),
         f"{row['score']:.4f}", "sí" if row["recommended"] else "no"]
        for row in dashboard["ranking"]
    ]
    story.append(_table(["Rango", "Modelo", "Puntuación", "Recomendado"], ranking_rows, styles))

    story.append(Paragraph("9. Interpretación automática de resultados", styles["h1"]))
    for item in dashboard["interpretations"]:
        story.append(Paragraph(f"<b>{item['id']}. {item['title']}.</b> {item['text']}", styles["body"]))
        story.append(Spacer(1, 2))

    if figure_list:
        story.append(PageBreak())
        story.append(Paragraph("10. Figuras", styles["h1"]))
        for figure in figure_list:
            story.append(Paragraph(figure["title"], styles["h2"] if "h2" in styles else styles["h1"]))
            try:
                story.append(RLImage(figure["path"], width=15.5 * cm, height=8 * cm, kind="proportional"))
            except Exception:  # noqa: BLE001
                pass
            story.append(Spacer(1, 6))

    story.append(Paragraph("11. Limitaciones", styles["h1"]))
    for limitation in dashboard["limitations"]:
        story.append(Paragraph(f"• {limitation}", styles["body"]))

    story.append(Paragraph("12. Conclusiones y recomendaciones", styles["h1"]))
    conclusions = [
        ("Resultados descriptivos", dashboard["interpretations"][0]["text"] if dashboard["interpretations"] else ""),
        ("Evidencia estadística", " ".join(
            row["interpretation"] for row in results["statistics"] if row["kind"] == "mcnemar"
        ) or "No se registraron pruebas de McNemar."),
        ("Interpretabilidad (XAI)", (
            f"Se registraron {dashboard['kpis']['explanations']} explicaciones. "
            "Los mapas de activación describen regiones asociadas a la respuesta del modelo y no "
            "constituyen evidencia causal."
        )),
        ("Recomendación técnica", dashboard["ranking"][0]["conditions"] if dashboard["ranking"] else ""),
    ]
    for title, text in conclusions:
        story.append(Paragraph(f"<b>{title}.</b> {text}", styles["body"]))
        story.append(Spacer(1, 3))

    def footer(canvas, doc_obj):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(GREY)
        canvas.drawString(1.6 * cm, 0.8 * cm, "SYMOS · Fase 3 · informe de evaluación generado automáticamente")
        canvas.drawRightString(A4[1] - 1.6 * cm, 0.8 * cm, f"Página {doc_obj.page}")
        canvas.restoreState()

    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return target
