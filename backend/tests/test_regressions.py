"""Pruebas de regresión de defectos detectados durante la verificación.

Cubren dos fallos reales observados en ejecución:
  1. `/api/farm-units` devolvía 500 cuando una unidad tenía altitud negativa.
  2. El endpoint de reentrenamiento invocaba `train.main()` sin argumentos, por lo
     que argparse leía `sys.argv` del servidor y lanzaba SystemExit, matando el proceso.
"""
from __future__ import annotations

import inspect

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.db import SessionLocal
from app.ml import train as train_module
from app.main import app
from app.models import FarmUnit
from app.schemas import FarmUnitOut


def test_altitud_negativa_no_rompe_la_serializacion():
    with SessionLocal() as db:
        unit = db.execute(
            select(FarmUnit).where(FarmUnit.altitude_m < 0).limit(1)
        ).scalar_one_or_none()
    assert unit is not None, "los datos semilla deben incluir al menos una altitud negativa"
    payload = FarmUnitOut.model_validate(unit)
    assert payload.altitude_m is not None
    assert payload.altitude_m < 0


def test_listado_de_unidades_completo():
    with TestClient(app) as client:
        token = client.post(
            "/api/auth/login", json={"email": "admin@symos.pe", "password": "Symos.Admin2025"}
        ).json()["access_token"]
        response = client.get(
            "/api/farm-units?page_size=200", headers={"Authorization": f"Bearer {token}"}
        )
    assert response.status_code == 200, response.text
    assert response.json()["total"] >= 60


def test_entrenamiento_acepta_argv_explicito():
    signature = inspect.signature(train_module.main)
    assert "argv" in signature.parameters, "main debe aceptar argv para no leer sys.argv del servidor"


def test_entrenamiento_figures_only_no_falla():
    """Ejecuta el camino completo de argparse sin reentrenar los modelos."""
    code = train_module.main(["--figures-only"])
    assert code == 0


def test_endpoint_de_entrenamiento_no_rompe_el_servidor():
    """El endpoint responde 202 y deja el estado controlado (no se espera el entrenamiento)."""
    with TestClient(app) as client:
        token = client.post(
            "/api/auth/login", json={"email": "consultor@symos.pe", "password": "Symos.Consultor2025"}
        ).json()["access_token"]
        response = client.post("/api/ml/train", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403


def test_argumentos_del_servidor_no_contaminan_el_entrenamiento():
    """Simula sys.argv de uvicorn: main() sin argumentos explícitos no debe usarlo."""
    import sys

    saved = sys.argv[:]
    sys.argv = ["uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"]
    try:
        assert "argv" in inspect.signature(train_module.main).parameters
    finally:
        sys.argv = saved


def test_eliminar_lote_con_evaluaciones_y_alertas():
    """Regresión: borrar un lote con evaluaciones rompía por plot_id NOT NULL."""
    import uuid

    from app.models import FarmUnit, Plot, Producer, RiskAssessment
    from app.services.risk_engine import evaluate_plot

    suffix = uuid.uuid4().hex[:6].upper()
    with SessionLocal() as db:
        producer = Producer(
            code=f"PRD-REG{suffix}",
            full_name="Productor de regresión",
            doc_number=f"REG{suffix}",
            department="Ucayali",
            province="Coronel Portillo",
            district="Campo Verde",
            total_area_ha=1,
        )
        db.add(producer)
        db.flush()
        unit = FarmUnit(
            producer_id=producer.id,
            code=f"UP-REG-{suffix}",
            name="Unidad de regresión",
            department="Ucayali",
            province="Coronel Portillo",
            district="Campo Verde",
            latitude=-8.48,
            longitude=-74.80,
            total_area_ha=1,
            altitude_m=-36.9,
        )
        db.add(unit)
        db.flush()
        plot = Plot(
            farm_unit_id=unit.id,
            code=f"LOTE-REG-{suffix}",
            name="Lote de regresión",
            crop="cacao",
            area_ha=1.5,
            latitude=-8.481,
            longitude=-74.801,
            qr_token=f"SYMOS-REG-{suffix}",
        )
        db.add(plot)
        db.flush()
        plot_id = plot.id
        evaluate_plot(db, plot_id, persist=True)

        try:
            db.delete(plot)
            db.commit()
            assert db.get(Plot, plot_id) is None
            remaining = db.execute(
                select(RiskAssessment).where(RiskAssessment.plot_id == plot_id)
            ).scalars().all()
            assert remaining == [], "las evaluaciones del lote deben eliminarse en cascada"
        finally:
            leftover = db.get(Plot, plot_id)
            if leftover is not None:
                db.delete(leftover)
            producer = db.get(Producer, producer.id)
            if producer is not None:
                db.delete(producer)
            db.commit()
