"""Análisis estadístico descriptivo, interpretabilidad y explicabilidad (Módulo 05).

Todo lo que se muestra proviene de un DataFrame construido con los registros reales
de la base. Las interpretaciones en lenguaje natural se generan a partir de los
mismos números que se publican en las tablas y gráficos: no hay texto inventado ni
conclusiones causales.

Salidas:
* ``descriptive``      estadística descriptiva de variables numéricas;
* ``tables``           las diez tablas que exige el prompt;
* ``charts``           datos listos para Recharts (barras, pastel, histograma, caja,
                       dispersión, línea, mapa de calor y matriz grupo × categoría);
* ``interpretations``  lectura automática de cada tabla y gráfico;
* ``explainability``   fórmulas, variables, exclusiones y limitaciones.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models_images import (
    REQUIRED_METADATA_FIELDS,
    Image,
    ImageCategory,
    ImageDataset,
    ImageGroup,
    ImageMetadata,
)

FIELD_LABELS: dict[str, str] = {
    "width": "Ancho (px)",
    "height": "Alto (px)",
    "size_kb": "Peso del archivo (KB)",
    "megapixels": "Resolución (megapíxeles)",
    "aspect_ratio": "Relación de aspecto",
    "completeness": "Completitud de metadatos (%)",
    "brightness": "Brillo medio (0–255)",
    "contrast": "Contraste (desv. estándar de gris)",
    "entropy": "Entropía (bits)",
    "sharpness": "Nitidez (varianza del laplaciano)",
    "day_of_year": "Día del año de captura",
}

FIELD_UNITS: dict[str, str] = {
    "width": "px",
    "height": "px",
    "size_kb": "KB",
    "megapixels": "MP",
    "aspect_ratio": "ratio",
    "completeness": "%",
    "brightness": "nivel 0–255",
    "contrast": "nivel 0–255",
    "entropy": "bits",
    "sharpness": "adimensional",
    "day_of_year": "día",
}


# ---------------------------------------------------------------------------
# Construcción del marco de datos
# ---------------------------------------------------------------------------
def build_frame(db: Session, dataset: ImageDataset) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Devuelve un DataFrame con una fila por imagen y las notas de construcción."""
    images = (
        db.execute(select(Image).where(Image.dataset_id == dataset.id).order_by(Image.uid))
        .scalars()
        .all()
    )
    categories = {c.id: c for c in db.execute(
        select(ImageCategory).where(ImageCategory.dataset_id == dataset.id)
    ).scalars()}
    groups = {g.id: g for g in db.execute(
        select(ImageGroup).where(ImageGroup.dataset_id == dataset.id)
    ).scalars()}
    metadata_rows = {m.image_id: m for m in db.execute(
        select(ImageMetadata).join(Image, Image.id == ImageMetadata.image_id).where(
            Image.dataset_id == dataset.id
        )
    ).scalars()}

    records: list[dict[str, Any]] = []
    for image in images:
        meta = metadata_rows.get(image.id)
        metrics = image.visual_metrics or {}
        capture = meta.capture_date if meta else None
        records.append(
            {
                "uid": image.uid,
                "filename": image.filename,
                "format": image.format,
                "width": image.width,
                "height": image.height,
                "size_bytes": image.size_bytes,
                "size_kb": round(image.size_bytes / 1024, 2),
                "megapixels": round((image.width * image.height) / 1_000_000, 3),
                "aspect_ratio": round(image.width / image.height, 3) if image.height else np.nan,
                "validation_status": image.validation_status,
                "is_duplicate": image.is_duplicate,
                "category": (
                    categories[meta.category_id].name
                    if meta and meta.category_id in categories
                    else "Sin categoría"
                ),
                "group": (
                    groups[meta.group_id].name
                    if meta and meta.group_id in groups
                    else "Sin grupo"
                ),
                "source": (meta.source if meta and meta.source else "Sin fuente"),
                "label": (meta.label if meta and meta.label else ""),
                "territory": (meta.territory if meta and meta.territory else ""),
                "capture_date": capture,
                "capture_month": capture.strftime("%Y-%m") if isinstance(capture, date) else None,
                "day_of_year": capture.timetuple().tm_yday if isinstance(capture, date) else np.nan,
                "has_coordinates": bool(meta and meta.latitude is not None and meta.longitude is not None),
                "latitude": meta.latitude if meta else np.nan,
                "longitude": meta.longitude if meta else np.nan,
                "completeness": round((meta.completeness if meta else 0.0) * 100, 2),
                "missing_fields": len(meta.missing_fields) if meta else len(REQUIRED_METADATA_FIELDS),
                "brightness": metrics.get("brightness", np.nan),
                "contrast": metrics.get("contrast", np.nan),
                "entropy": metrics.get("entropy", np.nan),
                "sharpness": metrics.get("sharpness", np.nan),
            }
        )
    frame = pd.DataFrame(records)
    notes = {
        "rows": int(len(frame)),
        "columns": int(len(frame.columns)) if len(frame) else 0,
        "source": "PostgreSQL · tablas images e image_metadata",
        "dataset": {"id": dataset.id, "code": dataset.code, "name": dataset.name},
        "source_type": dataset.source_type,
        "warnings": [],
    }
    if frame.empty:
        notes["warnings"].append("El dataset no tiene registros: las tablas y gráficos estarán vacíos.")
    if dataset.source_type != "real":
        notes["warnings"].append(
            f"El dataset está marcado como «{dataset.source_type}»: los resultados son "
            "demostrativos y no describen explotaciones reales."
        )
    return frame, notes


