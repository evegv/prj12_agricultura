"""Partición 70/15/15 con aislamiento del conjunto de prueba.

La estrategia se elige de forma explícita y se documenta en el resultado:

1. ``temporal``: cuando hay al menos tres periodos observados; bloques completos
   de tiempo se asignan a entrenamiento, validación y prueba, sin mezclarlos.
2. ``grupo``: cuando hay una entidad repetida (productor, unidad, lote padre...);
   todos los registros de un grupo permanecen en el mismo subconjunto.
3. ``estratificada``: reserva cuando no hay dependencias temporales ni por grupos.

La proporción objetivo es 70/15/15; la proporción efectiva puede diferir cuando
un bloque temporal o un grupo es indivisible. Esa diferencia se registra, no se
oculta. La semilla por defecto es 42.
"""
from __future__ import annotations

import hashlib
from typing import Any

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

TARGET_RATIOS: dict[str, float] = {"train": 0.70, "validation": 0.15, "test": 0.15}
SUBSETS: tuple[str, ...] = ("train", "validation", "test")


def _target_counts(n_rows: int) -> dict[str, int]:
    train = int(round(n_rows * TARGET_RATIOS["train"]))
    validation = int(round(n_rows * TARGET_RATIOS["validation"]))
    test = n_rows - train - validation
    if min(train, validation, test) < 1:
        raise ValueError(
            f"No es posible formar tres subconjuntos no vacíos con {n_rows} filas"
        )
    return {"train": train, "validation": validation, "test": test}


def _hash_key(value: Any, seed: int) -> str:
    return hashlib.sha256(f"{seed}|{value}".encode("utf-8")).hexdigest()


def _class_balance(y: np.ndarray, indices: list[int] | np.ndarray) -> dict[str, int]:
    values = np.asarray(y)[np.asarray(indices, dtype=int)]
    return {
        "negativos": int(np.sum(values == 0)),
        "positivos": int(np.sum(values == 1)),
    }


def _time_ranges(
    frame: pd.DataFrame, indices: dict[str, list[int]], time_col: str | None
) -> dict[str, dict[str, float] | None]:
    if not time_col or time_col not in frame.columns:
        return {}
    values = pd.to_numeric(frame[time_col], errors="coerce").to_numpy(dtype=float)
    ranges: dict[str, dict[str, float] | None] = {}
    for subset in SUBSETS:
        selected = values[np.asarray(indices[subset], dtype=int)]
        selected = selected[~np.isnan(selected)]
        ranges[subset] = (
            {"min": float(selected.min()), "max": float(selected.max())}
            if len(selected)
            else None
        )
    return ranges


def _assert_valid(
    indices: dict[str, list[int]],
    y: np.ndarray,
    groups: np.ndarray | None,
) -> None:
    flat = [int(i) for subset in SUBSETS for i in indices[subset]]
    if len(flat) != len(set(flat)):
        raise ValueError("Las particiones comparten índices: hay fuga de información")
    if set(flat) != set(range(len(y))):
        raise ValueError("Las particiones no cubren todas las observaciones")
    for subset in SUBSETS:
        if not indices[subset]:
            raise ValueError(f"El subconjunto {subset} quedó vacío")
    for subset in ("train", "validation", "test"):
        balance = _class_balance(y, indices[subset])
        if min(balance.values()) < 1:
            raise ValueError(
                f"El subconjunto {subset} no contiene ambas clases; "
                "no es posible entrenar y evaluar con métricas binarias"
            )
    if groups is not None:
        subset_by_row = np.empty(len(y), dtype=object)
        for subset in SUBSETS:
            subset_by_row[np.asarray(indices[subset], dtype=int)] = subset
        table = pd.DataFrame({"group": groups, "subset": subset_by_row})
        leaked = int((table.groupby("group")["subset"].nunique() > 1).sum())
        if leaked:
            raise ValueError(
                f"{leaked} grupo(s) aparecen en más de un subconjunto; "
                "la partición agrupada no es válida"
            )


def _stratified_split(
    y: np.ndarray, seed: int, targets: dict[str, int]
) -> tuple[dict[str, list[int]], str]:
    index = np.arange(len(y))
    train_val, test = train_test_split(
        index, test_size=targets["test"], stratify=y, random_state=seed
    )
    train, validation = train_test_split(
        train_val,
        test_size=targets["validation"],
        stratify=y[train_val],
        random_state=seed,
    )
    reason = (
        "Sin dependencias temporales ni por grupos detectadas: se aplica "
        "reserva estratificada en dos etapas con semilla "
        f"{seed} (70/15/15 objetivo)."
    )
    return (
        {
            "train": [int(i) for i in train],
            "validation": [int(i) for i in validation],
            "test": [int(i) for i in test],
        },
        reason,
    )


