"""Generador de figuras científicas de la Fase 5.

Todas las figuras rasterizadas se exportan a **600 DPI** (PNG y TIFF) y, cuando el contenido
lo permite, también en **SVG** y **PDF vectorial**. No se reescala ninguna imagen original
para simular resolución: la resolución de exportación es una propiedad del archivo, no de la
resolución espacial de la fuente.

Cada figura devuelve sus metadatos completos: número, título, descripción, leyenda, ejes,
unidades, escala de color, fuente, procedimiento, interpretación y limitaciones.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from PIL import Image  # noqa: E402

GREEN = "#1a3d2b"
GREEN_MID = "#2d6a4f"
PALETTE = ["#1a3d2b", "#2d6a4f", "#58a377", "#8bc3a0", "#c97b4a", "#d69e2e", "#2b6cb0", "#6b7280"]
DPI = 600


def _style() -> None:
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
            "font.size": 9,
            "axes.titlesize": 10,
            "axes.titleweight": "bold",
            "axes.labelsize": 9,
            "axes.edgecolor": "#4b5563",
            "axes.linewidth": 0.8,
            "axes.grid": True,
            "grid.color": "#e5e7eb",
            "grid.linewidth": 0.6,
            "xtick.labelsize": 8,
            "ytick.labelsize": 8,
            "legend.fontsize": 8,
            "legend.frameon": False,
            "figure.facecolor": "white",
            "savefig.facecolor": "white",
            "savefig.bbox": "tight",
            "savefig.pad_inches": 0.05,
        }
    )


def _save(figure, directory: Path, code: str, formats: list[str], dpi: int = DPI) -> dict:
    directory.mkdir(parents=True, exist_ok=True)
    paths: dict[str, str] = {}
    for fmt in formats:
        target = directory / f"{code}.{fmt}"
        if fmt == "png":
            figure.savefig(target, dpi=dpi, format="png")
        elif fmt == "tiff":
            figure.savefig(target, dpi=dpi, format="tiff", pil_kwargs={"compression": "tiff_lzw"})
        elif fmt == "svg":
            figure.savefig(target, format="svg")
        elif fmt == "pdf":
            figure.savefig(target, format="pdf")
        paths[fmt] = str(target)
    plt.close(figure)
    width = height = 0
    real_dpi = None
    if "png" in paths:
        with Image.open(paths["png"]) as image:
            width, height = image.size
            dpi_info = image.info.get("dpi")
            real_dpi = round(float(dpi_info[0]), 1) if dpi_info else None
    return {
        "paths": paths,
        "formats": list(paths),
        "dpi": real_dpi or dpi,
        "width_px": width,
        "height_px": height,
    }


def _figure(width: float = 6.4, height: float = 3.8):
    _style()
    return plt.subplots(figsize=(width, height))


def _meta(code, title, description, legend, axes, units, color_scale, source, procedure,
          limitations, evidence=None, kind="figura") -> dict:
    return {
        "code": code,
        "title": title,
        "description": description,
        "legend": legend,
        "axes": axes,
        "units": units,
        "color_scale": color_scale,
        "source": source,
        "procedure": procedure,
        "interpretation": "",
        "limitations": limitations,
        "evidence": evidence or {},
    }


# ---------------------------------------------------------------------------
# Fase 1 · Datos
# ---------------------------------------------------------------------------
def figure_categories(context: dict, directory: Path, formats: list[str], dpi: int) -> dict | None:
    totals: dict[str, int] = {}
    for item in context["dataset"]["items"]:
        for category in item["categories"]:
            totals[category["name"]] = totals.get(category["name"], 0) + category["images"]
    if not totals:
        return None
    names = list(totals)
    values = [totals[name] for name in names]
    figure, axis = _figure(6.6, 3.6)
    bars = axis.bar(names, values, color=GREEN_MID, width=0.6)
    axis.bar_label(bars, fmt="%d", fontsize=7, padding=2)
    axis.set_xlabel("Categoría")
    axis.set_ylabel("Número de imágenes (u)")
    axis.set_title("Distribución de imágenes por categoría")
    axis.tick_params(axis="x", rotation=20)
    axis.set_ylim(0, max(values) * 1.18)
    saved = _save(figure, directory, "F01", formats, dpi)
    return {
        "code": "F01",
        **_meta(
            "F01", "Distribución de imágenes por categoría",
            "Número de imágenes disponibles en cada categoría temática del conjunto de datos.",
            "Barras simples; la altura representa el número de imágenes.",
            {"x": "Categoría", "y": "Número de imágenes"}, {"x": "nominal", "y": "imágenes (u)"},
            "No aplica (barras de una sola serie)", "Fase 1 · image_metadata e image_categories",
            "Conteo por categoría y representación con barras verticales.",
            "Un desbalance acusado limita la interpretación del F1 macro.",
            {"counts": totals, "total": sum(values)},
        ),
        **saved,
    }


def figure_groups(context: dict, directory: Path, formats: list[str], dpi: int) -> dict | None:
    rows = []
    for item in context["dataset"]["items"]:
        rows.extend(item["per_group"])
    rows = [row for row in rows if row["images"] > 0]
    if not rows:
        return None
    labels = [f"{row['code']}" for row in rows]
    values = [row["images"] for row in rows]
    figure, axis = _figure(5.0, 4.0)
    wedges, _texts, autotexts = axis.pie(
        values, labels=labels, autopct="%1.0f%%", startangle=90,
        colors=[PALETTE[index % len(PALETTE)] for index in range(len(values))],
        textprops={"fontsize": 7}, wedgeprops={"edgecolor": "white", "linewidth": 0.8},
    )
    for text in autotexts:
        text.set_fontsize(7)
        text.set_color("white")
    axis.set_title("Imágenes por grupo de validación")
    axis.axis("equal")
    axis.grid(False)
    saved = _save(figure, directory, "F02", formats, dpi)
    return {
        "code": "F02",
        **_meta(
            "F02", "Imágenes por grupo de validación",
            "Proporción de imágenes asignadas a cada grupo definido en el dataset.",
            "Cada porción representa un grupo; el porcentaje se calcula sobre el total agrupado.",
            {"x": "—", "y": "—"}, {"x": "—", "y": "imágenes (u)"},
            "Paleta cualitativa; los colores identifican grupos, no magnitudes.",
            "Fase 1 · image_groups e image_metadata",
            "Agrupación por código de grupo y gráfico circular con porcentajes.",
            "Con muchos grupos el gráfico circular pierde legibilidad; en ese caso es preferible una tabla.",
            {"groups": len(rows)},
        ),
        **saved,
    }


def figure_size_histogram(context: dict, directory: Path, formats: list[str], dpi: int) -> dict | None:
    values: list[float] = []
    for item in context["dataset"]["items"]:
        values.extend(item["size_distribution_kb"])
    if len(values) < 5:
        return None
    figure, axis = _figure(6.2, 3.6)
    axis.hist(values, bins=min(24, max(6, len(values) // 6)), color=GREEN_MID, edgecolor="white", linewidth=0.6)
    axis.axvline(float(np.mean(values)), color="#c97b4a", linestyle="--", linewidth=1.2,
                 label=f"Media: {np.mean(values):.1f} KB")
    axis.set_xlabel("Tamaño del archivo (KB)")
    axis.set_ylabel("Número de imágenes (u)")
    axis.set_title("Distribución del tamaño de archivo")
    axis.legend()
    saved = _save(figure, directory, "F03", formats, dpi)
    return {
        "code": "F03",
        **_meta(
            "F03", "Distribución del tamaño de archivo",
            "Histograma del tamaño en disco de las imágenes del conjunto de datos.",
            "Barras: intervalos de tamaño. Línea discontinua: media aritmética.",
            {"x": "Tamaño (KB)", "y": "Número de imágenes"}, {"x": "kilobytes (KB)", "y": "imágenes (u)"},
            "No aplica", "Fase 1 · images.size_bytes",
            "Histograma con número de intervalos proporcional al tamaño de la muestra.",
            "El tamaño de archivo no mide la calidad ni la resolución espacial de la imagen.",
            {"n": len(values), "mean_kb": float(np.mean(values)), "std_kb": float(np.std(values, ddof=1)) if len(values) > 1 else 0.0},
        ),
        **saved,
    }


# ---------------------------------------------------------------------------
# Fase 2 · Entrenamiento
# ---------------------------------------------------------------------------
def figure_f1_by_model(context: dict, directory: Path, formats: list[str], dpi: int) -> dict | None:
    labels, means, stds = [], [], []
    for run in context["evaluation"]["items"]:
        for model in run["models"]:
            values = [row["f1_macro"] for row in model["fold_metrics"] if row["f1_macro"] is not None]
            if not values:
                continue
            labels.append(model["label"][:26])
            means.append(float(np.mean(values)))
            stds.append(float(np.std(values, ddof=1)) if len(values) > 1 else 0.0)
    if not labels:
        return None
    figure, axis = _figure(6.8, 3.8)
    positions = np.arange(len(labels))
    bars = axis.bar(positions, means, yerr=stds, capsize=4, color=GREEN_MID, width=0.55,
                    error_kw={"ecolor": "#c97b4a", "linewidth": 1.1})
    axis.bar_label(bars, fmt="%.3f", fontsize=7, padding=3)
    axis.set_xticks(positions, labels, rotation=20, ha="right")
    axis.set_ylim(0, min(1.15, max(means) + max(stds) + 0.15))
    axis.set_ylabel("F1 macro (0–1)")
    axis.set_title("F1 macro por modelo (media ± desviación entre folds)")
    saved = _save(figure, directory, "F04", formats, dpi)
    return {
        "code": "F04",
        **_meta(
            "F04", "F1 macro por modelo",
            "Rendimiento medio de cada modelo en los cinco folds externos, con su variabilidad.",
            "Barra: media del F1 macro. Bigote: desviación estándar entre folds.",
            {"x": "Modelo", "y": "F1 macro"}, {"x": "nominal", "y": "proporción (0–1)"},
            "No aplica", "Fase 2 y 3 · ml_outer_folds y eval_metrics",
            "Media y desviación estándar muestral del F1 macro de los cinco folds externos.",
            "La desviación con cinco folds es una estimación imprecisa de la variabilidad real.",
            {"models": [{"label": label, "mean": mean, "std": std} for label, mean, std in zip(labels, means, stds)]},
        ),
        **saved,
    }


def figure_fold_boxplot(context: dict, directory: Path, formats: list[str], dpi: int) -> dict | None:
    series, labels = [], []
    for run in context["evaluation"]["items"]:
        for model in run["models"]:
            values = [row["f1_macro"] for row in model["fold_metrics"] if row["f1_macro"] is not None]
            if values:
                series.append(values)
                labels.append(model["label"][:22])
    if not series:
        return None
    figure, axis = _figure(6.6, 3.8)
    box = axis.boxplot(series, tick_labels=labels, patch_artist=True, widths=0.5,
                       medianprops={"color": GREEN, "linewidth": 1.4},
                       flierprops={"marker": "o", "markersize": 3, "markerfacecolor": "#c97b4a", "markeredgecolor": "none"})
    for patch in box["boxes"]:
        patch.set_facecolor("#8bc3a0")
        patch.set_edgecolor(GREEN_MID)
    axis.set_ylabel("F1 macro por fold (0–1)")
    axis.set_title("Variabilidad del F1 macro entre folds externos")
    axis.tick_params(axis="x", rotation=20)
    saved = _save(figure, directory, "F05", formats, dpi)
    return {
        "code": "F05",
        **_meta(
            "F05", "Variabilidad del F1 macro entre folds",
            "Distribución del F1 macro de los cinco folds externos de cada modelo.",
            "Caja: rango intercuartílico. Línea central: mediana. Puntos: valores atípicos.",
            {"x": "Modelo", "y": "F1 macro"}, {"x": "nominal", "y": "proporción (0–1)"},
            "No aplica", "Fase 3 · eval_metrics (ámbito fold)",
            "Diagrama de caja de los cinco valores por modelo.",
            "Con cinco observaciones la caja resume muy pocos datos; no debe sobreinterpretarse.",
            {"series": [{"label": label, "values": values} for label, values in zip(labels, series)]},
        ),
        **saved,
    }


def figure_optuna(context: dict, directory: Path, formats: list[str], dpi: int) -> dict | None:
    points = []
    for item in context["training"]["items"]:
        for trial in item["trials"]:
            if trial["value"] is not None:
                points.append((item["code"], trial["number"], float(trial["value"])))
    if not points:
        return None
    figure, axis = _figure(6.6, 3.6)
    experiments = sorted({point[0] for point in points})
    for index, experiment in enumerate(experiments):
        subset = [point for point in points if point[0] == experiment]
        axis.scatter([point[1] for point in subset], [point[2] for point in subset],
                     s=26, color=PALETTE[index % len(PALETTE)], label=experiment, edgecolor="white", linewidth=0.5)
    axis.set_xlabel("Número de ensayo")
    axis.set_ylabel("F1 macro interno (0–1)")
    axis.set_title("Optimización de hiperparámetros con Optuna")
    axis.legend(fontsize=7)
    saved = _save(figure, directory, "F06", formats, dpi)
    return {
        "code": "F06",
        **_meta(
            "F06", "Optimización de hiperparámetros (Optuna)",
            "Valor objetivo de cada ensayo de optimización por experimento.",
            "Cada color corresponde a un experimento; cada punto, un ensayo.",
            {"x": "Ensayo", "y": "F1 macro interno"}, {"x": "unidades (u)", "y": "proporción (0–1)"},
            "Paleta cualitativa por experimento", "Fase 2 · ml_trials",
            "Dispersión de los valores objetivo registrados durante la optimización interna.",
            "El valor es interno a la validación anidada y no mide el rendimiento externo.",
            {"trials": len(points)},
        ),
        **saved,
    }


def figure_training_time(context: dict, directory: Path, formats: list[str], dpi: int) -> dict | None:
    items = [item for item in context["training"]["items"] if item["duration_s"]]
    if not items:
        return None
    figure, axis = _figure(6.4, 3.4)
    labels = [item["code"][-18:] for item in items]
    values = [item["duration_s"] for item in items]
    bars = axis.barh(labels, values, color=GREEN_MID, height=0.55)
    axis.bar_label(bars, fmt="%.0f s", fontsize=7, padding=3)
    axis.set_xlabel("Duración del entrenamiento (s)")
    axis.set_title("Tiempo de entrenamiento por experimento")
    axis.invert_yaxis()
    saved = _save(figure, directory, "F07", formats, dpi)
    return {
        "code": "F07",
        **_meta(
            "F07", "Tiempo de entrenamiento por experimento",
            "Duración total del proceso de validación anidada de cada experimento.",
            "Barras horizontales con la duración en segundos.",
            {"x": "Duración (s)", "y": "Experimento"}, {"x": "segundos (s)", "y": "nominal"},
            "No aplica", "Fase 2 · ml_experiments.duration_s",
            "Barras horizontales ordenadas por duración registrada.",
            "El tiempo depende del hardware y de la carga del equipo, no solo del modelo.",
            {"durations": values},
        ),
        **saved,
    }


# ---------------------------------------------------------------------------
# Fase 3 · Evaluación
# ---------------------------------------------------------------------------
def figure_confusion(context: dict, directory: Path, formats: list[str], dpi: int) -> dict | None:
    best = None
    for run in context["evaluation"]["items"]:
        for model in run["models"]:
            score = (model["metrics"] or {}).get("f1_macro") or -1
            if best is None or score > best[0]:
                confusion = next((row for row in run["confusions"] if row["experiment_id"] == model["experiment_id"]), None)
                if confusion:
                    best = (score, model["label"], confusion)
    if best is None:
        return None
    _, label, confusion = best
    matrix = np.asarray(confusion["matrix"])
    labels = confusion["labels"]
    figure, axis = _figure(5.4, 4.6)
    image = axis.imshow(matrix, cmap="Greens")
    axis.set_xticks(range(len(labels)), labels, rotation=30, ha="right", fontsize=7)
    axis.set_yticks(range(len(labels)), labels, fontsize=7)
    axis.grid(False)
    threshold = matrix.max() * 0.6 if matrix.size else 0
    for row in range(matrix.shape[0]):
        for column in range(matrix.shape[1]):
            axis.text(column, row, f"{int(matrix[row, column])}", ha="center", va="center", fontsize=6.5,
                      color="white" if matrix[row, column] > threshold else GREEN)
    colorbar = figure.colorbar(image, ax=axis, shrink=0.82)
    colorbar.set_label("Imágenes (u)", fontsize=8)
    axis.set_xlabel("Predicción")
    axis.set_ylabel("Clase real")
    axis.set_title(f"Matriz de confusión · {label[:28]}")
    saved = _save(figure, directory, "F08", formats, dpi)
    return {
        "code": "F08",
        **_meta(
            "F08", f"Matriz de confusión del modelo {label}",
            "Recuento de predicciones por clase real y clase predicha del modelo con mayor F1 macro.",
            "La diagonal recoge los aciertos; fuera de ella están los errores.",
            {"x": "Clase predicha", "y": "Clase real"}, {"x": "nominal", "y": "nominal"},
            "Escala secuencial verde: mayor intensidad, mayor número de imágenes.",
            "Fase 3 · eval_confusion_matrices (ámbito pooled)",
            "Matriz de confusión absoluta sobre las predicciones externas concatenadas.",
            "Los recuentos pequeños en clases con pocas imágenes producen celdas inestables.",
            {"labels": labels, "matrix": matrix.tolist(), "model": label},
        ),
        **saved,
    }


def figure_roc(context: dict, directory: Path, formats: list[str], dpi: int) -> dict | None:
    curves = []
    for run in context["evaluation"]["items"]:
        best_model = max(run["models"], key=lambda model: (model["metrics"] or {}).get("f1_macro") or -1, default=None)
        if best_model is None:
            continue
        for curve in run["roc_curves"]:
            if curve["experiment_id"] == best_model["experiment_id"]:
                curves.append((best_model["label"], curve))
    if not curves:
        return None
    figure, axis = _figure(5.6, 4.6)
    for index, (label, curve) in enumerate(curves):
        axis.plot(curve["fpr"], curve["tpr"], linewidth=1.4, color=PALETTE[index % len(PALETTE)],
                  label=f"{curve['class_name']} (AUC {curve['auc']:.3f})")
    axis.plot([0, 1], [0, 1], linestyle="--", color="#9ca3af", linewidth=1.0, label="Azar")
    axis.set_xlabel("Tasa de falsos positivos (1 − especificidad)")
    axis.set_ylabel("Tasa de verdaderos positivos (sensibilidad)")
    axis.set_title("Curvas ROC one-vs-rest")
    axis.legend(loc="lower right", fontsize=6.5)
    axis.set_xlim(0, 1)
    axis.set_ylim(0, 1.02)
    saved = _save(figure, directory, "F09", formats, dpi)
    return {
        "code": "F09",
        **_meta(
            "F09", "Curvas ROC del modelo recomendado",
            "Curvas ROC one-vs-rest por clase calculadas con las probabilidades externas.",
            "Cada color representa una clase; la línea discontinua es el clasificador aleatorio.",
            {"x": "Tasa de falsos positivos", "y": "Tasa de verdaderos positivos"},
            {"x": "proporción (0–1)", "y": "proporción (0–1)"},
            "Paleta cualitativa por clase", "Fase 3 · eval_roc_curves (ámbito pooled)",
            "Curva ROC por clase con AUC calculada por integración trapezoidal.",
            "El AUC resume el orden de las probabilidades y oculta los umbrales concretos.",
            {"curves": [{"class": curve["class_name"], "auc": curve["auc"]} for _, curve in curves]},
        ),
        **saved,
    }


def figure_pr(context: dict, directory: Path, formats: list[str], dpi: int) -> dict | None:
    curves = []
    for run in context["evaluation"]["items"]:
        best_model = max(run["models"], key=lambda model: (model["metrics"] or {}).get("f1_macro") or -1, default=None)
        if best_model is None:
            continue
        for curve in run["pr_curves"]:
            if curve["experiment_id"] == best_model["experiment_id"]:
                curves.append(curve)
    if not curves:
        return None
    figure, axis = _figure(5.6, 4.6)
    for index, curve in enumerate(curves):
        axis.plot(curve["recall"], curve["precision"], linewidth=1.4, color=PALETTE[index % len(PALETTE)],
                  label=f"{curve['class_name']} (AP {curve['ap']:.3f})")
        axis.axhline(curve["baseline"], color=PALETTE[index % len(PALETTE)], linestyle=":", linewidth=0.8, alpha=0.6)
    axis.set_xlabel("Recall (sensibilidad)")
    axis.set_ylabel("Precisión")
    axis.set_title("Curvas Precision-Recall")
    axis.legend(loc="lower left", fontsize=6.5)
    axis.set_xlim(0, 1)
    axis.set_ylim(0, 1.02)
    saved = _save(figure, directory, "F10", formats, dpi)
    return {
        "code": "F10",
        **_meta(
            "F10", "Curvas Precision-Recall del modelo recomendado",
            "Curvas PR por clase; las líneas punteadas marcan la prevalencia de cada clase.",
            "Cada color representa una clase; la línea punteada es su prevalencia (azar).",
            {"x": "Recall", "y": "Precisión"}, {"x": "proporción (0–1)", "y": "proporción (0–1)"},
            "Paleta cualitativa por clase", "Fase 3 · eval_pr_curves (ámbito pooled)",
            "Curva precisión-recall y Average Precision por clase.",
            "Con clases muy desbalanceadas la línea base es baja y el AP debe compararse con ella.",
            {"curves": [{"class": curve["class_name"], "ap": curve["ap"], "baseline": curve["baseline"]} for curve in curves]},
        ),
        **saved,
    }


def figure_intervals(context: dict, directory: Path, formats: list[str], dpi: int) -> dict | None:
    rows = []
    for run in context["evaluation"]["items"]:
        labels = {model["experiment_id"]: model["label"] for model in run["models"]}
        for interval in run["intervals"]:
            if interval["scope"] == "pooled" and interval["metric"] == "f1_macro":
                rows.append((labels.get(interval["experiment_id"], ""), interval["mean"], interval["lower"], interval["upper"]))
    if not rows:
        return None
    figure, axis = _figure(6.4, 3.6)
    positions = np.arange(len(rows))
    means = [row[1] for row in rows]
    lower = [row[1] - row[2] for row in rows]
    upper = [row[3] - row[1] for row in rows]
    axis.errorbar(positions, means, yerr=[lower, upper], fmt="o", color=GREEN_MID,
                  ecolor="#c97b4a", elinewidth=1.4, capsize=5, markersize=5)
    axis.set_xticks(positions, [row[0][:24] for row in rows], rotation=18, ha="right")
    axis.set_ylabel("F1 macro (0–1)")
    axis.set_title("Intervalos de confianza al 95 % del F1 macro")
    axis.set_ylim(0, 1.05)
    saved = _save(figure, directory, "F11", formats, dpi)
    return {
        "code": "F11",
        **_meta(
            "F11", "Intervalos de confianza del F1 macro",
            "Estimación puntual e intervalo al 95 % por modelo, obtenido por bootstrap.",
            "Punto: media. Bigotes: límites inferior y superior del intervalo.",
            {"x": "Modelo", "y": "F1 macro"}, {"x": "nominal", "y": "proporción (0–1)"},
            "No aplica", "Fase 3 · eval_confidence_intervals",
            "Bootstrap percentil con 1000 réplicas sobre las predicciones externas.",
            "El intervalo no incorpora la dependencia entre folds.",
            {"intervals": [{"label": row[0], "mean": row[1], "lower": row[2], "upper": row[3]} for row in rows]},
        ),
        **saved,
    }


def figure_pvalues(context: dict, directory: Path, formats: list[str], dpi: int) -> dict | None:
    rows = []
    for run in context["evaluation"]["items"]:
        for test in run["statistics"]:
            if test["kind"] in {"pairwise", "mcnemar", "global"} and test["p_value"] is not None:
                rows.append((test["test"], test["kind"], float(test["p_value"])))
    if not rows:
        return None
    figure, axis = _figure(6.6, 3.4)
    labels = [f"{test}\n{kind}" for test, kind, _ in rows]
    values = [-np.log10(max(p, 1e-12)) for _, _, p in rows]
    colors = [GREEN_MID if p < 0.05 else "#c97b4a" for _, _, p in rows]
    bars = axis.bar(range(len(rows)), values, color=colors, width=0.6)
    axis.axhline(-np.log10(0.05), color="#6b7280", linestyle="--", linewidth=1.0, label="α = 0,05")
    axis.bar_label(bars, fmt="%.2f", fontsize=6.5, padding=2)
    axis.set_xticks(range(len(rows)), labels, fontsize=6, rotation=30, ha="right")
    axis.set_ylabel("−log₁₀(p)")
    axis.set_title("Resultados de las pruebas estadísticas")
    axis.legend(fontsize=7)
    saved = _save(figure, directory, "F12", formats, dpi)
    return {
        "code": "F12",
        **_meta(
            "F12", "Resultados de las pruebas estadísticas",
            "Valor p de cada contraste transformado a −log₁₀(p) para facilitar la comparación.",
            "Barra verde: p < 0,05. Barra naranja: p ≥ 0,05. Línea discontinua: α = 0,05.",
            {"x": "Prueba", "y": "−log₁₀(p)"}, {"x": "nominal", "y": "adimensional"},
            "Dos colores según el umbral de significancia", "Fase 3 · eval_stat_tests",
            "Transformación −log₁₀(p); valores menores que 10⁻¹² se tratan como 10⁻¹².",
            "La altura no mide la importancia práctica de la diferencia.",
            {"tests": [{"test": test, "kind": kind, "p": p} for test, kind, p in rows]},
        ),
        **saved,
    }


def figure_inference_time(context: dict, directory: Path, formats: list[str], dpi: int) -> dict | None:
    rows = []
    for run in context["evaluation"]["items"]:
        for model in run["models"]:
            if model["inference_ms"]:
                rows.append((model["label"][:24], model["inference_ms"]))
    if not rows:
        return None
    figure, axis = _figure(6.4, 3.4)
    labels = [row[0] for row in rows]
    values = [row[1] for row in rows]
    bars = axis.bar(labels, values, color=GREEN_MID, width=0.55)
    axis.bar_label(bars, fmt="%.1f ms", fontsize=7, padding=2)
    axis.set_ylabel("Latencia por imagen (ms)")
    axis.set_title("Tiempo de inferencia por modelo")
    axis.tick_params(axis="x", rotation=18)
    saved = _save(figure, directory, "F13", formats, dpi)
    return {
        "code": "F13",
        **_meta(
            "F13", "Tiempo de inferencia por modelo",
            "Latencia media por imagen medida con el checkpoint real (lote de 1).",
            "Barras verticales con la latencia media en milisegundos.",
            {"x": "Modelo", "y": "Latencia"}, {"x": "nominal", "y": "milisegundos (ms)"},
            "No aplica", "Fase 3 · eval_models.inference_ms",
            "Promedio de ocho inferencias por imagen tras un paso de calentamiento.",
            "La latencia depende del hardware y de la carga del equipo en el momento de la medición.",
            {"models": [{"label": label, "ms": value} for label, value in rows]},
        ),
        **saved,
    }


# ---------------------------------------------------------------------------
# Fase 4 · Explicabilidad
# ---------------------------------------------------------------------------
def figure_deletion_insertion(context: dict, directory: Path, formats: list[str], dpi: int) -> dict | None:
    item = next(
        (row for row in context["xai"]["items"] if row["deletion_curve"] and row["insertion_curve"]),
        None,
    )
    if item is None:
        return None
    figure, axis = _figure(6.0, 3.6)
    fractions = [point["fraction"] for point in item["deletion_curve"]]
    axis.plot(fractions, [point["probability"] for point in item["deletion_curve"]],
              color="#c97b4a", linewidth=1.5, marker="o", markersize=3, label="Borrado")
    axis.plot(fractions, [point["probability"] for point in item["insertion_curve"]],
              color=GREEN_MID, linewidth=1.5, marker="s", markersize=3, label="Inserción")
    axis.set_xlabel("Fracción de píxeles modificada")
    axis.set_ylabel("Probabilidad de la clase objetivo (0–1)")
    axis.set_title(f"Fidelidad de la explicación · {item['image_uid']}")
    axis.legend()
    axis.set_ylim(0, 1.02)
    saved = _save(figure, directory, "F14", formats, dpi)
    return {
        "code": "F14",
        **_meta(
            "F14", "Curvas de borrado e inserción de una explicación",
            "Evolución de la probabilidad de la clase objetivo al eliminar o insertar las regiones más atribuidas.",
            "Naranja: borrado de las regiones más relevantes. Verde: inserción de esas mismas regiones.",
            {"x": "Fracción de píxeles", "y": "Probabilidad de la clase"},
            {"x": "proporción (0–1)", "y": "probabilidad (0–1)"},
            "Dos colores por técnica", "Fase 4 · xai_quality_metrics",
            "Doce pasos de borrado e inserción con línea base desenfocada.",
            "Una curva de borrado que apenas cae indica que las regiones señaladas no son decisivas.",
            {"faithfulness": item["faithfulness"], "image": item["image_uid"]},
        ),
        **saved,
    }


def figure_faithfulness_by_category(context: dict, directory: Path, formats: list[str], dpi: int) -> dict | None:
    grouped: dict[str, list[float]] = {}
    for item in context["xai"]["items"]:
        if item["faithfulness"] is not None:
            grouped.setdefault(item["real_class"], []).append(float(item["faithfulness"]))
    if not grouped:
        return None
    labels = list(grouped)
    means = [float(np.mean(values)) for values in grouped.values()]
    figure, axis = _figure(6.4, 3.4)
    colors = [GREEN_MID if mean >= 0 else "#c97b4a" for mean in means]
    bars = axis.bar(labels, means, color=colors, width=0.55)
    axis.bar_label(bars, fmt="%+.3f", fontsize=7, padding=2)
    axis.axhline(0, color="#374151", linewidth=0.9)
    axis.set_ylabel("Fidelidad media (inserción − borrado)")
    axis.set_title("Fidelidad de las explicaciones por categoría")
    axis.tick_params(axis="x", rotation=18)
    saved = _save(figure, directory, "F15", formats, dpi)
    return {
        "code": "F15",
        **_meta(
            "F15", "Fidelidad de las explicaciones por categoría",
            "Diferencia entre el AUC de inserción y el de borrado, promediada por clase real.",
            "Verde: fidelidad positiva. Naranja: fidelidad negativa.",
            {"x": "Categoría", "y": "Fidelidad"}, {"x": "nominal", "y": "adimensional (−1 a 1)"},
            "Dos colores según el signo", "Fase 4 · xai_quality_metrics",
            "Media de la fidelidad por categoría; requiere al menos una explicación por clase.",
            "Un valor negativo no invalida el modelo, pero cuestiona la utilidad de la explicación.",
            {"categories": {label: float(np.mean(values)) for label, values in grouped.items()}},
        ),
        **saved,
    }


def figure_xai_panel(context: dict, directory: Path, formats: list[str], dpi: int) -> dict | None:
    items = [row for row in context["xai"]["items"] if row.get("overlay_path")]
    if not items:
        return None
    from app.core.config import settings

    static_root = Path(settings.static_dir)
    selected = items[:3]
    images = []
    for item in selected:
        path = static_root / item["overlay_path"].removeprefix("/static/")
        if path.is_file():
            images.append((item["image_uid"], Image.open(path).convert("RGB")))
    if not images:
        return None
    # Composición a resolución nativa: no se reescala ninguna imagen para simular calidad.
    width = sum(image.width for _, image in images) + 12 * (len(images) + 1)
    height = max(image.height for _, image in images) + 34
    canvas = Image.new("RGB", (width, height), "white")
    x = 12
    for title, image in images:
        canvas.paste(image, (x, 24))
        x += image.width + 12
    paths: dict[str, str] = {}
    directory.mkdir(parents=True, exist_ok=True)
    from PIL import ImageDraw

    draw = ImageDraw.Draw(canvas)
    for index, (title, _image) in enumerate(images):
        draw.text((12 + index * 180, 6), f"{title}", fill=(26, 61, 43))
    target = directory / "F16.png"
    canvas.save(target, dpi=(dpi, dpi))
    paths["png"] = str(target)
    with Image.open(target) as saved_image:
        info = saved_image.info.get("dpi")
        real_dpi = round(float(info[0]), 1) if info else dpi
        width_px, height_px = saved_image.size
    return {
        "code": "F16",
        **_meta(
            "F16", "Paneles de explicabilidad de las imágenes analizadas",
            "Superposiciones de Grad-CAM++ sobre las imágenes originales de las explicaciones registradas.",
            "Cada panel muestra una imagen con su mapa de activación superpuesto.",
            {"x": "—", "y": "—"}, {"x": "—", "y": "píxeles de la imagen original"},
            "Escala secuencial verde-amarillo-rojo", "Fase 4 · archivos de superposición",
            "Composición de las imágenes ya generadas, sin reescalado ni interpolación.",
            "La resolución de exportación (600 DPI) no equivale a la resolución espacial de la imagen original.",
            {"panels": [title for title, _ in images]},
        ),
        "paths": paths,
        "formats": ["png"],
        "dpi": real_dpi,
        "width_px": width_px,
        "height_px": height_px,
    }


BUILDERS = [
    figure_categories,
    figure_groups,
    figure_size_histogram,
    figure_f1_by_model,
    figure_fold_boxplot,
    figure_optuna,
    figure_training_time,
    figure_confusion,
    figure_roc,
    figure_pr,
    figure_intervals,
    figure_pvalues,
    figure_inference_time,
    figure_deletion_insertion,
    figure_faithfulness_by_category,
    figure_xai_panel,
]

PHASE_BY_FIGURE = {
    "F01": 1, "F02": 1, "F03": 1,
    "F04": 2, "F05": 2, "F06": 2, "F07": 2,
    "F08": 3, "F09": 3, "F10": 3, "F11": 3, "F12": 3, "F13": 3,
    "F14": 4, "F15": 4, "F16": 4,
}


def build(context: dict, phases: list[int], directory: Path, formats: list[str],
          include: list[str] | None = None, dpi: int = DPI) -> list[dict]:
    figures = []
    for builder in BUILDERS:
        try:
            payload = builder(context, directory, formats, dpi)
        except Exception as exc:  # noqa: BLE001 - una figura defectuosa no debe tumbar el informe
            payload = {
                "code": getattr(builder, "__name__", "F??"),
                "error": str(exc),
            }
        if not payload or "paths" not in payload:
            continue
        phase = PHASE_BY_FIGURE.get(payload["code"])
        if phase and phase not in phases:
            continue
        if include and payload["code"] not in include:
            continue
        figures.append(payload)
    for position, figure in enumerate(figures, start=1):
        figure["position"] = position
        figure["number"] = position
    return figures
