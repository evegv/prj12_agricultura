"""Motor estadístico de la Fase 3.

Implementa las pruebas que exige el prompt y, sobre todo, **declara sus límites**: con
cinco folds externos de una validación anidada las observaciones no son independientes,
la potencia es baja y el mínimo p alcanzable en una prueba de rangos pareada es 0,0625,
por encima de α = 0,05. El módulo lo dice explícitamente en cada resultado.
"""
from __future__ import annotations

from itertools import combinations
from typing import Callable, Sequence

import numpy as np
from scipy import stats

#: Mínimo p alcanzable (dos colas) en una prueba de rangos con n pares sin empates.
def minimal_wilcoxon_p(n: int) -> float:
    return float(2 / (2 ** n)) if n <= 20 else 0.0


def adjust_pvalues(pvalues: Sequence[float], method: str = "holm") -> list[float]:
    """Ajuste por comparaciones múltiples: holm, bonferroni o benjamini-hochberg."""
    values = [1.0 if value is None or np.isnan(value) else float(value) for value in pvalues]
    m = len(values)
    if m == 0:
        return []
    method = method.lower()
    if method in {"bonferroni", "bonf"}:
        return [min(1.0, value * m) for value in values]
    if method in {"benjamini-hochberg", "bh", "fdr"}:
        order = np.argsort(values)
        adjusted = np.empty(m)
        previous = 1.0
        for rank, index in enumerate(order[::-1], start=1):
            position = m - rank + 1
            candidate = values[index] * m / position
            previous = min(previous, candidate)
            adjusted[index] = min(1.0, previous)
        return [float(value) for value in adjusted]
    # Holm por defecto
    order = np.argsort(values)
    adjusted = np.empty(m)
    running = 0.0
    for position, index in enumerate(order):
        candidate = (m - position) * values[index]
        running = max(running, candidate)
        adjusted[index] = min(1.0, running)
    return [float(value) for value in adjusted]


def shapiro_test(differences: Sequence[float]) -> dict:
    values = np.asarray([value for value in differences if value is not None], dtype=float)
    if len(values) < 3:
        return {
            "test": "Shapiro-Wilk",
            "statistic": None,
            "p_value": None,
            "decision": "no aplicable",
            "interpretation": "Se necesitan al menos tres diferencias para evaluar la normalidad.",
        }
    if np.allclose(values, values[0]):
        return {
            "test": "Shapiro-Wilk",
            "statistic": 1.0,
            "p_value": None,
            "decision": "no aplicable",
            "interpretation": "Todas las diferencias son iguales: la prueba no está definida.",
        }
    statistic, p_value = stats.shapiro(values)
    return {
        "test": "Shapiro-Wilk",
        "statistic": round(float(statistic), 4),
        "p_value": round(float(p_value), 4),
        "n": int(len(values)),
        "decision": "no se rechaza la normalidad" if p_value >= 0.05 else "se rechaza la normalidad",
        "interpretation": (
            f"W = {statistic:.4f}, p = {p_value:.4f} con n = {len(values)}. "
            + (
                "No hay evidencia para rechazar la normalidad de las diferencias, pero con cinco "
                "observaciones la potencia de esta prueba es muy baja: no debe usarse como "
                "justificación única para elegir una prueba paramétrica."
                if p_value >= 0.05
                else "Se rechaza la normalidad de las diferencias; conviene usar pruebas de rangos. "
                "Aun así, con cinco observaciones la decisión es frágil."
            )
        ),
    }


def friedman_test(groups: Sequence[Sequence[float]]) -> dict:
    """Friedman para k modelos evaluados sobre los mismos n folds."""
    arrays = [np.asarray([value for value in group if value is not None], dtype=float) for group in groups]
    k = len(arrays)
    n = min(len(array) for array in arrays) if arrays else 0
    if k < 3:
        return {
            "test": "Friedman",
            "applicable": False,
            "reason": "Se requieren al menos tres modelos para aplicar Friedman; con dos use Wilcoxon pareado o McNemar.",
        }
    if n < 2:
        return {"test": "Friedman", "applicable": False, "reason": "Se necesitan al menos dos folds completos."}
    arrays = [array[:n] for array in arrays]
    statistic, p_value = stats.friedmanchisquare(*arrays)
    kendall = statistic / (n * (k - 1)) if n and k > 1 else None
    return {
        "test": "Friedman",
        "applicable": True,
        "statistic": round(float(statistic), 4),
        "p_value": round(float(p_value), 4),
        "df": k - 1,
        "n_folds": n,
        "k_models": k,
        "kendall_w": round(float(kendall), 4) if kendall is not None else None,
        "decision": "se rechaza H0" if p_value < 0.05 else "no se rechaza H0",
        "interpretation": (
            f"χ² = {statistic:.4f}, gl = {k - 1}, p = {p_value:.4f} (n = {n} folds, k = {k} modelos). "
            + (
                "Hay evidencia de diferencias globales entre modelos; es necesario el análisis post hoc "
                "para identificar qué pares difieren."
                if p_value < 0.05
                else "No hay evidencia suficiente de diferencias globales entre modelos."
            )
            + " Advertencia: los conjuntos de entrenamiento de la validación anidada se superponen, "
            "por lo que los folds no son observaciones independientes y la inferencia convencional "
            "es solo orientativa."
        ),
    }


