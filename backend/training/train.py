"""Orquestación del entrenamiento de un experimento de la Fase 2.

Se ejecuta como proceso independiente (``python -m training.train --experiment N``)
lanzado por el gestor de experimentos del API. Todo el progreso se escribe en
PostgreSQL, de modo que la interfaz puede seguirlo sin bloquear peticiones HTTP.

Códigos de salida: 0 completado · 2 cancelado · 3 error · 4 configuración inválida.
"""
from __future__ import annotations

import argparse
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

from app.core.db import SessionLocal
from app.models_ml import MLExperiment
from training.config import ConfigError, normalize_config
from training.experiment_logger import Cancelled, ExperimentLogger
from training.nested_cv import NestedCVTrainer


def _finish(experiment_id: int, **fields) -> None:
    with SessionLocal() as db:
        experiment = db.get(MLExperiment, experiment_id)
        if experiment is None:
            return
        for key, value in fields.items():
            setattr(experiment, key, value)
        db.commit()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Entrena un experimento de la Fase 2")
    parser.add_argument("--experiment", type=int, required=True, help="Identificador del experimento")
    args = parser.parse_args(argv)

    with SessionLocal() as db:
        experiment = db.get(MLExperiment, args.experiment)
        if experiment is None:
            print(f"El experimento {args.experiment} no existe", file=sys.stderr)
            return 4
        raw_config = dict(experiment.config or {})
        experiment_code = experiment.code
        log_path = Path(experiment.log_path) if experiment.log_path else None
        experiment.pid = __import__("os").getpid()
        experiment.started_at = datetime.now(timezone.utc)
        db.commit()

    logger = ExperimentLogger(args.experiment, log_path)
    logger.start_resources()
    try:
        config = normalize_config(raw_config)
        logger.log(f"Inicio del experimento {experiment_code} · modelo {config['model']}")
        trainer = NestedCVTrainer(args.experiment, experiment_code, config, logger)
        result = trainer.run()
        aggregated = result["aggregated"]
        summary = (
            f"{len(result['folds'])} folds externos · "
            f"F1 macro {aggregated['f1_macro']['mean']:.4f} ± {aggregated['f1_macro']['std']:.4f}"
            if aggregated.get("f1_macro", {}).get("mean") is not None
            else f"{len(result['folds'])} folds externos"
        )
        logger.set_status("completado", summary, progress=100.0)
        _finish(
            args.experiment,
            status="completado",
            progress=100.0,
            stage_detail=summary[:200],
            finished_at=datetime.now(timezone.utc),
            duration_s=result["duration_s"],
        )
        return 0
    except Cancelled:
        logger.log("Entrenamiento cancelado por el usuario", "warning")
        logger.set_status("cancelado", "Cancelado por el usuario")
        _finish(
            args.experiment,
            status="cancelado",
            finished_at=datetime.now(timezone.utc),
        )
        return 2
    except ConfigError as exc:
        logger.log(f"Configuración inválida: {exc}", "error")
        logger.set_status("error", f"Configuración inválida: {exc}")
        _finish(
            args.experiment,
            status="error",
            error_message=str(exc)[:2000],
            finished_at=datetime.now(timezone.utc),
        )
        return 4
    except Exception as exc:  # noqa: BLE001 - se registra y se informa al usuario
        trace = traceback.format_exc()
        logger.log(trace, "error")
        logger.set_status("error", f"Error: {exc}")
        _finish(
            args.experiment,
            status="error",
            error_message=f"{type(exc).__name__}: {exc}"[:2000],
            finished_at=datetime.now(timezone.utc),
        )
        return 3
    finally:
        logger.stop_resources()


if __name__ == "__main__":
    raise SystemExit(main())
