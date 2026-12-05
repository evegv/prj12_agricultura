"""Registro del experimento en PostgreSQL y en archivo de texto.

Concentra todas las escrituras del motor de entrenamiento para que el proceso de
entrenamiento no dependa de la sesión HTTP: cada método abre su propia sesión y
confirma, de modo que la interfaz puede leer el progreso mientras se entrena.
"""
from __future__ import annotations

import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import psutil
from sqlalchemy import select

from app.core.db import SessionLocal
from app.models_ml import (
    MLExperiment,
    MLLog,
    MLOuterFold,
    MLPrediction,
    MLResourceSample,
    MLTrial,
    MLTrainMetric,
    MLCheckpoint,
    MLInnerFold,
    MLEvalMetric,
)


class Cancelled(RuntimeError):
    """El usuario solicitó cancelar el experimento."""


class ExperimentLogger:
    def __init__(self, experiment_id: int, log_file: Path | None = None) -> None:
        self.experiment_id = experiment_id
        self.log_file = log_file
        self._started = time.perf_counter()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._process = psutil.Process(os.getpid())
        self._process.cpu_percent(None)

    # ------------------------------------------------------------------
    # Utilidades internas
    # ------------------------------------------------------------------
    def _session(self):
        return SessionLocal()

    def _write_file(self, level: str, message: str) -> None:
        if not self.log_file:
            return
        try:
            self.log_file.parent.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%H:%M:%S")
            with self.log_file.open("a", encoding="utf-8") as handle:
                handle.write(f"[{stamp}] {level.upper():5s} {message}\n")
        except OSError:
            pass

    @property
    def elapsed(self) -> float:
        return time.perf_counter() - self._started

    # ------------------------------------------------------------------
    # Registro
    # ------------------------------------------------------------------
    def log(self, message: str, level: str = "info") -> None:
        self._write_file(level, message)
        print(f"[fase2] {message}", flush=True)
        with self._session() as db:
            db.add(MLLog(experiment_id=self.experiment_id, level=level, message=message[:4000]))
            db.commit()

    def update(self, **fields) -> None:
        with self._session() as db:
            experiment = db.get(MLExperiment, self.experiment_id)
            if experiment is None:
                return
            for key, value in fields.items():
                setattr(experiment, key, value)
            db.commit()

    def set_status(self, status: str, detail: str = "", progress: float | None = None) -> None:
        fields: dict = {"status": status, "stage_detail": detail[:200]}
        if progress is not None:
            fields["progress"] = round(max(0.0, min(100.0, progress)), 2)
        self.update(**fields)
        self._write_file("info", f"estado={status} · {detail}")

    def set_progress(self, progress: float, **fields) -> None:
        payload = {"progress": round(max(0.0, min(100.0, progress)), 2)}
        payload.update(fields)
        self.update(**payload)

    # ------------------------------------------------------------------
    # Entidades del experimento
    # ------------------------------------------------------------------
    def add_trial(self, outer_fold: int, trial_number: int, params: dict) -> int:
        with self._session() as db:
            row = MLTrial(
                experiment_id=self.experiment_id,
                outer_fold=outer_fold,
                trial_number=trial_number,
                state="running",
                params=params,
                started_at=datetime.now(timezone.utc),
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            return row.id

    def close_trial(self, trial_id: int, state: str, value: float, inner_scores: list, duration: float) -> None:
        with self._session() as db:
            row = db.get(MLTrial, trial_id)
            if row is None:
                return
            row.state = state
            row.value = round(float(value), 4) if value is not None else None
            row.inner_scores = [round(float(score), 4) for score in inner_scores]
            row.duration_s = round(duration, 2)
            row.finished_at = datetime.now(timezone.utc)
            db.commit()

    def add_inner_fold(self, trial_id: int, outer_fold: int, inner_fold: int, **values) -> None:
        with self._session() as db:
            db.add(
                MLInnerFold(
                    experiment_id=self.experiment_id,
                    trial_id=trial_id,
                    outer_fold=outer_fold,
                    inner_fold=inner_fold,
                    **values,
                )
            )
            db.commit()

    def add_train_metric(self, outer_fold: int, epoch: int, phase: str, split: str, **values) -> None:
        with self._session() as db:
            db.add(
                MLTrainMetric(
                    experiment_id=self.experiment_id,
                    outer_fold=outer_fold,
                    epoch=epoch,
                    phase=phase,
                    split=split,
                    **values,
                )
            )
            db.commit()

    def add_outer_fold(self, fold_number: int, **values) -> int:
        with self._session() as db:
            row = MLOuterFold(experiment_id=self.experiment_id, fold_number=fold_number, **values)
            db.add(row)
            db.commit()
            db.refresh(row)
            return row.id

    def update_outer_fold(self, fold_id: int, **values) -> None:
        with self._session() as db:
            row = db.get(MLOuterFold, fold_id)
            if row is None:
                return
            for key, value in values.items():
                setattr(row, key, value)
            db.commit()

    def add_eval(self, outer_fold: int, metrics: dict, n_samples: int) -> None:
        with self._session() as db:
            existing = db.execute(
                select(MLEvalMetric).where(
                    MLEvalMetric.experiment_id == self.experiment_id,
                    MLEvalMetric.outer_fold == outer_fold,
                )
            ).scalars().first()
            if existing is not None:
                db.delete(existing)
                db.commit()
            db.add(
                MLEvalMetric(
                    experiment_id=self.experiment_id,
                    outer_fold=outer_fold,
                    n_samples=n_samples,
                    accuracy=metrics.get("accuracy") or 0.0,
                    precision_macro=metrics.get("precision_macro") or 0.0,
                    recall_macro=metrics.get("recall_macro") or 0.0,
                    f1_macro=metrics.get("f1_macro") or 0.0,
                    f1_weighted=metrics.get("f1_weighted") or 0.0,
                    balanced_accuracy=metrics.get("balanced_accuracy") or 0.0,
                    roc_auc_ovr=metrics.get("roc_auc_ovr"),
                    pr_auc=metrics.get("pr_auc"),
                    sensitivity=metrics.get("sensitivity") or 0.0,
                    specificity=metrics.get("specificity") or 0.0,
                    metrics=metrics,
                )
            )
            db.commit()

    def add_predictions(self, outer_fold: int, rows: list[dict]) -> None:
        if not rows:
            return
        with self._session() as db:
            for row in rows:
                payload = dict(row)
                payload.pop("outer_fold", None)
                db.add(
                    MLPrediction(
                        experiment_id=self.experiment_id,
                        outer_fold=outer_fold,
                        **payload,
                    )
                )
            db.commit()

    def add_checkpoint(self, outer_fold: int, **values) -> None:
        with self._session() as db:
            db.add(MLCheckpoint(experiment_id=self.experiment_id, outer_fold=outer_fold, **values))
            db.commit()

    # ------------------------------------------------------------------
    # Cancelación y recursos
    # ------------------------------------------------------------------
    def cancelled(self) -> bool:
        with self._session() as db:
            value = db.execute(
                select(MLExperiment.cancel_requested).where(MLExperiment.id == self.experiment_id)
            ).scalar_one_or_none()
        return bool(value)

    def check_cancel(self) -> None:
        if self.cancelled():
            raise Cancelled("Cancelado por el usuario")

    def start_resources(self, interval: float = 3.0) -> None:
        self._stop.clear()

        def sample() -> None:
            while not self._stop.wait(interval):
                try:
                    cpu = self._process.cpu_percent(None)
                    ram = self._process.memory_info().rss / 1048576
                    with self._session() as db:
                        db.add(
                            MLResourceSample(
                                experiment_id=self.experiment_id,
                                cpu_percent=round(cpu, 1),
                                ram_mb=round(ram, 1),
                                gpu_percent=None,
                                vram_mb=None,
                                threads=os.cpu_count() or 0,
                            )
                        )
                        db.commit()
                except Exception:  # noqa: BLE001 - el muestreo no debe tumbar el entrenamiento
                    return

        self._thread = threading.Thread(target=sample, daemon=True, name="ml-resources")
        self._thread.start()

    def stop_resources(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
