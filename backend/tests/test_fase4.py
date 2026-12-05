"""Pruebas de la Fase 4: Grad-CAM++, atención, máscaras, calidad y reportes.

Trabajan con modelos y tensores sintéticos: no requieren base de datos ni checkpoints.
El flujo HTTP completo se prueba en tests/smoke_fase4.py.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import torch
from torch import nn

from app.services import xai_reports
from xai import attention as attention_module
from xai import gradcam_plus_plus, masks, quality, visuals


@pytest.fixture()
def tmp_dir():
    """Directorio temporal dentro del espacio de trabajo (el sandbox no permite escribir en %TEMP%)."""
    import shutil
    import uuid

    base = Path(__file__).resolve().parent / ".tmp_fase4" / uuid.uuid4().hex
    base.mkdir(parents=True, exist_ok=True)
    try:
        yield base
    finally:
        shutil.rmtree(base, ignore_errors=True)


class SmallCnn(nn.Module):
    """Red mínima con dos capas convolucionales y clasificador lineal."""

    def __init__(self, classes: int = 3):
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv2d(3, 8, kernel_size=3, padding=1), nn.ReLU(),
            nn.Conv2d(8, 12, kernel_size=3, stride=2, padding=1), nn.ReLU(),
            nn.Conv2d(12, 16, kernel_size=3, stride=2, padding=1), nn.ReLU(),
        )
        self.pool = nn.AdaptiveAvgPool2d(1)
        self.head = nn.Linear(16, classes)

    def forward(self, x):
        features = self.features(x)
        return self.head(self.pool(features).flatten(1))


def _tensor(size: int = 32) -> torch.Tensor:
    generator = torch.Generator().manual_seed(7)
    return torch.randn(1, 3, size, size, generator=generator)


# ---------------------------------------------------------------------------
# Grad-CAM++
# ---------------------------------------------------------------------------
def test_gradcam_plus_plus_forma_y_rango():
    model = SmallCnn()
    layer, name = gradcam_plus_plus.resolve_layer(model, "efficientnet_b0", "auto")
    result = gradcam_plus_plus.compute(model, _tensor(), layer, name)
    assert result.heatmap.ndim == 2
    assert result.heatmap.min() >= 0.0 and result.heatmap.max() <= 1.0 + 1e-5
    assert result.heatmap.max() == pytest.approx(1.0)
    assert result.algorithm == "grad_cam_plus_plus"
    assert result.activations.shape[0] == result.gradients.shape[0]


def test_gradcam_distingue_clases():
    model = SmallCnn(classes=4)
    layer, name = gradcam_plus_plus.resolve_layer(model, "mobilenet_v3_large", "auto")
    first = gradcam_plus_plus.compute(model, _tensor(), layer, name, class_index=0)
    second = gradcam_plus_plus.compute(model, _tensor(), layer, name, class_index=3)
    assert first.class_index == 0 and second.class_index == 3
    assert not np.allclose(first.heatmap, second.heatmap)


def test_selector_de_capas():
    model = SmallCnn()
    options = gradcam_plus_plus.available_layers(model, "efficientnet_b0")
    assert options[0]["value"] == "auto"
    assert len(options) >= 2
    layer, name = gradcam_plus_plus.resolve_layer(model, "efficientnet_b0", "features.1")
    assert name == "features.1"
    assert layer is model.features[1]


def test_pick_layer_respeta_resolucion_minima():
    model = SmallCnn()
    layer, name = gradcam_plus_plus.pick_layer(model, "efficientnet_b0", 32, min_side=8)
    assert name.startswith("features.")
    with torch.no_grad():
        shape = layer(_tensor()).shape[-2:]
    assert min(shape) >= 8


# ---------------------------------------------------------------------------
# Atención
# ---------------------------------------------------------------------------
def test_tipos_de_atencion():
    assert attention_module.attention_kind("vit_b_16") == "vit"
    assert attention_module.attention_kind("efficientnet_b0") == "se"
    assert attention_module.attention_kind("resnet50") is None
    assert attention_module.attention_kind("densenet121") is None


def test_matrices_de_atencion_suman_uno():
    module = nn.MultiheadAttention(embed_dim=16, num_heads=4, batch_first=False)
    values = torch.randn(9, 1, 16)
    weights = attention_module._attention_from_module(module, values)
    assert weights.shape == (4, 1, 9, 9)
    assert torch.allclose(weights.sum(dim=-1), torch.ones(4, 1, 9), atol=1e-5)
    heads = attention_module._per_head_attention(module, values)
    assert heads.shape == (4, 1, 9, 9)
    assert torch.allclose(heads.sum(dim=-1), torch.ones(4, 1, 9), atol=1e-5)


def test_entropia_de_atencion():
    uniform = np.ones((4, 4)) / 16
    peak = np.zeros((4, 4))
    peak[0, 0] = 1.0
    assert attention_module._entropy(uniform) > attention_module._entropy(peak)
    assert attention_module._entropy(peak) == pytest.approx(0.0)


def test_rollout_con_transformer_sintetico():
    class EncoderLayer(nn.Module):
        def __init__(self):
            super().__init__()
            self.self_attention = nn.MultiheadAttention(embed_dim=16, num_heads=4, batch_first=False)

        def forward(self, x):
            out, _ = self.self_attention(x, x, x, need_weights=False)
            return out

    class Encoder(nn.Module):
        def __init__(self):
            super().__init__()
            self.layers = nn.Sequential(EncoderLayer(), EncoderLayer())

    class VitStub(nn.Module):
        def __init__(self):
            super().__init__()
            self.encoder = Encoder()

        def forward(self, x):
            tokens = torch.randn(10, x.shape[0], 16, device=x.device)
            self.encoder.layers(tokens)
            return torch.zeros(x.shape[0], 3)

    result = attention_module.compute_vit(VitStub(), torch.zeros(1, 3, 32, 32))
    assert result.kind == "vit_rollout"
    assert result.grid.shape == (3, 3)
    assert 0.0 <= result.grid.min() and result.grid.max() <= 1.0 + 1e-6
    assert len(result.layers) == 2
    assert len(result.heads) == 8


def test_atencion_no_disponible_devuelve_none():
    assert attention_module.compute(SmallCnn(), _tensor(), "resnet50") is None


# ---------------------------------------------------------------------------
# Máscaras
# ---------------------------------------------------------------------------
def test_umbral_percentil():
    heatmap = np.linspace(0, 1, 400).reshape(20, 20)
    result = masks.threshold_map(heatmap, method="percentile", value=90, sigma=0, min_area=1, morphology="none")
    assert result.mask.sum() == 40
    assert result.area_ratio == pytest.approx(0.10, abs=0.02)
    assert result.threshold > 0.85


def test_umbral_fijo_y_otsu():
    heatmap = np.zeros((20, 20))
    heatmap[5:15, 5:15] = 0.9
    fixed = masks.threshold_map(heatmap, method="fixed", value=0.5, sigma=0, min_area=1)
    assert fixed.mask.sum() == 100
    otsu = masks.threshold_map(heatmap, method="otsu", sigma=0, min_area=1)
    assert 0.0 <= otsu.threshold <= 1.0
    assert otsu.mask.sum() > 0


def test_morfologia_elimina_ruido():
    heatmap = np.zeros((30, 30))
    heatmap[10:20, 10:20] = 0.9
    heatmap[1, 1] = 0.95
    clean = masks.threshold_map(heatmap, method="percentile", value=90, sigma=0, min_area=20)
    assert clean.components == 1
    assert not clean.mask[1, 1]


def test_metricas_de_mascara():
    reference = np.zeros((10, 10), dtype=bool)
    reference[2:6, 2:6] = True
    predicted = np.zeros((10, 10), dtype=bool)
    predicted[2:6, 2:6] = True
    values = masks.mask_metrics(reference, predicted)
    assert values["iou"] == 1.0 and values["dice"] == 1.0
    assert values["precision"] == 1.0 and values["recall"] == 1.0
    partial = np.zeros((10, 10), dtype=bool)
    partial[2:6, 2:4] = True
    values = masks.mask_metrics(reference, partial)
    assert values["iou"] == pytest.approx(0.5, abs=1e-3)
    assert values["recall"] == pytest.approx(0.5, abs=1e-3)
    assert values["precision"] == 1.0


def test_guardar_y_cargar_mascara(tmp_dir):
    mask = np.zeros((16, 16), dtype=bool)
    mask[4:12, 4:12] = True
    path = masks.save_mask(mask, tmp_dir / "mask.png")
    loaded = masks.load_mask(path)
    assert loaded.shape == mask.shape
    assert np.array_equal(loaded, mask)
    resized = masks.load_mask(path, (8, 8))
    assert resized.shape == (8, 8)


def test_redimensionar_mapa():
    grid = np.random.default_rng(1).random((6, 6))
    resized = masks.resize_map(grid, (48, 48))
    assert resized.shape == (48, 48)
    assert 0.0 <= resized.min() and resized.max() <= 1.0


def test_solapamiento_entre_mascaras():
    first = np.zeros((10, 10), dtype=bool)
    first[:5, :5] = True
    second = np.zeros((10, 10), dtype=bool)
    second[2:7, 2:7] = True
    values = masks.overlap_metrics(first, second)
    assert 0 < values["iou"] < 1
    assert values["divergent_ratio"] is not None


# ---------------------------------------------------------------------------
# Calidad
# ---------------------------------------------------------------------------
class IntensityModel(nn.Module):
    """Modelo cuya probabilidad depende solo del cuadrante superior izquierdo."""

    def forward(self, x):
        region = x[:, :, : x.shape[2] // 2, : x.shape[3] // 2].mean(dim=(1, 2, 3)) * 6.0
        return torch.stack([region, torch.zeros_like(region)], dim=1)


def test_curvas_de_borrado_e_insercion():
    model = IntensityModel()
    tensor = torch.ones(1, 3, 8, 8)
    heatmap = np.zeros((8, 8))
    heatmap[:4, :4] = 1.0
    result = quality.deletion_insertion(model, tensor, heatmap, class_index=0, steps=4, baseline="zero")
    assert len(result["deletion_curve"]) == 5
    assert len(result["insertion_curve"]) == 5
    assert result["deletion_curve"][-1]["probability"] < result["deletion_curve"][0]["probability"]
    assert result["insertion_curve"][-1]["probability"] > result["insertion_curve"][0]["probability"]
    assert result["faithfulness"] > 0


def test_dispersion_y_gini():
    concentrated = np.zeros((20, 20))
    concentrated[5:8, 5:8] = 1.0
    spread = np.random.default_rng(2).random((20, 20))
    a = quality.sparsity(concentrated)
    b = quality.sparsity(spread)
    assert a["gini"] > b["gini"]
    assert 0 <= a["active_ratio"] <= 1


def test_localizacion_sin_referencia():
    result = quality.localization(np.zeros((10, 10), dtype=bool), None)
    assert result["status"] == "sin_referencia"
    assert result["iou"] is None and result["dice"] is None
    assert "no se calculan" in result["note"]


def test_similitud_entre_mapas():
    array = np.random.default_rng(3).random((16, 16))
    identical = quality.similarity(array, array.copy())
    assert identical["pearson"] == pytest.approx(1.0, abs=1e-4)
    assert identical["ssim"] == pytest.approx(1.0, abs=1e-3)
    assert identical["cosine"] == pytest.approx(1.0, abs=1e-4)
    inverse = quality.similarity(array, 1 - array)
    assert inverse["pearson"] < 0


def test_estabilidad_con_perturbacion():
    def explain(model, tensor):
        return tensor[0, 0].detach().numpy()

    base = torch.linspace(0, 1, 64).reshape(8, 8).numpy()
    result = quality.stability(explain, IntensityModel(), torch.ones(1, 3, 8, 8), base, perturbations=2)
    assert result["replicates"] == 2
    assert result["stability"] is not None


# ---------------------------------------------------------------------------
# Visualización
# ---------------------------------------------------------------------------
def test_visualizaciones(tmp_dir):
    from PIL import Image

    heatmap = np.random.default_rng(4).random((24, 24))
    image = visuals.to_heatmap_image(heatmap, (64, 64))
    assert image.size == (64, 64) and image.mode == "RGB"
    base = Image.new("RGB", (64, 64), (40, 80, 40))
    overlay = visuals.overlay(base, heatmap)
    assert overlay.size == (64, 64)
    mask = np.zeros((64, 64), dtype=bool)
    mask[10:30, 10:30] = True
    assert visuals.mask_image(mask).size == (64, 64)
    assert visuals.mask_overlay(base, mask).size == (64, 64)
    panel = visuals.comparison_panel([("A", base), ("B", base)], size=(48, 48))
    assert panel.size[0] > 96 and panel.size[1] > 48
    path = visuals.save(overlay, tmp_dir / "overlay.png")
    assert path.is_file()


def test_estirar_mapa():
    values = np.linspace(0, 1, 100).reshape(10, 10)
    stretched = visuals.stretch(values, 0.2, 0.8)
    assert stretched.min() == 0.0 and stretched.max() == 1.0


# ---------------------------------------------------------------------------
# Reportes
# ---------------------------------------------------------------------------
def _report_data() -> dict:
    return {
        "scope": "explanation",
        "scope_label": "Explicación XAI de prueba",
        "explanations": [
            {
                "id": 1, "code": "XAI-TEST", "model_code": "efficientnet_b0", "image_uid": "IMG-1",
                "fold": 1, "method_label": "Grad-CAM++", "layer": "features.5",
                "real_class": "Bosque", "predicted_class": "Bosque", "confidence": 0.9, "correct": True,
                "interpretation": "Texto de interpretación.",
                "reproducible": {"checkpoint": "x.pt", "image_size": 96, "seed": 42, "torch": "2.15.0"},
                "quality": {"faithfulness": 0.2, "stability": 0.6, "sparsity": 0.3,
                            "localization_iou": None, "localization_dice": None,
                            "localization_status": "sin_referencia"},
            }
        ],
        "comparisons": [],
        "categories": [],
        "quality_summary": [("Fidelidad media", 0.2, "Positiva.")],
        "interpretations": ["Texto"],
        "conclusions": [("Alcance", "Descriptivo")],
        "limitations": ["Limitación de prueba"],
        "images": [],
    }


def test_reporte_csv(tmp_dir):
    target = xai_reports.write_csv(_report_data(), tmp_dir / "r.csv")
    content = target.read_text(encoding="utf-8-sig")
    assert "XAI-TEST" in content and "Grad-CAM++" in content


def test_reporte_excel(tmp_dir):
    from openpyxl import load_workbook

    target = xai_reports.write_xlsx(_report_data(), tmp_dir / "r.xlsx")
    sheets = set(load_workbook(target).sheetnames)
    assert {"Portada", "Explicaciones", "Calidad", "Comparaciones", "Categorías", "Reproducibilidad"} <= sheets


def test_reporte_json(tmp_dir):
    target = xai_reports.write_json(_report_data(), tmp_dir / "r.json")
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert payload["scope"] == "explanation"


def test_reporte_pdf(tmp_dir):
    target = xai_reports.write_pdf(_report_data(), tmp_dir / "r.pdf")
    assert target.read_bytes()[:4] == b"%PDF"
    assert target.stat().st_size > 2000
