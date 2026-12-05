"""Pruebas de la Fase 1 (MVP de datasets de imágenes).

Cubren las piezas que no dependen de la base de datos: validación de archivos,
métricas visuales, lectura de metadatos, reglas de calidad, estadística descriptiva
y generación de reportes. El flujo HTTP completo se prueba en tests/smoke_fase1.py.
"""
from __future__ import annotations

import io
import json
from datetime import date
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from openpyxl import Workbook, load_workbook
from PIL import Image

from app.services import image_ingest, image_quality, image_reports, image_stats


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
def _png_bytes(color=(40, 90, 60), size=(320, 240), noise: int = 40, seed: int = 1) -> bytes:
    rng = np.random.default_rng(seed)
    array = np.zeros((size[1], size[0], 3), dtype=np.int16)
    array[:, :] = color
    if noise:
        array = array + rng.integers(-noise, noise, array.shape)
    image = Image.fromarray(np.clip(array, 0, 255).astype(np.uint8), mode="RGB")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _metadata(**overrides):
    base = {
        "category_id": 1,
        "group_id": 1,
        "capture_date": date(2025, 1, 15),
        "source": "Fuente de prueba",
        "label": "Bosque",
        "description": "Escena de prueba",
        "subcategory": "",
        "observations": "",
        "latitude": -8.4,
        "longitude": -74.6,
        "altitude": None,
        "crs": "EPSG:4326",
        "spatial_resolution": None,
        "satellite_date": None,
        "platform": "",
        "territory": "",
        "completeness": 1.0,
        "missing_fields": [],
    }
    base.update(overrides)
    return SimpleNamespace(**base)


def _image(**overrides):
    base = {
        "id": 1,
        "uid": "IMG-001-00001",
        "stored_path": "/uploads/fase1/DEMO/no-existe.png",
        "sha256": "a" * 64,
        "format": "PNG",
        "width": 320,
        "height": 240,
        "size_bytes": 200_000,
        "is_readable": True,
        "is_duplicate": False,
        "duplicate_of_id": None,
        "visual_metrics": {"brightness": 120.0, "contrast": 40.0, "entropy": 6.0, "sharpness": 30.0},
        "metadata_row": None,
    }
    base.update(overrides)
    return SimpleNamespace(**base)


# ---------------------------------------------------------------------------
# Módulo 01 · validación de archivos
# ---------------------------------------------------------------------------
def test_imagen_png_valida():
    report = image_ingest.inspect_image(_png_bytes(), "escena.png")
    assert report["ok"] is True
    assert report["format"] == "PNG"
    assert report["width"] == 320 and report["height"] == 240
    assert report["metrics"]["contrast"] > 0


def test_extension_no_admitida():
    report = image_ingest.inspect_image(b"contenido", "documento.txt")
    assert report["ok"] is False
    assert "Extensión" in report["error"]


def test_archivo_vacio():
    report = image_ingest.inspect_image(b"", "vacia.png")
    assert report["ok"] is False
    assert "vacío" in report["error"].lower()


def test_archivo_corrupto():
    report = image_ingest.inspect_image(b"\xff\xd8\xff\xe0no-es-real", "rota.jpg")
    assert report["ok"] is False
    assert "ilegible" in report["error"].lower() or "corrupto" in report["error"].lower()


def test_metricas_visuales_detectan_imagen_plana():
    flat = image_ingest.visual_metrics(Image.new("RGB", (256, 256), (128, 128, 128)))
    noisy = image_ingest.visual_metrics(
        Image.fromarray(np.random.default_rng(3).integers(0, 255, (256, 256, 3), dtype=np.uint8))
    )
    assert flat["contrast"] < 2
    assert flat["entropy"] < 1
    assert noisy["contrast"] > flat["contrast"]
    assert noisy["entropy"] > flat["entropy"]


