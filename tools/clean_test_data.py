"""Limpieza de registros creados por las pruebas automatizadas.

Deja el entorno de demostración coherente tras ejecutar las pruebas de humo.
Uso: python tools/clean_test_data.py
"""
from __future__ import annotations

from sqlalchemy import delete, select

from app.core.db import SessionLocal
from app.models import Alert, DatasetSource, Plot, Producer, RiskAssessment, User

TEST_DATASET_PREFIXES = ("prueba-", "x-")
TEST_PRODUCER_PREFIX = "Productor de Prueba"
TEST_PLOT_PREFIX = "LOTE-TEST-"
TEST_USER_PREFIX = "prueba.auto."

with SessionLocal() as db:
    datasets = db.execute(
        select(DatasetSource).where(
            DatasetSource.code.like("prueba-%") | DatasetSource.code.like("x-%")
        )
    ).scalars().all()
    for dataset in datasets:
        print("fuente eliminada:", dataset.code)
        db.delete(dataset)

    users = db.execute(select(User).where(User.email.startswith(TEST_USER_PREFIX))).scalars().all()
    for user in users:
        print("usuario eliminado:", user.email)
        db.delete(user)

    producers = db.execute(
        select(Producer).where(Producer.full_name.startswith(TEST_PRODUCER_PREFIX))
    ).scalars().all()
    for producer in producers:
        print("productor eliminado:", producer.code, producer.full_name)
        db.delete(producer)

    plots = db.execute(select(Plot).where(Plot.code.startswith(TEST_PLOT_PREFIX))).scalars().all()
    for plot in plots:
        print("lote eliminado:", plot.code)
        db.delete(plot)

    db.commit()

    remaining_datasets = db.execute(select(DatasetSource)).scalars().all()
    print("\nfuentes restantes:", len(remaining_datasets))
    for dataset in remaining_datasets:
        print(f"  {dataset.code:<14} {dataset.source_type:<11} incorporada={dataset.is_incorporated}")