def wilcoxon_paired(a: Sequence[float], b: Sequence[float]) -> dict:
    pairs = [(x, y) for x, y in zip(a, b) if x is not None and y is not None]
    if len(pairs) < 5:
        return {
            "test": "Wilcoxon",
            "applicable": False,
            "reason": "Wilcoxon requiere al menos cinco pares completos para una prueba exacta.",
        }
    x = np.asarray([pair[0] for pair in pairs], dtype=float)
    y = np.asarray([pair[1] for pair in pairs], dtype=float)
    differences = x - y
    if np.allclose(differences, 0):
        return {
            "test": "Wilcoxon",
            "applicable": True,
            "statistic": 0.0,
            "p_value": 1.0,
            "n": len(pairs),
            "median_difference": 0.0,
            "effect_size": 0.0,
            "effect_name": "correlación biserial de rangos",
            "decision": "no se rechaza H0",
            "interpretation": "Las diferencias son nulas en todos los folds: no hay evidencia de diferencia.",
        }
    result = stats.wilcoxon(x, y, zero_method="wilcox", alternative="two-sided", method="auto")
    statistic = float(result.statistic)
    p_value = float(result.pvalue)
    total_ranks = len(pairs) * (len(pairs) + 1) / 2
    rank_biserial = (2 * statistic / total_ranks - 1) if total_ranks else 0.0
    std = differences.std(ddof=1)
    cohen_dz = float(differences.mean() / std) if std else 0.0
    minimum = minimal_wilcoxon_p(len(pairs))
    return {
        "test": "Wilcoxon",
        "applicable": True,
        "statistic": round(statistic, 4),
        "p_value": round(p_value, 6),
        "n": len(pairs),
        "median_difference": round(float(np.median(differences)), 4),
        "mean_difference": round(float(differences.mean()), 4),
        "effect_size": round(float(rank_biserial), 4),
        "effect_name": "correlación biserial de rangos",
        "cohen_dz": round(cohen_dz, 4),
        "min_attainable_p": round(minimum, 4),
        "decision": "se rechaza H0" if p_value < 0.05 else "no se rechaza H0",
        "interpretation": (
            f"W = {statistic:.4f}, p = {p_value:.4f} con n = {len(pairs)} pares; diferencia mediana "
            f"{np.median(differences):+.4f}. "
            + (
                "El p mínimo alcanzable con este número de pares es "
                f"{minimum:.4f}: aun con separación perfecta no se puede rechazar H0 a α = 0,05."
                if minimum >= 0.05
                else ""
            )
            + " La prueba supone pares independientes, supuesto que la validación anidada no cumple "
            "estrictamente."
        ),
    }


def mcnemar_test(correct_a: np.ndarray, correct_b: np.ndarray) -> dict:
    """McNemar sobre las mismas observaciones de evaluación externa."""
    a = np.asarray(correct_a, dtype=bool)
    b = np.asarray(correct_b, dtype=bool)
    n = min(len(a), len(b))
    a, b = a[:n], b[:n]
    both_correct = int(np.sum(a & b))
    a_only = int(np.sum(a & ~b))
    b_only = int(np.sum(~a & b))
    both_wrong = int(np.sum(~a & ~b))
    discordant = a_only + b_only
    if discordant == 0:
        return {
            "test": "McNemar",
            "applicable": True,
            "both_correct": both_correct,
            "a_only": a_only,
            "b_only": b_only,
            "both_wrong": both_wrong,
            "statistic": 0.0,
            "p_value": 1.0,
            "method": "sin discordancias",
            "decision": "no se rechaza H0",
            "interpretation": "Ambos modelos aciertan y fallan en exactamente las mismas imágenes.",
        }
    if discordant < 25:
        p_value = float(stats.binomtest(a_only, discordant, 0.5, alternative="two-sided").pvalue)
        statistic = float(min(a_only, b_only))
        method = "binomial exacta"
    else:
        statistic = (abs(a_only - b_only) - 1) ** 2 / discordant
        p_value = float(stats.chi2.sf(statistic, df=1))
        method = "chi-cuadrado con corrección de continuidad"
    difference = (a_only - b_only) / n if n else 0.0
    return {
        "test": "McNemar",
        "applicable": True,
        "both_correct": both_correct,
        "a_only": a_only,
        "b_only": b_only,
        "both_wrong": both_wrong,
        "n": int(n),
        "statistic": round(float(statistic), 4),
        "p_value": round(float(p_value), 6),
        "method": method,
        "difference_of_proportions": round(float(difference), 4),
        "decision": "se rechaza H0" if p_value < 0.05 else "no se rechaza H0",
        "interpretation": (
            f"Discordancias: {a_only} solo A, {b_only} solo B, sobre {n} predicciones emparejadas "
            f"({method}); p = {p_value:.4f}. "
            + (
                "Hay evidencia de que los clasificadores difieren en su tasa de acierto."
                if p_value < 0.05
                else "No hay evidencia de diferencia en la tasa de acierto entre ambos modelos."
            )
        ),
    }


