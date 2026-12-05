"""Carga y validación de etiquetas reales de revisión experta.

El archivo de etiquetas reales, cuando existe, es:

    backend/ml_artifacts/real_labels.csv

Columnas obligatorias: ``plot_id,inconsistencia``. La columna objetivo admite
0/1, ``True``/``False`` o las etiquetas ``consistente``/``inconsistente``.
No se genera ninguna etiqueta en este módulo: si el archivo no existe, el
llamador decide explícitamente si usa el generador demostrativo de ``train.py``.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from app.core.config import settings

TARGET = "inconsistencia"
REAL_LABELS_PATH: Path = settings.ml_dir / "real_labels.csv"
REQUIRED_COLUMNS: tuple[str, ...] = ("plot_id", TARGET)

_TRUE_VALUES = {"1", "1.0", "true", "si", "sí", "inconsistente", "inconsistency"}
_FALSE_VALUES = {"0", "0.0", "false", "no", "consistente", "consistent"}


def _plot_ids_as_int(values: pd.Series) -> pd.Series:
    numeric = pd.to_numeric(values, errors="coerce")
    if numeric.isna().any():
        raise ValueError("plot_id contiene valores vacíos o no numéricos")
    rounded = numeric.round()
    if not np.isclose(numeric.to_numpy(dtype=float), rounded.to_numpy(dtype=float)).all():
        raise ValueError("plot_id contiene valores no enteros")
    return rounded.astype("int64")


def _target_as_binary(values: pd.Series) -> pd.Series:
    if pd.api.types.is_bool_dtype(values):
        return values.astype(int)

    numeric = pd.to_numeric(values, errors="coerce")
    if numeric.notna().all():
        unique = {round(float(v), 6) for v in numeric.unique()}
        if unique <= {0.0, 1.0}:
            return numeric.round().astype(int)

    text = values.astype(str).str.strip().str.lower()
    mapping = {value: 1 for value in _TRUE_VALUES}
    mapping.update({value: 0 for value in _FALSE_VALUES})
    mapped = text.map(mapping)
    if mapped.isna().any():
        invalid = sorted(set(text[mapped.isna()].tolist()))[:5]
        raise ValueError(
            "inconsistencia debe ser 0/1, verdadero/falso o consistente/inconsistente; "
            f"valores no reconocidos: {invalid}"
        )
    return mapped.astype(int)


def read_real_labels(path: Path | str | None = None) -> pd.DataFrame | None:
    """Lee el CSV de etiquetas expertas. Devuelve ``None`` si no existe.

    Levanta ``ValueError`` si el archivo existe pero no es válido: nunca se
    debe caer silenciosamente a etiquetas sintéticas ante un archivo corrupto.
    """
    target_path = Path(path) if path is not None else REAL_LABELS_PATH
    if not target_path.exists():
        return None

    raw = pd.read_csv(target_path)
    raw.columns = [str(column).strip() for column in raw.columns]
    missing = [column for column in REQUIRED_COLUMNS if column not in raw.columns]
    if missing:
        raise ValueError(f"real_labels.csv falta columna(s) obligatoria(s): {missing}")

    labels = raw.copy()
    labels["plot_id"] = _plot_ids_as_int(labels["plot_id"])
    labels[TARGET] = _target_as_binary(labels[TARGET])

    if labels["plot_id"].duplicated().any():
        repeated = sorted(labels.loc[labels["plot_id"].duplicated(), "plot_id"].unique().tolist())[:5]
        raise ValueError(f"real_labels.csv tiene plot_id duplicados: {repeated}")

    if labels[TARGET].nunique() != 2:
        raise ValueError(
            "real_labels.csv debe contener ambas clases (0 y 1) para permitir "
            "partición estratificada y métricas de clasificación"
        )
    return labels


def align_real_labels(frame: pd.DataFrame, labels: pd.DataFrame) -> pd.DataFrame:
    """Alinea las etiquetas expertas al orden de ``frame`` sin inventar valores."""
    if "plot_id" not in frame.columns:
        raise ValueError("El frame de características no contiene plot_id")

    frame_ids = _plot_ids_as_int(frame["plot_id"])
    if frame_ids.duplicated().any():
        raise ValueError("El frame de características contiene plot_id duplicados")

    label_ids = labels["plot_id"]
    missing = sorted(set(frame_ids) - set(label_ids))
    unexpected = sorted(set(label_ids) - set(frame_ids))
    if missing or unexpected:
        raise ValueError(
            "Cobertura incompleta de etiquetas reales: "
            f"{len(missing)} lote(s) sin etiquetar (ej. {missing[:5]}), "
            f"{len(unexpected)} etiqueta(s) de lotes ausentes en el dataset (ej. {unexpected[:5]})"
        )

    aligned = labels.set_index("plot_id").reindex(frame_ids.to_numpy()).reset_index(drop=True)
    aligned["plot_id"] = frame_ids.to_numpy()
    aligned[TARGET] = aligned[TARGET].astype(int)
    return aligned


def load_real_labels(frame: pd.DataFrame, path: Path | str | None = None) -> pd.DataFrame | None:
    """Carga y alinea etiquetas reales; ``None`` si aún no existen."""
    labels = read_real_labels(path)
    if labels is None:
        return None
    return align_real_labels(frame, labels)


def label_source_status(frame: pd.DataFrame | None = None, path: Path | str | None = None) -> dict[str, Any]:
    """Estado no destructivo del origen de etiquetas, apto para endpoints de lectura."""
    target_path = Path(path) if path is not None else REAL_LABELS_PATH
    status: dict[str, Any] = {
        "path": str(target_path),
        "available": False,
        "rows": 0,
        "covered_plots": 0,
        "missing_labels": None,
        "unexpected_plots": None,
        "coverage_complete": None,
        "classes": None,
        "note": "No existe archivo de etiquetas reales; la etiqueta de entrenamiento es demostrativa.",
    }
    try:
        labels = read_real_labels(target_path)
    except Exception as exc:  # noqa: BLE001 - el endpoint debe reportar el error, no ocultarlo
        status["error"] = str(exc)
        status["note"] = f"Archivo de etiquetas reales presente pero inválido: {exc}"
        return status

    if labels is None:
        return status

    status.update(
        {
            "available": True,
            "rows": int(len(labels)),
            "classes": {
                "negativos": int((labels[TARGET] == 0).sum()),
                "positivos": int((labels[TARGET] == 1).sum()),
            },
            "note": (
                f"Etiquetas de revisión experta cargadas desde {target_path.name}; "
                "el dataset activo debe validarse antes de citar métricas como científicas."
            ),
        }
    )
    if frame is None or "plot_id" not in frame.columns:
        return status

    try:
        frame_ids = _plot_ids_as_int(frame["plot_id"])
        label_ids = set(labels["plot_id"].tolist())
        frame_set = set(frame_ids.tolist())
        missing = sorted(frame_set - label_ids)
        unexpected = sorted(label_ids - frame_set)
        status.update(
            {
                "covered_plots": int(len(frame_set & label_ids)),
                "missing_labels": len(missing),
                "unexpected_plots": len(unexpected),
                "coverage_complete": not missing and not unexpected,
            }
        )
        if missing or unexpected:
            status["note"] = (
                f"Etiquetas reales presentes pero con cobertura incompleta: "
                f"{len(missing)} lote(s) sin etiquetar y {len(unexpected)} etiqueta(s) huérfana(s)."
            )
    except Exception as exc:  # noqa: BLE001 - se reporta, no se corrige automáticamente
        status["error"] = str(exc)
        status["note"] = f"Etiquetas reales presentes pero no alineables con el dataset: {exc}"
    return status
