"""Servicio de la Fase 7: estudios Optuna, consultas y exportación."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import User
from app.models_images import ImageDataset
from app.models_ml import MLModel
from app.models_opt import (
    OptExport,
    OptLog,
    OptObjective,
    OptRun,
    OptSearchParam,
    OptStudy,
    OptTrialNote,
)
from app.optuna_ui import analytics, exports, runner, space as space_module

OBJECTIVES = [
    {
        "code": "transfer_learning_fold",
        "name": "Ajuste fino real de la arquitectura (fold reservado)",
        "kind": "transfer_learning",
        "metric": "f1_macro",
        "description": (
            "Entrena la arquitectura seleccionada con los hiperparámetros del trial sobre las imágenes "
            "de los folds 2 a 4 y valida en el fold 5. El fold 1 queda reservado para la evaluación "
            "externa y no participa en la optimización."
        ),
        "supports_pruning": True,
        "notes": "Coste alto por trial (decenas de segundos). Adecuado para estudios pequeños.",
    },
    {
        "code": "sklearn_proxy",
        "name": "Objetivo rápido sobre descriptores de imagen",
        "kind": "sklearn_proxy",
        "metric": "f1_macro",
        "description": (
            "Ajusta un bosque aleatorio sobre descriptores de color y textura de las imágenes con "
            "validación cruzada agrupada. Se usa para validar la interfaz y el flujo de optimización."
        ),
        "supports_pruning": True,
        "notes": (
            "Sus resultados no se presentan como evidencia científica del proyecto: es un objetivo "
            "de demostración con un modelo distinto del aprobado en la Fase 3."
        ),
    },
]


def seed_objectives(db: Session) -> int:
    created = 0
    for item in OBJECTIVES:
        exists = db.execute(select(OptObjective).where(OptObjective.code == item["code"])).scalars().first()
        if exists:
            continue
        db.add(OptObjective(**item))
        created += 1
    if created:
        db.commit()
    return created


def catalog(db: Session) -> dict:
    seed_objectives(db)
    datasets = db.execute(select(ImageDataset).order_by(ImageDataset.id)).scalars().all()
    models = db.execute(select(MLModel).order_by(MLModel.id)).scalars().all()
    objectives = db.execute(select(OptObjective).where(OptObjective.is_active.is_(True))).scalars().all()
    return {
        "objectives": [
            {
                "code": row.code, "name": row.name, "description": row.description, "kind": row.kind,
                "metric": row.metric, "supports_pruning": row.supports_pruning, "notes": row.notes,
                "suggested_params": space_module.SUGGESTED_PARAMS.get(row.kind, []),
            }
            for row in objectives
        ],
        "samplers": [
            {"value": key, **value} for key, value in space_module.SAMPLERS.items()
        ],
        "pruners": [
            {"value": key, **value} for key, value in space_module.PRUNERS.items()
        ],
        "metrics": [
            {"value": key, **value} for key, value in space_module.METRICS.items()
        ],
        "param_types": [
            {"value": "float", "label": "Float (continuo)"},
            {"value": "int", "label": "Integer (entero)"},
            {"value": "categorical", "label": "Categorical (opciones)"},
            {"value": "log_float", "label": "Logarítmico (float)"},
            {"value": "log_int", "label": "Logarítmico (entero)"},
        ],
        "models": [
            {"code": row.code, "name": row.name, "family": row.family} for row in models
        ],
        "datasets": [
            {"id": row.id, "code": row.code, "name": row.name, "version": row.version} for row in datasets
        ],
        "validation_protocols": [
            {"value": "holdout_fold", "label": "Fold externo reservado (no usado en optimización)"},
            {"value": "group_cv", "label": "Validación cruzada agrupada"},
        ],
        "notes": [
            "El backend solo ejecuta funciones objetivo registradas; no se ejecuta código del usuario.",
            "Los estudios y trials de Optuna viven en el esquema `optuna`, separados de las tablas operativas.",
            "Un trial PRUNED no es un fallo: se detuvo por la estrategia de pruning.",
        ],
    }


def _validate(payload: dict, db: Session) -> list[dict]:
    params = payload.get("search_space") or []
    if not params:
        raise HTTPException(status_code=400, detail="El espacio de búsqueda no puede estar vacío")
    errors = space_module.validate_space(params)
    if errors:
        raise HTTPException(status_code=400, detail=" ".join(errors))
    sampler = payload.get("sampler") or "tpe"
    if sampler not in space_module.SAMPLERS:
        raise HTTPException(status_code=400, detail="Sampler no admitido")
    issues = space_module.check_sampler_compatibility(sampler, params)
    if sampler == "cmaes" and issues:
        raise HTTPException(status_code=400, detail=" ".join(issues))
    pruner = payload.get("pruner") or "median"
    if pruner not in space_module.PRUNERS:
        raise HTTPException(status_code=400, detail="Pruner no admitido")
    if int(payload.get("max_trials") or 0) < 1:
        raise HTTPException(status_code=400, detail="El número de trials debe ser al menos 1")
    if payload.get("dataset_id") and db.get(ImageDataset, int(payload["dataset_id"])) is None:
        raise HTTPException(status_code=404, detail="El dataset no existe")
    return params


def create_study(db: Session, payload: dict, user: User) -> dict:
    seed_objectives(db)
    params = _validate(payload, db)
    code = f"OPT-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}"
    suffix = 1
    while db.execute(select(OptStudy.id).where(OptStudy.code == code)).scalar_one_or_none():
        suffix += 1
        code = f"OPT-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}-{suffix}"
    study = OptStudy(
        code=code,
        name=payload.get("name") or f"Estudio {code}",
        description=payload.get("description") or "",
        objective_code=payload.get("objective_code") or "sklearn_proxy",
        model_code=payload.get("model_code") or "efficientnet_b0",
        dataset_id=payload.get("dataset_id"),
        experiment_id=payload.get("experiment_id"),
        metric=payload.get("metric") or "f1_macro",
        direction=payload.get("direction") or "maximize",
        secondary_metrics=payload.get("secondary_metrics") or [],
        max_trials=int(payload.get("max_trials") or 20),
        timeout_s=int(payload["timeout_s"]) if payload.get("timeout_s") else None,
        seed=int(payload.get("seed") or 42),
        sampler=payload.get("sampler") or "tpe",
        sampler_params=payload.get("sampler_params") or {},
        pruner=payload.get("pruner") or "median",
        pruner_params=payload.get("pruner_params") or {},
        validation=payload.get("validation") or {"protocol": "holdout_fold", "note": "Fold 1 reservado"},
        search_space=params,
        optuna_name=code,
        status="borrador",
        trials_planned=int(payload.get("max_trials") or 20),
        created_by=user.id,
        environment={"python": __import__("sys").version.split()[0], "optuna": __import__("optuna").__version__,
                     "torch": __import__("torch").__version__},
    )
    db.add(study)
    db.flush()
    for position, param in enumerate(params, start=1):
        db.add(OptSearchParam(
            study_id=study.id, name=param["name"], param_type=param["param_type"],
            low=param.get("low"), high=param.get("high"), step=param.get("step"),
            choices=param.get("choices") or [], condition_param=param.get("condition_param"),
            condition_value=str(param["condition_value"]) if param.get("condition_value") is not None else None,
            position=position, description=param.get("description") or "",
        ))
    db.add(OptLog(study_id=study.id, level="INFO", message=f"Estudio creado con {len(params)} parámetros",
                  context={"sampler": study.sampler, "pruner": study.pruner}))
    db.commit()
    return detail(db, study.id)


def _param_dicts(db: Session, study_id: int) -> list[dict]:
    rows = db.execute(
        select(OptSearchParam).where(OptSearchParam.study_id == study_id).order_by(OptSearchParam.position)
    ).scalars().all()
    return [
        {
            "name": row.name, "param_type": row.param_type, "low": row.low, "high": row.high,
            "step": row.step, "choices": row.choices, "condition_param": row.condition_param,
            "condition_value": row.condition_value, "description": row.description,
        }
        for row in rows
    ]


def _study_payload(study: OptStudy) -> dict:
    return {
        "id": study.id, "code": study.code, "name": study.name, "description": study.description,
        "objective_code": study.objective_code, "model_code": study.model_code,
        "dataset_id": study.dataset_id, "experiment_id": study.experiment_id,
        "metric": study.metric, "direction": study.direction, "secondary_metrics": study.secondary_metrics,
        "max_trials": study.max_trials, "timeout_s": study.timeout_s, "seed": study.seed,
        "sampler": study.sampler, "sampler_params": study.sampler_params,
        "pruner": study.pruner, "pruner_params": study.pruner_params,
        "validation": study.validation, "search_space": study.search_space,
        "status": study.status, "progress": study.progress, "best_value": study.best_value,
        "best_trial": study.best_trial, "trials_planned": study.trials_planned,
        "trials_done": study.trials_done, "trials_running": study.trials_running,
        "trials_failed": study.trials_failed, "trials_pruned": study.trials_pruned,
        "elapsed_s": study.elapsed_s, "created_at": study.created_at.isoformat() if study.created_at else None,
        "started_at": study.started_at.isoformat() if study.started_at else None,
        "finished_at": study.finished_at.isoformat() if study.finished_at else None,
        "error_message": study.error_message, "environment": study.environment,
        "optuna_name": study.optuna_name,
    }


def open_study(study: OptStudy, create: bool = False):
    import optuna

    return optuna.load_study(study_name=study.optuna_name or study.code, storage=runner.storage())


def detail(db: Session, study_id: int) -> dict:
    study = db.get(OptStudy, study_id)
    if study is None:
        raise HTTPException(status_code=404, detail="Estudio no encontrado")
    stats = None
    try:
        stats = analytics.stats(open_study(study))
    except Exception:  # noqa: BLE001
        stats = None
    runs = db.execute(
        select(OptRun).where(OptRun.study_id == study_id).order_by(OptRun.id.desc()).limit(10)
    ).scalars().all()
    logs = db.execute(
        select(OptLog).where(OptLog.study_id == study_id).order_by(OptLog.id.desc()).limit(20)
    ).scalars().all()
    return {
        **_study_payload(study),
        "parameters": _param_dicts(db, study_id),
        "statistics": stats,
        "running_now": runner.active(study_id),
        "runs": [
            {"id": row.id, "run": row.run_number, "status": row.status, "trials_done": row.trials_done,
             "started_at": row.started_at.isoformat() if row.started_at else None,
             "finished_at": row.finished_at.isoformat() if row.finished_at else None, "message": row.message}
            for row in runs
        ],
        "logs": [
            {"level": row.level, "message": row.message,
             "created_at": row.created_at.isoformat() if row.created_at else None}
            for row in logs
        ],
        "exports": [
            {"id": row.id, "format": row.format, "size": row.size_bytes, "url": _public(Path(row.path)),
             "created_at": row.created_at.isoformat() if row.created_at else None}
            for row in db.execute(select(OptExport).where(OptExport.study_id == study_id).order_by(OptExport.id.desc())).scalars()
        ],
        "statistics_note": (
            "Las estadísticas provienen del almacenamiento de Optuna y solo consideran trials COMPLETE."
        ),
    }


def list_studies(db: Session, filters: dict, page: int, page_size: int) -> dict:
    stmt = select(OptStudy).order_by(OptStudy.id.desc())
    if filters.get("status"):
        stmt = stmt.where(OptStudy.status == filters["status"])
    if filters.get("sampler"):
        stmt = stmt.where(OptStudy.sampler == filters["sampler"])
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).scalars().all()
    return {
        "items": [
            {
                "id": row.id, "code": row.code, "name": row.name, "objective_code": row.objective_code,
                "model_code": row.model_code, "dataset_id": row.dataset_id, "metric": row.metric,
                "direction": row.direction, "sampler": row.sampler, "pruner": row.pruner,
                "status": row.status, "max_trials": row.max_trials, "trials_done": row.trials_done,
                "trials_pruned": row.trials_pruned, "trials_failed": row.trials_failed,
                "best_value": row.best_value, "progress": row.progress, "elapsed_s": row.elapsed_s,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in rows
        ],
        "total": total, "page": page, "page_size": page_size,
    }


def start(db: Session, study_id: int, user: User) -> dict:
    study = db.get(OptStudy, study_id)
    if study is None:
        raise HTTPException(status_code=404, detail="Estudio no existe")
    result = runner.start(study_id)
    if not result.get("started"):
        raise HTTPException(status_code=409, detail=result.get("reason") or "No se pudo iniciar")
    db.add(OptLog(study_id=study_id, level="INFO", message="Optimización iniciada", context={"user": user.id}))
    db.commit()
    return {"started": True, "study_id": study_id, "message": "Optimización iniciada en segundo plano"}


def stop(db: Session, study_id: int, user: User) -> dict:
    result = runner.request_stop(study_id)
    db.add(OptLog(study_id=study_id, level="WARNING", message="Detención solicitada", context={"user": user.id}))
    db.commit()
    return result


def trial_rows(db: Session, study_id: int, filters: dict, page: int, page_size: int) -> dict:
    study = db.get(OptStudy, study_id)
    if study is None:
        raise HTTPException(status_code=404, detail="Estudio no encontrado")
    try:
        optuna_study = open_study(study)
        trials = optuna_study.get_trials(deepcopy=False)
    except Exception:  # noqa: BLE001
        trials = []
    rows = []
    for trial in trials:
        rows.append({
            "number": trial.number,
            "state": trial.state.name,
            "value": trial.value,
            "params": trial.params,
            "duration_s": round(trial.duration.total_seconds(), 2) if trial.duration else None,
            "started_at": trial.datetime_start.isoformat() if trial.datetime_start else None,
            "finished_at": trial.datetime_complete.isoformat() if trial.datetime_complete else None,
        })
    state = filters.get("state")
    if state:
        rows = [row for row in rows if row["state"] == state]
    search = (filters.get("search") or "").strip()
    if search:
        rows = [row for row in rows if search in str(row["number"]) or search in str(row["params"])]
    sort = filters.get("sort") or "number"
    reverse = str(filters.get("order") or "desc").lower() == "desc"
    if sort == "value":
        rows.sort(key=lambda row: (row["value"] is None, row["value"]), reverse=reverse)
    elif sort == "duration":
        rows.sort(key=lambda row: (row["duration_s"] is None, row["duration_s"]), reverse=reverse)
    else:
        rows.sort(key=lambda row: row["number"], reverse=reverse)
    total = len(rows)
    start_index = (page - 1) * page_size
    return {
        "items": rows[start_index:start_index + page_size],
        "total": total, "page": page, "page_size": page_size,
        "states": sorted({row["state"] for row in rows}),
        "note": "Un trial PRUNED no es un fallo: se detuvo por la estrategia de pruning.",
    }


def trial_detail(db: Session, study_id: int, number: int) -> dict:
    study = db.get(OptStudy, study_id)
    if study is None:
        raise HTTPException(status_code=404, detail="Estudio no encontrado")
    optuna_study = open_study(study)
    payload = analytics.trial_detail(optuna_study, number)
    if payload is None:
        raise HTTPException(status_code=404, detail="Trial no encontrado")
    note = db.execute(
        select(OptTrialNote).where(OptTrialNote.study_id == study_id, OptTrialNote.trial_number == number)
    ).scalars().first()
    payload["note"] = note.note if note else ""
    return payload


def best_trial(db: Session, study_id: int) -> dict:
    study = db.get(OptStudy, study_id)
    if study is None:
        raise HTTPException(status_code=404, detail="Estudio no encontrado")
    optuna_study = open_study(study)
    complete = [trial for trial in optuna_study.get_trials(deepcopy=False) if trial.state.name == "COMPLETE" and trial.value is not None]
    if not complete:
        return {"available": False, "reason": "Aún no hay trials completados."}
    reverse = study.direction == "maximize"
    best = sorted(complete, key=lambda trial: trial.value, reverse=reverse)[0]
    return {
        "available": True,
        "trial": best.number,
        "value": best.value,
        "params": best.params,
        "duration_s": round(best.duration.total_seconds(), 2) if best.duration else None,
        "user_attrs": best.user_attrs,
    }


def plots(db: Session, study_id: int, x_param: str | None = None, y_param: str | None = None) -> dict:
    study = db.get(OptStudy, study_id)
    if study is None:
        raise HTTPException(status_code=404, detail="Estudio no encontrado")
    params = _param_dicts(db, study_id)
    optuna_study = open_study(study)
    pairs = analytics.parameter_pairs(params)
    numeric = [name for name in dict.fromkeys([name for pair in pairs for name in pair])]
    x_value = x_param or (numeric[0] if numeric else None)
    y_value = y_param or (numeric[1] if len(numeric) > 1 else None)
    result = {
        "statistics": analytics.stats(optuna_study),
        "history": analytics.history(optuna_study),
        "importance": analytics.importance(optuna_study, params),
        "parallel": analytics.parallel_coordinates(optuna_study, params),
        "edf": analytics.edf(optuna_study),
        "ranking": analytics.best_configurations(optuna_study),
        "numeric_params": numeric,
        "categorical_params": [param["name"] for param in params if param["param_type"] == "categorical"],
    }
    if x_value:
        result["scatter"] = analytics.scatter(optuna_study, x_value)
        if y_value and y_value != x_value:
            result["contour"] = analytics.contour(optuna_study, x_value, y_value)
        else:
            result["contour"] = {"available": False, "reason": "Seleccione dos parámetros numéricos distintos."}
    else:
        result["scatter"] = {"available": False, "reason": "El espacio no tiene parámetros numéricos para dispersión."}
        result["contour"] = {"available": False, "reason": "El espacio no tiene dos parámetros numéricos."}
    return result


def compare(db: Session, ids: list[int]) -> dict:
    studies = []
    for study_id in ids:
        study = db.get(OptStudy, study_id)
        if study is None:
            continue
        payload = _study_payload(study)
        try:
            best = best_trial(db, study_id)
            payload["best_params"] = best.get("params") if best.get("available") else {}
        except Exception:  # noqa: BLE001
            payload["best_params"] = {}
        studies.append(payload)
    return analytics.comparison(studies)


def duplicate(db: Session, study_id: int, user: User) -> dict:
    original = db.get(OptStudy, study_id)
    if original is None:
        raise HTTPException(status_code=404, detail="Estudio no encontrado")
    payload = {
        "name": f"{original.name} (copia)", "description": original.description,
        "objective_code": original.objective_code, "model_code": original.model_code,
        "dataset_id": original.dataset_id, "metric": original.metric, "direction": original.direction,
        "max_trials": original.max_trials, "timeout_s": original.timeout_s, "seed": original.seed,
        "sampler": original.sampler, "sampler_params": original.sampler_params,
        "pruner": original.pruner, "pruner_params": original.pruner_params,
        "validation": original.validation, "search_space": _param_dicts(db, study_id),
        "secondary_metrics": original.secondary_metrics,
    }
    created = create_study(db, payload, user)
    db.add(OptLog(study_id=created["id"], level="INFO", message=f"Duplicado de {original.code}"))
    db.commit()
    return created


def remove(db: Session, study_id: int) -> dict:
    study = db.get(OptStudy, study_id)
    if study is None:
        raise HTTPException(status_code=404, detail="Estudio no encontrado")
    if runner.active(study_id):
        raise HTTPException(status_code=409, detail="No se puede eliminar un estudio en ejecución")
    try:
        import optuna

        optuna.delete_study(study_name=study.optuna_name or study.code, storage=runner.storage())
    except Exception:  # noqa: BLE001
        pass
    db.delete(study)
    db.commit()
    return {"deleted": study_id}


def add_note(db: Session, study_id: int, number: int, text: str, user: User) -> dict:
    row = db.execute(
        select(OptTrialNote).where(OptTrialNote.study_id == study_id, OptTrialNote.trial_number == number)
    ).scalars().first()
    if row is None:
        row = OptTrialNote(study_id=study_id, trial_number=number, note=text, user_id=user.id)
        db.add(row)
    else:
        row.note = text
        row.user_id = user.id
    db.commit()
    return {"study_id": study_id, "trial": number, "note": text}


def export(db: Session, study_id: int, fmt: str, user: User) -> Path:
    study = db.get(OptStudy, study_id)
    if study is None:
        raise HTTPException(status_code=404, detail="Estudio no encontrado")
    params = _param_dicts(db, study_id)
    optuna_study = open_study(study)
    directory = Path(settings.static_dir) / "fase7" / "exportaciones" / study.code
    directory.mkdir(parents=True, exist_ok=True)
    study_payload = _study_payload(study)
    if fmt == "csv":
        target = exports.write_csv(optuna_study, params, directory / f"{study.code}_trials.csv")
    elif fmt == "xlsx":
        target = exports.write_xlsx(optuna_study, params, study_payload, directory / f"{study.code}.xlsx")
    elif fmt == "json":
        target = exports.write_json(optuna_study, params, study_payload, directory / f"{study.code}.json")
    elif fmt in {"png", "svg"}:
        charts = exports.write_charts(optuna_study, params, directory / "graficos")
        target = Path(charts[0][fmt]) if charts else directory / "sin_graficos.txt"
        if not charts:
            target.write_text("No hay datos suficientes para generar gráficos.", encoding="utf-8")
    elif fmt == "pdf":
        charts = exports.write_charts(optuna_study, params, directory / "graficos")
        target = exports.write_pdf(optuna_study, params, study_payload, directory / f"{study.code}.pdf", charts)
    else:
        raise HTTPException(status_code=400, detail="Formato de exportación no admitido")
    size = target.stat().st_size if target.is_file() else 0
    db.add(OptExport(study_id=study_id, format=fmt, path=str(target), size_bytes=size,
                     sha256=exports._sha256(target) if target.is_file() else "", created_by=user.id))
    db.add(OptLog(study_id=study_id, level="INFO", message=f"Exportación {fmt.upper()} generada",
                  context={"bytes": size}))
    db.commit()
    return target


def logs(db: Session, study_id: int, limit: int = 200) -> dict:
    rows = db.execute(
        select(OptLog).where(OptLog.study_id == study_id).order_by(OptLog.id.desc()).limit(limit)
    ).scalars().all()
    return {
        "items": [
            {"level": row.level, "message": row.message, "context": row.context,
             "created_at": row.created_at.isoformat() if row.created_at else None}
            for row in rows
        ],
        "total": len(rows),
    }


def _public(path: Path) -> str:
    try:
        return "/static/" + str(path.resolve().relative_to(Path(settings.static_dir).resolve())).replace("\\", "/")
    except ValueError:
        return str(path)
