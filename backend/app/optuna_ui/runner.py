"""Ejecución de estudios Optuna en segundo plano (Fase 7).

Los estudios se ejecutan en un hilo controlado para no bloquear las peticiones HTTP. El estado
se sincroniza con PostgreSQL tras cada trial, de modo que la interfaz lee siempre el estado
real. Las tablas de Optuna viven en el esquema `optuna` (separadas de las tablas operativas).

Control de ejecución: un único estudio activo por identificador, detención cooperativa mediante
`study.stop()` y registro de eventos.
"""
from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, select

from app.core.config import settings
from app.core.db import SessionLocal
from app.models_opt import OptLog, OptRun, OptSearchParam, OptStudy
from app.optuna_ui import objectives, space as space_module

_ACTIVE: dict[int, dict] = {}
_LOCK = threading.Lock()


# ---------------------------------------------------------------------------
# Almacenamiento Optuna
# ---------------------------------------------------------------------------
def storage():
    """RDBStorage sobre PostgreSQL, con las tablas de Optuna en el esquema `optuna`."""
    from optuna.storages import RDBStorage

    return RDBStorage(
        url=settings.database_url,
        engine_kwargs={"connect_args": {"options": "-csearch_path=optuna,public"}},
    )


def log(study_id: int | None, level: str, message: str, context: dict | None = None) -> None:
    with SessionLocal() as db:
        db.add(OptLog(study_id=study_id, level=level, message=message[:2000], context=context or {}))
        db.commit()


# ---------------------------------------------------------------------------
# Sampler y pruner
# ---------------------------------------------------------------------------
def build_sampler(sampler_name: str, sampler_params: dict | None, seed: int, params: list[dict]):
    import optuna

    options = sampler_params or {}
    seed = int(seed or 42)
    if sampler_name == "random":
        return optuna.samplers.RandomSampler(seed=seed)
    if sampler_name == "cmaes":
        return optuna.samplers.CmaEsSampler(
            seed=seed,
            n_startup_trials=int(options.get("n_startup_trials") or 10),
            sigma0=float(options.get("sigma0") or 0.5),
        )
    if sampler_name == "grid":
        return optuna.samplers.GridSampler(space_module.grid_space(params), seed=seed)
    return optuna.samplers.TPESampler(
        seed=seed,
        n_startup_trials=int(options.get("n_startup_trials") or 10),
        multivariate=bool(options.get("multivariate", True)),
        group=bool(options.get("group", False)),
    )


def build_pruner(pruner_name: str, pruner_params: dict | None, max_trials: int):
    import optuna

    options = pruner_params or {}
    if pruner_name == "median":
        return optuna.pruners.MedianPruner(
            n_startup_trials=int(options.get("n_startup_trials") or 3),
            n_warmup_steps=int(options.get("n_warmup_steps") or 2),
            interval_steps=int(options.get("interval_steps") or 1),
        )
    if pruner_name == "successive_halving":
        return optuna.pruners.SuccessiveHalvingPruner(
            min_resource=int(options.get("min_resource") or 1),
            reduction_factor=int(options.get("reduction_factor") or 3),
            min_early_stopping_rate=int(options.get("min_early_stopping_rate") or 0),
        )
    if pruner_name == "hyperband":
        return optuna.pruners.HyperbandPruner(
            min_resource=int(options.get("min_resource") or 1),
            max_resource=int(options.get("max_resource") or max_trials or 20),
            reduction_factor=int(options.get("reduction_factor") or 3),
        )
    return optuna.pruners.NopPruner()


# ---------------------------------------------------------------------------
# Estado
# ---------------------------------------------------------------------------
def _count_states(optuna_study) -> dict:
    trials = optuna_study.get_trials(deepcopy=False)
    counts = {"complete": 0, "running": 0, "fail": 0, "pruned": 0, "waiting": 0}
    for trial in trials:
        name = trial.state.name.lower()
        counts[name] = counts.get(name, 0) + 1
    return counts