def _temporal_split(
    frame: pd.DataFrame,
    y: np.ndarray,
    time_col: str,
    seed: int,
    targets: dict[str, int],
) -> tuple[dict[str, list[int]], str] | None:
    values = pd.to_numeric(frame[time_col], errors="coerce")
    if values.isna().any():
        return None
    counts = values.value_counts().sort_index()
    if len(counts) < 3:
        return None

    remaining = dict(targets)
    period_subset: dict[float, str] = {}
    for period, n_period in counts.items():
        n_period = int(n_period)
        chosen = next(
            (subset for subset in SUBSETS if n_period <= remaining[subset]),
            max(SUBSETS, key=lambda subset: remaining[subset]),
        )
        period_subset[float(period)] = chosen
        remaining[chosen] -= n_period

    mask = values.map(period_subset)
    indices = {
        subset: np.flatnonzero(mask.to_numpy() == subset).tolist()
        for subset in SUBSETS
    }
    reason = (
        f"Partición cronológica por {time_col}: {len(counts)} periodos completos "
        "asignados en orden temporal; la prueba usa los periodos más recientes. "
        "La semilla no interviene en el orden temporal "
        f"(semilla de referencia {seed} documentada para otras etapas)."
    )
    return {subset: [int(i) for i in idx] for subset, idx in indices.items()}, reason


def _group_split(
    frame: pd.DataFrame,
    y: np.ndarray,
    group_col: str,
    seed: int,
    targets: dict[str, int],
) -> tuple[dict[str, list[int]], str] | None:
    groups = frame[group_col].astype(str).to_numpy()
    unique = list(pd.unique(groups))
    if len(unique) < 3:
        return None

    stats = []
    for group in unique:
        idx = np.flatnonzero(groups == group)
        stats.append((group, float(np.mean(y[idx] == 1)), len(idx)))
    # Orden determinista por tasa positiva y hash estable: distribuye la clase
    # positiva entre subconjuntos sin sacar grupos completos de su bloque.
    stats.sort(key=lambda item: (-item[1], _hash_key(item[0], seed)))

    n_groups = len(stats)
    group_counts = {
        "train": int(round(n_groups * TARGET_RATIOS["train"])),
        "validation": int(round(n_groups * TARGET_RATIOS["validation"])),
    }
    group_counts["test"] = n_groups - group_counts["train"] - group_counts["validation"]
    sequence = (
        ["train"] * group_counts["train"]
        + ["validation"] * group_counts["validation"]
        + ["test"] * group_counts["test"]
    )
    rng = np.random.default_rng(seed)
    rng.shuffle(sequence)

    subset_by_group = {group: subset for (group, _, _), subset in zip(stats, sequence)}
    assigned = np.array([subset_by_group[group] for group in groups], dtype=object)
    indices = {
        subset: np.flatnonzero(assigned == subset).tolist() for subset in SUBSETS
    }
    reason = (
        f"Partición agrupada por {group_col}: cada entidad permanece entera en un "
        f"subconjunto; {n_groups} grupos ordenados por tasa positiva y asignados "
        f"con semilla {seed}."
    )
    return {subset: [int(i) for i in idx] for subset, idx in indices.items()}, reason


def partition_70_15_15(
    frame: pd.DataFrame,
    labels: pd.DataFrame,
    *,
    target: str = "inconsistencia",
    group_col: str | None = None,
    time_col: str | None = None,
    seed: int = 42,
) -> dict[str, Any]:
    """Genera, valida y documenta la partición 70/15/15."""
    n_rows = len(frame)
    if not n_rows:
        raise ValueError("No hay filas para particionar")
    targets = _target_counts(n_rows)
    y = np.asarray(labels[target].to_numpy(), dtype=int)
    reasons: list[str] = []

    indices: dict[str, list[int]] | None = None
    strategy: str | None = None
    groups = None

    if time_col and time_col in frame.columns:
        groups = (
            frame[group_col].astype(str).to_numpy()
            if group_col and group_col in frame.columns
            else None
        )
        candidate = _temporal_split(frame, y, time_col, seed, targets)
        if candidate is not None:
            candidate_indices, candidate_reason = candidate
            try:
                _assert_valid(candidate_indices, y, groups)
                indices, strategy = candidate_indices, "temporal"
                reasons.append(candidate_reason)
            except ValueError as exc:
                reasons.append(
                    f"Partición temporal descartada: {exc}. Se aplica estrategia alternativa."
                )

    if indices is None and group_col and group_col in frame.columns:
        groups = frame[group_col].astype(str).to_numpy()
        candidate = _group_split(frame, y, group_col, seed, targets)
        if candidate is not None:
            indices, group_reason = candidate
            strategy = "grupo"
            reasons.append(group_reason)

    if indices is None:
        groups = (
            frame[group_col].astype(str).to_numpy()
            if group_col and group_col in frame.columns
            else None
        )
        indices, reason = _stratified_split(y, seed, targets)
        strategy = "estratificada"
        reasons.append(reason)

    indices = {subset: [int(i) for i in idx] for subset, idx in indices.items()}
    _assert_valid(indices, y, groups)

    effective = {
        subset: round(len(indices[subset]) / n_rows, 4) for subset in SUBSETS
    }
    balance = {
        subset: _class_balance(y, indices[subset]) for subset in SUBSETS
    }
    return {
        "strategy": strategy,
        "reason": " ".join(reasons),
        "seed": seed,
        "target_ratios": dict(TARGET_RATIOS),
        "effective_ratios": effective,
        "rows": {subset: len(indices[subset]) for subset in SUBSETS},
        "class_balance": balance,
        "indices": indices,
        "plot_ids": {
            subset: [
                int(value)
                for value in frame.iloc[indices[subset]]["plot_id"].tolist()
            ]
            for subset in SUBSETS
        },
        "time_ranges": _time_ranges(frame, indices, time_col),
        "group_column": group_col if group_col in frame.columns else None,
        "time_column": time_col if time_col in frame.columns else None,
        "test_isolated": True,
    }