# ---------------------------------------------------------------------------
# Estadística descriptiva
# ---------------------------------------------------------------------------
def descriptive(frame: pd.DataFrame) -> list[dict[str, Any]]:
    """Estadística descriptiva de las variables numéricas pertinentes."""
    rows: list[dict[str, Any]] = []
    for field, label in FIELD_LABELS.items():
        if field not in frame.columns:
            continue
        series = pd.to_numeric(frame[field], errors="coerce").dropna()
        if series.empty:
            continue
        mode_series = series.mode()
        rows.append(
            {
                "field": field,
                "label": label,
                "unit": FIELD_UNITS.get(field, ""),
                "n": int(series.count()),
                "nulls": int(frame[field].isna().sum()),
                "mean": round(float(series.mean()), 3),
                "median": round(float(series.median()), 3),
                "mode": round(float(mode_series.iloc[0]), 3) if not mode_series.empty else None,
                "min": round(float(series.min()), 3),
                "max": round(float(series.max()), 3),
                "std": round(float(series.std(ddof=1)), 3) if len(series) > 1 else 0.0,
                "variance": round(float(series.var(ddof=1)), 3) if len(series) > 1 else 0.0,
                "q1": round(float(series.quantile(0.25)), 3),
                "q2": round(float(series.quantile(0.50)), 3),
                "q3": round(float(series.quantile(0.75)), 3),
                "iqr": round(float(series.quantile(0.75) - series.quantile(0.25)), 3),
                "outliers": int(_outliers(series).size),
            }
        )
    return rows


def _outliers(series: pd.Series) -> np.ndarray:
    q1, q3 = series.quantile(0.25), series.quantile(0.75)
    iqr = q3 - q1
    if iqr == 0:
        return np.array([])
    lower, upper = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    values = series.to_numpy()
    return values[(values < lower) | (values > upper)]


def _distribution(series: pd.Series, label: str) -> dict[str, Any]:
    counts = series.fillna("Sin dato").value_counts(dropna=False)
    total = int(counts.sum())
    return {
        "label": label,
        "total": total,
        "rows": [
            {
                "value": str(index),
                "count": int(value),
                "percent": round(100 * int(value) / total, 2) if total else 0.0,
            }
            for index, value in counts.items()
        ],
    }


