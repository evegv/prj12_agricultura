"""Genera el DDL de referencia a partir de los modelos ORM.

Uso:
    python tools/generate_ddl.py            # esquema completo -> 001_schema.sql
    python tools/generate_ddl.py image      # solo tablas image* -> 003_fase1_images.sql

El segundo modo sirve para entregar la migración incremental de la Fase 1 sin
duplicar el resto del esquema.
"""
import sys
from pathlib import Path

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

from app.core.db import Base
from app import models  # noqa: F401  (registra las tablas en el metadata)

ROOT = Path(__file__).resolve().parent.parent

prefix = sys.argv[1] if len(sys.argv) > 1 else ""
if prefix == "ml":
    OUT = ROOT / "backend" / "db" / "migrations" / "004_fase2_ml.sql"
    title = "SYMOS · Fase 2 · tablas del módulo de entrenamiento (PostgreSQL 16)"
    header = (
        "Migración incremental de la Fase 2: catálogo de modelos, experimentos,\n"
        "-- configuraciones, trials, folds, métricas, checkpoints, explicaciones y recursos."
    )
elif prefix == "eval":
    OUT = ROOT / "backend" / "db" / "migrations" / "005_fase3_eval.sql"
    title = "SYMOS · Fase 3 · tablas del módulo de evaluación (PostgreSQL 16)"
    header = (
        "Migración incremental de la Fase 3: evaluaciones, modelos evaluados, predicciones\n"
        "-- congeladas, métricas, clases, matrices, curvas, pruebas, comparaciones, intervalos,\n"
        "-- explicaciones, modelos seleccionados y reportes."
    )
elif prefix == "opt":
    OUT = ROOT / "backend" / "db" / "migrations" / "009_fase7_optuna.sql"
    title = "SYMOS · Fase 7 · tablas del módulo Optuna UI (PostgreSQL 16)"
    header = (
        "Migración incremental de la Fase 7: objetivos autorizados, estudios, espacio de búsqueda,\n"
        "-- ejecuciones, anotaciones de trials, eventos y exportaciones.\n"
        "-- Las tablas propias de Optuna se crean en el esquema `optuna` mediante RDBStorage."
    )
elif prefix == "inf":
    OUT = ROOT / "backend" / "db" / "migrations" / "008_fase6_inference.sql"
    title = "SYMOS · Fase 6 · tablas del módulo de inferencia (PostgreSQL 16)"
    header = (
        "Migración incremental de la Fase 6: modelos y versiones de inferencia, inferencias,\n"
        "-- predicciones y probabilidades, niveles y criterios de severidad, puntuaciones,\n"
        "-- incertidumbre, OOD, explicaciones, mapas, máscaras, robustez, validaciones,\n"
        "-- recomendaciones e historial."
    )
elif prefix == "rpt":
    OUT = ROOT / "backend" / "db" / "migrations" / "007_fase5_reports.sql"
    title = "SYMOS · Fase 5 · tablas del modulo de reportes (PostgreSQL 16)"
    header = (
        "Migracion incremental de la Fase 5: plantillas, configuraciones, reportes, secciones,\n"
        "-- tablas y figuras de informe, interpretaciones, archivos generados, versiones,\n"
        "-- historial de exportaciones y usuarios vinculados."
    )
elif prefix == "xai":
    OUT = ROOT / "backend" / "db" / "migrations" / "006_fase4_xai.sql"
    title = "SYMOS · Fase 4 · tablas del módulo de explicabilidad (PostgreSQL 16)"
    header = (
        "Migración incremental de la Fase 4: configuraciones de explicación, explicaciones,\n"
        "-- mapas Grad-CAM++, mapas de atención y sus capas/cabezas, máscaras de referencia,\n"
        "-- de atribución y de predicción, métricas de calidad, comparaciones, reportes e historial."
    )
elif prefix:
    OUT = ROOT / "backend" / "db" / "migrations" / f"003_fase1_{prefix}s.sql"
    title = f"SYMOS · Fase 1 · tablas {prefix}* (PostgreSQL 16)"
    header = (
        "Migración incremental de la Fase 1 (gestión, exploración y validación de\n"
        "-- datasets de imágenes). Se puede aplicar sobre una base ya existente."
    )
else:
    OUT = ROOT / "backend" / "db" / "migrations" / "001_schema.sql"
    title = "SYMOS · Esquema relacional inicial (PostgreSQL 16)"
    header = "Generado automáticamente desde app/models.py con SQLAlchemy."

lines = [
    "-- ===========================================================================",
    f"-- {title}",
    f"-- {header}",
    "-- Recrear el esquema:  python -m app.seed_demo  (crea tablas si no existen)",
    f"-- Aplicar manualmente: psql -U symos -d symos -f {OUT.name}",
    "-- ===========================================================================",
    "",
    "BEGIN;",
    "",
]
tables = [
    table for table in Base.metadata.sorted_tables if not prefix or table.name.startswith(prefix)
]
if not tables:
    raise SystemExit(f"No hay tablas que empiecen por «{prefix}»")
for table in tables:
    ddl = str(CreateTable(table).compile(dialect=postgresql.dialect())).strip()
    lines.append(f"-- Tabla: {table.name}")
    lines.append(ddl + ";")
    for index in table.indexes:
        lines.append(str(CreateIndex(index).compile(dialect=postgresql.dialect())).strip() + ";")
    lines.append("")

lines.append("COMMIT;")
lines.append("")

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text("\n".join(lines), encoding="utf-8")
print(f"DDL escrito en {OUT} ({len(lines)} líneas, {len(tables)} tablas)")
