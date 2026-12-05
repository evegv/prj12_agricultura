"""Generador de tablas científicas de la Fase 5.

Cada tabla se construye **solo** con datos del contexto integrado y devuelve la estructura
completa que exige el enunciado: número y título, descripción, variables, unidad, tamaño de
muestra, fuente, procedimiento de cálculo, notas metodológicas e interpretación.

La interpretación no se redacta aquí: se deja el campo vacío y la rellena el motor de
interpretaciones, que recibe la evidencia de cada tabla.
"""
from __future__ import annotations

from typing import Callable

import numpy as np

Number = int | float | str | None


def _f(value, digits: int = 4) -> str:
    if value is None:
        return "—"
    if isinstance(value, (int, np.integer)):
        return f"{int(value):,}".replace(",", " ")
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if np.isnan(number) or np.isinf(number):
        return "—"
    return f"{number:,.{digits}f}".replace(",", " ").replace(".", ",")


def _table(code, title, description, variables, units, sample, source, procedure, notes, headers, rows,
           evidence=None, style="academico") -> dict:
    return {
        "code": code,
        "title": title,
        "description": description,
        "variables": variables,
        "units": units,
        "sample_size": int(sample),
        "source": source,
        "procedure": procedure,
        "notes": notes,
        "interpretation": "",
        "headers": headers,
        "rows": rows,
        "evidence": evidence or {},
        "style": style,
    }


# ---------------------------------------------------------------------------
# Fase 1 · Datos
# ---------------------------------------------------------------------------
def table_dataset_summary(context: dict) -> dict:
    items = context["dataset"]["items"]
    rows = [
        [
            item["code"], item["name"], item["version"], item["source_type"], item["license"] or "—",
            _f(item["images"], 0), _f(item["readable"], 0), _f(item["groups"], 0),
            _f(item["completeness"], 4), _f(item["declared_resolution"] or "—"),
        ]
        for item in items
    ]
    return _table(
        "T01", "Resumen de los conjuntos de datos",
        "Características generales de cada dataset utilizado en el proyecto.",
        ["Código", "Nombre", "Versión", "Tipo de fuente", "Licencia", "Imágenes", "Legibles",
         "Grupos", "Completitud de metadatos", "Resolución declarada"],
        "Imágenes (u); completitud en proporción 0–1",
        sum(item["images"] for item in items),
        "Fase 1 · tablas image_datasets, images e image_metadata",
        "Conteo directo por dataset; la completitud es la media del campo completeness de los metadatos.",
        "La resolución declarada corresponde a la fuente original y no a la resolución de exportación "
        "de las figuras de este informe.",
        ["Código", "Dataset", "Versión", "Tipo", "Licencia", "Imágenes", "Legibles", "Grupos", "Completitud", "Resolución"],
        rows,
        {"datasets": [{"code": item["code"], "images": item["images"], "completeness": item["completeness"]} for item in items]},
    )


def table_images_by_category(context: dict) -> dict:
    rows = []
    totals: dict[str, int] = {}
    for item in context["dataset"]["items"]:
        for category in item["categories"]:
            totals[category["name"]] = totals.get(category["name"], 0) + category["images"]
    total = sum(totals.values()) or 1
    for name, count in sorted(totals.items(), key=lambda pair: pair[1], reverse=True):
        rows.append([name, _f(count, 0), _f(count / total * 100, 2)])
    return _table(
        "T02", "Distribución de imágenes por categoría",
        "Frecuencia y porcentaje de imágenes por categoría temática.",
        ["Categoría", "Imágenes", "Porcentaje"],
        "Imágenes (u); porcentaje (%)",
        sum(totals.values()),
        "Fase 1 · image_metadata.category_id unido a image_categories",
        "Conteo de metadatos por categoría; el porcentaje se calcula sobre el total de imágenes categorizadas.",
        "Un desbalance superior a 3:1 entre la clase mayoritaria y la minoritaria afecta al F1 macro.",
        ["Categoría", "Imágenes", "% del total"], rows,
        {"counts": totals, "total": sum(totals.values()), "imbalance": (max(totals.values()) / min(totals.values())) if totals and min(totals.values()) else None},
    )