def test_nombre_seguro_y_normalizado():
    assert image_ingest.safe_name("Carpeta/Ñandú 2024 (1).JPG") == "nandu_2024_1.jpg"
    assert image_ingest.normalize_key("Bosque 001.JPG") == "bosque_001_jpg"


# ---------------------------------------------------------------------------
# Módulo 02 · metadatos
# ---------------------------------------------------------------------------
def test_completitud_detecta_campos_faltantes():
    meta = _metadata(category_id=None, label="")
    image_ingest.refresh_completeness(meta)
    assert meta.completeness == pytest.approx(4 / 6, rel=1e-3)
    assert set(meta.missing_fields) == {"category_id", "label"}


def test_parse_metadatos_csv():
    payload = (
        "archivo;categoria;grupo;fecha_captura;latitud;longitud\n"
        "bosque_001.jpg;Bosque;Grupo A;2025-01-15;-8.4;-74.6\n"
    ).encode("utf-8")
    rows = image_ingest.parse_metadata_file(payload, "metadatos.csv")
    assert len(rows) == 1
    assert rows[0]["filename"] == "bosque_001.jpg"
    assert rows[0]["category"] == "Bosque"
    # El parseo conserva el texto original; la conversión numérica ocurre al aplicar
    # las filas (image_ingest.apply_metadata_rows → _coerce).
    assert float(rows[0]["latitude"]) == pytest.approx(-8.4)


def test_parse_metadatos_json():
    payload = json.dumps(
        [{"id": "IMG-001-00001", "categoria": "Agua", "etiqueta": "Cuerpo de agua"}]
    ).encode("utf-8")
    rows = image_ingest.parse_metadata_file(payload, "metadatos.json")
    assert rows[0]["uid"] == "IMG-001-00001"
    assert rows[0]["category"] == "Agua"


def test_parse_metadatos_excel():
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["Archivo", "Categoría", "Grupo"])
    sheet.append(["bosque_001.jpg", "Bosque", "Grupo A"])
    buffer = io.BytesIO()
    workbook.save(buffer)
    rows = image_ingest.parse_metadata_file(buffer.getvalue(), "metadatos.xlsx")
    assert rows[0]["category"] == "Bosque"
    assert rows[0]["group"] == "Grupo A"


def test_parse_metadatos_formato_no_admitido():
    with pytest.raises(ValueError):
        image_ingest.parse_metadata_file(b"x", "metadatos.xls")


# ---------------------------------------------------------------------------
# Módulo 04 · reglas de validación
# ---------------------------------------------------------------------------
def test_regla_archivo_ausente():
    findings = image_quality.evaluate_image(None, _image(), _metadata(), None, None, verify_files=False)
    assert any(item["rule"] == "archivo_ausente" for item in findings)
    assert all(item["status"] == "invalido" for item in findings if item["severity"] == "error")


def test_regla_campos_obligatorios_y_coordenadas():
    meta = _metadata(latitude=-8.4, longitude=None, missing_fields=["label"], completeness=0.83)
    findings = image_quality.evaluate_image(None, _image(), meta, None, None, verify_files=False)
    rules = {item["rule"] for item in findings}
    assert "campos_obligatorios" in rules
    assert "coordenadas_incompletas" in rules


def test_regla_calidad_visual():
    image = _image(
        width=64,
        size_bytes=2_000,
        visual_metrics={"brightness": 100.0, "contrast": 4.0, "entropy": 0.4, "sharpness": 1.0},
    )
    findings = image_quality.evaluate_image(None, image, None, None, None, verify_files=False)
    rules = {item["rule"] for item in findings}
    assert {"metadatos_ausentes", "dimensiones_menores", "peso_muy_bajo", "contraste_bajo"} <= rules
    assert "imagen_casi_uniforme" in rules


