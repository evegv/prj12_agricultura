"""Sincroniza las tablas de métricas de la documentación con el modelo entrenado.

Uso: python tools/sync_docs_metrics.py
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

META = ROOT / "backend" / "ml_artifacts" / "active_meta.json"
README = ROOT / "README.md"
TECH = ROOT / "docs" / "DOCUMENTACION_TECNICA.md"

meta = json.loads(META.read_text(encoding="utf-8"))
models = sorted(meta["models"], key=lambda item: -item["selection_score"])


def replace_table(text: str, header_prefix: str, rows: list[str]) -> str:
    lines = text.split("\n")
    for index, line in enumerate(lines):
        if line.startswith(header_prefix):
            end = index + 1
            while end < len(lines) and lines[end].startswith("|"):
                end += 1
            return "\n".join(lines[: index + 1] + rows + lines[end:])
    raise SystemExit(f"no se encontró la tabla que empieza con: {header_prefix}")


name_overrides = {"Híbrido XGBoost + geoespacial": "**Híbrido XGBoost + geoespacial**"}

readme_rows = [
    "|---|---|---|---|---|---|",
]
for model in models:
    m = model["metrics"]
    name = name_overrides.get(model["name"], model["name"]) if model["is_selected"] else model["name"]
    score = f"**{model['selection_score']:.4f} (seleccionado)**" if model["is_selected"] else f"{model['selection_score']:.4f}"
    readme_rows.append(
        f"| {name} | {model['family']} | {m['f1']:.3f} | {m['roc_auc']:.3f} | "
        f"{model['cv_f1_mean']:.3f} ± {model['cv_f1_std']:.3f} | {score} |"
    )

tech_rows = ["|---|---|---|---|---|---|---|---|---|---|"]
for model in models:
    m = model["metrics"]
    tech_rows.append(
        f"| {model['name']} | {m['accuracy']:.3f} | {m['precision']:.3f} | {m['recall']:.3f} | "
        f"{m['specificity']:.3f} | {m['f1']:.3f} | {m['roc_auc']:.3f} | "
        f"{model['cv_f1_mean']:.3f} ± {model['cv_f1_std']:.3f} | {model['seconds']:.1f} s | "
        f"{model['selection_score']:.4f} |"
    )

text = README.read_text(encoding="utf-8")
text = replace_table(text, "| Modelo | Familia | F1 |", readme_rows)
text = text.replace("con 171 lotes, 27 variables y 76 positivos", f"con {meta['dataset']['rows']} lotes, {meta['dataset']['features']} variables y {meta['dataset']['class_balance']['positivos']} positivos")
README.write_text(text, encoding="utf-8")

tech = TECH.read_text(encoding="utf-8")
tech = replace_table(tech, "| Modelo | Acc | Prec | Recall | Espec | F1 | AUC | F1 CV | Tiempo | Índice |", tech_rows)
friedman = meta["selection"]["friedman_p_value"]
mcnemar = meta["selection"]["mcnemar_top2"]
tech = tech.replace(
    "- **Friedman** sobre F1 de las cinco particiones: p = 0.00177 (diferencias significativas).",
    f"- **Friedman** sobre F1 de las cinco particiones: p = {friedman}.",
)
tech = tech.replace(
    "- **McNemar** exacto entre los dos mejores: b = 1, c = 1, p = 1.0 → sin evidencia de\n  diferencia en el conjunto de prueba.",
    f"- **McNemar** exacto entre los dos mejores: b = {mcnemar['b']}, c = {mcnemar['c']}, "
    f"p = {mcnemar['p_value']} → sin evidencia de diferencia en el conjunto de prueba.",
)
TECH.write_text(tech, encoding="utf-8")

print("Documentación sincronizada con el modelo activo:", meta["selected"])
for model in models:
    print(f"  {model['name']:<32} F1={model['metrics']['f1']:.3f} AUC={model['metrics']['roc_auc']:.3f} score={model['selection_score']:.4f}")