def table_images_by_group(context: dict) -> dict:
    rows = []
    for item in context["dataset"]["items"]:
        for group in item["per_group"]:
            rows.append([item["code"], group["code"], group["name"], _f(group["images"], 0)])
    return _table(
        "T03", "Distribución de imágenes por grupo",
        "Imágenes asignadas a cada grupo definido en el dataset.",
        ["Dataset", "Código de grupo", "Nombre", "Imágenes"],
        "Imágenes (u)", sum(int(row[3].replace(" ", "")) for row in rows) if rows else 0,
        "Fase 1 · image_groups unido a image_metadata",
        "Conteo de metadatos por grupo; los grupos sin imágenes aparecen con cero.",
        "Los grupos permiten una validación cruzada agrupada; su tamaño condiciona la estabilidad de los folds.",
        ["Dataset", "Grupo", "Nombre", "Imágenes"], rows,
        {"groups": len(rows)},
    )


def table_metadata_completeness(context: dict) -> dict:
    rows = []
    for item in context["dataset"]["items"]:
        missing = round((1 - item["completeness"]) * 100, 2)
        rows.append([item["code"], _f(item["images"], 0), _f(item["completeness"], 4), f"{_f(missing, 2)} %"])
    return _table(
        "T04", "Completitud de metadatos y valores faltantes",
        "Proporción de campos de metadatos completos y porcentaje estimado de valores faltantes.",
        ["Dataset", "Imágenes", "Completitud", "Valores faltantes"],
        "Proporción (0–1); porcentaje (%)", sum(item["images"] for item in context["dataset"]["items"]),
        "Fase 1 · campo completeness de image_metadata",
        "Media aritmética del indicador por imagen; el faltante es su complemento.",
        "La completitud no evalúa la veracidad del dato, solo su presencia.",
        ["Dataset", "Imágenes", "Completitud", "Faltantes"], rows,
        {"mean": float(np.mean([item["completeness"] for item in context["dataset"]["items"]])) if context["dataset"]["items"] else 0.0},
    )


def table_validation_results(context: dict) -> dict:
    rows = []
    for item in context["dataset"]["items"]:
        validation = item["validation"]
        rows.append([
            item["code"], validation.get("scope") or "—", validation.get("status") or "—",
            _f(validation.get("findings") or 0, 0), _f((validation.get("duration_ms") or 0) / 1000, 2),
            validation.get("finished_at", "")[:19].replace("T", " ") if validation.get("finished_at") else "—",
        ])
    return _table(
        "T05", "Resultados de la validación de datos",
        "Última ejecución de validación por dataset y número de hallazgos.",
        ["Dataset", "Alcance", "Estado", "Hallazgos", "Duración", "Fecha"],
        "Hallazgos (u); duración (s)", sum(int(row[3].replace(" ", "")) for row in rows) if rows else 0,
        "Fase 1 · image_validation_runs",
        "Se toma la ejecución más reciente por dataset.",
        "Un hallazgo no implica un error definitivo: puede ser una advertencia de calidad.",
        ["Dataset", "Alcance", "Estado", "Hallazgos", "Duración (s)", "Fecha"], rows,
        {"findings": [row[3] for row in rows]},
    )


def table_descriptive_statistics(context: dict) -> dict:
    items = context["dataset"]["items"]
    rows = [
        [
            item["code"], _f(item["avg_width"], 2), _f(item["avg_height"], 2),
            _f(item["avg_size_kb"], 2), _f(item["images"], 0), _f(item["duplicates"], 0),
        ]
        for item in items
    ]
    return _table(
        "T06", "Estadística descriptiva de las imágenes",
        "Valores medios de dimensiones y tamaño de archivo por dataset.",
        ["Dataset", "Ancho medio", "Alto medio", "Tamaño medio", "Imágenes", "Duplicadas"],
        "Píxeles (px); kilobytes (KB); imágenes (u)", sum(item["images"] for item in items),
        "Fase 1 · columnas width, height y size_bytes de la tabla images",
        "Media aritmética de los valores por imagen, sin excluir duplicados.",
        "La resolución de las imágenes originales es independiente de los 600 DPI de las figuras exportadas.",
        ["Dataset", "Ancho (px)", "Alto (px)", "Tamaño (KB)", "Imágenes", "Duplicadas"], rows,
        {"avg_width": float(np.mean([item["avg_width"] for item in items])) if items else 0.0},
    )