def test_regla_duplicado_y_categoria_esperada():
    image = _image(is_duplicate=True, duplicate_of_id=9)
    meta = _metadata(category_id=2)
    group = SimpleNamespace(id=1, code="G-A", name="Grupo A", expected_category_id=1)
    findings = image_quality.evaluate_image(None, image, meta, None, group, verify_files=False)
    rules = {item["rule"] for item in findings}
    assert "sha_duplicado" in rules
    assert "categoria_no_coincide" in rules


def test_umbrales_documentados():
    assert image_quality.THRESHOLDS["min_dimension_px"] == 128
    assert image_quality.THRESHOLDS["min_category_samples"] == 15
    assert set(image_quality.RULE_LABELS) >= {"grupo_vacio", "grupo_desbalanceado", "hash_alterado"}


# ---------------------------------------------------------------------------
# Módulo 05 · estadística e interpretación
# ---------------------------------------------------------------------------
def _frame() -> pd.DataFrame:
    rows = []
    for index in range(30):
        category = "Bosque" if index < 20 else "Agua"
        rows.append(
            {
                "uid": f"IMG-{index:05d}",
                "filename": f"img_{index}.jpg",
                "format": "JPEG" if index % 4 else "PNG",
                "width": 320,
                "height": 240,
                "size_bytes": 100_000 + index * 1000,
                "size_kb": round((100_000 + index * 1000) / 1024, 2),
                "megapixels": round(320 * 240 / 1e6, 3),
                "aspect_ratio": round(320 / 240, 3),
                "validation_status": "valido" if index % 2 else "pendiente",
                "is_duplicate": index == 7,
                "category": category,
                "group": "Grupo A" if index < 15 else "Grupo B",
                "source": "Demo",
                "label": category,
                "territory": "Ucayali",
                "capture_date": date(2025, 1 + (index % 12), 10),
                "capture_month": f"2025-{1 + (index % 12):02d}",
                "day_of_year": 10,
                "has_coordinates": True,
                "latitude": -8.4,
                "longitude": -74.6,
                "completeness": 100.0 if index % 3 else 66.67,
                "missing_fields": 0 if index % 3 else 2,
                "brightness": 120.0,
                "contrast": 40.0 + index,
                "entropy": 6.5,
                "sharpness": 25.0,
            }
        )
    return pd.DataFrame(rows)


def _dataset():
    return SimpleNamespace(
        id=1,
        code="DEMO",
        name="Dataset de prueba",
        source="Generado para pruebas",
        institution="SYMAS",
        license="Demostración",
        download_date=date(2025, 6, 30),
        version="1.0",
        source_type="sintetico",
    )


def test_descriptiva_calcula_medidas():
    stats = image_stats.descriptive(_frame())
    size = next(item for item in stats if item["field"] == "size_kb")
    assert size["n"] == 30
    assert size["min"] < size["median"] < size["max"]
    assert size["q1"] <= size["q3"]
    assert size["iqr"] == round(size["q3"] - size["q1"], 3)


def test_tablas_genera_diez_tablas_numeradas():
    frame = _frame()
    tables = image_stats.tables(frame)
    assert [table["id"] for table in tables] == [f"T{i}" for i in range(1, 11)]
    assert all(table["source"] and table["unit"] for table in tables)
    distribution = next(table for table in tables if table["id"] == "T1")
    assert sum(row[1] for row in distribution["rows"]) == 30


def test_interpretaciones_citan_los_numeros():
    frame = _frame()
    texts = image_stats.interpretations(frame, image_stats.tables(frame))
    assert len(texts) >= 4
    assert any("30" in item["text"] for item in texts)
    assert all(item["tables"] for item in texts)


def test_graficos_incluyen_los_tipos_exigidos():
    charts = image_stats.charts(_frame())
    kinds = {chart["kind"] for chart in charts}
    assert {"bar", "pie", "histogram", "boxplot", "scatter", "line", "heatmap", "matrix"} <= kinds


