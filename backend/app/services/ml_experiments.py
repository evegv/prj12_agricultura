"""Gestor de experimentos de la Fase 2.

La API no entrena: crea el experimento, valida la configuración, comprueba que el
dataset permita la validación anidada y lanza un proceso independiente
(``python -m training.train``). El estado vive en PostgreSQL, así que la interfaz
puede consultarlo sin bloquear ninguna petición.
"""
from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import psutil
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import User
from app.models_ml import (
    MLCrossValidationConfig,
    MLExperiment,
    MLModel,
    MLModelConfig,
    TERMINAL_STATES,
)
from training import dataset_loader
from training.config import ConfigError, normalize_config

BACKEND_DIR = Path(__file__).resolve().parents[2]
LOGS_DIR = BACKEND_DIR.parent / "logs" / "fase2"
CHECKPOINTS_DIR = BACKEND_DIR / "ml_checkpoints"


def runtime_status() -> dict:
    """Estado de las bibliotecas de entrenamiento disponibles."""
    info: dict = {"torch": None, "torchvision": None, "optuna": None, "cuda": False, "device": "cpu"}
    try:
        import torch
        import torchvision

        info["torch"] = torch.__version__
        info["torchvision"] = torchvision.__version__
        info["cuda"] = bool(torch.cuda.is_available())
        info["device"] = "cuda" if info["cuda"] else "cpu"
        info["threads"] = int(torch.get_num_threads())
    except Exception as exc:  # noqa: BLE001
        info["error"] = f"PyTorch no disponible: {exc}"
    try:
        import optuna

        info["optuna"] = optuna.__version__
    except Exception:  # noqa: BLE001
        info["optuna"] = None
    try:
        info["ram_gb"] = round(psutil.virtual_memory().total / 1073741824, 1)
        info["cpu_count"] = psutil.cpu_count(logical=True)
    except Exception:  # noqa: BLE001
        pass
    return info


def _ensure_ready() -> None:
    info = runtime_status()
    if not info.get("torch"):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="PyTorch no está instalado: no es posible entrenar modelos en este servidor.",
        )


def active_experiment(db: Session) -> MLExperiment | None:
    return db.execute(
        select(MLExperiment)
        .where(MLExperiment.status.notin_(TERMINAL_STATES))
        .order_by(MLExperiment.id.desc())
        .limit(1)
    ).scalars().first()


def create_experiment(db: Session, payload: dict, user: User) -> MLExperiment:
    _ensure_ready()
    model_code = str(payload.get("model") or "")
    model = db.execute(select(MLModel).where(MLModel.code == model_code)).scalars().first()
    if model is None:
        raise HTTPException(status_code=400, detail=f"Modelo no reconocido: {model_code}")

    raw = dict(payload)
    raw.setdefault("name", payload.get("name"))
    try:
        config = normalize_config(raw)
    except ConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    running = active_experiment(db)
    if running is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Ya hay un experimento en ejecución ({running.code}). Espere a que termine o "
                "cancélelo antes de lanzar otro: el equipo comparte CPU y dos entrenamientos "
                "simultáneos distorsionarían los tiempos registrados."
            ),
        )

    try:
        described = dataset_loader.describe_dataset(
            db, config["dataset_id"], int(config["nested_cv"]["min_class_samples"])
        )
    except dataset_loader.DatasetError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if described["usable_classes"] < 2:
        raise HTTPException(
            status_code=400,
            detail=(
                "El dataset no tiene al menos dos clases utilizables: "
                + ", ".join(f"{item['name']} ({item['images']})" for item in described["classes"])
            ),
        )
    if described["usable_classes"] < int(config["nested_cv"]["outer_folds"]):
        # No es un error por sí mismo (la partición es estratificada sobre las imágenes),
        # pero conviene avisar cuando hay menos clases que folds.
        config.setdefault("warnings", []).append(
            f"Hay {described['usable_classes']} clases y {config['nested_cv']['outer_folds']} folds externos."
        )

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    code = f"EXP-{stamp}-{model_code[:6].upper()}"
    if db.execute(select(MLExperiment.id).where(MLExperiment.code == code)).scalar_one_or_none():
        suffix = int(
            db.execute(
                select(func.count()).select_from(MLExperiment).where(MLExperiment.code.like(f"{code}%"))
            ).scalar_one()
        ) + 1
        code = f"{code}-{suffix}"
    experiment = MLExperiment(
        code=code,
        name=config["name"][:160],
        description=config.get("description", ""),
        dataset_id=config["dataset_id"],
        model_id=model.id,
        model_code=model_code,
        task_type="clasificacion_imagenes",
        status="pendiente",
        stage_detail="En cola",
        seed=config["seed"],
        config=config,
        total_outer_folds=int(config["nested_cv"]["outer_folds"]),
        trials_per_fold=int(config["resources"]["n_trials"]),
        log_path=str(LOGS_DIR / f"{code}.log"),
        checkpoint_dir=str(CHECKPOINTS_DIR / code),
        created_by=user.id,
    )
    db.add(experiment)
    db.flush()
    db.add(
        MLModelConfig(
            experiment_id=experiment.id,
            mode=config["mode"],
            hyperparameters=config["hyperparameters"],
            transfer_learning=config["transfer_learning"],
            augmentation=config["augmentation"],
            resources=config["resources"],
        )
    )
    db.add(
        MLCrossValidationConfig(
            experiment_id=experiment.id,
            outer_folds=int(config["nested_cv"]["outer_folds"]),
            inner_folds=int(config["nested_cv"]["inner_folds"]),
            splitter=config["nested_cv"]["splitter"],
            seed=config["seed"],
            min_class_samples=int(config["nested_cv"]["min_class_samples"]),
            objective=config["nested_cv"]["objective"],
            n_samples=described["usable_images"],
            n_classes=described["usable_classes"],
            classes=[item["name"] for item in described["classes"] if item["usable"]],
            exclusions=described["excluded"],
            notes=(
                "Particiones estratificadas por clase; si hay grupos declarados se usa "
                "StratifiedGroupKFold para evitar fuga de información entre folds."
            ),
        )
    )
    db.commit()
    db.refresh(experiment)
    _spawn(experiment, db)
    return experiment