def _sync(study_id: int, optuna_study, started: float, status: str | None = None) -> None:
    with SessionLocal() as db:
        study = db.get(OptStudy, study_id)
        if study is None:
            return
        counts = _count_states(optuna_study)
        study.trials_done = counts.get("complete", 0)
        study.trials_running = counts.get("running", 0)
        study.trials_failed = counts.get("fail", 0)
        study.trials_pruned = counts.get("pruned", 0)
        study.trials_planned = study.trials_planned or study.max_trials
        try:
            study.best_trial = optuna_study.best_trial.number
            study.best_value = float(optuna_study.best_value)
        except Exception:  # noqa: BLE001
            pass
        study.elapsed_s = round(time.perf_counter() - started, 2)
        study.progress = round(
            min(1.0, (counts.get("complete", 0) + counts.get("pruned", 0) + counts.get("fail", 0))
                / max(1, study.max_trials)), 4
        )
        if status:
            study.status = status
        db.commit()


def _is_stop_requested(study_id: int) -> bool:
    with SessionLocal() as db:
        study = db.get(OptStudy, study_id)
        return bool(study and study.stop_requested)


# ---------------------------------------------------------------------------
# Ejecución
# ---------------------------------------------------------------------------
def _execute(study_id: int) -> None:
    import optuna

    started = time.perf_counter()
    with SessionLocal() as db:
        study = db.get(OptStudy, study_id)
        if study is None:
            return
        params = [
            {
                "name": row.name, "param_type": row.param_type, "low": row.low, "high": row.high,
                "step": row.step, "choices": row.choices, "condition_param": row.condition_param,
                "condition_value": row.condition_value,
            }
            for row in db.execute(
                select(OptSearchParam).where(OptSearchParam.study_id == study_id).order_by(OptSearchParam.position)
            ).scalars()
        ]
        objective_code = study.objective_code or "sklearn_proxy"
        model_code = study.model_code or "efficientnet_b0"
        dataset_id = study.dataset_id
        seed = study.seed
        max_trials = study.max_trials
        timeout = study.timeout_s
        optuna_name = study.optuna_name or study.code
        sampler_name = study.sampler
        sampler_params = dict(study.sampler_params or {})
        pruner_name = study.pruner
        pruner_params = dict(study.pruner_params or {})
        direction = study.direction
        run_number = int(
            db.execute(select(func.max(OptRun.run_number)).where(OptRun.study_id == study_id)).scalar_one() or 0
        ) + 1
        run = OptRun(study_id=study_id, run_number=run_number, status="ejecutando",
                     trials_target=max_trials, user_id=study.created_by)
        db.add(run)
        study.status = "ejecutando"
        study.error_message = ""
        study.started_at = study.started_at or datetime.now(timezone.utc)
        study.trials_planned = max_trials
        db.commit()
        run_id = run.id
    log(study_id, "INFO", f"Ejecución #{run_number} iniciada · {max_trials} trials · sampler {study.sampler}")

    try:
        context = {"seed": seed}
        with SessionLocal() as db:
            loaded = objectives.dataset_samples(db, dataset_id)
        if not loaded["samples"]:
            raise ValueError("El dataset no tiene imágenes etiquetadas para optimizar")
        context.update(loaded)
        from app.models_opt import OptObjective

        with SessionLocal() as db:
            objective_row = db.execute(
                select(OptObjective).where(OptObjective.code == objective_code)
            ).scalars().first()
        kind = objective_row.kind if objective_row else "sklearn_proxy"
        if kind == "sklearn_proxy":
            cache = Path(settings.static_dir) / "fase7" / "cache" / f"features_dataset{dataset_id}.npz"
            context["features"] = objectives.build_features(context["samples"], cache)
            task = objectives.make_proxy_objective(context, params)
        else:
            task = objectives.make_transfer_objective(context, params, model_code)
        objective = task["objective"]

        sampler = build_sampler(sampler_name, sampler_params, seed, params)
        pruner = build_pruner(pruner_name, pruner_params, max_trials)
        optuna_study = optuna.create_study(
            study_name=optuna_name, storage=storage(), direction=direction,
            sampler=sampler, pruner=pruner, load_if_exists=True,
        )
        remaining = max(0, max_trials - len(optuna_study.trials))
        if remaining == 0:
            log(study_id, "INFO", "El estudio ya alcanzó el número de trials configurado.")
            _sync(study_id, optuna_study, started, "completado")
            _finish_run(run_id, "completado", "Sin trials pendientes")
            return

        def callback(optuna_study_ref, trial):
            _sync(study_id, optuna_study_ref, started)
            log(
                study_id,
                "INFO",
                f"Trial {trial.number} · {trial.state.name} · valor {trial.value}",
                {"trial": trial.number, "state": trial.state.name},
            )
            if _is_stop_requested(study_id):
                log(study_id, "WARNING", "Detención solicitada: se interrumpe tras este trial.")

        optuna_study.optimize(
            objective, n_trials=remaining, timeout=timeout,
            callbacks=[callback], catch=(Exception,), show_progress_bar=False,
        )
        stop_requested = _is_stop_requested(study_id)
        final_status = "detenido" if stop_requested else "completado"
        _sync(study_id, optuna_study, started, final_status)
        with SessionLocal() as db:
            study = db.get(OptStudy, study_id)
            study.finished_at = datetime.now(timezone.utc)
            study.progress = 1.0 if final_status == "completado" else study.progress
            db.commit()
        _finish_run(run_id, final_status, f"{len(optuna_study.trials)} trials acumulados")
        log(study_id, "INFO", f"Ejecución finalizada: {final_status} · mejor valor {_best(study_id)}")
    except Exception as exc:  # noqa: BLE001
        with SessionLocal() as db:
            study = db.get(OptStudy, study_id)
            if study is not None:
                study.status = "error"
                study.error_message = str(exc)[:1000]
                study.finished_at = datetime.now(timezone.utc)
                db.commit()
        _finish_run(run_id, "error", str(exc)[:500])
        log(study_id, "ERROR", f"Error en la ejecución: {exc}")
    finally:
        with _LOCK:
            _ACTIVE.pop(study_id, None)


