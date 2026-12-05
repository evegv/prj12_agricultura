"""Validación cruzada anidada (5 folds externos × 3 internos) con Optuna.

Procedimiento por cada fold externo:

1. separación outer_train / outer_val (outer_val queda aislado);
2. 3 folds internos **dentro de outer_train** para optimizar con Optuna;
3. recuperación de la mejor configuración del fold;
4. reentrenamiento sobre todo outer_train durante el número de épocas que fijó la
   validación interna;
5. evaluación **una sola vez** sobre outer_val;
6. persistencia de métricas, matriz de confusión y predicciones.

Nada del paso 5 se usa para elegir hiperparámetros, épocas ni umbrales.
"""
from __future__ import annotations

import copy
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

import numpy as np
import torch
from torch import nn

from app.core.config import settings
from training import augmentation, checkpoint_manager, dataset_loader
from training import metrics as metrics_mod
from training.experiment_logger import Cancelled, ExperimentLogger
from training.model_selector import build_model, param_groups
from training.optuna_optimizer import create_study, suggest_hyperparameters
from training.preprocessing import normalization_for, stack_batch


@dataclass
class FitResult:
    best_metric: float
    best_epoch: int
    epochs_run: int
    history: list = field(default_factory=list)
    duration_s: float = 0.0
    val_loss: float = 0.0