# ---------------------------------------------------------------------------
# Fase 2 · Entrenamiento
# ---------------------------------------------------------------------------
def table_trained_models(context: dict) -> dict:
    items = context["training"]["items"]
    rows = [
        [
            item["code"], item["model_name"], item["strategy"] or "—", _f(item["seed"], 0),
            _f(item["duration_s"], 1), _f(item["checkpoints"], 0), _f(item["predictions"], 0),
        ]
        for item in items
    ]
    return _table(
        "T07", "Modelos entrenados",
        "Experimentos completados con su arquitectura, estrategia y coste de entrenamiento.",
        ["Experimento", "Arquitectura", "Estrategia", "Semilla", "Duración", "Checkpoints", "Predicciones"],
        "Segundos (s); unidades (u)", len(items),
        "Fase 2 · ml_experiments, ml_models y ml_checkpoints",
        "Consulta directa de los experimentos con estado completado.",
        "La duración corresponde al proceso completo de validación anidada en CPU.",
        ["Experimento", "Modelo", "Estrategia", "Semilla", "Duración (s)", "Checkpoints", "Predicciones"], rows,
        {"durations": [item["duration_s"] for item in items]},
    )


def table_hyperparameters(context: dict) -> dict:
    rows = []
    for item in context["training"]["items"]:
        params = {}
        for fold in item["folds"]:
            params.update(fold.get("best_params") or {})
        params.update((item.get("metrics_agg") or {}).get("best_params") or {})
        rows.append([
            item["code"],
            _f(params.get("image_size", (item["config"] or {}).get("image_size")) or "—", 0),
            _f(params.get("batch_size", (item["config"] or {}).get("batch_size")) or "—", 0),
            _f(params.get("learning_rate", (item["config"] or {}).get("learning_rate")) or "—", 5),
            _f(params.get("epochs", (item["config"] or {}).get("epochs")) or "—", 0),
            _f(params.get("weight_decay") or "—", 5),
            _f(params.get("optimizer") or (item["config"] or {}).get("optimizer") or "—"),
        ])
    return _table(
        "T08", "Hiperparámetros seleccionados",
        "Configuración final empleada por cada experimento tras la optimización interna.",
        ["Experimento", "Tamaño de imagen", "Lote", "Tasa de aprendizaje", "Épocas", "Weight decay", "Optimizador"],
        "Píxeles (px); unidades (u)", len(rows),
        "Fase 2 · ml_outer_folds.best_params y ml_experiments.config",
        "Se toma el mejor conjunto de hiperparámetros del último fold externo y se completa con la configuración del experimento.",
        "Los valores ausentes se muestran como «—» y no se imputan.",
        ["Experimento", "Imagen (px)", "Lote", "LR", "Épocas", "Weight decay", "Optimizador"], rows,
        {"experiments": len(rows)},
    )


def table_optuna_trials(context: dict) -> dict:
    rows = []
    values = []
    for item in context["training"]["items"]:
        for trial in item["trials"]:
            rows.append([
                item["code"], _f(trial["number"], 0), _f(trial["fold"], 0), trial["state"],
                _f(trial["value"], 4), _f(trial["duration_s"], 1),
            ])
            if trial["value"] is not None:
                values.append(float(trial["value"]))
    return _table(
        "T09", "Resultados de la optimización con Optuna",
        "Ensayos realizados por experimento con su valor objetivo.",
        ["Experimento", "Ensayo", "Fold", "Estado", "Valor objetivo (F1 macro interno)", "Duración"],
        "F1 macro (0–1); segundos (s)", len(rows),
        "Fase 2 · tabla ml_trials",
        "Se listan todos los ensayos registrados; el valor es el F1 macro de validación interna.",
        "El valor objetivo es interno y no debe interpretarse como rendimiento externo del modelo.",
        ["Experimento", "Ensayo", "Fold", "Estado", "Valor (F1 interno)", "Duración (s)"], rows,
        {"trials": len(rows), "best": max(values) if values else None, "mean": float(np.mean(values)) if values else None},
    )


