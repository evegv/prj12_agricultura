"""Figuras del experimento con su ficha metodológica.

Cada figura devuelve, además de la ruta, los campos que exige el prompt: título,
descripción, variables, número de observaciones, procedimiento de cálculo,
resultado observado, interpretación y limitaciones.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib
import numpy as np
from sklearn.calibration import calibration_curve
from sklearn.metrics import roc_curve

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from app.models_ml import (  # noqa: E402
    MLEvalMetric,
    MLExperiment,
    MLPrediction,
    MLTrial,
    MLTrainMetric,
)
from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

PALETTE = ["#1a3d2b", "#2d6a4f", "#58a377", "#8bc3a0", "#c97b4a", "#d69e2e", "#2b6cb0", "#6b7280"]


def _figure(path: Path, title: str, description: str, variables: list[str], n: int,
            procedure: str, observed: str, interpretation: str, limitations: str) -> dict:
    return {
        "title": title,
        "path": f"/static/{path.as_posix().split('/static/')[-1]}",
        "file": str(path),
        "description": description,
        "variables": variables,
        "observations": n,
        "procedure": procedure,
        "observed": observed,
        "interpretation": interpretation,
        "limitations": limitations,
    }


def _style(axis, title: str, xlabel: str = "", ylabel: str = "") -> None:
    axis.set_title(title, fontsize=10, color="#1a3d2b", fontweight="bold")
    if xlabel:
        axis.set_xlabel(xlabel, fontsize=8)
    if ylabel:
        axis.set_ylabel(ylabel, fontsize=8)
    axis.grid(alpha=0.25)
    axis.tick_params(labelsize=7)


def generate(db: Session, experiment: MLExperiment, directory: Path) -> list[dict]:
    directory.mkdir(parents=True, exist_ok=True)
    figures: list[dict] = []
    folds = db.execute(
        select(MLEvalMetric).where(MLEvalMetric.experiment_id == experiment.id).order_by(MLEvalMetric.outer_fold)
    ).scalars().all()
    if not folds:
        return figures

    # --- 1. Curvas de aprendizaje ---------------------------------------
    metrics = db.execute(
        select(MLTrainMetric).where(
            MLTrainMetric.experiment_id == experiment.id,
            MLTrainMetric.phase == "retrain",
            MLTrainMetric.split == "train",
        )
    ).scalars().all()
    if metrics:
        fig, axis = plt.subplots(figsize=(6.4, 3.4), dpi=170)
        for fold in sorted({row.outer_fold for row in metrics}):
            rows = [row for row in metrics if row.outer_fold == fold]
            axis.plot([r.epoch for r in rows], [r.loss for r in rows], marker="o", ms=2.5,
                      color=PALETTE[fold % len(PALETTE)], label=f"Fold {fold}")
        _style(axis, "Curvas de aprendizaje · pérdida de entrenamiento", "Época", "Pérdida")
        axis.legend(fontsize=7)
        fig.tight_layout()
        path = directory / "curvas_aprendizaje.png"
        fig.savefig(path, facecolor="white")
        plt.close(fig)
        last = [r.loss for r in metrics if r.outer_fold == max(m.outer_fold for m in metrics)]
        figures.append(_figure(
            path, "Curvas de aprendizaje",
            "Pérdida de entrenamiento por época en el reentrenamiento de cada fold externo.",
            ["época", "pérdida de entrenamiento"],
            len(metrics),
            "Media de la entropía cruzada por lote en cada época, sobre todo outer_train.",
            f"Pérdida final del último fold: {last[-1]:.4f}" if last else "Sin datos",
            "Una pérdida decreciente indica que el modelo está ajustándose a los datos de entrenamiento; "
            "no informa por sí sola sobre la generalización, que se mide en outer_val.",
            "Con pocas épocas y datasets pequeños la curva es ruidosa; no debe interpretarse como convergencia.",
        ))

    # --- 2. F1 macro por fold -------------------------------------------
    fig, axis = plt.subplots(figsize=(6.0, 3.2), dpi=170)
    labels = [f"Fold {row.outer_fold}" for row in folds]
    values = [row.f1_macro for row in folds]
    axis.bar(labels, values, color="#2d6a4f")
    axis.set_ylim(0, 1)
    _style(axis, "F1 macro por fold externo", "Fold", "F1 macro")
    fig.tight_layout()
    path = directory / "f1_por_fold.png"
    fig.savefig(path, facecolor="white")
    plt.close(fig)
    figures.append(_figure(
        path, "F1 macro por fold externo",
        "Resultado de la evaluación externa única de cada uno de los cinco folds.",
        ["fold externo", "F1 macro"],
        len(folds),
        "F1 macro calculado sobre las predicciones de outer_val de cada fold.",
        f"Media {np.mean(values):.4f} · desviación {np.std(values, ddof=1):.4f}",
        "La altura de las barras muestra el rendimiento externo; su dispersión indica estabilidad entre particiones.",
        "Cinco folds no constituyen cinco muestras independientes: no se deben usar para pruebas de significancia.",
    ))

    # --- 3. Matriz de confusión agregada --------------------------------
    predictions = db.execute(
        select(MLPrediction).where(MLPrediction.experiment_id == experiment.id)
    ).scalars().all()
    classes = sorted({row.y_true for row in predictions}) or ["clase"]
    index = {name: position for position, name in enumerate(classes)}
    matrix = np.zeros((len(classes), len(classes)), dtype=int)
    for row in predictions:
        matrix[index[row.y_true], index[row.y_pred]] += 1
    fig, axis = plt.subplots(figsize=(4.8, 4.0), dpi=170)
    image = axis.imshow(matrix, cmap="Greens")
    axis.set_xticks(range(len(classes)), classes, rotation=30, ha="right", fontsize=7)
    axis.set_yticks(range(len(classes)), classes, fontsize=7)
    for i in range(len(classes)):
        for j in range(len(classes)):
            axis.text(j, i, str(matrix[i, j]), ha="center", va="center", fontsize=7,
                      color="white" if matrix[i, j] > matrix.max() * 0.6 else "#1a3d2b")
    fig.colorbar(image, ax=axis, shrink=0.8)
    _style(axis, "Matriz de confusión agregada (5 folds)", "Predicción", "Clase real")
    fig.tight_layout()
    path = directory / "matriz_confusion.png"
    fig.savefig(path, facecolor="white")
    plt.close(fig)
    hits = int(np.trace(matrix))
    figures.append(_figure(
        path, "Matriz de confusión agregada",
        "Suma de las matrices de confusión de los cinco folds externos.",
        ["clase real", "clase predicha"],
        int(matrix.sum()),
        "Se suman las matrices de los cinco folds; la diagonal son aciertos.",
        f"{hits} aciertos de {int(matrix.sum())} predicciones externas",
        "Las celdas fuera de la diagonal identifican las confusiones entre clases concretas.",
        "Al agregar folds de distinto tamaño, la comparación entre celdas está influida por el número de muestras.",
    ))

    # --- 4. Curvas ROC ---------------------------------------------------
    if predictions and len(classes) > 1:
        fig, axis = plt.subplots(figsize=(5.4, 4.2), dpi=170)
        for fold in sorted({row.outer_fold for row in predictions}):
            rows = [row for row in predictions if row.outer_fold == fold]
            for class_index, class_name in enumerate(classes):
                y_true = [1 if row.y_true == class_name else 0 for row in rows]
                y_score = [float((row.proba or {}).get(class_name, 0.0)) for row in rows]
                if len(set(y_true)) < 2:
                    continue
                fpr, tpr, _ = roc_curve(y_true, y_score)
                axis.plot(fpr, tpr, lw=1.1, color=PALETTE[class_index % len(PALETTE)],
                          alpha=0.8, label=f"{class_name} (fold {fold})" if fold == 1 else None)
        axis.plot([0, 1], [0, 1], "--", color="#9ca3af", lw=1)
        _style(axis, "Curvas ROC one-vs-rest por clase", "Tasa de falsos positivos", "Tasa de verdaderos positivos")
        axis.legend(fontsize=6)
        fig.tight_layout()
        path = directory / "roc.png"
        fig.savefig(path, facecolor="white")
        plt.close(fig)
        figures.append(_figure(
            path, "Curvas ROC (one-vs-rest)",
            "Curvas ROC por clase calculadas con las probabilidades de outer_val.",
            ["probabilidad predicha", "clase real"],
            len(predictions),
            "Para cada clase se enfrenta esa clase contra el resto y se calcula ROC con las probabilidades del modelo.",
            "Las curvas se dibujan por clase; el AUC macro se resume en la tabla de resultados.",
            "Una curva alta indica buena separación de esa clase; el resultado depende del desbalance de clases.",
            "El AUC de un fold sin muestras de una clase no es calculable y se omite.",
        ))

    # --- 5. Optimización de Optuna --------------------------------------
    trials = db.execute(
        select(MLTrial).where(MLTrial.experiment_id == experiment.id).order_by(MLTrial.outer_fold, MLTrial.trial_number)
    ).scalars().all()
    if trials:
        fig, axis = plt.subplots(figsize=(6.0, 3.2), dpi=170)
        for fold in sorted({row.outer_fold for row in trials}):
            rows = [row for row in trials if row.outer_fold == fold and row.value is not None]
            if not rows:
                continue
            best, values = -np.inf, []
            for row in rows:
                best = max(best, row.value)
                values.append(best)
            axis.plot([r.trial_number + 1 for r in rows], values, marker="o", ms=3,
                      color=PALETTE[fold % len(PALETTE)], label=f"Fold {fold}")
        _style(axis, "Evolución del mejor valor interno por fold", "Trial", "Métrica objetivo (media interna)")
        axis.legend(fontsize=7)
        fig.tight_layout()
        path = directory / "optuna_optimizacion.png"
        fig.savefig(path, facecolor="white")
        plt.close(fig)
        figures.append(_figure(
            path, "Optimización de Optuna",
            "Mejor métrica interna acumulada a lo largo de los trials de cada fold externo.",
            ["número de trial", "métrica objetivo"],
            len(trials),
            "Cada trial promedia la métrica de los tres folds internos; la curva muestra el mejor valor encontrado hasta ese trial.",
            f"{len(trials)} trials ejecutados en total",
            "Una curva que se aplana sugiere que el espacio de búsqueda se agotó o que hacen falta más trials.",
            "El valor interno no es el resultado del modelo: la estimación válida es la evaluación externa.",
        ))

    # --- 6. Calibración ---------------------------------------------------
    if predictions and len(classes) > 1:
        import torch

        fig, axis = plt.subplots(figsize=(4.8, 3.6), dpi=170)
        confidences = np.array([row.confidence for row in predictions if row.proba])
        correctness = np.array([
            1 if np.argmax([row.proba[key] for key in classes]) == classes.index(row.y_pred) and row.correct else 0
            for row in predictions if row.proba
        ])
        if len(confidences) > 5 and len(set(correctness)) > 1:
            observed, predicted = calibration_curve(correctness, confidences, n_bins=6, strategy="uniform")
            axis.plot(predicted, observed, marker="o", color="#2d6a4f", label="Modelo")
            axis.plot([0, 1], [0, 1], "--", color="#9ca3af", label="Calibración perfecta")
            _style(axis, "Curva de calibración de probabilidades", "Confianza media", "Frecuencia de acierto")
            axis.legend(fontsize=7)
            fig.tight_layout()
            path = directory / "calibracion.png"
            fig.savefig(path, facecolor="white")
            plt.close(fig)
            figures.append(_figure(
                path, "Calibración de probabilidades",
                "Relación entre la confianza declarada y la frecuencia real de acierto.",
                ["confianza media por intervalo", "proporción de aciertos"],
                len(confidences),
                "Se agrupan las predicciones en seis intervalos de confianza y se compara con la tasa de acierto.",
                f"Confianza media {confidences.mean():.3f} · acierto global {correctness.mean():.3f}",
                "Si la curva queda por debajo de la diagonal, el modelo es sobreconfiado.",
                "Con pocas predicciones por intervalo la curva es inestable.",
            ))
    return figures
