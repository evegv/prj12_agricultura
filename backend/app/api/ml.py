"""Modelos de IA: métricas, entrenamiento, predicción y explicabilidad."""
from __future__ import annotations

import threading
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import SessionLocal, get_db
from app.core.security import client_ip, require
from app.ml.features import FEATURES, FEATURE_METADATA, build_feature_frame, missing_features_report, rule_flags
from app.ml.labels import label_source_status
from app.ml.service import active_model_service, registry_snapshot
from app.models import ModelRegistry, Plot, User
from app.schemas import ModelOut, PredictionOut
from app.services.audit import log_event

router = APIRouter(prefix="/ml", tags=["Modelos de IA"])

_train_state: dict[str, object] = {"running": False, "started_at": None, "finished_at": None, "error": None, "result": None}
_train_lock = threading.Lock()


def _run_training() -> None:
    from app.ml.train import main as train_main

    try:
        # argv vacío: el entrenamiento no debe leer los argumentos del servidor
        code = train_main(argv=[])
        if code not in (0, None):
            raise RuntimeError(f"El entrenamiento terminó con código {code}")
        _train_state.update(
            {"error": None, "finished_at": datetime.now(timezone.utc).isoformat()}
        )
    except Exception as exc:  # noqa: BLE001
        _train_state.update({"error": str(exc)[:500], "finished_at": datetime.now(timezone.utc).isoformat()})
    except BaseException as exc:  # noqa: BLE001 - SystemExit no debe tumbar el proceso servidor
        _train_state.update(
            {"error": f"{type(exc).__name__}: {exc}", "finished_at": datetime.now(timezone.utc).isoformat()}
        )
    finally:
        _train_state["running"] = False
        with _train_lock:
            try:
                _train_state["result"] = active_model_service.summary()
            except Exception:  # noqa: BLE001
                _train_state["result"] = None


@router.get("/summary", summary="Resumen del modelo activo, métricas y figuras")
def summary(user: User = Depends(require("ml:read"))):
    payload = active_model_service.summary()
    payload["training_state"] = _train_state
    return payload


@router.get("/models", response_model=list[ModelOut], summary="Modelos registrados")
def models(
    db: Session = Depends(get_db),
    user: User = Depends(require("ml:read")),
):
    rows = db.execute(select(ModelRegistry).order_by(ModelRegistry.id)).scalars().all()
    return rows


@router.get("/registry", summary="Registro crudo de artefactos")
def registry(user: User = Depends(require("ml:read"))):
    return registry_snapshot()


@router.get("/eda", summary="Análisis exploratorio de datos (EDA)")
def eda(
    db: Session = Depends(get_db),
    user: User = Depends(require("ml:read")),
):
    frame = build_feature_frame(db)
    if frame.empty:
        raise HTTPException(status_code=404, detail="No hay lotes para analizar")
    label_source = label_source_status(frame)
    if label_source.get("available") and label_source.get("coverage_complete"):
        labels_note = (
            "EDA calculado sobre el dataset activo con etiquetas de revisión experta "
            f"({label_source['rows']} lotes etiquetados, {label_source['path']}). "
            "La validez científica depende del protocolo de revisión y del dataset manifestado."
        )
    elif label_source.get("available"):
        labels_note = label_source["note"]
    else:
        labels_note = (
            "EDA calculado sobre datos semilla de demostración. No existe archivo de "
            "etiquetas reales, por lo que la variable objetivo usada en el entrenamiento "
            "es sintética (ver /ml/summary → dataset)."
        )
    return {
        "rows": int(len(frame)),
        "features": len(FEATURES),
        "statistics": missing_features_report(frame),
        "feature_metadata": FEATURE_METADATA,
        "rule_flag_frequency": {
            column: int(rule_flags(frame)[column].sum()) for column in rule_flags(frame).columns if column != "plot_id"
        },
        "label_source": label_source,
        "note": labels_note,
    }


@router.post("/predict/{plot_id}", response_model=PredictionOut, summary="Predecir inconsistencia de un lote")
def predict(
    plot_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current: User = Depends(require("risks:read", "risks:write")),
):
    if not active_model_service.available:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No hay modelo activo. Ejecute el entrenamiento (POST /ml/train).",
        )
    plot = db.get(Plot, plot_id)
    if plot is None:
        raise HTTPException(status_code=404, detail="Lote no encontrado")
    frame = build_feature_frame(db, [plot_id])
    if frame.empty:
        raise HTTPException(status_code=404, detail="Sin datos suficientes para el lote")
    features = {name: float(frame.iloc[0][name]) for name in FEATURES}
    probability, confidence, model_name, model_version = active_model_service.predict(db, features)
    contributions = active_model_service.contributions(features)

    from app.services.risk_engine import evaluate_plot

    assessment = evaluate_plot(db, plot_id, persist=False)
    top = contributions[:6]
    log_event(
        db, user=current, module="modelos", action="predicción de inconsistencia",
        operation_type="consulta", entity="plots", entity_id=plot_id,
        ip_address=client_ip(request),
        detail=f"p={probability:.3f} nivel={assessment['risk_level']}", commit=True,
    )
    return {
        "plot_id": plot_id,
        "plot_code": plot.code,
        "model_name": model_name,
        "model_version": model_version,
        "inconsistency_probability": round(probability, 4),
        "risk_level": assessment["risk_level"],
        "risk_score": assessment["risk_score"],
        "confidence": round(confidence, 4),
        "top_factors": top,
        "explanation": (
            "Las variables con mayor aporte se ordenan por magnitud. El valor positivo "
            "aumenta la probabilidad estimada de inconsistencia; el negativo la reduce. "
            "La explicación es local al registro y no implica causalidad."
        ),
        "limitations": (
            "Modelo entrenado con etiquetas sintéticas de demostración; sus probabilidades "
            "son orientativas y requieren revisión humana. La ausencia de alerta no certifica "
            "la veracidad del origen del producto."
        ),
        "generated_at": datetime.now(timezone.utc),
    }


@router.post("/train", status_code=status.HTTP_202_ACCEPTED, summary="Reentrenar los cinco modelos")
def train(
    background: BackgroundTasks,
    request: Request,
    current: User = Depends(require("ml:train")),
    db: Session = Depends(get_db),
):
    if _train_state.get("running"):
        raise HTTPException(status_code=409, detail="Ya hay un entrenamiento en curso")
    _train_state.update(
        {
            "running": True,
            "started_at": datetime.now(timezone.utc).isoformat(),
            "finished_at": None,
            "error": None,
        }
    )
    log_event(
        db, user=current, module="modelos", action="iniciar reentrenamiento de modelos",
        operation_type="creacion", ip_address=client_ip(request), commit=True,
    )
    background.add_task(_run_training)
    return {"detail": "Entrenamiento iniciado en segundo plano", "state": _train_state}