def table_folds(context: dict) -> dict:
    rows = []
    values = []
    for item in context["training"]["items"]:
        for fold in item["folds"]:
            metrics = fold.get("metrics") or {}
            f1 = metrics.get("f1_macro")
            rows.append([
                item["code"], _f(fold["fold"], 0), _f(fold.get("n_train"), 0), _f(fold.get("n_val"), 0),
                _f(f1, 4), _f(metrics.get("accuracy"), 4), _f(fold.get("duration_s"), 1),
            ])
            if f1 is not None:
                values.append(float(f1))
    return _table(
        "T10", "Resultados por fold externo",
        "Rendimiento de cada experimento en cada una de las cinco particiones externas.",
        ["Experimento", "Fold", "Entrenamiento", "Validación", "F1 macro", "Accuracy", "Duración"],
        "F1 macro (0–1); imágenes (u); segundos (s)", len(rows),
        "Fase 2 · ml_outer_folds",
        "Cada fold externo se evalúa una sola vez con el modelo reentrenado sobre su conjunto de entrenamiento.",
        "Los folds no son independientes: los conjuntos de entrenamiento se solapan entre particiones.",
        ["Experimento", "Fold", "n train", "n val", "F1 macro", "Accuracy", "Duración (s)"], rows,
        {"f1_values": values, "mean": float(np.mean(values)) if values else None, "std": float(np.std(values, ddof=1)) if len(values) > 1 else None},
    )


def table_training_time(context: dict) -> dict:
    rows = []
    for item in context["training"]["items"]:
        cv = item["cv"]
        rows.append([
            item["code"], _f(cv.get("outer_folds") or "—", 0), _f(cv.get("inner_folds") or "—", 0),
            cv.get("splitter") or "—", _f(cv.get("n_samples") or 0, 0), _f(cv.get("n_classes") or 0, 0),
            _f(item["duration_s"], 1),
        ])
    return _table(
        "T11", "Configuración de validación y tiempos de entrenamiento",
        "Esquema de validación cruzada anidada y coste temporal de cada experimento.",
        ["Experimento", "Folds externos", "Folds internos", "Particionador", "Muestras", "Clases", "Duración"],
        "Folds (u); muestras (u); segundos (s)", len(rows),
        "Fase 2 · ml_cv_configs y ml_experiments",
        "Se lee la configuración registrada al crear el experimento.",
        "Un particionador estratificado no agrupado puede inflar el rendimiento si hay imágenes del mismo grupo en train y validación.",
        ["Experimento", "Folds ext.", "Folds int.", "Particionador", "Muestras", "Clases", "Duración (s)"], rows,
        {"total_s": sum(item["duration_s"] or 0 for item in context["training"]["items"])},
    )


# ---------------------------------------------------------------------------
# Fase 3 · Evaluación
# ---------------------------------------------------------------------------
def table_model_metrics(context: dict) -> dict:
    rows = []
    evidence = []
    for run in context["evaluation"]["items"]:
        for model in run["models"]:
            metrics = model["metrics"] or {}
            rows.append([
                model["label"], model["model_code"], _f(metrics.get("accuracy"), 4),
                _f(metrics.get("precision_macro"), 4), _f(metrics.get("recall_macro"), 4),
                _f(metrics.get("f1_macro"), 4), _f(metrics.get("balanced_accuracy"), 4),
                _f(metrics.get("roc_auc_ovr"), 4), _f(metrics.get("pr_auc_macro"), 4),
                _f(model["inference_ms"], 2),
            ])
            evidence.append(
                {
                    "label": model["label"],
                    "f1_macro": metrics.get("f1_macro"),
                    "balanced_accuracy": metrics.get("balanced_accuracy"),
                    "roc_auc_ovr": metrics.get("roc_auc_ovr"),
                    "accuracy": metrics.get("accuracy"),
                    "inference_ms": model["inference_ms"],
                }
            )
    return _table(
        "T12", "Métricas de rendimiento por modelo",
        "Métricas calculadas sobre las predicciones externas concatenadas de la evaluación.",
        ["Modelo", "Arquitectura", "Accuracy", "Precisión macro", "Recall macro", "F1 macro",
         "Balanced accuracy", "ROC-AUC", "PR-AUC", "Inferencia"],
        "Proporción (0–1); milisegundos (ms)", len(rows),
        "Fase 3 · eval_metrics (ámbito pooled)",
        "Cada métrica se calcula con scikit-learn sobre las predicciones externas congeladas.",
        "La media por fold se informa por separado en la tabla de variabilidad; no son intercambiables.",
        ["Modelo", "Arquitectura", "Accuracy", "Precisión", "Recall", "F1 macro", "Balanced", "ROC-AUC", "PR-AUC", "ms/img"],
        rows, {"models": evidence},
    )