class NestedCVTrainer:
    def __init__(
        self,
        experiment_id: int,
        experiment_code: str,
        config: dict,
        logger: ExperimentLogger,
    ) -> None:
        self.experiment_id = experiment_id
        self.experiment_code = experiment_code
        self.config = config
        self.logger = logger
        self.seed = int(config.get("seed", 42))
        self.cv = config["nested_cv"]
        self.objective = self.cv["objective"]
        self.device = self._resolve_device()
        torch.manual_seed(self.seed)
        np.random.seed(self.seed)
        torch.set_num_threads(max(1, min(4, (torch.get_num_threads() or 1))))
        self.image_size = int(config["hyperparameters"]["image_size"]["value"])
        self.bundle = None
        self.pretrained_used = False

    # ------------------------------------------------------------------
    # Preparación
    # ------------------------------------------------------------------
    def _resolve_device(self) -> torch.device:
        requested = (self.config.get("resources") or {}).get("device", "cpu")
        if requested in {"cuda", "auto"} and torch.cuda.is_available():
            return torch.device("cuda")
        if requested == "cuda":
            self.logger.log("CUDA no está disponible: se entrena en CPU.", "warning")
        return torch.device("cpu")

    def _build(self, n_classes: int, params: dict):
        transfer = self.config["transfer_learning"]
        model, head, report = build_model(
            self.config["model"],
            n_classes=n_classes,
            dropout=float(params.get("dropout", 0.3)),
            use_pretrained=bool(transfer.get("use_pretrained", True)),
            strategy=transfer.get("strategy", "partial"),
            unfreeze_blocks=int(transfer.get("unfreeze_blocks", 2)),
        )
        self.pretrained_used = bool(report["pretrained_used"])
        for warning in report.get("warnings", []):
            self.logger.log(warning, "warning")
        return model.to(self.device), head, report

    # ------------------------------------------------------------------
    # Entrenamiento de una configuración
    # ------------------------------------------------------------------
    def _optimizer(self, model, head, params):
        name = params.get("optimizer", "adamw")
        lr = float(params["lr"])
        wd = float(params["weight_decay"])
        config = self.config["transfer_learning"]
        groups = param_groups(
            model, head, lr, float(config.get("backbone_lr_factor", 0.1)), wd
        )
        if name == "adamw":
            return torch.optim.AdamW(groups)
        if name == "adam":
            return torch.optim.Adam(groups)
        return torch.optim.SGD(groups, momentum=0.9, nesterov=True)

    def _scheduler(self, optimizer, params):
        name = params.get("scheduler", "cosine")
        epochs = int(params["epochs"])
        if name == "cosine":
            return torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(1, epochs))
        if name == "plateau":
            return torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer, mode="min", factor=0.5, patience=2)
        return None

    def _eval_split(self, model, indices, transform) -> tuple[float, dict, np.ndarray, np.ndarray]:
        model.eval()
        criterion = nn.CrossEntropyLoss()
        losses, predictions, probabilities, targets = [], [], [], []
        with torch.no_grad():
            for start in range(0, len(indices), 64):
                chunk = indices[start : start + 64]
                batch = stack_batch(self.bundle.images, chunk, transform, self.device)
                labels = self.bundle.labels[chunk].to(self.device)
                logits = model(batch)
                losses.append(float(criterion(logits, labels).item()) * len(chunk))
                probabilities.append(torch.softmax(logits, dim=1).cpu().numpy())
                predictions.extend(logits.argmax(dim=1).cpu().tolist())
                targets.extend(labels.cpu().tolist())
        proba = np.concatenate(probabilities, axis=0) if probabilities else np.zeros((0, self.bundle.n_classes))
        result = metrics_mod.compute_metrics(targets, predictions, proba, self.bundle.classes)
        loss = sum(losses) / max(1, len(indices))
        return loss, result, proba, np.asarray(targets)

    def _fit(
        self,
        model,
        head,
        params: dict,
        train_idx: np.ndarray,
        val_idx: np.ndarray,
        fold_number: int,
        phase: str,
        trial_number: int | None = None,
        monitor: bool = True,
    ) -> FitResult:
        started = time.perf_counter()
        epochs = int(params["epochs"])
        batch_size = int(min(params["batch_size"], max(2, len(train_idx))))
        patience = int(params["early_stopping"])
        criterion = nn.CrossEntropyLoss(label_smoothing=float(params.get("label_smoothing", 0.0)))
        optimizer = self._optimizer(model, head, params)
        scheduler = self._scheduler(optimizer, params)

        mean, std, norm_source = normalization_for(
            self.pretrained_used, self.bundle.images, train_idx
        )
        train_tf = augmentation.build_train_transform(self.image_size, self.config["augmentation"], mean, std)
        eval_tf = augmentation.build_eval_transform(self.image_size, mean, std)
        if phase == "inner" and trial_number == 0:
            self.logger.log(f"Normalización: {norm_source}")

        best_state = None
        best_value = -1.0
        best_epoch = 0
        best_loss = 0.0
        bad_epochs = 0
        history: list[dict] = []

        for epoch in range(1, epochs + 1):
            self.logger.check_cancel()
            model.train()
            permutation = np.random.permutation(train_idx)
            total_loss, correct = 0.0, 0
            epoch_started = time.perf_counter()
            for start in range(0, len(permutation), batch_size):
                chunk = permutation[start : start + batch_size]
                batch = stack_batch(self.bundle.images, chunk, train_tf, self.device)
                labels = self.bundle.labels[chunk].to(self.device)
                optimizer.zero_grad()
                logits = model(batch)
                loss = criterion(logits, labels)
                loss.backward()
                optimizer.step()
                total_loss += float(loss.item()) * len(chunk)
                correct += int((logits.argmax(dim=1) == labels).sum().item())
            train_loss = total_loss / max(1, len(permutation))
            train_acc = correct / max(1, len(permutation))
            lr_now = optimizer.param_groups[0]["lr"]

            if monitor:
                val_loss, val_result, _proba, _targets = self._eval_split(model, val_idx, eval_tf)
                value = metrics_mod.objective_value(val_result["metrics"], self.objective)
                history.append(
                    {
                        "epoch": epoch,
                        "train_loss": round(train_loss, 4),
                        "train_accuracy": round(train_acc, 4),
                        "val_loss": round(val_loss, 4),
                        "val_accuracy": round(val_result["metrics"]["accuracy"], 4),
                        "val_f1_macro": round(val_result["metrics"]["f1_macro"], 4),
                    }
                )
                self.logger.add_train_metric(
                    fold_number, epoch, phase, "train",
                    trial_number=trial_number, loss=round(train_loss, 4),
                    accuracy=round(train_acc, 4), f1_macro=round(val_result["metrics"]["f1_macro"], 4),
                    lr=lr_now, duration_s=round(time.perf_counter() - epoch_started, 2),
                )
                self.logger.add_train_metric(
                    fold_number, epoch, phase, "val",
                    trial_number=trial_number, loss=round(val_loss, 4),
                    accuracy=round(val_result["metrics"]["accuracy"], 4),
                    f1_macro=round(val_result["metrics"]["f1_macro"], 4),
                    lr=lr_now, duration_s=round(time.perf_counter() - epoch_started, 2),
                )
                if scheduler is not None and params.get("scheduler") == "plateau":
                    scheduler.step(val_loss)
                elif scheduler is not None:
                    scheduler.step()
                if value > best_value:
                    best_value = value
                    best_epoch = epoch
                    best_loss = val_loss
                    best_state = copy.deepcopy(model.state_dict())
                    bad_epochs = 0
                else:
                    bad_epochs += 1
                    if bad_epochs >= patience:
                        break
            else:
                history.append(
                    {
                        "epoch": epoch,
                        "train_loss": round(train_loss, 4),
                        "train_accuracy": round(train_acc, 4),
                    }
                )
                self.logger.add_train_metric(
                    fold_number, epoch, phase, "train",
                    trial_number=trial_number, loss=round(train_loss, 4),
                    accuracy=round(train_acc, 4), f1_macro=0.0, lr=lr_now,
                    duration_s=round(time.perf_counter() - epoch_started, 2),
                )
                if scheduler is not None and params.get("scheduler") != "plateau":
                    scheduler.step()

        if best_state is not None:
            model.load_state_dict(best_state)
        return FitResult(
            best_metric=best_value,
            best_epoch=best_epoch or len(history),
            epochs_run=len(history),
            history=history,
            duration_s=round(time.perf_counter() - started, 2),
            val_loss=best_loss,
        )

    # ------------------------------------------------------------------
    # Bucle principal
    # ------------------------------------------------------------------
    def run(self) -> dict:
        started = time.perf_counter()
        self.logger.set_status("preparando_datos", "Cargando y particionando el dataset")
        with self._session() as db:
            self.bundle = dataset_loader.load_bundle(
                db,
                self.config["dataset_id"],
                image_size=self.image_size,
                min_class_samples=int(self.cv["min_class_samples"]),
            )
        summary = self.bundle.summary()
        self.logger.log(
            f"Dataset {summary['dataset_code']}: {summary['samples']} imágenes, "
            f"{len(summary['classes'])} clases, {len(summary['groups'])} grupos"
        )
        self.logger.update(environment=self._environment(summary), config=self.config)
        if summary["exclusions"]:
            self.logger.log(f"Exclusiones aplicadas: {summary['exclusions']}", "warning")

        strategy, reason = dataset_loader.choose_splitter(
            self.bundle.labels,
            self.bundle.groups,
            int(self.cv["outer_folds"]),
            self.seed,
            self.cv["splitter"],
        )
        self.logger.log(f"Particiones externas: {strategy}. {reason}", "info" if strategy == "stratified_group" else "warning")
        outer_splits = dataset_loader.make_splits(
            self.bundle.labels,
            self.bundle.groups if strategy == "stratified_group" else None,
            int(self.cv["outer_folds"]),
            self.seed,
            strategy,
        )
        total_folds = len(outer_splits)
        trials_per_fold = int(self.config["resources"]["n_trials"])
        self.logger.update(total_outer_folds=total_folds, trials_per_fold=trials_per_fold)

        fold_metrics: list[dict] = []
        best_params_per_fold: dict[str, dict] = {}
        for fold_number, (train_idx, val_idx) in enumerate(outer_splits, start=1):
            self.logger.check_cancel()
            self.logger.log(f"Fold externo {fold_number}/{total_folds}: {len(train_idx)} train · {len(val_idx)} val")
            fold_row = self.logger.add_outer_fold(
                fold_number,
                n_train=int(len(train_idx)),
                n_val=int(len(val_idx)),
                n_classes=self.bundle.n_classes,
                status="en_proceso",
            )
            inner_splits = dataset_loader.make_splits(
                self.bundle.labels[train_idx], None, int(self.cv["inner_folds"]), self.seed, "stratified"
            )
            self.logger.set_status(
                "ejecutando_optimizacion",
                f"Fold {fold_number}/{total_folds} · Optuna sobre {len(inner_splits)} folds internos",
            )
            study = create_study(self.seed + fold_number)
            trial_best_epochs: list[int] = []

            def objective(trial):
                self.logger.check_cancel()
                params = suggest_hyperparameters(trial, self.config["hyperparameters"], self.config["mode"])
                trial_started = time.perf_counter()
                trial_id = self.logger.add_trial(fold_number, trial.number, params)
                self.logger.set_progress(
                    100 * ((fold_number - 1) + 0.85 * (trial.number / max(1, trials_per_fold))) / total_folds,
                    current_outer_fold=fold_number,
                    current_trial=trial.number + 1,
                    current_epoch=0,
                    stage_detail=f"Fold {fold_number} · trial {trial.number + 1}/{trials_per_fold}",
                )
                scores = []
                for inner_number, (inner_train_rel, inner_val_rel) in enumerate(inner_splits, start=1):
                    self.logger.check_cancel()
                    inner_train = train_idx[inner_train_rel]
                    inner_val = train_idx[inner_val_rel]
                    model, head, _report = self._build(self.bundle.n_classes, params)
                    result = self._fit(
                        model, head, params, inner_train, inner_val,
                        fold_number, "inner", trial.number, monitor=True,
                    )
                    scores.append(result.best_metric)
                    trial_best_epochs.append(result.best_epoch)
                    self.logger.add_inner_fold(
                        trial_id, fold_number, inner_number,
                        metric=round(result.best_metric, 4),
                        accuracy=round(result.best_metric, 4),
                        f1_macro=round(result.best_metric, 4),
                        loss=round(result.val_loss, 4),
                        epochs_run=result.epochs_run,
                        n_train=int(len(inner_train)),
                        n_val=int(len(inner_val)),
                        duration_s=result.duration_s,
                    )
                    del model
                value = float(np.mean(scores)) if scores else 0.0
                self.logger.close_trial(
                    trial_id, "complete", value, scores, time.perf_counter() - trial_started
                )
                return value

            study.optimize(objective, n_trials=trials_per_fold, gc_after_trial=True)
            best_params = dict(study.best_params)
            for key, spec in self.config["hyperparameters"].items():
                if spec.get("space") == "fixed" or self.config["mode"] == "manual":
                    best_params.setdefault(key, spec.get("value"))
            best_params_per_fold[str(fold_number)] = best_params
            inner_score = float(study.best_value)
            inner_scores = [
                t.value for t in study.trials if t.value is not None
            ]
            inner_std = float(np.std(inner_scores, ddof=1)) if len(inner_scores) > 1 else 0.0
            self.logger.log(
                f"Fold {fold_number}: mejor valor interno {inner_score:.4f} "
                f"(±{inner_std:.4f}) con {len(study.trials)} trials"
            )
            self.logger.update_outer_fold(
                fold_row, best_params=best_params, inner_score=round(inner_score, 4),
                inner_std=round(inner_std, 4),
            )

            # --- Reentrenamiento sobre todo outer_train --------------------
            self.logger.set_status(
                "entrenando_modelo",
                f"Fold {fold_number}/{total_folds} · reentrenamiento con la mejor configuración",
            )
            self.logger.update(current_outer_fold=fold_number, current_trial=0, current_epoch=0)
            final_params = dict(best_params)
            median_epochs = int(np.median(trial_best_epochs)) if trial_best_epochs else int(final_params["epochs"])
            final_params["epochs"] = max(1, min(int(final_params["epochs"]), median_epochs))
            self.logger.log(
                f"Fold {fold_number}: reentrenamiento sobre {len(train_idx)} imágenes "
                f"durante {final_params['epochs']} épocas (fijadas por validación interna)"
            )
            model, head, report = self._build(self.bundle.n_classes, final_params)
            result = self._fit(
                model, head, final_params, train_idx, train_idx,
                fold_number, "retrain", None, monitor=False,
            )
            checkpoint_path = checkpoint_manager.checkpoint_dir(
                settings.ml_dir.parent / "ml_checkpoints", self.experiment_code
            ) / f"fold_{fold_number}.pt"
            mean, std, _source = normalization_for(self.pretrained_used, self.bundle.images, train_idx)
            saved = checkpoint_manager.save_checkpoint(
                model, checkpoint_path,
                {
                    "experiment": self.experiment_code,
                    "fold": fold_number,
                    "epoch": result.epochs_run,
                    "val_loss": result.val_loss,
                    "val_f1_macro": 0.0,
                    "params": final_params,
                    "classes": self.bundle.classes,
                    "mean": list(mean),
                    "std": list(std),
                    "model_code": self.config["model"],
                    "image_size": self.image_size,
                },
            )
            self.logger.add_checkpoint(
                fold_number, path=saved["path"], epoch=saved["epoch"],
                val_loss=saved["val_loss"], val_f1_macro=saved["val_f1_macro"],
                size_bytes=saved["size_bytes"], sha256=saved["sha256"],
            )

            # --- Evaluación externa: una sola vez --------------------------
            self.logger.set_status(
                "evaluando_fold", f"Fold {fold_number}/{total_folds} · evaluación externa única"
            )
            eval_tf = augmentation.build_eval_transform(self.image_size, mean, std)
            _loss, evaluation, proba, targets = self._eval_split(model, val_idx, eval_tf)
            fold_metric = evaluation["metrics"]
            fold_metrics.append(fold_metric)
            self.logger.add_eval(fold_number, fold_metric, int(len(val_idx)))
            predictions = []
            for position, index in enumerate(val_idx):
                predicted = int(np.argmax(proba[position]))
                predictions.append(
                    {
                        "outer_fold": fold_number,
                        "image_uid": self.bundle.uids[index],
                        "image_id": self.bundle.image_ids[index],
                        "y_true": self.bundle.classes[int(targets[position])],
                        "y_pred": self.bundle.classes[predicted],
                        "confidence": round(float(proba[position][predicted]), 4),
                        "correct": bool(predicted == int(targets[position])),
                        "proba": {
                            name: round(float(proba[position][index_class]), 4)
                            for index_class, name in enumerate(self.bundle.classes)
                        },
                    }
                )
            self.logger.add_predictions(fold_number, predictions)
            self.logger.update_outer_fold(
                fold_row,
                status="completado",
                metrics=fold_metric,
                confusion=evaluation["confusion"],
                per_class=evaluation["per_class"],
                class_labels=self.bundle.classes,
                duration_s=round(result.duration_s, 2),
                finished_at=datetime.now(timezone.utc),
            )
            self.logger.log(
                f"Fold {fold_number} evaluado: F1 macro {fold_metric['f1_macro']:.4f} · "
                f"accuracy {fold_metric['accuracy']:.4f}"
            )
            self.logger.set_progress(
                100 * fold_number / total_folds,
                current_outer_fold=fold_number,
                current_trial=0,
                current_epoch=0,
            )
            del model

        aggregated = metrics_mod.aggregate(fold_metrics)
        self.logger.update(
            metrics_agg={"metrics": aggregated, "folds": fold_metrics},
            best_params=best_params_per_fold,
            duration_s=round(time.perf_counter() - started, 2),
        )
        self.logger.log(
            "F1 macro externo: "
            + f"{aggregated['f1_macro']['mean']:.4f} ± {aggregated['f1_macro']['std']:.4f}"
        )
        return {
            "folds": fold_metrics,
            "aggregated": aggregated,
            "duration_s": round(time.perf_counter() - started, 2),
        }

    # ------------------------------------------------------------------
    # Utilidades
    # ------------------------------------------------------------------
    def _session(self):
        from app.core.db import SessionLocal

        return SessionLocal()

    def _environment(self, summary: dict) -> dict:
        import platform

        return {
            "python": platform.python_version(),
            "torch": torch.__version__,
            "torch_cuda": torch.version.cuda or "sin CUDA",
            "device": str(self.device),
            "cuda_available": bool(torch.cuda.is_available()),
            "cpu_count": torch.get_num_threads(),
            "platform": platform.platform(),
            "dataset": summary,
        }
