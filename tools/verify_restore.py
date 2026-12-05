"""Verifica que el respaldo restaurado contenga los datos esperados."""
from __future__ import annotations

import psycopg

TABLES = [
    "users", "roles", "permissions", "producers", "farm_units", "plots",
    "chain_events", "documents", "risk_assessments", "alerts", "audit_logs",
    "model_registry", "reports", "dataset_sources", "protected_areas", "forest_loss_records",
]

with psycopg.connect(host="127.0.0.1", user="symos", password="symos", dbname="symos_restore_test") as conn:
    with conn.cursor() as cur:
        cur.execute("select count(*) from information_schema.tables where table_schema = 'public'")
        print("tablas restauradas:", cur.fetchone()[0])
        total = 0
        for table in TABLES:
            cur.execute(f"select count(*) from {table}")  # nombres fijos, sin entrada externa
            count = cur.fetchone()[0]
            total += count
            print(f"  {table:>20}: {count}")
        print("registros totales:", total)
        cur.execute("select count(*) from audit_logs where record_hash is null")
        print("registros de auditoría sin hash:", cur.fetchone()[0])