def table_class_metrics(context: dict) -> dict:
    rows = []
    for run in context["evaluation"]["items"]:
        labels = {model["experiment_id"]: model["label"] for model in run["models"]}
        for row in run["classes_table"]:
            rows.append([
                labels.get(row["experiment_id"], str(row["experiment_id"])), row["class_name"],
                _f(row["precision"], 4), _f(row["recall"], 4), _f(row["f1"], 4),
                _f(row["support"], 0), _f(row["specificity"], 4),
            ])
    return _table(
        "T13", "Métricas por clase",
        "Precisión, recall, F1 y soporte de cada clase para cada modelo evaluado.",
        ["Modelo", "Clase", "Precisión", "Recall", "F1", "Soporte", "Especificidad"],
        "Proporción (0–1); imágenes (u)", len(rows),
        "Fase 3 · eval_class_metrics (ámbito pooled)",
        "Cálculo one-vs-rest por clase a partir de la matriz de confusión.",
        "Una clase con pocas imágenes produce métricas inestables: revise el soporte antes de interpretar.",
        ["Modelo", "Clase", "Precisión", "Recall", "F1", "Soporte", "Especificidad"], rows,
        {"classes": sorted({row["class_name"] for run in context["evaluation"]["items"] for row in run["classes_table"]})},
    )


def table_architecture_comparison(context: dict) -> dict:
    rows = []
    evidence = []
    for run in context["evaluation"]["items"]:
        for item in run["selected"]:
            label = next((model["label"] for model in run["models"] if model["experiment_id"] == item["experiment_id"]), "")
            rows.append([
                _f(item["rank"], 0), label, _f(item["score"], 4),
                "sí" if item["recommended"] else "no", (item["justification"] or "")[:120] or "—",
            ])
            evidence.append({"rank": item["rank"], "label": label, "score": item["score"], "recommended": item["recommended"]})
    return _table(
        "T14", "Comparación de arquitecturas y selección del modelo",
        "Ranking multicriterio con la puntuación normalizada y el modelo recomendado.",
        ["Rango", "Modelo", "Puntuación", "Recomendado", "Justificación"],
        "Puntuación normalizada (0–1)", len(rows),
        "Fase 3 · eval_selected_models",
        "Suma ponderada de criterios normalizados entre modelos (F1 macro, balanced accuracy, ROC-AUC, PR-AUC, estabilidad, velocidad, tamaño e interpretabilidad).",
        "El ranking depende de las ponderaciones configuradas y no demuestra superioridad estadística.",
        ["Rango", "Modelo", "Puntuación", "Recomendado", "Justificación"], rows,
        {"ranking": evidence},
    )