def nemenyi_posthoc(mean_ranks: dict[str, float], n_folds: int, alpha: float = 0.05) -> dict:
    """Crítica de Nemenyi con la aproximación del rango estudentizado."""
    names = list(mean_ranks)
    k = len(names)
    if k < 3 or n_folds < 2:
        return {"applicable": False, "reason": "Nemenyi requiere al menos tres modelos y dos folds."}
    q_alpha = float(stats.studentized_range.ppf(1 - alpha, k, np.inf)) / np.sqrt(2)
    cd = q_alpha * np.sqrt(k * (k + 1) / (6 * n_folds))
    pairs = []
    for first, second in combinations(names, 2):
        difference = abs(mean_ranks[first] - mean_ranks[second])
        q_value = difference / np.sqrt(k * (k + 1) / (6 * n_folds))
        p_value = float(1 - stats.studentized_range.cdf(q_value * np.sqrt(2), k, np.inf))
        pairs.append(
            {
                "model_a": first,
                "model_b": second,
                "rank_difference": round(float(difference), 4),
                "q": round(float(q_value), 4),
                "p_value": max(0.0, min(1.0, round(p_value, 4))),
                "significant": bool(difference > cd),
            }
        )
    return {
        "applicable": True,
        "critical_difference": round(float(cd), 4),
        "q_alpha": round(q_alpha, 4),
        "alpha": alpha,
        "mean_ranks": {name: round(float(rank), 4) for name, rank in mean_ranks.items()},
        "pairs": pairs,
        "interpretation": (
            f"Diferencia crítica = {cd:.3f} rangos. "
            + (
                "Hay al menos un par con diferencia de rangos superior a la crítica."
                if any(pair["significant"] for pair in pairs)
                else "Ningún par supera la diferencia crítica: no se identifican diferencias post hoc."
            )
        ),
    }


def bootstrap_ci(
    metric_fn: Callable[[np.ndarray], float],
    n: int,
    n_boot: int = 1000,
    alpha: float = 0.05,
    seed: int = 42,
) -> dict:
    """Intervalo de confianza percentil por bootstrap sobre las observaciones externas."""
    rng = np.random.default_rng(seed)
    values = []
    for _ in range(n_boot):
        indices = rng.integers(0, n, n)
        try:
            value = metric_fn(indices)
        except Exception:  # noqa: BLE001 - una réplica inválida se descarta
            continue
        if value is not None and not np.isnan(value):
            values.append(value)
    if not values:
        return {"mean": None, "lower": None, "upper": None, "replicates": 0, "method": "bootstrap percentil"}
    array = np.asarray(values, dtype=float)
    return {
        "mean": round(float(array.mean()), 4),
        "lower": round(float(np.quantile(array, alpha / 2)), 4),
        "upper": round(float(np.quantile(array, 1 - alpha / 2)), 4),
        "replicates": int(len(array)),
        "method": "bootstrap percentil (1000 réplicas, semilla fija)",
    }


def fold_ci(values: Sequence[float], alpha: float = 0.05, seed: int = 42) -> dict:
    """Intervalo de confianza sobre la variabilidad entre folds (n pequeño)."""
    array = np.asarray([value for value in values if value is not None], dtype=float)
    if len(array) == 0:
        return {"mean": None, "lower": None, "upper": None}
    if len(array) == 1:
        return {"mean": round(float(array[0]), 4), "lower": round(float(array[0]), 4), "upper": round(float(array[0]), 4)}
    rng = np.random.default_rng(seed)
    means = [float(rng.choice(array, size=len(array), replace=True).mean()) for _ in range(1000)]
    return {
        "mean": round(float(array.mean()), 4),
        "std": round(float(array.std(ddof=1)), 4),
        "lower": round(float(np.quantile(means, alpha / 2)), 4),
        "upper": round(float(np.quantile(means, 1 - alpha / 2)), 4),
        "n": int(len(array)),
        "method": "bootstrap sobre folds (n pequeño; intervalo orientativo)",
    }