# ---------------------------------------------------------------------------
# Tablas
# ---------------------------------------------------------------------------
def tables(frame: pd.DataFrame) -> list[dict[str, Any]]:
    """Las diez tablas exigidas por el prompt, numeradas y con su fuente."""
    if frame.empty:
        return []
    source = "images + image_metadata (PostgreSQL)"
    result: list[dict[str, Any]] = []

    def add(table_id: str, title: str, unit: str, distribution: dict[str, Any]) -> None:
        result.append(
            {
                "id": table_id,
                "title": title,
                "unit": unit,
                "source": source,
                "total": distribution["total"],
                "columns": ["Valor", "Frecuencia absoluta", "Frecuencia relativa (%)"],
                "rows": [
                    [row["value"], row["count"], row["percent"]] for row in distribution["rows"]
                ],
            }
        )

    add("T1", "Distribución de imágenes por categoría", "imágenes", _distribution(frame["category"], "Categoría"))
    add("T2", "Distribución de imágenes por grupo", "imágenes", _distribution(frame["group"], "Grupo"))
    add("T3", "Distribución por fuente de procedencia", "imágenes", _distribution(frame["source"], "Fuente"))
    add("T4", "Distribución por formato de archivo", "imágenes", _distribution(frame["format"], "Formato"))
    add(
        "T5",
        "Distribución por fecha de captura (mensual)",
        "imágenes",
        _distribution(frame["capture_month"].fillna("Sin fecha"), "Mes"),
    )
    add(
        "T6",
        "Distribución según estado de validación",
        "imágenes",
        _distribution(frame["validation_status"], "Estado"),
    )

    # T7 · calidad y completitud de metadatos
    total = len(frame)
    complete = int((frame["completeness"] >= 100).sum())
    incomplete = total - complete
    result.append(
        {
            "id": "T7",
            "title": "Calidad y completitud de metadatos",
            "unit": "imágenes",
            "source": source,
            "total": total,
            "columns": ["Indicador", "Imágenes", "Porcentaje (%)"],
            "rows": [
                ["Metadatos completos", complete, round(100 * complete / total, 2)],
                ["Metadatos incompletos", incomplete, round(100 * incomplete / total, 2)],
                ["Con coordenadas", int(frame["has_coordinates"].sum()), round(100 * int(frame["has_coordinates"].sum()) / total, 2)],
                ["Duplicadas", int(frame["is_duplicate"].sum()), round(100 * int(frame["is_duplicate"].sum()) / total, 2)],
            ],
        }
    )

    # T8 · tabla comparativa de grupos
    group_rows = []
    for group, chunk in frame.groupby("group"):
        group_rows.append(
            [
                group,
                int(len(chunk)),
                round(100 * len(chunk) / total, 2),
                round(float(chunk["size_kb"].mean()), 2) if len(chunk) else 0,
                round(float(chunk["megapixels"].mean()), 3) if len(chunk) else 0,
                round(float(chunk["completeness"].mean()), 2) if len(chunk) else 0,
                int((chunk["validation_status"] == "valido").sum()),
            ]
        )
    result.append(
        {
            "id": "T8",
            "title": "Tabla comparativa de grupos",
            "unit": "imágenes",
            "source": source,
            "total": total,
            "columns": [
                "Grupo",
                "Imágenes",
                "Participación (%)",
                "Peso medio (KB)",
                "Resolución media (MP)",
                "Completitud media (%)",
                "Válidas",
            ],
            "rows": sorted(group_rows, key=lambda row: row[1], reverse=True),
        }
    )

    # T9 · valores faltantes por campo
    missing_rows = []
    for field in ("category", "group", "source", "label", "capture_date", "latitude", "territory"):
        nulls = int(frame[field].isna().sum()) if field in frame.columns else 0
        if field in {"category", "group", "source"}:
            nulls = int((frame[field].isin(["Sin categoría", "Sin grupo", "Sin fuente"])).sum())
        missing_rows.append([field, nulls, round(100 * nulls / total, 2)])
    result.append(
        {
            "id": "T9",
            "title": "Valores faltantes por campo",
            "unit": "imágenes",
            "source": source,
            "total": total,
            "columns": ["Campo", "Valores faltantes", "Porcentaje (%)"],
            "rows": missing_rows,
        }
    )

    # T10 · descriptiva numérica (se reutiliza en el Anexo)
    stats = descriptive(frame)
    result.append(
        {
            "id": "T10",
            "title": "Estadísticas descriptivas de variables numéricas",
            "unit": "según variable",
            "source": source,
            "total": total,
            "columns": ["Variable", "n", "Media", "Mediana", "Desv. est.", "Mín.", "Máx.", "IQR"],
            "rows": [
                [row["label"], row["n"], row["mean"], row["median"], row["std"], row["min"], row["max"], row["iqr"]]
                for row in stats
            ],
        }
    )
    return result


