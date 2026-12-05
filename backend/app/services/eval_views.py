"""Vistas de la evaluación: dashboard, resultados completos e interpretaciones.

Todo se construye desde las tablas de la Fase 3 (predicciones congeladas y resultados
calculados). Las interpretaciones solo citan números que existen en la base.
"""
from __future__ import annotations

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models_eval import (
    EvalCI,
    EvalClassMetric,
    EvalComparison,
    EvalConfusion,
    EvalMetric,
    EvalModel,
    EvalPrediction,
    EvalPr,
    EvalRoc,
    EvalRun,
    EvalSelectedModel,
    EvalStat,
    EvalXai,
)
from app.models_images import Image, ImageDataset
from app.models_ml import MLExperiment
from app.services.eval_metrics import ALL_METRICS, CORE_METRICS, METRIC_LABELS
from app.services.eval_stats import minimal_wilcoxon_p

LIMITATIONS = [
    "Cinco folds externos de una validación anidada no son cinco muestras independientes: los "
    "conjuntos de entrenamiento se superponen y la inferencia convencional queda limitada.",
    "Con n = 5, la prueba de Wilcoxon no puede alcanzar p < 0,05 (mínimo 0,0625): la ausencia de "
    "significancia no demuestra equivalencia entre modelos.",
    "Los resultados provienen de un dataset sintético de demostración; no describen poblaciones reales.",
    "Grad-CAM e Integrated Gradients describen el comportamiento del modelo, no relaciones causales.",
    "El ranking multicriterio es una herramienta de apoyo: la puntuación depende de las ponderaciones "
    "elegidas y no sustituye la evidencia estadística.",
]


def _model_rows(db: Session, run: EvalRun) -> list[EvalModel]:
    return db.execute(
        select(EvalModel).where(EvalModel.eval_id == run.id).order_by(EvalModel.id)
    ).scalars().all()


def _pooled_metrics(db: Session, run: EvalRun) -> dict[int, EvalMetric]:
    rows = db.execute(
        select(EvalMetric).where(EvalMetric.eval_id == run.id, EvalMetric.scope == "pooled")
    ).scalars().all()
    return {row.experiment_id: row for row in rows}


def _fold_metrics(db: Session, run: EvalRun) -> dict[int, list[EvalMetric]]:
    rows = db.execute(
        select(EvalMetric)
        .where(EvalMetric.eval_id == run.id, EvalMetric.scope == "fold")
        .order_by(EvalMetric.fold)
    ).scalars().all()
    grouped: dict[int, list[EvalMetric]] = {}
    for row in rows:
        grouped.setdefault(row.experiment_id, []).append(row)
    for values in grouped.values():
        values.sort(key=lambda item: item.fold or 0)
    return grouped


