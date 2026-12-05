"""Motor de evaluación de la Fase 3: orquestación, ranking y selección del modelo.

Toma los experimentos de la Fase 2, **congela** sus predicciones externas, calcula todas
las métricas y curvas, ejecuta el motor estadístico y produce el ranking multicriterio.
No reentrena, no reoptimiza y no modifica ningún checkpoint.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import torch
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import User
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
)
from app.models_images import Image, ImageDataset
from app.models_ml import MLCheckpoint, MLExperiment, MLModel, MLPrediction
from app.services import eval_metrics as m
from app.services import eval_stats as st

DEFAULT_WEIGHTS: dict[str, float] = {
    "f1_macro": 0.30,
    "balanced_accuracy": 0.15,
    "roc_auc_ovr": 0.15,
    "pr_auc_macro": 0.10,
    "stability": 0.10,
    "speed": 0.10,
    "size": 0.05,
    "interpretability": 0.05,
}

CRITERIA_LABELS = {
    "f1_macro": "F1 macro",
    "balanced_accuracy": "Balanced accuracy",
    "roc_auc_ovr": "ROC-AUC",
    "pr_auc_macro": "PR-AUC",
    "stability": "Estabilidad entre folds",
    "speed": "Velocidad de inferencia",
    "size": "Tamaño del modelo",
    "interpretability": "Interpretabilidad",
}


class EvaluationError(RuntimeError):
    pass


# ---------------------------------------------------------------------------
# Candidatos y auditoría
# ---------------------------------------------------------------------------
def list_candidates(db: Session) -> list[dict]:
    """Experimentos de la Fase 2 con resultados externos utilizables."""
    experiments = db.execute(
        select(MLExperiment).where(MLExperiment.status == "completado").order_by(MLExperiment.id.desc())
    ).scalars().all()
    models = {row.id: row for row in db.execute(select(MLModel)).scalars()}
    datasets = {row.id: row for row in db.execute(select(ImageDataset)).scalars()}
    items: list[dict] = []
    for experiment in experiments:
        folds = sorted(
            {
                value
                for value in db.execute(
                    select(MLPrediction.outer_fold).where(MLPrediction.experiment_id == experiment.id)
                ).scalars()
            }
        )
        predictions = db.execute(
            select(func.count(MLPrediction.id)).where(MLPrediction.experiment_id == experiment.id)
        ).scalar_one()
        checkpoints = db.execute(
            select(MLCheckpoint).where(MLCheckpoint.experiment_id == experiment.id)
        ).scalars().all()
        existing = db.execute(
            select(func.count(EvalModel.id)).where(EvalModel.experiment_id == experiment.id)
        ).scalar_one()
        dataset = datasets.get(experiment.dataset_id)
        model = models.get(experiment.model_id) if experiment.model_id else None
        problems = []
        if len(folds) != 5:
            problems.append(f"El experimento tiene {len(folds)} folds externos; se esperaban 5.")
        if predictions == 0:
            problems.append("No hay predicciones externas registradas.")
        if not checkpoints:
            problems.append("No hay checkpoints del modelo.")
        items.append(
            {
                "experiment_id": experiment.id,
                "code": experiment.code,
                "name": experiment.name,
                "model_code": experiment.model_code,
                "model_name": model.name if model else experiment.model_code,
                "dataset_id": experiment.dataset_id,
                "dataset_code": dataset.code if dataset else "",
                "dataset_version": dataset.version if dataset else "",
                "classes": len((experiment.metrics_agg or {}).get("folds", [{}])[0].get("per_class", {}).get("labels", []))
                if experiment.metrics_agg
                else 0,
                "folds": folds,
                "predictions": int(predictions),
                "checkpoints": len(checkpoints),
                "status": experiment.status,
                "evaluations": int(existing),
                "ready": not problems,
                "problems": problems,
                "duration_s": experiment.duration_s,
                "seed": experiment.seed,
                "created_at": experiment.created_at.isoformat() if experiment.created_at else None,
            }
        )
    return items


def _fold_signature(db: Session, experiment_id: int) -> dict[int, frozenset[str]]:
    signature: dict[int, set[str]] = {}
    for fold, uid in db.execute(
        select(MLPrediction.outer_fold, MLPrediction.image_uid).where(
            MLPrediction.experiment_id == experiment_id
        )
    ).all():
        signature.setdefault(fold, set()).add(uid)
    return {fold: frozenset(uids) for fold, uids in signature.items()}


def data_audit(db: Session, experiment_ids: list[int]) -> dict:
    """Comprueba que los experimentos compartan dataset y particiones."""
    experiments = db.execute(select(MLExperiment).where(MLExperiment.id.in_(experiment_ids))).scalars().all()
    datasets = {experiment.dataset_id for experiment in experiments}
    problems: list[str] = []
    warnings: list[str] = []
    if len(datasets) > 1:
        problems.append("Los experimentos pertenecen a datasets distintos: las métricas no serían comparables.")
    signatures = {experiment.id: _fold_signature(db, experiment.id) for experiment in experiments}
    reference = None
    for experiment in experiments:
        signature = signatures[experiment.id]
        if len(signature) != 5:
            problems.append(f"{experiment.code}: {len(signature)} folds externos (se esperaban 5).")
        if reference is None:
            reference = signature
            continue
        if signature != reference:
            warnings.append(
                f"{experiment.code} no usa exactamente las mismas imágenes por fold que el primer "
                "experimento; algunas comparaciones pareadas se limitarán a las imágenes comunes."
            )
    if len(experiment_ids) < 2:
        problems.append("Seleccione al menos dos experimentos para comparar.")
    return {
        "problems": problems,
        "warnings": warnings,
        "same_folds": bool(warnings == []),
        "experiments": [
            {"id": experiment.id, "code": experiment.code, "folds": len(signatures[experiment.id])}
            for experiment in experiments
        ],
    }


# ---------------------------------------------------------------------------
# Utilidades de modelo
# ---------------------------------------------------------------------------
def _checkpoint_for(db: Session, experiment_id: int) -> MLCheckpoint | None:
    return db.execute(
        select(MLCheckpoint)
        .where(MLCheckpoint.experiment_id == experiment_id)
        .order_by(MLCheckpoint.outer_fold)
    ).scalars().first()


def _parameter_count(checkpoint_path: str) -> int:
    try:
        payload = torch.load(checkpoint_path, map_location="cpu", weights_only=False)
        state = payload.get("state_dict") or {}
        return int(sum(tensor.numel() for tensor in state.values() if hasattr(tensor, "numel")))
    except Exception:  # noqa: BLE001
        return 0


def _inference_time_ms(db: Session, experiment_id: int, checkpoint: MLCheckpoint, sample: int = 8) -> float:
    """Latencia media por imagen con el checkpoint real (batch 1)."""
    from training import explainability

    rows = db.execute(
        select(MLPrediction)
        .where(MLPrediction.experiment_id == experiment_id, MLPrediction.outer_fold == checkpoint.outer_fold)
        .limit(sample)
    ).scalars().all()
    if not rows:
        return 0.0
    try:
        model, meta = explainability.load_fold_model(checkpoint.path)
        image_size = int(meta.get("image_size", 224))
        mean = tuple(meta.get("mean") or (0.485, 0.456, 0.406))
        std = tuple(meta.get("std") or (0.229, 0.224, 0.225))
        timings = []
        with torch.no_grad():
            for row in rows:
                image = db.get(Image, row.image_id) if row.image_id else None
                if image is None or not image.stored_path:
                    continue
                path = Path(settings.uploads_dir) / image.stored_path.removeprefix("/uploads/")
                if not path.is_file():
                    continue
                tensor = explainability.prepare_input(path, image_size, mean, std)
                model(tensor)  # calentamiento
                started = time.perf_counter()
                model(tensor)
                timings.append((time.perf_counter() - started) * 1000)
        return round(float(np.mean(timings)), 2) if timings else 0.0
    except Exception:  # noqa: BLE001
        return 0.0


# ---------------------------------------------------------------------------
# Creación de la evaluación
# ---------------------------------------------------------------------------
def create_evaluation(db: Session, payload: dict, user: User) -> EvalRun:
    experiment_ids = [int(value) for value in payload.get("experiment_ids") or []]
    if len(experiment_ids) < 2:
        raise HTTPException(status_code=400, detail="Seleccione al menos dos experimentos para comparar.")
    experiments = db.execute(
        select(MLExperiment).where(MLExperiment.id.in_(experiment_ids)).order_by(MLExperiment.id)
    ).scalars().all()
    if len(experiments) != len(experiment_ids):
        raise HTTPException(status_code=404, detail="Alguno de los experimentos no existe.")
    for experiment in experiments:
        if experiment.status != "completado":
            raise HTTPException(
                status_code=400,
                detail=f"El experimento {experiment.code} no está completado (estado {experiment.status}).",
            )
    audit = data_audit(db, experiment_ids)
    if audit["problems"]:
        raise HTTPException(status_code=400, detail=" ".join(audit["problems"]))

    dataset_id = experiments[0].dataset_id
    alpha = float(payload.get("alpha") or 0.05)
    bootstrap = int(payload.get("bootstrap") or 1000)
    weights = {**DEFAULT_WEIGHTS, **(payload.get("weights") or {})}
    total = sum(weights.values()) or 1.0
    weights = {key: round(value / total, 4) for key, value in weights.items()}

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    code = f"EVAL-{stamp}"
    if db.execute(select(EvalRun.id).where(EvalRun.code == code)).scalar_one_or_none():
        code = f"{code}-{len(experiment_ids)}"
    run = EvalRun(
        code=code,
        name=payload.get("name") or f"Evaluación comparativa de {len(experiments)} modelos",
        description=payload.get("description") or "",
        dataset_id=dataset_id,
        status="en_proceso",
        config={"alpha": alpha, "bootstrap": bootstrap, "weights": weights, "audit": audit},
        created_by=user.id,
    )
    db.add(run)
    db.flush()

    classes: list[str] = []
    for experiment in experiments:
        predictions = db.execute(
            select(MLPrediction)
            .where(MLPrediction.experiment_id == experiment.id)
            .order_by(MLPrediction.outer_fold, MLPrediction.image_uid)
        ).scalars().all()
        if not predictions:
            raise HTTPException(status_code=400, detail=f"El experimento {experiment.code} no tiene predicciones.")
        classes = sorted({row.y_true for row in predictions}) if not classes else classes
        rows = [
            {
                "experiment_id": experiment.id,
                "image_uid": row.image_uid,
                "image_id": row.image_id,
                "fold": row.outer_fold,
                "y_true": row.y_true,
                "y_pred": row.y_pred,
                "correct": row.correct,
                "confidence": row.confidence,
                "proba": row.proba or {},
            }
            for row in predictions
        ]
        for row in rows:
            db.add(EvalPrediction(eval_id=run.id, **row))

        checkpoint = _checkpoint_for(db, experiment.id)
        model_row = EvalModel(
            eval_id=run.id,
            experiment_id=experiment.id,
            model_code=experiment.model_code,
            label=experiment.name,
            n_params=_parameter_count(checkpoint.path) if checkpoint else 0,
            checkpoint_size_mb=round((checkpoint.size_bytes if checkpoint else 0) / 1048576, 2),
            inference_ms=_inference_time_ms(db, experiment.id, checkpoint) if checkpoint else 0.0,
            folds=len({row["fold"] for row in rows}),
            predictions=len(rows),
            integrity={
                "folds": sorted({row["fold"] for row in rows}),
                "predictions": len(rows),
                "checkpoint": checkpoint.path if checkpoint else None,
                "checkpoint_sha256": checkpoint.sha256 if checkpoint else None,
                "same_folds": audit["same_folds"],
            },
        )
        db.add(model_row)
        db.flush()
        _evaluate_model(db, run, experiment, model_row, rows, classes, alpha, bootstrap)
    db.commit()

    run.classes = classes
    run.experiments_count = len(experiments)
    run.predictions_count = int(
        db.execute(select(func.count(EvalPrediction.id)).where(EvalPrediction.eval_id == run.id)).scalar_one()
    )
    _run_statistics(db, run, experiments, alpha)
    _rank_models(db, run, weights)
    run.status = "completado"
    run.finished_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(run)
    return run


def _evaluate_model(db: Session, run: EvalRun, experiment: MLExperiment, model_row: EvalModel,
                    rows: list[dict], classes: list[str], alpha: float, bootstrap: int) -> None:
    pooled_proba = m.probabilities_matrix(rows, classes)
    pooled = m.compute_block([r["y_true"] for r in rows], [r["y_pred"] for r in rows], pooled_proba, classes)
    _persist_block(db, run.id, experiment.id, "pooled", None, pooled, classes)

    grouped = m.grouped_by_fold(rows)
    fold_metrics = []
    for fold, fold_rows in grouped.items():
        proba = m.probabilities_matrix(fold_rows, classes)
        block = m.compute_block([r["y_true"] for r in fold_rows], [r["y_pred"] for r in fold_rows], proba, classes)
        _persist_block(db, run.id, experiment.id, "fold", fold, block, classes)
        fold_metrics.append(block["metrics"])
        for curve in m.roc_curves([r["y_true"] for r in fold_rows], proba, classes):
            db.add(EvalRoc(eval_id=run.id, experiment_id=experiment.id, scope="fold", fold=fold, **curve))
        for curve in m.pr_curves([r["y_true"] for r in fold_rows], proba, classes):
            db.add(EvalPr(eval_id=run.id, experiment_id=experiment.id, scope="fold", fold=fold, **curve))

    for curve in m.roc_curves([r["y_true"] for r in rows], pooled_proba, classes):
        db.add(EvalRoc(eval_id=run.id, experiment_id=experiment.id, scope="pooled", fold=None, **curve))
    for curve in m.pr_curves([r["y_true"] for r in rows], pooled_proba, classes):
        db.add(EvalPr(eval_id=run.id, experiment_id=experiment.id, scope="pooled", fold=None, **curve))

    summary = m.summarize_folds(fold_metrics)
    model_row.notes = (
        f"Media entre folds de F1 macro: {summary['f1_macro']['mean']} ± {summary['f1_macro']['std']}"
    )

    # Intervalos de confianza
    y_true = [r["y_true"] for r in rows]
    y_pred = [r["y_pred"] for r in rows]
    index = {name: position for position, name in enumerate(classes)}
    y_true_idx = np.array([index.get(value, -1) for value in y_true])
    y_pred_idx = np.array([index.get(value, -1) for value in y_pred])
    total = len(rows)

    def _ci(metric: str, fn) -> None:
        result = st.bootstrap_ci(fn, total, n_boot=bootstrap, alpha=alpha)
        db.add(
            EvalCI(
                eval_id=run.id,
                experiment_id=experiment.id,
                metric=metric,
                scope="pooled",
                mean=result["mean"] if result["mean"] is not None else 0.0,
                lower=result["lower"] if result["lower"] is not None else 0.0,
                upper=result["upper"] if result["upper"] is not None else 0.0,
                method=result["method"],
                n=total,
                notes="Bootstrap sobre las predicciones externas concatenadas; cada imagen es una unidad.",
            )
        )

    _ci("accuracy", lambda idx: float((y_pred_idx[idx] == y_true_idx[idx]).mean()))
    _ci(
        "f1_macro",
        lambda idx: float(
            m.f1_score(y_true_idx[idx], y_pred_idx[idx], labels=list(range(len(classes))), average="macro", zero_division=0)
        ),
    )
    _ci(
        "balanced_accuracy",
        lambda idx: float(m.balanced_accuracy_score(y_true_idx[idx], y_pred_idx[idx]))
        if len(np.unique(y_true_idx[idx])) > 1
        else None,
    )

    def _auc(idx):
        if len(np.unique(y_true_idx[idx])) < 2:
            return None
        try:
            return float(m.roc_auc_score(y_true_idx[idx], pooled_proba[idx], multi_class="ovr", average="macro", labels=list(range(len(classes)))))
        except ValueError:
            return None

    _ci("roc_auc_ovr", _auc)

    fold_values = [block.get("f1_macro") for block in fold_metrics if block.get("f1_macro") is not None]
    fold_result = st.fold_ci(fold_values, alpha=alpha)
    db.add(
        EvalCI(
            eval_id=run.id,
            experiment_id=experiment.id,
            metric="f1_macro",
            scope="folds",
            mean=fold_result.get("mean") or 0.0,
            lower=fold_result.get("lower") or 0.0,
            upper=fold_result.get("upper") or 0.0,
            method=fold_result.get("method", "bootstrap sobre folds"),
            n=fold_result.get("n") or 0,
            notes="Variabilidad entre los cinco folds externos; el intervalo es orientativo por el tamaño muestral.",
        )
    )


def _persist_block(db: Session, eval_id: int, experiment_id: int, scope: str, fold: int | None,
                   block: dict, classes: list[str]) -> None:
    metrics = block["metrics"]
    db.add(
        EvalMetric(
            eval_id=eval_id,
            experiment_id=experiment_id,
            scope=scope,
            fold=fold,
            n=block["n"],
            accuracy=metrics.get("accuracy") or 0.0,
            precision_macro=metrics.get("precision_macro") or 0.0,
            recall_macro=metrics.get("recall_macro") or 0.0,
            f1_macro=metrics.get("f1_macro") or 0.0,
            f1_weighted=metrics.get("f1_weighted") or 0.0,
            balanced_accuracy=metrics.get("balanced_accuracy") or 0.0,
            roc_auc_ovr=metrics.get("roc_auc_ovr"),
            pr_auc=metrics.get("pr_auc_macro"),
            specificity=metrics.get("specificity") or 0.0,
            kappa=metrics.get("kappa"),
            mcc=metrics.get("mcc"),
            log_loss=metrics.get("log_loss"),
            brier=metrics.get("brier"),
            metrics=metrics,
        )
    )
    for item in block["per_class"]:
        db.add(
            EvalClassMetric(
                eval_id=eval_id,
                experiment_id=experiment_id,
                scope=scope,
                fold=fold,
                class_name=item["class_name"],
                precision=item["precision"] or 0.0,
                recall=item["recall"] or 0.0,
                f1=item["f1"] or 0.0,
                support=item["support"],
                specificity=item["specificity"] or 0.0,
            )
        )
    db.add(
        EvalConfusion(
            eval_id=eval_id,
            experiment_id=experiment_id,
            scope=scope,
            fold=fold,
            labels=classes,
            matrix=block["confusion"],
            normalized=block["normalized"],
            totals=block.get("totals", {}),
        )
    )


# ---------------------------------------------------------------------------
# Estadística
# ---------------------------------------------------------------------------
def _run_statistics(db: Session, run: EvalRun, experiments: list[MLExperiment], alpha: float) -> None:
    model_ids = [experiment.id for experiment in experiments]
    labels = {experiment.id: experiment.code for experiment in experiments}
    fold_rows = db.execute(
        select(EvalMetric).where(
            EvalMetric.eval_id == run.id, EvalMetric.scope == "fold", EvalMetric.fold.is_not(None)
        )
    ).scalars().all()
    per_model_f1: dict[int, list[float]] = {model_id: [] for model_id in model_ids}
    per_fold: dict[int, dict[int, float]] = {}
    for row in fold_rows:
        if row.f1_macro is None:
            continue
        per_model_f1[row.experiment_id].append(row.f1_macro)
        per_fold.setdefault(row.fold, {})[row.experiment_id] = row.f1_macro
    folds = sorted(per_fold)

    # 1) Normalidad de las diferencias pareadas
    for first, second in _pairs(model_ids):
        a = [per_fold[fold].get(first) for fold in folds]
        b = [per_fold[fold].get(second) for fold in folds]
        differences = [x - y for x, y in zip(a, b) if x is not None and y is not None]
        result = st.shapiro_test(differences)
        db.add(
            EvalStat(
                eval_id=run.id,
                kind="normalidad",
                test_name=result["test"],
                metric="f1_macro",
                model_a=first,
                model_b=second,
                statistic=result.get("statistic"),
                statistic_name="W",
                p_value=result.get("p_value"),
                alpha=alpha,
                decision=result["decision"],
                details={"differences": [round(value, 4) for value in differences], "n": len(differences)},
                interpretation=result["interpretation"],
            )
        )

    # 2) Friedman global (k >= 3)
    groups = [per_model_f1[model_id] for model_id in model_ids]
    friedman = st.friedman_test(groups)
    if friedman.get("applicable"):
        db.add(
            EvalStat(
                eval_id=run.id,
                kind="global",
                test_name="Friedman",
                metric="f1_macro",
                statistic=friedman["statistic"],
                statistic_name="chi2",
                df=friedman["df"],
                p_value=friedman["p_value"],
                alpha=alpha,
                decision=friedman["decision"],
                effect_size=friedman.get("kendall_w"),
                effect_name="W de Kendall",
                details=friedman,
                interpretation=friedman["interpretation"],
            )
        )
    else:
        db.add(
            EvalStat(
                eval_id=run.id,
                kind="global",
                test_name="Friedman",
                metric="f1_macro",
                decision="no aplicable",
                details=friedman,
                interpretation=friedman.get("reason", ""),
            )
        )

    # 3) Wilcoxon pareado + correcciones
    pairs = _pairs(model_ids)
    wilcoxon_results = []
    for first, second in pairs:
        result = st.wilcoxon_paired(per_model_f1[first], per_model_f1[second])
        wilcoxon_results.append((first, second, result))
    pvalues = [result.get("p_value") for _, _, result in wilcoxon_results]
    corrections = {
        "holm": st.adjust_pvalues(pvalues, "holm"),
        "bonferroni": st.adjust_pvalues(pvalues, "bonferroni"),
        "bh": st.adjust_pvalues(pvalues, "bh"),
    }
    for position, (first, second, result) in enumerate(wilcoxon_results):
        db.add(
            EvalStat(
                eval_id=run.id,
                kind="pairwise",
                test_name="Wilcoxon",
                metric="f1_macro",
                model_a=first,
                model_b=second,
                statistic=result.get("statistic"),
                statistic_name="W",
                p_value=result.get("p_value"),
                p_adjusted=corrections["holm"][position] if result.get("p_value") is not None else None,
                alpha=alpha,
                decision=result.get("decision", "no aplicable"),
                effect_size=result.get("effect_size"),
                effect_name=result.get("effect_name", ""),
                details={
                    **result,
                    "corrections": {name: values[position] for name, values in corrections.items()},
                    "labels": [labels[first], labels[second]],
                },
                interpretation=result.get("interpretation", result.get("reason", "")),
            )
        )

    # 4) McNemar sobre predicciones emparejadas
    predictions = {
        model_id: {
            row.image_uid: row.correct
            for row in db.execute(
                select(EvalPrediction).where(
                    EvalPrediction.eval_id == run.id, EvalPrediction.experiment_id == model_id
                )
            ).scalars()
        }
        for model_id in model_ids
    }
    comparison_rows = []
    for first, second in pairs:
        common = sorted(set(predictions[first]) & set(predictions[second]))
        if not common:
            continue
        a = np.array([predictions[first][uid] for uid in common])
        b = np.array([predictions[second][uid] for uid in common])
        result = st.mcnemar_test(a, b)
        db.add(
            EvalStat(
                eval_id=run.id,
                kind="mcnemar",
                test_name="McNemar",
                metric="accuracy",
                model_a=first,
                model_b=second,
                statistic=result["statistic"],
                statistic_name="chi2" if result["method"].startswith("chi") else "min(b,c)",
                p_value=result["p_value"],
                alpha=alpha,
                decision=result["decision"],
                effect_size=result.get("difference_of_proportions"),
                effect_name="diferencia de proporciones",
                details={**result, "labels": [labels[first], labels[second]]},
                interpretation=result["interpretation"],
            )
        )
        mean_a = float(np.mean(per_model_f1[first])) if per_model_f1[first] else 0.0
        mean_b = float(np.mean(per_model_f1[second])) if per_model_f1[second] else 0.0
        # Intervalo de la diferencia de F1 macro entre folds emparejados (no de accuracy):
        # así el delta y su intervalo se refieren a la misma métrica.
        fold_differences = [
            per_fold[fold][first] - per_fold[fold][second]
            for fold in folds
            if first in per_fold[fold] and second in per_fold[fold]
        ]
        delta_ci = st.fold_ci(fold_differences)
        comparison_rows.append(
            EvalComparison(
                eval_id=run.id,
                model_a=first,
                model_b=second,
                metric="f1_macro",
                mean_a=round(mean_a, 4),
                mean_b=round(mean_b, 4),
                delta=round(mean_a - mean_b, 4),
                ci_low=delta_ci["lower"],
                ci_high=delta_ci["upper"],
                p_value=result["p_value"],
                p_adjusted=corrections["holm"][pairs.index((first, second))] if pairs else None,
                both_correct=result["both_correct"],
                a_only=result["a_only"],
                b_only=result["b_only"],
                both_wrong=result["both_wrong"],
                mcnemar_p=result["p_value"],
                winner=labels[first] if mean_a >= mean_b else labels[second],
                verdict=_verdict(result["p_value"], mean_a - mean_b),
                notes=(
                    "El delta es la diferencia de F1 macro medio entre folds; su intervalo proviene de un "
                    "bootstrap sobre las cinco diferencias pareadas (orientativo por n = 5). El p indicado "
                    "corresponde a McNemar sobre las imágenes comunes, que mide la tasa de acierto."
                ),
            )
        )
    for row in comparison_rows:
        db.add(row)

    # 5) Post hoc de Nemenyi si Friedman es significativo
    if friedman.get("applicable") and (friedman.get("p_value") or 1) < alpha:
        mean_ranks = _rank_means(per_fold, model_ids, folds)
        posthoc = st.nemenyi_posthoc({labels[k]: v for k, v in mean_ranks.items()}, len(folds), alpha)
        if posthoc.get("applicable"):
            for pair in posthoc["pairs"]:
                db.add(
                    EvalStat(
                        eval_id=run.id,
                        kind="posthoc",
                        test_name="Nemenyi",
                        metric="f1_macro",
                        p_value=pair["p_value"],
                        alpha=alpha,
                        decision="diferencia significativa" if pair["significant"] else "sin diferencia significativa",
                        statistic=pair["rank_difference"],
                        statistic_name="diferencia de rangos",
                        details={**pair, "critical_difference": posthoc["critical_difference"], "models": pair},
                        interpretation=(
                            f"{pair['model_a']} frente a {pair['model_b']}: diferencia de rangos "
                            f"{pair['rank_difference']} frente a la crítica {posthoc['critical_difference']}."
                        ),
                    )
                )


def _pairs(model_ids: list[int]) -> list[tuple[int, int]]:
    from itertools import combinations

    return list(combinations(model_ids, 2))


def _rank_means(per_fold: dict[int, dict[int, float]], model_ids: list[int], folds: list[int]) -> dict[int, float]:
    ranks: dict[int, list[float]] = {model_id: [] for model_id in model_ids}
    for fold in folds:
        values = [(model_id, per_fold[fold].get(model_id)) for model_id in model_ids if per_fold[fold].get(model_id) is not None]
        if len(values) < 2:
            continue
        values.sort(key=lambda item: item[1], reverse=True)
        for position, (model_id, _value) in enumerate(values, start=1):
            ranks[model_id].append(position)
    return {model_id: (np.mean(values) if values else 0.0) for model_id, values in ranks.items()}


def _paired_delta_ci(a: dict[str, bool], b: dict[str, bool], common: list[str], n_boot: int = 1000, seed: int = 42) -> dict:
    rng = np.random.default_rng(seed)
    base = np.array([float(a[uid]) - float(b[uid]) for uid in common])
    means = [float(rng.choice(base, size=len(base), replace=True).mean()) for _ in range(n_boot)]
    return {
        "mean": round(float(base.mean()), 4),
        "lower": round(float(np.quantile(means, 0.025)), 4),
        "upper": round(float(np.quantile(means, 0.975)), 4),
    }


def _verdict(p_value: float | None, delta: float) -> str:
    if p_value is None:
        return "sin evidencia calculable"
    if p_value < 0.05:
        return "diferencia significativa" if abs(delta) > 0 else "significativa sin dirección"
    return "sin evidencia suficiente"


# ---------------------------------------------------------------------------
# Ranking y selección
# ---------------------------------------------------------------------------
def _normalize(value: float | None, values: list[float], higher_better: bool = True) -> float:
    clean = [item for item in values if item is not None]
    if value is None or not clean:
        return 0.0
    low, high = min(clean), max(clean)
    if high == low:
        return 1.0
    score = (value - low) / (high - low)
    return score if higher_better else 1 - score


def metrics_for_ranking(db: Session, run: EvalRun) -> list[dict]:
    models = db.execute(select(EvalModel).where(EvalModel.eval_id == run.id)).scalars().all()
    experiments = {
        row.id: row
        for row in db.execute(
            select(MLExperiment).where(MLExperiment.id.in_([model.experiment_id for model in models]))
        ).scalars()
    }
    metrics = db.execute(
        select(EvalMetric).where(EvalMetric.eval_id == run.id, EvalMetric.scope == "pooled")
    ).scalars().all()
    folds = db.execute(
        select(EvalMetric).where(EvalMetric.eval_id == run.id, EvalMetric.scope == "fold")
    ).scalars().all()
    by_model = {row.experiment_id: row for row in metrics}
    fold_by_model: dict[int, list[float]] = {}
    for row in folds:
        if row.f1_macro is not None:
            fold_by_model.setdefault(row.experiment_id, []).append(row.f1_macro)
    items = []
    for model in models:
        pooled = by_model.get(model.experiment_id)
        values = fold_by_model.get(model.experiment_id, [])
        mean = float(np.mean(values)) if values else 0.0
        std = float(np.std(values, ddof=1)) if len(values) > 1 else 0.0
        items.append(
            {
                "experiment_id": model.experiment_id,
                "code": experiments[model.experiment_id].code if model.experiment_id in experiments else "",
                "label": model.label,
                "model_code": model.model_code,
                "f1_macro": round(mean, 4),
                "f1_macro_std": round(std, 4),
                "balanced_accuracy": pooled.balanced_accuracy if pooled else 0.0,
                "roc_auc_ovr": pooled.roc_auc_ovr if pooled else None,
                "pr_auc_macro": pooled.metrics.get("pr_auc_macro") if pooled and pooled.metrics else None,
                "accuracy": pooled.accuracy if pooled else 0.0,
                "inference_ms": model.inference_ms,
                "n_params": model.n_params,
                "checkpoint_size_mb": model.checkpoint_size_mb,
                "folds": model.folds,
            }
        )
    return items


def rank_models(db: Session, run: EvalRun, weights: dict[str, float]) -> list[dict]:
    items = metrics_for_ranking(db, run)
    if not items:
        return []
    f1 = [item["f1_macro"] for item in items]
    balanced = [item["balanced_accuracy"] for item in items]
    auc = [item["roc_auc_ovr"] for item in items if item["roc_auc_ovr"] is not None]
    pr = [item["pr_auc_macro"] for item in items if item["pr_auc_macro"] is not None]
    speed = [item["inference_ms"] for item in items if item["inference_ms"]]
    size = [item["n_params"] for item in items if item["n_params"]]
    stability_values = [1 / (1 + (item["f1_macro_std"] or 0)) for item in items]

    for item in items:
        criteria = {
            "f1_macro": _normalize(item["f1_macro"], f1, True),
            "balanced_accuracy": _normalize(item["balanced_accuracy"], balanced, True),
            "roc_auc_ovr": _normalize(item["roc_auc_ovr"], auc, True) if item["roc_auc_ovr"] is not None else 0.0,
            "pr_auc_macro": _normalize(item["pr_auc_macro"], pr, True) if item["pr_auc_macro"] is not None else 0.0,
            "stability": _normalize(1 / (1 + (item["f1_macro_std"] or 0)), stability_values, True),
            "speed": _normalize(item["inference_ms"], speed, False) if item["inference_ms"] else 0.5,
            "size": _normalize(item["n_params"], size, False) if item["n_params"] else 0.5,
            "interpretability": 1.0,
        }
        item["criteria"] = {key: round(value, 4) for key, value in criteria.items()}
        item["score"] = round(sum(weights.get(key, 0) * value for key, value in criteria.items()), 4)
    items.sort(key=lambda item: item["score"], reverse=True)
    for position, item in enumerate(items, start=1):
        item["rank"] = position
    return items


def _rank_models(db: Session, run: EvalRun, weights: dict[str, float]) -> None:
    # Las comparaciones se añadieron en la misma transacción: se fuerzan a la base
    # para que la consulta de evidencia las vea (la sesión no usa autoflush).
    db.flush()
    items = rank_models(db, run, weights)
    if not items:
        return
    best = items[0]
    comparisons = db.execute(
        select(EvalComparison).where(EvalComparison.eval_id == run.id)
    ).scalars().all()
    evidence = "No hay pruebas estadísticas registradas entre modelos."
    for comparison in comparisons:
        pair = {comparison.model_a, comparison.model_b}
        if best["experiment_id"] in pair and comparison.mcnemar_p is not None:
            other = (pair - {best["experiment_id"]}).pop()
            other_item = next((item for item in items if item["experiment_id"] == other), None)
            if other_item and other_item["rank"] == 2:
                significant = comparison.mcnemar_p < 0.05
                evidence = (
                    f"Frente al segundo clasificado ({other_item['code']}), McNemar da p = "
                    f"{comparison.mcnemar_p:.4f}: "
                    + (
                        "existe evidencia de diferencia en la tasa de acierto."
                        if significant
                        else "no hay evidencia suficiente de diferencia en la tasa de acierto entre ambos."
                    )
                )
                break
    justification = (
        f"{best['label']} obtiene la mayor puntuación multicriterio ({best['score']:.4f}) con "
        f"F1 macro medio {best['f1_macro']:.4f} ± {best['f1_macro_std']:.4f}, balanced accuracy "
        f"{best['balanced_accuracy']:.4f} y ROC-AUC "
        f"{(best['roc_auc_ovr'] if best['roc_auc_ovr'] is not None else 0):.4f}. "
        f"Su latencia media es {best['inference_ms']:.1f} ms por imagen y el checkpoint ocupa "
        f"{best['checkpoint_size_mb']:.1f} MB. {evidence}"
    )
    conditions = (
        "Recomendado cuando se prioriza el equilibrio entre rendimiento macro, estabilidad entre "
        "particiones y coste de inferencia. Con cinco folds el ranking es orientativo: la decisión "
        "final debe considerar una validación adicional con más datos."
    )
    for item in items:
        db.add(
            EvalSelectedModel(
                eval_id=run.id,
                experiment_id=item["experiment_id"],
                rank=item["rank"],
                score=item["score"],
                weights=weights,
                criteria=item["criteria"],
                recommended=item["rank"] == 1,
                justification=justification if item["rank"] == 1 else "",
                conditions=conditions if item["rank"] == 1 else "",
                statistical_evidence=evidence if item["rank"] == 1 else "",
                selected_by=run.created_by,
            )
        )