def table_statistical_tests(context: dict) -> dict:
    rows = []
    evidence = []
    for run in context["evaluation"]["items"]:
        labels = {model["experiment_id"]: model["label"] for model in run["models"]}
        for test in run["statistics"]:
            pair = ""
            if test["model_a"] and test["model_b"]:
                pair = f"{labels.get(test['model_a'], test['model_a'])} vs {labels.get(test['model_b'], test['model_b'])}"
            rows.append([
                test["test"], test["kind"], test["metric"] or "—", pair or "—",
                _f(test["statistic"], 4), _f(test["p_value"], 4), _f(test["p_adjusted"], 4),
                test["decision"] or "—", _f(test["effect_size"], 4),
            ])
            evidence.append(
                {
                    "test": test["test"], "kind": test["kind"], "p": test["p_value"],
                    "p_adjusted": test["p_adjusted"], "decision": test["decision"], "pair": pair,
                    "effect": test["effect_size"], "effect_name": test["effect_name"],
                }
            )
    return _table(
        "T15", "Pruebas estadísticas",
        "Contrastes aplicados, valores p originales y ajustados, decisión y tamaño del efecto.",
        ["Prueba", "Tipo", "Métrica", "Par de modelos", "Estadístico", "p", "p ajustado", "Decisión", "Efecto"],
        "Estadístico adimensional; p en probabilidad (0–1)", len(rows),
        "Fase 3 · eval_stat_tests",
        "Shapiro-Wilk para normalidad, Friedman global, Wilcoxon pareado con corrección de Holm y McNemar sobre imágenes emparejadas.",
        "Un valor p no es la probabilidad de que la hipótesis nula sea cierta; con cinco folds, Wilcoxon no alcanza p < 0,05.",
        ["Prueba", "Tipo", "Métrica", "Par", "Estadístico", "p", "p ajustado", "Decisión", "Efecto"], rows,
        {"tests": evidence},
    )


def table_confidence_intervals(context: dict) -> dict:
    rows = []
    for run in context["evaluation"]["items"]:
        labels = {model["experiment_id"]: model["label"] for model in run["models"]}
        for interval in run["intervals"]:
            rows.append([
                labels.get(interval["experiment_id"], str(interval["experiment_id"])), interval["metric"],
                interval["scope"], _f(interval["mean"], 4), _f(interval["lower"], 4), _f(interval["upper"], 4),
            ])
    return _table(
        "T16", "Intervalos de confianza",
        "Intervalos al 95 % para las métricas principales de cada modelo.",
        ["Modelo", "Métrica", "Ámbito", "Media", "Límite inferior", "Límite superior"],
        "Proporción (0–1)", len(rows),
        "Fase 3 · eval_confidence_intervals",
        "Bootstrap percentil sobre las predicciones externas (1000 réplicas) y bootstrap separado sobre los folds.",
        "Los intervalos sobre cinco folds son orientativos por el tamaño muestral.",
        ["Modelo", "Métrica", "Ámbito", "Media", "Inferior", "Superior"], rows,
        {"intervals": len(rows)},
    )


def table_confusion_summary(context: dict) -> dict:
    rows = []
    for run in context["evaluation"]["items"]:
        labels = {model["experiment_id"]: model["label"] for model in run["models"]}
        for confusion in run["confusions"]:
            matrix = np.asarray(confusion["matrix"])
            if matrix.size == 0:
                continue
            correct = int(np.trace(matrix))
            total = int(matrix.sum())
            off = matrix.copy()
            np.fill_diagonal(off, 0)
            if off.sum() > 0:
                position = np.unravel_index(int(np.argmax(off)), off.shape)
                main_confusion = f"{confusion['labels'][position[0]]} → {confusion['labels'][position[1]]} ({int(off[position])})"
            else:
                main_confusion = "sin errores"
            rows.append([
                labels.get(confusion["experiment_id"], str(confusion["experiment_id"])),
                _f(total, 0), _f(correct, 0), _f(total - correct, 0),
                _f(correct / total * 100 if total else 0, 2), main_confusion,
            ])
    return _table(
        "T17", "Resumen de matrices de confusión",
        "Aciertos, errores y confusión más frecuente por modelo.",
        ["Modelo", "Predicciones", "Aciertos", "Errores", "Exactitud", "Confusión más frecuente"],
        "Predicciones (u); porcentaje (%)", len(rows),
        "Fase 3 · eval_confusion_matrices (ámbito pooled)",
        "Diagonal de la matriz como aciertos; la celda fuera de la diagonal con mayor recuento como confusión principal.",
        "La matriz completa se presenta como figura; esta tabla resume sus totales.",
        ["Modelo", "Predicciones", "Aciertos", "Errores", "Exactitud", "Confusión principal"], rows,
        {"models": len(rows)},
    )


