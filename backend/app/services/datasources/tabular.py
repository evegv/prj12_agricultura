"""Lectura y resumen de archivos tabulares oficiales (CSV/XLSX)."""
from __future__ import annotations

import io
import math
import re
from datetime import date, datetime
from typing import Any

import pandas as pd


def detect_format(data: bytes, filename: str = "", declared: str = "") -> str:
    if data.startswith(b"PK\x03\x04"):
        return "xlsx"
    if data.startswith(b"\xd0\xcf\x11\xe0"):
        return "xls"
    text = (filename + " " + declared).lower()
    if "xlsx" in text or "excel" in text or data.startswith(b"PK"):
        return "xlsx"
    if "csv" in text or ";" in data[:2000].decode("latin-1", "ignore"):
        return "csv"
    return "csv"


def _decode_csv(data: bytes) -> tuple[str, str]:
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            text = data.decode(encoding)
            return text, encoding
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", "replace"), "utf-8"


def _delimiter(sample: str) -> str:
    first = sample.splitlines()[0] if sample.splitlines() else ""
    counts = {sep: first.count(sep) for sep in (";", ",", "\t", "|")}
    return max(counts, key=counts.get) if any(counts.values()) else ","


def parse_table(data: bytes, filename: str = "", declared: str = "") -> dict[str, Any]:
    """Devuelve columnas, conteo y una muestra; nunca inventa registros."""
    fmt = detect_format(data, filename, declared)
    if fmt == "xlsx":
        workbook = pd.read_excel(io.BytesIO(data), sheet_name=None, dtype=str)
        best_name, best_frame = None, None
        for sheet, frame in workbook.items():
            if frame is None:
                continue
            if best_frame is None or len(frame) > len(best_frame):
                best_name, best_frame = sheet, frame
        if best_frame is None:
            return {"format": "xlsx", "record_count": 0, "columns": [], "sample": [], "sheet": None}
        frame = best_frame.dropna(how="all")
        records = frame.fillna("").astype(str).to_dict(orient="records")
        return {
            "format": "xlsx",
            "record_count": int(len(frame.index)),
            "columns": [str(c) for c in frame.columns],
            "sample": records[:20],
            "sheet": best_name,
            "sheets": list(workbook.keys()),
        }
    text, encoding = _decode_csv(data)
    sep = _delimiter(text)
    frame = pd.read_csv(
        io.StringIO(text),
        sep=sep,
        dtype=str,
        on_bad_lines="skip",
        engine="python",
    )
    frame = frame.dropna(how="all")
    # Columnas totalmente vacías típicas de exportaciones con separadores repetidos.
    frame = frame.loc[:, [str(c) for c in frame.columns if not str(c).startswith("Unnamed")]]
    records = frame.fillna("").astype(str).to_dict(orient="records")
    return {
        "format": "csv",
        "record_count": int(len(frame.index)),
        "columns": [str(c) for c in frame.columns],
        "sample": records[:20],
        "encoding": encoding,
        "separator": sep,
        "sheet": None,
    }


def load_frame(path, fmt: str) -> pd.DataFrame:
    if fmt == "xlsx":
        workbook = pd.read_excel(path, sheet_name=None, dtype=str)
        frame = max(workbook.values(), key=len) if workbook else pd.DataFrame()
        return frame.dropna(how="all")
    data = path.read_bytes() if hasattr(path, "read_bytes") else open(path, "rb").read()
    text, _ = _decode_csv(data)
    return pd.read_csv(io.StringIO(text), sep=_delimiter(text), dtype=str, on_bad_lines="skip", engine="python")


def filter_frame(
    frame: pd.DataFrame,
    *,
    q: str | None = None,
    cultivo: str | None = None,
    departamento: str | None = None,
    anio: str | None = None,
    limit: int = 50,
) -> tuple[list[dict[str, Any]], int]:
    view = frame.copy()
    columns = {str(c).lower(): c for c in view.columns}

    def find(*names: str):
        for name in names:
            for lowered, original in columns.items():
                if name in lowered:
                    return original
        return None

    def contains(column, value):
        return view[column].astype(str).str.contains(re.escape(str(value)), case=False, na=False)

    crop_col = find("cultivo", "producto", "especie")
    dept_col = find("departamento", "region", "región", "provincia", "distrito")
    year_col = find("año", "anio", "periodo", "campaña", "campana", "fecha")
    text_columns = list(view.columns)
    if q:
        mask = None
        for column in text_columns:
            current = contains(column, q)
            mask = current if mask is None else (mask | current)
        if mask is not None:
            view = view[mask]
    if cultivo and crop_col:
        view = view[contains(crop_col, cultivo)]
    if departamento and dept_col:
        view = view[contains(dept_col, departamento)]
    if anio and year_col:
        view = view[contains(year_col, anio)]
    total = int(len(view.index))
    rows = view.head(limit).fillna("").astype(str).to_dict(orient="records")
    return rows, total


def parse_period(*texts: str) -> str:
    years: set[int] = set()
    for text in texts:
        for match in re.findall(r"(?:19|20)\d{2}", str(text or "")):
            value = int(match)
            if 1990 <= value <= 2035:
                years.add(value)
    if not years:
        return "Serie histórica"
    return f"{min(years)}–{max(years)}" if len(years) > 1 else str(min(years))


def parse_size(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(value)
    match = re.search(r"([\d.,]+)\s*(TB|GB|MB|KB|B)", str(value), flags=re.I)
    if not match:
        digits = re.sub(r"[^\d]", "", str(value))
        return int(digits) if digits else None
    number = float(match.group(1).replace(",", ""))
    unit = match.group(2).upper()
    factor = {"B": 1, "KB": 1024, "MB": 1024**2, "GB": 1024**3, "TB": 1024**4}[unit]
    return int(number * factor)


def parse_ckan_date(value: Any) -> date | None:
    if not value:
        return None
    match = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", str(value))
    if match:
        month, day, year = (int(part) for part in match.groups())
        try:
            return date(year, month, day)
        except ValueError:
            return None
    try:
        return datetime.fromisoformat(str(value)[:10]).date()
    except ValueError:
        return None


def normalize_number(value: Any) -> float | None:
    try:
        number = float(value)
        return None if math.isnan(number) else number
    except (TypeError, ValueError):
        return None