# ---------------------------------------------------------------------------
# Gráficos (datos para Recharts)
# ---------------------------------------------------------------------------
def charts(frame: pd.DataFrame) -> list[dict[str, Any]]:
    if frame.empty:
        return []
    items: list[dict[str, Any]] = []

    def distribution_chart(chart_id: str, title: str, field: str, kind: str) -> None:
        dist = _distribution(frame[field], title)
        items.append(
            {
                "id": chart_id,
                "title": title,
                "kind": kind,
                "data": [{"name": row["value"], "value": row["count"], "percent": row["percent"]} for row in dist["rows"]],
            }
        )

    distribution_chart("G1", "Frecuencia de imágenes por categoría", "category", "bar")
    distribution_chart("G2", "Distribución porcentual por estado de validación", "validation_status", "pie")
    distribution_chart("G3", "Frecuencia de imágenes por formato", "format", "bar")

    # G4 · histograma del peso del archivo
    series = frame["size_kb"].dropna()
    if not series.empty:
        counts, edges = np.histogram(series, bins=min(12, max(5, int(np.sqrt(len(series))))))
        items.append(
            {
                "id": "G4",
                "title": "Histograma del peso de archivo",
                "kind": "histogram",
                "unit": "KB",
                "data": [
                    {
                        "name": f"{edges[i]:.0f}–{edges[i + 1]:.0f}",
                        "value": int(counts[i]),
                        "from": round(float(edges[i]), 2),
                        "to": round(float(edges[i + 1]), 2),
                    }
                    for i in range(len(counts))
                ],
            }
        )

    # G5 · cajas por categoría (peso del archivo)
    box_data = []
    for category, chunk in frame.groupby("category"):
        series = chunk["size_kb"].dropna()
        if series.empty:
            continue
        q1, median, q3 = (float(series.quantile(q)) for q in (0.25, 0.5, 0.75))
        box_data.append(
            {
                "name": category,
                "min": round(float(series.min()), 2),
                "q1": round(q1, 2),
                "median": round(median, 2),
                "q3": round(q3, 2),
                "max": round(float(series.max()), 2),
                "n": int(series.count()),
            }
        )
    items.append(
        {
            "id": "G5",
            "title": "Distribución del peso por categoría (diagrama de caja)",
            "kind": "boxplot",
            "unit": "KB",
            "data": box_data,
        }
    )

    # G6 · dispersión resolución vs peso
    scatter = frame.dropna(subset=["megapixels", "size_kb"])
    items.append(
        {
            "id": "G6",
            "title": "Resolución frente a peso del archivo",
            "kind": "scatter",
            "x_label": "Resolución (MP)",
            "y_label": "Peso (KB)",
            "data": [
                {
                    "name": row.uid if hasattr(row, "uid") else None,
                    "x": float(row.megapixels),
                    "y": float(row.size_kb),
                    "category": row.category,
                }
                for row in scatter.head(400).itertuples()
            ],
        }
    )

    # G7 · serie temporal por mes de captura
    months = frame["capture_month"].dropna().value_counts().sort_index()
    items.append(
        {
            "id": "G7",
            "title": "Evolución mensual de imágenes capturadas",
            "kind": "line",
            "data": [{"name": str(month), "value": int(count)} for month, count in months.items()],
        }
    )

    # G8 · correlaciones entre variables numéricas
    numeric = frame[
        ["width", "height", "size_kb", "megapixels", "completeness", "brightness", "contrast", "entropy", "sharpness"]
    ].apply(pd.to_numeric, errors="coerce")
    correlation = numeric.corr(numeric_only=True).round(3)
    matrix = []
    for row_field in correlation.index:
        for column_field in correlation.columns:
            matrix.append(
                {
                    "x": FIELD_LABELS.get(column_field, column_field),
                    "y": FIELD_LABELS.get(row_field, row_field),
                    "value": (
                        None
                        if pd.isna(correlation.loc[row_field, column_field])
                        else float(correlation.loc[row_field, column_field])
                    ),
                }
            )
    items.append(
        {
            "id": "G8",
            "title": "Mapa de calor de correlaciones (Pearson)",
            "kind": "heatmap",
            "x_labels": [FIELD_LABELS.get(column, column) for column in correlation.columns],
            "y_labels": [FIELD_LABELS.get(row, row) for row in correlation.index],
            "data": matrix,
        }
    )

    # G9 · matriz grupo × categoría
    pivot = pd.crosstab(frame["group"], frame["category"])
    items.append(
        {
            "id": "G9",
            "title": "Matriz de distribución grupo × categoría",
            "kind": "matrix",
            "x_labels": [str(column) for column in pivot.columns],
            "y_labels": [str(index) for index in pivot.index],
            "data": [
                {"x": str(column), "y": str(index), "value": int(pivot.loc[index, column])}
                for index in pivot.index
                for column in pivot.columns
            ],
        }
    )
    return items