# ---------------------------------------------------------------------------
# Fase 4 · Explicabilidad
# ---------------------------------------------------------------------------
def table_gradcam_results(context: dict) -> dict:
    rows = []
    for item in context["xai"]["items"]:
        rows.append([
            item["code"], item["model_code"], item["image_uid"], item["method"], item["layer"],
            item["real_class"], item["predicted_class"], _f(item["confidence"], 4),
            _f(item["faithfulness"], 4), _f(item["stability"], 4),
        ])
    return _table(
        "T18", "Resultados de Grad-CAM++ por imagen",
        "Explicaciones generadas con su capa, predicción y métricas de calidad.",
        ["Código", "Modelo", "Imagen", "Método", "Capa", "Clase real", "Predicción", "Confianza", "Fidelidad", "Estabilidad"],
        "Proporción (0–1)", len(rows),
        "Fase 4 · xai_explanations y xai_quality_metrics",
        "Grad-CAM++ sobre la capa automática seleccionada por resolución; fidelidad con 12 pasos de borrado e inserción.",
        "Una fidelidad negativa indica que las regiones señaladas no sostienen la predicción.",
        ["Código", "Modelo", "Imagen", "Método", "Capa", "Real", "Predicción", "Confianza", "Fidelidad", "Estabilidad"], rows,
        {"faithfulness": [item["faithfulness"] for item in context["xai"]["items"] if item["faithfulness"] is not None]},
    )


def table_xai_quality(context: dict) -> dict:
    grouped: dict[str, list[dict]] = {}
    for item in context["xai"]["items"]:
        grouped.setdefault(item["real_class"], []).append(item)
    rows = []
    for category, items in sorted(grouped.items()):
        faithfulness = [item["faithfulness"] for item in items if item["faithfulness"] is not None]
        stability = [item["stability"] for item in items if item["stability"] is not None]
        sparsity = [item["sparsity"] for item in items if item["sparsity"] is not None]
        ious = [item["iou"] for item in items if item["iou"] is not None]
        rows.append([
            category, _f(len(items), 0),
            _f(np.mean(faithfulness) if faithfulness else None, 4),
            _f(np.mean(stability) if stability else None, 4),
            _f(np.mean(sparsity) if sparsity else None, 4),
            _f(np.mean(ious) if ious else None, 4) if ious else "N/A",
        ])
    return _table(
        "T19", "Métricas de explicabilidad por categoría",
        "Promedio de fidelidad, estabilidad, dispersión y localización agrupado por clase real.",
        ["Categoría", "Explicaciones", "Fidelidad", "Estabilidad", "Dispersión (Gini)", "IoU"],
        "Proporción (0–1)", len(context["xai"]["items"]),
        "Fase 4 · xai_quality_metrics agrupado por clase real",
        "Media aritmética de las explicaciones de cada categoría.",
        "«N/A» indica que no existe máscara de referencia: no se calculan IoU ni Dice sin anotación válida.",
        ["Categoría", "n", "Fidelidad", "Estabilidad", "Gini", "IoU"], rows,
        {"categories": len(rows)},
    )


def table_xai_comparison(context: dict) -> dict:
    rows = []
    for item in context["xai"]["comparisons"]:
        rows.append([
            item["image_uid"], _f(item["experiment_a"], 0), _f(item["experiment_b"], 0),
            _f(item["pearson"], 4), _f(item["ssim"], 4), _f(item["iou"], 4), _f(item["cosine"], 4),
        ])
    return _table(
        "T20", "Comparación de explicaciones entre modelos",
        "Coincidencia entre los mapas de dos modelos sobre la misma imagen y clase.",
        ["Imagen", "Modelo A", "Modelo B", "Pearson", "SSIM", "IoU", "Coseno"],
        "Coeficiente (adimensional)", len(rows),
        "Fase 4 · xai_comparisons",
        "Correlación de Pearson, SSIM, IoU de las regiones activas y similitud del coseno entre mapas normalizados.",
        "La coincidencia describe cuánto se parecen las explicaciones, no si son correctas.",
        ["Imagen", "Modelo A", "Modelo B", "Pearson", "SSIM", "IoU", "Coseno"], rows,
        {"comparisons": len(rows)},
    )