def _best(study_id: int):
    with SessionLocal() as db:
        study = db.get(OptStudy, study_id)
        return study.best_value if study else None


def _finish_run(run_id: int, status: str, message: str) -> None:
    with SessionLocal() as db:
        run = db.get(OptRun, run_id)
        if run is not None:
            run.status = status
            run.finished_at = datetime.now(timezone.utc)
            run.message = message
            study = db.get(OptStudy, run.study_id)
            if study is not None:
                run.trials_done = study.trials_done
            db.commit()


def start(study_id: int) -> dict:
    """Lanza la ejecución en un hilo controlado."""
    with _LOCK:
        if study_id in _ACTIVE:
            return {"started": False, "reason": "El estudio ya está en ejecución"}
        with SessionLocal() as db:
            study = db.get(OptStudy, study_id)
            if study is None:
                return {"started": False, "reason": "El estudio no existe"}
            if study.status == "ejecutando":
                return {"started": False, "reason": "El estudio figura en ejecución"}
            study.stop_requested = False
            study.status = "en_cola"
            db.commit()
        thread = threading.Thread(target=_execute, args=(study_id,), daemon=True, name=f"optuna-study-{study_id}")
        _ACTIVE[study_id] = {"thread": thread, "started": time.time()}
        thread.start()
        return {"started": True, "study_id": study_id}


def request_stop(study_id: int) -> dict:
    with SessionLocal() as db:
        study = db.get(OptStudy, study_id)
        if study is None:
            return {"stopped": False, "reason": "El estudio no existe"}
        study.stop_requested = True
        db.commit()
    log(study_id, "WARNING", "Solicitud de detención registrada; se detendrá al terminar el trial en curso.")
    return {"stopped": True, "study_id": study_id, "note": "La detención es cooperativa: se aplica tras el trial actual."}


def active(study_id: int) -> bool:
    with _LOCK:
        entry = _ACTIVE.get(study_id)
        return bool(entry and entry["thread"].is_alive())
