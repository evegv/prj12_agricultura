"""Pruebas de la Fase 5: tablas, figuras a 600 DPI, interpretaciones y exportadores.

Trabajan con un contexto sintético: no requieren base de datos ni servidor.
El flujo HTTP se prueba en tests/smoke_fase5.py.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from openpyxl import load_workbook
from PIL import Image

from app.reports import docx_report, figures as figures_module, interpretations, pdf_report, tables as tables_module, xlsx_report


@pytest.fixture()
def tmp_dir():
    import shutil
    import uuid

    base = Path(__file__).resolve().parent / ".tmp_fase5" / uuid.uuid4().hex
    base.mkdir(parents=True, exist_ok=True)
    try:
        yield base
    finally:
        shutil.rmtree(base, ignore_errors=True)


def _context() -> dict:
    return {
        "generated_at": "2026-01-01T00:00:00+00:00",
        "phases": [1, 2, 3, 4],
        "phase_names": {"1": "Datos", "2": "Entrenamiento", "3": "Evaluación", "4": "Explicabilidad"},
        "dataset": {
            "count": 1,
            "items": [
                {
                    "id": 1, "code": "DEMO", "name": "Demostración", "version": "1.0", "source": "Sintético",
                    "institution": "SYMOS", "license": "CC-BY", "source_type": "sintetico",
                    "coverage_period": "2026", "declared_resolution": "480x480", "images": 40,
                    "readable": 40, "duplicates": 1, "groups": 3, "completeness": 0.95,
                    "categories": [{"name": "bosque", "images": 25}, {"name": "agua", "images": 15}],
                    "per_group": [{"code": "G1", "name": "Grupo 1", "images": 20}, {"code": "G2", "name": "Grupo 2", "images": 20}],
                    "avg_width": 480.0, "avg_height": 480.0, "avg_size_kb": 60.0,
                    "size_distribution_kb": [40.0, 55.0, 60.0, 65.0, 70.0, 80.0],
                    "dimensions": [[480, 480]] * 6,
                    "validation": {"id": 1, "scope": "completo", "status": "ok", "findings": 0,
                                   "duration_ms": 1200, "report": {}, "finished_at": "2026-01-01T00:00:00"},
                    "statistics": {"id": 1, "kind": "descriptiva", "records": 40, "payload": {}, "notes": "", "generated_at": None},
                }
            ],
        },
        "training": {
            "count": 1,
            "items": [
                {
                    "experiment_id": 1, "code": "EXP-1", "name": "Experimento", "model_code": "efficientnet_b0",
                    "model_name": "EfficientNet-B0", "strategy": "transfer", "seed": 42, "duration_s": 320.0,
                    "config": {"image_size": 96, "batch_size": 16},
                    "metrics_agg": {"best_params": {"learning_rate": 0.001}},
                    "trials": [
                        {"number": 0, "fold": 1, "state": "complete", "value": 0.7, "params": {}, "duration_s": 40},
                        {"number": 1, "fold": 1, "state": "complete", "value": 0.8, "params": {}, "duration_s": 45},
                    ],
                    "folds": [
                        {"fold": 1, "n_train": 32, "n_val": 8, "best_params": {"image_size": 96, "batch_size": 16,
                         "learning_rate": 0.001, "epochs": 10}, "inner_score": 0.8, "inner_std": 0.02,
                         "status": "ok", "duration_s": 60, "metrics": {"f1_macro": 0.85, "accuracy": 0.86}},
                        {"fold": 2, "n_train": 32, "n_val": 8, "best_params": {}, "inner_score": 0.75,
                         "inner_std": 0.03, "status": "ok", "duration_s": 55, "metrics": {"f1_macro": 0.78, "accuracy": 0.80}},
                    ],
                    "cv": {"outer_folds": 5, "inner_folds": 3, "splitter": "stratified", "grouping_field": "",
                           "objective": "f1_macro", "n_samples": 40, "n_classes": 2, "classes": ["agua", "bosque"], "notes": ""},
                    "checkpoints": 5, "predictions": 40, "created_at": "2026-01-01T00:00:00", "finished_at": "2026-01-01T00:10:00",
                }
            ],
        },
        "evaluation": {
            "count": 1,
            "items": [
                {
                    "id": 1, "code": "EVAL-1", "name": "Evaluación", "dataset_id": 1,
                    "classes": ["agua", "bosque"], "predictions": 80, "alpha": 0.05,
                    "created_at": "2026-01-01T00:00:00", "finished_at": "2026-01-01T00:05:00",
                    "models": [
                        {"experiment_id": 1, "label": "EfficientNet-B0", "model_code": "efficientnet_b0",
                         "n_params": 1000, "checkpoint_mb": 1.0, "inference_ms": 20.0, "folds": 5, "predictions": 40,
                         "metrics": {"accuracy": 0.86, "precision_macro": 0.85, "recall_macro": 0.84,
                                     "f1_macro": 0.845, "balanced_accuracy": 0.83, "roc_auc_ovr": 0.9, "pr_auc_macro": 0.88},
                         "fold_metrics": [{"fold": 1, "f1_macro": 0.85}, {"fold": 2, "f1_macro": 0.84},
                                          {"fold": 3, "f1_macro": 0.86}, {"fold": 4, "f1_macro": 0.83},
                                          {"fold": 5, "f1_macro": 0.845}]},
                        {"experiment_id": 2, "label": "MobileNetV3", "model_code": "mobilenet_v3_large",
                         "n_params": 500, "checkpoint_mb": 0.5, "inference_ms": 12.0, "folds": 5, "predictions": 40,
                         "metrics": {"accuracy": 0.70, "precision_macro": 0.69, "recall_macro": 0.68,
                                     "f1_macro": 0.685, "balanced_accuracy": 0.67, "roc_auc_ovr": 0.78, "pr_auc_macro": 0.74},
                         "fold_metrics": [{"fold": 1, "f1_macro": 0.70}, {"fold": 2, "f1_macro": 0.66},
                                          {"fold": 3, "f1_macro": 0.69}, {"fold": 4, "f1_macro": 0.68},
                                          {"fold": 5, "f1_macro": 0.69}]},
                    ],
                    "classes_table": [
                        {"experiment_id": 1, "class_name": "bosque", "precision": 0.9, "recall": 0.88,
                         "f1": 0.89, "support": 25, "specificity": 0.92},
                        {"experiment_id": 1, "class_name": "agua", "precision": 0.8, "recall": 0.78,
                         "f1": 0.79, "support": 15, "specificity": 0.85},
                    ],
                    "statistics": [
                        {"kind": "global", "test": "Friedman", "metric": "f1_macro", "model_a": None, "model_b": None,
                         "statistic": 4.0, "df": 1, "p_value": 0.045, "p_adjusted": None, "decision": "se rechaza H0",
                         "effect_size": 0.8, "effect_name": "W de Kendall", "interpretation": ""},
                        {"kind": "pairwise", "test": "Wilcoxon", "metric": "f1_macro", "model_a": 1, "model_b": 2,
                         "statistic": 0.0, "df": None, "p_value": 0.0625, "p_adjusted": 0.0625,
                         "decision": "no se rechaza H0", "effect_size": -1.0, "effect_name": "biserial", "interpretation": ""},
                        {"kind": "mcnemar", "test": "McNemar", "metric": "accuracy", "model_a": 1, "model_b": 2,
                         "statistic": 5.0, "df": None, "p_value": 0.02, "p_adjusted": None,
                         "decision": "se rechaza H0", "effect_size": 0.1, "effect_name": "diferencia", "interpretation": ""},
                    ],
                    "comparisons": [
                        {"model_a": 1, "model_b": 2, "delta": 0.16, "ci_low": 0.05, "ci_high": 0.27,
                         "p_value": 0.02, "winner": "EfficientNet-B0", "verdict": "diferencia significativa"}
                    ],
                    "intervals": [
                        {"experiment_id": 1, "metric": "f1_macro", "scope": "pooled", "mean": 0.845, "lower": 0.80, "upper": 0.89},
                        {"experiment_id": 2, "metric": "f1_macro", "scope": "pooled", "mean": 0.685, "lower": 0.64, "upper": 0.73},
                    ],
                    "selected": [
                        {"experiment_id": 1, "rank": 1, "score": 0.9, "recommended": True,
                         "criteria": {}, "justification": "Mejor puntuación multicriterio."},
                        {"experiment_id": 2, "rank": 2, "score": 0.5, "recommended": False,
                         "criteria": {}, "justification": ""},
                    ],
                    "confusions": [
                        {"experiment_id": 1, "labels": ["agua", "bosque"], "matrix": [[12, 3], [2, 23]],
                         "normalized": [[0.8, 0.2], [0.08, 0.92]]},
                        {"experiment_id": 2, "labels": ["agua", "bosque"], "matrix": [[9, 6], [5, 20]],
                         "normalized": [[0.6, 0.4], [0.2, 0.8]]},
                    ],
                    "roc_curves": [
                        {"experiment_id": 1, "class_name": "bosque", "fpr": [0, 0.1, 1], "tpr": [0, 0.9, 1], "auc": 0.93},
                        {"experiment_id": 1, "class_name": "agua", "fpr": [0, 0.2, 1], "tpr": [0, 0.8, 1], "auc": 0.87},
                    ],
                    "pr_curves": [
                        {"experiment_id": 1, "class_name": "bosque", "precision": [1, 0.9], "recall": [0.9, 1],
                         "ap": 0.9, "baseline": 0.6},
                        {"experiment_id": 1, "class_name": "agua", "precision": [0.9, 0.8], "recall": [0.8, 1],
                         "ap": 0.82, "baseline": 0.4},
                    ],
                }
            ],
        },
        "xai": {
            "count": 3,
            "items": [
                {"id": 1, "code": "XAI-1", "experiment_id": 1, "model_code": "efficientnet_b0", "image_uid": "IMG-1",
                 "method": "grad_cam_plus_plus", "layer": "features.5", "target_class": "bosque",
                 "predicted_class": "bosque", "real_class": "bosque", "confidence": 0.9, "correct": True,
                 "overlay_path": "", "original_path": "", "faithfulness": 0.12, "stability": 0.7, "sparsity": 0.3,
                 "iou": None, "dice": None, "localization_status": "sin_referencia",
                 "deletion_curve": [{"fraction": 0, "probability": 0.9}, {"fraction": 0.5, "probability": 0.5},
                                    {"fraction": 1, "probability": 0.2}],
                 "insertion_curve": [{"fraction": 0, "probability": 0.2}, {"fraction": 0.5, "probability": 0.6},
                                     {"fraction": 1, "probability": 0.9}],
                 "attention_kind": "se", "warnings": [], "created_at": "2026-01-01T00:00:00"},
                {"id": 2, "code": "XAI-2", "experiment_id": 1, "model_code": "efficientnet_b0", "image_uid": "IMG-2",
                 "method": "grad_cam_plus_plus", "layer": "features.5", "target_class": "agua",
                 "predicted_class": "agua", "real_class": "bosque", "confidence": 0.6, "correct": False,
                 "overlay_path": "", "original_path": "", "faithfulness": -0.1, "stability": 0.5, "sparsity": 0.4,
                 "iou": None, "dice": None, "localization_status": "sin_referencia",
                 "deletion_curve": [], "insertion_curve": [], "attention_kind": None, "warnings": [], "created_at": "2026-01-01T00:00:00"},
            ],
            "comparisons": [
                {"id": 1, "image_uid": "IMG-1", "experiment_a": 1, "experiment_b": 2, "pearson": 0.4,
                 "ssim": 0.3, "iou": 0.2, "cosine": 0.8, "interpretation": "", "panel_path": ""}
            ],
        },
        "integrity": {
            "checks": [{"code": "I1", "name": "Disponibilidad", "status": "ok", "detail": "ok", "blocking": False}],
            "blocking": 0, "warnings": 0, "ok": True, "summary": "Integridad correcta.",
        },
        "available": {"datasets": 1, "experiments": 1, "evaluations": 1, "explanations": 2, "comparisons_xai": 1},
    }


# ---------------------------------------------------------------------------
# Tablas
# ---------------------------------------------------------------------------
def test_tablas_de_las_cuatro_fases():
    built = tables_module.build(_context(), [1, 2, 3, 4])
    codes = [table["code"] for table in built]
    assert len(built) >= 20
    assert {"T01", "T12", "T15", "T18"} <= set(codes)
    for table in built:
        assert table["title"] and table["description"] and table["units"]
        assert table["source"] and table["procedure"]
        assert table["headers"] and table["rows"]
        assert table["sample_size"] >= 0
        assert table["number"] == table["position"]


def test_tablas_filtradas_por_fase():
    only_evaluation = tables_module.build(_context(), [3])
    assert all(table["code"] in {"T12", "T13", "T14", "T15", "T16", "T17"} for table in only_evaluation)
    included = tables_module.build(_context(), [1, 2, 3, 4], include=["T12"])
    assert [table["code"] for table in included] == ["T12"]


def test_tabla_de_metricas_refleja_los_valores():
    built = {table["code"]: table for table in tables_module.build(_context(), [3])}
    rows = built["T12"]["rows"]
    assert len(rows) == 2
    assert any("0,845" in str(value) for value in rows[0])


# ---------------------------------------------------------------------------
# Interpretaciones
# ---------------------------------------------------------------------------
def test_cada_tabla_tiene_interpretacion():
    for table in tables_module.build(_context(), [1, 2, 3, 4]):
        payload = interpretations.interpret_table(table)
        assert payload["text"] and len(payload["text"]) > 40
        assert payload["kind"] in {"estadistica", "modelo", "inferencial", "xai"}
        assert payload["evidence"]["code"] == table["code"]


def test_interpretacion_inferencial_no_confunde_p_con_probabilidad():
    built = {table["code"]: table for table in tables_module.build(_context(), [3])}
    text = interpretations.interpret_table(built["T15"])["text"]
    assert "no es la probabilidad" in text
    assert "0,0625" in text or "0,06" in text


def test_interpretacion_xai_no_afirma_causalidad():
    built = {table["code"]: table for table in tables_module.build(_context(), [4])}
    text = interpretations.interpret_table(built["T18"])["text"]
    assert "no son las que más sostienen" in text or "fidelidad" in text.lower()
    assert "causal" not in text.lower()


def test_secciones_por_tipo():
    tables = tables_module.build(_context(), [1, 2, 3, 4])
    for report_type, minimum in (("cientifico", 14), ("ejecutivo", 5), ("evaluacion", 5), ("explicabilidad", 5)):
        sections = interpretations.sections(_context(), tables, [], report_type)
        assert len(sections) >= minimum, report_type
        assert all(section["title"] and section["code"] for section in sections)
    executive = interpretations.sections(_context(), tables, [], "ejecutivo")
    assert any("Resumen" in section["title"] for section in executive)


def test_conclusiones_vinculadas():
    tables = tables_module.build(_context(), [1, 2, 3, 4])
    items = interpretations.conclusions(_context(), tables, [])
    assert len(items) >= 3
    assert all(item["evidence"] for item in items)
    assert any("T12" in str(item["evidence"].get("tables")) for item in items)


def test_conclusion_no_afirma_capacidad_real():
    tables = tables_module.build(_context(), [1, 2, 3, 4])
    items = interpretations.conclusions(_context(), tables, [])
    text = " ".join(item["text"] for item in items).lower()
    assert "no permiten afirmar" in text or "sintético" in text


# ---------------------------------------------------------------------------
# Figuras a 600 DPI
# ---------------------------------------------------------------------------
def test_figuras_con_resolucion_600(tmp_dir):
    built = figures_module.build(_context(), [1, 2, 3, 4], tmp_dir, ["png", "svg"], dpi=600)
    assert len(built) >= 8
    for figure in built:
        assert figure["dpi"] >= 600, (figure["code"], figure["dpi"])
        assert figure["width_px"] > 300
        png = Path(figure["paths"]["png"])
        assert png.is_file()
        with Image.open(png) as image:
            info = image.info.get("dpi")
            assert info and round(info[0]) >= 600
        assert figure["title"] and figure["legend"] and figure["axes"]
        assert figure["procedure"] and figure["limitations"]
        assert figure["number"] == figure["position"]


def test_figuras_en_cuatro_formatos(tmp_dir):
    built = figures_module.build(_context(), [3], tmp_dir, ["png", "tiff", "svg", "pdf"], dpi=600)
    assert built
    for figure in built:
        for fmt in ("png", "tiff", "svg", "pdf"):
            assert Path(figure["paths"][fmt]).is_file(), (figure["code"], fmt)


def test_figura_de_matriz_y_roc(tmp_dir):
    built = {figure["code"]: figure for figure in figures_module.build(_context(), [3], tmp_dir, ["png"], dpi=600)}
    assert "F08" in built and built["F08"]["evidence"]["matrix"]
    assert "F09" in built and built["F09"]["evidence"]["curves"]
    assert "F10" in built


def test_figura_de_fidelidad(tmp_dir):
    built = {figure["code"]: figure for figure in figures_module.build(_context(), [4], tmp_dir, ["png"], dpi=600)}
    if "F14" in built:
        assert built["F14"]["evidence"]["faithfulness"] is not None


# ---------------------------------------------------------------------------
# Exportadores
# ---------------------------------------------------------------------------
def _report_payload() -> dict:
    tables = tables_module.build(_context(), [1, 2, 3, 4])[:4]
    for table in tables:
        table["section"] = "evaluacion"
        table["interpretation"] = "Interpretación de prueba."
    return {
        "code": "RPT-TEST",
        "title": "Informe de prueba",
        "subtitle": "Subtítulo",
        "type_label": "Informe científico",
        "version": 1,
        "phases": [1, 2, 3, 4],
        "author": "Autora",
        "institution": "Institución",
        "logo_path": "",
        "font_family": "Helvetica",
        "font_size": 10,
        "page_orientation": "vertical",
        "margins_mm": 20,
        "figure_dpi": 600,
        "generated_at": "2026-01-01 00:00",
        "integrity": _context()["integrity"],
        "sections": [
            {"code": "resumen", "title": "Resumen ejecutivo", "position": 1, "body": "Texto del resumen.", "body_edited": None},
            {"code": "evaluacion", "title": "Evaluación", "position": 2, "body": "Texto de evaluación.", "body_edited": None},
        ],
        "tables": tables,
        "figures": [],
        "interpretations": [
            {"target_type": "tabla", "target_code": "T12", "kind": "modelo", "text": "Texto.", "method": "reglas",
             "review_status": "generada", "evidence": {}},
        ],
    }


def test_pdf_valido(tmp_dir):
    target = pdf_report.build(_report_payload(), tmp_dir / "r.pdf")
    assert target.read_bytes()[:4] == b"%PDF"
    assert target.stat().st_size > 3000


def test_docx_editable_con_tablas(tmp_dir):
    from docx import Document

    target = docx_report.build(_report_payload(), tmp_dir / "r.docx")
    document = Document(str(target))
    assert len(document.tables) == 4
    assert any("Resumen ejecutivo" in paragraph.text for paragraph in document.paragraphs)
    assert 'TOC' in document.element.xml


def test_xlsx_estructurado(tmp_dir):
    target = xlsx_report.build(_report_payload(), tmp_dir / "r.xlsx")
    workbook = load_workbook(target)
    assert {"Resumen general", "Interpretaciones", "Diccionario de datos", "Integridad"} <= set(workbook.sheetnames)


def test_integridad_bloquea_sin_evaluacion():
    from app.reports.integrator import integrity

    context = _context()
    context["evaluation"] = {"items": [], "count": 0}
    result = integrity(context, [3])
    assert result["blocking"] >= 1
    assert result["ok"] is False