def table_attention(context: dict) -> dict:
    rows = []
    for item in context["xai"]["items"]:
        kind = item.get("attention_kind") or "no disponible"
        rows.append([
            item["code"], item["model_code"], item["method"], kind,
            "sí" if item["overlay_path"] else "no", item["image_uid"],
        ])
    return _table(
        "T21", "Disponibilidad de mapas de atención",
        "Explicaciones que cuentan con mapa de atención y su tipo.",
        ["Código", "Modelo", "Método", "Tipo de atención", "Superposición", "Imagen"],
        "Unidades (u)", len(rows),
        "Fase 4 · xai_attention_maps",
        "Se registra el tipo: rollout de ViT (espacial) o Squeeze-and-Excitation (por canal).",
        "La atención por canal no es espacial y no se presenta como mapa de regiones.",
        ["Código", "Modelo", "Método", "Tipo", "Superposición", "Imagen"], rows,
        {"with_attention": sum(1 for item in context["xai"]["items"] if item.get("attention_kind"))},
    )


def table_error_analysis(context: dict) -> dict:
    rows = []
    for item in context["xai"]["items"]:
        if item["correct"]:
            continue
        rows.append([
            item["code"], item["image_uid"], item["real_class"], item["predicted_class"],
            _f(item["confidence"], 4), _f(item["faithfulness"], 4), "requiere inspección",
        ])
    return _table(
        "T22", "Análisis de errores",
        "Explicaciones correspondientes a predicciones incorrectas.",
        ["Código", "Imagen", "Clase real", "Predicción", "Confianza", "Fidelidad", "Recomendación"],
        "Proporción (0–1)", len(rows),
        "Fase 4 · xai_explanations con correct = false",
        "Filtro de las explicaciones cuya predicción no coincide con la etiqueta.",
        "Una confianza alta en un error sugiere un posible problema de etiquetado o un sesgo del dataset.",
        ["Código", "Imagen", "Real", "Predicción", "Confianza", "Fidelidad", "Recomendación"], rows,
        {"errors": len(rows), "total": len(context["xai"]["items"])},
    )


BUILDERS: list[Callable[[dict], dict]] = [
    table_dataset_summary,
    table_images_by_category,
    table_images_by_group,
    table_metadata_completeness,
    table_validation_results,
    table_descriptive_statistics,
    table_trained_models,
    table_hyperparameters,
    table_optuna_trials,
    table_folds,
    table_training_time,
    table_model_metrics,
    table_class_metrics,
    table_architecture_comparison,
    table_statistical_tests,
    table_confidence_intervals,
    table_confusion_summary,
    table_gradcam_results,
    table_xai_quality,
    table_xai_comparison,
    table_attention,
    table_error_analysis,
]

PHASE_BY_TABLE = {
    "T01": 1, "T02": 1, "T03": 1, "T04": 1, "T05": 1, "T06": 1,
    "T07": 2, "T08": 2, "T09": 2, "T10": 2, "T11": 2,
    "T12": 3, "T13": 3, "T14": 3, "T15": 3, "T16": 3, "T17": 3,
    "T18": 4, "T19": 4, "T20": 4, "T21": 4, "T22": 4,
}


def build(context: dict, phases: list[int], include: list[str] | None = None) -> list[dict]:
    """Construye las tablas de las fases solicitadas y descarta las vacías."""
    tables = []
    for builder in BUILDERS:
        table = builder(context)
        phase = PHASE_BY_TABLE.get(table["code"])
        if phase and phase not in phases:
            continue
        if include and table["code"] not in include:
            continue
        if not table["rows"]:
            table["notes"] = (table["notes"] + " No se generó contenido: sin datos disponibles.").strip()
            continue
        tables.append(table)
    for position, table in enumerate(tables, start=1):
        table["position"] = position
        table["number"] = position
    return tables