def dashboard(db: Session, run: EvalRun) -> dict:
    dataset = db.get(ImageDataset, run.dataset_id)
    models = _model_rows(db, run)
    experiments = {
        row.id: row
        for row in db.execute(select(MLExperiment).where(MLExperiment.id.in_([m.experiment_id for m in models]))).scalars()
    }
    pooled = _pooled_metrics(db, run)
    folds = _fold_metrics(db, run)
    selected = db.execute(
        select(EvalSelectedModel).where(EvalSelectedModel.eval_id == run.id).order_by(EvalSelectedModel.rank)
    ).scalars().all()
    stats = db.execute(select(EvalStat).where(EvalStat.eval_id == run.id)).scalars().all()

    table = []
    for model in models:
        metric_row = pooled.get(model.experiment_id)
        fold_rows = folds.get(model.experiment_id, [])
        f1_values = [row.f1_macro for row in fold_rows if row.f1_macro is not None]
        table.append(
            {
                "experiment_id": model.experiment_id,
                "code": experiments[model.experiment_id].code if model.experiment_id in experiments else "",
                "label": model.label,
                "model_code": model.model_code,
                "n": metric_row.n if metric_row else 0,
                "accuracy": metric_row.accuracy if metric_row else None,
                "precision_macro": metric_row.precision_macro if metric_row else None,
                "recall_macro": metric_row.recall_macro if metric_row else None,
                "f1_macro_pooled": metric_row.f1_macro if metric_row else None,
                "f1_macro_mean": round(float(np.mean(f1_values)), 4) if f1_values else None,
                "f1_macro_std": round(float(np.std(f1_values, ddof=1)), 4) if len(f1_values) > 1 else None,
                "balanced_accuracy": metric_row.balanced_accuracy if metric_row else None,
                "roc_auc_ovr": metric_row.roc_auc_ovr if metric_row else None,
                "pr_auc": metric_row.metrics.get("pr_auc_macro") if metric_row and metric_row.metrics else None,
                "kappa": metric_row.kappa if metric_row else None,
                "mcc": metric_row.mcc if metric_row else None,
                "inference_ms": model.inference_ms,
                "n_params": model.n_params,
                "checkpoint_size_mb": model.checkpoint_size_mb,
                "folds": model.folds,
            }
        )

    ranked = [
        {
            "experiment_id": row.experiment_id,
            "rank": row.rank,
            "score": row.score,
            "criteria": row.criteria,
            "recommended": row.recommended,
            "justification": row.justification,
            "conditions": row.conditions,
            "statistical_evidence": row.statistical_evidence,
        }
        for row in selected
    ]
    best = ranked[0] if ranked else None
    lowest_variability = min(
        (item for item in table if item["f1_macro_std"] is not None),
        key=lambda item: item["f1_macro_std"],
        default=None,
    )
    fastest = min((item for item in table if item["inference_ms"]), key=lambda item: item["inference_ms"], default=None)
    best_f1 = max((item for item in table if item["f1_macro_mean"] is not None), key=lambda item: item["f1_macro_mean"], default=None)

    kpis = {
        "models": len(models),
        "dataset": {"id": dataset.id, "code": dataset.code, "name": dataset.name, "source_type": dataset.source_type} if dataset else None,
        "predictions": int(run.predictions_count),
        "classes": len(run.classes or []),
        "mean_accuracy": round(float(np.mean([item["accuracy"] for item in table if item["accuracy"] is not None])), 4) if table else None,
        "mean_f1_macro": round(float(np.mean([item["f1_macro_mean"] for item in table if item["f1_macro_mean"] is not None])), 4) if table else None,
        "mean_balanced_accuracy": round(float(np.mean([item["balanced_accuracy"] for item in table if item["balanced_accuracy"] is not None])), 4) if table else None,
        "best_model": {"experiment_id": best_f1["experiment_id"], "label": best_f1["label"], "f1_macro": best_f1["f1_macro_mean"]} if best_f1 else None,
        "lowest_variability": {"experiment_id": lowest_variability["experiment_id"], "label": lowest_variability["label"], "std": lowest_variability["f1_macro_std"]} if lowest_variability else None,
        "fastest": {"experiment_id": fastest["experiment_id"], "label": fastest["label"], "inference_ms": fastest["inference_ms"]} if fastest else None,
        "mean_inference_ms": round(float(np.mean([item["inference_ms"] for item in table if item["inference_ms"]])), 2) if table else None,
        "recommended": best,
        "statistical_tests": len(stats),
        "explanations": int(
            db.execute(select(func.count(EvalXai.id)).where(EvalXai.eval_id == run.id)).scalar_one()
        ),
    }
    return {
        "run": run_payload(db, run),
        "kpis": kpis,
        "table": table,
        "ranking": ranked,
        "interpretations": interpretations(db, run, table, ranked, stats),
        "limitations": LIMITATIONS,
    }


def run_payload(db: Session, run: EvalRun) -> dict:
    dataset = db.get(ImageDataset, run.dataset_id)
    return {
        "id": run.id,
        "code": run.code,
        "name": run.name,
        "description": run.description,
        "dataset_id": run.dataset_id,
        "dataset_code": dataset.code if dataset else "",
        "dataset_name": dataset.name if dataset else "",
        "dataset_version": dataset.version if dataset else "",
        "status": run.status,
        "config": run.config,
        "classes": run.classes,
        "experiments": run.experiments_count,
        "predictions": run.predictions_count,
        "created_at": run.created_at.isoformat() if run.created_at else None,
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
    }