def test_explicabilidad_documenta_formulas_y_limites():
    frame = _frame()
    explain = image_stats.explainability(frame, _dataset(), {"dataset": {"code": "DEMO"}, "warnings": []})
    assert explain["records"] == 30
    assert any(item["name"] == "Rango intercuartílico" for item in explain["formulas"])
    assert explain["missing_handling"]
    assert explain["limitations"]


# ---------------------------------------------------------------------------
# Reportes
# ---------------------------------------------------------------------------
def test_reporte_metadatos_csv(tmp_path):
    rows = [{"uid": "IMG-1", "filename": "a.jpg", "category": "Bosque"}]
    target = image_reports.write_metadata_csv(rows, tmp_path / "metadatos.csv")
    content = target.read_text(encoding="utf-8-sig").splitlines()
    assert content[0].startswith("ID;Archivo")
    assert "IMG-1" in content[1]


def test_reporte_metadatos_excel(tmp_path):
    rows = [{"uid": "IMG-1", "filename": "a.jpg", "category": "Bosque"}]
    target = image_reports.write_metadata_xlsx(rows, tmp_path / "metadatos.xlsx", "Metadatos de prueba")
    workbook = load_workbook(target)
    assert workbook.sheetnames == ["Metadatos"]


def test_reporte_analisis_excel_y_pdf(tmp_path):
    frame = _frame()
    analysis = {
        "dataset": {"id": 1, "code": "DEMO", "name": "Dataset de prueba"},
        "records": len(frame),
        "notes": {"source": "pruebas", "warnings": []},
        "descriptive": image_stats.descriptive(frame),
        "tables": image_stats.tables(frame),
        "charts": image_stats.charts(frame),
        "interpretations": image_stats.interpretations(frame, image_stats.tables(frame)),
        "explainability": image_stats.explainability(frame, _dataset(), {"dataset": {"code": "DEMO"}, "warnings": []}),
        "dataset_meta": {"source_type": "sintetico", "license": "Demostración"},
    }
    xlsx = image_reports.write_analysis_xlsx(analysis, tmp_path / "analisis.xlsx")
    workbook = load_workbook(xlsx)
    assert {"Portada", "T1", "T10", "Descriptiva", "Interpretaciones", "Metodología"} <= set(workbook.sheetnames)

    csv_path = image_reports.write_analysis_csv(analysis, tmp_path / "analisis.csv")
    assert csv_path.stat().st_size > 100

    pdf = image_reports.write_analysis_pdf(analysis, tmp_path / "analisis.pdf")
    assert pdf.read_bytes()[:4] == b"%PDF"
    assert pdf.stat().st_size > 5_000


def test_reporte_validacion_excel_y_pdf(tmp_path):
    report = {
        "dataset": {"id": 1, "code": "DEMO", "name": "Dataset de prueba"},
        "generated_at": "2025-07-01T10:00:00+00:00",
        "totals": {"evaluated": 10, "valid": 7, "observed": 2, "invalid": 1, "valid_pct": 0.7, "groups": 2, "categories": 3, "findings": 4},
        "problems": [
            {"rule": "campos_obligatorios", "label": "Campos obligatorios incompletos", "count": 2, "recommendation": "Complete los metadatos"}
        ],
        "groups": [{"group_id": 1, "code": "G-A", "name": "Grupo A", "images": 6, "share": 0.6, "status": "valido", "expected_category_id": 1}],
        "recommendations": ["Complete los metadatos"],
        "criteria": "Un registro es válido cuando no incumple ninguna regla.",
        "limitations": "Los umbrales son fijos.",
        "thresholds": image_quality.THRESHOLDS,
    }
    xlsx = image_reports.write_validation_xlsx(report, tmp_path / "validacion.xlsx")
    assert {"Resumen", "Problemas", "Grupos", "Criterios"} <= set(load_workbook(xlsx).sheetnames)
    pdf = image_reports.write_validation_pdf(report, tmp_path / "validacion.pdf")
    assert pdf.read_bytes()[:4] == b"%PDF"