# ---------------------------------------------------------------------------
# Interpretación automática
# ---------------------------------------------------------------------------
def interpretations(frame: pd.DataFrame, table_list: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Genera lecturas en lenguaje natural a partir de los números publicados."""
    if frame.empty:
        return []
    total = len(frame)
    texts: list[dict[str, Any]] = []

    def table_rows(table_id: str) -> list[list[Any]]:
        for table in table_list:
            if table["id"] == table_id:
                return table["rows"]
        return []

    rows = table_rows("T1")
    if rows:
        top = rows[0]
        bottom = rows[-1]
        texts.append(
            {
                "id": "I1",
                "title": "Concentración por categoría",
                "tables": ["T1", "G1"],
                "text": (
                    f"La categoría «{top[0]}» concentra {top[1]} imágenes ({top[2]}% del total) "
                    f"mientras que «{bottom[0]}» reúne {bottom[1]} ({bottom[2]}%). "
                    f"Con {total} registros analizados, la diferencia entre la categoría más y la menos "
                    f"frecuente es de {round(float(top[2]) - float(bottom[2]), 2)} puntos porcentuales. "
                    "Una distribución desigual no es un error por sí misma, pero condiciona cualquier "
                    "comparación posterior: las categorías minoritarias aportan menos evidencia."
                ),
            }
        )

    rows = table_rows("T2")
    if rows and len(rows) > 1:
        top = rows[0]
        texts.append(
            {
                "id": "I2",
                "title": "Balance de grupos",
                "tables": ["T2", "T8"],
                "text": (
                    f"El grupo «{top[0]}» agrupa {top[1]} imágenes ({top[2]}% del total) y el conjunto "
                    f"tiene {len(rows)} grupos. "
                    + (
                        "Ningún grupo supera el 60 % del total, por lo que no se observa una "
                        "concentración extrema."
                        if float(top[2]) <= 60
                        else "Ese grupo supera el 60 % del total: conviene revisar la representatividad "
                        "antes de usar los grupos como particiones de análisis."
                    )
                ),
            }
        )

    rows = table_rows("T7")
    if rows:
        complete = rows[0][1]
        incomplete = rows[1][1]
        texts.append(
            {
                "id": "I3",
                "title": "Completitud de metadatos",
                "tables": ["T7", "T9"],
                "text": (
                    f"{complete} de {total} registros ({rows[0][2]}%) tienen los seis campos "
                    f"obligatorios completos; {incomplete} presentan al menos un campo vacío. "
                    "La completitud afecta directamente la validez de los filtros y de las tablas: "
                    "los registros incompletos aparecen como «Sin categoría» o «Sin grupo» y no deben "
                    "interpretarse como ausencia real de esa categoría."
                ),
            }
        )

    status = frame["validation_status"].value_counts()
    texts.append(
        {
            "id": "I4",
            "title": "Estado de validación",
            "tables": ["T6", "G2"],
            "text": (
                "Estados registrados: "
                + ", ".join(f"{count} {name}" for name, count in status.items())
                + f" sobre {total} registros. "
                + (
                    "Todavía no se ha ejecutado una validación sobre este dataset."
                    if set(status.index) <= {"pendiente"}
                    else "Los registros observados o inválidos requieren revisión antes de usarse "
                    "en análisis posteriores."
                )
            ),
        }
    )

    sizes = frame["size_kb"].dropna()
    if not sizes.empty:
        texts.append(
            {
                "id": "I5",
                "title": "Tamaño de archivo y valores atípicos",
                "tables": ["T10", "G4", "G5"],
                "text": (
                    f"El peso medio es {sizes.mean():.1f} KB (mediana {sizes.median():.1f} KB, "
                    f"desviación estándar {sizes.std(ddof=1):.1f} KB) para {sizes.count()} archivos. "
                    f"Se identificaron {int(_outliers(sizes).size)} valores atípicos por el criterio "
                    "de 1,5 × rango intercuartílico; son candidatos a revisión, no errores confirmados."
                ),
            }
        )

    corr_target = frame[["width", "height", "size_kb", "megapixels"]].apply(
        pd.to_numeric, errors="coerce"
    )
    if len(corr_target.dropna()) > 2:
        pair = corr_target.corr(numeric_only=True).loc["megapixels", "size_kb"]
        if not pd.isna(pair):
            texts.append(
                {
                    "id": "I6",
                    "title": "Relación entre resolución y peso",
                    "tables": ["G6", "G8"],
                    "text": (
                        f"La correlación de Pearson entre megapíxeles y peso del archivo es "
                        f"{pair:.2f} sobre {len(corr_target.dropna())} registros. "
                        + (
                            "Es una asociación fuerte, consistente con la compresión del formato; "
                            if abs(pair) >= 0.7
                            else "Es una asociación moderada o débil; "
                        )
                        + "la correlación describe asociación lineal y no demuestra causalidad."
                    ),
                }
            )
    return texts


# ---------------------------------------------------------------------------
# Explicabilidad
# ---------------------------------------------------------------------------
def explainability(frame: pd.DataFrame, dataset: ImageDataset, notes: dict[str, Any]) -> dict[str, Any]:
    """Documenta cómo se obtienen los resultados: fórmulas, exclusiones y límites."""
    total = len(frame)
    return {
        "records": total,
        "dataset": notes["dataset"],
        "variables": [
            {"field": field, "label": label, "unit": FIELD_UNITS.get(field, ""), "type": "numérica"}
            for field, label in FIELD_LABELS.items()
            if field in frame.columns
        ]
        + [
            {"field": field, "label": field, "unit": "categoría", "type": "categórica"}
            for field in ("category", "group", "source", "format", "validation_status", "capture_month")
        ],
        "formulas": [
            {"name": "Media", "formula": "x̄ = Σx / n"},
            {"name": "Desviación estándar", "formula": "s = √(Σ(x − x̄)² / (n − 1))"},
            {"name": "Varianza", "formula": "s² = Σ(x − x̄)² / (n − 1)"},
            {"name": "Cuartiles", "formula": "Q1, Q2, Q3 = percentiles 25, 50 y 75 (interpolación lineal)"},
            {"name": "Rango intercuartílico", "formula": "IQR = Q3 − Q1"},
            {"name": "Valor atípico", "formula": "x < Q1 − 1,5·IQR  ó  x > Q3 + 1,5·IQR"},
            {"name": "Frecuencia relativa", "formula": "fᵢ = nᵢ / N × 100"},
            {"name": "Correlación de Pearson", "formula": "r = Σ(xᵢ − x̄)(yᵢ − ȳ) / √(Σ(xᵢ − x̄)²·Σ(yᵢ − ȳ)²)"},
            {"name": "Completitud", "formula": "campos completos / campos obligatorios × 100"},
        ],
        "missing_handling": (
            "Los valores nulos se excluyen del cálculo de cada medida (exclusión por variable) y "
            "se contabilizan en la tabla de valores faltantes. Las categorías ausentes se agrupan "
            "como «Sin categoría» / «Sin grupo» para no perder registros."
        ),
        "exclusions": [
            "Variables no numéricas: solo se describen mediante frecuencias.",
            "Coordenadas: no se usan para estadística espacial en esta fase.",
            "La dispersión G6 se limita a 400 puntos para no saturar la visualización.",
        ],
        "grouping": (
            "No se aplica agrupamiento automático (clustering). Los grupos son la asignación "
            "declarada en los metadatos; las categorías provienen del catálogo del dataset."
        ),
        "alert_justification": (
            "Cada alerta de validación se sustenta en una regla con umbral explícito "
            "(ver servicios de validación): archivo ausente o alterado, formato, completitud, "
            "dimensiones, peso, contraste, entropía y balance de grupos."
        ),
        "descriptive_vs_explainability": {
            "estadistica_descriptiva": "Describe cómo se distribuyen los datos (frecuencias, medidas de tendencia y dispersión).",
            "interpretabilidad": "Traduce esos números a patrones legibles (concentración, balance, atípicos).",
            "explicabilidad": "Documenta fórmulas, variables, exclusiones y umbrales que sustentan cada resultado.",
        },
        "limitations": [
            "Un análisis descriptivo no demuestra riesgos ambientales ni causalidad.",
            "Las imágenes por sí solas no acreditan la procedencia de un producto agrícola.",
            "La clasificación visual no equivale a verificación de trazabilidad.",
            "Las métricas de calidad visual usan umbrales fijos y no sustituyen la revisión humana.",
            "Si el dataset es sintético o de referencia, los resultados son demostrativos.",
        ],
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_type": dataset.source_type,
        "warnings": notes.get("warnings", []),
    }


# ---------------------------------------------------------------------------
# Paquete completo
# ---------------------------------------------------------------------------
def build_analysis(db: Session, dataset: ImageDataset) -> dict[str, Any]:
    frame, notes = build_frame(db, dataset)
    table_list = tables(frame)
    return {
        "dataset": notes["dataset"],
        "records": notes["rows"],
        "notes": notes,
        "descriptive": descriptive(frame),
        "tables": table_list,
        "charts": charts(frame),
        "interpretations": interpretations(frame, table_list),
        "explainability": explainability(frame, dataset, notes),
        "dataset_meta": {
            "source": dataset.source,
            "institution": dataset.institution,
            "license": dataset.license,
            "download_date": dataset.download_date.isoformat() if dataset.download_date else None,
            "source_type": dataset.source_type,
            "version": dataset.version,
        },
    }