def results(db: Session, run: EvalRun) -> dict:
    models = _model_rows(db, run)
    pooled = _pooled_metrics(db, run)
    folds = _fold_metrics(db, run)
    classes = run.classes or []

    class_rows = db.execute(
        select(EvalClassMetric).where(
            EvalClassMetric.eval_id == run.id, EvalClassMetric.scope == "pooled"
        )
    ).scalars().all()
    class_by_model: dict[int, list[dict]] = {}
    for row in class_rows:
        class_by_model.setdefault(row.experiment_id, []).append(
            {
                "class_name": row.class_name,
                "precision": row.precision,
                "recall": row.recall,
                "f1": row.f1,
                "support": row.support,
                "specificity": row.specificity,
            }
        )
    for values in class_by_model.values():
        values.sort(key=lambda item: item["class_name"])

    confusions = db.execute(select(EvalConfusion).where(EvalConfusion.eval_id == run.id)).scalars().all()
    roc = db.execute(select(EvalRoc).where(EvalRoc.eval_id == run.id)).scalars().all()
    pr = db.execute(select(EvalPr).where(EvalPr.eval_id == run.id)).scalars().all()
    stats_rows = db.execute(select(EvalStat).where(EvalStat.eval_id == run.id).order_by(EvalStat.id)).scalars().all()
    cis = db.execute(select(EvalCI).where(EvalCI.eval_id == run.id)).scalars().all()
    comparisons = db.execute(select(EvalComparison).where(EvalComparison.eval_id == run.id)).scalars().all()

    model_payload = []
    for model in models:
        metric_row = pooled.get(model.experiment_id)
        model_payload.append(
            {
                "experiment_id": model.experiment_id,
                "label": model.label,
                "model_code": model.model_code,
                "n_params": model.n_params,
                "checkpoint_size_mb": model.checkpoint_size_mb,
                "inference_ms": model.inference_ms,
                "folds": model.folds,
                "predictions": model.predictions,
                "integrity": model.integrity,
                "metrics_pooled": metric_row.metrics if metric_row else {},
                "metrics_folds": [
                    {"fold": row.fold, "metrics": row.metrics, "n": row.n}
                    for row in folds.get(model.experiment_id, [])
                ],
                "classes": class_by_model.get(model.experiment_id, []),
                "confusion": [
                    {
                        "scope": row.scope,
                        "fold": row.fold,
                        "labels": row.labels,
                        "matrix": row.matrix,
                        "normalized": row.normalized,
                        "totals": row.totals,
                    }
                    for row in confusions
                    if row.experiment_id == model.experiment_id
                ],
                "roc": [
                    {
                        "scope": row.scope,
                        "fold": row.fold,
                        "class_name": row.class_name,
                        "fpr": row.fpr,
                        "tpr": row.tpr,
                        "auc": row.auc,
                    }
                    for row in roc
                    if row.experiment_id == model.experiment_id
                ],
                "pr": [
                    {
                        "scope": row.scope,
                        "fold": row.fold,
                        "class_name": row.class_name,
                        "precision": row.precision,
                        "recall": row.recall,
                        "ap": row.ap,
                        "baseline": row.baseline,
                    }
                    for row in pr
                    if row.experiment_id == model.experiment_id
                ],
                "ci": [
                    {
                        "metric": row.metric,
                        "scope": row.scope,
                        "mean": row.mean,
                        "lower": row.lower,
                        "upper": row.upper,
                        "method": row.method,
                        "n": row.n,
                    }
                    for row in cis
                    if row.experiment_id == model.experiment_id
                ],
            }
        )

    return {
        "run": run_payload(db, run),
        "classes": classes,
        "metric_labels": METRIC_LABELS,
        "core_metrics": list(CORE_METRICS),
        "all_metrics": list(ALL_METRICS),
        "models": model_payload,
        "statistics": [
            {
                "kind": row.kind,
                "test_name": row.test_name,
                "metric": row.metric,
                "model_a": row.model_a,
                "model_b": row.model_b,
                "statistic": row.statistic,
                "statistic_name": row.statistic_name,
                "df": row.df,
                "p_value": row.p_value,
                "p_adjusted": row.p_adjusted,
                "alpha": row.alpha,
                "decision": row.decision,
                "effect_size": row.effect_size,
                "effect_name": row.effect_name,
                "details": row.details,
                "interpretation": row.interpretation,
            }
            for row in stats_rows
        ],
        "comparisons": [
            {
                "model_a": row.model_a,
                "model_b": row.model_b,
                "metric": row.metric,
                "mean_a": row.mean_a,
                "mean_b": row.mean_b,
                "delta": row.delta,
                "ci_low": row.ci_low,
                "ci_high": row.ci_high,
                "p_value": row.p_value,
                "p_adjusted": row.p_adjusted,
                "both_correct": row.both_correct,
                "a_only": row.a_only,
                "b_only": row.b_only,
                "both_wrong": row.both_wrong,
                "winner": row.winner,
                "verdict": row.verdict,
                "notes": row.notes,
            }
            for row in comparisons
        ],
        "hypotheses": {
            "h0": "No existen diferencias estadísticamente significativas en el rendimiento de los modelos evaluados.",
            "h1": "Existen diferencias estadísticamente significativas en el rendimiento de al menos dos modelos.",
            "alpha": (run.config or {}).get("alpha", 0.05),
            "confidence": 1 - (run.config or {}).get("alpha", 0.05),
            "min_wilcoxon_p": minimal_wilcoxon_p(5),
        },
        "limitations": LIMITATIONS,
    }


