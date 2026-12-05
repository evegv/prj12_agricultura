"""Genera la figura del análisis geoespacial y la registra en el modelo activo.

Permite añadir la figura a un entrenamiento ya realizado sin reentrenar.

Uso: python tools/make_geo_figure.py
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

from app.core.db import SessionLocal
from app.ml.train import figure_geo

ROOT = Path(__file__).resolve().parent.parent

ML_DIR = ROOT / "backend" / "ml_artifacts"

with SessionLocal() as db:
    figure = figure_geo(db)

if not figure:
    raise SystemExit("No hay lotes con evaluación de riesgo para graficar")

for name in ("active_meta.json", "registry.json"):
    path = ML_DIR / name
    meta = json.loads(path.read_text(encoding="utf-8"))
    figures = [item for item in meta.get("figures", []) if item.get("id") != figure["id"]]
    figures.append(figure)
    meta["figures"] = figures
    path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{name}: {len(figures)} figuras")

print("Figura:", figure["png"])
