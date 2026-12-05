"""Generador de libros Excel de la Fase 5 con openpyxl.

El libro organiza los resultados en hojas temáticas según la disponibilidad de datos, con
tablas estructuradas, autofiltros, formato numérico, formato condicional, gráficos nativos
editables, notas metodológicas e interpretaciones. Los gráficos se construyen desde las
celdas, de modo que el usuario puede modificarlos.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

GREEN = "1A3D2B"
GREEN_MID = "2D6A4F"
PALE = "EEF4F0"
GREY = "5A6B7B"

HEADER_FONT = Font(bold=True, color="FFFFFF", size=10)
HEADER_FILL = PatternFill("solid", fgColor=GREEN_MID)
TITLE_FONT = Font(bold=True, size=13, color=GREEN)
NOTE_FONT = Font(italic=True, size=8, color=GREY)
THIN = Side(style="thin", color="C9D6CE")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def _write_title(sheet, row: int, text: str, span: int = 8) -> int:
    cell = sheet.cell(row=row, column=1, value=text)
    cell.font = TITLE_FONT
    sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=max(2, span))
    return row + 2


def _write_notes(sheet, row: int, lines: list[str]) -> int:
    for line in lines:
        cell = sheet.cell(row=row, column=1, value=line)
        cell.font = NOTE_FONT
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=8)
        row += 1
    return row + 1


def _write_table(sheet, row: int, table: dict, autofilter: bool = True) -> tuple[int, int, int]:
    """Escribe una tabla y devuelve (fila final, fila de cabecera, número de filas)."""
    sheet.cell(row=row, column=1, value=f"Tabla {table['number']}. {table['title']}").font = Font(bold=True, size=10, color=GREEN)
    sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=max(2, len(table["headers"])))
    row += 1
    header_row = row
    for column, header in enumerate(table["headers"], start=1):
        cell = sheet.cell(row=row, column=column, value=str(header))
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.border = BORDER
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for offset, values in enumerate(table["rows"], start=1):
        for column, value in enumerate(values, start=1):
            cell = sheet.cell(row=row + offset, column=column, value=_coerce(value))
            cell.border = BORDER
            if isinstance(cell.value, float):
                cell.number_format = "#,##0.0000"
            elif isinstance(cell.value, int):
                cell.number_format = "#,##0"
    last_row = row + len(table["rows"])
    if autofilter and table["rows"]:
        sheet.auto_filter.ref = f"A{header_row}:{get_column_letter(len(table['headers']))}{last_row}"
    for index in range(1, len(table["headers"]) + 1):
        letter = get_column_letter(index)
        sheet.column_dimensions[letter].width = max(12, min(42, len(str(table["headers"][index - 1])) + 6))
    row = last_row + 2
    row = _write_notes(
        sheet,
        row,
        [
            f"Descripción: {table['description']}",
            f"Unidad: {table['units']} · n = {table['sample_size']} · Fuente: {table['source']}",
            f"Procedimiento: {table['procedure']}",
            f"Notas: {table['notes']}",
            f"Interpretación: {table.get('interpretation') or 'no disponible'}",
        ],
    )
    return row, header_row, len(table["rows"])


def _coerce(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value
    text = str(value).replace(" ", "").replace("%", "")
    text = text.replace(".", "").replace(",", ".") if text.count(",") and text.count(".") else text.replace(",", ".")
    try:
        number = float(text)
        return int(number) if number.is_integer() and "." not in str(value) else number
    except (TypeError, ValueError):
        return value


SHEET_BY_TABLE = {
    "T01": "Dataset", "T02": "Dataset", "T03": "Dataset", "T04": "Dataset", "T05": "Dataset", "T06": "Estadística",
    "T07": "Entrenamiento", "T08": "Hiperparámetros", "T09": "Entrenamiento", "T10": "Resultados por fold",
    "T11": "Entrenamiento",
    "T12": "Métricas por modelo", "T13": "Métricas por modelo", "T14": "Métricas por modelo",
    "T15": "Pruebas estadísticas", "T16": "Pruebas estadísticas", "T17": "Matrices de confusión",
    "T18": "Resultados XAI", "T19": "Resultados XAI", "T20": "Resultados XAI", "T21": "Resultados XAI",
    "T22": "Resultados XAI",
}


def build(report: dict, target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    summary = workbook.active
    summary.title = "Resumen general"

    # --- Resumen general ---
    row = _write_title(summary, 1, report["title"])
    info = [
        ("Código", report.get("code", "")),
        ("Tipo", report.get("type_label", "")),
        ("Versión", f"v{report.get('version', 1)}"),
        ("Autor", report.get("author") or "—"),
        ("Institución", report.get("institution") or "—"),
        ("Fases", ", ".join(str(item) for item in report.get("phases", []))),
        ("Generado", report.get("generated_at", "")),
        ("Tablas", len(report["tables"])),
        ("Figuras", len(report["figures"])),
        ("Resolución de figuras", f"{report.get('figure_dpi', 600)} DPI"),
    ]
    for label, value in info:
        summary.cell(row=row, column=1, value=label).font = Font(bold=True)
        summary.cell(row=row, column=2, value=value)
        row += 1
    row += 1
    row = _write_notes(summary, row, ["Resumen por sección del informe:"])
    summary.cell(row=row, column=1, value="Sección").font = HEADER_FONT
    summary.cell(row=row, column=1).fill = HEADER_FILL
    summary.cell(row=row, column=2, value="Tablas").font = HEADER_FONT
    summary.cell(row=row, column=2).fill = HEADER_FILL
    summary.cell(row=row, column=3, value="Figuras").font = HEADER_FONT
    summary.cell(row=row, column=3).fill = HEADER_FILL
    row += 1
    for section in report["sections"]:
        summary.cell(row=row, column=1, value=section["title"])
        summary.cell(row=row, column=2, value=sum(1 for table in report["tables"] if table.get("section") == section["code"]))
        summary.cell(row=row, column=3, value=sum(1 for figure in report["figures"] if figure.get("section") == section["code"]))
        row += 1
    summary.column_dimensions["A"].width = 46
    summary.column_dimensions["B"].width = 28
    summary.column_dimensions["C"].width = 12

    # --- Hojas por temática ---
    grouped: dict[str, list[dict]] = {}
    for table in report["tables"]:
        grouped.setdefault(SHEET_BY_TABLE.get(table["code"], "Otras tablas"), []).append(table)
    chart_data: dict[str, tuple] = {}
    for name, tables in grouped.items():
        sheet = workbook.create_sheet(name[:31])
        row = _write_title(sheet, 1, name)
        for table in tables:
            row, header_row, values = _write_table(sheet, row, table)
            if table["code"] in {"T12", "T10"} and values > 0:
                chart_data[table["code"]] = (sheet, header_row, values, table)
        if name == "Métricas por modelo":
            sheet.conditional_formatting.add(
                f"C2:F{max(2, sheet.max_row)}",
                ColorScaleRule(start_type="num", start_value=0, start_color="F8D7C4",
                               mid_type="num", mid_value=0.5, mid_color="EEF4F0",
                               end_type="num", end_value=1, end_color="9FD3B4"),
            )

    # --- Interpretaciones ---
    interpretations = workbook.create_sheet("Interpretaciones")
    row = _write_title(interpretations, 1, "Interpretaciones automáticas")
    for column, header in enumerate(["Objetivo", "Tipo", "Texto", "Método", "Estado"], start=1):
        cell = interpretations.cell(row=row, column=column, value=header)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.border = BORDER
    row += 1
    for item in report["interpretations"]:
        interpretations.cell(row=row, column=1, value=item.get("target_code"))
        interpretations.cell(row=row, column=2, value=item.get("kind"))
        text_cell = interpretations.cell(row=row, column=3, value=item.get("text"))
        text_cell.alignment = Alignment(wrap_text=True, vertical="top")
        interpretations.cell(row=row, column=4, value=item.get("method"))
        interpretations.cell(row=row, column=5, value=item.get("review_status", "generada"))
        row += 1
    interpretations.column_dimensions["A"].width = 14
    interpretations.column_dimensions["B"].width = 14
    interpretations.column_dimensions["C"].width = 110
    interpretations.column_dimensions["D"].width = 26
    interpretations.column_dimensions["E"].width = 14
    interpretations.auto_filter.ref = f"A2:E{max(2, row - 1)}"

    # --- Diccionario de datos ---
    dictionary = workbook.create_sheet("Diccionario de datos")
    row = _write_title(dictionary, 1, "Diccionario de datos")
    for column, header in enumerate(["Tabla", "Variable", "Descripción", "Unidad", "Fuente"], start=1):
        cell = dictionary.cell(row=row, column=column, value=header)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.border = BORDER
    row += 1
    for table in report["tables"]:
        for index, variable in enumerate(table["variables"]):
            header = table["headers"][index] if index < len(table["headers"]) else variable
            dictionary.cell(row=row, column=1, value=table["code"])
            dictionary.cell(row=row, column=2, value=header)
            dictionary.cell(row=row, column=3, value=variable)
            dictionary.cell(row=row, column=4, value=table["units"])
            dictionary.cell(row=row, column=5, value=table["source"])
            row += 1
    for index, width in enumerate([12, 26, 46, 26, 48], start=1):
        dictionary.column_dimensions[get_column_letter(index)].width = width

    # --- Integridad ---
    integrity = workbook.create_sheet("Integridad")
    row = _write_title(integrity, 1, "Registro de integridad")
    for column, header in enumerate(["Código", "Control", "Estado", "Detalle"], start=1):
        cell = integrity.cell(row=row, column=column, value=header)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.border = BORDER
    row += 1
    for check in report.get("integrity", {}).get("checks", []):
        integrity.cell(row=row, column=1, value=check["code"])
        integrity.cell(row=row, column=2, value=check["name"])
        integrity.cell(row=row, column=3, value=check["status"])
        detail = integrity.cell(row=row, column=4, value=check["detail"])
        detail.alignment = Alignment(wrap_text=True, vertical="top")
        row += 1
    integrity.column_dimensions["A"].width = 10
    integrity.column_dimensions["B"].width = 34
    integrity.column_dimensions["C"].width = 14
    integrity.column_dimensions["D"].width = 90

    # --- Figuras (índice) ---
    figures_sheet = workbook.create_sheet("Figuras")
    row = _write_title(figures_sheet, 1, "Índice de figuras")
    for column, header in enumerate(["N.º", "Título", "Formatos", "DPI", "Píxeles", "Interpretación"], start=1):
        cell = figures_sheet.cell(row=row, column=column, value=header)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.border = BORDER
    row += 1
    for figure in report["figures"]:
        figures_sheet.cell(row=row, column=1, value=figure["number"])
        figures_sheet.cell(row=row, column=2, value=figure["title"])
        figures_sheet.cell(row=row, column=3, value=", ".join(figure["formats"]).upper())
        figures_sheet.cell(row=row, column=4, value=figure.get("dpi"))
        figures_sheet.cell(row=row, column=5, value=f"{figure.get('width_px')}×{figure.get('height_px')}")
        cell = figures_sheet.cell(row=row, column=6, value=figure.get("interpretation", ""))
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        row += 1
    for index, width in enumerate([6, 46, 20, 8, 14, 90], start=1):
        figures_sheet.column_dimensions[get_column_letter(index)].width = width

    # --- Gráficos nativos editables sobre los datos de las hojas ---
    if "T12" in chart_data:
        sheet, header_row, values, table = chart_data["T12"]
        chart = BarChart()
        chart.type = "col"
        chart.title = "F1 macro por modelo"
        chart.y_axis.title = "F1 macro (0–1)"
        chart.x_axis.title = "Modelo"
        f1_column = table["headers"].index("F1 macro") + 1 if "F1 macro" in table["headers"] else 6
        data = Reference(sheet, min_col=f1_column, min_row=header_row, max_row=header_row + values)
        categories = Reference(sheet, min_col=1, min_row=header_row + 1, max_row=header_row + values)
        chart.add_data(data, titles_from_data=True)
        chart.set_categories(categories)
        chart.height = 8
        chart.width = 16
        summary.add_chart(chart, "E12")
    if "T10" in chart_data:
        sheet, header_row, values, table = chart_data["T10"]
        line = LineChart()
        line.title = "F1 macro por fold externo"
        line.y_axis.title = "F1 macro (0–1)"
        line.x_axis.title = "Fold"
        f1_column = table["headers"].index("F1 macro") + 1 if "F1 macro" in table["headers"] else 5
        data = Reference(sheet, min_col=f1_column, min_row=header_row, max_row=header_row + min(values, 5))
        line.add_data(data, titles_from_data=True)
        line.height = 8
        line.width = 16
        summary.add_chart(line, "E30")

    summary.cell(row=summary.max_row + 2, column=1,
                 value=f"Generado el {datetime.now().strftime('%Y-%m-%d %H:%M')} · los gráficos se construyen "
                       "desde las celdas y son editables.").font = NOTE_FONT
    workbook.save(target)
    return target