def interpretations(db: Session, run: EvalRun, table: list[dict], ranked: list[dict], stats) -> list[dict]:
    if not table:
        return []
    items: list[dict] = []
    ordered = [item for item in table if item["f1_macro_mean"] is not None]
    ordered.sort(key=lambda item: item["f1_macro_mean"], reverse=True)
    if ordered:
        best, second = ordered[0], (ordered[1] if len(ordered) > 1 else None)
        mcnemar = next(
            (row for row in stats if row.kind == "mcnemar" and row.p_value is not None
             and {row.model_a, row.model_b} == {best["experiment_id"], second["experiment_id"]}),
            None,
        ) if second else None
        text = (
            f"«{best['label']}» obtiene el mayor F1 macro medio ({best['f1_macro_mean']:.4f} ± "
            f"{best['f1_macro_std'] or 0:.4f}) sobre los cinco folds externos; su accuracy es "
            f"{best['accuracy']:.4f} y su balanced accuracy {best['balanced_accuracy']:.4f}."
        )
        if second:
            text += f" Le sigue «{second['label']}» con {second['f1_macro_mean']:.4f}."
        if mcnemar:
            text += (
                f" McNemar entre ambos da p = {mcnemar.p_value:.4f}: "
                + (
                    "existe evidencia de diferencia en la tasa de acierto."
                    if mcnemar.p_value < 0.05
                    else "no hay evidencia suficiente de diferencia en la tasa de acierto."
                )
            )
        items.append({"id": "I1", "title": "Mejor rendimiento observado", "text": text})

    variations = [item for item in table if item["f1_macro_std"] is not None]
    if variations:
        stable = min(variations, key=lambda item: item["f1_macro_std"])
        unstable = max(variations, key=lambda item: item["f1_macro_std"])
        items.append(
            {
                "id": "I2",
                "title": "Estabilidad entre folds",
                "text": (
                    f"«{stable['label']}» presenta la menor desviación entre folds "
                    f"({stable['f1_macro_std']:.4f}) y «{unstable['label']}» la mayor "
                    f"({unstable['f1_macro_std']:.4f}). Una desviación alta indica que el rendimiento "
                    "depende de la partición: conviene no presentar un único valor como resultado del modelo."
                ),
            }
        )

    class_rows = db.execute(
        select(EvalClassMetric).where(
            EvalClassMetric.eval_id == run.id, EvalClassMetric.scope == "pooled"
        )
    ).scalars().all()
    if class_rows:
        by_class: dict[str, list[float]] = {}
        for row in class_rows:
            by_class.setdefault(row.class_name, []).append(row.f1)
        weakest = min(by_class.items(), key=lambda item: float(np.mean(item[1])))
        strongest = max(by_class.items(), key=lambda item: float(np.mean(item[1])))
        items.append(
            {
                "id": "I3",
                "title": "Clases con mayor dificultad",
                "text": (
                    f"La clase «{weakest[0]}» obtiene el F1 medio más bajo entre modelos "
                    f"({np.mean(weakest[1]):.4f}) y «{strongest[0]}» el más alto "
                    f"({np.mean(strongest[1]):.4f}). Revisar las muestras de la clase débil y sus "
                    "confusiones es el siguiente paso antes de atribuir el problema al modelo."
                ),
            }
        )

    confusions = db.execute(
        select(EvalConfusion).where(EvalConfusion.eval_id == run.id, EvalConfusion.scope == "pooled")
    ).scalars().all()
    best_confusion = next((row for row in confusions if ordered and row.experiment_id == ordered[0]["experiment_id"]), None)
    if best_confusion and best_confusion.matrix:
        labels = best_confusion.labels
        matrix = np.asarray(best_confusion.matrix)
        np.fill_diagonal(matrix, 0)
        if matrix.sum() > 0:
            position = np.unravel_index(int(np.argmax(matrix)), matrix.shape)
            items.append(
                {
                    "id": "I4",
                    "title": "Confusión más frecuente",
                    "text": (
                        f"En el mejor modelo, el error más repetido es clasificar «{labels[position[0]]}» "
                        f"como «{labels[position[1]]}» ({int(matrix[position])} casos). Esa celda es el "
                        "punto de partida para la inspección de errores y la revisión de etiquetas."
                    ),
                }
            )

    fast = [item for item in table if item["inference_ms"]]
    if fast and ordered:
        fastest = min(fast, key=lambda item: item["inference_ms"])
        items.append(
            {
                "id": "I5",
                "title": "Rendimiento frente a coste",
                "text": (
                    f"«{fastest['label']}» es el más rápido ({fastest['inference_ms']:.1f} ms por imagen) "
                    f"y «{ordered[0]['label']}» el de mejor F1 macro. La elección depende de si se "
                    "prioriza la calidad de clasificación o el coste de inferencia."
                ),
            }
        )

    if ranked:
        top = ranked[0]
        items.append(
            {
                "id": "I6",
                "title": "Recomendación multicriterio",
                "text": (
                    f"Con las ponderaciones configuradas, el ranking sitúa a "
                    f"«{top['justification'].split(' obtiene')[0] if top['justification'] else top['experiment_id']}» "
                    f"en primer lugar con una puntuación de {top['score']:.4f}. "
                    f"{top['statistical_evidence'] or ''} La recomendación es una ayuda a la decisión, "
                    "no una afirmación de superioridad científica."
                ),
            }
        )

    if any(row.kind == "global" and row.decision == "no aplicable" for row in stats):
        items.append(
            {
                "id": "I7",
                "title": "Alcance de la inferencia",
                "text": (
                    "Con dos modelos no se aplica Friedman: la comparación global se apoya en Wilcoxon "
                    "pareado y McNemar. Con cinco folds, Wilcoxon no puede alcanzar p < 0,05, por lo que "
                    "la evidencia más informativa es McNemar sobre las imágenes emparejadas."
                ),
            }
        )
    return items