def _spawn(experiment: MLExperiment, db: Session) -> None:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_path = Path(experiment.log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    environment = os.environ.copy()
    environment.update(
        {
            "PYTHONPATH": f"{BACKEND_DIR.parent / '.pylibs'};{BACKEND_DIR}",
            "PYTHONUTF8": "1",
            "PYTHONIOENCODING": "utf-8",
            "MPLBACKEND": "Agg",
            "OMP_NUM_THREADS": "4",
            "KMP_DUPLICATE_LIB_OK": "TRUE",
        }
    )
    handle = log_path.open("a", encoding="utf-8")
    flags = 0
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    process = subprocess.Popen(  # noqa: S603 - comando fijo, sin entrada del usuario
        [sys.executable, "-m", "training.train", "--experiment", str(experiment.id)],
        cwd=str(BACKEND_DIR),
        env=environment,
        stdout=handle,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        creationflags=flags,
        close_fds=True,
    )
    experiment.pid = process.pid
    experiment.status = "preparando_datos"
    experiment.stage_detail = "Proceso de entrenamiento lanzado"
    db.commit()


def cancel_experiment(db: Session, experiment: MLExperiment) -> dict:
    if experiment.status in TERMINAL_STATES:
        return {"cancelled": False, "status": experiment.status, "detail": "El experimento ya terminó"}
    experiment.cancel_requested = True
    if experiment.status == "pendiente" and not experiment.pid:
        experiment.status = "cancelado"
        experiment.finished_at = datetime.now(timezone.utc)
    db.commit()
    return {
        "cancelled": True,
        "status": experiment.status,
        "detail": "Solicitud de cancelación registrada; el motor la aplicará al terminar la época en curso.",
    }


def reconcile(db: Session) -> dict:
    """Marca como error los experimentos cuyo proceso ya no existe.

    Se ejecuta al arrancar el servidor: un reinicio del API no debe dejar
    experimentos eternamente «en ejecución».
    """
    changed = []
    rows = db.execute(
        select(MLExperiment).where(MLExperiment.status.notin_(TERMINAL_STATES))
    ).scalars().all()
    for experiment in rows:
        alive = False
        if experiment.pid:
            try:
                alive = psutil.pid_exists(int(experiment.pid))
                if alive:
                    process = psutil.Process(int(experiment.pid))
                    if "python" not in (process.name() or "").lower():
                        alive = False
            except psutil.Error:
                alive = False
        if not alive:
            experiment.status = "error"
            experiment.error_message = (
                "El proceso de entrenamiento ya no está en ejecución y no dejó un estado final. "
                "Puede relanzarse duplicando el experimento."
            )
            experiment.finished_at = datetime.now(timezone.utc)
            changed.append(experiment.code)
    db.commit()
    return {"reconciled": changed}


def elapsed_seconds(experiment: MLExperiment) -> float | None:
    if not experiment.started_at:
        return None
    end = experiment.finished_at or datetime.now(timezone.utc)
    return round((end - experiment.started_at).total_seconds(), 1)