def error_cells(db: Session, run: EvalRun, experiment_id: int, real: str | None, predicted: str | None,
                fold: int | None = None, limit: int = 60) -> dict:
    stmt = select(EvalPrediction).where(
        EvalPrediction.eval_id == run.id, EvalPrediction.experiment_id == experiment_id
    )
    if real:
        stmt = stmt.where(EvalPrediction.y_true == real)
    if predicted:
        stmt = stmt.where(EvalPrediction.y_pred == predicted)
    if fold:
        stmt = stmt.where(EvalPrediction.fold == fold)
    rows = db.execute(stmt.order_by(EvalPrediction.fold, EvalPrediction.image_uid).limit(limit)).scalars().all()
    items = []
    for row in rows:
        image = db.get(Image, row.image_id) if row.image_id else None
        items.append(
            {
                "image_uid": row.image_uid,
                "image_id": row.image_id,
                "fold": row.fold,
                "real": row.y_true,
                "predicted": row.y_pred,
                "correct": row.correct,
                "confidence": row.confidence,
                "proba": row.proba,
                "stored_path": image.stored_path if image else "",
                "thumbnail_path": image.thumbnail_path if image else "",
            }
        )
    return {
        "experiment_id": experiment_id,
        "real": real,
        "predicted": predicted,
        "fold": fold,
        "total": len(items),
        "items": items,
        "note": (
            "Las imágenes mostradas son las predicciones externas congeladas en esta evaluación; "
            "no se ha vuelto a inferir sobre ellas."
        ),
    }
